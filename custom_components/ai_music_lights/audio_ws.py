"""Authenticated Home Assistant WebSocket API for zero-DB-bloat live DSP audio frames and telemetry."""

from __future__ import annotations

import math
import time
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, WS_AUDIO_MAX_HZ, WS_AUDIO_TIMEOUT_SEC
from .effects import AudioFrame

_ALLOWED_SOURCES = frozenset({"tab", "mic", "linux"})


def validate_audio_frame(msg: dict[str, Any], now: float | None = None) -> AudioFrame:
    """Strictly validate and bound a client DSP telemetry packet (zero raw audio)."""
    def _unit_float(key: str) -> float:
        val = float(msg.get(key, 0.0))
        if not math.isfinite(val):
            raise ValueError(f"Non-finite value for {key}")
        return max(0.0, min(1.0, val))

    bass = _unit_float("bass")
    mid = _unit_float("mid")
    high = _unit_float("high")
    energy = _unit_float("energy")
    beat = bool(msg.get("beat", False))

    bpm = float(msg.get("bpm", 122.0))
    if not math.isfinite(bpm):
        raise ValueError("Non-finite bpm")
    bpm = max(40.0, min(240.0, bpm))

    next_beat_ms = float(msg.get("next_beat_ms", 0.0))
    if not math.isfinite(next_beat_ms):
        raise ValueError("Non-finite next_beat_ms")
    next_beat_ms = max(0.0, min(2000.0, next_beat_ms))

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
    )


class AudioFrameStore:
    """In-memory rate-capped audio telemetry store (ZERO SQLite Recorder writes)."""

    def __init__(
        self,
        max_hz: float = WS_AUDIO_MAX_HZ,
        timeout_sec: float = WS_AUDIO_TIMEOUT_SEC,
    ) -> None:
        self._min_interval = 1.0 / max(1.0, float(max_hz))
        self._timeout_sec = float(timeout_sec)
        self._latest: AudioFrame | None = None
        self._last_accept_ts = 0.0
        self.accepted_frames = 0
        self.rate_dropped_frames = 0

    def ingest(self, msg: dict[str, Any], now: float | None = None) -> bool:
        """Validate and store latest DSP frame unconditionally within the 20 Hz rate cap."""
        t = time.monotonic() if now is None else now
        frame = validate_audio_frame(msg, now=t)
        if (t - self._last_accept_ts) < self._min_interval:
            self.rate_dropped_frames += 1
            return False
        self._last_accept_ts = t
        self._latest = frame
        self.accepted_frames += 1
        return True

    def get_active_frame(self, now: float | None = None) -> AudioFrame | None:
        """Return latest frame if fresh (< 2.5s old), else None."""
        if self._latest is None:
            return None
        t = time.monotonic() if now is None else now
        if (t - self._latest.timestamp) > self._timeout_sec:
            return None
        return self._latest


@websocket_api.require_admin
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
    }
)
@callback
def ws_audio_frame(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Ingest one 6-float local DSP frame over the authenticated HA WebSocket."""
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        connection.send_error(msg["id"], "not_ready", "AI Music Lights runtime not active")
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
