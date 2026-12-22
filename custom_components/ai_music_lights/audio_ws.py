"""Authenticated Home Assistant WebSocket API for zero-DB-bloat live DSP audio frames."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
import re
import time
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, WS_AUDIO_MAX_HZ, WS_AUDIO_TIMEOUT_SEC
from .effects import AudioFrame
from .lumen_guard import validate_finite_float

_ALLOWED_SOURCES = frozenset({"tab", "mic", "linux"})
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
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
    if isinstance(val, bool):
        raise ValueError(f"Invalid {name} value")
    try:
        iv = int(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {name} value") from exc
    if iv < lo or iv > hi:
        raise ValueError(f"Out-of-range {name} value")
    return iv


def validate_audio_frame(msg: dict[str, Any], now: float | None = None) -> AudioFrame:
    """Strictly validate and bound a client DSP telemetry packet (zero raw audio)."""
    extra_keys = set(msg.keys()) - _ALLOWED_MSG_KEYS
    if extra_keys:
        raise ValueError(f"Unexpected audio frame fields: {sorted(extra_keys)}")

    bass = validate_finite_float(msg.get("bass", 0.0), 0.0, 1.0, "bass")
    mid = validate_finite_float(msg.get("mid", 0.0), 0.0, 1.0, "mid")
    high = validate_finite_float(msg.get("high", 0.0), 0.0, 1.0, "high")
    energy = validate_finite_float(msg.get("energy", 0.0), 0.0, 1.0, "energy")
    beat = bool(msg.get("beat", False))
    bpm = validate_finite_float(msg.get("bpm", 122.0), 40.0, 240.0, "bpm")
    next_beat_ms = validate_finite_float(msg.get("next_beat_ms", 0.0), 0.0, 2000.0, "next_beat_ms")
    confidence = validate_finite_float(msg.get("confidence", 0.0), 0.0, 1.0, "confidence")

    beat_phase = validate_finite_float(msg.get("beat_phase", 0.0), 0.0, 1.0, "beat_phase")
    downbeat = bool(msg.get("downbeat", False))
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
    is_silent = bool(msg.get("is_silent", False))
    loudness = validate_finite_float(msg.get("loudness", 0.0), 0.0, 1.0, "loudness")

    raw_source_ts = msg.get("source_ts_ms")
    source_ts_ms: float | None = None
    if raw_source_ts is not None:
        source_ts_ms = validate_finite_float(raw_source_ts, 0.0, 1e14, "source_ts_ms")

    raw_seq = msg.get("seq", 0)
    try:
        seq = int(raw_seq)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid seq value") from exc
    if seq < 0 or seq > 2_000_000_000:
        raise ValueError("Out-of-range seq value")

    session_id = str(msg.get("session_id", "")).strip()
    if session_id and not _SESSION_ID_RE.match(session_id):
        raise ValueError("Invalid session_id format")

    source = str(msg.get("source", "tab")).strip().lower()
    if source not in _ALLOWED_SOURCES:
        raise ValueError(f"Unsupported audio source: {source}")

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
    """In-memory rate-capped audio telemetry store with zero-loss beat & downbeat latching."""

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
        self._last_accept_ts = float("-inf")
        self._pending_beat_until = 0.0
        self._pending_downbeat_until = 0.0
        self._session_sequences: OrderedDict[tuple[str, str], int] = OrderedDict()
        self.accepted_frames = 0
        self.rate_dropped_frames = 0
        self.latched_beats = 0
        self.replay_rejected_frames = 0

    def ingest(self, msg: dict[str, Any], now: float | None = None, *, user_id: str = "") -> bool:
        """Validate and store latest DSP frame within 20 Hz cap without ever dropping beat events."""
        t = time.monotonic() if now is None else now
        frame = validate_audio_frame(msg, now=t)

        if frame.session_id and frame.seq > 0:
            session_key = (user_id, frame.session_id)
            if frame.seq <= self._session_sequences.get(session_key, 0):
                self.replay_rejected_frames += 1
                raise ValueError("Stale or replayed audio frame sequence")
            self._session_sequences[session_key] = frame.seq
            self._session_sequences.move_to_end(session_key)
            if len(self._session_sequences) > 256:
                self._session_sequences.popitem(last=False)

        # Always latch beat and downbeat events even if the scalar payload hits the 20 Hz rate cap.
        if frame.beat:
            self._pending_beat_until = max(self._pending_beat_until, t + self._beat_latch_ttl_sec)
            self.latched_beats += 1
        if frame.downbeat:
            self._pending_downbeat_until = max(
                self._pending_downbeat_until, t + self._beat_latch_ttl_sec
            )

        if (t - self._last_accept_ts) < self._min_interval:
            self.rate_dropped_frames += 1
            return False

        self._last_accept_ts = t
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


def is_authorized_audio_user(connection: Any, runtime: Any) -> bool:
    """Allow authenticated HA admins or explicitly allowlisted least-privilege audio users."""
    user = getattr(connection, "user", None)
    if user is None:
        return False
    if getattr(user, "is_active", True) is False:
        return False
    if getattr(user, "is_admin", False):
        return True
    allowed = getattr(runtime, "audio_allowed_users", set())
    if not allowed:
        return False
    uid = str(getattr(user, "id", "") or "").strip()
    return bool(uid and uid in allowed)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/audio_frame",
        vol.Required("bass"): vol.Coerce(float),
        vol.Required("mid"): vol.Coerce(float),
        vol.Required("high"): vol.Coerce(float),
        vol.Optional("energy", default=0.0): vol.Coerce(float),
        vol.Optional("beat", default=False): bool,
        vol.Optional("bpm", default=122.0): vol.Coerce(float),
        vol.Optional("next_beat_ms", default=0.0): vol.Coerce(float),
        vol.Optional("source", default="tab"): str,
        vol.Optional("source_ts_ms"): vol.Coerce(float),
        vol.Optional("seq", default=0): vol.Coerce(int),
        vol.Optional("session_id", default=""): str,
        vol.Optional("confidence", default=0.0): vol.Coerce(float),
        vol.Optional("beat_phase", default=0.0): vol.Coerce(float),
        vol.Optional("downbeat", default=False): bool,
        vol.Optional("beat_in_bar", default=0): vol.Coerce(int),
        vol.Optional("onset_strength", default=0.0): vol.Coerce(float),
        vol.Optional("spectral_centroid", default=0.0): vol.Coerce(float),
        vol.Optional("spectral_rolloff", default=0.0): vol.Coerce(float),
        vol.Optional("harmonic_change", default=0.0): vol.Coerce(float),
        vol.Optional("dominant_chroma", default=0): vol.Coerce(int),
        vol.Optional("section_change", default=0.0): vol.Coerce(float),
        vol.Optional("is_silent", default=False): bool,
        vol.Optional("loudness", default=0.0): vol.Coerce(float),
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
        accepted = runtime.audio_store.ingest(msg, user_id=connection.user.id)
        if accepted:
            frame = runtime.audio_store.get_active_frame()
            if frame is not None:
                runtime.notify_audio_event(
                    is_beat=frame.beat or frame.downbeat,
                    onset_strength=frame.onset_strength,
                )
        connection.send_result(msg["id"], {"accepted": accepted})
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_frame", str(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/telemetry"})
@callback
def ws_telemetry(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return live Matter Hyper-Scheduler & choreography telemetry."""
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
    """Export anonymized hardware compatibility matrix & local diagnostics (admin only, manual)."""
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
        vol.Optional("light_order"): [str],
        vol.Optional("light_groups"): {str: str},
        vol.Optional("group_order"): [str],
        vol.Optional("spatial_mode"): str,
    }
)
@_ws_async_response
async def ws_set_light_layout(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Update and persist light numbering/order, custom groups, and spatial mode (admin only)."""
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
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_layout", str(exc))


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
