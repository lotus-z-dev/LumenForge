"""Matter Native Mode: FeatureMap-aware Matter 1.x/matterjs-server batched RPC bridge.

Zero third-party dependencies (uses pure Python stdlib asyncio RFC 6455 WebSocket).
Design invariants:
- Least privilege: strictly scoped to configured ``allowed_targets`` and lighting clusters
  {OnOff (0x0006), LevelControl (0x0008), ColorControl (0x0300)}.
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
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import ssl
import struct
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

_ALLOWED_LIGHTING_CLUSTERS = frozenset({
    CLUSTER_ON_OFF,
    CLUSTER_LEVEL_CONTROL,
    CLUSTER_COLOR_CONTROL,
})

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
_ENTITY_UID_RE = re.compile(r"^([0-9A-Fa-f]{16})-([0-9A-Fa-f]{16})-(\d+)(?:-|$)")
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
        m = _ENTITY_UID_RE.match(str(unique_id).strip())
        if m:
            node_id = int(m.group(2), 16)
            ep_id = int(m.group(3))
            if node_id > 0 and 1 <= ep_id <= 65534:
                return (node_id, ep_id)
    if device_identifiers:
        for domain, ident in device_identifiers:
            if str(domain) != "matter":
                continue
            dm = _DEVICE_ID_RE.match(str(ident).strip())
            if dm:
                node_id = int(dm.group(2), 16)
                if node_id > 0:
                    return (node_id, None)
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
    try:
        node_id = int(node_dict.get("node_id", 0) or 0)
    except (TypeError, ValueError):
        return None
    if node_id <= 0:
        return None

    attrs = node_dict.get("attributes")
    if not isinstance(attrs, dict):
        return None

    raw_ep0 = attrs.get("0/29/1")
    ep0_clusters = [int(c) for c in raw_ep0] if isinstance(raw_ep0, list) else []

    candidate_eps = sorted({
        int(k.split("/", 1)[0])
        for k in attrs
        if isinstance(k, str) and k.endswith("/29/1") and k.split("/", 1)[0].isdigit()
    })
    chosen_ep = 1
    if preferred_endpoint is not None and f"{preferred_endpoint}/29/1" in attrs:
        chosen_ep = int(preferred_endpoint)
    else:
        for ep in candidate_eps:
            if ep < 1:
                continue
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
    ep_clusters = [int(c) for c in raw_ep_cl] if isinstance(raw_ep_cl, list) else []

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
        available=bool(node_dict.get("available", True)),
    )
    transport = detect_node_transport(attrs, ep0_clusters)
    return (target, transport)


def discover_matter_ws_url_from_hass(hass: Any) -> str:
    """Safely inspect Home Assistant's Matter config entry for a local/private WS URL."""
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


def is_safe_matter_server_url(url: str) -> bool:
    """Validate that a Matter server URL is ws(s):// targeting only local/private hosts."""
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
    if port is not None and not (1024 <= port <= 65535 or port == 443):
        return False

    try:
        ip = ipaddress.ip_address(host)
        # Never allow link-local cloud metadata (169.254.0.0/16) or public Internet IPs
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            return False
        return ip.is_loopback or ip.is_private
    except ValueError:
        if host in _ALLOWED_LOCAL_NAMES:
            return True
        return any(host.endswith(suf) for suf in _LOCAL_SUFFIXES)


async def async_verify_matter_host_resolution(url: str) -> str | None:
    """Resolve host via DNS and return verified private/loopback IP string, else None (anti-DNS-rebinding)."""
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
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            return None
        if not (ip.is_loopback or ip.is_private):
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


def build_level_command(
    brightness_pct: int,
    transition_sec: float,
    *,
    with_on_off: bool = True,
) -> dict[str, Any]:
    """Build a Matter LevelControl (0x0008) MoveToLevel(WithOnOff) command payload."""
    b_clamped = max(1, min(100, int(round(brightness_pct))))
    level = max(1, min(254, int(round((b_clamped / 100.0) * 254.0))))
    trans_ds = max(0, min(65534, int(round(max(0.0, float(transition_sec)) * 10.0))))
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
    trans_ds = max(0, min(65534, int(round(max(0.0, float(transition_sec)) * 10.0))))
    hue_deg = float(hs_color[0]) % 360.0
    sat_pct = max(0.0, min(100.0, float(hs_color[1])))

    if prefer_enhanced_hue and (color_feature_map & COLOR_FEAT_ENHANCED_HUE):
        enh_hue = max(0, min(65535, int(round((hue_deg / 360.0) * 65535.0))))
        sat = max(0, min(254, int(round((sat_pct / 100.0) * 254.0))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "EnhancedMoveToHueAndSaturation",
            "payload": {
                "enhancedHue": enh_hue,
                "saturation": sat,
                "transitionTime": trans_ds,
                "optionsMask": 0,
                "optionsOverride": 0,
            },
        }

    if color_feature_map & COLOR_FEAT_HS:
        hue = max(0, min(254, int(round((hue_deg / 360.0) * 254.0))))
        sat = max(0, min(254, int(round((sat_pct / 100.0) * 254.0))))
        return {
            "cluster_id": CLUSTER_COLOR_CONTROL,
            "command_name": "MoveToHueAndSaturation",
            "payload": {
                "hue": hue,
                "saturation": sat,
                "transitionTime": trans_ds,
                "optionsMask": 0,
                "optionsOverride": 0,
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
                "optionsMask": 0,
                "optionsOverride": 0,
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
                "optionsMask": 0,
                "optionsOverride": 0,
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
        cid = int(cmd["cluster_id"])
        if cid not in _ALLOWED_LIGHTING_CLUSTERS:
            raise PermissionError(f"Cluster 0x{cid:04X} is outside lighting least-privilege allowlist")

    if len(commands) > 1 and supports_batching:
        return {
            "message_id": message_id,
            "command": "batched_device_commands",
            "args": {
                "node_id": target.node_id,
                "commands": [
                    {
                        "endpoint_id": target.endpoint_id,
                        "cluster_id": int(c["cluster_id"]),
                        "command_name": str(c["command_name"]),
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
            "cluster_id": int(first["cluster_id"]),
            "command_name": str(first["command_name"]),
            "payload": dict(first["payload"]),
        },
    }


class MatterNativeBridge:
    """Least-privilege Matter Native intermediary with automatic Universal Mode fallback."""

    def __init__(
        self,
        allowed_entities: list[str],
        *,
        ws_url: str = "",
        mode: str = "auto",
        timeout_sec: float = 2.0,
    ) -> None:
        self._allowed_entities = frozenset(allowed_entities)
        self._ws_url = str(ws_url or "").strip()
        self._mode_requested = mode if mode in TRANSPORT_MODES else "auto"
        self._timeout_sec = max(0.3, min(10.0, float(timeout_sec)))

        self._targets: dict[str, MatterNodeTarget] = {}
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._connected = False
        self._server_sdk_version = ""
        self._server_schema_version = 0
        self._msg_seq = 0
        self._io_lock = asyncio.Lock()

        self.batched_invokes_sent = 0
        self.single_invokes_sent = 0
        self.batch_packets_saved = 0
        self.fallback_to_universal_count = 0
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
        return self._connected and self.get_target(entity_id) is not None

    async def async_connect(self) -> bool:
        """Connect over pure-stdlib WS to a DNS-verified local/private matterjs-server URL."""
        if self._mode_requested == "universal":
            return False
        verified_ip = await async_verify_matter_host_resolution(self._ws_url)
        if not verified_ip:
            self.last_error = "Matter WS URL missing, invalid, or resolved outside local/private ranges."
            return False

        parsed = urlparse(self._ws_url.strip())
        host = parsed.hostname or verified_ip
        use_tls = parsed.scheme == "wss"
        port = parsed.port or (443 if use_tls else 5580)
        path = parsed.path or "/ws"

        try:
            ssl_ctx = ssl.create_default_context() if use_tls else None
            connect_host = verified_ip if not use_tls else host
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(connect_host, port, ssl=ssl_ctx),
                timeout=self._timeout_sec,
            )
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            self._writer.write(req.encode("ascii"))
            await self._writer.drain()

            raw_hdr = await asyncio.wait_for(self._reader.readuntil(b"\r\n\r\n"), timeout=self._timeout_sec)
            hdr_lines = raw_hdr.decode("latin-1").split("\r\n")
            if not hdr_lines or " 101 " not in hdr_lines[0]:
                raise RuntimeError("Matter WS HTTP upgrade rejected")
            expected = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
            hdr_map = {
                k.strip().lower(): v.strip()
                for line in hdr_lines[1:]
                if ":" in line
                for k, v in [line.split(":", 1)]
            }
            if hdr_map.get("sec-websocket-accept") != expected:
                raise RuntimeError("Invalid Sec-WebSocket-Accept from matterjs-server")

            hello_raw = await asyncio.wait_for(self._recv_frame(), timeout=self._timeout_sec)
            hello = json.loads(hello_raw)
            raw_sdk = str(hello.get("sdk_version", ""))[:64]
            self._server_sdk_version = re.sub(r"[\x00-\x1f\x7f]", "", raw_sdk)
            self._server_schema_version = int(hello.get("schema_version", 0) or 0)
            self._connected = True
            self.last_error = ""
            return True
        except Exception as exc:
            self.last_error = str(exc)
            await self.async_disconnect()
            return False

    async def async_disconnect(self) -> None:
        self._connected = False
        if self._writer is not None:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
        self._writer = None
        self._reader = None

    async def _send_frame(self, text: str) -> None:
        assert self._writer is not None
        payload = text.encode("utf-8")
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytearray([0x81])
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
        self._writer.write(bytes(hdr) + masked)
        await self._writer.drain()

    async def _recv_frame(self) -> str:
        assert self._reader is not None
        chunks: list[bytes] = []
        while True:
            b1, b2 = await self._reader.readexactly(2)
            fin = bool(b1 & 0x80)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", await self._reader.readexactly(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", await self._reader.readexactly(8))[0]
            if ln > 2_097_152:
                raise RuntimeError("Matter WS frame exceeded 2 MiB safety cap")
            mkey = await self._reader.readexactly(4) if masked else b""
            data = await self._reader.readexactly(ln) if ln else b""
            if masked:
                data = bytes(b ^ mkey[i & 3] for i, b in enumerate(data))
            if opcode == 0x08:
                raise EOFError("Matter WS closed")
            if opcode == 0x09:
                continue
            if opcode == 0x0A:
                continue
            chunks.append(data)
            if fin:
                return b"".join(chunks).decode("utf-8", "replace")

    async def async_send_commands(
        self,
        entity_id: str,
        commands: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Send one or more allowlisted Matter commands to an allowlisted node."""
        target = self.get_target(entity_id)
        if target is None:
            raise PermissionError(f"Entity {entity_id} is not allowlisted for Matter Native dispatch")
        if not self._connected or self._writer is None or self._reader is None:
            self.fallback_to_universal_count += 1
            raise ConnectionError("Matter Native WebSocket is not connected")

        async with self._io_lock:
            self._msg_seq += 1
            mid = f"lf_{self._msg_seq}"
            payload = build_ws_invoke_payload(
                target,
                commands,
                message_id=mid,
                supports_batching=self.supports_batching,
            )
            await asyncio.wait_for(self._send_frame(json.dumps(payload)), timeout=self._timeout_sec)
            while True:
                raw = await asyncio.wait_for(self._recv_frame(), timeout=self._timeout_sec)
                msg = json.loads(raw)
                if msg.get("message_id") == mid:
                    if "error_code" in msg:
                        raise RuntimeError(f"Matter error {msg.get('error_code')}: {msg.get('details', '')}")
                    if payload["command"] == "batched_device_commands":
                        self.batched_invokes_sent += 1
                        self.batch_packets_saved += max(0, len(commands) - 1)
                    else:
                        self.single_invokes_sent += 1
                    return msg

    async def async_stop_all_transitions(self) -> int:
        """Send StopWithOnOff to all connected native targets (e.g. security preemption)."""
        if not self._connected:
            return 0
        stopped = 0
        for eid in list(self._targets):
            try:
                await self.async_send_commands(eid, [build_stop_command()])
                stopped += 1
            except Exception as exc:
                _LOGGER.debug("Failed StopWithOnOff on %s: %s", eid, exc)
        return stopped

    async def async_fetch_nodes(self) -> list[dict[str, Any]]:
        """Query read-only get_nodes snapshot from connected matterjs-server."""
        if not self._connected or self._writer is None or self._reader is None:
            raise ConnectionError("Matter Native WebSocket is not connected")
        async with self._io_lock:
            self._msg_seq += 1
            mid = f"lf_{self._msg_seq}"
            payload = {"message_id": mid, "command": "get_nodes"}
            await asyncio.wait_for(self._send_frame(json.dumps(payload)), timeout=self._timeout_sec)
            while True:
                raw = await asyncio.wait_for(self._recv_frame(), timeout=self._timeout_sec)
                msg = json.loads(raw)
                if msg.get("message_id") == mid:
                    if "error_code" in msg:
                        raise RuntimeError(f"Matter get_nodes error {msg.get('error_code')}")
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
        }
