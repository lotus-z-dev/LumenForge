"""Select platform for LumenForge (Effect Mode & Palette)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AiMusicLightsRuntime, async_require_control_admin, device_info_for_entry
from .const import DOMAIN, PALETTE_OPTIONS, PERF_PROFILES, SHOW_EFFECTS, SIGNAL_STATE_UPDATE, SPATIAL_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Music Lights select entities."""
    runtime: AiMusicLightsRuntime = hass.data[DOMAIN]["runtime"]
    async_add_entities([
        AiMusicLightsEffectSelect(runtime, entry.entry_id),
        AiMusicLightsPaletteSelect(runtime, entry.entry_id),
        AiMusicLightsSpatialModeSelect(runtime, entry.entry_id),
        AiMusicLightsPerfProfileSelect(runtime, entry.entry_id),
    ])


class _BaseSelect(SelectEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)
        self._last_written_value: str | None = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _refresh() -> None:
            cur = self.current_option
            if cur != self._last_written_value:
                self._last_written_value = cur
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, _refresh))


class AiMusicLightsEffectSelect(_BaseSelect):
    """Effect choreography selector."""

    _attr_name = "Effect"
    _attr_unique_id = "ai_music_lights_effect_select"
    _attr_icon = "mdi:creation"
    _attr_options = list(SHOW_EFFECTS)

    @property
    def current_option(self) -> str:
        return self._runtime.effect_mode

    async def async_select_option(self, option: str) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_effect_mode(option)


class AiMusicLightsPaletteSelect(_BaseSelect):
    """Curated color palette override selector."""

    _attr_name = "Palette"
    _attr_unique_id = "ai_music_lights_palette_select"
    _attr_icon = "mdi:palette"
    _attr_options = list(PALETTE_OPTIONS)

    @property
    def current_option(self) -> str:
        return self._runtime.palette_name

    async def async_select_option(self, option: str) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_palette_name(option)


class AiMusicLightsSpatialModeSelect(_BaseSelect):
    """Spatial choreography distribution selector (ordered / uniform / groups / ha_areas)."""

    _attr_name = "Spatial Mode"
    _attr_unique_id = "ai_music_lights_spatial_mode_select"
    _attr_icon = "mdi:wave"
    _attr_options = list(SPATIAL_MODES)

    @property
    def current_option(self) -> str:
        return self._runtime.spatial_mode

    async def async_select_option(self, option: str) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_spatial_mode(option)


class AiMusicLightsPerfProfileSelect(_BaseSelect):
    """Adaptive resource/performance profile selector."""

    _attr_name = "Performance Profile"
    _attr_unique_id = "ai_music_lights_perf_profile_select"
    _attr_icon = "mdi:tune-variant"
    _attr_options = list(PERF_PROFILES)

    @property
    def current_option(self) -> str:
        return self._runtime.perf_profile

    async def async_select_option(self, option: str) -> None:
        await async_require_control_admin(self.hass, self._context)
        self._runtime.set_perf_profile(option)
