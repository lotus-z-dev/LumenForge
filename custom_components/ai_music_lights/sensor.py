"""Sensor platform for LumenForge (Low-Churn Status Sensor — Zero Volatile Recorder Writes)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AiMusicLightsRuntime, device_info_for_entry
from .const import DOMAIN, SIGNAL_STATE_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Music Lights status sensor."""
    runtime: AiMusicLightsRuntime = hass.data[DOMAIN]["runtime"]
    async_add_entities([AiMusicLightsStatusSensor(runtime, entry.entry_id)])


class AiMusicLightsStatusSensor(SensorEntity):
    """Low-churn coarse status sensor (high-frequency telemetry stays in WebSocket RAM only)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_name = "Status"
    _attr_unique_id = "ai_music_lights_status"
    _attr_icon = "mdi:pulse"

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)
        self._last_published: tuple[str, tuple[tuple[str, Any], ...]] | None = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _refresh() -> None:
            sig = (self.native_value, tuple(sorted(self.extra_state_attributes.items())))
            if sig != self._last_published:
                self._last_published = sig
                self.async_write_ha_state()

        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, _refresh))

    @property
    def native_value(self) -> str:
        return str(self._runtime.get_telemetry_snapshot().get("status", "idle"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snap = self._runtime.get_telemetry_snapshot()
        return {
            "effect": snap["effect"],
            "palette": snap["palette"],
            "spatial_mode": snap.get("spatial_mode", "ordered"),
            "mood": snap["mood"],
            "ai_backend": snap["ai_backend"],
            "audio_source": snap["audio_source"],
            "online_lights": snap["online_lights"],
            "security_preempted": snap["security_preempted"],
            "preemption_reason": snap["preemption_reason"],
        }
