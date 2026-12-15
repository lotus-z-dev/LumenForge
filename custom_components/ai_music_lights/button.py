"""Button platform for AI Music Lights v2 (Empirical 3s Matter RTT Calibrator)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AiMusicLightsRuntime, async_require_control_admin, device_info_for_entry
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Music Lights button entities."""
    runtime: AiMusicLightsRuntime = hass.data[DOMAIN]["runtime"]
    async_add_entities([AiMusicLightsCalibrateButton(runtime, entry.entry_id)])


class AiMusicLightsCalibrateButton(ButtonEntity):
    """Runs a 3-second safe empirical RTT probe across all configured Matter bulbs."""

    _attr_has_entity_name = True
    _attr_name = "Calibrate Matter"
    _attr_unique_id = "ai_music_lights_calibrate"
    _attr_icon = "mdi:tune-vertical"

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)

    async def async_press(self) -> None:
        await async_require_control_admin(self.hass, self._context)
        await self._runtime.async_calibrate()
