"""Sensor platform for LumenForge (Low-Churn Coarse Status Sensor — Zero Sensitive Leaks)."""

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
    """Low-churn coarse status sensor (detailed diagnostics stay in admin-only WS RAM)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_name = "Status"
    _attr_unique_id = "ai_music_lights_status"
    _attr_icon = "mdi:pulse"

    def __init__(self, runtime: AiMusicLightsRuntime, entry_id: str) -> None:
        self._runtime = runtime
        self._attr_device_info = device_info_for_entry(entry_id)
        self._last_published: tuple[str, tuple[tuple[str, Any], ...]] | None = None
        self._cached_state: str = "idle"
        self._cached_attrs: dict[str, Any] = {}

    def _build_public_state(self) -> tuple[str, dict[str, Any]]:
        snap = self._runtime.get_telemetry_snapshot()
        raw_status = str(snap.get("status", "idle"))
        # Do not leak internal security-sensor failure modes or raw LLM infra to non-admins.
        if raw_status == "preempted_by_security":
            coarse_status = "paused"
        elif raw_status in ("idle", "active", "paused", "disabled", "calibrating"):
            coarse_status = raw_status
        else:
            coarse_status = "active" if snap.get("enabled") else "disabled"

        ai_backend = str(snap.get("ai_backend", ""))
        ai_mode = "enabled" if ai_backend.startswith("ollama:") else "disabled"
        attrs: dict[str, Any] = {
            "effect": snap["effect"],
            "palette": snap["palette"],
            "spatial_mode": snap.get("spatial_mode", "ordered"),
            "ai_mode": ai_mode,
            "audio_source": snap["audio_source"],
            "online_lights": snap["online_lights"],
            "security_preempted": bool(snap["security_preempted"]),
        }
        return coarse_status, attrs

    async def async_added_to_hass(self) -> None:
        @callback
        def _refresh() -> None:
            state_val, attrs = self._build_public_state()
            sig = (state_val, tuple(sorted(attrs.items())))
            if sig != self._last_published:
                self._cached_state = state_val
                self._cached_attrs = attrs
                self._last_published = sig
                self.async_write_ha_state()

        state_val, attrs = self._build_public_state()
        self._cached_state = state_val
        self._cached_attrs = attrs
        self._last_published = (state_val, tuple(sorted(attrs.items())))
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_STATE_UPDATE, _refresh))

    @property
    def native_value(self) -> str:
        return self._cached_state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self._cached_attrs)
