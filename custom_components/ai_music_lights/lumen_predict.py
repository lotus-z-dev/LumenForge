"""LumenPredict: perceptual OKLab delta-E filtering and Matter hardware transition quantization."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

from .lumen_render import hs_to_srgb, oklab_delta_e, srgb_to_oklab


@dataclass(frozen=True)
class OptimizedTarget:
    """Target decision emitted by PredictiveTransitionOptimizer."""

    entity_id: str
    hs_color: tuple[float, float]
    brightness_pct: int
    transition_sec: float
    is_fast_effect: bool
    suppressed: bool


class PredictiveTransitionOptimizer:
    """Suppress visually imperceptible updates and delegate smooth transitions to bulb MCUs."""

    def __init__(
        self,
        *,
        delta_e_threshold: float = 0.012,
        min_brightness_delta_pct: int = 2,
    ) -> None:
        self._delta_e_threshold = max(0.001, float(delta_e_threshold))
        self._min_b_delta = max(1, int(min_brightness_delta_pct))
        self._last_state: dict[str, tuple[tuple[float, float, float], int, float]] = {}

        self.evaluated_frames = 0
        self.suppressed_imperceptible = 0
        self.hardware_transitions_delegated = 0

    def reset(self) -> None:
        """Clear tracked per-bulb target history (e.g., on pause/stop/preempt)."""
        self._last_state.clear()

    def optimize_target(
        self,
        entity_id: str,
        hs_color: tuple[float, float],
        brightness_pct: int,
        transition_sec: float,
        *,
        is_fast_effect: bool = False,
        is_beat_accent: bool = False,
        force: bool = False,
        max_suppression_sec: float = float("inf"),
        now: float | None = None,
    ) -> OptimizedTarget:
        """Evaluate perceptual visibility of change and quantize transition duration to 0.1 s."""
        self.evaluated_frames += 1
        t = time.monotonic() if now is None else float(now)
        b_clamped = max(1, min(100, int(round(brightness_pct))))
        r, g, b = hs_to_srgb(hs_color[0], hs_color[1], v=b_clamped / 100.0)
        oklab = srgb_to_oklab(r, g, b)

        # Quantize transition time to native Matter ZCL 0.1s deciseconds (never round 0.25s down to 0.2s).
        raw_t = max(0.0, min(10.0, float(transition_sec)))
        q_trans = round(raw_t, 1)
        if raw_t >= 0.25 and q_trans < 0.3:
            q_trans = 0.3
        if q_trans >= 0.2:
            self.hardware_transitions_delegated += 1

        prev = self._last_state.get(entity_id)
        if prev is not None and not force and not is_beat_accent and not is_fast_effect:
            prev_lab, prev_b, prev_ts = prev
            de = oklab_delta_e(oklab, prev_lab)
            if (t - prev_ts < max_suppression_sec and de < self._delta_e_threshold
                    and abs(b_clamped - prev_b) < self._min_b_delta):
                self.suppressed_imperceptible += 1
                return OptimizedTarget(
                    entity_id=entity_id,
                    hs_color=hs_color,
                    brightness_pct=b_clamped,
                    transition_sec=q_trans,
                    is_fast_effect=is_fast_effect,
                    suppressed=True,
                )

        self._last_state[entity_id] = (oklab, b_clamped, t)
        return OptimizedTarget(
            entity_id=entity_id,
            hs_color=hs_color,
            brightness_pct=b_clamped,
            transition_sec=q_trans,
            is_fast_effect=is_fast_effect,
            suppressed=False,
        )

    def get_telemetry(self) -> dict[str, Any]:
        pct = (
            round((self.suppressed_imperceptible / float(self.evaluated_frames)) * 100.0, 1)
            if self.evaluated_frames > 0
            else 0.0
        )
        return {
            "evaluated_frames": self.evaluated_frames,
            "suppressed_imperceptible": self.suppressed_imperceptible,
            "suppression_pct": pct,
            "hardware_transitions_delegated": self.hardware_transitions_delegated,
        }
