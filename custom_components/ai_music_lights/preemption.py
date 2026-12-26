"""Fail-closed Security Alert Preemption Guard and in-memory Session Light Snapshot/Restore.

Eliminates global Home Assistant ``scene.create`` / ``scene.turn_on`` snapshot hijacking by
storing pre-session light states strictly in process memory, scoped to allowlisted lights.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

_LOGGER = logging.getLogger(__name__)

_ACTIVE_ALERT_STATES = frozenset({"on", "true", "1", "triggered", "alert", "active"})
_SAFE_CLEAR_STATES = frozenset({"off", "false", "0", "clear", "idle", "normal"})
_UNAVAILABLE_STATES = frozenset({"", "unknown", "unavailable", "none"})
_RESTORE_COLOR_ATTRS = ("hs_color", "rgb_color", "xy_color", "color_temp_kelvin")


def _capture_light_state(state_obj: Any) -> dict[str, Any] | None:
    raw_state = str(getattr(state_obj, "state", "")).strip().lower()
    if raw_state in ("unavailable", "unknown", ""):
        return None
    if raw_state == "off":
        return {"state": "off"}
    if raw_state != "on":
        return None
    attrs = getattr(state_obj, "attributes", None) or {}
    snap: dict[str, Any] = {"state": "on"}
    brightness = attrs.get("brightness")
    if type(brightness) is int and 1 <= brightness <= 255:
        snap["brightness"] = brightness
    for key in _RESTORE_COLOR_ATTRS:
        val = attrs.get(key)
        if val is None:
            continue
        if key == "color_temp_kelvin":
            if type(val) is int and 1500 <= val <= 10000:
                snap[key] = val
                break
        elif isinstance(val, (list, tuple)) and len(val) in (2, 3):
            if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in val):
                snap[key] = [float(v) if isinstance(v, float) else int(v) for v in val]
                break
    return snap


class PreemptionManager:
    """Ensures configured security alert entities fail closed and never restore stale snapshots."""

    def __init__(
        self,
        hass: HomeAssistant,
        on_preempt_change: Callable[[bool], Awaitable[None] | None],
        *,
        preempt_entities: list[str] | tuple[str, ...] = (),
        security_guard: bool = True,
        restore_scene: bool = True,
    ) -> None:
        self._hass = hass
        self._on_preempt_change = on_preempt_change
        self._preempt_entities = list(dict.fromkeys(e for e in preempt_entities if e))
        self._security_guard_requested = bool(security_guard)
        self._security_guard = bool(security_guard) and bool(self._preempt_entities)
        if self._security_guard_requested and not self._preempt_entities:
            _LOGGER.warning(
                "security_guard is enabled but preempt_entities is empty; guard is unconfigured"
            )
        self._restore_scene = bool(restore_scene)

        self._lock = asyncio.Lock()
        self._unsub: Callable[[], None] | None = None
        self._snapshot_active = False
        self._snapshot_states: dict[str, dict[str, Any]] = {}
        self._preempted_since_snapshot = False
        self._yielded = False
        self._preemption_reason = (
            "guard_unconfigured" if (self._security_guard_requested and not self._preempt_entities) else "none"
        )
        self._alert_generation = 0
        self._invalidation_generation = 0
        self._restore_task: asyncio.Task[None] | None = None

    @property
    def yielded_to_security(self) -> bool:
        return self.is_preempted()

    @property
    def preemption_reason(self) -> str:
        self.is_preempted()
        return self._preemption_reason

    @property
    def is_guard_configured(self) -> bool:
        return self._security_guard

    def _evaluate_entities(self) -> tuple[bool, str]:
        if not self._security_guard:
            if self._security_guard_requested and not self._preempt_entities:
                return (False, "guard_unconfigured")
            return (False, "none")

        for eid in self._preempt_entities:
            st = self._hass.states.get(eid)
            if st is None:
                return (True, "entity_missing")
            raw_state = str(getattr(st, "state", "")).strip().lower()
            if raw_state in _UNAVAILABLE_STATES:
                return (True, "entity_unavailable_or_unknown")
            if raw_state in _ACTIVE_ALERT_STATES:
                return (True, "security_alert_active")
            if raw_state not in _SAFE_CLEAR_STATES:
                return (True, "incoherent_state")

        return (False, "none")

    def invalidate_snapshot(self) -> None:
        """Discard a snapshot or cancel its restore after a conflicting state change."""
        self._invalidation_generation += 1
        if self._snapshot_active:
            self._preempted_since_snapshot = True
        if self._restore_task is not None and not self._restore_task.done():
            self._restore_task.cancel()

    def is_preempted(self) -> bool:
        """Fail-closed check across all configured security alert entities."""
        preempted, reason = self._evaluate_entities()
        if preempted and not self._yielded:
            self._alert_generation += 1
        self._yielded = preempted
        self._preemption_reason = reason
        if preempted:
            self.invalidate_snapshot()
        return preempted

    def start(self) -> None:
        self.is_preempted()
        if self._unsub is not None or not self._security_guard:
            return

        @callback
        def _handle_event(event: Event) -> None:
            preempted = self.is_preempted()
            new_state = event.data.get("new_state")
            reported_clear = str(getattr(new_state, "state", "")).strip().lower() in _SAFE_CLEAR_STATES
            if not reported_clear and not preempted:
                self._alert_generation += 1
                self.invalidate_snapshot()
            res = self._on_preempt_change(preempted or not reported_clear)
            if asyncio.iscoroutine(res):
                self._hass.async_create_task(res)

        self._unsub = async_track_state_change_event(
            self._hass, self._preempt_entities, _handle_event
        )

    def stop(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    async def async_begin_session(self, entity_ids: list[str]) -> bool:
        """Capture current light states strictly in memory; aborts fail-closed on preemption/invalidation."""
        async with self._lock:
            if self.is_preempted():
                return False
            if not self._restore_scene or self._snapshot_active:
                return True

            generation = self._alert_generation
            inv_gen = self._invalidation_generation
            captured: dict[str, dict[str, Any]] = {}
            for eid in dict.fromkeys(entity_ids):
                if not isinstance(eid, str) or not eid.startswith("light."):
                    continue
                st = self._hass.states.get(eid)
                if st is None:
                    continue
                snap = _capture_light_state(st)
                if snap is not None:
                    captured[eid] = snap

            if not captured:
                return not self.is_preempted()
            if (
                self.is_preempted()
                or generation != self._alert_generation
                or inv_gen != self._invalidation_generation
            ):
                return False

            self._preempted_since_snapshot = False
            self._snapshot_states = captured
            self._snapshot_active = True
            return True

    async def _async_restore_in_memory(self, snapshot: dict[str, dict[str, Any]]) -> None:
        for eid, saved in snapshot.items():
            if self.is_preempted() or self._preempted_since_snapshot:
                return
            st = self._hass.states.get(eid)
            if st is None or str(getattr(st, "state", "")).lower() in ("unavailable", "unknown"):
                continue
            if saved.get("state") == "off":
                await asyncio.wait_for(
                    self._hass.services.async_call("light", "turn_off", {"entity_id": eid}, blocking=True),
                    timeout=2.0,
                )
            elif saved.get("state") == "on":
                payload: dict[str, Any] = {"entity_id": eid}
                for key in ("brightness", *_RESTORE_COLOR_ATTRS):
                    if key in saved:
                        payload[key] = saved[key]
                await asyncio.wait_for(
                    self._hass.services.async_call("light", "turn_on", payload, blocking=True),
                    timeout=2.0,
                )

    async def async_end_session(self, *, skip_restore: bool = False) -> None:
        """Restore captured in-memory light states unless preempted or invalidated."""
        async with self._lock:
            had_snapshot = self._snapshot_active
            snapshot = dict(self._snapshot_states)
            was_preempted = self._preempted_since_snapshot or self.is_preempted()
            self._snapshot_active = False
            self._snapshot_states = {}
            self._preempted_since_snapshot = False

            if not had_snapshot or not snapshot:
                return

            try:
                if not (skip_restore or was_preempted or self.is_preempted()):
                    self._restore_task = asyncio.create_task(
                        asyncio.wait_for(self._async_restore_in_memory(snapshot), timeout=6.0)
                    )
                    try:
                        await self._restore_task
                    except asyncio.CancelledError:
                        if asyncio.current_task() and asyncio.current_task().cancelling():
                            raise
            except asyncio.TimeoutError:
                _LOGGER.warning("In-memory light restore timed out; continuing without blocking LumenForge")
            except Exception as exc:
                _LOGGER.debug("In-memory light restore skipped (%s)", type(exc).__name__)
            finally:
                self._restore_task = None
