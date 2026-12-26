"""Input validation and optional damping of rapid light commands."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import time


def validate_finite_float(val: object, lo: float, hi: float, name: str) -> float:
    """Parse and bound a numeric input, rejecting bool, NaN, Inf, and non-numeric values."""
    if isinstance(val, bool):
        raise ValueError(f"Boolean not allowed for {name}")
    try:
        parsed = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric value for {name}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite value for {name}")
    return max(float(lo), min(float(hi), parsed))


@dataclass(frozen=True)
class GuardedFrame:
    """Brightness, transition, and optional color output after photosensitive rate limiting."""

    brightness_pct: int
    transition_sec: float
    clamped: bool
    clamped_hs_color: tuple[float, float] | None = None


class PhotosensitiveGuard:
    """Damp rapid contrast changes estimated from outgoing lamp commands.

    Thresholds describe command timing and color intent. Actual light output
    depends on the room, fixtures, and their transition behavior.
    """

    def __init__(
        self,
        *,
        enabled: bool = True,
        max_flash_hz: float = 2.5,
        high_contrast_delta_pct: float = 25.0,
        min_clamped_transition_sec: float = 0.30,
        max_damped_step_pct: int = 20,
        window_sec: float = 1.0,
        room_coalesce_sec: float = 0.025,
    ) -> None:
        self._enabled = bool(enabled)
        self._max_flash_hz = max(0.5, min(2.5, float(max_flash_hz)))
        self._delta_threshold = max(10.0, float(high_contrast_delta_pct))
        self._min_clamped_transition_sec = max(0.30, float(min_clamped_transition_sec))
        self._max_damped_step_pct = max(5, min(20, int(max_damped_step_pct)))
        self._window_sec = max(0.5, float(window_sec))
        self._room_coalesce_sec = max(0.0, float(room_coalesce_sec))
        self._min_interval_sec = 1.0 / self._max_flash_hz
        self._max_events_per_window = max(1, int(math.floor(self._max_flash_hz * self._window_sec)))

        self._bulb_events: dict[str, deque[float]] = {}
        self._bulb_last_brightness: dict[str, int] = {}
        self._bulb_b_window: dict[str, deque[tuple[float, int]]] = {}
        self._bulb_last_hs: dict[str, tuple[float, float]] = {}
        self._room_events: deque[float] = deque(maxlen=64)
        self._last_room_event_ts: float = -1.0

        self.clamped_frames: int = 0
        self.room_flash_events: int = 0
        self.per_bulb_flash_events: dict[str, int] = {}

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def max_flash_hz(self) -> float:
        return self._max_flash_hz

    def set_enabled(self, enabled: bool) -> bool:
        if self._enabled != bool(enabled):
            self._enabled = bool(enabled)
            self.reset()
        return self._enabled

    def _prune(self, q: deque[float], now: float) -> None:
        cutoff = now - self._window_sec
        while q and q[0] < cutoff:
            q.popleft()

    def reset(self) -> None:
        """Reset transient tracking state at session boundaries."""
        self._bulb_events.clear()
        self._bulb_last_brightness.clear()
        self._bulb_b_window.clear()
        self._bulb_last_hs.clear()
        self._room_events.clear()
        self._last_room_event_ts = -1.0

    @staticmethod
    def _hue_diff(h1: float, h2: float) -> float:
        return abs(((float(h1) - float(h2) + 180.0) % 360.0) - 180.0)

    @staticmethod
    def _step_hs(
        prev_hs: tuple[float, float], target_hs: tuple[float, float], max_hue_step: float = 28.0
    ) -> tuple[float, float]:
        h_old = float(prev_hs[0]) % 360.0
        s_old = float(prev_hs[1])
        h_new = float(target_hs[0]) % 360.0
        s_new = float(target_hs[1])
        dh = ((h_new - h_old + 180.0) % 360.0) - 180.0
        if abs(dh) > max_hue_step:
            dh = max_hue_step if dh > 0.0 else -max_hue_step
        h_out = (h_old + dh) % 360.0
        s_out = s_old + max(-15.0, min(15.0, s_new - s_old))
        return (round(h_out, 1), round(max(0.0, min(100.0, s_out)), 1))

    def enforce(
        self,
        entity_id: str,
        target_brightness_pct: int,
        transition_sec: float,
        *,
        hs_color: tuple[float, float] | None = None,
        prev_brightness_pct: int | None = None,
        now: float | None = None,
    ) -> GuardedFrame:
        """Validate and clamp a target frame when PhotosensitiveGuard is enabled."""
        t = time.monotonic() if now is None else float(now)
        b_target = max(0, min(100, int(round(target_brightness_pct))))
        trans = max(0.0, min(10.0, float(transition_sec)))
        clean_hs = (
            (round(float(hs_color[0]) % 360.0, 1), round(max(0.0, min(100.0, float(hs_color[1]))), 1))
            if hs_color is not None
            else None
        )

        if not self._enabled:
            return GuardedFrame(
                brightness_pct=b_target,
                transition_sec=trans,
                clamped=False,
                clamped_hs_color=clean_hs,
            )

        prev_b = prev_brightness_pct
        if prev_b is None:
            prev_b = self._bulb_last_brightness.get(entity_id)

        b_win = self._bulb_b_window.get(entity_id)
        if b_win is None:
            b_win = deque(maxlen=32)
            self._bulb_b_window[entity_id] = b_win
        win_cutoff = t - 0.40
        while b_win and b_win[0][0] < win_cutoff:
            b_win.popleft()

        prev_hs = self._bulb_last_hs.get(entity_id)

        if prev_b is None:
            self._bulb_last_brightness[entity_id] = b_target
            b_win.append((t, b_target))
            if clean_hs is not None:
                self._bulb_last_hs[entity_id] = clean_hs
            return GuardedFrame(
                brightness_pct=b_target,
                transition_sec=trans,
                clamped=False,
                clamped_hs_color=clean_hs,
            )

        step_delta = abs(b_target - prev_b)
        win_delta = max((abs(b_target - wb) for _, wb in b_win), default=0)
        effective_b_delta = max(step_delta, win_delta)
        is_high_contrast_flash = (
            effective_b_delta >= self._delta_threshold and trans < self._min_clamped_transition_sec
        )

        is_chromatic_flash = False
        if clean_hs is not None and prev_hs is not None and trans < self._min_clamped_transition_sec:
            h_new, s_new = clean_hs
            h_old, s_old = prev_hs
            hue_delta = self._hue_diff(h_new, h_old)
            red_involved = ((h_new <= 28.0 or h_new >= 332.0) and s_new >= 70.0) or (
                (h_old <= 28.0 or h_old >= 332.0) and s_old >= 70.0
            )
            if (hue_delta >= 60.0 and min(s_new, s_old) >= 65.0) or (
                red_involved and (hue_delta >= 35.0 or abs(s_new - s_old) >= 35.0)
            ):
                is_chromatic_flash = True

        if not (is_high_contrast_flash or is_chromatic_flash):
            self._bulb_last_brightness[entity_id] = b_target
            b_win.append((t, b_target))
            if clean_hs is not None:
                self._bulb_last_hs[entity_id] = clean_hs
            return GuardedFrame(
                brightness_pct=b_target,
                transition_sec=trans,
                clamped=False,
                clamped_hs_color=clean_hs,
            )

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
            step = min(step_delta, self._max_damped_step_pct)
            damped_b = max(1 if b_target > 0 else 0, min(100, prev_b + direction * step))
            damped_trans = max(trans, self._min_clamped_transition_sec)
            damped_hs = (
                self._step_hs(prev_hs, clean_hs)
                if (is_chromatic_flash and clean_hs is not None and prev_hs is not None)
                else clean_hs
            )
            self.clamped_frames += 1
            self._bulb_last_brightness[entity_id] = damped_b
            b_win.append((t, damped_b))
            if damped_hs is not None:
                self._bulb_last_hs[entity_id] = damped_hs
            return GuardedFrame(
                brightness_pct=damped_b,
                transition_sec=damped_trans,
                clamped=True,
                clamped_hs_color=damped_hs,
            )

        bulb_q.append(t)
        self.per_bulb_flash_events[entity_id] = self.per_bulb_flash_events.get(entity_id, 0) + 1
        if not same_room_pulse:
            self._room_events.append(t)
            self._last_room_event_ts = t
            self.room_flash_events += 1

        self._bulb_last_brightness[entity_id] = b_target
        b_win.append((t, b_target))
        if clean_hs is not None:
            self._bulb_last_hs[entity_id] = clean_hs
        return GuardedFrame(
            brightness_pct=b_target,
            transition_sec=trans,
            clamped=False,
            clamped_hs_color=clean_hs,
        )

    def get_stats(self) -> dict[str, object]:
        """Return bounded photosensitive guardrail counters."""
        return {
            "enabled": self._enabled,
            "max_flash_hz": self._max_flash_hz,
            "clamped_frames": self.clamped_frames,
            "room_flash_events": self.room_flash_events,
        }
