"""Security Alert Preemption Guard and race-safe Session Scene Snapshot/Restore."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import logging

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

from .const import SCENE_SNAPSHOT_ID

_LOGGER = logging.getLogger(__name__)


class PreemptionManager:
    """Ensures configured security alert booleans always take instant priority and restores scenes."""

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
        self._security_guard = security_guard and bool(self._preempt_entities)
        self._restore_scene = restore_scene

        self._lock = asyncio.Lock()
        self._unsub: Callable[[], None] | None = None
        self._snapshot_active = False
        self._yielded = False

    @property
    def yielded_to_security(self) -> bool:
        return self.is_preempted()

    def is_preempted(self) -> bool:
        """Check live state of all configured security alert booleans."""
        if not self._security_guard:
            self._yielded = False
            return False
        for eid in self._preempt_entities:
            st = self._hass.states.get(eid)
            if st is not None and str(st.state).lower() == "on":
                self._yielded = True
                return True
        self._yielded = False
        return False

    def start(self) -> None:
        self.is_preempted()
        if self._unsub is not None or not self._security_guard:
            return

        @callback
        def _handle_event(event: Event) -> None:
            preempted = self.is_preempted()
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
        """Snapshot current light states safely; aborts if security alert fires mid-flight."""
        async with self._lock:
            if not self._restore_scene or self._snapshot_active or self.is_preempted():
                return not self.is_preempted()
            online = [
                eid
                for eid in entity_ids
                if (st := self._hass.states.get(eid)) is not None
                and str(st.state).lower() not in ("unavailable", "unknown")
            ]
            if not online:
                return not self.is_preempted()
            try:
                await self._hass.services.async_call(
                    "scene",
                    "create",
                    {"scene_id": SCENE_SNAPSHOT_ID, "snapshot_entities": online},
                    blocking=True,
                )
                # Re-check preemption after await to prevent mid-flight race condition.
                if self.is_preempted():
                    await self._hass.services.async_call(
                        "scene", "delete", {"entity_id": f"scene.{SCENE_SNAPSHOT_ID}"}, blocking=False
                    )
                    self._snapshot_active = False
                    return False
                self._snapshot_active = True
                return True
            except Exception as exc:
                _LOGGER.debug("Scene snapshot skipped: %s", exc)
                return not self.is_preempted()

    async def async_end_session(self, *, skip_restore: bool = False) -> None:
        """Restore pre-session light states and delete temporary scene (unless security alert owns lights)."""
        async with self._lock:
            if not self._snapshot_active:
                return
            self._snapshot_active = False
            scene_eid = f"scene.{SCENE_SNAPSHOT_ID}"
            if skip_restore or self.is_preempted():
                try:
                    await self._hass.services.async_call(
                        "scene", "delete", {"entity_id": scene_eid}, blocking=False
                    )
                except Exception:
                    pass
                return

            try:
                await self._hass.services.async_call(
                    "scene", "turn_on", {"entity_id": scene_eid}, blocking=True
                )
                await asyncio.sleep(0.25)
                await self._hass.services.async_call(
                    "scene", "delete", {"entity_id": scene_eid}, blocking=False
                )
            except Exception as exc:
                _LOGGER.debug("Scene restore skipped: %s", exc)
