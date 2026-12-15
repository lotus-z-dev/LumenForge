"""Fail-closed Security Alert Preemption Guard and race-safe Session Scene Snapshot/Restore."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import SCENE_SNAPSHOT_ID

_LOGGER = logging.getLogger(__name__)

_ACTIVE_ALERT_STATES = frozenset({"on", "true", "1", "triggered", "alert", "active"})
_SAFE_CLEAR_STATES = frozenset({"off", "false", "0", "clear", "idle", "normal"})
_UNAVAILABLE_STATES = frozenset({"", "unknown", "unavailable", "none"})


class PreemptionManager:
    """Ensures configured security alert entities fail closed and never restore stale scenes."""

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
        # Installations without configured security entities operate normally without preemption.
        self._security_guard = bool(security_guard) and bool(self._preempt_entities)
        self._restore_scene = bool(restore_scene)

        self._lock = asyncio.Lock()
        self._unsub: Callable[[], None] | None = None
        self._snapshot_active = False
        self._preempted_since_snapshot = False
        self._yielded = False
        self._preemption_reason = "none"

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

    def is_preempted(self) -> bool:
        """Fail-closed check across all configured security alert entities."""
        preempted, reason = self._evaluate_entities()
        self._yielded = preempted
        self._preemption_reason = reason
        if preempted and self._snapshot_active:
            self._preempted_since_snapshot = True
        return preempted

    def start(self) -> None:
        self.is_preempted()
        if self._unsub is not None or not self._security_guard:
            return

        @callback
        def _handle_event(event: Event) -> None:
            preempted = self.is_preempted()
            if preempted and self._snapshot_active:
                self._preempted_since_snapshot = True
            res = self._on_preempt_change(preempted)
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
        """Snapshot current light states safely; aborts fail-closed if preemption fires mid-flight."""
        async with self._lock:
            if self.is_preempted():
                return False
            if not self._restore_scene or self._snapshot_active:
                return True

            online = [
                eid
                for eid in entity_ids
                if (st := self._hass.states.get(eid)) is not None
                and str(getattr(st, "state", "")).lower() not in ("unavailable", "unknown")
            ]
            if not online:
                return not self.is_preempted()

            self._preempted_since_snapshot = False
            try:
                await asyncio.wait_for(
                    self._hass.services.async_call(
                        "scene",
                        "create",
                        {"scene_id": SCENE_SNAPSHOT_ID, "snapshot_entities": online},
                        blocking=True,
                    ),
                    timeout=3.0,
                )
                if self.is_preempted():
                    self._preempted_since_snapshot = True
                    try:
                        await asyncio.wait_for(
                            self._hass.services.async_call(
                                "scene", "delete", {"entity_id": f"scene.{SCENE_SNAPSHOT_ID}"}, blocking=False
                            ),
                            timeout=2.0,
                        )
                    except asyncio.TimeoutError:
                        _LOGGER.warning("Scene delete timed out on preemption abort; continuing cleanly")
                    self._snapshot_active = False
                    return False
                self._snapshot_active = True
                return True
            except asyncio.TimeoutError:
                _LOGGER.warning("Scene create timed out; continuing without blocking LumenForge")
                self._snapshot_active = False
                return not self.is_preempted()
            except Exception as exc:
                _LOGGER.debug("Scene snapshot skipped: %s", exc)
                return not self.is_preempted()

    async def async_end_session(self, *, skip_restore: bool = False) -> None:
        """Restore pre-session light states unless preempted or snapshot was invalidated."""
        async with self._lock:
            had_snapshot = self._snapshot_active
            was_preempted = self._preempted_since_snapshot or self.is_preempted()
            self._snapshot_active = False
            self._preempted_since_snapshot = False

            if not had_snapshot:
                return

            scene_eid = f"scene.{SCENE_SNAPSHOT_ID}"
            if skip_restore or was_preempted:
                try:
                    await asyncio.wait_for(
                        self._hass.services.async_call(
                            "scene", "delete", {"entity_id": scene_eid}, blocking=False
                        ),
                        timeout=2.0,
                    )
                except asyncio.TimeoutError:
                    _LOGGER.warning("Scene delete timed out; continuing without blocking LumenForge")
                except Exception as exc:
                    _LOGGER.debug("Scene delete skipped: %s", exc)
                return

            try:
                if self.is_preempted():
                    try:
                        await asyncio.wait_for(
                            self._hass.services.async_call(
                                "scene", "delete", {"entity_id": scene_eid}, blocking=False
                            ),
                            timeout=2.0,
                        )
                    except asyncio.TimeoutError:
                        _LOGGER.warning("Scene delete timed out on preemption; continuing cleanly")
                    return
                await asyncio.wait_for(
                    self._hass.services.async_call(
                        "scene", "turn_on", {"entity_id": scene_eid}, blocking=True
                    ),
                    timeout=3.5,
                )
                await asyncio.sleep(0.05)
                await asyncio.wait_for(
                    self._hass.services.async_call(
                        "scene", "delete", {"entity_id": scene_eid}, blocking=False
                    ),
                    timeout=2.0,
                )
            except asyncio.TimeoutError:
                _LOGGER.warning("Scene restore timed out; continuing without blocking LumenForge")
            except Exception as exc:
                _LOGGER.debug("Scene restore skipped: %s", exc)
