"""10-Engine Spatial & Psycho-Acoustic Choreography + Deterministic Instant Track Classifier."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
from typing import TYPE_CHECKING

from .const import EFFECTS, LIGHT_ROLES, PALETTE_PRESETS

if TYPE_CHECKING:
    from .lumen_clock import ClockSnapshot

PHI = 1.618033988749895


@dataclass(frozen=True)
class ChoreographyPlan:
    """Active lighting choreography produced by AI Director or deterministic classifier.

    Note: ``bpm`` is strictly an artistic tempo hint fallback when no live DSP audio
    stream is active; it is never reported as measured audio BPM.
    """

    colors_hs: tuple[tuple[float, float], ...]
    recommended_effect: str
    bpm: float
    energy: float
    mood: str
    roles: dict[str, str]  # entity_id -> role
    source: str  # "ollama" | "deterministic" | "preset"


@dataclass(frozen=True)
class AudioFrame:
    """Latest real-time DSP telemetry from local browser or Linux monitor client."""

    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    energy: float = 0.0
    beat: bool = False
    bpm: float = 122.0
    next_beat_ms: float = 0.0
    source: str = "none"
    timestamp: float = 0.0
    source_ts_ms: float | None = None
    seq: int = 0
    session_id: str = ""
    confidence: float = 0.0
    beat_phase: float = 0.0
    downbeat: bool = False
    beat_in_bar: int = 0
    onset_strength: float = 0.0
    spectral_centroid: float = 0.0
    spectral_rolloff: float = 0.0
    harmonic_change: float = 0.0
    dominant_chroma: int = 0
    section_change: float = 0.0
    is_silent: bool = False
    loudness: float = 0.0


@dataclass(frozen=True)
class LightTarget:
    """Computed target frame for a single bulb on one choreography tick."""

    entity_id: str
    hs_color: tuple[float, float]
    brightness_pct: int
    transition_sec: float
    is_fast_effect: bool


def room_group_of(
    entity_id: str,
    zone_map: dict[str, str] | None = None,
) -> str:
    """Resolve a synthetic room for standalone renders without Home Assistant."""
    if zone_map and entity_id in zone_map:
        return str(zone_map[entity_id])
    name = entity_id.lower().split(".", 1)[-1]
    parts = [p for p in name.split("_") if p]
    if len(parts) >= 2:
        return parts[0]
    return "default"


def assign_light_roles(entity_ids: list[str], override: dict[str, str] | None = None) -> dict[str, str]:
    """Assign distinct complementary visual roles across lights."""
    roles: dict[str, str] = {}
    default_cycle = ("lead_strobe", "bass_punch", "color_wave", "ambient_wash", "sparkle_high")
    for idx, eid in enumerate(entity_ids):
        if override and override.get(eid) in LIGHT_ROLES:
            roles[eid] = override[eid]
        else:
            roles[eid] = default_cycle[idx % len(default_cycle)]
    return roles


def boost_palette_contrast(colors_hs: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """Ensure every palette has vivid saturation and >= 45 deg separation between adjacent hues."""
    if not colors_hs:
        return PALETTE_PRESETS["ai_auto"]
    out: list[tuple[float, float]] = []
    for idx, (h, s) in enumerate(colors_hs[:4]):
        hue = float(h) % 360.0
        sat = max(72.0, min(100.0, float(s)))
        if out:
            prev_h = out[-1][0]
            diff = abs((hue - prev_h + 180.0) % 360.0 - 180.0)
            if diff < 45.0:
                hue = (prev_h + (137.5 if idx % 2 else 95.0)) % 360.0
        out.append((round(hue, 1), round(sat, 1)))
    while len(out) < 4:
        base_h, base_s = out[len(out) % len(out)]
        out.append((round((base_h + 137.5) % 360.0, 1), base_s))
    return tuple(out)


def classify_track_deterministic(
    title: str,
    artist: str,
    media_type: str,
    entity_ids: list[str],
    *,
    cinema_auto: bool = True,
) -> ChoreographyPlan:
    """Zero-latency deterministic track mood & palette classifier (t=0ms start)."""
    text = f"{title} {artist} {media_type}".lower()
    roles = assign_light_roles(entity_ids)

    if cinema_auto and media_type.lower() in ("movie", "tvshow", "video", "episode"):
        return ChoreographyPlan(
            colors_hs=((28.0, 80.0), (232.0, 88.0), (205.0, 80.0), (18.0, 75.0)),
            recommended_effect="cinema_ambient",
            bpm=70.0,
            energy=0.25,
            mood="cinema",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("noel", "noël", "christmas", "xmas", "jingle", "santa", "sapin", "silent night", "holy night", "hiver", "neige")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["christmas"],
            recommended_effect="christmas_magic",
            bpm=112.0,
            energy=0.72,
            mood="christmas",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("saint-jean", "saint jean", "st-jean", "fete nationale", "fête nationale", "gens du pays", "quebec", "québec", "cowboys fringants", "harmonium", "fleurdelis")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["saint_jean"],
            recommended_effect="saint_jean",
            bpm=118.0,
            energy=0.80,
            mood="saint_jean",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("valentin", "valentine", "amour", "romantic", "romantique", "love song", "je t'aime", "mon coeur", "heartbeat")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["valentine"],
            recommended_effect="valentine_passion",
            bpm=92.0,
            energy=0.58,
            mood="valentine",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("halloween", "spooky", "thriller", "ghostbusters", "monster", "witch", "zombie", "citrouille", "haunted")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["halloween"],
            recommended_effect="halloween_haunt",
            bpm=116.0,
            energy=0.78,
            mood="halloween",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("techno", "edm", "electro", "dubstep", "dnb", "rave", "hardstyle", "trance", "house", "bass", "club", "dj", "remix")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["cyberpunk"],
            recommended_effect="neon_pulse",
            bpm=134.0,
            energy=0.95,
            mood="electronic_high",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("metal", "rock", "punk", "rage", "fire", "burn", "hell", "thrash", "hard")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["inferno"],
            recommended_effect="concert_drop",
            bpm=128.0,
            energy=0.90,
            mood="rock_intense",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("chill", "lofi", "lo-fi", "ambient", "jazz", "piano", "sleep", "acoustic", "rain", "study", "relax")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["aurora"],
            recommended_effect="aurora_breath",
            bpm=84.0,
            energy=0.38,
            mood="chill_ambient",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("rap", "hip hop", "hip-hop", "trap", "drill", "phonk")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["club_neon"],
            recommended_effect="contrast_surge",
            bpm=118.0,
            energy=0.84,
            mood="hiphop_bass",
            roles=roles,
            source="deterministic",
        )

    # Hash track title+artist into a vivid, reproducible 4-hue complementary palette.
    digest = hashlib.sha256(f"{artist}|{title}".encode("utf-8")).digest()
    base_h = (digest[0] / 255.0) * 360.0
    colors = boost_palette_contrast([
        (base_h, 96.0),
        ((base_h + 150.0) % 360.0, 98.0),
        ((base_h + 215.0) % 360.0, 94.0),
        ((base_h + 65.0) % 360.0, 95.0),
    ])
    bpm = 104.0 + (digest[1] % 34)
    energy = 0.68 + ((digest[2] % 28) / 100.0)
    effect = ("neon_pulse", "wave_cascade", "contrast_surge", "cyberpunk_overdrive")[digest[3] % 4]
    return ChoreographyPlan(
        colors_hs=colors,
        recommended_effect=effect,
        bpm=float(bpm),
        energy=round(energy, 2),
        mood="energetic",
        roles=roles,
        source="deterministic",
    )


def compute_choreography_tick(
    entity_ids: list[str],
    effect_mode: str,
    palette_name: str,
    plan: ChoreographyPlan,
    audio: AudioFrame | None,
    *,
    step_idx: int,
    elapsed_sec: float,
    intensity_pct: float = 95.0,
    contrast_pct: float = 100.0,
    speed_mult: float = 1.0,
    min_bulb_interval: float = 0.22,
    lead_times: dict[str, float] | None = None,
    clock_snap: ClockSnapshot | None = None,
    room_ids: dict[str, str] | None = None,
    spatial_mode: str = "ha_areas",
    light_groups: dict[str, str] | None = None,
    group_order: list[str] | None = None,
    strip_entities: set[str] | frozenset[str] | None = None,
) -> tuple[list[LightTarget], float, float]:
    """Compute per-bulb targets and optimal next sleep interval via LumenRender."""
    from .lumen_render import render_musical_scene

    targets, interval, hz = render_musical_scene(
        entity_ids,
        effect_mode,
        palette_name,
        plan,
        audio,
        clock_snap=clock_snap,
        step_idx=step_idx,
        elapsed_sec=elapsed_sec,
        intensity_pct=intensity_pct,
        speed_mult=speed_mult,
        min_bulb_interval=min_bulb_interval,
        lead_times=lead_times,
        room_ids=room_ids,
        spatial_mode=spatial_mode,
        light_groups=light_groups,
        group_order=group_order,
        strip_entities=strip_entities,
    )
    contrast = max(0.0, min(2.0, contrast_pct / 100.0))
    if contrast == 1.0 or (audio is not None and audio.is_silent):
        return targets, interval, hz
    ceiling = max(10, min(100, round(intensity_pct)))
    midpoint = ceiling / 2.0
    return [
        replace(target, brightness_pct=max(1, min(ceiling, round(
            midpoint + (target.brightness_pct - midpoint) * contrast
        ))))
        for target in targets
    ], interval, hz
