"""Number platform for LumenForge (Intensity, Speed, Matter Bridge Budget)."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AiMusicLightsRuntime, async_require_control_admin, device_info_for_entry
from .const import (
    DEFAULT_SYNC_OFFSET_MS,
    DOMAIN,
    MAX_MATTER_BUDGET,
    MAX_SYNC_OFFSET_MS,
    MIN_MATTER_BUDGET,
    MIN_SYNC_OFFSET_MS,
    SIGNAL_STATE_UPDATE,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Music Lights number entities."""
    runtime: AiMusicLightsRuntime = hass.data[DOMAIN]["runtime"]
    async_add_entities([
        AiMusicLightsIntensityNumber(runtime, entry.entry_id),
        AiMusicLightsSpeedNumber(runtime, entry.entry_id),
        AiMusicLightsBudgetNumber(runtime, entry.entry_id),
        AiMusicLightsSyncOffsetNumber(runtime, entry.entry_id),
    ])


class _BaseNumber(NumberEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_mode = NumberMode.SLIDER

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)
        self._last_written_value: float | None = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _refresh() -> None:
            cur = self.native_value
            if cur != self._last_written_value:
                self._last_written_value = cur
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, _refresh))


class AiMusicLightsIntensityNumber(_BaseNumber):
    """Master brightness intensity scale (10-100%)."""

    _attr_name = "Intensity"
    _attr_unique_id = "ai_music_lights_intensity"
    _attr_icon = "mdi:brightness-6"
    _attr_native_min_value = 10.0
    _attr_native_max_value = 100.0
    _attr_native_step = 5.0
    _attr_native_unit_of_measurement = "%"

    @property
    def native_value(self) -> float:
        return self._runtime.intensity_pct

    async def async_set_native_value(self, value: float) -> None:
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_intensity(value)


class AiMusicLightsSpeedNumber(_BaseNumber):
    """Choreography speed multiplier (0.5x - 2.5x)."""

    _attr_name = "Speed"
    _attr_unique_id = "ai_music_lights_speed"
    _attr_icon = "mdi:speedometer"
    _attr_native_min_value = 0.5
    _attr_native_max_value = 2.5
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = "x"

    @property
    def native_value(self) -> float:
        return self._runtime.speed_mult

    async def async_set_native_value(self, value: float) -> None:
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_speed(value)


class AiMusicLightsBudgetNumber(_BaseNumber):
    """Global Matter bridge rate budget (8 - 40 cmd/s)."""

    _attr_name = "Matter Budget"
    _attr_unique_id = "ai_music_lights_matter_budget"
    _attr_icon = "mdi:gauge"
    _attr_native_min_value = float(MIN_MATTER_BUDGET)
    _attr_native_max_value = float(MAX_MATTER_BUDGET)
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = "cmd/s"

    @property
    def native_value(self) -> float:
        return self._runtime.matter_budget

    async def async_set_native_value(self, value: float) -> None:
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_matter_budget(value)


class AiMusicLightsSyncOffsetNumber(_BaseNumber):
    """Accessible manual sync offset (-250ms ahead .. +250ms behind)."""

    _attr_name = "Music Sync Offset"
    _attr_unique_id = "ai_music_lights_sync_offset"
    _attr_icon = "mdi:clock-sync"
    _attr_native_min_value = float(MIN_SYNC_OFFSET_MS)
    _attr_native_max_value = float(MAX_SYNC_OFFSET_MS)
    _attr_native_step = 10.0
    _attr_native_unit_of_measurement = "ms"

    @property
    def native_value(self) -> float:
        return getattr(self._runtime, "sync_offset_ms", float(DEFAULT_SYNC_OFFSET_MS))

    async def async_set_native_value(self, value: float) -> None:
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_sync_offset_ms(value)
