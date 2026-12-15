"""Centralized, non-bypassable safety and photosensitive guardrails for LumenForge."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import time


def validate_finite_float(val: object, lo: float, hi: float, name: str) -> float:
    """Parse and bound a numeric input, rejecting NaN, Inf, and non-numeric values."""
    try:
        parsed = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for {name}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite value for {name}")
    return max(float(lo), min(float(hi), parsed))


@dataclass(frozen=True)
class GuardedFrame:
    """Brightness and transition output after photosensitive rate limiting."""

    brightness_pct: int
    transition_sec: float
    clamped: bool


class PhotosensitiveGuard:
    """Non-bypassable photosensitive safety limiter.

    Enforces a strict <= 2.5 Hz ceiling on high-contrast luminance transitions
    (delta >= 25% brightness in < 0.25s transition) per bulb and room-wide,
    keeping visual output safely below the 3-30 Hz photosensitive risk band.
    """

    def __init__(
        self,
        *,
        max_flash_hz: float = 2.5,
        high_contrast_delta_pct: float = 25.0,
        min_clamped_transition_sec: float = 0.25,
        max_damped_step_pct: int = 20,
        window_sec: float = 1.0,
        room_coalesce_sec: float = 0.025,
    ) -> None:
        self._max_flash_hz = max(0.5, min(2.5, float(max_flash_hz)))
        self._delta_threshold = max(10.0, float(high_contrast_delta_pct))
        self._min_clamped_transition_sec = max(0.25, float(min_clamped_transition_sec))
        self._max_damped_step_pct = max(5, min(20, int(max_damped_step_pct)))
        self._window_sec = max(0.5, float(window_sec))
        self._room_coalesce_sec = max(0.0, float(room_coalesce_sec))
        self._min_interval_sec = 1.0 / self._max_flash_hz
        self._max_events_per_window = max(1, int(math.floor(self._max_flash_hz * self._window_sec)))

        self._bulb_events: dict[str, deque[float]] = {}
        self._bulb_last_brightness: dict[str, int] = {}
        self._room_events: deque[float] = deque(maxlen=64)
        self._last_room_event_ts: float = -1.0

        self.clamped_frames: int = 0
        self.room_flash_events: int = 0
        self.per_bulb_flash_events: dict[str, int] = {}

    @property
    def max_flash_hz(self) -> float:
        return self._max_flash_hz

    def _prune(self, q: deque[float], now: float) -> None:
        cutoff = now - self._window_sec
        while q and q[0] < cutoff:
            q.popleft()

    def reset(self) -> None:
        """Reset transient tracking state at session boundaries."""
        self._bulb_events.clear()
        self._bulb_last_brightness.clear()
        self._room_events.clear()
        self._last_room_event_ts = -1.0

    def enforce(
        self,
        entity_id: str,
        target_brightness_pct: int,
        transition_sec: float,
        *,
        prev_brightness_pct: int | None = None,
        now: float | None = None,
    ) -> GuardedFrame:
        """Validate and clamp a target frame so photosensitive limits cannot be exceeded."""
        t = time.monotonic() if now is None else float(now)
        b_target = max(0, min(100, int(round(target_brightness_pct))))
        trans = max(0.0, min(10.0, float(transition_sec)))

        prev_b = prev_brightness_pct
        if prev_b is None:
            prev_b = self._bulb_last_brightness.get(entity_id)

        if prev_b is None:
            self._bulb_last_brightness[entity_id] = b_target
            return GuardedFrame(brightness_pct=b_target, transition_sec=trans, clamped=False)

        delta = abs(b_target - prev_b)
        is_high_contrast_flash = (
            delta >= self._delta_threshold and trans < self._min_clamped_transition_sec
        )

        if not is_high_contrast_flash:
            self._bulb_last_brightness[entity_id] = b_target
            return GuardedFrame(brightness_pct=b_target, transition_sec=trans, clamped=False)

        bulb_q = self._bulb_events.get(entity_id)
        if bulb_q is None:
            bulb_q = deque(maxlen=64)
            self._bulb_events[entity_id] = bulb_q

        self._prune(bulb_q, t)
        self._prune(self._room_events, t)

        bulb_exceeds = (
            len(bulb_q) >= self._max_events_per_window
            or (bool(bulb_q) and (t - bulb_q[-1]) < self._min_interval_sec)
        )

        # Simultaneous commands within room_coalesce_sec share one room-wide flash slot.
        same_room_pulse = (
            self._last_room_event_ts >= 0.0
            and (t - self._last_room_event_ts) <= self._room_coalesce_sec
        )
        room_exceeds = False
        if not same_room_pulse:
            room_exceeds = (
                len(self._room_events) >= self._max_events_per_window
                or (bool(self._room_events) and (t - self._room_events[-1]) < self._min_interval_sec)
            )

        if bulb_exceeds or room_exceeds:
            direction = 1 if b_target > prev_b else -1
            step = min(delta, self._max_damped_step_pct)
            damped_b = max(1 if b_target > 0 else 0, min(100, prev_b + direction * step))
            damped_trans = max(trans, self._min_clamped_transition_sec)
            self.clamped_frames += 1
            self._bulb_last_brightness[entity_id] = damped_b
            return GuardedFrame(brightness_pct=damped_b, transition_sec=damped_trans, clamped=True)

        bulb_q.append(t)
        self.per_bulb_flash_events[entity_id] = self.per_bulb_flash_events.get(entity_id, 0) + 1
        if not same_room_pulse:
            self._room_events.append(t)
            self._last_room_event_ts = t
            self.room_flash_events += 1

        self._bulb_last_brightness[entity_id] = b_target
        return GuardedFrame(brightness_pct=b_target, transition_sec=trans, clamped=False)

    def get_stats(self) -> dict[str, object]:
        """Return bounded photosensitive guardrail counters."""
        return {
            "max_flash_hz": self._max_flash_hz,
            "clamped_frames": self.clamped_frames,
            "room_flash_events": self.room_flash_events,
        }
