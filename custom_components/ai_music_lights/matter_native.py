"""Matter Native Mode: FeatureMap-aware Matter 1.x/matterjs-server batched RPC bridge.

Zero third-party dependencies (uses pure Python stdlib asyncio RFC 6455 WebSocket).
Design invariants:
- Least privilege: strictly scoped to configured ``allowed_targets`` and lighting clusters
  LevelControl (0x0008) and ColorControl (0x0300).
- Respects each bulb's Matter ``FeatureMap`` (for example, never sends EnhancedHue when
  bit 1 of ColorControl FeatureMap is 0, and supports XY/CT fallback).
- Uses ``batched_device_commands`` (Schema >= 14) to combine Level + Color into one atomic
  Matter ``InvokeRequest`` when multiple attributes change on a tick.
- Note on Matter specification semantics: ``TimedInvoke`` is a replay/freshness deadline
  on command delivery, NEVER a scheduled future execution time.
- Fails safely back to Home Assistant Universal Mode (``light.turn_on``) on any WS error.
"""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, replace
import hashlib
import ipaddress
import json
import logging
import math
import os
import re
import socket
import ssl
import struct
import time
from typing import Any
from urllib.parse import urlparse

_LOGGER = logging.getLogger(__name__)
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

CLUSTER_GROUPS = 0x0004
CLUSTER_ON_OFF = 0x0006
CLUSTER_LEVEL_CONTROL = 0x0008
CLUSTER_GROUP_KEY_MGMT = 0x003F
CLUSTER_SCENES_MGMT = 0x0062
CLUSTER_GROUPCAST = 0x0065
CLUSTER_COLOR_CONTROL = 0x0300

_ALLOWED_LIGHTING_COMMANDS = {
    CLUSTER_LEVEL_CONTROL: frozenset({"MoveToLevel", "MoveToLevelWithOnOff", "StopWithOnOff"}),
    CLUSTER_COLOR_CONTROL: frozenset({
        "MoveToHueAndSaturation", "EnhancedMoveToHueAndSaturation",
        "MoveToColor", "MoveToColorTemperature",
    }),
}

LEVEL_FEAT_ON_OFF = 0x01
LEVEL_FEAT_LIGHTING = 0x02

COLOR_FEAT_HS = 0x01
COLOR_FEAT_ENHANCED_HUE = 0x02
COLOR_FEAT_COLOR_LOOP = 0x04
COLOR_FEAT_XY = 0x08
COLOR_FEAT_CT = 0x10

TRANSPORT_MODES: tuple[str, ...] = ("auto", "universal", "matter_native", "research")
_LOCAL_SUFFIXES = (".local", ".internal", ".lan", ".home", ".arpa")
_ALLOWED_LOCAL_NAMES = frozenset({"localhost", "matter-server", "matterjs-server", "host.containers.internal"})
_BLOCKED_MATTER_PORTS = frozenset({
    22, 25, 53, 80, 3000, 3443, 5432, 6379, 7443, 8000,
    8099, 8123, 8765, 8888, 9090, 9443, 11434, 11443, 11444, 18789,
})
_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")
_NAT64_NET = ipaddress.IPv6Network("64:ff9b::/96")
_HTTP_101_RE = re.compile(r"^HTTP/1\.1 101(?:\s|$)")
_ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")
_ENTITY_UID_RE = re.compile(r"^([0-9A-Fa-f]{16})-([0-9A-Fa-f]{16})-(\d+)(?:-|$)")
_ENTITY_UID_NAMED_RE = re.compile(
    r"^([0-9A-Fa-f]{16})-([0-9A-Fa-f]{16})-[A-Za-z][A-Za-z0-9_]*(?:-(\d+))?(?:-|$)"
)
_DEVICE_ID_RE = re.compile(r"^deviceid_([0-9A-Fa-f]{16})-([0-9A-Fa-f]{16})(?:-|$)")


def _clean_text(raw: Any, max_len: int = 64, default: str = "") -> str:
    val = re.sub(r"[\x00-\x1f\x7f]", "", str(raw if raw is not None else "")).strip()
    return val[:max_len] if val else default


def parse_matter_entity_address(
    unique_id: str | None,
    device_identifiers: set[tuple[str, str]] | None = None,
) -> tuple[int, int | None] | None:
    """Extract (node_id, endpoint_id) from Home Assistant Matter registry keys without retaining fabric IDs."""
    if unique_id:
        uid = str(unique_id).strip()
        m = _ENTITY_UID_RE.match(uid)
        if m:
            node_id = int(m.group(2), 16)
            ep_id = int(m.group(3))
            if node_id > 0 and 1 <= ep_id <= 65534:
                return (node_id, ep_id)
        mn = _ENTITY_UID_NAMED_RE.match(uid)
        if mn:
            node_id = int(mn.group(2), 16)
            if node_id > 0:
                ep_id: int | None = None
                if mn.group(3) is not None:
                    raw_ep = int(mn.group(3))
                    if 1 <= raw_ep <= 65534:
                        ep_id = raw_ep
                return (node_id, ep_id)
    if device_identifiers:
        candidate_nodes: list[int] = []
        for domain, ident in device_identifiers:
            if str(domain) != "matter":
                continue
            dm = _DEVICE_ID_RE.match(str(ident).strip())
            if dm:
                node_id = int(dm.group(2), 16)
                if node_id > 0:
                    candidate_nodes.append(node_id)
        if candidate_nodes:
            # Deterministic fallback: prefer the highest (most recently commissioned) node_id
            # when a re-commissioned HA device still carries an orphaned Matter identifier.
            return (max(candidate_nodes), None)
    return None


def detect_node_transport(attrs: dict[str, Any], ep0_clusters: list[int]) -> str:
    """Infer Matter link layer from NetworkCommissioning FeatureMap (0/49/65532) or diag clusters."""
    nc_fmap = attrs.get("0/49/65532")
    if isinstance(nc_fmap, int) and not isinstance(nc_fmap, bool):
        if nc_fmap & 0x01:
            return "wifi"
        if nc_fmap & 0x02:
            return "thread"
        if nc_fmap & 0x04:
            return "ethernet"
    ep0_set = set(ep0_clusters)
    if 54 in ep0_set:
        return "wifi"
    if 53 in ep0_set:
        return "thread"
    if 55 in ep0_set:
        return "ethernet"
    return "wifi" if 49 in ep0_set else "unknown"


def parse_matter_node_attributes(
    node_dict: dict[str, Any],
    entity_id: str,
    preferred_endpoint: int | None = None,
) -> tuple[MatterNodeTarget, str] | None:
    """Parse a read-only matterjs-server get_nodes record into (MatterNodeTarget, transport)."""
    if not isinstance(node_dict, dict) or not entity_id:
        return None
    raw_nid = node_dict.get("node_id")
    if type(raw_nid) is not int or raw_nid <= 0:
        return None
    node_id = raw_nid

    attrs = node_dict.get("attributes")
    if not isinstance(attrs, dict):
        return None

    raw_avail = node_dict.get("available")
    if raw_avail is not None and not isinstance(raw_avail, bool):
        return None
    is_available = raw_avail if isinstance(raw_avail, bool) else False

    raw_ep0 = attrs.get("0/29/1")
    ep0_clusters = [c for c in raw_ep0 if type(c) is int and 0 <= c <= 0xFFFF] if isinstance(raw_ep0, list) else []

    candidate_eps = sorted({
        int(k.split("/", 1)[0])
        for k in attrs
        if isinstance(k, str)
        and k.endswith("/29/1")
        and _ASCII_DIGITS_RE.match(k.split("/", 1)[0])
        and 1 <= int(k.split("/", 1)[0]) <= 65534
    })
    chosen_ep = 1
    if preferred_endpoint is not None and 1 <= preferred_endpoint <= 65534 and f"{preferred_endpoint}/29/1" in attrs:
        chosen_ep = int(preferred_endpoint)
    else:
        for ep in candidate_eps:
            cl = attrs.get(f"{ep}/29/1")
            if isinstance(cl, list) and (
                CLUSTER_LEVEL_CONTROL in cl or CLUSTER_COLOR_CONTROL in cl
            ):
                chosen_ep = ep
                break
        else:
            if preferred_endpoint is not None and 1 <= preferred_endpoint <= 65534:
                chosen_ep = int(preferred_endpoint)

    raw_ep_cl = attrs.get(f"{chosen_ep}/29/1")
    ep_clusters = [c for c in raw_ep_cl if type(c) is int and 0 <= c <= 0xFFFF] if isinstance(raw_ep_cl, list) else []

    lvl_raw = attrs.get(f"{chosen_ep}/{CLUSTER_LEVEL_CONTROL}/65532")
    if isinstance(lvl_raw, int) and not isinstance(lvl_raw, bool):
        lvl_fmap = lvl_raw
    elif CLUSTER_LEVEL_CONTROL in ep_clusters:
        lvl_fmap = LEVEL_FEAT_ON_OFF | LEVEL_FEAT_LIGHTING
    else:
        lvl_fmap = 0

    col_raw = attrs.get(f"{chosen_ep}/{CLUSTER_COLOR_CONTROL}/65532")
    if isinstance(col_raw, int) and not isinstance(col_raw, bool):
        col_fmap = col_raw
    elif CLUSTER_COLOR_CONTROL in ep_clusters:
        col_fmap = COLOR_FEAT_HS
    else:
        col_fmap = 0

    # Matter BasicInformation cluster (0x0028=40): 0/40/21 is SpecificationVersion (e.g. 0x01030000),
    # while 0/40/22 (0x0016) is MaxPathsPerInvoke (1 on Tapo fw 1.3.0). Reject out-of-spec values > 16.
    raw_max_paths = attrs.get("0/40/22")
    if isinstance(raw_max_paths, int) and not isinstance(raw_max_paths, bool) and 1 <= raw_max_paths <= 16:
        max_paths = raw_max_paths
    else:
        max_paths = 1

    target = MatterNodeTarget(
        entity_id=entity_id,
        node_id=node_id,
        endpoint_id=chosen_ep,
        level_feature_map=lvl_fmap,
        color_feature_map=col_fmap,
        vendor=_clean_text(attrs.get("0/40/1"), 64, "Generic"),
        product=_clean_text(attrs.get("0/40/3"), 64, "Matter Light"),
        software_version=_clean_text(attrs.get("0/40/10"), 32, "unknown"),
        clusters_ep0=tuple(ep0_clusters),
        clusters_ep1=tuple(ep_clusters),
        available=is_available,
        max_paths_per_invoke=max_paths,
    )
    transport = detect_node_transport(attrs, ep0_clusters)
    return (target, transport)


def discover_matter_ws_url_from_hass(hass: Any) -> str:
    """Find a Home Assistant Matter endpoint that satisfies the transport policy."""
    entries_api = getattr(hass, "config_entries", None)
    if entries_api is None or not hasattr(entries_api, "async_entries"):
        return ""
    try:
        entries = entries_api.async_entries("matter") or []
    except Exception:
        return ""
    for entry in entries:
        data = getattr(entry, "data", {}) or {}
        options = getattr(entry, "options", {}) or {}
        candidate = str(options.get("url") or data.get("url") or "").strip()
        if candidate and is_safe_matter_server_url(candidate):
            return candidate
    return ""


def _classify_matter_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, scheme: str) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in _NAT64_NET:
            return False
    # In Python 3.11, IPv6 ::1 reports is_reserved=True; check loopback explicitly first.
    if ip.is_loopback:
        return True
    if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return False
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
        return False
    return bool(scheme == "wss" and ip.is_private)


def is_safe_matter_server_url(url: str) -> bool:
    """Allow local Matter endpoints, with plaintext restricted to loopback."""
    if not isinstance(url, str):
        return False
    raw = url.strip()
    if not raw or len(raw) > 256 or any(ch.isspace() or ord(ch) < 32 for ch in raw):
        return False
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if parsed.scheme not in ("ws", "wss"):
        return False
    if parsed.username or parsed.password or "@" in parsed.netloc:
        return False
    if parsed.params or parsed.fragment or parsed.query:
        return False
    if parsed.path not in ("", "/ws", "/"):
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False

    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None and (port in _BLOCKED_MATTER_PORTS or not (1024 <= port <= 65535 or port == 443)):
        return False

    try:
        ip = ipaddress.ip_address(host)
        return _classify_matter_ip(ip, parsed.scheme)
    except ValueError:
        if parsed.scheme == "ws":
            return host == "localhost"
        if host in _ALLOWED_LOCAL_NAMES:
            return True
        return any(host.endswith(suf) for suf in _LOCAL_SUFFIXES)


async def async_verify_matter_host_resolution(url: str) -> str | None:
    """Return a pinned IP only if every resolved address satisfies the transport policy."""
    if not is_safe_matter_server_url(url):
        return None
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").strip().lower()
    port = parsed.port or (443 if parsed.scheme == "wss" else 5580)
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
    except OSError:
        return None
    if not infos:
        return None
    chosen: str | None = None
    for info in infos:
        addr_raw = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(addr_raw)
        except ValueError:
            return None
        if not _classify_matter_ip(ip, parsed.scheme):
            return None
        if chosen is None:
            chosen = str(ip)
    return chosen


@dataclass(frozen=True)
class MatterNodeTarget:
    """Discovered capabilities and safe allowlisted address of a Matter lighting endpoint."""

    entity_id: str
    node_id: int
    endpoint_id: int = 1
    level_feature_map: int = LEVEL_FEAT_ON_OFF | LEVEL_FEAT_LIGHTING
    color_feature_map: int = COLOR_FEAT_HS | COLOR_FEAT_XY | COLOR_FEAT_CT
    vendor: str = "Generic"
    product: str = "Matter Light"
    software_version: str = "unknown"
    clusters_ep0: tuple[int, ...] = (CLUSTER_GROUP_KEY_MGMT,)
    clusters_ep1: tuple[int, ...] = (CLUSTER_GROUPS, CLUSTER_ON_OFF, CLUSTER_LEVEL_CONTROL, CLUSTER_COLOR_CONTROL)
    available: bool = True
    max_paths_per_invoke: int = 1


def build_level_command(
    brightness_pct: int,
    transition_sec: float,
    *,
    with_on_off: bool = True,
) -> dict[str, Any]:
    """Build a Matter LevelControl (0x0008) MoveToLevel(WithOnOff) command payload."""
    b_clamped = max(1, min(100, int(round(brightness_pct))))
    # Send Matter level=1 (raw 1/254) at 1% for a 3x dimmer dark floor without triggering Tapo turn_off fade.
    level = 1 if b_clamped <= 1 else max(1, min(254, int(round((b_clamped / 100.0) * 254.0))))
    trans_ds = max(0, min(65534, math.floor(max(0.0, float(transition_sec)) * 10.0 + 0.5)))
    return {
        "cluster_id": CLUSTER_LEVEL_CONTROL,
        "command_name": "MoveToLevelWithOnOff" if with_on_off else "MoveToLevel",
        "payload": {
            "level": level,
            "transitionTime": trans_ds,
            "optionsMask": 0,
            "optionsOverride": 0,
        },
    }


def build_color_command(
    hs_color: tuple[float, float],
    transition_sec: float,
    *,
    color_feature_map: int,
    xy_color: tuple[float, float] | None = None,
    kelvin: int | None = None,
    prefer_enhanced_hue: bool = False,
) -> dict[str, Any] | None:
    """Build a ColorControl (0x0300) command strictly respecting bulb FeatureMap bits."""
    trans_ds = max(0, min(65534, math.floor(max(0.0, float(transition_sec)) * 10.0 + 0.5)))
    hue_deg = float(hs_color[0]) % 360.0
    sat_pct = max(0.0, min(100.0, float(hs_color[1])))

    if xy_color is None and kelvin is None and prefer_enhanced_hue and (color_feature_map & COLOR_FEAT_ENHANCED_HUE):
        enh_hue = max(0, min(65535, int(round((hue_deg / 360.0) * 65535.0))))
        sat = max(0, min(254, int(round((sat_pct / 100.0) * 254.0))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "EnhancedMoveToHueAndSaturation",
            "payload": {
                "enhancedHue": enh_hue,
                "saturation": sat,
                "transitionTime": trans_ds,
                "optionsMask": 1,
                "optionsOverride": 1,
            },
        }

    if xy_color is None and kelvin is None and color_feature_map & COLOR_FEAT_HS:
        hue = max(0, min(254, int(round((hue_deg / 360.0) * 254.0))))
        sat = max(0, min(254, int(round((sat_pct / 100.0) * 254.0))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "MoveToHueAndSaturation",
            "payload": {
                "hue": hue,
                "saturation": sat,
                "transitionTime": trans_ds,
                "optionsMask": 1,
                "optionsOverride": 1,
            },
        }

    if (color_feature_map & COLOR_FEAT_XY) and xy_color is not None:
        cx = max(0, min(65279, int(round(max(0.0, min(1.0, xy_color[0])) * 65535.0))))
        cy = max(0, min(65279, int(round(max(0.0, min(1.0, xy_color[1])) * 65535.0))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "MoveToColor",
            "payload": {
                "colorX": cx,
                "colorY": cy,
                "transitionTime": trans_ds,
                "optionsMask": 1,
                "optionsOverride": 1,
            },
        }

    if (color_feature_map & COLOR_FEAT_CT) and kelvin is not None:
        k_clamped = max(1800, min(9000, int(kelvin)))
        mireds = max(111, min(555, int(round(1_000_000.0 / float(k_clamped)))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "MoveToColorTemperature",
            "payload": {
                "colorTemperatureMireds": mireds,
                "transitionTime": trans_ds,
                "optionsMask": 1,
                "optionsOverride": 1,
            },
        }

    return None


def build_stop_command() -> dict[str, Any]:
    """Build LevelControl StopWithOnOff command to halt transitions immediately on preemption."""
    return {
        "cluster_id": CLUSTER_LEVEL_CONTROL,
        "command_name": "StopWithOnOff",
        "payload": {"optionsMask": 0, "optionsOverride": 0},
    }


def build_ws_invoke_payload(
    target: MatterNodeTarget,
    commands: list[dict[str, Any]],
    *,
    message_id: str,
    supports_batching: bool = True,
) -> dict[str, Any]:
    """Build matterjs-server WS command payload, batching multiple commands into one InvokeRequest."""
    if not commands:
        raise ValueError("At least one Matter command is required")
    for cmd in commands:
        if not isinstance(cmd, dict):
            raise ValueError("Each Matter command must be a mapping")
        cid = cmd.get("cluster_id")
        cname = cmd.get("command_name")
        cpayload = cmd.get("payload")
        if type(cid) is not int or not isinstance(cname, str) or not isinstance(cpayload, dict):
            raise ValueError("Invalid Matter command schema")
        if cname not in _ALLOWED_LIGHTING_COMMANDS.get(cid, ()):
            raise PermissionError("Matter command is outside the lighting allowlist")

    if len(commands) > 1 and supports_batching:
        return {
            "message_id": message_id,
            "command": "batched_device_commands",
            "args": {
                "node_id": target.node_id,
                "commands": [
                    {
                        "endpoint_id": target.endpoint_id,
                        "cluster_id": c["cluster_id"],
                        "command_name": c["command_name"],
                        "payload": dict(c["payload"]),
                    }
                    for c in commands
                ],
            },
        }

    first = commands[0]
    return {
        "message_id": message_id,
        "command": "device_command",
        "args": {
            "node_id": target.node_id,
            "endpoint_id": target.endpoint_id,
            "cluster_id": first["cluster_id"],
            "command_name": first["command_name"],
            "payload": dict(first["payload"]),
        },
    }


class MatterBatchStatusError(RuntimeError):
    """Raised when a Matter batched_device_commands RPC envelope reports per-command failure status."""

    trip_breaker_immediately = True

    def __init__(self, statuses: list[int]) -> None:
        self.statuses = list(statuses)
        super().__init__(f"Matter batch reported non-zero command status: {self.statuses}")


class MatterRejectedError(RuntimeError):
    """Raised when matterjs-server returns an explicit error_code for a lighting command."""

    def __init__(self, error_code: Any, details: str = "") -> None:
        self.error_code = error_code if type(error_code) is int else -1
        raw_clean = re.sub(r"[^A-Za-z0-9 _.:/\[\]\-()]", "", _clean_text(details, 180, "")).strip()
        raw_low = raw_clean.lower()
        self.is_batch_unsupported = (
            "maxpathsperinvoke" in raw_low or "at most 1 per invoke" in raw_low
        )
        self.is_transient_node_error = any(
            marker in raw_low
            for marker in ("operation aborted", "peer-ack-missing", "channel is closed", "timed out")
        )
        if self.is_batch_unsupported:
            safe_code = "batch_unsupported"
        elif "peer-ack-missing" in raw_low:
            safe_code = "peer_ack_missing"
        elif "operation aborted" in raw_low:
            safe_code = "operation_aborted"
        elif "channel is closed" in raw_low:
            safe_code = "channel_closed"
        elif "timed out" in raw_low:
            safe_code = "timed_out"
        else:
            safe_code = "rejected"
        self.details = safe_code
        self.trip_breaker_immediately = not self.is_batch_unsupported
        super().__init__(f"Matter server rejected the lighting command (code={self.error_code}: {safe_code})")


class MatterNativeBridge:
    """Least-privilege Matter Native intermediary with automatic Universal Mode fallback."""

    def __init__(
        self,
        allowed_entities: list[str],
        *,
        ws_url: str = "",
        mode: str = "auto",
        timeout_sec: float = 5.0,
    ) -> None:
        self._allowed_entities = frozenset(allowed_entities)
        self._ws_url = str(ws_url or "").strip()
        self._mode_requested = mode if mode in TRANSPORT_MODES else "auto"
        self._timeout_sec = max(0.3, min(15.0, float(timeout_sec)))

        self._targets: dict[str, MatterNodeTarget] = {}
        self._native_retry_after: dict[str, float] = {}
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._connected = False
        self._server_sdk_version = ""
        self._server_schema_version = 0
        self._msg_seq = 0
        self._write_lock = asyncio.Lock()
        self._connect_lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._consecutive_timeouts = 0
        self.node_timeouts_count = 0
        self._reconnect_backoff_sec = 15.0
        self._reconnect_not_before = 0.0

        self.batched_invokes_sent = 0
        self.single_invokes_sent = 0
        self.batch_packets_saved = 0
        self.fallback_to_universal_count = 0
        self.disconnect_count = 0
        self.pongs_sent = 0
        self.last_error = ""

    @property
    def mode_requested(self) -> str:
        return self._mode_requested

    @property
    def server_schema_version(self) -> int:
        return self._server_schema_version

    @property
    def server_sdk_version(self) -> str:
        return self._server_sdk_version

    @property
    def supports_batching(self) -> bool:
        return self._server_schema_version >= 14 or self._mode_requested == "research"

    def supports_batching_for(self, entity_id: str) -> bool:
        """Return True only if both matterjs-server AND the node's MaxPathsPerInvoke support >= 2 commands."""
        if not self.supports_batching:
            return False
        tgt = self.get_target(entity_id)
        return tgt is not None and tgt.max_paths_per_invoke >= 2

    def downgrade_batching(self, entity_id: str) -> None:
        """Mark a node as MaxPathsPerInvoke=1 so future invokes use single device_command payloads."""
        tgt = self._targets.get(entity_id)
        if tgt is not None and tgt.max_paths_per_invoke > 1:
            self._targets[entity_id] = replace(tgt, max_paths_per_invoke=1)

    def set_mode(self, mode: str) -> str:
        if mode in TRANSPORT_MODES:
            self._mode_requested = mode
        return self._mode_requested

    def set_ws_url(self, ws_url: str) -> bool:
        clean = str(ws_url or "").strip()
        if clean and is_safe_matter_server_url(clean):
            self._ws_url = clean
            return True
        return False

    def register_targets(self, targets: list[MatterNodeTarget]) -> None:
        """Populate allowlisted Matter targets strictly limited to configured HA light entities."""
        clean: dict[str, MatterNodeTarget] = {}
        for tgt in targets:
            if tgt.entity_id in self._allowed_entities and tgt.node_id > 0:
                clean[tgt.entity_id] = tgt
        self._targets = clean

    def get_target(self, entity_id: str) -> MatterNodeTarget | None:
        if entity_id not in self._allowed_entities:
            return None
        return self._targets.get(entity_id)

    def mode_active(self) -> str:
        if self._mode_requested == "universal":
            return "universal"
        if self._connected and self._targets:
            return "research" if self._mode_requested == "research" else "matter_native"
        if self._mode_requested == "matter_native":
            return "universal_fallback"
        return "universal"

    def is_native_ready_for(self, entity_id: str) -> bool:
        if self._mode_requested == "universal":
            return False
        tgt = self.get_target(entity_id)
        return (
            self._connected
            and tgt is not None
            and tgt.available is True
            and time.monotonic() >= self._native_retry_after.get(entity_id, 0.0)
        )

    def can_attempt_reconnect(self, now: float | None = None) -> bool:
        """Return True when Matter Native should attempt a backoff-gated reconnect."""
        if self._mode_requested == "universal" or self._connected or not self._ws_url:
            return False
        t = time.monotonic() if now is None else float(now)
        return t >= self._reconnect_not_before

    async def async_connect(self) -> bool:
        """Connect to a verified Matter endpoint, with TLS required outside loopback."""
        async with self._connect_lock:
            if self._mode_requested == "universal":
                return False
            if self._connected:
                return True
            if not self.can_attempt_reconnect():
                return False
            await self._async_disconnect()
            return await self._async_connect()

    async def _async_connect(self) -> bool:
        ws_url = self._ws_url
        try:
            verified_ip = await asyncio.wait_for(
                async_verify_matter_host_resolution(ws_url), timeout=self._timeout_sec
            )
        except asyncio.TimeoutError:
            verified_ip = None
        if ws_url != self._ws_url or self._mode_requested == "universal":
            return False
        if not verified_ip:
            self.last_error = "Missing or unverified Matter endpoint. Use wss:// outside loopback."
            self._reconnect_not_before = time.monotonic() + self._reconnect_backoff_sec
            self._reconnect_backoff_sec = min(300.0, self._reconnect_backoff_sec * 2.0)
            return False

        parsed = urlparse(ws_url)
        host = parsed.hostname or verified_ip
        use_tls = parsed.scheme == "wss"
        port = parsed.port or (443 if use_tls else 5580)
        path = parsed.path or "/ws"

        try:
            ssl_ctx = None
            if use_tls:
                ssl_ctx = await asyncio.to_thread(ssl.create_default_context)
                ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ssl_ctx.check_hostname = True
                ssl_ctx.verify_mode = ssl.CERT_REQUIRED
            tls_options = {"server_hostname": host} if use_tls else {}
            host_header = f"[{host}]" if ":" in host else host
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(verified_ip, port, ssl=ssl_ctx, **tls_options),
                timeout=self._timeout_sec,
            )
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host_header}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            self._writer.write(req.encode("ascii"))
            await asyncio.wait_for(self._writer.drain(), timeout=self._timeout_sec)

            raw_hdr = await asyncio.wait_for(self._reader.readuntil(b"\r\n\r\n"), timeout=self._timeout_sec)
            if len(raw_hdr) > 8192:
                raise RuntimeError("Matter WS handshake headers exceeded 8 KiB cap")
            hdr_lines = raw_hdr.decode("latin-1").split("\r\n")
            if not hdr_lines or not _HTTP_101_RE.match(hdr_lines[0]):
                raise RuntimeError("Matter WS HTTP upgrade rejected")
            expected = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
            hdr_map = {
                k.strip().lower(): v.strip()
                for line in hdr_lines[1:]
                if ":" in line
                for k, v in [line.split(":", 1)]
            }
            connection = {item.strip().lower() for item in hdr_map.get("connection", "").split(",")}
            if hdr_map.get("upgrade", "").lower() != "websocket" or "upgrade" not in connection:
                raise RuntimeError("Invalid Matter WS upgrade headers")
            if hdr_map.get("sec-websocket-accept") != expected:
                raise RuntimeError("Invalid Sec-WebSocket-Accept from matterjs-server")

            hello_raw = await asyncio.wait_for(self._recv_frame(), timeout=self._timeout_sec)
            hello = json.loads(hello_raw)
            if not isinstance(hello, dict) or ws_url != self._ws_url or self._mode_requested == "universal":
                raise RuntimeError("Matter WS connection settings changed or server hello was invalid")
            raw_sdk = str(hello.get("sdk_version", ""))[:64]
            self._server_sdk_version = re.sub(r"[\x00-\x1f\x7f]", "", raw_sdk)
            self._server_schema_version = int(hello.get("schema_version", 0) or 0)
            self._connected = True
            self._consecutive_timeouts = 0
            self._reconnect_backoff_sec = 15.0
            self._reconnect_not_before = 0.0
            self.last_error = ""
            self._reader_task = asyncio.create_task(self._reader_loop())
            return True
        except asyncio.CancelledError:
            await self._async_disconnect()
            raise
        except Exception as exc:
            self.last_error = str(exc)
            self._reconnect_not_before = time.monotonic() + self._reconnect_backoff_sec
            self._reconnect_backoff_sec = min(300.0, self._reconnect_backoff_sec * 2.0)
            await self._async_disconnect()
            return False

    async def _cleanup_connection(self, reason: str = "") -> None:
        was_connected = self._connected
        self._connected = False
        if was_connected:
            self.disconnect_count += 1

        pending = list(self._pending.values())
        self._pending.clear()
        err_msg = reason or "Matter WS disconnected"
        for fut in pending:
            if not fut.done():
                fut.set_exception(ConnectionError(err_msg))

        writer = self._writer
        self._writer = None
        self._reader = None
        if writer is not None:
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except Exception:
                pass

    async def async_disconnect(self, *, expected_writer: asyncio.StreamWriter | None = None) -> None:
        async with self._connect_lock:
            if expected_writer is None or expected_writer is self._writer:
                await self._async_disconnect()

    async def _async_disconnect(self) -> None:
        task = self._reader_task
        self._reader_task = None
        if task is not None and not task.done() and asyncio.current_task() is not task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._cleanup_connection(reason="Matter WS closed")

    async def _send_raw_frame(
        self, opcode: int, payload: bytes, *, writer: asyncio.StreamWriter
    ) -> None:
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytearray([0x80 | (opcode & 0x0F)])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr.extend(struct.pack("!H", n))
        else:
            hdr.append(0x80 | 127)
            hdr.extend(struct.pack("!Q", n))
        hdr.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        async with self._write_lock:
            if writer is not self._writer or writer.is_closing():
                raise ConnectionError("Matter WS writer is closed")
            writer.write(bytes(hdr) + masked)
            await asyncio.wait_for(writer.drain(), timeout=self._timeout_sec)

    async def _recv_frame(self) -> str:
        reader, writer = self._reader, self._writer
        if reader is None or writer is None:
            raise ConnectionError("Matter WS reader is closed")
        message = bytearray()
        fragmented = False
        fragments = 0
        control_frames = 0
        ping_ts: list[float] = []
        while True:
            b1, b2 = await reader.readexactly(2)
            fin, opcode = bool(b1 & 0x80), b1 & 0x0F
            length = b2 & 0x7F
            if b1 & 0x70 or b2 & 0x80:
                raise ConnectionError("Invalid Matter WS frame flags")
            if opcode >= 8 and (not fin or length > 125 or opcode not in (8, 9, 10)):
                raise ConnectionError("Invalid Matter WS control frame")
            if length == 126:
                length = struct.unpack("!H", await reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await reader.readexactly(8))[0]
            if opcode < 8 and len(message) + length > 2_097_152:
                raise ConnectionError("Matter WS message exceeded 2 MiB safety cap")
            data = await reader.readexactly(length)
            if opcode == 8:
                raise EOFError("Matter WS closed")
            if opcode == 9:
                control_frames += 1
                if control_frames > 8:
                    raise ConnectionError("Too many interleaved control frames")
                now = time.monotonic()
                ping_ts = [ts for ts in ping_ts if (now - ts) < 1.0]
                ping_ts.append(now)
                if len(ping_ts) > 5:
                    raise ConnectionError("Matter WS ping flood detected")
                await self._send_raw_frame(0x0A, data, writer=writer)
                self.pongs_sent += 1
                continue
            if opcode == 10:
                control_frames += 1
                if control_frames > 8:
                    raise ConnectionError("Too many interleaved control frames")
                continue
            if opcode != (0 if fragmented else 1):
                raise ConnectionError("Invalid Matter WS text fragmentation")
            if opcode == 0 and length == 0 and not fin:
                raise ConnectionError("Empty non-final continuation frame rejected")
            fragments += 1
            if fragments > 64:
                raise ConnectionError("Matter WS message exceeded 64 fragment cap")
            message.extend(data)
            if fin:
                return message.decode("utf-8")
            fragmented = True

    async def _reader_loop(self) -> None:
        """Continuously drain WS frames, reply to Pings, and dispatch message_id responses."""
        try:
            while self._connected and self._reader is not None:
                raw = await self._recv_frame()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("event") == "node_updated":
                    data = msg.get("data")
                    if isinstance(data, dict) and type(data.get("node_id")) is int and type(data.get("available")) is bool:
                        upd_nid = data["node_id"]
                        upd_avail = data["available"]
                        if upd_nid > 0:
                            for eid, tgt in list(self._targets.items()):
                                if tgt.node_id == upd_nid and tgt.available != upd_avail:
                                    self._targets[eid] = replace(tgt, available=upd_avail)
                mid = msg.get("message_id")
                if isinstance(mid, str):
                    fut = self._pending.get(mid)
                    if fut is not None and not fut.done():
                        fut.set_result(msg)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            self.last_error = str(exc)
            self._reconnect_not_before = time.monotonic() + self._reconnect_backoff_sec
            self._reconnect_backoff_sec = min(300.0, self._reconnect_backoff_sec * 2.0)
            _LOGGER.debug("Matter Native WS reader closed (%s); falling back to Universal Mode", exc)
            await self._cleanup_connection(reason=str(exc))

    async def _async_rpc(self, payload: dict[str, Any], timeout_sec: float) -> dict[str, Any]:
        if not self._connected or self._writer is None or self._reader is None:
            raise ConnectionError("Matter Native WebSocket is not connected")
        if len(self._pending) >= 64:
            raise RuntimeError("Matter Native pending request queue full (64)")

        writer = self._writer
        mid = str(payload["message_id"])
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[mid] = fut
        deadline = time.monotonic() + timeout_sec
        try:
            try:
                await asyncio.wait_for(
                    self._send_raw_frame(0x01, json.dumps(payload).encode("utf-8"), writer=writer),
                    timeout=min(1.5, timeout_sec),
                )
            except Exception as exc:
                if writer is self._writer and self._connected:
                    self._reconnect_not_before = time.monotonic() + self._reconnect_backoff_sec
                    self._reconnect_backoff_sec = min(300.0, self._reconnect_backoff_sec * 2.0)
                    await self.async_disconnect(expected_writer=writer)
                raise ConnectionError("Matter WS send failed") from exc

            try:
                msg = await asyncio.wait_for(fut, timeout=max(0.0, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                # Never tear down the shared WS connection because individual bulbs
                # (e.g. switched-off bathroom lights) failed to ACK over UDP/Wi-Fi.
                self._consecutive_timeouts += 1
                self.node_timeouts_count += 1
                raise

            self._consecutive_timeouts = 0
            return msg
        finally:
            self._pending.pop(mid, None)
            if fut.done() and not fut.cancelled():
                fut.exception()
            elif not fut.done():
                fut.cancel()

    async def async_send_commands(
        self,
        entity_id: str,
        commands: list[dict[str, Any]],
        *,
        inter_command_gap_sec: float = 0.25,
    ) -> dict[str, Any]:
        """Send one or more allowlisted Matter commands to an allowlisted node."""
        target = self.get_target(entity_id)
        if target is None:
            raise PermissionError(f"Entity {entity_id} is not allowlisted for Matter Native dispatch")
        if target.available is not True:
            raise ConnectionError(f"Target node for {entity_id} is currently unavailable")
        if not self._connected or self._writer is None or self._reader is None:
            self.fallback_to_universal_count += 1
            raise ConnectionError("Matter Native WebSocket is not connected")

        if not commands:
            raise ValueError("At least one Matter command is required")
        can_batch = self.supports_batching_for(entity_id)
        batches = [commands] if can_batch else [[command] for command in commands]
        # Validate the complete request before sending its first command.
        payloads = []
        for batch in batches:
            self._msg_seq += 1
            payloads.append(build_ws_invoke_payload(
                target, batch, message_id=f"lf_{self._msg_seq}", supports_batching=can_batch
            ))
        msg: dict[str, Any] = {}
        gap_sec = max(0.0, float(inter_command_gap_sec))
        total_budget = min(8.0, min(4.5, self._timeout_sec) * len(payloads) + gap_sec * max(0, len(payloads) - 1))
        deadline = time.monotonic() + total_budget
        writer = self._writer
        for idx, payload in enumerate(payloads):
            if idx > 0 and gap_sec > 0.0:
                await asyncio.sleep(gap_sec)
            if writer is not self._writer:
                raise ConnectionError("Matter WS changed during native dispatch")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise asyncio.TimeoutError
            try:
                msg = await self._async_rpc(payload, timeout_sec=remaining)
            except TimeoutError:
                # For MaxPathsPerInvoke=1 nodes (e.g. Tapo fw 1.3.0), keep Matter Native
                # active and let the per-bulb circuit breaker rest the node instead of
                # bouncing it into HA Universal Mode (which hits the same matter-js server).
                if target.max_paths_per_invoke >= 2:
                    self._native_retry_after[entity_id] = time.monotonic() + 300.0
                raise
            except ConnectionError:
                self._native_retry_after[entity_id] = time.monotonic() + 300.0
                raise
            if "error_code" in msg:
                err = MatterRejectedError(msg.get("error_code"), str(msg.get("details", "") or ""))
                if err.is_batch_unsupported:
                    # Permanently downgrade this node to single invokes without banning native mode.
                    self.downgrade_batching(entity_id)
                elif not (err.is_transient_node_error and target.max_paths_per_invoke <= 1):
                    # Let subsequent cues use Home Assistant on schema/command errors,
                    # without thrashing transient node aborts into a 5-minute fallback loop.
                    self._native_retry_after[entity_id] = time.monotonic() + 300.0
                raise err
            result = msg.get("result")
            if isinstance(result, list):
                statuses: list[int] = []
                for item in result:
                    if not isinstance(item, dict) or type(item.get("status")) is not int:
                        self._native_retry_after[entity_id] = time.monotonic() + 300.0
                        raise MatterBatchStatusError([-1])
                    statuses.append(item["status"])
                if any(st != 0 for st in statuses):
                    self._native_retry_after[entity_id] = time.monotonic() + 300.0
                    raise MatterBatchStatusError(statuses)
            if payload["command"] == "batched_device_commands":
                self.batched_invokes_sent += 1
                self.batch_packets_saved += len(commands) - 1
            else:
                self.single_invokes_sent += 1
        return msg

    async def async_stop_all_transitions(self, target_entities: set[str] | None = None) -> int:
        """Send StopWithOnOff to connected available native targets in parallel (bounded 0.6s)."""
        if not self._connected or not self._targets:
            return 0
        eids = [
            eid for eid, tgt in self._targets.items()
            if tgt.available is True and (target_entities is None or eid in target_entities)
        ]
        if not eids:
            return 0
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    *(self.async_send_commands(eid, [build_stop_command()]) for eid in eids),
                    return_exceptions=True,
                ),
                timeout=0.6,
            )
        except asyncio.TimeoutError:
            _LOGGER.debug("Timed out broadcasting StopWithOnOff across %d native targets", len(eids))
            return 0
        return sum(1 for r in results if not isinstance(r, BaseException))

    async def async_fetch_nodes(self) -> list[dict[str, Any]]:
        """Query read-only get_nodes snapshot from connected matterjs-server."""
        if not self._connected or self._writer is None or self._reader is None:
            raise ConnectionError("Matter Native WebSocket is not connected")
        self._msg_seq += 1
        mid = f"lf_{self._msg_seq}"
        payload = {"message_id": mid, "command": "get_nodes"}
        msg = await self._async_rpc(payload, timeout_sec=self._timeout_sec)
        if "error_code" in msg:
            raise RuntimeError("Matter server rejected get_nodes")
        res = msg.get("result")
        return res if isinstance(res, list) else []

    def get_telemetry(self) -> dict[str, Any]:
        return {
            "mode_requested": self._mode_requested,
            "mode_active": self.mode_active(),
            "connected": self._connected,
            "server_sdk_version": self._server_sdk_version,
            "server_schema_version": self._server_schema_version,
            "supports_batching": self.supports_batching,
            "allowlisted_targets": len(self._targets),
            "batched_invokes_sent": self.batched_invokes_sent,
            "single_invokes_sent": self.single_invokes_sent,
            "batch_packets_saved": self.batch_packets_saved,
            "fallback_to_universal_count": self.fallback_to_universal_count,
            "node_timeouts_count": self.node_timeouts_count,
            "pongs_sent": self.pongs_sent,
            "disconnect_count": self.disconnect_count,
        }
