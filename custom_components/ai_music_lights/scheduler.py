"""Matter Hyper-Scheduler: latest-wins mailboxes, per-bulb AIMD, deadlines, and honest metrics."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import logging
import math
import time
from typing import Any
import uuid

from .capabilities import LightCapability, SentLightState, build_service_payload, inspect_light_capability
from .lumen_guard import PhotosensitiveGuard

_LOGGER = logging.getLogger(__name__)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile from an already-sorted list."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (max(0.0, min(100.0, pct)) / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return sorted_vals[lo]
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


class GlobalTokenBucket:
    """Async token bucket protecting the Matter bridge (matter-js) and 2.4 GHz radio from bursts."""

    def __init__(
        self,
        rate_per_sec: float = 28.0,
        burst: float | None = None,
        *,
        min_spacing_sec: float = 0.0,
    ) -> None:
        self._rate = max(4.0, float(rate_per_sec))
        self._effective_rate = self._rate
        self._capacity = float(burst if burst is not None else max(1.0, min(1.5, self._rate * 0.10)))
        self._tokens = self._capacity
        self._last_refill = time.monotonic()
        self._min_spacing_sec = max(0.0, float(min_spacing_sec))
        self._last_grant_ts = 0.0
        self._lock = asyncio.Lock()

    @property
    def rate_per_sec(self) -> float:
        return self._rate

    @property
    def effective_rate_per_sec(self) -> float:
        return self._effective_rate

    @property
    def burst_capacity(self) -> float:
        return self._capacity

    def set_rate(self, rate_per_sec: float) -> None:
        self._rate = max(4.0, float(rate_per_sec))
        self._effective_rate = min(self._effective_rate, self._rate) if self._effective_rate > 0 else self._rate
        self._capacity = max(1.0, min(1.5, self._rate * 0.10))
        self._tokens = min(self._tokens, self._capacity)

    def set_effective_cap(self, max_rate_per_sec: float) -> None:
        """Apply a hardware-safe radio ceiling without mutating the user's configured budget."""
        self._effective_rate = max(2.0, min(self._rate, float(max_rate_per_sec)))

    def refund(self, tokens: float = 1.0) -> None:
        """Return a reservation that never resulted in a dispatch."""
        self._tokens = min(self._capacity, self._tokens + tokens)

    def debit(self, tokens: float = 1.0) -> None:
        """Account for extra Matter wire invokes (e.g. dual-cluster Universal Mode) without sleeping."""
        self._tokens = max(-self._capacity, self._tokens - max(0.0, float(tokens)))

    async def acquire(self, tokens: float = 1.0) -> None:
        while True:
            wait_sec = 0.0
            async with self._lock:
                now = time.monotonic()
                rate = max(2.0, min(self._rate, self._effective_rate))
                elapsed = max(0.0, now - self._last_refill)
                self._tokens = min(self._capacity, self._tokens + elapsed * rate)
                self._last_refill = now
                spacing_wait = (
                    (self._last_grant_ts + self._min_spacing_sec) - now
                    if self._min_spacing_sec > 0.0 and self._last_grant_ts > 0.0
                    else 0.0
                )
                if self._tokens >= tokens and spacing_wait <= 0.0005:
                    self._tokens -= tokens
                    self._last_grant_ts = now
                    return
                token_wait = ((tokens - self._tokens) / rate) if self._tokens < tokens else 0.0
                wait_sec = max(token_wait, spacing_wait)
            await asyncio.sleep(min(0.25, max(0.005, wait_sec)))


@dataclass
class EffectTrace:
    """Bounded, in-memory observations for one administrator-selected light."""

    entity_id: str
    active: bool = True
    stages: dict[str, dict[str, Any]] = field(default_factory=dict)

    def record(self, stage: str, **sample: Any) -> None:
        if not self.active:
            return
        data = self.stages.setdefault(stage, {"count": 0, "first": sample})
        data["count"] += 1
        data["last"] = sample


@dataclass
class BulbCommand:
    """Queued frame intent for a single Matter bulb with generation and deadline."""

    hs_color: tuple[float, float]
    brightness_pct: int
    transition_sec: float
    allow_hard_blackout: bool = False
    is_fast_effect: bool = False
    force_full: bool = False
    enqueued_at: float = field(default_factory=time.monotonic)
    deadline: float = 0.0
    generation: int = 0
    session_id: str = ""
    trace: EffectTrace | None = None
    trace_frame: int | None = None


class _LatestMailbox:
    """Single-slot latest-wins mailbox with wake-up event (bounded O(1) memory)."""

    def __init__(self) -> None:
        self._cmd: BulbCommand | None = None
        self._event = asyncio.Event()

    def put_latest(self, cmd: BulbCommand) -> bool:
        """Store cmd as latest intent; returns True if it superseded a waiting frame."""
        superseded = self._cmd is not None
        self._cmd = cmd
        self._event.set()
        return superseded

    def peek(self) -> BulbCommand | None:
        return self._cmd

    def pop_latest(self) -> BulbCommand | None:
        cmd = self._cmd
        self._cmd = None
        self._event.clear()
        return cmd

    def clear(self) -> int:
        had = 1 if self._cmd is not None else 0
        self._cmd = None
        self._event.clear()
        return had

    async def wait_ready(self) -> None:
        await self._event.wait()


@dataclass
class BulbStats:
    """Live per-bulb empirical HA service-call metrics and Matter-safe AIMD rate controller."""

    entity_id: str
    ema_latency_sec: float = 0.055
    baseline_latency_sec: float = 0.080
    aimd_rate_hz: float = 1.0
    min_rate_hz: float = 0.40
    max_rate_hz: float = 1.25
    cooldown_max_rate_hz: float = 0.75
    cooldown_until: float = 0.0
    next_allowed_ts: float = 0.0
    warmup_until: float = 0.0
    was_unavailable: bool = False
    last_channel: str = ""
    level_call_ms: float | None = None
    color_call_ms: float | None = None
    ha_calls_sent: int = 0
    estimated_cluster_ops_sent: int = 0
    dropped_superseded: int = 0
    dropped_expired: int = 0
    dropped_stale_generation: int = 0
    skipped_redundant: int = 0
    split_saved_cluster_ops: int = 0
    consecutive_errors: int = 0
    circuit_open_until: float = 0.0
    last_sent: SentLightState | None = None
    preferred_mode: str = "hs"
    available: bool = True
    latency_samples_ms: deque[float] = field(default_factory=lambda: deque(maxlen=64))
    jitter_samples_ms: deque[float] = field(default_factory=lambda: deque(maxlen=64))
    tx_timestamps: deque[float] = field(default_factory=lambda: deque(maxlen=64))
    last_sample_ms: float | None = None

    def is_circuit_open(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return t < self.circuit_open_until

    def is_warming_up(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return t < self.warmup_until

    def is_in_cooldown(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return t < self.cooldown_until

    def lead_time_sec(self) -> float:
        """Predictive beat-anticipation lead time capped safely at 90 ms."""
        return min(0.09, max(0.0, self.ema_latency_sec * 0.55))

    def min_interval_sec(self) -> float:
        return 1.0 / max(self.min_rate_hz, self.aimd_rate_hz)

    def record_ack(
        self,
        dt_sec: float,
        now: float,
        *,
        started_at: float | None = None,
        wire_ops: int = 1,
        post_ack_gap_sec: float | None = None,
    ) -> None:
        """Update per-bulb latency stats and Matter-safe AIMD transmission rate."""
        dt_ms = max(0.5, dt_sec * 1000.0)
        if self.last_sample_ms is not None:
            self.jitter_samples_ms.append(abs(dt_ms - self.last_sample_ms))
        self.last_sample_ms = dt_ms
        self.latency_samples_ms.append(dt_ms)
        self.tx_timestamps.append(now)

        ops = max(1, int(wire_ops))
        alpha = 0.30
        self.ema_latency_sec = (1.0 - alpha) * self.ema_latency_sec + alpha * dt_sec

        # Baseline-relative + absolute congestion detection (220 ms/op or 2.2x normal RTT)
        # slows a stressed Tapo MCU BEFORE lwIP/RTOS queues overflow and trigger a watchdog reboot.
        per_op_dt = dt_sec / float(ops)
        relative_threshold = max(0.16, self.baseline_latency_sec * 2.2)
        congestion = per_op_dt > 0.22 or (
            len(self.latency_samples_ms) >= 4 and per_op_dt > relative_threshold
        )
        active_ceiling = (
            min(self.max_rate_hz, self.cooldown_max_rate_hz)
            if self.is_in_cooldown(now)
            else self.max_rate_hz
        )
        if congestion:
            self.aimd_rate_hz = max(self.min_rate_hz, self.aimd_rate_hz * 0.65)
        else:
            self.baseline_latency_sec = max(
                0.035,
                min(0.16, 0.85 * self.baseline_latency_sec + 0.15 * per_op_dt),
            )
            self.aimd_rate_hz = min(active_ceiling, self.aimd_rate_hz + 0.08)
        anchor = started_at if started_at is not None else max(0.0, now - dt_sec)
        # Mandatory post-ACK breathing room (400 ms) lets Wi-Fi Matter bulbs finish DataReport + StatusResponse.
        gap = (
            max(0.0, float(post_ack_gap_sec))
            if post_ack_gap_sec is not None
            else (0.40 if ops == 1 else 0.50)
        )
        self.next_allowed_ts = max(now + gap, anchor + self.min_interval_sec() * ops)

    def record_error(self, now: float, *, backoff_sec: float = 8.0, cooldown_sec: float = 0.0) -> None:
        """Multiplicative backoff with MRP quiet window and optional thermal cool-down."""
        self.aimd_rate_hz = max(self.min_rate_hz, self.aimd_rate_hz * 0.50)
        if cooldown_sec > 0.0:
            self.cooldown_until = max(self.cooldown_until, now + float(cooldown_sec))
            self.aimd_rate_hz = min(self.aimd_rate_hz, self.cooldown_max_rate_hz)
        self.next_allowed_ts = now + max(self.min_interval_sec(), max(0.0, float(backoff_sec)))

    def reset_for_recovery(self) -> None:
        """Reset delta cache and ramp rate conservatively when a bulb goes unavailable."""
        self.last_sent = None
        self.last_channel = ""
        self.was_unavailable = True
        self.aimd_rate_hz = min(self.aimd_rate_hz, max(self.min_rate_hz, 0.85))

    def percentiles_ms(self) -> tuple[float, float, float, float]:
        if not self.latency_samples_ms:
            return (round(self.ema_latency_sec * 1000.0, 1), 0.0, 0.0, 0.0)
        s = sorted(self.latency_samples_ms)
        p50 = round(_percentile(s, 50.0), 1)
        p95 = round(_percentile(s, 95.0), 1)
        p99 = round(_percentile(s, 99.0), 1)
        jit = round(sum(self.jitter_samples_ms) / len(self.jitter_samples_ms), 1) if self.jitter_samples_ms else 0.0
        return (p50, p95, p99, jit)


CallLightFn = Callable[[str, dict[str, Any]], Awaitable[None]]
GetStateFn = Callable[[str], Any]


class MatterHyperScheduler:
    """Coordinates isolated per-bulb latest-wins mailboxes with true AIMD, deadlines, and guardrails."""

    def __init__(
        self,
        entity_ids: list[str],
        call_light_fn: CallLightFn,
        get_state_fn: GetStateFn,
        *,
        budget_cmd_per_sec: float = 28.0,
        circuit_breaker_sec: float = 60.0,
        max_consecutive_errors: int = 2,
        call_timeout_sec: float = 5.0,
        default_fast_ttl_sec: float = 0.35,
        default_slow_ttl_sec: float = 1.5,
        max_bulb_rate_hz: float = 1.25,
        post_ack_gap_sec: float | None = None,
        error_backoff_sec: float | None = None,
        timeout_trips_breaker: bool = True,
        recovery_warmup_sec: float = 15.0,
        thermal_cooldown_sec: float | None = None,
        min_global_spacing_sec: float | None = None,
        is_native_batched_fn: Callable[[str], bool] | None = None,
        guard: PhotosensitiveGuard | None = None,
    ) -> None:
        self._entity_ids = list(dict.fromkeys(entity_ids))
        self._call_light = call_light_fn
        self._get_state = get_state_fn
        self._max_bulb_rate_hz = max(0.75, float(max_bulb_rate_hz))
        default_spacing = 0.060 if self._max_bulb_rate_hz <= 4.0 else 0.0
        self._min_global_spacing_sec = (
            max(0.0, float(min_global_spacing_sec))
            if min_global_spacing_sec is not None
            else default_spacing
        )
        self._thermal_cooldown_sec = (
            max(0.0, float(thermal_cooldown_sec))
            if thermal_cooldown_sec is not None
            else (600.0 if self._max_bulb_rate_hz <= 4.0 else 0.0)
        )
        self._bucket = GlobalTokenBucket(
            rate_per_sec=budget_cmd_per_sec,
            min_spacing_sec=self._min_global_spacing_sec,
        )
        self._circuit_breaker_sec = max(0.5, float(circuit_breaker_sec))
        self._max_errors = max(1, int(max_consecutive_errors))
        self._call_timeout_sec = max(0.02, float(call_timeout_sec))
        self._fast_ttl_sec = max(0.05, float(default_fast_ttl_sec))
        self._slow_ttl_sec = max(0.2, float(default_slow_ttl_sec))
        self._post_ack_gap_sec = post_ack_gap_sec
        self._error_backoff_sec = (
            max(0.0, float(error_backoff_sec))
            if error_backoff_sec is not None
            else min(8.0, max(0.05, self._circuit_breaker_sec * 0.2))
        )
        self._timeout_trips_breaker = bool(timeout_trips_breaker)
        self._recovery_warmup_sec = max(0.0, float(recovery_warmup_sec))
        self._is_native_batched = is_native_batched_fn
        self._guard = guard if guard is not None else PhotosensitiveGuard(enabled=False)

        init_rate = min(self._max_bulb_rate_hz, 1.0 if self._max_bulb_rate_hz <= 4.0 else self._max_bulb_rate_hz)
        self._mailboxes: dict[str, _LatestMailbox] = {
            eid: _LatestMailbox() for eid in self._entity_ids
        }
        self._stats: dict[str, BulbStats] = {
            eid: BulbStats(entity_id=eid, aimd_rate_hz=init_rate, max_rate_hz=self._max_bulb_rate_hz)
            for eid in self._entity_ids
        }
        self._inflight: dict[str, asyncio.Task[None]] = {}
        self._turning_off: set[str] = set()
        self._workers: list[asyncio.Task[None]] = []
        self._worker_map: dict[str, asyncio.Task[None]] = {}
        self.effect_trace: EffectTrace | None = None
        self._paused = False
        self._running = False
        self._calibrating = False
        self._last_effect_calc_hz = 0.0
        self._generation = 1
        self._session_id = uuid.uuid4().hex[:12]

    @property
    def entity_ids(self) -> list[str]:
        return list(self._entity_ids)

    @property
    def is_calibrating(self) -> bool:
        return self._calibrating

    @property
    def generation(self) -> int:
        return self._generation

    @property
    def session_id(self) -> str:
        return self._session_id

    def set_budget(self, cmd_per_sec: float) -> None:
        self._bucket.set_rate(cmd_per_sec)
        self._refresh_effective_radio_cap()

    def _refresh_effective_radio_cap(self) -> None:
        """Bound aggregate Matter bridge rate to what currently online bulbs can safely digest."""
        if self._max_bulb_rate_hz > 4.0:
            self._bucket.set_effective_cap(self._bucket.rate_per_sec)
            return
        now = time.monotonic()
        healthy_online = sum(
            1 for st in self._stats.values()
            if st.available and not st.is_circuit_open(now) and not st.is_warming_up(now)
        )
        safe_cap = max(4.0, float(max(1, healthy_online)) * self._max_bulb_rate_hz * 1.15)
        self._bucket.set_effective_cap(safe_cap)

    def update_entity_order(self, ordered_entity_ids: list[str]) -> None:
        """Update display/telemetry order for already-configured entities without restarting workers."""
        valid = [eid for eid in dict.fromkeys(ordered_entity_ids) if eid in self._stats]
        missing = [eid for eid in self._entity_ids if eid not in valid]
        self._entity_ids = valid + missing

    def update_room_hz(self, hz: float) -> None:
        """Record choreography calculation tick rate (distinct from actual Matter TX rate)."""
        self._last_effect_calc_hz = round(max(0.0, float(hz)), 1)

    def get_capability(self, entity_id: str) -> LightCapability:
        state_obj = self._get_state(entity_id)
        cap = inspect_light_capability(entity_id, state_obj)
        st = self._stats.get(entity_id)
        if st is not None:
            now = time.monotonic()
            st.preferred_mode = cap.preferred_mode
            if not cap.available:
                st.available = False
                st.reset_for_recovery()
            else:
                if st.was_unavailable and self._recovery_warmup_sec > 0.0:
                    # Stagger recovery across bulbs (450 ms/bulb) so simultaneous reboots never storm matter-server.
                    idx = self._entity_ids.index(entity_id) if entity_id in self._entity_ids else 0
                    st.warmup_until = max(st.warmup_until, now + self._recovery_warmup_sec + (idx * 0.45))
                st.was_unavailable = False
                st.available = True
            self._refresh_effective_radio_cap()
        return cap

    def get_strip_entities(self) -> frozenset[str]:
        """Return entity IDs detected as Matter light strips."""
        return frozenset(
            eid for eid in self._entity_ids if self.get_capability(eid).device_type == "strip"
        )

    def get_lead_time_sec(self, entity_id: str) -> float:
        st = self._stats.get(entity_id)
        return st.lead_time_sec() if st else 0.0

    def get_bulb_latency_ms(self, entity_id: str) -> float:
        st = self._stats.get(entity_id)
        return st.ema_latency_sec * 1000.0 if st is not None else 55.0

    def get_bulb_min_interval(self, entity_id: str) -> float:
        """Return per-bulb adaptive interval without contamination from slower bulbs."""
        st = self._stats.get(entity_id)
        if st is None:
            return 0.22
        return max(0.04, min(0.8, max(st.min_interval_sec(), st.ema_latency_sec * 1.4)))

    def recommended_min_bulb_interval(self) -> float:
        """Compute room tick floor from fast healthy bulbs (never penalized by a single slow bulb)."""
        active_latencies = sorted(
            st.ema_latency_sec
            for st in self._stats.values()
            if st.available and not st.is_circuit_open()
        )
        if not active_latencies:
            return 0.30
        q25 = _percentile(active_latencies, 25.0)
        return max(0.14, min(0.24, q25 * 0.90))

    def get_load_metrics(self) -> tuple[float, float]:
        """Return lightweight (matter_p95_ms, error_rate_pct) for the adaptive load governor."""
        now = time.monotonic()
        samples: list[float] = []
        total_online = 0
        troubled = 0
        for st in self._stats.values():
            if not st.available:
                continue
            # Ignore long-term switched-off bulbs (e.g. bathroom wall switch off, >=5 errors in 240..300s sleep)
            # so they never degrade the rest of the house.
            if st.consecutive_errors >= 5 and st.is_circuit_open(now):
                continue
            total_online += 1
            samples.extend(st.latency_samples_ms)
            if st.is_circuit_open(now) or st.consecutive_errors > 0:
                troubled += 1
        if samples:
            samples.sort()
            p95_ms = _percentile(samples, 95.0)
        else:
            p95_ms = 55.0
        err_pct = (100.0 * troubled / float(total_online)) if total_online > 0 else 0.0
        return (p95_ms, err_pct)

    def async_start(self) -> None:
        if self._running:
            return
        self._running = True
        self._paused = False
        self._session_id = uuid.uuid4().hex[:12]
        self.ensure_workers_alive()

    def ensure_workers_alive(self) -> None:
        """Respawn any stopped or missing per-bulb worker tasks while scheduler is running."""
        if not self._running:
            return
        for eid in self._entity_ids:
            existing = self._worker_map.get(eid)
            if existing is None or existing.done():
                self._worker_map[eid] = asyncio.create_task(self._worker_loop(eid))
        self._workers = [self._worker_map[eid] for eid in self._entity_ids if eid in self._worker_map]

    def reset_circuit_breakers(self) -> None:
        """Clear open circuit breakers and error backoff across all bulbs."""
        for st in self._stats.values():
            st.consecutive_errors = 0
            st.circuit_open_until = 0.0
            st.next_allowed_ts = 0.0

    async def async_stop(self) -> None:
        self._running = False
        await self.async_pause_and_drain()
        for task in self._workers:
            task.cancel()
        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        self._worker_map.clear()

    def cancel_light(self, entity_id: str) -> None:
        mailbox = self._mailboxes.get(entity_id)
        if mailbox is not None:
            mailbox.clear()
        task = self._inflight.get(entity_id)
        if task is not None and not task.done():
            task.cancel()

    def may_have_turned_off(self, entity_id: str) -> bool:
        stats = self._stats.get(entity_id)
        return entity_id in self._turning_off or (
            stats is not None and stats.last_sent is not None and not stats.last_sent.is_on
        )

    async def async_pause_and_drain(self) -> None:
        """Immediately increment generation, drain mailboxes, and fence in-flight RPCs."""
        self._paused = True
        self._generation += 1
        for eid, mb in self._mailboxes.items():
            cleared = mb.clear()
            if cleared:
                self._stats[eid].dropped_stale_generation += cleared

        inflight_tasks = [t for t in self._inflight.values() if not t.done()]
        for t in inflight_tasks:
            t.cancel()
        if inflight_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*inflight_tasks, return_exceptions=True),
                    timeout=0.15,
                )
            except asyncio.TimeoutError:
                _LOGGER.debug("Timed out waiting for %d cancelled in-flight light RPCs", len(inflight_tasks))

    async def async_preempt_and_fence(self) -> None:
        """Hard security preemption fence: drain queues, bump generation, reset guard state."""
        await self.async_pause_and_drain()
        self._guard.reset()
        self.reset_session_cache()

    def resume(self) -> None:
        if self._paused and not self._calibrating:
            self._paused = False
            self._session_id = uuid.uuid4().hex[:12]

    def reset_session_cache(self) -> None:
        for st in self._stats.values():
            st.last_sent = None

    def flush_for_reconfigure(self) -> None:
        """Bump generation, clear pending mailboxes, and reset delta cache on effect/palette change."""
        self._generation += 1
        for mb in self._mailboxes.values():
            mb.clear()
        self.reset_session_cache()

    def enqueue_frame(
        self,
        entity_id: str,
        hs_color: tuple[float, float],
        brightness_pct: int,
        transition_sec: float,
        *,
        allow_hard_blackout: bool = False,
        is_fast_effect: bool = False,
        force_full: bool = False,
        max_age_sec: float | None = None,
        now: float | None = None,
        trace_frame: int | None = None,
    ) -> bool:
        """Store latest frame intent for one bulb with generation tag and expiration deadline."""
        trace = self.effect_trace if trace_frame is not None else None
        if trace is not None and trace.entity_id != entity_id:
            trace = None
        if self._paused or self._calibrating or entity_id not in self._mailboxes:
            if trace is not None:
                trace.record("queue_unavailable", frame=trace_frame)
            return False
        st = self._stats[entity_id]
        t = time.monotonic() if now is None else float(now)
        if st.is_circuit_open(t):
            if trace is not None:
                trace.record("circuit_open", frame=trace_frame)
            return False
        if st.is_warming_up(t):
            if trace is not None:
                trace.record("recovery_warmup", frame=trace_frame)
            return False
        ttl = (
            max(0.05, float(max_age_sec))
            if max_age_sec is not None
            else (self._fast_ttl_sec if is_fast_effect else self._slow_ttl_sec)
        )
        cmd = BulbCommand(
            hs_color=hs_color,
            brightness_pct=brightness_pct,
            transition_sec=transition_sec,
            allow_hard_blackout=allow_hard_blackout,
            is_fast_effect=is_fast_effect,
            force_full=force_full,
            enqueued_at=t,
            deadline=t + ttl,
            generation=self._generation,
            session_id=self._session_id,
            trace=trace,
            trace_frame=trace_frame,
        )
        previous = self._mailboxes[entity_id].peek()
        superseded = self._mailboxes[entity_id].put_latest(cmd)
        if trace is not None:
            trace.record("queued", frame=trace_frame, brightness_pct=brightness_pct, hs_color=hs_color)
            if previous is not None and previous.trace is trace:
                trace.record("superseded", frame=previous.trace_frame)
        if superseded:
            st.dropped_superseded += 1
        return True

    async def _worker_loop(self, entity_id: str) -> None:
        mb = self._mailboxes[entity_id]
        st = self._stats[entity_id]
        while self._running:
            try:
                await mb.wait_ready()

                peeked = mb.peek()
                if peeked is None:
                    continue

                now = time.monotonic()
                if self._paused or self._calibrating:
                    if mb.clear():
                        st.dropped_stale_generation += 1
                    continue
                if st.is_circuit_open(now) or st.is_warming_up(now):
                    mb.pop_latest()
                    continue
                if peeked.generation != self._generation or peeked.session_id != self._session_id:
                    mb.pop_latest()
                    st.dropped_stale_generation += 1
                    continue
                if peeked.deadline > 0.0 and now > peeked.deadline:
                    mb.pop_latest()
                    st.dropped_expired += 1
                    if peeked.trace is not None:
                        peeked.trace.record("expired", frame=peeked.trace_frame)
                    continue

                # Respect per-bulb AIMD pacing BEFORE acquiring global token bucket.
                pace_wait = st.next_allowed_ts - now
                if pace_wait > 0.001:
                    await asyncio.sleep(pace_wait)
                if not self.get_capability(entity_id).available:
                    if peeked.trace is not None:
                        peeked.trace.record("bulb_unavailable", frame=peeked.trace_frame)
                    mb.clear()
                    continue
                if st.is_warming_up(time.monotonic()):
                    if peeked.trace is not None:
                        peeked.trace.record("recovery_warmup", frame=peeked.trace_frame)
                    mb.clear()
                    continue

                await self._bucket.acquire(1.0)

                # Latest-wins: pop the freshest command AFTER token acquisition!
                cmd = mb.pop_latest()
                if cmd is None:
                    self._bucket.refund()
                    continue

                now = time.monotonic()
                if self._paused or self._calibrating:
                    st.dropped_stale_generation += 1
                    self._bucket.refund()
                    continue
                if st.is_circuit_open(now) or st.is_warming_up(now):
                    self._bucket.refund()
                    continue
                if cmd.generation != self._generation or cmd.session_id != self._session_id:
                    st.dropped_stale_generation += 1
                    self._bucket.refund()
                    continue
                if cmd.deadline > 0.0 and now > cmd.deadline:
                    st.dropped_expired += 1
                    if cmd.trace is not None:
                        cmd.trace.record("expired", frame=cmd.trace_frame)
                    self._bucket.refund()
                    continue

                prev_b = st.last_sent.brightness_pct if (st.last_sent and st.last_sent.is_on) else None
                guarded = self._guard.enforce(
                    entity_id,
                    cmd.brightness_pct,
                    cmd.transition_sec,
                    hs_color=cmd.hs_color,
                    prev_brightness_pct=prev_b,
                    now=now,
                )

                cap = self.get_capability(entity_id)
                can_batch_native = bool(
                    self._is_native_batched is not None and self._is_native_batched(entity_id)
                )
                built = build_service_payload(
                    cap,
                    guarded.clamped_hs_color or cmd.hs_color,
                    guarded.brightness_pct,
                    guarded.transition_sec,
                    st.last_sent,
                    allow_hard_blackout=cmd.allow_hard_blackout,
                    is_fast_effect=cmd.is_fast_effect,
                    force_full=cmd.force_full,
                    single_cluster_only=(not can_batch_native),
                    prefer_color_next=(st.last_channel == "brightness"),
                    hold_color=(not can_batch_native and st.ema_latency_sec > 0.18),
                )
                if cmd.trace is not None and guarded.clamped:
                    cmd.trace.record("guard_adjusted", frame=cmd.trace_frame,
                                     hs_color=guarded.clamped_hs_color,
                                     brightness_pct=guarded.brightness_pct, transition=guarded.transition_sec)
                if built is None:
                    if cmd.trace is not None:
                        cmd.trace.record("payload_skipped", frame=cmd.trace_frame)
                    st.skipped_redundant += 1
                    self._bucket.refund()
                    continue

                svc_name, payload, new_state, split_saved = built
                has_color = any(
                    key in payload
                    for key in ("hs_color", "rgb_color", "xy_color", "color_temp_kelvin")
                )
                has_brightness = "brightness_pct" in payload
                cluster_ops = max(1, (1 if has_color else 0) + (1 if has_brightness else 0))
                native_batched = bool(svc_name == "turn_on" and can_batch_native)
                wire_ops = 1 if native_batched else cluster_ops
                if wire_ops > 1:
                    # Charge the extra Matter wire invoke so global budget reflects real radio load.
                    self._bucket.debit(float(wire_ops - 1))

                if cmd.trace is not None:
                    cmd.trace.record(
                        "dispatch_attempt", frame=cmd.trace_frame, service=svc_name,
                        **{key: payload[key] for key in (
                            "hs_color", "rgb_color", "xy_color", "color_temp_kelvin",
                            "brightness_pct", "transition",
                        ) if key in payload},
                    )
                t0 = time.monotonic()
                if svc_name == "turn_off":
                    self._turning_off.add(entity_id)
                rpc_task = asyncio.create_task(
                    asyncio.wait_for(
                        self._call_light(svc_name, payload),
                        timeout=self._call_timeout_sec,
                    )
                )
                self._inflight[entity_id] = rpc_task
                try:
                    await rpc_task
                except asyncio.CancelledError:
                    if not rpc_task.done():
                        rpc_task.cancel()
                        await asyncio.gather(rpc_task, return_exceptions=True)
                    if not self._running:
                        return
                    if cmd.trace is not None:
                        cmd.trace.record("cancelled", frame=cmd.trace_frame)
                    # Cancelled mid-flight due to pause/preemption: do not mutate state or error count.
                    continue
                except Exception as exc:
                    err_now = time.monotonic()
                    if cmd.trace is not None:
                        cmd.trace.record("failed", frame=cmd.trace_frame, error=type(exc).__name__)
                    err_text = (str(exc) or "").lower()
                    is_timeout = isinstance(exc, (TimeoutError, asyncio.TimeoutError))
                    # Respect the 38.3 s Matter MRP quiet window on real timeouts without slowing fast unit tests.
                    backoff = (
                        max(self._error_backoff_sec, 45.0)
                        if (is_timeout and self._error_backoff_sec >= 8.0)
                        else self._error_backoff_sec
                    )
                    st.record_error(
                        err_now,
                        backoff_sec=backoff,
                        cooldown_sec=self._thermal_cooldown_sec if is_timeout else 0.0,
                    )
                    immediate_trip = (
                        (is_timeout and self._timeout_trips_breaker)
                        or bool(getattr(exc, "trip_breaker_immediately", False))
                        or "channel is closed" in err_text
                        or "peer-ack-missing" in err_text
                    )
                    if immediate_trip:
                        st.consecutive_errors = max(st.consecutive_errors + 1, self._max_errors)
                    else:
                        st.consecutive_errors += 1
                    if st.consecutive_errors >= self._max_errors:
                        retries = min(4, st.consecutive_errors - self._max_errors)
                        cooldown = min(300.0, self._circuit_breaker_sec * (2 ** retries))
                        st.circuit_open_until = err_now + cooldown
                        if self._thermal_cooldown_sec > 0.0:
                            st.cooldown_until = max(st.cooldown_until, err_now + self._thermal_cooldown_sec)
                            st.aimd_rate_hz = min(st.aimd_rate_hz, st.cooldown_max_rate_hz)
                        _LOGGER.warning(
                            "Circuit breaker open %.0fs for %s after %d errors (%s)",
                            cooldown,
                            entity_id,
                            st.consecutive_errors,
                            str(exc) or type(exc).__name__,
                        )
                    else:
                        _LOGGER.debug("Light worker error for %s: %s", entity_id, exc)
                    continue
                finally:
                    self._turning_off.discard(entity_id)
                    if self._inflight.get(entity_id) is rpc_task:
                        self._inflight.pop(entity_id, None)

                done_now = time.monotonic()
                dt = max(0.002, done_now - t0)
                if cmd.trace is not None:
                    cmd.trace.record("call_returned", frame=cmd.trace_frame, elapsed_ms=round(dt * 1000, 1))
                st.record_ack(
                    dt,
                    done_now,
                    started_at=t0,
                    wire_ops=wire_ops,
                    post_ack_gap_sec=self._post_ack_gap_sec,
                )
                if cmd.generation == self._generation and cmd.session_id == self._session_id:
                    st.last_sent = new_state
                    if has_color and not has_brightness:
                        st.last_channel = "color"
                    elif has_brightness and not has_color:
                        st.last_channel = "brightness"

                st.ha_calls_sent += 1
                if has_color:
                    st.color_call_ms = round(dt * 1000.0, 1)
                if has_brightness and not has_color:
                    st.level_call_ms = round(dt * 1000.0, 1)
                st.estimated_cluster_ops_sent += cluster_ops
                if split_saved:
                    st.split_saved_cluster_ops += 1
                st.consecutive_errors = 0
            except asyncio.CancelledError:
                if not self._running:
                    return
                continue
            except Exception as exc:
                _LOGGER.warning("Unexpected worker loop error for %s: %s", entity_id, exc)
                await asyncio.sleep(0.25)
                continue

    async def async_calibrate(
        self, should_abort_fn: Callable[[], bool] | None = None
    ) -> dict[str, Any]:
        """Run a bounded empirical HA light-call latency probe per bulb with per-call timeouts."""
        if self._calibrating:
            return self.get_telemetry()
        self._calibrating = True
        was_paused = self._paused
        generation = self._generation + 1
        try:
            await self.async_pause_and_drain()

            last_probe_at: dict[str, float] = {}
            probe_sem = asyncio.Semaphore(2)
            min_probe_gap = 0.45 if self._max_bulb_rate_hz <= 4.0 else 0.0

            async def _bounded_call(eid: str, payload: dict[str, Any]) -> float:
                gap = max(0.4 if self._guard.enabled else 0.0, min_probe_gap)
                if gap > 0.0 and eid in last_probe_at:
                    await asyncio.sleep(max(0.0, last_probe_at[eid] + gap - time.monotonic()))
                await self._bucket.acquire(1.0)
                if generation != self._generation or (should_abort_fn and should_abort_fn()):
                    raise asyncio.CancelledError
                if self._guard.enabled:
                    payload = {**payload, "transition": 0.4}
                started = time.monotonic()
                last_probe_at[eid] = started
                task = asyncio.create_task(asyncio.wait_for(
                    self._call_light("turn_on", payload), timeout=self._call_timeout_sec
                ))
                self._inflight[eid] = task
                try:
                    await task
                    return time.monotonic() - started
                finally:
                    if self._inflight.get(eid) is task:
                        self._inflight.pop(eid, None)

            async def _probe_one(eid: str) -> None:
                async with probe_sem:
                    if should_abort_fn and should_abort_fn():
                        return
                    cap = self.get_capability(eid)
                    if not cap.available or cap.is_onoff_only:
                        return
                    st = self._stats[eid]
                    try:
                        # Single-cluster brightness baseline (never dual-cluster double-tap on Tapo).
                        await _bounded_call(eid, {"entity_id": eid, "brightness_pct": 75, "transition": 0})

                        level_samples: list[float] = []
                        for target_b in (88, 72):
                            if should_abort_fn and should_abort_fn():
                                return
                            dt_sec = await _bounded_call(
                                eid,
                                {"entity_id": eid, "brightness_pct": target_b, "transition": 0},
                            )
                            level_samples.append(dt_sec * 1000.0)
                            st.record_ack(dt_sec, time.monotonic())
                        st.level_call_ms = round(sum(level_samples) / len(level_samples), 1)

                        color_samples: list[float] = []
                        color_payloads: list[dict[str, Any]] = []
                        if cap.preferred_mode == "hs":
                            color_payloads = [
                                {"entity_id": eid, "hs_color": [320.0, 95.0], "transition": 0},
                                {"entity_id": eid, "hs_color": [185.0, 95.0], "transition": 0},
                            ]
                        elif cap.preferred_mode == "rgb":
                            color_payloads = [
                                {"entity_id": eid, "rgb_color": [255, 30, 140], "transition": 0},
                                {"entity_id": eid, "rgb_color": [0, 220, 255], "transition": 0},
                            ]
                        elif cap.preferred_mode == "xy":
                            color_payloads = [
                                {"entity_id": eid, "xy_color": [0.55, 0.25], "transition": 0},
                                {"entity_id": eid, "xy_color": [0.17, 0.28], "transition": 0},
                            ]
                        elif cap.preferred_mode == "color_temp":
                            color_payloads = [
                                {"entity_id": eid, "color_temp_kelvin": max(cap.min_kelvin, min(cap.max_kelvin, 3000)), "transition": 0},
                                {"entity_id": eid, "color_temp_kelvin": max(cap.min_kelvin, min(cap.max_kelvin, 5200)), "transition": 0},
                            ]

                        for cp in color_payloads:
                            if should_abort_fn and should_abort_fn():
                                return
                            dt_sec = await _bounded_call(eid, cp)
                            color_samples.append(dt_sec * 1000.0)
                            st.record_ack(dt_sec, time.monotonic())

                        if color_samples:
                            st.color_call_ms = round(sum(color_samples) / len(color_samples), 1)

                        st.consecutive_errors = 0
                        st.circuit_open_until = 0.0
                        st.last_sent = None
                    except Exception as exc:
                        _LOGGER.debug("Calibration skipped for %s: %s", eid, exc)

            await asyncio.wait_for(
                asyncio.gather(*(_probe_one(eid) for eid in self._entity_ids), return_exceptions=True),
                timeout=12.0,
            )
            return self.get_telemetry()
        finally:
            self._calibrating = False
            if generation == self._generation and not (should_abort_fn and should_abort_fn()):
                self._paused = was_paused

    def get_telemetry(self) -> dict[str, Any]:
        """Return honest, separated performance telemetry for HA UI & WebSocket card."""
        now = time.monotonic()
        online = [st for st in self._stats.values() if st.available]

        all_samples: list[float] = []
        all_jitters: list[float] = []
        recent_tx_count = 0
        for st in online:
            all_samples.extend(st.latency_samples_ms)
            all_jitters.extend(st.jitter_samples_ms)
            recent_tx_count += sum(1 for ts in st.tx_timestamps if (now - ts) <= 1.0)

        all_samples.sort()
        if all_samples:
            p50_ms = round(_percentile(all_samples, 50.0), 1)
            p95_ms = round(_percentile(all_samples, 95.0), 1)
            p99_ms = round(_percentile(all_samples, 99.0), 1)
        else:
            p50_ms = round((sum(st.ema_latency_sec for st in online) / len(online)) * 1000.0, 1) if online else 0.0
            p95_ms = p50_ms
            p99_ms = p50_ms

        jitter_ms = round(sum(all_jitters) / len(all_jitters), 1) if all_jitters else 0.0

        total_ha_calls = sum(st.ha_calls_sent for st in self._stats.values())
        total_cluster_ops = sum(st.estimated_cluster_ops_sent for st in self._stats.values())
        total_split_saved = sum(st.split_saved_cluster_ops for st in self._stats.values())
        total_superseded = sum(st.dropped_superseded for st in self._stats.values())
        total_expired = sum(st.dropped_expired for st in self._stats.values())
        total_stale_gen = sum(st.dropped_stale_generation for st in self._stats.values())
        total_dropped = total_superseded + total_expired + total_stale_gen
        total_skipped = sum(st.skipped_redundant for st in self._stats.values())

        potential = total_cluster_ops + total_split_saved
        savings_pct = round((total_split_saved / potential) * 100.0, 1) if potential > 0 else 0.0
        guard_stats = self._guard.get_stats()

        bulbs = []
        for eid in self._entity_ids:
            st = self._stats[eid]
            bp50, bp95, bp99, bjit = st.percentiles_ms()
            bulbs.append({
                "entity_id": st.entity_id,
                "mode": st.preferred_mode,
                "available": st.available,
                "aimd_rate_hz": round(st.aimd_rate_hz, 2),
                "p50_ms": bp50,
                "p95_ms": bp95,
                "p99_ms": bp99,
                "jitter_ms": bjit,
                "level_call_ms": st.level_call_ms,
                "color_call_ms": st.color_call_ms,
                "sent": st.ha_calls_sent,
                "cluster_ops": st.estimated_cluster_ops_sent,
                "dropped_superseded": st.dropped_superseded,
                "dropped_expired": st.dropped_expired,
                "dropped_stale_generation": st.dropped_stale_generation,
                "dropped": st.dropped_superseded + st.dropped_expired + st.dropped_stale_generation,
                "circuit_open": st.is_circuit_open(now),
                "warming_up": st.is_warming_up(now),
                "in_cooldown": st.is_in_cooldown(now),
                # Legacy aliases preserved for backwards compatibility
                "rtt_ms": bp50,
                "level_ms": st.level_call_ms,
                "color_ms": st.color_call_ms,
            })

        return {
            "online_lights": len(online),
            "total_lights": len(self._stats),
            "effect_calc_hz": self._last_effect_calc_hz,
            "actual_tx_rate_hz": round(float(recent_tx_count), 1),
            "ha_service_calls_sent": total_ha_calls,
            "estimated_matter_cluster_ops": total_cluster_ops,
            "split_saved_cluster_ops": total_split_saved,
            "delta_savings_pct": savings_pct,
            "ha_call_latency_p50_ms": p50_ms,
            "ha_call_latency_p95_ms": p95_ms,
            "ha_call_latency_p99_ms": p99_ms,
            "ha_call_jitter_ms": jitter_ms,
            "dropped_superseded": total_superseded,
            "dropped_expired": total_expired,
            "dropped_stale_generation": total_stale_gen,
            "skipped_redundant": total_skipped,
            "guard_enabled": guard_stats["enabled"],
            "guard_clamped_frames": guard_stats["clamped_frames"],
            "guard_max_flash_hz": guard_stats["max_flash_hz"],
            "generation": self._generation,
            "session_id": self._session_id,
            "budget_cmd_s": round(self._bucket.rate_per_sec, 1),
            "effective_budget_cmd_s": round(self._bucket.effective_rate_per_sec, 1),
            "bulbs": bulbs,
            # Legacy compatibility keys (clearly mapped to honest HA metrics)
            "avg_rtt_ms": p50_ms,
            "effective_room_hz": self._last_effect_calc_hz,
            "total_sent": total_ha_calls,
            "total_dropped_stale": total_dropped,
            "total_skipped_redundant": total_skipped,
        }
