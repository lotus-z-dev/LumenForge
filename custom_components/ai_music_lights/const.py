"""Constants and public defaults for LumenForge (AI Music Lights)."""

from __future__ import annotations

DOMAIN = "ai_music_lights"
BRAND_NAME = "LumenForge"
VERSION = "3.7.1"
FRONTEND_CARD_URL = "/local/ai-music-lights-card.js?v=3.7.1"

SIGNAL_STATE_UPDATE = "ai_music_lights_state_update"
SCENE_SNAPSHOT_ID = "ai_music_lights_before_session"

# Generic public defaults — users pick their own entities via UI ConfigFlow or YAML import.
DEFAULT_LIGHTS: tuple[str, ...] = ()
DEFAULT_MEDIA_ENTITIES: tuple[str, ...] = ()
DEFAULT_PREEMPT_ENTITIES: tuple[str, ...] = ()

SHOW_EFFECTS: tuple[str, ...] = (
    "ai_director",
    "neon_pulse",
    "wave_cascade",
    "contrast_surge",
    "police_laser",
    "lightning_storm",
    "hyper_strobe",
    "concert_drop",
    "cyberpunk_overdrive",
    "christmas_magic",
    "valentine_passion",
    "saint_jean",
    "halloween_haunt",
    "hypnotic_abyss",
    "pendulum_trance",
    "aurora_breath",
    "cinema_ambient",
)

EFFECTS: tuple[str, ...] = SHOW_EFFECTS + (
    "spatial_strobe",
    "drum_section",
    "prism_vortex",
    "cymatic_chladni",
    "chromatic_mirage",
    "inferno_ember",
    "room_relay",
    "color_tide",
    "chromatic_counterpoint",
    "hypnagogic_ganzfeld",
    "respiratory_pacer",
    "theta_ganzfeld",
    "bass_reactor",
    "color_chase",
    "aurora_borealis",
    "ambient_flow",
    "harmonic_flow",
    "chill",
    "jazz_lounge",
    "classical",
    "electronic",
    "immersive_room",
    "custom_choreography",
    "chromostereopsis",
    "purkinje_hypnosis",
)

_LEGACY_EFFECT_GROUPS = {
    "aurora_breath": ("aurora_borealis", "ambient_flow", "chill", "jazz_lounge", "classical", "respiratory_pacer", "color_tide"),
    "wave_cascade": ("color_chase", "immersive_room", "room_relay", "spatial_strobe"),
    "contrast_surge": ("bass_reactor", "electronic", "drum_section", "chromatic_counterpoint", "chromatic_mirage", "harmonic_flow", "custom_choreography", "chromostereopsis"),
    "hypnotic_abyss": ("purkinje_hypnosis", "theta_ganzfeld", "hypnagogic_ganzfeld", "prism_vortex", "cymatic_chladni"),
    "concert_drop": ("inferno_ember",),
}
_LEGACY_EFFECTS = {
    legacy: show for show, names in _LEGACY_EFFECT_GROUPS.items() for legacy in names
}


def canonical_effect(effect: str) -> str:
    """Resolve old service presets to the current show catalogue."""
    return _LEGACY_EFFECTS.get(effect, effect)


LIGHT_ROLES: tuple[str, ...] = (
    "lead_strobe",
    "bass_punch",
    "color_wave",
    "ambient_wash",
    "sparkle_high",
)

# Vivid native Matter Hue (0..360) and Saturation (0..100) palettes.
PALETTE_PRESETS: dict[str, tuple[tuple[float, float], ...]] = {
    "ai_auto": ((335.0, 100.0), (190.0, 100.0), (42.0, 100.0), (275.0, 100.0)),
    "cyberpunk": ((328.0, 100.0), (185.0, 100.0), (272.0, 100.0), (140.0, 100.0)),
    "aurora": ((155.0, 95.0), (195.0, 100.0), (260.0, 95.0), (175.0, 90.0)),
    "inferno": ((8.0, 100.0), (24.0, 100.0), (40.0, 96.0), (355.0, 100.0)),
    "club_neon": ((300.0, 100.0), (195.0, 100.0), (55.0, 100.0), (0.0, 100.0)),
    "sunset_vapor": ((340.0, 95.0), (28.0, 100.0), (285.0, 90.0), (195.0, 85.0)),
    "deep_ocean": ((215.0, 100.0), (188.0, 98.0), (248.0, 92.0), (168.0, 95.0)),
    "monochrome_strobe": ((210.0, 15.0), (210.0, 5.0), (35.0, 10.0), (210.0, 10.0)),
    "optical_opponent": ((325.0, 100.0), (145.0, 100.0), (248.0, 100.0), (52.0, 100.0)),
    "psychedelic_prism": ((315.0, 100.0), (185.0, 100.0), (62.0, 100.0), (265.0, 100.0)),
    "hypnagogic_aura": ((278.0, 100.0), (332.0, 100.0), (186.0, 100.0), (42.0, 100.0)),
    "violet_white": ((285.0, 100.0), (210.0, 4.0), (312.0, 100.0), (210.0, 4.0)),
    "christmas": ((0.0, 100.0), (135.0, 100.0), (38.0, 96.0), (205.0, 10.0)),
    "valentine": ((352.0, 100.0), (328.0, 92.0), (28.0, 16.0), (342.0, 100.0)),
    "saint_jean": ((218.0, 100.0), (210.0, 3.0), (206.0, 100.0), (210.0, 3.0)),
    "halloween": ((22.0, 100.0), (278.0, 100.0), (115.0, 100.0), (210.0, 6.0)),
}

PALETTE_OPTIONS: tuple[str, ...] = tuple(PALETTE_PRESETS.keys())

CONF_LIGHTS = "light_entities"
CONF_MEDIA_ENTITIES = "media_entities"
CONF_PREEMPT_ENTITIES = "preempt_entities"
CONF_OLLAMA_ENABLED = "ollama_enabled"
CONF_OLLAMA_URL = "ollama_url"
CONF_OLLAMA_MODEL = "ollama_model"
CONF_AUDIO_ALLOWED_USERS = "audio_allowed_users"
CONF_MATTER_BUDGET = "matter_budget"
CONF_SECURITY_GUARD = "security_guard"
CONF_CINEMA_AUTO = "cinema_auto"
CONF_ALLOW_HARD_BLACKOUT = "allow_hard_blackout"
CONF_RESTORE_SCENE = "restore_scene"
CONF_SYNC_OFFSET_MS = "sync_offset_ms"
CONF_TRANSPORT_MODE = "transport_mode"
CONF_MATTER_WS_URL = "matter_ws_url"
CONF_PERF_PROFILE = "perf_profile"
CONF_PHOTOSENSITIVE_GUARD = "photosensitive_guard"
CONF_SPATIAL_MODE = "spatial_mode"
CONF_LIGHT_ORDER = "light_order"
CONF_LIGHT_GROUPS = "light_groups"
CONF_GROUP_ORDER = "group_order"

SPATIAL_MODES: tuple[str, ...] = ("ordered", "uniform", "groups", "ha_areas")
DEFAULT_SPATIAL_MODE = "ordered"
MAX_CONTRAST_PCT = 200.0
DEFAULT_CONTRAST_PCT = 100.0

MIN_SYNC_OFFSET_MS = -250
MAX_SYNC_OFFSET_MS = 250
DEFAULT_SYNC_OFFSET_MS = 0
TRANSPORT_MODES: tuple[str, ...] = ("auto", "universal", "matter_native", "research")
DEFAULT_TRANSPORT_MODE = "auto"
DEFAULT_MATTER_WS_URL = ""
PERF_PROFILES: tuple[str, ...] = ("eco", "balanced", "quality", "adaptive")
DEFAULT_PERF_PROFILE = "adaptive"
DEFAULT_PHOTOSENSITIVE_GUARD = False

DEFAULT_OLLAMA_ENABLED = False
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:3b"
DEFAULT_AUDIO_ALLOWED_USERS = ""
PREFERRED_OLLAMA_MODELS: tuple[str, ...] = ("qwen2.5:3b", "llama3.1:8b", "qwen2.5-coder:3b")

MIN_MATTER_BUDGET = 8
MAX_MATTER_BUDGET = 80
DEFAULT_MATTER_BUDGET = 40

WS_AUDIO_MAX_HZ = 20.0
WS_AUDIO_TIMEOUT_SEC = 2.5

LLM_COOLDOWN_SEC = 20.0
LLM_MAX_PER_HOUR = 30
LLM_MAX_CACHE = 256
LLM_BREAKER_FAILURES = 3
LLM_BREAKER_COOLDOWN_SEC = 600.0
MAX_OLLAMA_RESPONSE_BYTES = 65536
MAINTENANCE_WINDOW = (3, 30, 5, 30)  # Local 03:30 - 05:30 maintenance pause window.

STATUS_THROTTLE_SEC = 5.0
