"""Authenticated Home Assistant WebSocket API for zero-DB-bloat live DSP audio frames."""

from __future__ import annotations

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
})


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
    )


class AudioFrameStore:
    """In-memory rate-capped audio telemetry store with zero-loss beat latching."""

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
        self._last_accept_ts = 0.0
        self._pending_beat_until = 0.0
        self._last_session_id = ""
        self._last_seq = 0
        self.accepted_frames = 0
        self.rate_dropped_frames = 0
        self.latched_beats = 0
        self.replay_rejected_frames = 0

    def ingest(self, msg: dict[str, Any], now: float | None = None) -> bool:
        """Validate and store latest DSP frame within 20 Hz cap without ever dropping beat events."""
        t = time.monotonic() if now is None else now
        frame = validate_audio_frame(msg, now=t)

        if frame.session_id and frame.seq > 0:
            if frame.session_id == self._last_session_id and frame.seq <= self._last_seq:
                self.replay_rejected_frames += 1
                raise ValueError("Stale or replayed audio frame sequence")
            self._last_session_id = frame.session_id
            self._last_seq = frame.seq

        # Always latch beat events even if the scalar energy payload hits the 20 Hz rate cap!
        if frame.beat:
            self._pending_beat_until = max(self._pending_beat_until, t + self._beat_latch_ttl_sec)
            self.latched_beats += 1

        if (t - self._last_accept_ts) < self._min_interval:
            self.rate_dropped_frames += 1
            if frame.beat and self._latest is not None:
                self._latest = AudioFrame(
                    bass=max(self._latest.bass, frame.bass),
                    mid=self._latest.mid,
                    high=self._latest.high,
                    energy=max(self._latest.energy, frame.energy),
                    beat=True,
                    bpm=frame.bpm,
                    next_beat_ms=frame.next_beat_ms,
                    source=frame.source,
                    timestamp=t,
                    source_ts_ms=frame.source_ts_ms,
                    seq=frame.seq or self._latest.seq,
                    session_id=frame.session_id or self._latest.session_id,
                    confidence=frame.confidence,
                )
            return False

        self._last_accept_ts = t
        self._latest = frame
        self.accepted_frames += 1
        return True

    def get_active_frame(
        self, now: float | None = None, *, consume_beat: bool = False
    ) -> AudioFrame | None:
        """Return latest fresh frame (< 2.5s old), preserving latched beat events."""
        if self._latest is None:
            return None
        t = time.monotonic() if now is None else now
        if (t - self._latest.timestamp) > self._timeout_sec:
            return None

        latched = t <= self._pending_beat_until
        frame = self._latest
        has_beat = latched or frame.beat
        if has_beat and not frame.beat:
            frame = AudioFrame(
                bass=frame.bass,
                mid=frame.mid,
                high=frame.high,
                energy=frame.energy,
                beat=True,
                bpm=frame.bpm,
                next_beat_ms=frame.next_beat_ms,
                source=frame.source,
                timestamp=frame.timestamp,
                source_ts_ms=frame.source_ts_ms,
                seq=frame.seq,
                session_id=frame.session_id,
                confidence=frame.confidence,
            )
        if consume_beat and has_beat:
            self._pending_beat_until = 0.0
            if self._latest.beat:
                self._latest = AudioFrame(
                    bass=self._latest.bass,
                    mid=self._latest.mid,
                    high=self._latest.high,
                    energy=self._latest.energy,
                    beat=False,
                    bpm=self._latest.bpm,
                    next_beat_ms=self._latest.next_beat_ms,
                    source=self._latest.source,
                    timestamp=self._latest.timestamp,
                    source_ts_ms=self._latest.source_ts_ms,
                    seq=self._latest.seq,
                    session_id=self._latest.session_id,
                    confidence=self._latest.confidence,
                )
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
    uname = str(getattr(user, "name", "") or "").strip()
    return (uid in allowed) or (uname in allowed)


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
        accepted = runtime.audio_store.ingest(msg)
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


def async_register_ws_commands(hass: HomeAssistant) -> None:
    """Register WebSocket commands once per Home Assistant instance."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("ws_registered"):
        return
    websocket_api.async_register_command(hass, ws_audio_frame)
    websocket_api.async_register_command(hass, ws_telemetry)
    domain_data["ws_registered"] = True
