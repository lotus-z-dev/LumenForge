"""Home Assistant integration: LumenForge (AI Music Lights — Matter Hyper-Engine)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace
import logging
import math
import time
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.typing import ConfigType

from .audio_ws import AudioFrameStore, async_register_ws_commands
from .const import (
    BRAND_NAME,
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
    CONF_PERF_PROFILE,
    CONF_PHOTOSENSITIVE_GUARD,
    CONF_PREEMPT_ENTITIES,
    CONF_RESTORE_SCENE,
    CONF_SECURITY_GUARD,
    CONF_SPATIAL_MODE,
    CONF_SYNC_OFFSET_MS,
    CONF_TRANSPORT_MODE,
    DEFAULT_AUDIO_ALLOWED_USERS,
    DEFAULT_CONTRAST_PCT,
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
    EFFECTS,
    FRONTEND_CARD_URL,
    MAX_CONTRAST_PCT,
    MAX_MATTER_BUDGET,
    MAX_SYNC_OFFSET_MS,
    MIN_MATTER_BUDGET,
    MIN_SYNC_OFFSET_MS,
    PALETTE_OPTIONS,
    PERF_PROFILES,
    SIGNAL_STATE_UPDATE,
    SPATIAL_MODES,
    TRANSPORT_MODES,
    VERSION,
    canonical_effect,
)
from .director import AiLightingDirector
from .effects import ChoreographyPlan, compute_choreography_tick
from .lumen_adaptive import LumenAdaptiveGovernor, ResourceTelemetry
from .lumen_clock import LumenClock
from .lumen_guard import PhotosensitiveGuard
from .lumen_hardware import HardwareProfileRegistry
from .lumen_predict import PredictiveTransitionOptimizer
from .matter_groupcast import MatterGroupManager
from .matter_native import (
    MatterBatchStatusError,
    MatterNativeBridge,
    MatterNodeTarget,
    build_color_command,
    build_level_command,
    discover_matter_ws_url_from_hass,
    parse_matter_entity_address,
    parse_matter_node_attributes,
)
from .media_watcher import MediaSnapshot, MediaWatcher
from .preemption import PreemptionManager
from .scheduler import EffectTrace, MatterHyperScheduler

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.BUTTON,
    Platform.SENSOR,
]

CONFIG_SCHEMA = vol.Schema(
    {
        vol.Optional(DOMAIN): vol.Any(
            None,
            vol.Schema(
                {
                    vol.Optional(CONF_LIGHTS): vol.All([str], vol.Length(max=64)),
                    vol.Optional(CONF_LIGHT_ORDER): vol.All([str], vol.Length(max=64)),
                    vol.Optional(CONF_LIGHT_GROUPS): vol.All({str: vol.All(str, vol.Length(max=32))}, vol.Length(max=64)),
                    vol.Optional(CONF_GROUP_ORDER): vol.All([vol.All(str, vol.Length(max=32))], vol.Length(max=16)),
                    vol.Optional(CONF_SPATIAL_MODE): vol.In(SPATIAL_MODES),
                    vol.Optional(CONF_MEDIA_ENTITIES): vol.All([str], vol.Length(max=64)),
                    vol.Optional(CONF_PREEMPT_ENTITIES): vol.All([str], vol.Length(max=64)),
                    vol.Optional(CONF_MATTER_BUDGET): vol.All(int, vol.Range(min=MIN_MATTER_BUDGET, max=MAX_MATTER_BUDGET)),
                    vol.Optional(CONF_SECURITY_GUARD): bool,
                    vol.Optional(CONF_RESTORE_SCENE): bool,
                    vol.Optional(CONF_CINEMA_AUTO): bool,
                    vol.Optional(CONF_ALLOW_HARD_BLACKOUT): bool,
                    vol.Optional(CONF_PHOTOSENSITIVE_GUARD): bool,
                    vol.Optional(CONF_SYNC_OFFSET_MS): vol.All(int, vol.Range(min=MIN_SYNC_OFFSET_MS, max=MAX_SYNC_OFFSET_MS)),
                    vol.Optional(CONF_AUDIO_ALLOWED_USERS): vol.All(str, vol.Length(max=600)),
                    vol.Optional(CONF_OLLAMA_ENABLED): bool,
                    vol.Optional(CONF_OLLAMA_URL): vol.All(str, vol.Length(max=256)),
                    vol.Optional(CONF_OLLAMA_MODEL): vol.All(str, vol.Length(max=64)),
                    vol.Optional(CONF_PERF_PROFILE): vol.In(PERF_PROFILES),
                    vol.Optional(CONF_TRANSPORT_MODE): vol.In(TRANSPORT_MODES),
                    vol.Optional(CONF_MATTER_WS_URL): vol.All(str, vol.Length(max=256)),
                },
                extra=vol.PREVENT_EXTRA,
            ),
        )
    },
    extra=vol.ALLOW_EXTRA,
)


def _parse_allowed_users(raw: Any) -> set[str]:
    if isinstance(raw, (list, tuple, set)):
        return {str(u).strip() for u in raw if str(u).strip()}
    if isinstance(raw, str):
        return {part.strip() for part in raw.split(",") if part.strip()}
    return set()


def _clean_group_name(raw: Any) -> str:
    cleaned = "".join(ch for ch in str(raw or "") if ord(ch) >= 32 and ord(ch) != 127).strip()
    return cleaned[:32]


def normalize_light_order(configured_lights: list[str], raw_order: Any) -> list[str]:
    """Return configured lights ordered by raw_order, rejecting any unconfigured entity ID."""
    base = list(dict.fromkeys(str(e).strip() for e in configured_lights if str(e).strip()))
    allowed = set(base)
    ordered: list[str] = []
    if isinstance(raw_order, (list, tuple)):
        for item in raw_order:
            eid = str(item or "").strip()
            if eid in allowed and eid not in ordered:
                ordered.append(eid)
    for eid in base:
        if eid not in ordered:
            ordered.append(eid)
    return ordered


def normalize_light_groups(configured_lights: list[str], raw_groups: Any) -> dict[str, str]:
    """Normalize per-light group assignments strictly scoped to configured lights."""
    allowed = set(configured_lights)
    out: dict[str, str] = {}
    if isinstance(raw_groups, dict):
        for k, v in raw_groups.items():
            eid = str(k or "").strip()
            if eid not in allowed:
                continue
            grp = _clean_group_name(v)
            if grp:
                out[eid] = grp
    return out


def normalize_group_order(
    ordered_lights: list[str], light_groups: dict[str, str], raw_group_order: Any
) -> list[str]:
    """Normalize ordered list of active group names."""
    active: list[str] = []
    for eid in ordered_lights:
        grp = light_groups.get(eid)
        if grp and grp not in active:
            active.append(grp)
    active_set = set(active)
    ordered: list[str] = []
    if isinstance(raw_group_order, (list, tuple)):
        for item in raw_group_order:
            grp = _clean_group_name(item)
            if grp in active_set and grp not in ordered:
                ordered.append(grp)
    for grp in active:
        if grp not in ordered:
            ordered.append(grp)
    return ordered


def device_info_for_entry(entry_id: str) -> DeviceInfo:
    """Return shared Home Assistant DeviceInfo for all LumenForge entities."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="AI Music Lights",
        manufacturer=BRAND_NAME,
        model="LumenForge Matter Hyper-Engine",
        sw_version=VERSION,
    )


class AiMusicLightsRuntime:
    """Central runtime coordinating watchers, AI director, audio DSP, guardrails, and scheduler."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        cfg = {**entry.data, **entry.options}

        raw_lights = list(cfg.get(CONF_LIGHTS) or DEFAULT_LIGHTS)
        self.light_entities: list[str] = normalize_light_order(raw_lights, cfg.get(CONF_LIGHT_ORDER))
        self.light_order: list[str] = list(self.light_entities)
        self.light_groups: dict[str, str] = normalize_light_groups(self.light_entities, cfg.get(CONF_LIGHT_GROUPS))
        self.group_order: list[str] = normalize_group_order(
            self.light_entities, self.light_groups, cfg.get(CONF_GROUP_ORDER)
        )
        raw_spatial = str(cfg.get(CONF_SPATIAL_MODE, DEFAULT_SPATIAL_MODE)).strip().lower()
        self.spatial_mode: str = raw_spatial if raw_spatial in SPATIAL_MODES else DEFAULT_SPATIAL_MODE
        self._ignore_next_reload = False

        self.media_entities: list[str] = list(cfg.get(CONF_MEDIA_ENTITIES) or DEFAULT_MEDIA_ENTITIES)
        self.preempt_entities: list[str] = list(cfg.get(CONF_PREEMPT_ENTITIES) or DEFAULT_PREEMPT_ENTITIES)
        self.allow_hard_blackout = bool(cfg.get(CONF_ALLOW_HARD_BLACKOUT, False))
        self.cinema_auto = bool(cfg.get(CONF_CINEMA_AUTO, True))
        self.audio_allowed_users: set[str] = _parse_allowed_users(
            cfg.get(CONF_AUDIO_ALLOWED_USERS, DEFAULT_AUDIO_ALLOWED_USERS)
        )

        self.enabled = True
        self.force_show = False
        self.effect_mode = "ai_director"
        self.palette_name = "ai_auto"
        self.intensity_pct = 95.0
        self.contrast_pct = float(DEFAULT_CONTRAST_PCT)
        self.speed_mult = 1.0
        self.matter_budget = float(
            max(MIN_MATTER_BUDGET, min(MAX_MATTER_BUDGET, int(cfg.get(CONF_MATTER_BUDGET, DEFAULT_MATTER_BUDGET))))
        )
        self.sync_offset_ms = float(
            max(MIN_SYNC_OFFSET_MS, min(MAX_SYNC_OFFSET_MS, int(cfg.get(CONF_SYNC_OFFSET_MS, DEFAULT_SYNC_OFFSET_MS))))
        )

        self.audio_store = AudioFrameStore()
        self.clock = LumenClock(user_sync_offset_ms=self.sync_offset_ms)
        self.guard = PhotosensitiveGuard(
            enabled=bool(cfg.get(CONF_PHOTOSENSITIVE_GUARD, DEFAULT_PHOTOSENSITIVE_GUARD))
        )
        self.predictor = PredictiveTransitionOptimizer()
        self.hardware_registry = HardwareProfileRegistry()
        self.perf_profile = str(cfg.get(CONF_PERF_PROFILE, DEFAULT_PERF_PROFILE))
        if self.perf_profile not in PERF_PROFILES:
            self.perf_profile = DEFAULT_PERF_PROFILE
        self.adaptive = LumenAdaptiveGovernor(profile=self.perf_profile)
        self._matter_ws_url = str(cfg.get(CONF_MATTER_WS_URL, DEFAULT_MATTER_WS_URL) or "").strip()
        self.matter_bridge = MatterNativeBridge(
            self.light_entities,
            ws_url=self._matter_ws_url,
            mode=str(cfg.get(CONF_TRANSPORT_MODE, DEFAULT_TRANSPORT_MODE)),
        )
        self.group_manager = MatterGroupManager(server_supports_groupcast_invoke=False)
        self._state_lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()
        self._discovery_lock = asyncio.Lock()
        self._dispatched_targets: set[str] = set()

        async def _call_light(service_name: str, payload: dict[str, Any]) -> None:
            eid = str(payload.get("entity_id", ""))
            trace = self.scheduler.effect_trace
            if trace is not None and trace.entity_id != eid:
                trace = None
            if self._stopping or not self.enabled or eid in self._manual_off or self._security_blocked():
                if trace is not None:
                    trace.record("dispatch_blocked")
                return
            if (
                service_name == "turn_on"
                and eid
                and self.matter_bridge.is_native_ready_for(eid)
            ):
                tgt = self.matter_bridge.get_target(eid)
                if tgt is not None and tgt.available is True:
                    trans_sec = float(payload.get("transition", 0.0) or 0.0)
                    cmds: list[dict[str, Any]] = []
                    if "brightness_pct" in payload:
                        cmds.append(build_level_command(int(payload["brightness_pct"]), trans_sec))
                    if {"hs_color", "xy_color", "color_temp_kelvin", "rgb_color"} & payload.keys():
                        hs = payload.get("hs_color", (0.0, 0.0))
                        xy = payload.get("xy_color")
                        kelvin = payload.get("color_temp_kelvin")
                        color = None if "rgb_color" in payload else build_color_command(
                            (float(hs[0]), float(hs[1])),
                            trans_sec,
                            color_feature_map=tgt.color_feature_map,
                            xy_color=(float(xy[0]), float(xy[1])) if xy is not None else None,
                            kelvin=int(kelvin) if kelvin is not None else None,
                        )
                        if color is None:
                            cmds.clear()  # Send the complete payload through Universal Mode.
                        else:
                            cmds.append(color)
                    if cmds:
                        if trace is not None:
                            trace.record("matter_native", commands=len(cmds))
                        self._dispatched_targets.add(eid)
                        # A failed or timed-out invoke can already have reached the bulb.
                        # Leave retries to the bulb scheduler and never duplicate the cue via HA.
                        try:
                            reply = await self.matter_bridge.async_send_commands(eid, cmds)
                        except MatterBatchStatusError as exc:
                            if trace is not None:
                                trace.record("matter_status", statuses=exc.statuses[:2])
                            raise
                        if trace is not None and isinstance(result := reply.get("result"), list):
                            statuses = [
                                item["status"] for item in result
                                if isinstance(item, dict) and type(item.get("status")) is int
                            ]
                            if statuses:
                                trace.record("matter_status", statuses=statuses[:2])
                        return
            if (not self._stopping and self.enabled and eid not in self._manual_off
                    and not self._security_blocked()):
                if trace is not None:
                    trace.record("universal")
                self._dispatched_targets.add(eid)
                await hass.services.async_call("light", service_name, payload, blocking=True)

        self.scheduler = MatterHyperScheduler(
            self.light_entities,
            _call_light,
            hass.states.get,
            budget_cmd_per_sec=self.matter_budget,
            is_native_batched_fn=lambda eid: (
                self.matter_bridge.is_native_ready_for(eid)
                and self.matter_bridge.supports_batching_for(eid)
            ),
            guard=self.guard,
        )

        try:
            session = async_get_clientsession(hass)
        except Exception:
            session = None

        self.director = AiLightingDirector(
            session,
            str(cfg.get(CONF_OLLAMA_URL, DEFAULT_OLLAMA_URL)),
            str(cfg.get(CONF_OLLAMA_MODEL, DEFAULT_OLLAMA_MODEL)),
            self.light_entities,
            cinema_auto=self.cinema_auto,
            ollama_enabled=bool(cfg.get(CONF_OLLAMA_ENABLED, DEFAULT_OLLAMA_ENABLED)),
        )

        self.media_watcher = MediaWatcher(hass, self.media_entities, self._on_media_change)
        self.preemption = PreemptionManager(
            hass,
            self._on_preempt_event,
            preempt_entities=self.preempt_entities,
            security_guard=bool(cfg.get(CONF_SECURITY_GUARD, True)),
            restore_scene=bool(cfg.get(CONF_RESTORE_SCENE, True)),
        )

        self._media_snapshot = MediaSnapshot(False, "", "", "music", "", False)
        self._active_plan: ChoreographyPlan = self.director.get_initial_plan("", "", "music")
        self._last_track_key: tuple[str, str, str] = ("", "", "")
        self._bg_ai_task: asyncio.Task[None] | None = None
        self._main_task: asyncio.Task[None] | None = None
        self._security_stop_task: asyncio.Task[None] | None = None
        self._disable_task: asyncio.Task[None] | None = None
        self._matter_reconnect_task: asyncio.Task[None] | None = None
        self._toggle_seq = 0
        self._wakeup = asyncio.Event()
        self._running = False
        self._stopping = False
        self._startup_tasks: set[asyncio.Task[Any]] = set()
        self._last_coarse_sig: tuple[Any, ...] | None = None
        self._idle_since: float | None = None
        self._show_active = False
        self._manual_off: set[str] = set()
        self._light_unsub: Callable[[], None] | None = None
        self._room_ids: dict[str, str] = {}
        self._room_unsubs: list[Callable[[], None]] = []
        self._status_label = "idle"
        self._show_started_ts = time.monotonic()
        self._next_harmony_sample = 0.0
        self._harmony_chroma = 0

    def notify_audio_event(self, *, is_beat: bool = False, onset_strength: float = 0.0) -> None:
        """Wake the choreography loop immediately on beats, strong onsets, or wake from idle."""
        if is_beat or onset_strength >= 0.45 or self._status_label == "idle":
            self._wakeup.set()

    def _coarse_signature(self) -> tuple[Any, ...]:
        audio = self.audio_store.get_active_frame()
        return (
            self._status_label,
            self.enabled,
            self.force_show,
            self.effect_mode,
            self.palette_name,
            self.spatial_mode,
            self.intensity_pct,
            self.contrast_pct,
            self.speed_mult,
            self.matter_budget,
            self.sync_offset_ms,
            self._active_plan.mood,
            self.director.backend_status,
            audio.source if audio else "none",
            self.preemption.is_preempted(),
            self.preemption.preemption_reason,
            self.guard.enabled,
        )

    def _notify_ui(self, *, force: bool = False) -> None:
        sig = self._coarse_signature()
        if force or sig != self._last_coarse_sig:
            self._last_coarse_sig = sig
            async_dispatcher_send(self.hass, SIGNAL_STATE_UPDATE)

    def _on_media_change(self, snap: MediaSnapshot) -> None:
        self._media_snapshot = snap
        self._wakeup.set()

    def _start_room_tracking(self) -> None:
        """Keep the renderer's room assignments in sync with Home Assistant."""
        if not self.light_entities:
            return
        try:
            from homeassistant.helpers import device_registry as dr, entity_registry as er
        except ImportError:
            return

        entities = er.async_get(self.hass)
        devices = dr.async_get(self.hass)
        effective_area = getattr(er, "async_get_effective_area_id", None)
        light_ids = frozenset(self.light_entities)

        @callback
        def refresh_rooms(event: Event | None = None) -> None:
            if event is not None and event.event_type == er.EVENT_ENTITY_REGISTRY_UPDATED:
                if light_ids.isdisjoint((event.data.get("entity_id"), event.data.get("old_entity_id"))):
                    return
            rooms: dict[str, str] = {}
            for entity_id in light_ids:
                entry = entities.async_get(entity_id)
                if entry is None:
                    continue
                if effective_area is not None:
                    area_id = effective_area(self.hass, entry)
                else:
                    # Older Core versions expose the assignments directly.
                    area_id = entry.area_id
                    if area_id is None and entry.device_id is not None:
                        device = devices.async_get(entry.device_id)
                        area_id = device.area_id if device is not None else None
                if area_id:
                    rooms[entity_id] = area_id
            if rooms != self._room_ids:
                self._room_ids = rooms
                self.predictor.reset()
                self._wakeup.set()

        refresh_rooms()
        self._room_unsubs = [
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, refresh_rooms),
            self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, refresh_rooms),
        ]

    @callback
    def _on_light_state_change(self, event: Event) -> None:
        if not self.enabled or (not self._show_active and self._idle_since is None):
            return
        entity_id = event.data["entity_id"]
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if (getattr(old_state, "state", None) == "on"
                and getattr(new_state, "state", None) == "off"
                and not self.scheduler.may_have_turned_off(entity_id)):
            self._manual_off.add(entity_id)
            self.preemption.invalidate_snapshot()
            self.scheduler.cancel_light(entity_id)

    async def _async_idle_show(self) -> None:
        self.scheduler.update_room_hz(0.0)
        if not self._show_active and self._idle_since is None:
            self._manual_off.clear()
        if self._show_active:
            self._show_active = False
            self._idle_since = time.monotonic()
            await self.scheduler.async_pause_and_drain()
        if self._idle_since is not None and time.monotonic() - self._idle_since >= 4.0:
            await self.preemption.async_end_session(skip_restore=bool(self._manual_off))
            self._idle_since = None
            self._manual_off.clear()
            self.scheduler.reset_session_cache()
            self.clock.reset()
            self.guard.reset()
            self.predictor.reset()

    def _security_blocked(self) -> bool:
        return self.preemption.is_preempted() or (
            self._security_stop_task is not None and not self._security_stop_task.done()
        )

    def _on_preempt_event(self, preempted: bool) -> None:
        if preempted and (self._security_stop_task is None or self._security_stop_task.done()):
            self._security_stop_task = self._spawn_background(
                self._async_yield_to_security(), "lumenforge_security_stop"
            )
        self._wakeup.set()
        self._notify_ui(force=True)

    async def _async_yield_to_security(self) -> None:
        self._status_label = "preempted_by_security"
        self.scheduler.update_room_hz(0.0)
        self.predictor.reset()
        _LOGGER.warning("LumenForge yielding to a security alert")
        try:
            await self.scheduler.async_preempt_and_fence()
            targets = set(self._dispatched_targets)
            self._dispatched_targets.clear()
            if targets:
                await self.matter_bridge.async_stop_all_transitions(targets)
        finally:
            await self.preemption.async_end_session(skip_restore=True)
            self._show_active = False
            self._idle_since = None
            self._security_stop_task = None
            self._wakeup.set()
            self._notify_ui(force=True)

    def _spawn_background(self, coro: Any, name: str) -> asyncio.Task[Any]:
        """Spawn a background task that does not block Home Assistant startup bootstrap."""
        if hasattr(self.entry, "async_create_background_task"):
            return self.entry.async_create_background_task(self.hass, coro, name=name)
        if hasattr(self.hass, "async_create_background_task"):
            return self.hass.async_create_background_task(coro, name=name)
        return asyncio.create_task(coro)

    async def async_start(self) -> None:
        if self._running:
            return
        self._running = True
        self._stopping = False
        self.scheduler.async_start()
        self.media_watcher.start()
        self._start_room_tracking()
        if self.light_entities:
            self._light_unsub = async_track_state_change_event(
                self.hass, self.light_entities, self._on_light_state_change
            )
        self.preemption.start()
        if self.preemption.is_preempted():
            self._on_preempt_event(True)
        self._media_snapshot = self.media_watcher.get_active_snapshot()

        if self.director.ollama_enabled:
            self._track_startup_task(self._async_probe_and_notify(), "lumenforge_ollama_probe")
        if self.matter_bridge.mode_requested != "universal":
            self._track_startup_task(self._async_bg_matter_discovery(), "lumenforge_matter_discovery")
        self._main_task = self._spawn_background(self._choreography_loop(), "lumenforge_choreography")
        self._notify_ui(force=True)

    def _track_startup_task(self, coro: Any, name: str) -> None:
        task = self._spawn_background(coro, name)
        self._startup_tasks.add(task)
        task.add_done_callback(self._startup_tasks.discard)

    async def _async_probe_and_notify(self) -> None:
        await self.director.async_probe_ollama()
        self._notify_ui(force=True)

    async def _async_bg_matter_discovery(self) -> None:
        try:
            await self.async_discover_matter_targets()
        except Exception as exc:
            _LOGGER.debug("Background Matter Native discovery skipped: %s", exc)

    async def async_discover_matter_targets(self) -> dict[str, Any]:
        """Auto-discover node_id/endpoint/FeatureMap for configured Matter lights (read-only)."""
        async with self._discovery_lock:
            return await self._async_discover_matter_targets_locked()

    async def _async_discover_matter_targets_locked(self) -> dict[str, Any]:
        if self._stopping:
            return {"status": "stopping", "mapped": 0}
        if self.matter_bridge.mode_requested == "universal":
            return {"status": "skipped_universal_mode", "mapped": 0}

        if not self._matter_ws_url and not self.matter_bridge.get_telemetry().get("connected"):
            auto_url = discover_matter_ws_url_from_hass(self.hass)
            if auto_url:
                self.matter_bridge.set_ws_url(auto_url)

        entity_map: dict[str, tuple[int, int | None]] = {}
        try:
            from homeassistant.helpers import device_registry as dr, entity_registry as er

            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)
            for eid in self.light_entities:
                ent = ent_reg.async_get(eid) if ent_reg else None
                if ent is None:
                    continue
                dev_idents: set[tuple[str, str]] | None = None
                if getattr(ent, "device_id", None) and dev_reg:
                    dev = dev_reg.async_get(ent.device_id)
                    if dev is not None:
                        dev_idents = getattr(dev, "identifiers", None)
                addr = parse_matter_entity_address(getattr(ent, "unique_id", None), dev_idents)
                if addr is not None:
                    entity_map[eid] = addr
        except Exception as exc:
            _LOGGER.debug("Registry inspection unavailable for Matter discovery: %s", exc)

        if not entity_map:
            return {"status": "no_matter_entities_mapped", "mapped": 0}

        if not self.matter_bridge.get_telemetry().get("connected"):
            ok = await self.matter_bridge.async_connect()
            if not ok:
                self._notify_ui(force=True)
                return {"status": "ws_unavailable_using_universal", "mapped": 0}

        try:
            nodes = await self.matter_bridge.async_fetch_nodes()
        except Exception as exc:
            _LOGGER.debug("Matter get_nodes failed; staying on Universal fallback: %s", exc)
            return {"status": "get_nodes_failed", "mapped": 0}

        if self._stopping:
            return {"status": "stopping", "mapped": 0}

        by_node_id: dict[int, dict[str, Any]] = {}
        for node in nodes:
            if isinstance(node, dict) and type(node.get("node_id")) is int and node["node_id"] > 0:
                by_node_id[node["node_id"]] = node

        targets: list[MatterNodeTarget] = []
        for eid, (nid, pref_ep) in entity_map.items():
            node_rec = by_node_id.get(nid)
            if node_rec is None:
                continue
            try:
                parsed = parse_matter_node_attributes(node_rec, eid, preferred_endpoint=pref_ep)
            except Exception as exc:
                _LOGGER.debug("Skipping malformed Matter node %s (%s)", nid, type(exc).__name__)
                continue
            if parsed is None:
                continue
            tgt, transport = parsed
            targets.append(tgt)
            self.hardware_registry.register_or_update(
                tgt,
                transport=transport,
                supports_batched_invoke=(self.matter_bridge.supports_batching and tgt.max_paths_per_invoke >= 2),
            )

        self.matter_bridge.register_targets(targets)
        self.group_manager.inspect_targets(targets)
        self._notify_ui(force=True)
        return {
            "status": "ok",
            "mapped": len(targets),
            "server_schema_version": self.matter_bridge.server_schema_version,
            "mode_active": self.matter_bridge.mode_active(),
        }

    async def async_stop(self) -> None:
        async with self._stop_lock:
            if self._stopping:
                return
            self._stopping = True
            self._running = False
            self._wakeup.set()
            tasks = set(self._startup_tasks)
            tasks.update(
                task for task in (self._disable_task, self._matter_reconnect_task, self._bg_ai_task, self._main_task)
                if task is not None and not task.done()
            )
            for task in tasks:
                task.cancel()
            # Stop accepting lighting work before waiting for cleanup.
            await self.scheduler.async_stop()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            self._main_task = None
            if self._security_stop_task is not None:
                await asyncio.gather(self._security_stop_task, return_exceptions=True)
            self.media_watcher.stop()
            for unsubscribe in self._room_unsubs:
                unsubscribe()
            self._room_unsubs.clear()
            if self._light_unsub is not None:
                self._light_unsub()
                self._light_unsub = None
            try:
                await self.preemption.async_end_session(skip_restore=bool(self._manual_off))
            finally:
                self.preemption.stop()
                await self.matter_bridge.async_disconnect()

    def set_enabled(self, enabled: bool) -> asyncio.Task[None] | None:
        if not enabled and self._disable_task is not None and not self._disable_task.done() and not self.enabled:
            return self._disable_task
        self._toggle_seq += 1
        seq = self._toggle_seq
        self.enabled = bool(enabled)
        if not self.enabled:
            self.force_show = False
            self.audio_store.clear_playback()
            self.preemption.invalidate_snapshot()
            self._disable_task = self.hass.async_create_task(self._handle_disable_async(seq))
        else:
            if self._disable_task is not None and not self._disable_task.done():
                self._disable_task.cancel()
            self.scheduler.reset_circuit_breakers()
            self.scheduler.reset_session_cache()
            self.predictor.reset()
            self.scheduler.ensure_workers_alive()
            if not self._security_blocked():
                self.scheduler.resume()
            if self._running and (self._main_task is None or self._main_task.done()):
                self._main_task = self._spawn_background(self._choreography_loop(), "lumenforge_choreography")
        self._wakeup.set()
        self._notify_ui(force=True)
        return None if self.enabled else self._disable_task

    async def _handle_disable_async(self, seq: int) -> None:
        try:
            # Fence both the current cue and an in-progress calibration without the state lock.
            await self.scheduler.async_pause_and_drain()
            if seq != self._toggle_seq or self.enabled:
                return
            self._show_active = False
            self._idle_since = None
            self.scheduler.reset_session_cache()
            self.clock.reset()
            self.guard.reset()
            self.predictor.reset()
            try:
                if not self._security_blocked():
                    await self.matter_bridge.async_stop_all_transitions()
            finally:
                await self.preemption.async_end_session(skip_restore=True)
            if not self.enabled:
                self._manual_off.clear()
                self._status_label = "disabled"
                self._notify_ui(force=True)
        except asyncio.CancelledError:
            if self.enabled and not self._security_blocked():
                self.scheduler.resume()

    def set_force_show(self, force_show: bool) -> None:
        self.force_show = bool(force_show)
        if self.force_show:
            self.scheduler.reset_circuit_breakers()
            self.predictor.reset()
            self.scheduler.reset_session_cache()
            self.scheduler.ensure_workers_alive()
        self._wakeup.set()
        self._notify_ui(force=True)

    def set_effect_mode(self, effect_mode: str) -> None:
        if effect_mode in EFFECTS:
            self.effect_mode = canonical_effect(effect_mode)
            self.predictor.reset()
            self.scheduler.flush_for_reconfigure()
            self._wakeup.set()
            self._notify_ui(force=True)

    def set_palette_name(self, palette_name: str) -> None:
        if palette_name in PALETTE_OPTIONS:
            self.palette_name = palette_name
            self.predictor.reset()
            self.scheduler.flush_for_reconfigure()
            self._wakeup.set()
            self._notify_ui(force=True)

    def set_intensity(self, pct: float) -> None:
        val = float(pct)
        if not math.isfinite(val):
            return
        self.intensity_pct = max(10.0, min(100.0, val))
        self._wakeup.set()
        self._notify_ui(force=True)

    def set_contrast(self, pct: float) -> None:
        val = float(pct)
        if not math.isfinite(val):
            return
        self.contrast_pct = max(0.0, min(float(MAX_CONTRAST_PCT), val))
        self._wakeup.set()
        self._notify_ui(force=True)

    def set_spatial_mode(self, mode: str) -> None:
        clean = str(mode or "").strip().lower()
        if clean in SPATIAL_MODES:
            self.spatial_mode = clean
            self.predictor.reset()
            self.scheduler.flush_for_reconfigure()
            self._wakeup.set()
            self._notify_ui(force=True)

    async def async_update_light_layout(
        self,
        *,
        light_order: list[str] | None = None,
        light_groups: dict[str, str] | None = None,
        group_order: list[str] | None = None,
        spatial_mode: str | None = None,
    ) -> dict[str, Any]:
        """Validate, apply live, and persist light numbering/order, custom groups, and spatial mode."""
        allowed = frozenset(self.light_entities)
        if light_order is not None:
            if not isinstance(light_order, list) or len(light_order) > 64:
                raise ValueError("Invalid light_order payload")
            for item in light_order:
                if not isinstance(item, str) or item.strip() not in allowed:
                    raise ValueError("Unconfigured light entity in light_order")
            new_order = normalize_light_order(self.light_entities, light_order)
        else:
            new_order = list(self.light_entities)

        if light_groups is not None:
            if not isinstance(light_groups, dict) or len(light_groups) > 64:
                raise ValueError("Invalid light_groups payload")
            for k in light_groups:
                if not isinstance(k, str) or k.strip() not in allowed:
                    raise ValueError("Unconfigured light entity in light_groups")
            new_groups = normalize_light_groups(new_order, light_groups)
            if len(set(new_groups.values())) > 16:
                raise ValueError("At most 16 distinct light groups are supported")
        else:
            new_groups = dict(self.light_groups)

        new_group_order = normalize_group_order(
            new_order,
            new_groups,
            group_order if group_order is not None else self.group_order,
        )

        new_spatial = self.spatial_mode
        if spatial_mode is not None:
            cand = spatial_mode.strip().lower() if isinstance(spatial_mode, str) else ""
            if cand not in SPATIAL_MODES:
                raise ValueError("Invalid spatial_mode")
            new_spatial = cand

        async with self._state_lock:
            self.light_entities = new_order
            self.light_order = list(new_order)
            self.light_groups = new_groups
            self.group_order = new_group_order
            self.spatial_mode = new_spatial

            self.scheduler.update_entity_order(self.light_entities)
            self.director.update_lights(self.light_entities)
            self.predictor.reset()
            self.scheduler.flush_for_reconfigure()

            # Persist in ConfigEntry options without leaving _ignore_next_reload stuck on no-op writes.
            entries_api = getattr(self.hass, "config_entries", None)
            if entries_api is not None and hasattr(entries_api, "async_update_entry"):
                merged_options = {
                    **dict(getattr(self.entry, "data", {}) or {}),
                    **dict(getattr(self.entry, "options", {}) or {}),
                    CONF_LIGHTS: list(self.light_entities),
                    CONF_LIGHT_ORDER: list(self.light_order),
                    CONF_LIGHT_GROUPS: dict(self.light_groups),
                    CONF_GROUP_ORDER: list(self.group_order),
                    CONF_SPATIAL_MODE: self.spatial_mode,
                }
                self._ignore_next_reload = True
                try:
                    updated = entries_api.async_update_entry(self.entry, options=merged_options)
                    if updated is False:
                        self._ignore_next_reload = False
                except Exception:
                    self._ignore_next_reload = False
                    raise

        self._wakeup.set()
        self._notify_ui(force=True)
        return self.get_light_layout_snapshot()

    def get_light_layout_snapshot(self) -> dict[str, Any]:
        """Return ordered, numbered light layout with sanitized friendly names, groups, and live health."""
        sched_bulbs = {b["entity_id"]: b for b in self.scheduler.get_telemetry().get("bulbs", [])}
        items = []
        for idx, eid in enumerate(self.light_entities, start=1):
            st_obj = self.hass.states.get(eid)
            attrs = getattr(st_obj, "attributes", None) or {}
            raw_friendly = attrs.get("friendly_name")
            friendly = _clean_group_name(raw_friendly) if isinstance(raw_friendly, str) else eid
            if not friendly:
                friendly = eid
            bs = sched_bulbs.get(eid, {})
            items.append({
                "position": idx,
                "entity_id": eid,
                "name": friendly[:64],
                "group": self.light_groups.get(eid, ""),
                "available": bool(bs.get("available", getattr(st_obj, "state", "unavailable") not in ("unavailable", "unknown"))),
                "circuit_open": bool(bs.get("circuit_open", False)),
                "warming_up": bool(bs.get("warming_up", False)),
                "in_cooldown": bool(bs.get("in_cooldown", False)),
            })
        return {
            "spatial_mode": self.spatial_mode,
            "light_order": list(self.light_entities),
            "light_groups": dict(self.light_groups),
            "group_order": list(self.group_order),
            "lights": items,
        }

    def set_speed(self, speed: float) -> None:
        val = float(speed)
        if not math.isfinite(val):
            return
        self.speed_mult = max(0.5, min(2.5, val))
        self._wakeup.set()
        self._notify_ui(force=True)

    def set_matter_budget(self, cmd_per_sec: float) -> None:
        val = float(cmd_per_sec)
        if not math.isfinite(val):
            return
        self.matter_budget = max(float(MIN_MATTER_BUDGET), min(float(MAX_MATTER_BUDGET), val))
        self.scheduler.set_budget(self.matter_budget)
        self._notify_ui(force=True)

    def set_photosensitive_guard(self, enabled: bool) -> None:
        self.guard.set_enabled(enabled)
        self._notify_ui(force=True)

    def set_sync_offset_ms(self, offset_ms: float) -> None:
        self.sync_offset_ms = self.clock.set_user_sync_offset_ms(offset_ms)
        self._notify_ui(force=True)

    def set_perf_profile(self, profile: str) -> None:
        self.perf_profile = self.adaptive.set_profile(profile)
        self._notify_ui(force=True)

    async def async_calibrate(self) -> dict[str, Any]:
        async with self._state_lock:
            if self._stopping:
                raise HomeAssistantError("LumenForge is shutting down.")
            if self._security_blocked():
                raise HomeAssistantError("Calibration blocked during active security alert preemption.")
            if not self.enabled:
                raise HomeAssistantError("Enable LumenForge before calibrating lights.")
            session_ok = await self.preemption.async_begin_session(self.light_entities)
            if not session_ok or self._security_blocked():
                raise HomeAssistantError("Calibration interrupted by security preemption.")
            self._status_label = "calibrating"
            self._notify_ui(force=True)
            self._dispatched_targets.update(self.light_entities)
            try:
                res = await self.scheduler.async_calibrate(should_abort_fn=lambda: not self.enabled or self._stopping or self._security_blocked())
                # Sync empirically measured latencies into local HardwareProfileRegistry
                bulb_stats = {
                    b["entity_id"]: b
                    for b in self.scheduler.get_telemetry().get("bulbs", [])
                }
                for eid in self.light_entities:
                    tgt = self.matter_bridge.get_target(eid)
                    bs = bulb_stats.get(eid)
                    if tgt is not None and bs is not None:
                        self.hardware_registry.register_or_update(
                            tgt,
                            supports_batched_invoke=(self.matter_bridge.supports_batching and tgt.max_paths_per_invoke >= 2),
                            p50_ms=float(bs.get("p50_ms", 0.0)),
                            p95_ms=float(bs.get("p95_ms", 0.0)),
                            jitter_ms=float(bs.get("jitter_ms", 0.0)),
                        )
            finally:
                if not self.enabled or self._stopping or self._security_blocked():
                    await self.preemption.async_end_session(skip_restore=True)
                    self._status_label = "disabled" if not self.enabled else "preempted_by_security"
                else:
                    snap = self.media_watcher.get_active_snapshot()
                    if not (snap.is_playing or self.force_show):
                        await self.preemption.async_end_session()
                    self._status_label = "idle"
                self._wakeup.set()
                self._notify_ui(force=True)
            return res

    def _refresh_plan_if_needed(self, title: str, artist: str, media_type: str) -> None:
        track_key = (artist, title, media_type)
        if track_key == self._last_track_key:
            return
        self._last_track_key = track_key
        self._active_plan = self.director.get_initial_plan(title, artist, media_type)
        if (
            self.director.ollama_enabled
            and self.director.ollama_available
            and self._active_plan.source != "ollama"
            and not self.adaptive.get_telemetry().get("suspend_ollama", False)
        ):
            if self._bg_ai_task is not None and not self._bg_ai_task.done():
                self._bg_ai_task.cancel()
            base = self._active_plan
            self._bg_ai_task = self.hass.async_create_task(
                self._async_update_ai_plan(title, artist, media_type, base)
            )

    async def _async_update_ai_plan(
        self, title: str, artist: str, media_type: str, base: ChoreographyPlan
    ) -> None:
        refined = await self.director.async_refine_with_ollama(title, artist, media_type, base)
        if (artist, title, media_type) == self._last_track_key:
            self._active_plan = refined
            self._notify_ui(force=True)

    async def _choreography_loop(self) -> None:
        step_idx = 0
        next_deadline = time.monotonic()
        while self._running:
            try:
                if not getattr(self.hass, "is_running", True):
                    await asyncio.sleep(0.5)
                    next_deadline = time.monotonic()
                    continue

                if not self.enabled:
                    self._status_label = "disabled"
                    self.scheduler.update_room_hz(0.0)
                    self._notify_ui()
                    self._wakeup.clear()
                    try:
                        await asyncio.wait_for(self._wakeup.wait(), timeout=2.0)
                    except asyncio.TimeoutError:
                        pass
                    next_deadline = time.monotonic()
                    continue

                if self._security_blocked():
                    self._status_label = "preempted_by_security"
                    self.scheduler.update_room_hz(0.0)
                    self._notify_ui()
                    self._wakeup.clear()
                    try:
                        await asyncio.wait_for(self._wakeup.wait(), timeout=1.5)
                    except asyncio.TimeoutError:
                        pass
                    next_deadline = time.monotonic()
                    continue

                if self.scheduler.is_calibrating:
                    self._wakeup.clear()
                    try:
                        await asyncio.wait_for(self._wakeup.wait(), timeout=1.0)
                    except asyncio.TimeoutError:
                        pass
                    next_deadline = time.monotonic()
                    continue

                snap = self.media_watcher.get_active_snapshot()
                self._media_snapshot = snap
                audio = self.audio_store.get_active_frame(consume_beat=True)
                # A quiet browser tab may be unrelated to the selected Cast player.
                # A room capture can still stop effects during a genuine pause.
                active = self.force_show or snap.is_playing
                if audio is not None and audio.source != "tab":
                    active = self.force_show or not audio.is_silent
                if audio is not None and audio.is_silent:
                    audio = None
                active = active or audio is not None

                if not active or not self.light_entities:
                    await self._async_idle_show()
                    self._status_label = "idle"
                    self._notify_ui()
                    self._wakeup.clear()
                    try:
                        await asyncio.wait_for(self._wakeup.wait(), timeout=1.5)
                    except asyncio.TimeoutError:
                        pass
                    next_deadline = time.monotonic()
                    continue

                self._idle_since = None
                session_ok = await self.preemption.async_begin_session(self.light_entities)
                if not session_ok or self._security_blocked() or not self.enabled:
                    next_deadline = time.monotonic()
                    continue
                if not self._show_active:
                    self._show_started_ts = time.monotonic()
                    self._next_harmony_sample = 0.0
                self._show_active = True
                self.scheduler.resume()

                p95_ms, err_pct = self.scheduler.get_load_metrics()
                adaptive_dec = self.adaptive.evaluate(
                    ResourceTelemetry(
                        matter_p95_ms=p95_ms,
                        error_rate_pct=err_pct,
                        ha_available=True,
                        matter_available=not self._security_blocked(),
                        is_active=True,
                    )
                )

                if snap.is_playing:
                    self._refresh_plan_if_needed(snap.title, snap.artist, snap.media_type)
                    self._status_label = "cinema" if (self.cinema_auto and snap.is_cinema) else "playing"
                elif audio is not None:
                    self._refresh_plan_if_needed("Live Audio Spectrum", f"Source {audio.source}", "music")
                    self._status_label = f"live_audio_{audio.source}"
                else:
                    self._refresh_plan_if_needed("Matter Hyper-Show", BRAND_NAME, "music")
                    self._status_label = "live_show"

                effective_mode = self.effect_mode
                if self.cinema_auto and snap.is_cinema and effective_mode == "ai_director":
                    effective_mode = "cinema_ambient"

                now = time.monotonic()
                if self.matter_bridge.can_attempt_reconnect(now) and (
                    self._matter_reconnect_task is None or self._matter_reconnect_task.done()
                ):
                    self._matter_reconnect_task = self._spawn_background(
                        self._async_bg_matter_discovery(),
                        "lumenforge_matter_reconnect",
                    )

                if audio is not None:
                    self.clock.ingest_audio(audio, now_monotonic=now)
                clock_snap = self.clock.get_snapshot(now)
                render_mode = (canonical_effect(self._active_plan.recommended_effect)
                               if effective_mode == "ai_director" else effective_mode)
                if audio is not None and render_mode == "chromatic_counterpoint":
                    if now >= self._next_harmony_sample:
                        self._harmony_chroma = audio.dominant_chroma
                        self._next_harmony_sample = now + max(1.2, 480.0 / audio.bpm / self.speed_mult)
                    audio = replace(audio, dominant_chroma=self._harmony_chroma)
                lead_times = {
                    eid: self.clock.get_bulb_lead_time_sec(self.scheduler.get_bulb_latency_ms(eid))
                    for eid in self.light_entities
                }
                targets, sleep_sec, room_hz = compute_choreography_tick(
                    self.light_entities,
                    effective_mode,
                    self.palette_name,
                    self._active_plan,
                    audio,
                    step_idx=step_idx,
                    elapsed_sec=now - self._show_started_ts,
                    intensity_pct=self.intensity_pct,
                    contrast_pct=self.contrast_pct,
                    speed_mult=self.speed_mult,
                    min_bulb_interval=self.scheduler.recommended_min_bulb_interval(),
                    lead_times=lead_times,
                    clock_snap=clock_snap,
                    room_ids=self._room_ids,
                    spatial_mode=self.spatial_mode,
                    light_groups=self.light_groups,
                    group_order=self.group_order,
                    strip_entities=self.scheduler.get_strip_entities(),
                )
                if adaptive_dec.tick_scale < 1.0:
                    sleep_sec = min(2.0, sleep_sec / max(0.35, adaptive_dec.tick_scale))
                    room_hz = round(1.0 / max(0.05, sleep_sec), 1)
                self.scheduler.update_room_hz(room_hz)

                is_beat_accent = bool(
                    audio and (audio.beat or audio.downbeat or audio.onset_strength >= 0.45)
                )
                active_trace = self.scheduler.effect_trace
                for tgt in targets:
                    trace = active_trace if active_trace is not None and active_trace.entity_id == tgt.entity_id else None
                    if trace is not None:
                        trace.record("rendered", frame=step_idx, requested_effect=self.effect_mode,
                                     computed_effect=render_mode, brightness_pct=tgt.brightness_pct,
                                     hs_color=tgt.hs_color, transition=tgt.transition_sec)
                    if tgt.entity_id in self._manual_off:
                        if trace is not None:
                            trace.record("manual_off", frame=step_idx)
                        continue
                    opt = self.predictor.optimize_target(
                        tgt.entity_id,
                        tgt.hs_color,
                        tgt.brightness_pct,
                        tgt.transition_sec,
                        is_fast_effect=tgt.is_fast_effect,
                        is_beat_accent=is_beat_accent and tgt.is_fast_effect,
                        max_suppression_sec=0.75,
                        now=now,
                    )
                    if opt.suppressed:
                        if trace is not None:
                            trace.record("optimizer_suppressed", frame=step_idx)
                        continue
                    ttl = (
                        max(0.25, sleep_sec * 2.5)
                        if opt.is_fast_effect
                        else max(1.0, opt.transition_sec)
                    )
                    self.scheduler.enqueue_frame(
                        opt.entity_id,
                        opt.hs_color,
                        opt.brightness_pct,
                        opt.transition_sec,
                        allow_hard_blackout=self.allow_hard_blackout,
                        is_fast_effect=opt.is_fast_effect,
                        max_age_sec=ttl,
                        now=now,
                        trace_frame=step_idx if trace is not None else None,
                    )

                step_idx += 1
                self._notify_ui()

                # Monotonic deadline scheduling avoids cumulative drift while allowing instant wakeup.
                next_deadline += sleep_sec
                after = time.monotonic()
                if next_deadline < after - sleep_sec:
                    next_deadline = after + sleep_sec
                wait_sec = max(0.005, next_deadline - after)
                self._wakeup.clear()
                try:
                    await asyncio.wait_for(self._wakeup.wait(), timeout=wait_sec)
                    next_deadline = time.monotonic()
                except asyncio.TimeoutError:
                    pass
            except asyncio.CancelledError:
                return
            except Exception as exc:
                _LOGGER.warning("LumenForge choreography loop error: %s", exc)
                await asyncio.sleep(1.0)
                next_deadline = time.monotonic()

    async def async_trace_effect(self, entity_id: str) -> dict[str, Any]:
        """Collect a short sample without changing any light or engine settings."""
        if entity_id not in self.light_entities:
            raise HomeAssistantError("Choose a light configured in LumenForge.")
        if self.scheduler.effect_trace is not None:
            raise HomeAssistantError("An effect trace is already running.")
        trace = EffectTrace(entity_id)
        self.scheduler.effect_trace = trace
        initial_effect = self.effect_mode
        try:
            await asyncio.sleep(8)
            return {
                "duration_sec": 8,
                "initial_effect": initial_effect,
                "final_effect": self.effect_mode,
                "engine_status": self._status_label,
                "interrupted": self._stopping,
                "stages": trace.stages,
            }
        finally:
            trace.active = False
            self.scheduler.effect_trace = None

    def get_telemetry_snapshot(self) -> dict[str, Any]:
        sched = self.scheduler.get_telemetry()
        audio = self.audio_store.get_active_frame()
        _, err_pct = self.scheduler.get_load_metrics()
        decision = self.adaptive.evaluate(
            ResourceTelemetry(
                matter_p95_ms=sched.get("ha_call_latency_p95_ms", 40.0),
                error_rate_pct=err_pct,
                ha_available=True,
                matter_available=self._status_label != "preempted_by_security",
                is_active=self.enabled and self._status_label != "idle",
            )
        )
        return {
            "status": self._status_label,
            "enabled": self.enabled,
            "force_show": self.force_show,
            "effect": self.effect_mode,
            "palette": self.palette_name,
            "spatial_mode": self.spatial_mode,
            "light_layout": self.get_light_layout_snapshot(),
            "intensity_pct": self.intensity_pct,
            "contrast_pct": self.contrast_pct,
            "speed_mult": self.speed_mult,
            "perf_profile": self.perf_profile,
            "sync_offset_ms": self.sync_offset_ms,
            "clock": self.clock.get_telemetry(),
            "render_optimizer": self.predictor.get_telemetry(),
            "ha_room_count": len(set(self._room_ids.values())),
            "unassigned_light_count": len(set(self.light_entities) - self._room_ids.keys()),
            "matter_native": self.matter_bridge.get_telemetry(),
            "groupcast": self.group_manager.get_telemetry(),
            "adaptive": {
                "profile": decision.profile,
                "tick_scale": decision.tick_scale,
                "suspend_ollama": decision.suspend_ollama,
                "degradation_level": decision.degradation_level,
                "reason": decision.reason,
                "security_intact": decision.security_intact,
            },
            "hardware_profiles": len(self.hardware_registry.get_compatibility_matrix()),
            "mood": self._active_plan.mood,
            "bpm": round(audio.bpm, 1) if audio else None,
            "tempo_hint_bpm": round(self._active_plan.bpm, 1),
            "ai_backend": self.director.backend_status,
            "track_title": self._media_snapshot.title,
            "track_artist": self._media_snapshot.artist,
            "audio_source": audio.source if audio else "none",
            "security_preempted": self._security_blocked(),
            "preemption_reason": self.preemption.preemption_reason,
            **sched,
        }

    def get_anonymized_diagnostics(self) -> dict[str, Any]:
        """Return anonymized local compatibility matrix and redacted telemetry for manual export."""
        snap = self.get_telemetry_snapshot()
        redacted_bulbs = [
            {
                "mode": b.get("mode"),
                "available": b.get("available"),
                "p50_ms": b.get("p50_ms"),
                "p95_ms": b.get("p95_ms"),
                "jitter_ms": b.get("jitter_ms"),
                "circuit_open": b.get("circuit_open"),
            }
            for b in snap.get("bulbs", [])
        ]
        return {
            "version": VERSION,
            "hardware_compatibility_json": self.hardware_registry.export_anonymized_json(),
            "summary": {
                "effect": snap["effect"],
                "perf_profile": snap["perf_profile"],
                "actual_tx_rate_hz": snap.get("actual_tx_rate_hz"),
                "delta_savings_pct": snap.get("delta_savings_pct"),
                "matter_native_mode": snap["matter_native"]["mode_active"],
                "bulbs_anonymized": redacted_bulbs,
            },
        }


async def async_require_control_admin(hass: HomeAssistant, context: Any) -> None:
    """Fail closed: require an active authenticated administrator context."""
    if context is None or getattr(context, "user_id", None) is None:
        raise HomeAssistantError("LumenForge control requires an active administrator account.")
    user = await hass.auth.async_get_user(context.user_id)
    if not user or not user.is_admin or not user.is_active:
        raise HomeAssistantError("LumenForge control requires an active administrator account.")


async def _require_admin_or_system(hass: HomeAssistant, call: ServiceCall) -> AiMusicLightsRuntime:
    await async_require_control_admin(hass, call.context)
    runtime = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is None:
        raise HomeAssistantError("LumenForge is not initialized.")
    return runtime


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register WebSocket commands, frontend card, services, and import YAML entry."""
    hass.data.setdefault(DOMAIN, {})
    async_register_ws_commands(hass)

    try:
        from homeassistant.components.frontend import add_extra_js_url
        add_extra_js_url(hass, FRONTEND_CARD_URL)
    except Exception as exc:
        _LOGGER.debug("Skipping frontend extra JS registration: %s", exc)

    if not hass.data[DOMAIN].get("services_registered"):
        async def _svc_enable(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            rt.set_enabled(True)

        async def _svc_disable(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            task = rt.set_enabled(False)
            if task is not None:
                await asyncio.shield(task)

        async def _svc_calibrate(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            await rt.async_calibrate()

        async def _svc_set_effect(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            effect = str(call.data.get("effect", "")).strip().lower()
            if effect not in EFFECTS:
                raise HomeAssistantError(f"Invalid effect: {effect}")
            rt.set_effect_mode(effect)

        async def _svc_trace_effect(call: ServiceCall) -> dict[str, Any]:
            if call.context is None or call.context.user_id is None:
                raise HomeAssistantError("An administrator session is required.")
            rt = await _require_admin_or_system(hass, call)
            return await rt.async_trace_effect(call.data["entity_id"])

        async def _svc_refresh_matter(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            await rt.async_discover_matter_targets()

        async def _svc_set_spatial_mode(call: ServiceCall) -> None:
            rt = await _require_admin_or_system(hass, call)
            mode = str(call.data.get("spatial_mode", "")).strip().lower()
            if mode not in SPATIAL_MODES:
                raise HomeAssistantError(f"Invalid spatial mode: {mode}")
            rt.set_spatial_mode(mode)

        hass.services.async_register(DOMAIN, "enable", _svc_enable, schema=vol.Schema({}))
        hass.services.async_register(DOMAIN, "disable", _svc_disable, schema=vol.Schema({}))
        hass.services.async_register(DOMAIN, "calibrate_lights", _svc_calibrate, schema=vol.Schema({}))
        hass.services.async_register(DOMAIN, "refresh_matter_nodes", _svc_refresh_matter, schema=vol.Schema({}))
        hass.services.async_register(
            DOMAIN,
            "set_spatial_mode",
            _svc_set_spatial_mode,
            schema=vol.Schema({vol.Required("spatial_mode"): vol.In(SPATIAL_MODES)}),
        )
        hass.services.async_register(
            DOMAIN,
            "set_effect",
            _svc_set_effect,
            schema=vol.Schema({vol.Required("effect"): vol.In(EFFECTS)}),
        )
        hass.services.async_register(
            DOMAIN,
            "trace_effect",
            _svc_trace_effect,
            schema=vol.Schema({vol.Required("entity_id"): str}),
            supports_response=SupportsResponse.ONLY,
        )
        hass.data[DOMAIN]["services_registered"] = True

    if DOMAIN in config and not hass.config_entries.async_entries(DOMAIN):
        hass.async_create_task(
            hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": config_entries.SOURCE_IMPORT},
                data=config.get(DOMAIN) or {},
            )
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up LumenForge from a ConfigEntry."""
    async_register_ws_commands(hass)
    prev_runtime: AiMusicLightsRuntime | None = hass.data.get(DOMAIN, {}).get("runtime")
    if prev_runtime is not None:
        await prev_runtime.async_stop()
    runtime = AiMusicLightsRuntime(hass, entry)
    hass.data.setdefault(DOMAIN, {})["runtime"] = runtime

    await runtime.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _on_stop(event: Event) -> None:
        await runtime.async_stop()

    stop_unsub: Callable[[], None] = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)
    entry.async_on_unload(stop_unsub)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    runtime: AiMusicLightsRuntime | None = hass.data.get(DOMAIN, {}).get("runtime")
    if runtime is not None and getattr(runtime, "_ignore_next_reload", False):
        runtime._ignore_next_reload = False
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Cleanly stop all tasks and unload LumenForge platforms."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    runtime: AiMusicLightsRuntime | None = hass.data.get(DOMAIN, {}).pop("runtime", None)
    if runtime is not None:
        await runtime.async_stop()
    return True
