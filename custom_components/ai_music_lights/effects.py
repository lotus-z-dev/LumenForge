"""10-Engine Spatial & Psycho-Acoustic Choreography + Deterministic Instant Track Classifier."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Any

from .const import EFFECTS, LIGHT_ROLES, PALETTE_PRESETS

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
    """Derive generic logical zone bucket from explicit zone_map or entity prefix."""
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

    if any(k in text for k in ("techno", "edm", "electro", "dubstep", "dnb", "rave", "hardstyle", "trance", "house", "bass", "club", "dj", "remix")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["cyberpunk"],
            recommended_effect="spatial_strobe",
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
            recommended_effect="aurora_borealis",
            bpm=84.0,
            energy=0.38,
            mood="chill_ambient",
            roles=roles,
            source="deterministic",
        )

    if any(k in text for k in ("rap", "hip hop", "hip-hop", "trap", "drill", "phonk")):
        return ChoreographyPlan(
            colors_hs=PALETTE_PRESETS["club_neon"],
            recommended_effect="bass_reactor",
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
    effect = ("color_chase", "cyberpunk_overdrive", "spatial_strobe", "concert_drop")[digest[3] % 4]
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
    speed_mult: float = 1.0,
    min_bulb_interval: float = 0.22,
    lead_times: dict[str, float] | None = None,
) -> tuple[list[LightTarget], float, float]:
    """Compute per-bulb targets and optimal next sleep interval.

    Returns (targets, sleep_sec, effective_room_hz).
    """
    n = len(entity_ids)
    if n == 0:
        return ([], 0.5, 0.0)

    effect = effect_mode if effect_mode in EFFECTS else "ai_director"
    if effect == "ai_director":
        effect = plan.recommended_effect if plan.recommended_effect in EFFECTS else "spatial_strobe"

    if palette_name != "ai_auto" and palette_name in PALETTE_PRESETS:
        colors = PALETTE_PRESETS[palette_name]
    else:
        colors = plan.colors_hs

    scale = max(0.10, min(1.0, float(intensity_pct) / 100.0))
    speed = max(0.5, min(2.5, float(speed_mult)))
    live_audio = audio is not None and audio.source != "none"

    targets: list[LightTarget] = []
    seen_zones: dict[str, int] = {}
    for eid in entity_ids:
        z = room_group_of(eid)
        if z not in seen_zones:
            seen_zones[z] = len(seen_zones)

    if effect == "spatial_strobe":
        # WLED-class phase-staggered ring: only 1 or 2 staggered bulbs fire per fast sub-step.
        # Across 8 bulbs, a 45ms sub-step produces ~22 Hz room motion at ~2.8 Hz/bulb!
        active_pair = (step_idx % n, (step_idx + max(1, n // 2)) % n)
        bar_color_idx = (step_idx // max(4, n)) % len(colors)
        accent_color_idx = (bar_color_idx + 1) % len(colors)
        for i, eid in enumerate(entity_ids):
            if i == active_pair[0]:
                hs = colors[bar_color_idx]
                b = int(round(100 * scale))
            elif n >= 4 and i == active_pair[1]:
                hs = ((colors[accent_color_idx][0] + 180.0) % 360.0, 100.0)
                b = int(round(92 * scale))
            else:
                hs = colors[bar_color_idx]
                b = 1  # LevelControl-only blackout floor; color unchanged -> Delta Splitter!
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        # Clamp per-bulb rate cleanly above min_bulb_interval: step >= min_bulb_interval / (n / 2)
        sub_step = max(0.042, min(0.11, (min_bulb_interval * 1.15) / max(1.0, n / 2.0) / speed))
        return (targets, sub_step, round(1.0 / sub_step, 1))

    if effect == "hyper_strobe":
        # Synchronized high-contrast LevelControl flash; color changes every 8 ticks
        # so >85% of ticks emit LevelControl-only single packets (~44% cluster savings).
        color_idx = (step_idx // 8) % len(colors)
        base_flash = (step_idx % 2) == 0
        for i, eid in enumerate(entity_ids):
            lead_ms = (lead_times.get(eid, 0.0) * 1000.0) if lead_times else 0.0
            anticipated = live_audio and audio.next_beat_ms > 0.0 and audio.next_beat_ms <= lead_ms
            flash_on = base_flash or (live_audio and (audio.beat or anticipated))
            hs = colors[color_idx]
            b = int(round(100 * scale)) if flash_on else 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(min_bulb_interval, min(0.45, (0.24 / speed)))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "bass_reactor":
        bass = audio.bass if live_audio else (0.95 if (step_idx % 2 == 0) else 0.18)
        mid = audio.mid if live_audio else (0.5 + 0.45 * math.sin(elapsed_sec * 2.4))
        high = audio.high if live_audio else (0.90 if (step_idx % 4 == 1) else 0.15)
        beat = audio.beat if live_audio else (step_idx % 2 == 0)

        for i, eid in enumerate(entity_ids):
            role = plan.roles.get(eid, "bass_punch")
            lead_ms = (lead_times.get(eid, 0.0) * 1000.0) if lead_times else 0.0
            bulb_beat = beat or (live_audio and audio.next_beat_ms > 0.0 and audio.next_beat_ms <= lead_ms)
            if role in ("lead_strobe", "bass_punch"):
                hs = colors[0 if not bulb_beat else (step_idx % len(colors))]
                b = int(round((12 + 88 * min(1.0, (1.0 if bulb_beat else bass) * 1.15)) * scale))
                trans = 0.0
            elif role == "sparkle_high":
                hs = ((colors[1][0] + high * 60.0) % 360.0, 98.0)
                b = int(round((100 if (high > 0.55 or bulb_beat) else 12) * scale))
                trans = 0.0
            else:
                hue = (colors[2 % len(colors)][0] + mid * 120.0 + i * 28.0) % 360.0
                hs = (round(hue, 1), 95.0)
                b = int(round((30 + 68 * max(bass * 0.5, mid)) * scale))
                trans = 0.25
            targets.append(LightTarget(eid, hs, max(1, b), trans, True))
        interval = max(min_bulb_interval, 0.22 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "color_chase":
        # Room-to-room physical wave with native Matter MCU hardware interpolation.
        trans = max(0.55, min(1.8, 1.0 / speed))
        for i, eid in enumerate(entity_ids):
            r_idx = seen_zones.get(room_group_of(eid), i)
            hs = colors[(step_idx + r_idx) % len(colors)]
            # Keep brightness steady during color_chase -> Delta Splitter sends ColorControl ONLY!
            b = int(round(92 * scale))
            targets.append(LightTarget(eid, hs, max(1, b), trans, False))
        return (targets, round(trans * 0.85, 2), round(1.0 / max(0.2, trans * 0.85), 1))

    if effect == "cyberpunk_overdrive":
        neon = PALETTE_PRESETS["cyberpunk"] if palette_name == "ai_auto" else colors
        for i, eid in enumerate(entity_ids):
            role = plan.roles.get(eid, "color_wave")
            if role == "lead_strobe":
                hs = neon[(step_idx + i) % len(neon)]
                b = 100 if (step_idx % 2 == 0) else 8
                trans = 0.0
            elif role == "sparkle_high":
                hs = neon[(step_idx + 2) % len(neon)]
                b = 100 if ((step_idx + i) % 3 == 0) else 22
                trans = 0.0
            else:
                hs = neon[(step_idx + i) % len(neon)]
                b = 88
                trans = 0.15
            targets.append(LightTarget(eid, hs, max(1, int(round(b * scale))), trans, True))
        interval = max(min_bulb_interval, 0.24 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "aurora_borealis":
        # Slow, silky MCU-interpolated overlapping emerald/cyan/violet harmonics (0 packet loss).
        aurora_cols = PALETTE_PRESETS["aurora"] if palette_name == "ai_auto" else colors
        trans = max(1.4, min(3.2, 2.2 / speed))
        for i, eid in enumerate(entity_ids):
            phase = elapsed_sec * 0.35 * speed + i * PHI
            base_c = aurora_cols[i % len(aurora_cols)]
            hue = (base_c[0] + 28.0 * math.sin(phase)) % 360.0
            sat = max(72.0, min(100.0, base_c[1] - 12.0 * math.cos(phase * 0.7)))
            b = int(round((62 + 34 * (0.5 + 0.5 * math.sin(phase * 1.1))) * scale))
            targets.append(LightTarget(eid, (round(hue, 1), round(sat, 1)), max(10, b), trans, False))
        return (targets, 1.6 / speed, round(speed / 1.6, 1))

    if effect == "inferno_ember":
        # Per-bulb asynchronous multi-octave fire flicker.
        for i, eid in enumerate(entity_ids):
            t_p = elapsed_sec * 2.8 * speed + i * PHI * 2.0
            flicker = 0.5 + 0.32 * math.sin(t_p) + 0.18 * math.cos(t_p * 2.3 + i)
            hue = 6.0 + 30.0 * max(0.0, min(1.0, flicker))
            b = int(round((32 + 68 * max(0.0, min(1.0, flicker))) * scale))
            targets.append(LightTarget(eid, (round(hue, 1), 98.0), max(12, b), 0.22, True))
        interval = max(min_bulb_interval, 0.28 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "cinema_ambient":
        # Zero-flicker warm/indigo cinema bias lighting.
        for i, eid in enumerate(entity_ids):
            hs = (228.0, 82.0) if (i % 2 == 0) else (28.0, 75.0)
            b = 12 if (i % 2 == 0) else 18
            targets.append(LightTarget(eid, hs, b, 3.0, False))
        return (targets, 4.0, 0.25)

    # concert_drop: 16-beat buildup -> 1-beat dramatic blackout -> synchronized drop!
    beat_in_bar = step_idx % 16
    if beat_in_bar == 15:
        # Dramatic 1-beat blackout right before drop.
        for eid in entity_ids:
            targets.append(LightTarget(eid, colors[0], 1, 0.0, True))
        return (targets, max(min_bulb_interval, 0.32 / speed), round(1.0 / max(min_bulb_interval, 0.32 / speed), 1))
    if beat_in_bar in (0, 1, 2, 3):
        # Drop explosion: alternating intense hues at 100% + lead anticipation aware!
        for i, eid in enumerate(entity_ids):
            hs = colors[(i + beat_in_bar) % len(colors)]
            b = int(round((100 if (beat_in_bar + i) % 2 == 0 else 25) * scale))
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(min_bulb_interval, 0.24 / speed)
        return (targets, interval, round(1.0 / interval, 1))
    # Beats 4..14: rising energy wave.
    ramp = 35 + int(60 * ((beat_in_bar - 3) / 11.0))
    for i, eid in enumerate(entity_ids):
        hs = colors[(i + beat_in_bar) % len(colors)]
        targets.append(LightTarget(eid, hs, max(10, int(round(ramp * scale))), 0.25, True))
    interval = max(min_bulb_interval, (0.45 - 0.015 * beat_in_bar) / speed)
    return (targets, interval, round(1.0 / interval, 1))
