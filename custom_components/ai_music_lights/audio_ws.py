"""Authenticated Home Assistant WebSocket API for zero-DB-bloat live DSP audio frames.

Zero-Trust invariants:
- Mandatory replay protection: non-empty ``session_id`` and monotonic ``seq >= 1`` required.
- Per-user rate limiting (enforced BEFORE beat latching) and per-user session LRU cap.
- Fail-closed ``is_active`` checks across ALL audio and admin WebSocket handlers.
- Strict type validation (rejecting booleans for integer/float fields) and fixed error strings.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
import re
import time
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, SPATIAL_MODES, WS_AUDIO_MAX_HZ, WS_AUDIO_TIMEOUT_SEC
from .effects import AudioFrame
from .lumen_guard import validate_finite_float

_ALLOWED_SOURCES = frozenset({"tab", "mic", "linux"})
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MAX_SESSIONS_PER_USER = 4
_ALLOWED_MSG_KEYS = frozenset({
    "id",
    "type",
    "bass",
    "mid",
    "high",
    "energy",
    "beat",
    "bpm",
    "next_beat_ms",
    "source",
    "source_ts_ms",
    "seq",
    "session_id",
    "confidence",
    "beat_phase",
    "downbeat",
    "beat_in_bar",
    "onset_strength",
    "spectral_centroid",
    "spectral_rolloff",
    "harmonic_change",
    "dominant_chroma",
    "section_change",
    "is_silent",
    "loudness",
})


def _validate_int_range(val: Any, lo: int, hi: int, name: str) -> int:
    if type(val) is not int:
        raise ValueError(f"Invalid {name} value")
    if val < lo or val > hi:
        raise ValueError(f"Out-of-range {name} value")
    return val


def validate_audio_frame(msg: dict[str, Any], now: float | None = None) -> AudioFrame:
    """Strictly validate and bound a client DSP telemetry packet (zero raw audio)."""
    extra_keys = set(msg.keys()) - _ALLOWED_MSG_KEYS
    if extra_keys:
        raise ValueError("Unexpected audio frame fields")

    bass = validate_finite_float(msg.get("bass", 0.0), 0.0, 1.0, "bass")
    mid = validate_finite_float(msg.get("mid", 0.0), 0.0, 1.0, "mid")
    high = validate_finite_float(msg.get("high", 0.0), 0.0, 1.0, "high")
    energy = validate_finite_float(msg.get("energy", 0.0), 0.0, 1.0, "energy")
    raw_beat = msg.get("beat", False)
    raw_downbeat = msg.get("downbeat", False)
    raw_silent = msg.get("is_silent", False)
    if not all(isinstance(v, bool) for v in (raw_beat, raw_downbeat, raw_silent)):
        raise ValueError("Invalid boolean audio flag")
    beat = raw_beat
    downbeat = raw_downbeat
    is_silent = raw_silent

    bpm = validate_finite_float(msg.get("bpm", 122.0), 40.0, 240.0, "bpm")
    next_beat_ms = validate_finite_float(msg.get("next_beat_ms", 0.0), 0.0, 2000.0, "next_beat_ms")
    confidence = validate_finite_float(msg.get("confidence", 0.0), 0.0, 1.0, "confidence")

    beat_phase = validate_finite_float(msg.get("beat_phase", 0.0), 0.0, 1.0, "beat_phase")
    beat_in_bar = _validate_int_range(msg.get("beat_in_bar", 0), 0, 3, "beat_in_bar")
    onset_strength = validate_finite_float(msg.get("onset_strength", 0.0), 0.0, 1.0, "onset_strength")
    spectral_centroid = validate_finite_float(
        msg.get("spectral_centroid", 0.0), 0.0, 1.0, "spectral_centroid"
    )
    spectral_rolloff = validate_finite_float(
        msg.get("spectral_rolloff", 0.0), 0.0, 1.0, "spectral_rolloff"
    )
    harmonic_change = validate_finite_float(msg.get("harmonic_change", 0.0), 0.0, 1.0, "harmonic_change")
    dominant_chroma = _validate_int_range(msg.get("dominant_chroma", 0), 0, 11, "dominant_chroma")
    section_change = validate_finite_float(msg.get("section_change", 0.0), 0.0, 1.0, "section_change")
    loudness = validate_finite_float(msg.get("loudness", 0.0), 0.0, 1.0, "loudness")

    raw_source_ts = msg.get("source_ts_ms")
    source_ts_ms: float | None = None
    if raw_source_ts is not None:
        source_ts_ms = validate_finite_float(raw_source_ts, 0.0, 1e14, "source_ts_ms")

    # Mandatory replay protection: seq >= 1 and non-empty session_id required.
    seq = _validate_int_range(msg.get("seq"), 1, 2_000_000_000, "seq")
    raw_session = msg.get("session_id")
    if not isinstance(raw_session, str):
        raise ValueError("Invalid session_id format")
    session_id = raw_session.strip()
    if not session_id or not _SESSION_ID_RE.match(session_id):
        raise ValueError("Invalid session_id format")

    raw_source = msg.get("source", "tab")
    if not isinstance(raw_source, str):
        raise ValueError("Unsupported audio source")
    source = raw_source.strip().lower()
    if source not in _ALLOWED_SOURCES:
        raise ValueError("Unsupported audio source")

    return AudioFrame(
        bass=bass,
        mid=mid,
        high=high,
        energy=energy,
        beat=beat,
        bpm=bpm,
        next_beat_ms=next_beat_ms,
        source=source,
        timestamp=time.monotonic() if now is None else now,
        source_ts_ms=source_ts_ms,
        seq=seq,
        session_id=session_id,
        confidence=confidence,
        beat_phase=beat_phase,
        downbeat=downbeat,
        beat_in_bar=beat_in_bar,
        onset_strength=onset_strength,
        spectral_centroid=spectral_centroid,
        spectral_rolloff=spectral_rolloff,
        harmonic_change=harmonic_change,
        dominant_chroma=dominant_chroma,
        section_change=section_change,
        is_silent=is_silent,
        loudness=loudness,
    )


class AudioFrameStore:
    """In-memory per-user rate-capped audio telemetry store with mandatory replay protection."""

    def __init__(
        self,
        max_hz: float = WS_AUDIO_MAX_HZ,
        timeout_sec: float = WS_AUDIO_TIMEOUT_SEC,
        beat_latch_ttl_sec: float = 0.35,
    ) -> None:
        self._min_interval = 1.0 / max(1.0, float(max_hz))
        self._timeout_sec = float(timeout_sec)
        self._beat_latch_ttl_sec = max(0.05, float(beat_latch_ttl_sec))
        self._latest: AudioFrame | None = None
        self._last_accept_by_user: dict[str, float] = {}
        self._pending_beat_until = 0.0
        self._pending_downbeat_until = 0.0
        self._user_sessions: dict[str, OrderedDict[str, int]] = {}
        self.accepted_frames = 0
        self.rate_dropped_frames = 0
        self.latched_beats = 0
        self.replay_rejected_frames = 0

    def ingest(self, msg: dict[str, Any], now: float | None = None, *, user_id: str = "") -> bool:
        """Validate, enforce mandatory replay & per-user rate caps, then store DSP frame."""
        t = time.monotonic() if now is None else now
        frame = validate_audio_frame(msg, now=t)

        # Replay protection scoped per user (no cross-user eviction).
        uid_key = str(user_id or "").strip() or "_anonymous_"
        user_map = self._user_sessions.setdefault(uid_key, OrderedDict())
        last_seq = user_map.get(frame.session_id, 0)
        if frame.seq <= last_seq:
            self.replay_rejected_frames += 1
            raise ValueError("Stale or replayed audio frame sequence")
        user_map[frame.session_id] = frame.seq
        user_map.move_to_end(frame.session_id)
        while len(user_map) > _MAX_SESSIONS_PER_USER:
            user_map.popitem(last=False)

        # Enforce per-user rate limit BEFORE mutating beat latches or _latest.
        last_ts = self._last_accept_by_user.get(uid_key, float("-inf"))
        if (t - last_ts) < self._min_interval:
            self.rate_dropped_frames += 1
            return False

        self._last_accept_by_user[uid_key] = t
        if frame.beat:
            self._pending_beat_until = max(self._pending_beat_until, t + self._beat_latch_ttl_sec)
            self.latched_beats += 1
        if frame.downbeat:
            self._pending_downbeat_until = max(
                self._pending_downbeat_until, t + self._beat_latch_ttl_sec
            )
        self._latest = frame
        self.accepted_frames += 1
        return True

    def clear_playback(self) -> None:
        """Discard audio from the previous show while retaining replay protection."""
        self._latest = None
        self._pending_beat_until = 0.0
        self._pending_downbeat_until = 0.0

    def get_active_frame(
        self, now: float | None = None, *, consume_beat: bool = False
    ) -> AudioFrame | None:
        """Return latest fresh frame (< 2.5s old), preserving latched beat & downbeat events."""
        if self._latest is None:
            return None
        t = time.monotonic() if now is None else now
        if (t - self._latest.timestamp) > self._timeout_sec:
            return None

        latched_beat = t <= self._pending_beat_until
        latched_downbeat = t <= self._pending_downbeat_until
        frame = self._latest
        has_beat = latched_beat or frame.beat
        has_downbeat = latched_downbeat or frame.downbeat
        if (has_beat and not frame.beat) or (has_downbeat and not frame.downbeat):
            frame = replace(frame, beat=has_beat, downbeat=has_downbeat)

        if consume_beat and (has_beat or has_downbeat):
            self._pending_beat_until = 0.0
            self._pending_downbeat_until = 0.0
            if self._latest.beat or self._latest.downbeat:
                self._latest = replace(self._latest, beat=False, downbeat=False)
        return frame


def _is_active_user(user: Any) -> bool:
    return bool(user is not None and getattr(user, "is_active", False) is True)


def is_authorized_audio_user(connection: Any, runtime: Any) -> bool:
    """Allow active authenticated HA admins or explicitly allowlisted audio users."""
    user = getattr(connection, "user", None)
    if not _is_active_user(user):
        return False
    uid = str(getattr(user, "id", "") or "").strip()
    if not uid:
        return False
    if getattr(user, "is_admin", False) is True:
        return True
    allowed = getattr(runtime, "audio_allowed_users", set())
    return bool(allowed and uid in allowed)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/audio_frame",
        vol.Required("bass"): vol.Any(int, float),
        vol.Required("mid"): vol.Any(int, float),
        vol.Required("high"): vol.Any(int, float),
        vol.Required("seq"): int,
        vol.Required("session_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("energy", default=0.0): vol.Any(int, float),
        vol.Optional("beat", default=False): bool,
        vol.Optional("bpm", default=122.0): vol.Any(int, float),
        vol.Optional("next_beat_ms", default=0.0): vol.Any(int, float),
        vol.Optional("source", default="tab"): vol.In(_ALLOWED_SOURCES),
        vol.Optional("source_ts_ms"): vol.Any(int, float),
        vol.Optional("confidence", default=0.0): vol.Any(int, float),
        vol.Optional("beat_phase", default=0.0): vol.Any(int, float),
        vol.Optional("downbeat", default=False): bool,
        vol.Optional("beat_in_bar", default=0): int,
        vol.Optional("onset_strength", default=0.0): vol.Any(int, float),
        vol.Optional("spectral_centroid", default=0.0): vol.Any(int, float),
        vol.Optional("spectral_rolloff", default=0.0): vol.Any(int, float),
        vol.Optional("harmonic_change", default=0.0): vol.Any(int, float),
        vol.Optional("dominant_chroma", default=0): int,
        vol.Optional("section_change", default=0.0): vol.Any(int, float),
        vol.Optional("is_silent", default=False): bool,
        vol.Optional("loudness", default=0.0): vol.Any(int, float),
    }
)
@callback
def ws_audio_frame(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Ingest one bounded local DSP frame over Home Assistant WebSocket (least-privilege auth)."""
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        connection.send_error(msg["id"], "not_ready", "AI Music Lights runtime not active")
        return
    if not is_authorized_audio_user(connection, runtime):
        connection.send_error(msg["id"], "unauthorized", "User is not authorized to stream audio telemetry")
        return
    try:
        uid = str(getattr(connection.user, "id", "") or "").strip()
        accepted = runtime.audio_store.ingest(msg, user_id=uid)
        if accepted:
            frame = runtime.audio_store.get_active_frame()
            if frame is not None:
                runtime.notify_audio_event(
                    is_beat=frame.beat or frame.downbeat,
                    onset_strength=frame.onset_strength,
                )
        connection.send_result(msg["id"], {"accepted": accepted})
    except ValueError:
        connection.send_error(msg["id"], "invalid_frame", "Invalid audio frame payload")


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/telemetry"})
@callback
def ws_telemetry(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return live Matter Hyper-Scheduler & choreography telemetry (active admin only)."""
    if not _is_active_user(getattr(connection, "user", None)):
        connection.send_error(msg["id"], "unauthorized", "Active administrator account required")
        return
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        connection.send_error(msg["id"], "not_ready", "AI Music Lights runtime not active")
        return
    connection.send_result(msg["id"], runtime.get_telemetry_snapshot())


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/export_diagnostics"})
@callback
def ws_export_diagnostics(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Export anonymized hardware compatibility matrix & local diagnostics (active admin only)."""
    if not _is_active_user(getattr(connection, "user", None)):
        connection.send_error(msg["id"], "unauthorized", "Active administrator account required")
        return
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        connection.send_error(msg["id"], "not_ready", "AI Music Lights runtime not active")
        return
    connection.send_result(msg["id"], runtime.get_anonymized_diagnostics())


_ws_async_response = getattr(websocket_api, "async_response", lambda fn: fn)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_light_layout",
        vol.Optional("light_order"): vol.All([vol.All(str, vol.Length(min=1, max=128))], vol.Length(max=64)),
        vol.Optional("light_groups"): vol.All(
            {vol.All(str, vol.Length(min=1, max=128)): vol.All(str, vol.Length(min=0, max=32))},
            vol.Length(max=64),
        ),
        vol.Optional("group_order"): vol.All([vol.All(str, vol.Length(min=1, max=32))], vol.Length(max=16)),
        vol.Optional("spatial_mode"): vol.In(SPATIAL_MODES),
    }
)
@_ws_async_response
async def ws_set_light_layout(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Update and persist light numbering/order, custom groups, and spatial mode (active admin only)."""
    if not _is_active_user(getattr(connection, "user", None)):
        connection.send_error(msg["id"], "unauthorized", "Active administrator account required")
        return
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        connection.send_error(msg["id"], "not_ready", "AI Music Lights runtime not active")
        return
    try:
        layout = await runtime.async_update_light_layout(
            light_order=msg.get("light_order"),
            light_groups=msg.get("light_groups"),
            group_order=msg.get("group_order"),
            spatial_mode=msg.get("spatial_mode"),
        )
        connection.send_result(msg["id"], layout)
    except ValueError:
        connection.send_error(msg["id"], "invalid_layout", "Invalid light layout payload")


def async_register_ws_commands(hass: HomeAssistant) -> None:
    """Register WebSocket commands once per Home Assistant instance."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("ws_registered"):
        return
    websocket_api.async_register_command(hass, ws_audio_frame)
    websocket_api.async_register_command(hass, ws_telemetry)
    websocket_api.async_register_command(hass, ws_export_diagnostics)
    websocket_api.async_register_command(hass, ws_set_light_layout)
    domain_data["ws_registered"] = True
