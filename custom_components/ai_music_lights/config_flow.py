"""UI ConfigFlow and OptionsFlow for LumenForge (AI Music Lights)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ALLOW_HARD_BLACKOUT,
    CONF_AUDIO_ALLOWED_USERS,
    CONF_CINEMA_AUTO,
    CONF_LIGHTS,
    CONF_MATTER_BUDGET,
    CONF_MATTER_WS_URL,
    CONF_MEDIA_ENTITIES,
    CONF_OLLAMA_ENABLED,
    CONF_OLLAMA_MODEL,
    CONF_OLLAMA_URL,
    CONF_PREEMPT_ENTITIES,
    CONF_PERF_PROFILE,
    CONF_PHOTOSENSITIVE_GUARD,
    CONF_RESTORE_SCENE,
    CONF_SECURITY_GUARD,
    CONF_SYNC_OFFSET_MS,
    CONF_TRANSPORT_MODE,
    DEFAULT_AUDIO_ALLOWED_USERS,
    DEFAULT_LIGHTS,
    DEFAULT_MATTER_BUDGET,
    DEFAULT_MATTER_WS_URL,
    DEFAULT_MEDIA_ENTITIES,
    DEFAULT_OLLAMA_ENABLED,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_PERF_PROFILE,
    DEFAULT_PHOTOSENSITIVE_GUARD,
    DEFAULT_PREEMPT_ENTITIES,
    DEFAULT_SYNC_OFFSET_MS,
    DEFAULT_TRANSPORT_MODE,
    DOMAIN,
    MAX_MATTER_BUDGET,
    MAX_SYNC_OFFSET_MS,
    MIN_MATTER_BUDGET,
    MIN_SYNC_OFFSET_MS,
    PERF_PROFILES,
    TRANSPORT_MODES,
)
from .director import is_safe_local_ollama_url
from .matter_native import is_safe_matter_server_url


def _build_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_LIGHTS, default=defaults.get(CONF_LIGHTS, list(DEFAULT_LIGHTS))
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="light", multiple=True)
            ),
            vol.Required(
                CONF_MEDIA_ENTITIES,
                default=defaults.get(CONF_MEDIA_ENTITIES, list(DEFAULT_MEDIA_ENTITIES)),
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["media_player", "sensor"], multiple=True)
            ),
            vol.Optional(
                CONF_PREEMPT_ENTITIES,
                default=defaults.get(CONF_PREEMPT_ENTITIES, list(DEFAULT_PREEMPT_ENTITIES)),
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=["input_boolean", "binary_sensor"], multiple=True)
            ),
            vol.Optional(
                CONF_MATTER_BUDGET,
                default=defaults.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_MATTER_BUDGET,
                    max=MAX_MATTER_BUDGET,
                    step=1,
                    unit_of_measurement="cmd/s",
                    mode=selector.NumberSelectorMode.SLIDER,
                )
            ),
            vol.Optional(
                CONF_SECURITY_GUARD, default=defaults.get(CONF_SECURITY_GUARD, True)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_RESTORE_SCENE, default=defaults.get(CONF_RESTORE_SCENE, True)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_CINEMA_AUTO, default=defaults.get(CONF_CINEMA_AUTO, True)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_ALLOW_HARD_BLACKOUT,
                default=defaults.get(CONF_ALLOW_HARD_BLACKOUT, False),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_PHOTOSENSITIVE_GUARD,
                default=defaults.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_SYNC_OFFSET_MS,
                default=defaults.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SYNC_OFFSET_MS,
                    max=MAX_SYNC_OFFSET_MS,
                    step=10,
                    unit_of_measurement="ms",
                    mode=selector.NumberSelectorMode.SLIDER,
                )
            ),
            vol.Optional(
                CONF_AUDIO_ALLOWED_USERS,
                default=defaults.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS),
            ): selector.TextSelector(),
            vol.Optional(
                CONF_OLLAMA_ENABLED,
                default=defaults.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_OLLAMA_URL,
                default=defaults.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL),
            ): selector.TextSelector(),
            vol.Optional(
                CONF_OLLAMA_MODEL,
                default=defaults.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL),
            ): selector.TextSelector(),
            vol.Optional(
                CONF_PERF_PROFILE,
                default=defaults.get(CONF_PERF_PROFILE, DEFAULT_PERF_PROFILE),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(PERF_PROFILES))
            )
            if hasattr(selector, "SelectSelector")
            else vol.In(PERF_PROFILES),
            vol.Optional(
                CONF_TRANSPORT_MODE,
                default=defaults.get(CONF_TRANSPORT_MODE, DEFAULT_TRANSPORT_MODE),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(TRANSPORT_MODES))
            )
            if hasattr(selector, "SelectSelector")
            else vol.In(TRANSPORT_MODES),
            vol.Optional(
                CONF_MATTER_WS_URL,
                default=defaults.get(CONF_MATTER_WS_URL, DEFAULT_MATTER_WS_URL),
            ): selector.TextSelector(),
        }
    )


class AiMusicLightsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Single-instance config flow for LumenForge."""

    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AiMusicLightsOptionsFlow:
        return AiMusicLightsOptionsFlow()

    async def async_step_import(
        self, import_data: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Auto-create the single ConfigEntry from YAML on first boot."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        raw = import_data or {}
        ollama_enabled = bool(raw.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED))
        ollama_url = str(raw.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL)).strip()
        if not is_safe_local_ollama_url(ollama_url):
            ollama_url = DEFAULT_OLLAMA_URL
        data = {
            CONF_LIGHTS: list(raw.get(CONF_LIGHTS) or DEFAULT_LIGHTS),
            CONF_MEDIA_ENTITIES: list(raw.get(CONF_MEDIA_ENTITIES) or DEFAULT_MEDIA_ENTITIES),
            CONF_PREEMPT_ENTITIES: list(raw.get(CONF_PREEMPT_ENTITIES) or DEFAULT_PREEMPT_ENTITIES),
            CONF_MATTER_BUDGET: int(raw.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET)),
            CONF_SECURITY_GUARD: bool(raw.get(CONF_SECURITY_GUARD, True)),
            CONF_RESTORE_SCENE: bool(raw.get(CONF_RESTORE_SCENE, True)),
            CONF_CINEMA_AUTO: bool(raw.get(CONF_CINEMA_AUTO, True)),
            CONF_ALLOW_HARD_BLACKOUT: bool(raw.get(CONF_ALLOW_HARD_BLACKOUT, False)),
            CONF_PHOTOSENSITIVE_GUARD: bool(raw.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD)),
            CONF_SYNC_OFFSET_MS: int(
                max(
                    MIN_SYNC_OFFSET_MS,
                    min(MAX_SYNC_OFFSET_MS, int(raw.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS))),
                )
            ),
            CONF_AUDIO_ALLOWED_USERS: str(raw.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)).strip(),
            CONF_OLLAMA_ENABLED: ollama_enabled,
            CONF_OLLAMA_URL: ollama_url,
            CONF_OLLAMA_MODEL: str(raw.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)).strip(),
            CONF_PERF_PROFILE: str(raw.get(CONF_PERF_PROFILE, DEFAULT_PERF_PROFILE)).strip() or DEFAULT_PERF_PROFILE,
            CONF_TRANSPORT_MODE: str(raw.get(CONF_TRANSPORT_MODE, DEFAULT_TRANSPORT_MODE)).strip() or DEFAULT_TRANSPORT_MODE,
            CONF_MATTER_WS_URL: (
                str(raw.get(CONF_MATTER_WS_URL, "")).strip()
                if is_safe_matter_server_url(str(raw.get(CONF_MATTER_WS_URL, "")))
                else ""
            ),
        }
        return self.async_create_entry(title="LumenForge", data=data)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle manual UI setup."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}

        if user_input is not None:
            ollama_enabled = bool(user_input.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED))
            ollama_url = str(user_input.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL)).strip()
            matter_ws = str(user_input.get(CONF_MATTER_WS_URL, "")).strip()
            if ollama_enabled and not is_safe_local_ollama_url(ollama_url):
                errors[CONF_OLLAMA_URL] = "invalid_local_ollama_url"
            elif matter_ws and not is_safe_matter_server_url(matter_ws):
                errors[CONF_MATTER_WS_URL] = "invalid_matter_ws_url"
            else:
                safe_url = ollama_url if is_safe_local_ollama_url(ollama_url) else DEFAULT_OLLAMA_URL
                cleaned = {
                    **user_input,
                    CONF_PHOTOSENSITIVE_GUARD: user_input.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD),
                    CONF_AUDIO_ALLOWED_USERS: str(
                        user_input.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)
                    ).strip(),
                    CONF_OLLAMA_ENABLED: ollama_enabled,
                    CONF_OLLAMA_URL: safe_url,
                    CONF_OLLAMA_MODEL: str(user_input.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)).strip(),
                    CONF_MATTER_WS_URL: matter_ws,
                }
                return self.async_create_entry(title="LumenForge", data=cleaned)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(user_input or {}),
            errors=errors,
        )


class AiMusicLightsOptionsFlow(config_entries.OptionsFlow):
    """Options flow allowing live light/media/preemption/budget tuning from the UI."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        current.setdefault(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD)

        if user_input is not None:
            ollama_enabled = bool(user_input.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED))
            ollama_url = str(user_input.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL)).strip()
            matter_ws = str(user_input.get(CONF_MATTER_WS_URL, "")).strip()
            if ollama_enabled and not is_safe_local_ollama_url(ollama_url):
                errors[CONF_OLLAMA_URL] = "invalid_local_ollama_url"
            elif matter_ws and not is_safe_matter_server_url(matter_ws):
                errors[CONF_MATTER_WS_URL] = "invalid_matter_ws_url"
            else:
                safe_url = ollama_url if is_safe_local_ollama_url(ollama_url) else DEFAULT_OLLAMA_URL
                cleaned = {
                    **user_input,
                    CONF_PHOTOSENSITIVE_GUARD: user_input.get(CONF_PHOTOSENSITIVE_GUARD, current[CONF_PHOTOSENSITIVE_GUARD]),
                    CONF_AUDIO_ALLOWED_USERS: str(
                        user_input.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)
                    ).strip(),
                    CONF_OLLAMA_ENABLED: ollama_enabled,
                    CONF_OLLAMA_URL: safe_url,
                    CONF_OLLAMA_MODEL: str(user_input.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)).strip(),
                    CONF_MATTER_WS_URL: matter_ws,
                }
                return self.async_create_entry(title="", data=cleaned)

        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(user_input or current),
            errors=errors,
        )
