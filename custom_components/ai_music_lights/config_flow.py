"""UI ConfigFlow and OptionsFlow for LumenForge (AI Music Lights)."""

from __future__ import annotations

import re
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
    CONF_GROUP_ORDER,
    CONF_LIGHT_GROUPS,
    CONF_LIGHT_ORDER,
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
    CONF_SPATIAL_MODE,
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
    DEFAULT_SPATIAL_MODE,
    DEFAULT_SYNC_OFFSET_MS,
    DEFAULT_TRANSPORT_MODE,
    DOMAIN,
    MAX_MATTER_BUDGET,
    MAX_SYNC_OFFSET_MS,
    MIN_MATTER_BUDGET,
    MIN_SYNC_OFFSET_MS,
    PERF_PROFILES,
    SPATIAL_MODES,
    TRANSPORT_MODES,
)
from .director import is_safe_local_ollama_url
from .matter_native import is_safe_matter_server_url

CONF_CONFIGURE_LAYOUT = "configure_light_layout"
CONF_GROUP_ORDER_TEXT = "group_order_text"
_ENTITY_LIGHT_RE = re.compile(r"^light\.[a-z0-9_]{1,96}$")
_ENTITY_MEDIA_RE = re.compile(r"^(?:media_player|sensor)\.[a-z0-9_]{1,96}$")
_ENTITY_PREEMPT_RE = re.compile(r"^(?:input_boolean|binary_sensor)\.[a-z0-9_]{1,96}$")
_OLLAMA_MODEL_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,64}$")
_HA_USER_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_MAX_ENTITIES = 64
_MAX_GROUPS = 16


def _filter_entities(raw: Any, pattern: re.Pattern[str]) -> list[str]:
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    for item in raw:
        if isinstance(item, str):
            eid = item.strip()
            if pattern.match(eid) and eid not in out:
                out.append(eid)
        if len(out) >= _MAX_ENTITIES:
            break
    return out


def _sanitize_audio_users(raw: Any) -> str:
    if isinstance(raw, (list, tuple)):
        parts = [str(x).strip() for x in raw if isinstance(x, str)]
    elif isinstance(raw, str):
        parts = [p.strip() for p in raw.split(",")]
    else:
        return ""
    valid = [p for p in dict.fromkeys(parts) if _HA_USER_ID_RE.match(p)][:16]
    return ",".join(valid)


def _safe_model_name(raw: Any) -> str:
    if isinstance(raw, str):
        cand = raw.strip()
        if _OLLAMA_MODEL_RE.match(cand):
            return cand
    return DEFAULT_OLLAMA_MODEL


def _safe_int_bound(raw: Any, default: int, lo: int, hi: int) -> int:
    if isinstance(raw, bool):
        return default
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, val))


def _clean_group_label(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    return "".join(ch for ch in raw if ord(ch) >= 32 and ord(ch) != 127).strip()[:32]


def _normalize_order_list(lights: list[str], raw_order: Any) -> list[str]:
    base = list(dict.fromkeys(str(e).strip() for e in lights if str(e).strip()))
    allowed = set(base)
    out: list[str] = []
    if isinstance(raw_order, (list, tuple)):
        for item in raw_order:
            eid = str(item or "").strip()
            if eid in allowed and eid not in out:
                out.append(eid)
    for eid in base:
        if eid not in out:
            out.append(eid)
    return out


def _normalize_groups_map(lights: list[str], raw_groups: Any) -> dict[str, str]:
    allowed = set(lights)
    out: dict[str, str] = {}
    if isinstance(raw_groups, dict):
        for k, v in raw_groups.items():
            eid = str(k or "").strip()
            if eid in allowed:
                grp = _clean_group_label(v)
                if grp:
                    out[eid] = grp
    return out


def _normalize_group_order_list(
    ordered_lights: list[str], groups_map: dict[str, str], raw_order: Any
) -> list[str]:
    active: list[str] = []
    for eid in ordered_lights:
        g = groups_map.get(eid)
        if g and g not in active:
            active.append(g)
    active_set = set(active)
    out: list[str] = []
    if isinstance(raw_order, str):
        items = [part.strip() for part in raw_order.split(",") if part.strip()]
    elif isinstance(raw_order, (list, tuple)):
        items = [str(part or "").strip() for part in raw_order]
    else:
        items = []
    for item in items:
        g = _clean_group_label(item)
        if g in active_set and g not in out:
            out.append(g)
    for g in active:
        if g not in out:
            out.append(g)
    return out


def _build_schema(defaults: dict[str, Any], *, include_layout_step_toggle: bool = False) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required(
            CONF_LIGHTS, default=defaults.get(CONF_LIGHTS, list(DEFAULT_LIGHTS))
        ): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="light", multiple=True)
        ),
        vol.Optional(
            CONF_SPATIAL_MODE,
            default=defaults.get(CONF_SPATIAL_MODE, DEFAULT_SPATIAL_MODE),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(options=list(SPATIAL_MODES))
        )
        if hasattr(selector, "SelectSelector")
        else vol.In(SPATIAL_MODES),
    }
    if include_layout_step_toggle:
        fields[
            vol.Optional(
                CONF_CONFIGURE_LAYOUT,
                default=bool(defaults.get(CONF_CONFIGURE_LAYOUT, False)),
            )
        ] = selector.BooleanSelector()

    fields.update(
        {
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
    return vol.Schema(fields)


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
            ollama_enabled = False
            ollama_url = DEFAULT_OLLAMA_URL
        raw_lights = _filter_entities(raw.get(CONF_LIGHTS) or DEFAULT_LIGHTS, _ENTITY_LIGHT_RE)
        ordered_lights = _normalize_order_list(raw_lights, raw.get(CONF_LIGHT_ORDER))
        groups_map = _normalize_groups_map(ordered_lights, raw.get(CONF_LIGHT_GROUPS))
        if len(set(groups_map.values())) > _MAX_GROUPS:
            allowed_grps = set(list(dict.fromkeys(groups_map.values()))[:_MAX_GROUPS])
            groups_map = {k: v for k, v in groups_map.items() if v in allowed_grps}
        group_order = _normalize_group_order_list(ordered_lights, groups_map, raw.get(CONF_GROUP_ORDER))
        raw_spatial = str(raw.get(CONF_SPATIAL_MODE, DEFAULT_SPATIAL_MODE)).strip().lower()
        spatial_mode = raw_spatial if raw_spatial in SPATIAL_MODES else DEFAULT_SPATIAL_MODE
        raw_perf = str(raw.get(CONF_PERF_PROFILE, DEFAULT_PERF_PROFILE)).strip().lower()
        perf_profile = raw_perf if raw_perf in PERF_PROFILES else DEFAULT_PERF_PROFILE
        raw_transport = str(raw.get(CONF_TRANSPORT_MODE, DEFAULT_TRANSPORT_MODE)).strip().lower()
        transport_mode = raw_transport if raw_transport in TRANSPORT_MODES else DEFAULT_TRANSPORT_MODE
        raw_matter_ws = str(raw.get(CONF_MATTER_WS_URL, "")).strip()
        data = {
            CONF_LIGHTS: ordered_lights,
            CONF_LIGHT_ORDER: ordered_lights,
            CONF_LIGHT_GROUPS: groups_map,
            CONF_GROUP_ORDER: group_order,
            CONF_SPATIAL_MODE: spatial_mode,
            CONF_MEDIA_ENTITIES: _filter_entities(raw.get(CONF_MEDIA_ENTITIES) or DEFAULT_MEDIA_ENTITIES, _ENTITY_MEDIA_RE),
            CONF_PREEMPT_ENTITIES: _filter_entities(raw.get(CONF_PREEMPT_ENTITIES) or DEFAULT_PREEMPT_ENTITIES, _ENTITY_PREEMPT_RE),
            CONF_MATTER_BUDGET: _safe_int_bound(raw.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET), DEFAULT_MATTER_BUDGET, MIN_MATTER_BUDGET, MAX_MATTER_BUDGET),
            CONF_SECURITY_GUARD: bool(raw.get(CONF_SECURITY_GUARD, True)),
            CONF_RESTORE_SCENE: bool(raw.get(CONF_RESTORE_SCENE, True)),
            CONF_CINEMA_AUTO: bool(raw.get(CONF_CINEMA_AUTO, True)),
            CONF_ALLOW_HARD_BLACKOUT: bool(raw.get(CONF_ALLOW_HARD_BLACKOUT, False)),
            CONF_PHOTOSENSITIVE_GUARD: bool(raw.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD)),
            CONF_SYNC_OFFSET_MS: _safe_int_bound(raw.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS), DEFAULT_SYNC_OFFSET_MS, MIN_SYNC_OFFSET_MS, MAX_SYNC_OFFSET_MS),
            CONF_AUDIO_ALLOWED_USERS: _sanitize_audio_users(raw.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)),
            CONF_OLLAMA_ENABLED: ollama_enabled,
            CONF_OLLAMA_URL: ollama_url,
            CONF_OLLAMA_MODEL: _safe_model_name(raw.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)),
            CONF_PERF_PROFILE: perf_profile,
            CONF_TRANSPORT_MODE: transport_mode,
            CONF_MATTER_WS_URL: raw_matter_ws if is_safe_matter_server_url(raw_matter_ws) else "",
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
            if matter_ws and not is_safe_matter_server_url(matter_ws):
                errors[CONF_MATTER_WS_URL] = "invalid_matter_ws_url"
            raw_model = str(user_input.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)).strip()
            if raw_model and not _OLLAMA_MODEL_RE.match(raw_model):
                errors[CONF_OLLAMA_MODEL] = "invalid_ollama_model"
            if not errors:
                safe_url = ollama_url if is_safe_local_ollama_url(ollama_url) else DEFAULT_OLLAMA_URL
                ordered_lights = _normalize_order_list(
                    _filter_entities(user_input.get(CONF_LIGHTS) or (), _ENTITY_LIGHT_RE), None
                )
                raw_spatial = str(user_input.get(CONF_SPATIAL_MODE, DEFAULT_SPATIAL_MODE)).strip().lower()
                spatial_mode = raw_spatial if raw_spatial in SPATIAL_MODES else DEFAULT_SPATIAL_MODE
                cleaned = {
                    **user_input,
                    CONF_LIGHTS: ordered_lights,
                    CONF_LIGHT_ORDER: ordered_lights,
                    CONF_LIGHT_GROUPS: {},
                    CONF_GROUP_ORDER: [],
                    CONF_MEDIA_ENTITIES: _filter_entities(user_input.get(CONF_MEDIA_ENTITIES) or (), _ENTITY_MEDIA_RE),
                    CONF_PREEMPT_ENTITIES: _filter_entities(user_input.get(CONF_PREEMPT_ENTITIES) or (), _ENTITY_PREEMPT_RE),
                    CONF_MATTER_BUDGET: _safe_int_bound(user_input.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET), DEFAULT_MATTER_BUDGET, MIN_MATTER_BUDGET, MAX_MATTER_BUDGET),
                    CONF_SYNC_OFFSET_MS: _safe_int_bound(user_input.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS), DEFAULT_SYNC_OFFSET_MS, MIN_SYNC_OFFSET_MS, MAX_SYNC_OFFSET_MS),
                    CONF_SPATIAL_MODE: spatial_mode,
                    CONF_PHOTOSENSITIVE_GUARD: bool(user_input.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD)),
                    CONF_AUDIO_ALLOWED_USERS: _sanitize_audio_users(
                        user_input.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)
                    ),
                    CONF_OLLAMA_ENABLED: ollama_enabled,
                    CONF_OLLAMA_URL: safe_url,
                    CONF_OLLAMA_MODEL: _safe_model_name(raw_model),
                    CONF_MATTER_WS_URL: matter_ws,
                }
                return self.async_create_entry(title="LumenForge", data=cleaned)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(user_input or {}),
            errors=errors,
        )


class AiMusicLightsOptionsFlow(config_entries.OptionsFlow):
    """Options flow allowing live light/media/preemption/budget/order/group tuning from the UI."""

    def __init__(self) -> None:
        self._pending_options: dict[str, Any] = {}
        self._layout_fields: list[tuple[str, str, str]] = []  # (entity_id, pos_key, grp_key)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        current.setdefault(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD)
        current.setdefault(CONF_SPATIAL_MODE, DEFAULT_SPATIAL_MODE)

        if user_input is not None:
            ollama_enabled = bool(user_input.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED))
            ollama_url = str(user_input.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL)).strip()
            matter_ws = str(user_input.get(CONF_MATTER_WS_URL, "")).strip()
            if ollama_enabled and not is_safe_local_ollama_url(ollama_url):
                errors[CONF_OLLAMA_URL] = "invalid_local_ollama_url"
            if matter_ws and not is_safe_matter_server_url(matter_ws):
                errors[CONF_MATTER_WS_URL] = "invalid_matter_ws_url"
            raw_model = str(user_input.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)).strip()
            if raw_model and not _OLLAMA_MODEL_RE.match(raw_model):
                errors[CONF_OLLAMA_MODEL] = "invalid_ollama_model"
            if not errors:
                safe_url = ollama_url if is_safe_local_ollama_url(ollama_url) else DEFAULT_OLLAMA_URL
                want_layout = bool(user_input.get(CONF_CONFIGURE_LAYOUT, False))
                raw_selected = _filter_entities(user_input.get(CONF_LIGHTS) or (), _ENTITY_LIGHT_RE)
                ordered_lights = _normalize_order_list(raw_selected, current.get(CONF_LIGHT_ORDER))
                groups_map = _normalize_groups_map(ordered_lights, current.get(CONF_LIGHT_GROUPS))
                group_order = _normalize_group_order_list(
                    ordered_lights, groups_map, current.get(CONF_GROUP_ORDER)
                )
                raw_spatial = str(user_input.get(CONF_SPATIAL_MODE, current[CONF_SPATIAL_MODE])).strip().lower()
                spatial_mode = raw_spatial if raw_spatial in SPATIAL_MODES else DEFAULT_SPATIAL_MODE
                cleaned = {
                    k: v for k, v in user_input.items() if k != CONF_CONFIGURE_LAYOUT
                }
                cleaned.update(
                    {
                        CONF_LIGHTS: ordered_lights,
                        CONF_LIGHT_ORDER: ordered_lights,
                        CONF_LIGHT_GROUPS: groups_map,
                        CONF_GROUP_ORDER: group_order,
                        CONF_MEDIA_ENTITIES: _filter_entities(user_input.get(CONF_MEDIA_ENTITIES) or (), _ENTITY_MEDIA_RE),
                        CONF_PREEMPT_ENTITIES: _filter_entities(user_input.get(CONF_PREEMPT_ENTITIES) or (), _ENTITY_PREEMPT_RE),
                        CONF_MATTER_BUDGET: _safe_int_bound(user_input.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET), DEFAULT_MATTER_BUDGET, MIN_MATTER_BUDGET, MAX_MATTER_BUDGET),
                        CONF_SYNC_OFFSET_MS: _safe_int_bound(user_input.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS), DEFAULT_SYNC_OFFSET_MS, MIN_SYNC_OFFSET_MS, MAX_SYNC_OFFSET_MS),
                        CONF_SPATIAL_MODE: spatial_mode,
                        CONF_PHOTOSENSITIVE_GUARD: bool(user_input.get(
                            CONF_PHOTOSENSITIVE_GUARD, current[CONF_PHOTOSENSITIVE_GUARD]
                        )),
                        CONF_AUDIO_ALLOWED_USERS: _sanitize_audio_users(
                            user_input.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)
                        ),
                        CONF_OLLAMA_ENABLED: ollama_enabled,
                        CONF_OLLAMA_URL: safe_url,
                        CONF_OLLAMA_MODEL: _safe_model_name(raw_model),
                        CONF_MATTER_WS_URL: matter_ws,
                    }
                )
                if want_layout and ordered_lights:
                    self._pending_options = cleaned
                    return await self.async_step_light_layout()
                return self.async_create_entry(title="", data=cleaned)

        return self.async_show_form(
            step_id="init",
            data_schema=_build_schema(user_input or current, include_layout_step_toggle=True),
            errors=errors,
        )

    async def async_step_light_layout(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: Number each configured light (1..N) for wave order and assign custom groups."""
        ordered_lights = list(self._pending_options.get(CONF_LIGHT_ORDER) or ())
        groups_map = dict(self._pending_options.get(CONF_LIGHT_GROUPS) or {})
        group_order = list(self._pending_options.get(CONF_GROUP_ORDER) or ())
        n = max(1, len(ordered_lights))

        if user_input is not None and self._layout_fields:
            ranked: list[tuple[int, int, str]] = []
            new_groups: dict[str, str] = {}
            for prior_idx, (eid, pos_key, grp_key) in enumerate(self._layout_fields):
                try:
                    pos = int(round(float(user_input.get(pos_key, prior_idx + 1))))
                except (TypeError, ValueError):
                    pos = prior_idx + 1
                pos = max(1, min(n * 2, pos))
                ranked.append((pos, prior_idx, eid))
                grp = _clean_group_label(user_input.get(grp_key, ""))
                if grp:
                    if grp not in new_groups.values() and len(set(new_groups.values())) >= _MAX_GROUPS:
                        continue
                    new_groups[eid] = grp

            ranked.sort(key=lambda item: (item[0], item[1]))
            new_order = [eid for _, _, eid in ranked]
            raw_grp_order = user_input.get(CONF_GROUP_ORDER_TEXT, "")
            new_group_order = _normalize_group_order_list(new_order, new_groups, raw_grp_order)
            final_opts = {
                **self._pending_options,
                CONF_LIGHTS: new_order,
                CONF_LIGHT_ORDER: new_order,
                CONF_LIGHT_GROUPS: new_groups,
                CONF_GROUP_ORDER: new_group_order,
            }
            return self.async_create_entry(title="", data=final_opts)

        schema_fields: dict[Any, Any] = {}
        self._layout_fields = []
        box_mode = getattr(selector.NumberSelectorMode, "BOX", selector.NumberSelectorMode.SLIDER)
        for idx, eid in enumerate(ordered_lights, start=1):
            label = eid
            hass_obj = getattr(self, "hass", None)
            if hass_obj is not None and hasattr(hass_obj, "states"):
                st = hass_obj.states.get(eid)
                attrs = getattr(st, "attributes", None) or {}
                if attrs.get("friendly_name"):
                    label = str(attrs["friendly_name"])[:40]
            pos_key = f"#{idx} {label} — Position"
            grp_key = f"#{idx} {label} — Group"
            self._layout_fields.append((eid, pos_key, grp_key))
            schema_fields[vol.Required(pos_key, default=idx)] = selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=n, step=1, mode=box_mode)
            )
            schema_fields[vol.Optional(grp_key, default=groups_map.get(eid, ""))] = selector.TextSelector()

        schema_fields[
            vol.Optional(CONF_GROUP_ORDER_TEXT, default=", ".join(group_order))
        ] = selector.TextSelector()

        return self.async_show_form(
            step_id="light_layout",
            data_schema=vol.Schema(schema_fields),
        )
