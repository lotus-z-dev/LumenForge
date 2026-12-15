"""LumenAdaptive: dynamic load/resource governor strictly preserving security & sync.

Priority order under pressure (non-negotiable):
1. Security (NIX-SOC preemption, auth, SSRF, and the configured limiter are independent of profile)
2. System stability (bounded memory, HA/Matter responsiveness)
3. Music synchronization (LumenClock & beat alignment)
4. Visual smoothness (MCU transitions & delta suppression)
5. Artistic fidelity
6. Optional functions (local Ollama AI director suspended first under pressure)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PERF_PROFILES: tuple[str, ...] = ("eco", "balanced", "quality", "adaptive")


@dataclass(frozen=True)
class ResourceTelemetry:
    cpu_pct: float = 0.0
    mem_pct: float = 0.0
    event_loop_lag_ms: float = 0.0
    matter_p95_ms: float = 40.0
    error_rate_pct: float = 0.0
    ha_available: bool = True
    matter_available: bool = True
    is_active: bool = False


@dataclass(frozen=True)
class AdaptiveDecision:
    profile: str
    tick_scale: float
    suspend_ollama: bool
    degradation_level: int  # 0=full, 1=mild, 2=moderate, 3=critical_preserve_security
    reason: str
    security_intact: bool = True


class LumenAdaptiveGovernor:
    """Zero-idle-polling governor adapting non-essential load cleanly under pressure."""

    def __init__(self, profile: str = "adaptive") -> None:
        self._profile = profile if profile in PERF_PROFILES else "adaptive"
        self._last_decision = AdaptiveDecision(
            profile=self._profile,
            tick_scale=1.0,
            suspend_ollama=False,
            degradation_level=0,
            reason="nominal",
            security_intact=True,
        )

    @property
    def profile(self) -> str:
        return self._profile

    def set_profile(self, profile: str) -> str:
        if profile in PERF_PROFILES:
            self._profile = profile
        return self._profile

    def evaluate(self, metrics: ResourceTelemetry) -> AdaptiveDecision:
        """Compute current resource scaling while guaranteeing security_intact == True."""
        if not metrics.is_active:
            self._last_decision = AdaptiveDecision(
                profile=self._profile,
                tick_scale=0.5 if self._profile == "eco" else 1.0,
                suspend_ollama=True,
                degradation_level=0,
                reason="idle_minimal_wakeup",
                security_intact=True,
            )
            return self._last_decision

        # Static user-selected profile baselines
        if self._profile == "eco":
            base_scale = 0.65
            base_suspend_ai = True
        elif self._profile == "balanced":
            base_scale = 0.85
            base_suspend_ai = False
        elif self._profile == "quality":
            # Quality maximizes visual cadence, NEVER bypassing security!
            base_scale = 1.0
            base_suspend_ai = False
        else:
            base_scale = 1.0
            base_suspend_ai = False

        # Dynamic pressure sheds optional AI first, then trims non-essential cadence cleanly.
        severe = (
            metrics.cpu_pct >= 88.0
            or metrics.mem_pct >= 88.0
            or metrics.event_loop_lag_ms >= 80.0
            or metrics.error_rate_pct >= 20.0
            or not metrics.ha_available
        )
        moderate = (
            metrics.cpu_pct >= 72.0
            or metrics.mem_pct >= 75.0
            or metrics.event_loop_lag_ms >= 35.0
            or metrics.matter_p95_ms >= 180.0
            or not metrics.matter_available
        )

        if severe:
            dec = AdaptiveDecision(
                profile=self._profile,
                tick_scale=min(base_scale, 0.50),
                suspend_ollama=True,
                degradation_level=3,
                reason="severe_load_shed_optional_ai_and_rate",
                security_intact=True,
            )
        elif moderate:
            dec = AdaptiveDecision(
                profile=self._profile,
                tick_scale=min(base_scale, 0.72),
                suspend_ollama=True,
                degradation_level=2,
                reason="moderate_load_shed_optional_ai",
                security_intact=True,
            )
        else:
            dec = AdaptiveDecision(
                profile=self._profile,
                tick_scale=base_scale,
                suspend_ollama=base_suspend_ai,
                degradation_level=0 if base_scale == 1.0 else 1,
                reason="nominal",
                security_intact=True,
            )

        self._last_decision = dec
        return dec

    def get_telemetry(self) -> dict[str, Any]:
        d = self._last_decision
        return {
            "profile": d.profile,
            "tick_scale": d.tick_scale,
            "suspend_ollama": d.suspend_ollama,
            "degradation_level": d.degradation_level,
            "reason": d.reason,
            "security_intact": d.security_intact,
        }
