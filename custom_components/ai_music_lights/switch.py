"""Switch platform for LumenForge (AI Music Lights)."""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AiMusicLightsRuntime, async_require_control_admin, device_info_for_entry
from .const import DOMAIN, SIGNAL_STATE_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Music Lights switch entities."""
    runtime: AiMusicLightsRuntime = hass.data[DOMAIN]["runtime"]
    async_add_entities([
        AiMusicLightsMasterSwitch(runtime, entry.entry_id),
        AiMusicLightsForceShowSwitch(runtime, entry.entry_id),
        AiMusicLightsPhotosensitiveGuardSwitch(runtime, entry.entry_id),
    ])


class _BaseSwitch(SwitchEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)
        self._last_written_value: bool | None = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _refresh() -> None:
            cur = self.is_on
            if cur != self._last_written_value:
                self._last_written_value = cur
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, _refresh))


class AiMusicLightsMasterSwitch(_BaseSwitch):
    """Master ON/OFF switch for LumenForge (AI Music Lights)."""

    _attr_name = "Lighting engine"
    _attr_unique_id = "ai_music_lights_master_switch"
    _attr_icon = "mdi:music-note-plus"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        entry = self.registry_entry
        if entry is not None and entry.area_id is not None and entry.name == "":
            from homeassistant.helpers import entity_registry as er

            # Old HA versions could store an explicit empty name with an entity area.
            er.async_get(self.hass).async_update_entity(entry.entity_id, name=self._attr_name)

    @property
    def is_on(self) -> bool:
        return self._runtime.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        task = self._runtime.set_enabled(False)
        if task is not None:
            await asyncio.shield(task)


class AiMusicLightsForceShowSwitch(_BaseSwitch):
    """Live Show Mode switch (runs choreography immediately without waiting for playback)."""

    _attr_name = "Live Show Mode"
    _attr_unique_id = "ai_music_lights_force_show"
    _attr_icon = "mdi:spotlight-beam"

    @property
    def is_on(self) -> bool:
        return self._runtime.force_show

    async def async_turn_on(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_force_show(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_force_show(False)


class AiMusicLightsPhotosensitiveGuardSwitch(_BaseSwitch):
    """Control optional light-command damping for the current integration session."""

    _attr_name = "Photosensitive Guard"
    _attr_unique_id = "ai_music_lights_photosensitive_guard"
    _attr_icon = "mdi:lightbulb-alert-outline"

    @property
    def is_on(self) -> bool:
        return self._runtime.guard.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_photosensitive_guard(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_photosensitive_guard(False)
