"""Matter Hyper-Scheduler: per-bulb latest-wins queues, AIMD RTT, circuit breaker, and global token bucket."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import logging
import time
from typing import Any

from .capabilities import LightCapability, SentLightState, build_service_payload, inspect_light_capability

_LOGGER = logging.getLogger(__name__)


class GlobalTokenBucket:
    """Async token bucket protecting the Matter bridge (matter-js) from traffic bursts."""

    def __init__(self, rate_per_sec: float = 28.0, burst: float | None = None) -> None:
        self._rate = max(4.0, float(rate_per_sec))
        self._capacity = float(burst if burst is not None else max(6.0, self._rate * 0.5))
        self._tokens = self._capacity
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    @property
    def rate_per_sec(self) -> float:
        return self._rate

    def set_rate(self, rate_per_sec: float) -> None:
        self._rate = max(4.0, float(rate_per_sec))
        self._capacity = max(6.0, self._rate * 0.5)
        self._tokens = min(self._tokens, self._capacity)

    async def acquire(self, tokens: float = 1.0) -> None:
        while True:
            wait_sec = 0.0
            async with self._lock:
                now = time.monotonic()
                elapsed = max(0.0, now - self._last_refill)
                self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
                self._last_refill = now
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                needed = tokens - self._tokens
                wait_sec = needed / self._rate
            await asyncio.sleep(min(0.25, max(0.005, wait_sec)))


@dataclass
class BulbCommand:
    """Queued frame intent for a single Matter bulb."""

    hs_color: tuple[float, float]
    brightness_pct: int
    transition_sec: float
    allow_hard_blackout: bool = False
    is_fast_effect: bool = False
    force_full: bool = False
    enqueued_at: float = field(default_factory=time.monotonic)


@dataclass
class BulbStats:
    """Live per-bulb empirical Matter metrics."""

    entity_id: str
    ema_rtt_sec: float = 0.055
    level_rtt_ms: float | None = None
    color_rtt_ms: float | None = None
    sent_packets: int = 0
    dropped_stale: int = 0
    skipped_redundant: int = 0
    split_saved_packets: int = 0
    consecutive_errors: int = 0
    circuit_open_until: float = 0.0
    last_sent: SentLightState | None = None
    preferred_mode: str = "hs"
    available: bool = True

    def is_circuit_open(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return t < self.circuit_open_until

    def lead_time_sec(self) -> float:
        """Predictive beat-anticipation lead time capped safely at 90 ms."""
        return min(0.09, max(0.0, self.ema_rtt_sec * 0.55))


CallLightFn = Callable[[str, dict[str, Any]], Awaitable[None]]
GetStateFn = Callable[[str], Any]


class MatterHyperScheduler:
    """Coordinates isolated per-bulb latest-wins workers with AIMD pacing and Delta Splitting."""

    def __init__(
        self,
        entity_ids: list[str],
        call_light_fn: CallLightFn,
        get_state_fn: GetStateFn,
        *,
        budget_cmd_per_sec: float = 28.0,
        circuit_breaker_sec: float = 15.0,
        max_consecutive_errors: int = 3,
        call_timeout_sec: float = 2.5,
    ) -> None:
        self._entity_ids = list(dict.fromkeys(entity_ids))
        self._call_light = call_light_fn
        self._get_state = get_state_fn
        self._bucket = GlobalTokenBucket(rate_per_sec=budget_cmd_per_sec)
        self._circuit_breaker_sec = circuit_breaker_sec
        self._max_errors = max_consecutive_errors
        self._call_timeout_sec = max(0.02, float(call_timeout_sec))

        self._queues: dict[str, asyncio.Queue[BulbCommand]] = {
            eid: asyncio.Queue(maxsize=1) for eid in self._entity_ids
        }
        self._stats: dict[str, BulbStats] = {
            eid: BulbStats(entity_id=eid) for eid in self._entity_ids
        }
        self._workers: list[asyncio.Task[None]] = []
        self._paused = False
        self._running = False
        self._calibrating = False
        self._last_room_tick_hz = 0.0

    @property
    def entity_ids(self) -> list[str]:
        return list(self._entity_ids)

    @property
    def is_calibrating(self) -> bool:
        return self._calibrating

    def set_budget(self, cmd_per_sec: float) -> None:
        self._bucket.set_rate(cmd_per_sec)

    def update_room_hz(self, hz: float) -> None:
        self._last_room_tick_hz = round(max(0.0, float(hz)), 1)

    def get_capability(self, entity_id: str) -> LightCapability:
        state_obj = self._get_state(entity_id)
        cap = inspect_light_capability(entity_id, state_obj)
        st = self._stats.get(entity_id)
        if st is not None:
            st.preferred_mode = cap.preferred_mode
            st.available = cap.available
        return cap

    def get_lead_time_sec(self, entity_id: str) -> float:
        st = self._stats.get(entity_id)
        return st.lead_time_sec() if st else 0.0

    def recommended_min_bulb_interval(self) -> float:
        """Compute safe AIMD per-bulb interval floor from real measured RTT."""
        active_rtts = [
            st.ema_rtt_sec
            for st in self._stats.values()
            if st.available and not st.is_circuit_open()
        ]
        if not active_rtts:
            return 0.28
        avg_rtt = sum(active_rtts) / len(active_rtts)
        return max(0.20, min(0.55, avg_rtt * 2.4))

    def async_start(self) -> None:
        if self._running:
            return
        self._running = True
        self._paused = False
        for eid in self._entity_ids:
            self._workers.append(asyncio.create_task(self._worker_loop(eid)))

    async def async_stop(self) -> None:
        self._running = False
        await self.async_pause_and_drain()
        for task in self._workers:
            task.cancel()
        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()

    async def async_pause_and_drain(self) -> None:
        """Immediately halt dispatch and drain all pending frames (<10ms yield)."""
        self._paused = True
        for q in self._queues.values():
            while not q.empty():
                try:
                    q.get_nowait()
                    q.task_done()
                except asyncio.QueueEmpty:
                    break

    def resume(self) -> None:
        self._paused = False

    def reset_session_cache(self) -> None:
        for st in self._stats.values():
            st.last_sent = None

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
    ) -> bool:
        """Enqueue a latest-wins frame for one bulb; drops any stale queued frame."""
        if self._paused or self._calibrating or entity_id not in self._queues:
            return False
        st = self._stats[entity_id]
        if st.is_circuit_open():
            return False

        q = self._queues[entity_id]
        if q.full():
            try:
                q.get_nowait()
                q.task_done()
                st.dropped_stale += 1
            except asyncio.QueueEmpty:
                pass

        cmd = BulbCommand(
            hs_color=hs_color,
            brightness_pct=brightness_pct,
            transition_sec=transition_sec,
            allow_hard_blackout=allow_hard_blackout,
            is_fast_effect=is_fast_effect,
            force_full=force_full,
        )
        try:
            q.put_nowait(cmd)
            return True
        except asyncio.QueueFull:
            st.dropped_stale += 1
            return False

    async def _worker_loop(self, entity_id: str) -> None:
        q = self._queues[entity_id]
        st = self._stats[entity_id]
        while self._running:
            try:
                cmd = await q.get()
            except asyncio.CancelledError:
                return

            try:
                if self._paused:
                    continue
                if st.is_circuit_open():
                    continue

                cap = self.get_capability(entity_id)
                built = build_service_payload(
                    cap,
                    cmd.hs_color,
                    cmd.brightness_pct,
                    cmd.transition_sec,
                    st.last_sent,
                    allow_hard_blackout=cmd.allow_hard_blackout,
                    is_fast_effect=cmd.is_fast_effect,
                    force_full=cmd.force_full,
                )
                if built is None:
                    st.skipped_redundant += 1
                    continue

                svc_name, payload, new_state, split_saved = built
                await self._bucket.acquire(1.0)
                if self._paused:
                    continue

                t0 = time.monotonic()
                await asyncio.wait_for(
                    self._call_light(svc_name, payload),
                    timeout=self._call_timeout_sec,
                )
                dt = max(0.002, time.monotonic() - t0)

                # AIMD RTT update: rapid backoff on spikes, smooth decay on fast ACKs.
                alpha = 0.45 if dt > st.ema_rtt_sec else 0.25
                st.ema_rtt_sec = (1.0 - alpha) * st.ema_rtt_sec + alpha * dt
                st.last_sent = new_state
                st.sent_packets += 1
                if split_saved:
                    st.split_saved_packets += 1
                st.consecutive_errors = 0

                if "brightness_pct" in payload and "hs_color" not in payload and "rgb_color" not in payload:
                    st.level_rtt_ms = round(dt * 1000.0, 1)
                elif "hs_color" in payload or "rgb_color" in payload or "xy_color" in payload:
                    st.color_rtt_ms = round(dt * 1000.0, 1)

            except asyncio.CancelledError:
                return
            except Exception as exc:
                st.consecutive_errors += 1
                if st.consecutive_errors >= self._max_errors:
                    st.circuit_open_until = time.monotonic() + self._circuit_breaker_sec
                    _LOGGER.warning(
                        "Circuit breaker open %.0fs for %s after %d errors (%s)",
                        self._circuit_breaker_sec,
                        entity_id,
                        st.consecutive_errors,
                        exc,
                    )
                else:
                    _LOGGER.debug("Light worker error for %s: %s", entity_id, exc)
            finally:
                q.task_done()

    async def async_calibrate(
        self, should_abort_fn: Callable[[], bool] | None = None
    ) -> dict[str, Any]:
        """Run a safe 3s empirical RTT benchmark separating LevelControl and ColorControl."""
        if self._calibrating:
            return self.get_telemetry()
        self._calibrating = True
        was_paused = self._paused
        try:
            await self.async_pause_and_drain()

            async def _probe_one(eid: str) -> None:
                if should_abort_fn and should_abort_fn():
                    return
                cap = self.get_capability(eid)
                if not cap.available or cap.is_onoff_only:
                    return
                st = self._stats[eid]
                try:
                    # 1. Establish steady baseline respecting real native color mode.
                    baseline: dict[str, Any] = {"entity_id": eid, "brightness_pct": 75, "transition": 0}
                    if cap.preferred_mode == "hs":
                        baseline["hs_color"] = [200.0, 90.0]
                    elif cap.preferred_mode == "rgb":
                        baseline["rgb_color"] = [40, 180, 255]
                    elif cap.preferred_mode == "xy":
                        baseline["xy_color"] = [0.18, 0.25]
                    elif cap.preferred_mode == "color_temp":
                        baseline["color_temp_kelvin"] = max(cap.min_kelvin, min(cap.max_kelvin, 4000))

                    await self._bucket.acquire(1.0)
                    if should_abort_fn and should_abort_fn():
                        return
                    await self._call_light("turn_on", baseline)

                    # 2. Measure pure LevelControl RTT (brightness delta only).
                    level_samples: list[float] = []
                    for target_b in (88, 72):
                        if should_abort_fn and should_abort_fn():
                            return
                        await self._bucket.acquire(1.0)
                        t0 = time.monotonic()
                        await self._call_light("turn_on", {"entity_id": eid, "brightness_pct": target_b, "transition": 0})
                        level_samples.append((time.monotonic() - t0) * 1000.0)
                    st.level_rtt_ms = round(sum(level_samples) / len(level_samples), 1)

                    # 3. Measure pure ColorControl RTT using bulb's actual native mode.
                    color_samples: list[float] = []
                    if cap.preferred_mode == "hs":
                        for target_h in (320.0, 185.0):
                            if should_abort_fn and should_abort_fn():
                                return
                            await self._bucket.acquire(1.0)
                            t0 = time.monotonic()
                            await self._call_light("turn_on", {"entity_id": eid, "hs_color": [target_h, 95.0], "transition": 0})
                            color_samples.append((time.monotonic() - t0) * 1000.0)
                    elif cap.preferred_mode == "rgb":
                        for target_rgb in ([255, 30, 140], [0, 220, 255]):
                            if should_abort_fn and should_abort_fn():
                                return
                            await self._bucket.acquire(1.0)
                            t0 = time.monotonic()
                            await self._call_light("turn_on", {"entity_id": eid, "rgb_color": target_rgb, "transition": 0})
                            color_samples.append((time.monotonic() - t0) * 1000.0)
                    elif cap.preferred_mode == "xy":
                        for target_xy in ([0.55, 0.25], [0.17, 0.28]):
                            if should_abort_fn and should_abort_fn():
                                return
                            await self._bucket.acquire(1.0)
                            t0 = time.monotonic()
                            await self._call_light("turn_on", {"entity_id": eid, "xy_color": target_xy, "transition": 0})
                            color_samples.append((time.monotonic() - t0) * 1000.0)
                    elif cap.preferred_mode == "color_temp":
                        for target_k in (max(cap.min_kelvin, min(cap.max_kelvin, 3000)), max(cap.min_kelvin, min(cap.max_kelvin, 5200))):
                            if should_abort_fn and should_abort_fn():
                                return
                            await self._bucket.acquire(1.0)
                            t0 = time.monotonic()
                            await self._call_light("turn_on", {"entity_id": eid, "color_temp_kelvin": target_k, "transition": 0})
                            color_samples.append((time.monotonic() - t0) * 1000.0)

                    if color_samples:
                        st.color_rtt_ms = round(sum(color_samples) / len(color_samples), 1)

                    avg_ms = st.level_rtt_ms if st.color_rtt_ms is None else (st.level_rtt_ms + st.color_rtt_ms) / 2.0
                    st.ema_rtt_sec = max(0.005, avg_ms / 1000.0)
                    st.consecutive_errors = 0
                    st.circuit_open_until = 0.0
                    st.last_sent = None
                except Exception as exc:
                    _LOGGER.debug("Calibration skipped for %s: %s", eid, exc)

            await asyncio.wait_for(
                asyncio.gather(*(_probe_one(eid) for eid in self._entity_ids), return_exceptions=True),
                timeout=4.5,
            )
            return self.get_telemetry()
        finally:
            self._calibrating = False
            self._paused = True if (should_abort_fn and should_abort_fn()) else was_paused

    def get_telemetry(self) -> dict[str, Any]:
        """Return compact live performance telemetry for HA UI & WebSocket card."""
        online = [st for st in self._stats.values() if st.available]
        avg_rtt_ms = round(
            (sum(st.ema_rtt_sec for st in online) / len(online)) * 1000.0, 1
        ) if online else 0.0

        total_sent = sum(st.sent_packets for st in self._stats.values())
        total_split_saved = sum(st.split_saved_packets for st in self._stats.values())
        total_dropped = sum(st.dropped_stale for st in self._stats.values())
        total_skipped = sum(st.skipped_redundant for st in self._stats.values())
        potential = total_sent + total_split_saved
        savings_pct = round((total_split_saved / potential) * 100.0, 1) if potential > 0 else 0.0

        bulbs = []
        for st in self._stats.values():
            bulbs.append({
                "entity_id": st.entity_id,
                "mode": st.preferred_mode,
                "available": st.available,
                "rtt_ms": round(st.ema_rtt_sec * 1000.0, 1),
                "level_ms": st.level_rtt_ms,
                "color_ms": st.color_rtt_ms,
                "sent": st.sent_packets,
                "dropped": st.dropped_stale,
                "circuit_open": st.is_circuit_open(),
            })

        return {
            "online_lights": len(online),
            "total_lights": len(self._stats),
            "avg_rtt_ms": avg_rtt_ms,
            "effective_room_hz": self._last_room_tick_hz,
            "delta_savings_pct": savings_pct,
            "total_sent": total_sent,
            "total_dropped_stale": total_dropped,
            "total_skipped_redundant": total_skipped,
            "budget_cmd_s": round(self._bucket.rate_per_sec, 1),
            "bulbs": bulbs,
        }
