"""LumenRender: perceptual OKLab/OKLCH color management, VirtualCanvas, and musical-clock choreography."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
from typing import TYPE_CHECKING

from .const import EFFECTS, PALETTE_PRESETS, SPATIAL_MODES, canonical_effect
from .effects import AudioFrame, ChoreographyPlan, LightTarget, room_group_of

if TYPE_CHECKING:
    from .lumen_clock import ClockSnapshot

PHI = 1.618033988749895


def _cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


def srgb_to_linear(c: float) -> float:
    """Convert gamma-encoded sRGB component in [0, 1] to linear light."""
    c = max(0.0, min(1.0, float(c)))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c: float) -> float:
    """Convert linear sRGB component in [0, 1] to gamma-encoded sRGB."""
    c = max(0.0, min(1.0, float(c)))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def hs_to_srgb(h_deg: float, s_pct: float, v: float = 1.0) -> tuple[float, float, float]:
    """Convert Home Assistant Hue [0..360] & Saturation [0..100] + Value [0..1] to sRGB [0..1]."""
    h = (float(h_deg) % 360.0) / 60.0
    s = max(0.0, min(1.0, float(s_pct) / 100.0))
    val = max(0.0, min(1.0, float(v)))
    c = val * s
    x = c * (1.0 - abs((h % 2.0) - 1.0))
    m = val - c
    if h < 1.0:
        r, g, b = c, x, 0.0
    elif h < 2.0:
        r, g, b = x, c, 0.0
    elif h < 3.0:
        r, g, b = 0.0, c, x
    elif h < 4.0:
        r, g, b = 0.0, x, c
    elif h < 5.0:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return (
        max(0.0, min(1.0, r + m)),
        max(0.0, min(1.0, g + m)),
        max(0.0, min(1.0, b + m)),
    )


def srgb_to_hs(r: float, g: float, b: float) -> tuple[float, float]:
    """Convert sRGB [0..1] to Home Assistant Hue [0..360] and Saturation [0..100]."""
    r = max(0.0, min(1.0, float(r)))
    g = max(0.0, min(1.0, float(g)))
    b = max(0.0, min(1.0, float(b)))
    mx = max(r, g, b)
    mn = min(r, g, b)
    d = mx - mn
    if d <= 1e-7:
        return (0.0, 0.0)
    if mx == r:
        h = 60.0 * (((g - b) / d) % 6.0)
    elif mx == g:
        h = 60.0 * (((b - r) / d) + 2.0)
    else:
        h = 60.0 * (((r - g) / d) + 4.0)
    s = 0.0 if mx <= 1e-7 else (d / mx) * 100.0
    return (round(h % 360.0, 1), round(max(0.0, min(100.0, s)), 1))


def srgb_to_oklab(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Convert sRGB [0..1] to Björn Ottosson OKLab (L, a, b)."""
    lr = srgb_to_linear(r)
    lg = srgb_to_linear(g)
    lb = srgb_to_linear(b)
    l = _cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb)
    m = _cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb)
    s = _cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def oklab_to_linear_srgb(L: float, a: float, b: float) -> tuple[float, float, float]:
    """Convert OKLab to unbounded linear sRGB for gamut testing or conversion."""
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l = l_ * l_ * l_
    m = m_ * m_ * m_
    s = s_ * s_ * s_
    return (
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def oklab_to_srgb(L: float, a: float, b: float) -> tuple[float, float, float]:
    """Convert OKLab to clamped sRGB [0..1]."""
    lr, lg, lb = oklab_to_linear_srgb(L, a, b)
    return (linear_to_srgb(lr), linear_to_srgb(lg), linear_to_srgb(lb))


def oklab_to_oklch(L: float, a: float, b: float) -> tuple[float, float, float]:
    """Convert OKLab (L, a, b) to OKLCH (L, C, h_deg)."""
    c = math.hypot(a, b)
    h = (math.degrees(math.atan2(b, a)) % 360.0) if c > 1e-7 else 0.0
    return (L, c, h)


def oklch_to_oklab(L: float, C: float, h_deg: float) -> tuple[float, float, float]:
    """Convert OKLCH (L, C, h_deg) to OKLab (L, a, b)."""
    rad = math.radians(float(h_deg))
    return (L, C * math.cos(rad), C * math.sin(rad))


def gamut_clip_oklch(L: float, C: float, h_deg: float) -> tuple[float, float, float]:
    """Clamp chroma C by binary search so OKLCH stays strictly inside the sRGB gamut."""
    L = max(0.0, min(1.0, float(L)))
    C = max(0.0, float(C))
    h_deg = float(h_deg) % 360.0
    _, a, b = oklch_to_oklab(L, C, h_deg)
    lr, lg, lb = oklab_to_linear_srgb(L, a, b)
    if 0.0 <= lr <= 1.0 and 0.0 <= lg <= 1.0 and 0.0 <= lb <= 1.0:
        return (L, C, h_deg)

    lo, hi = 0.0, C
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        _, ma, mb = oklch_to_oklab(L, mid, h_deg)
        mr, mg, mb_c = oklab_to_linear_srgb(L, ma, mb)
        if 0.0 <= mr <= 1.0 and 0.0 <= mg <= 1.0 and 0.0 <= mb_c <= 1.0:
            lo = mid
        else:
            hi = mid
    return (L, lo, h_deg)


def oklch_to_hs(L: float, C: float, h_deg: float) -> tuple[float, float]:
    """Gamut-safe conversion from OKLCH to Home Assistant HS (hue 0..360, sat 0..100)."""
    gl, gc, gh = gamut_clip_oklch(L, C, h_deg)
    _, a, b = oklch_to_oklab(gl, gc, gh)
    r, g, bl = oklab_to_srgb(gl, a, b)
    return srgb_to_hs(r, g, bl)


def hs_to_oklch(h_deg: float, s_pct: float, v: float = 0.85) -> tuple[float, float, float]:
    """Convert Home Assistant HS to OKLCH (L, C, h_deg)."""
    r, g, b = hs_to_srgb(h_deg, s_pct, v)
    L, a, b_lab = srgb_to_oklab(r, g, b)
    return oklab_to_oklch(L, a, b_lab)


def oklch_to_xy(L: float, C: float, h_deg: float) -> tuple[float, float]:
    """Gamut-safe conversion from OKLCH to CIE 1931 xy (D65)."""
    gl, gc, gh = gamut_clip_oklch(L, C, h_deg)
    _, a, b = oklch_to_oklab(gl, gc, gh)
    lr, lg, lb = oklab_to_linear_srgb(gl, a, b)
    lr = max(0.0, min(1.0, lr))
    lg = max(0.0, min(1.0, lg))
    lb = max(0.0, min(1.0, lb))
    X = 0.4124564 * lr + 0.3575761 * lg + 0.1804375 * lb
    Y = 0.2126729 * lr + 0.7151522 * lg + 0.0721750 * lb
    Z = 0.0193339 * lr + 0.1191920 * lg + 0.9503041 * lb
    denom = X + Y + Z
    if denom <= 1e-7:
        return (0.3127, 0.3290)
    return (round(X / denom, 4), round(Y / denom, 4))


def oklab_delta_e(
    lab1: tuple[float, float, float], lab2: tuple[float, float, float]
) -> float:
    """Euclidean perceptual color difference in OKLab space."""
    return math.sqrt(
        (lab1[0] - lab2[0]) ** 2
        + (lab1[1] - lab2[1]) ** 2
        + (lab1[2] - lab2[2]) ** 2
    )


def interpolate_oklch(
    c1: tuple[float, float, float],
    c2: tuple[float, float, float],
    t: float,
) -> tuple[float, float, float]:
    """Shortest-arc perceptual OKLCH interpolation for t in [0, 1]."""
    u = max(0.0, min(1.0, float(t)))
    L1, C1, h1 = c1
    L2, C2, h2 = c2
    dh = ((h2 - h1 + 180.0) % 360.0) - 180.0
    h = (h1 + u * dh) % 360.0
    L = L1 + u * (L2 - L1)
    C = C1 + u * (C2 - C1)
    return gamut_clip_oklch(L, C, h)


def perceptual_brightness_pct(
    norm: float, min_pct: int = 1, max_pct: int = 100
) -> int:
    """Apply perceptual lightness compensation (smart bulbs look linear in ~L^2.2)."""
    u = max(0.0, min(1.0, float(norm)))
    curved = u ** 1.45
    val = min_pct + (max_pct - min_pct) * curved
    return max(min_pct, min(max_pct, int(round(val))))


@dataclass(frozen=True)
class SpatialLightNode:
    """Hardware-agnostic normalized 2D coordinates and role for one bulb."""

    entity_id: str
    x: float
    y: float
    room_group: tuple[str, str]
    role: str


class VirtualCanvas:
    """Normalized 2D spatial layout engine independent of Matter transport."""

    def __init__(
        self,
        entity_ids: list[str],
        roles: dict[str, str] | None = None,
        coords_override: dict[str, tuple[float, float]] | None = None,
        *,
        room_ids: dict[str, str] | None = None,
    ) -> None:
        self.nodes: list[SpatialLightNode] = []
        groups: dict[tuple[str, str], list[str]] = {}
        group_by_entity: dict[str, tuple[str, str]] = {}
        for eid in entity_ids:
            if room_ids is None:
                group = ("room", room_group_of(eid))
            elif area_id := room_ids.get(eid):
                group = ("room", area_id)
            else:
                group = ("light", eid)
            group_by_entity[eid] = group
            groups.setdefault(group, []).append(eid)

        positions: dict[str, tuple[float, float]] = {}
        for row, bulbs in enumerate(groups.values()):
            y = row / (len(groups) - 1) if len(groups) > 1 else 0.5
            for column, eid in enumerate(bulbs):
                x = column / (len(bulbs) - 1) if len(bulbs) > 1 else 0.5
                positions[eid] = (round(x, 4), round(y, 4))

        for eid in entity_ids:
            x, y = coords_override.get(eid, positions[eid]) if coords_override else positions[eid]
            self.nodes.append(
                SpatialLightNode(
                    entity_id=eid,
                    x=max(0.0, min(1.0, float(x))),
                    y=max(0.0, min(1.0, float(y))),
                    room_group=group_by_entity[eid],
                    role=(roles or {}).get(eid, "color_wave"),
                )
            )


@lru_cache(maxsize=128)
def _canvas_nodes(
    entities: tuple[str, ...],
    roles: tuple[tuple[str, str], ...],
    rooms: tuple[tuple[str, str], ...] | None,
) -> tuple[SpatialLightNode, ...]:
    return tuple(VirtualCanvas(
        list(entities), roles=dict(roles), room_ids=None if rooms is None else dict(rooms)
    ).nodes)


@lru_cache(maxsize=128)
def _perceptual_palette(
    colors: tuple[tuple[float, float], ...]
) -> tuple[tuple[float, float, float], ...]:
    return tuple(hs_to_oklch(h, s, v=0.88) for h, s in colors)


def _render_show(
    effect: str,
    nodes: tuple[SpatialLightNode, ...],
    colors: tuple[tuple[float, float], ...],
    audio: AudioFrame | None,
    clock_snap: ClockSnapshot | None,
    elapsed: float,
    bpm: float,
    speed: float,
    intensity: float,
    interval_floor: float,
    *,
    use_rooms: bool,
) -> tuple[list[LightTarget], float, float]:
    """Render sparse keyframes whose in-between motion runs on the lamps."""
    beat_sec = 60.0 / max(40.0, min(230.0, bpm))
    phase = clock_snap.beat_phase if clock_snap and clock_snap.is_synced else elapsed / beat_sec % 1.0
    beat_in_bar = (
        clock_snap.beat_in_bar if clock_snap and clock_snap.is_synced else int(elapsed / beat_sec) % 4
    )
    if effect == "color_tide":
        # Follow a moving crest made of continuous hardware fades between sparse endpoints.
        span = max(1.0, 2.4 / speed)
        cue = int(elapsed / span)
        palette = _perceptual_palette(colors)
        move = max(0.3, span - (elapsed % span))
        cadence = max(interval_floor, min(0.65, span / 3.0))
        targets = []
        for node in nodes:
            position = (cue + 1) * 0.17 - 0.38 * node.x - 0.26 * node.y
            cursor = position % 1.0 * len(palette)
            first = int(cursor)
            second = (first + 1) % len(palette)
            hs = oklch_to_hs(*interpolate_oklch(palette[first], palette[second], cursor - first))
            level = 6 + 94 * (0.5 + 0.5 * math.cos(position * math.tau))
            targets.append(LightTarget(node.entity_id, hs, max(2, min(100, int(level * intensity))), move, False))
        return targets, cadence, round(1.0 / cadence, 1)

    if effect in ("room_relay", "chromatic_counterpoint"):
        rooms = dict.fromkeys(node.room_group for node in nodes)
        lanes = {room: index for index, room in enumerate(rooms)}
        use_room_lanes = len(rooms) > 1
        lane_by_entity = {
            node.entity_id: lanes[node.room_group] if use_room_lanes else index
            for index, node in enumerate(nodes)
        }

    if effect == "chromatic_counterpoint":
        # Two color voices alternate emphasis as the musical phrase develops.
        harmony = audio.dominant_chroma if audio and audio.confidence >= 0.35 else 0
        phrase = int(elapsed / max(1.2, beat_sec * 8.0 / speed))
        palette = _perceptual_palette(colors)
        left = palette[(phrase + harmony // 3) % len(palette)]
        right = (left[0], left[1], (left[2] + 155.0) % 360.0)
        voices = (oklch_to_hs(*left), oklch_to_hs(*right))
        cadence = max(interval_floor, min(0.55, beat_sec))
        swell = 0.5 + 0.5 * math.cos(elapsed * speed / (4.0 * beat_sec) * math.tau)
        return [
            LightTarget(node.entity_id, voices[(lane_by_entity[node.entity_id] + phrase) % 2],
                        max(2, min(100, int((4 + 96 * (
                            swell if (lane_by_entity[node.entity_id] + phrase) % 2 == 0 else 1.0 - swell
                        )) * intensity))), 0.7, False)
            for node in nodes
        ], cadence, round(1.0 / cadence, 1)

    if effect == "room_relay":
        cadence = max(interval_floor, min(0.20, beat_sec / 3.0))
        cue_period = max(0.34, beat_sec / speed)
        cue = int(elapsed / cue_period)
        lane_count = max(lane_by_entity.values()) + 1
        active = cue % lane_count
        palette_shift = cue // lane_count
        targets = []
        for node in nodes:
            lane = lane_by_entity[node.entity_id]
            if lane_count == 1:
                level = (100, 48, 2, 48)[cue % 4]
            else:
                level = 100 if lane == active else 2
            hs = colors[(lane + palette_shift) % len(colors)]
            targets.append(LightTarget(
                node.entity_id, hs, max(1, min(100, int(level * intensity))),
                0.0 if level >= 90 else 0.1, False,
            ))
        return targets, cadence, round(1.0 / cadence, 1)

    # drum_section: razor-sharp 0ms kick/snare slam with maximum contrast (guard clamps only if enabled).
    cadence = max(interval_floor, min(0.16, beat_sec / 3.0))
    first_half = phase < 0.5
    phrase = int(elapsed / max(1.0, 4.0 * beat_sec / speed))
    bass_strength = 0.90 if audio is None else min(1.0, max(0.0, audio.bass))
    high_strength = 0.85 if audio is None else min(1.0, max(0.0, audio.high))
    targets = []
    for index, node in enumerate(nodes):
        low_voice = index % 2 == 0
        accent = first_half == low_voice
        strength = bass_strength if low_voice else high_strength
        if accent:
            level = min(100, int(76 + 24 * strength)) if audio is not None else 100
        else:
            level = 2
        hs = colors[(index + phrase + (1 if accent else 0)) % len(colors)]
        targets.append(LightTarget(node.entity_id, hs, max(1, min(100, int(level * intensity))),
                                  0.0, True))
    return targets, cadence, round(1.0 / cadence, 1)


def _max_chroma_hs(L: float, h_deg: float, chroma: float = 0.37) -> tuple[float, float]:
    """Map OKLCH hue onto the exact sRGB gamut boundary for maximum Helmholtz-Kohlrausch chroma."""
    return oklch_to_hs(L, chroma, h_deg % 360.0)


def _musical_pulse(
    audio: AudioFrame | None,
    live_audio: bool,
    beat_phase: float,
    step_idx: int,
) -> tuple[bool, bool, float, float, float, float, float]:
    """Extract unified (beat_hit, downbeat_hit, onset, bass, mid, high, energy) from live audio or clock."""
    if live_audio and audio is not None:
        beat_hit = bool(audio.beat or audio.downbeat or audio.onset_strength >= 0.45)
        downbeat_hit = bool(audio.downbeat)
        return (
            beat_hit,
            downbeat_hit,
            float(audio.onset_strength),
            float(audio.bass),
            float(audio.mid),
            float(audio.high),
            float(audio.energy),
        )
    beat_hit = (beat_phase < 0.22) or (step_idx % 2 == 0)
    downbeat_hit = (step_idx % 8) == 0
    return (
        beat_hit,
        downbeat_hit,
        0.90 if beat_hit else 0.15,
        0.92 if beat_hit else 0.14,
        0.50 + 0.45 * math.sin(beat_phase * math.tau),
        0.88 if (step_idx % 4 == 1) else 0.12,
        0.78 if beat_hit else 0.32,
    )


def _resolve_ordered_groups(
    entity_ids: list[str],
    light_groups: dict[str, str] | None,
    group_order: list[str] | None,
) -> list[tuple[str, list[str]]]:
    """Group configured lights in deterministic user order (preserving ungrouped lights as solo lanes)."""
    groups_map: dict[str, list[str]] = {}
    raw_groups = light_groups or {}
    for eid in entity_ids:
        raw_name = str(raw_groups.get(eid, "") or "").strip()
        key = f"grp:{raw_name}" if raw_name else f"solo:{eid}"
        groups_map.setdefault(key, []).append(eid)

    ordered_keys: list[str] = []
    for name in group_order or ():
        clean = str(name or "").strip()
        key = f"grp:{clean}"
        if clean and key in groups_map and key not in ordered_keys:
            ordered_keys.append(key)
    for key in groups_map:
        if key not in ordered_keys:
            ordered_keys.append(key)
    return [(k, groups_map[k]) for k in ordered_keys]


_STRIP_EFFECT_PROFILES: dict[str, tuple[int, int, float | None, float, float, bool | None]] = {
    # (min_b, max_b, transition_sec_override, sat_scale, hue_shift_deg, is_fast_override)
    "ai_director": (12, 100, 0.12, 1.05, 0.0, None),
    "neon_pulse": (1, 100, 0.0, 1.08, 0.0, True),
    "wave_cascade": (10, 96, 0.14, 1.06, 12.0, False),
    "contrast_surge": (4, 100, 0.06, 1.10, 180.0, None),
    "police_laser": (1, 100, 0.0, 1.05, 0.0, True),
    "lightning_storm": (3, 100, None, 1.00, 0.0, True),
    "hyper_strobe": (1, 100, 0.0, 1.05, 0.0, True),
    "concert_drop": (1, 100, None, 1.08, 0.0, True),
    "cyberpunk_overdrive": (8, 100, 0.06, 1.10, 15.0, True),
    "christmas_magic": (12, 95, 0.20, 1.05, 0.0, False),
    "valentine_passion": (14, 88, 0.35, 1.05, 0.0, False),
    "saint_jean": (12, 98, 0.14, 1.06, 0.0, False),
    "halloween_haunt": (6, 94, 0.10, 1.08, 0.0, None),
    "hypnotic_abyss": (6, 78, 0.45, 1.08, 0.0, False),
    "pendulum_trance": (8, 92, 0.18, 1.05, 0.0, False),
    "aurora_breath": (10, 86, 0.40, 1.05, 0.0, False),
    "cinema_ambient": (10, 35, 0.60, 0.90, 0.0, False),
}


def _apply_strip_profiles(
    targets: list[LightTarget],
    effect_mode: str,
    strip_entities: set[str] | frozenset[str] | None,
) -> list[LightTarget]:
    """Optimize brightness, chroma, and transition smoothness for Matter light strips."""
    if not strip_entities:
        return targets
    canonical = canonical_effect(effect_mode)
    prof = _STRIP_EFFECT_PROFILES.get(canonical)
    if prof is None:
        return targets
    min_b, max_b, tr_override, sat_scale, hue_shift, fast_override = prof
    out: list[LightTarget] = []
    for t in targets:
        if t.entity_id not in strip_entities:
            out.append(t)
            continue
        h, s = t.hs_color
        new_h = (h + hue_shift) % 360.0 if hue_shift else h
        new_s = max(0.0, min(100.0, s * sat_scale))
        new_b = max(min_b, min(max_b, t.brightness_pct))
        new_tr = t.transition_sec if tr_override is None else tr_override
        new_fast = t.is_fast_effect if fast_override is None else fast_override
        out.append(LightTarget(t.entity_id, (new_h, new_s), new_b, new_tr, new_fast))
    return out


def render_musical_scene(
    entity_ids: list[str],
    effect_mode: str,
    palette_name: str,
    plan: ChoreographyPlan,
    audio: AudioFrame | None,
    *,
    clock_snap: ClockSnapshot | None = None,
    step_idx: int = 0,
    elapsed_sec: float = 0.0,
    intensity_pct: float = 95.0,
    speed_mult: float = 1.0,
    min_bulb_interval: float = 0.22,
    lead_times: dict[str, float] | None = None,
    room_ids: dict[str, str] | None = None,
    spatial_mode: str = "ha_areas",
    light_groups: dict[str, str] | None = None,
    group_order: list[str] | None = None,
    strip_entities: set[str] | frozenset[str] | None = None,
) -> tuple[list[LightTarget], float, float]:
    """Compute perceptual OKLab/OKLCH light targets synchronized to LumenClock + audio."""
    targets, interval, hz = _render_musical_scene_core(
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
    )
    return (_apply_strip_profiles(targets, effect_mode, strip_entities), interval, hz)


def _render_musical_scene_core(
    entity_ids: list[str],
    effect_mode: str,
    palette_name: str,
    plan: ChoreographyPlan,
    audio: AudioFrame | None,
    *,
    clock_snap: ClockSnapshot | None = None,
    step_idx: int = 0,
    elapsed_sec: float = 0.0,
    intensity_pct: float = 95.0,
    speed_mult: float = 1.0,
    min_bulb_interval: float = 0.22,
    lead_times: dict[str, float] | None = None,
    room_ids: dict[str, str] | None = None,
    spatial_mode: str = "ha_areas",
    light_groups: dict[str, str] | None = None,
    group_order: list[str] | None = None,
) -> tuple[list[LightTarget], float, float]:
    n = len(entity_ids)
    if n == 0:
        return ([], 0.5, 0.0)

    mode = spatial_mode if spatial_mode in SPATIAL_MODES else "ha_areas"

    # Uniform mode ("Toutes pareilles"): render 1 master voice and broadcast identically to every bulb.
    if mode == "uniform" and n > 1:
        lead_master = {entity_ids[0]: max((lead_times or {}).values(), default=0.0)} if lead_times else None
        master_targets, interval, hz = render_musical_scene(
            [entity_ids[0]],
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
            lead_times=lead_master,
            room_ids={},
            spatial_mode="ordered",
        )
        lead = master_targets[0]
        return (
            [
                LightTarget(eid, lead.hs_color, lead.brightness_pct, lead.transition_sec, lead.is_fast_effect)
                for eid in entity_ids
            ],
            interval,
            hz,
        )

    # Custom Groups mode ("Groupes"): render across ordered group lanes, then fan out in lockstep per group.
    if mode == "groups":
        ordered_groups = _resolve_ordered_groups(entity_ids, light_groups, group_order)
        reps = [members[0] for _, members in ordered_groups]
        rep_leads = (
            {
                members[0]: max((lead_times.get(m, 0.0) for m in members), default=0.0)
                for _, members in ordered_groups
            }
            if lead_times
            else None
        )
        rep_targets, interval, hz = render_musical_scene(
            reps,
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
            lead_times=rep_leads,
            room_ids={},
            spatial_mode="ordered",
        )
        by_member: dict[str, LightTarget] = {}
        for (_, members), rep_tgt in zip(ordered_groups, rep_targets):
            for member in members:
                by_member[member] = LightTarget(
                    member,
                    rep_tgt.hs_color,
                    rep_tgt.brightness_pct,
                    rep_tgt.transition_sec,
                    rep_tgt.is_fast_effect,
                )
        return ([by_member[eid] for eid in entity_ids], interval, hz)

    effect = effect_mode if effect_mode in EFFECTS else "ai_director"
    if effect == "ai_director":
        effect = canonical_effect(plan.recommended_effect) if plan.recommended_effect in EFFECTS else "room_relay"
        if effect == "ai_director":
            effect = "room_relay"

    if palette_name != "ai_auto" and palette_name in PALETTE_PRESETS:
        colors = PALETTE_PRESETS[palette_name]
    else:
        colors = plan.colors_hs

    scale = max(0.10, min(1.0, float(intensity_pct) / 100.0))
    speed = max(0.5, min(2.5, float(speed_mult)))
    live_audio = audio is not None and audio.source != "none"

    if mode == "ordered":
        # Strict sequential line 0..N-1 in exact user-configured order (each light is its own lane).
        nodes = tuple(
            SpatialLightNode(
                entity_id=eid,
                x=round(idx / float(max(1, n - 1)), 4) if n > 1 else 0.5,
                y=0.5,
                room_group=("order", str(idx)),
                role=plan.roles.get(eid, "color_wave"),
            )
            for idx, eid in enumerate(entity_ids)
        )
    else:
        rooms = None if room_ids is None else tuple(sorted(room_ids.items()))
        nodes = _canvas_nodes(tuple(entity_ids), tuple(sorted(plan.roles.items())), rooms)
    colors = tuple(colors) or PALETTE_PRESETS["ai_auto"]
    oklch_palette = _perceptual_palette(colors)

    # Resolve musical clock state
    bpm = (
        audio.bpm
        if live_audio
        else (clock_snap.bpm if clock_snap and clock_snap.is_synced else plan.bpm)
    )
    if effect in ("color_tide", "room_relay", "drum_section", "chromatic_counterpoint") and not (
        audio and audio.is_silent
    ):
        return _render_show(effect, nodes, colors, audio, clock_snap, elapsed_sec,
                            bpm, speed, scale, min_bulb_interval, use_rooms=room_ids is not None)
    beat_phase = (
        clock_snap.beat_phase
        if clock_snap and clock_snap.is_synced
        else (audio.beat_phase if live_audio else ((elapsed_sec * bpm / 60.0) % 1.0))
    )
    beat_in_bar = (
        clock_snap.beat_in_bar
        if clock_snap and clock_snap.is_synced
        else (audio.beat_in_bar if live_audio else (step_idx % 4))
    )
    bar_phase = ((beat_in_bar + beat_phase) / 4.0) % 1.0
    beat_hit, downbeat_hit, onset, bass, mid, high, energy = _musical_pulse(
        audio, live_audio, beat_phase, step_idx
    )
    centroid = audio.spectral_centroid if live_audio and audio is not None else 0.4
    dom_chroma = audio.dominant_chroma if live_audio and audio is not None else (step_idx % 12)
    harm_chg = audio.harmonic_change if live_audio and audio is not None else 0.3
    sec_chg = audio.section_change if live_audio and audio is not None else 0.2

    def _bulb_anticipated(eid: str) -> bool:
        if not (live_audio and audio is not None and lead_times and audio.next_beat_ms > 0.0):
            return False
        return audio.next_beat_ms <= lead_times.get(eid, 0.0) * 1000.0

    # Safe silence handling: never flash during genuine audio silence.
    if live_audio and audio is not None and audio.is_silent:
        sil_targets: list[LightTarget] = []
        for i, node in enumerate(nodes):
            wave = 0.5 + 0.5 * math.sin((elapsed_sec * 0.6) + i * PHI)
            c1 = oklch_palette[i % len(oklch_palette)]
            c2 = oklch_palette[(i + 1) % len(oklch_palette)]
            hs = oklch_to_hs(*interpolate_oklch(c1, c2, wave))
            b = perceptual_brightness_pct(0.14 * scale, min_pct=5, max_pct=18)
            sil_targets.append(LightTarget(node.entity_id, hs, b, 1.6, False))
        return (sil_targets, 1.0, 1.0)

    # Never downgrade user-selected strobe effects on non-silent audio.
    targets: list[LightTarget] = []

    if effect == "neon_pulse":
        # Iconic repeatable LED-strip signature: 1s Electric Violet -> 1s Crisp White -> 1s Violet -> 2% Blackout Dip!
        slot_sec = max(0.45, min(1.4, 1.0 / speed))
        slot = (int(elapsed_sec / slot_sec) if elapsed_sec > 0.0 else step_idx) % 4
        primary_hs = (285.0, 100.0) if palette_name == "ai_auto" else colors[0]
        white_hs = (210.0, 4.0) if palette_name == "ai_auto" else (
            colors[1] if len(colors) > 1 and colors[1][1] < 25.0 else (210.0, 4.0)
        )
        for i, eid in enumerate(entity_ids):
            if slot == 3:
                # Universal blackout breath for maximum punch when slot 0 slams back to 100%!
                hs = primary_hs
                b = 2
            elif n == 1:
                hs = white_hs if slot == 1 else primary_hs
                b = int(round(100 * scale))
            else:
                use_white = ((i + slot) % 2 == 1) if slot in (0, 1) else (i % 2 == 1)
                hs = white_hs if use_white else primary_hs
                b = int(round(100 * scale)) if (slot != 2 or i % 2 == 0) else 4
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        cadence = max(min_bulb_interval, min(0.50, slot_sec / 2.0))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "christmas_magic":
        # Festive Christmas signature: Emerald Tree + Crimson Red alternating, Warm Gold wave, Snow White sparkles!
        step_sec = max(0.50, min(1.25, 0.85 / speed))
        c_step = int(elapsed_sec / step_sec) if elapsed_sec > 0.0 else step_idx
        phase_4 = c_step % 4
        red_hs = (0.0, 100.0) if palette_name == "ai_auto" else colors[0]
        green_hs = (135.0, 100.0) if palette_name == "ai_auto" else colors[min(1, len(colors) - 1)]
        gold_hs = (38.0, 96.0) if palette_name == "ai_auto" else colors[min(2, len(colors) - 1)]
        snow_hs = (205.0, 10.0)
        gold_head = (c_step // 1) % max(1, n)
        for i, eid in enumerate(entity_ids):
            if n == 1:
                seq = ((red_hs, 100), (green_hs, 100), (gold_hs, 100), (snow_hs, 100))
                hs, lvl = seq[phase_4]
                if phase_4 == 1 and beat_phase > 0.6:
                    lvl = 14
                targets.append(LightTarget(eid, hs, max(2, int(round(lvl * scale))), 0.1 if phase_4 != 3 else 0.0, True))
            elif phase_4 in (0, 2):
                is_red = ((i + (0 if phase_4 == 0 else 1)) % 2 == 0)
                hs = red_hs if is_red else green_hs
                lvl = 100 if (is_red == (phase_4 == 0)) else 14
                targets.append(LightTarget(eid, hs, max(2, int(round(lvl * scale))), 0.1, True))
            elif phase_4 == 1:
                if i == gold_head or i == (gold_head + max(1, n // 2)) % n:
                    targets.append(LightTarget(eid, gold_hs, max(2, int(round(100 * scale))), 0.0, True))
                else:
                    hs = red_hs if i % 2 == 0 else green_hs
                    targets.append(LightTarget(eid, hs, max(2, int(round(10 * scale))), 0.2, True))
            else:
                sparkle = (i % 2 == (c_step // 4) % 2) or downbeat_hit
                if sparkle:
                    targets.append(LightTarget(eid, snow_hs, max(2, int(round(100 * scale))), 0.0, True))
                else:
                    hs = green_hs if i % 2 == 0 else red_hs
                    targets.append(LightTarget(eid, hs, max(2, int(round(6 * scale))), 0.1, True))
        cadence = max(min_bulb_interval, min(0.45, step_sec / 2.0))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "valentine_passion":
        # Romantic high-contrast cardiac heartbeat (lub-dub): Ruby Red, Hot Rose & Pearl Champagne!
        cycle_sec = max(1.6, min(3.2, 2.2 / speed))
        u = ((elapsed_sec % cycle_sec) / cycle_sec) if elapsed_sec > 0.0 else ((step_idx % 8) / 8.0)
        ruby_hs = (352.0, 100.0) if palette_name == "ai_auto" else colors[0]
        rose_hs = (328.0, 92.0) if palette_name == "ai_auto" else colors[min(1, len(colors) - 1)]
        pearl_hs = (28.0, 16.0)
        for i, eid in enumerate(entity_ids):
            if u < 0.18:
                hs = ruby_hs
                lvl = 100
                tr = 0.0
            elif u < 0.34:
                hs = rose_hs
                lvl = 14
                tr = 0.2
            elif u < 0.52:
                hs = pearl_hs if (n > 1 and i % 2 == 1) else rose_hs
                lvl = 92
                tr = 0.0
            else:
                hs = ruby_hs if i % 2 == 0 else rose_hs
                lvl = 3
                tr = 0.5
            targets.append(LightTarget(eid, hs, max(2, int(round(lvl * scale))), tr, u < 0.52))
        cadence = max(min_bulb_interval, min(0.40, cycle_sec / 8.0))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "saint_jean":
        # Pure Quebec Saint-Jean-Baptiste: Bleu Fleurdelise (218 deg) & Pure White repeating wave + firework burst!
        step_sec = max(0.45, min(1.15, 0.80 / speed))
        sj_step = int(elapsed_sec / step_sec) if elapsed_sec > 0.0 else step_idx
        cyc = sj_step % 6
        blue_hs = (218.0, 100.0) if palette_name == "ai_auto" else colors[0]
        white_hs = (210.0, 3.0)
        white_pos = sj_step % max(1, n)
        for i, eid in enumerate(entity_ids):
            if cyc == 4:
                # Deep midnight Fleurdelise dip before the white firework pop
                targets.append(LightTarget(eid, blue_hs, max(2, int(round(6 * scale))), 0.1, True))
            elif cyc == 5:
                # Pure White firework burst (alternating on odd/even in multi-light for crisp depth)
                hs = white_hs if (n == 1 or (i + (sj_step // 6)) % 2 == 0 or downbeat_hit) else blue_hs
                targets.append(LightTarget(eid, hs, max(2, int(round(100 * scale))), 0.0, True))
            elif n == 1:
                hs = white_hs if cyc % 2 == 1 else blue_hs
                targets.append(LightTarget(eid, hs, max(2, int(round(100 * scale))), 0.0, True))
            else:
                if i == white_pos:
                    targets.append(LightTarget(eid, white_hs, max(2, int(round(100 * scale))), 0.0, True))
                elif i == (white_pos - 1) % n:
                    targets.append(LightTarget(eid, blue_hs, max(2, int(round(100 * scale))), 0.1, True))
                else:
                    targets.append(LightTarget(eid, blue_hs, max(2, int(round(10 * scale))), 0.1, True))
        cadence = max(min_bulb_interval, min(0.45, step_sec / 2.0))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "halloween_haunt":
        # Spooky Pumpkin Orange + Haunted Purple dimmer swells shattered by 0ms Toxic Lime / Ghost White jump-scares!
        step_sec = max(0.55, min(1.3, 0.90 / speed))
        h_step = int(elapsed_sec / step_sec) if elapsed_sec > 0.0 else step_idx
        cyc = h_step % 6
        pumpkin_hs = (22.0, 100.0) if palette_name == "ai_auto" else colors[0]
        purple_hs = (278.0, 100.0) if palette_name == "ai_auto" else colors[min(1, len(colors) - 1)]
        toxic_hs = (115.0, 100.0)
        ghost_hs = (205.0, 6.0)
        for i, eid in enumerate(entity_ids):
            if cyc == 4:
                targets.append(LightTarget(eid, purple_hs, 2, 0.2, True))
            elif cyc == 5:
                hs = ghost_hs if (i == (h_step // 6) % max(1, n)) else toxic_hs
                targets.append(LightTarget(eid, hs, max(2, int(round(100 * scale))), 0.0, True))
            else:
                is_pumpkin = ((i + cyc) % 2 == 0)
                hs = pumpkin_hs if is_pumpkin else purple_hs
                lvl = 88 if is_pumpkin else 5
                targets.append(LightTarget(eid, hs, max(2, int(round(lvl * scale))), 0.3, False))
        cadence = max(min_bulb_interval, min(0.45, step_sec / 2.0))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "hypnotic_abyss":
        # Seat-gluing deep hypnosis: slow 100% <-> 2% rolling wave in Abyss Indigo vs Molten Gold / Royal Violet!
        cadence = max(min_bulb_interval, min(0.60, 0.48 / speed))
        trans = round(max(0.4, min(0.9, 0.65 / speed)), 1)
        crest_hs = (36.0, 100.0) if palette_name == "ai_auto" else colors[0]
        alt_crest_hs = (288.0, 100.0) if palette_name == "ai_auto" else colors[min(1, len(colors) - 1)]
        abyss_hs = (256.0, 100.0) if palette_name == "ai_auto" else colors[min(2, len(colors) - 1)]
        slow_phase = elapsed_sec * 0.55 * speed
        use_alt = int(elapsed_sec / max(4.0, 12.0 / speed)) % 2 == 1
        active_crest = alt_crest_hs if use_alt else crest_hs
        for i, node in enumerate(nodes):
            wave_pos = slow_phase - (i / float(max(1, n))) * math.tau
            env = (0.5 + 0.5 * math.cos(wave_pos)) ** 2.1
            hs = active_crest if env >= 0.45 else abyss_hs
            lvl = 2 + 98 * env
            targets.append(LightTarget(node.entity_id, hs, max(2, min(100, int(round(lvl * scale)))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "aurora_breath":
        # Deep 0.1 Hz cardiac coherence (4s inhale 2%->100%, 0.5s luminous hold, 5s exhale, 0.5s twilight rest)
        # flowing smoothly through Emerald Aurora -> Glacial Cyan -> Royal Violet.
        period = 10.0 / speed
        cadence = max(min_bulb_interval, min(0.65, 0.45 / speed))
        trans = round(max(0.4, min(0.8, 0.55 / speed)), 1)
        for i, node in enumerate(nodes):
            u = ((elapsed_sec - i * 0.35) % period) / period
            if u < 0.40:
                breath = 0.5 - 0.5 * math.cos((u / 0.40) * math.pi)
                hue = 152.0 + 40.0 * breath
            elif u < 0.45:
                breath = 1.0
                hue = 192.0
            elif u < 0.95:
                exh = (u - 0.45) / 0.50
                breath = 0.5 + 0.5 * math.cos(exh * math.pi)
                hue = 192.0 + 82.0 * exh
            else:
                breath = 0.0
                hue = 274.0
            if palette_name != "ai_auto":
                c_mix = interpolate_oklch(oklch_palette[0], oklch_palette[min(1, len(oklch_palette) - 1)], breath)
                hue = c_mix[2]
            hs = _max_chroma_hs(0.46 + 0.28 * breath, hue % 360.0, 0.37)
            lvl = 2 + 98 * (breath ** 1.35)
            targets.append(LightTarget(node.entity_id, hs, max(2, min(100, int(round(lvl * scale)))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "wave_cascade":
        # Sequential Domino Wave: blazing 100% 0ms crest races strictly #1 -> #2 -> ... -> #N (or G1 -> G2...),
        # 1 locked color per full sweep (no random jitter), 22% trailing glow, 2% deep complementary trough!
        beat_sec = 60.0 / max(40.0, min(230.0, bpm))
        step_period = max(0.24, min(0.65, (beat_sec * 0.75) / speed))
        wave_step = int(elapsed_sec / step_period) if elapsed_sec > 0.0 else step_idx
        if n == 1:
            flash_on = (wave_step % 2 == 0) or beat_hit
            pal_idx = (wave_step // 4) % len(oklch_palette)
            crest_h = oklch_palette[pal_idx][2]
            trough_h = (crest_h + 180.0) % 360.0
            hs = _max_chroma_hs(0.74 if flash_on else 0.45, crest_h if flash_on else trough_h, 0.37)
            b = int(round(100 * scale)) if flash_on else 2
            targets.append(LightTarget(entity_ids[0], hs, max(1, b), 0.0, True))
        else:
            head = wave_step % n
            sweep_cycle = wave_step // n
            crest_h = oklch_palette[sweep_cycle % len(oklch_palette)][2]
            trough_h = oklch_palette[(sweep_cycle + 2) % len(oklch_palette)][2]
            if abs((crest_h - trough_h + 180.0) % 360.0 - 180.0) < 70.0:
                trough_h = (crest_h + 180.0) % 360.0
            crest_hs = _max_chroma_hs(0.74, crest_h, 0.37)
            tail_hs = _max_chroma_hs(0.62, (crest_h + 25.0) % 360.0, 0.36)
            dark_hs = _max_chroma_hs(0.46, trough_h, 0.32)
            tail = (head - 1) % n
            for i, eid in enumerate(entity_ids):
                if i == head:
                    targets.append(LightTarget(eid, crest_hs, max(1, int(round(100 * scale))), 0.0, True))
                elif n >= 3 and i == tail:
                    targets.append(LightTarget(eid, tail_hs, max(2, int(round(22 * scale))), 0.1, True))
                else:
                    targets.append(LightTarget(eid, dark_hs, 2, 0.0, True))
        cadence = max(0.12, min(0.35, step_period))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "contrast_surge":
        # Maximum-bite 180-deg opponent hue + 100% <-> 2% dimmer inversion designed for 1-packet-per-flash punch:
        # Dark bank pre-stages its complementary color while at 2% so the next beat explodes in 1 single level cmd!
        beat_sec = 60.0 / max(40.0, min(230.0, bpm))
        slot = (beat_in_bar + (step_idx // 2)) if live_audio else step_idx
        phrase = (slot // 4) % len(oklch_palette)
        hue_a = oklch_palette[phrase][2]
        hue_b = (hue_a + 180.0) % 360.0
        white_boom = downbeat_hit or (slot % 8 == 0)
        parity = slot % 2
        if n == 1:
            hot = parity == 0 or beat_hit
            hs = (210.0, 6.0) if (hot and white_boom and palette_name == "ai_auto") else _max_chroma_hs(
                0.74 if hot else 0.48, hue_a if (slot // 2) % 2 == 0 else hue_b, 0.37
            )
            targets.append(LightTarget(entity_ids[0], hs, max(1, int(round(100 * scale))) if hot else 2, 0.0, True))
        else:
            for i, eid in enumerate(entity_ids):
                bank = i % 2
                hot = (bank == parity) or (white_boom and downbeat_hit)
                if hot and white_boom and palette_name == "ai_auto" and bank == parity:
                    hs = (210.0, 6.0)
                else:
                    hs = _max_chroma_hs(0.74 if hot else 0.48, hue_a if bank == 0 else hue_b, 0.37)
                b = int(round(100 * scale)) if hot else 2
                targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        cadence = max(min_bulb_interval, min(0.26, (beat_sec / 2.0) / speed))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "chromatic_mirage":
        # Hering Opponent-Process Isoluminant Afterimage Surge: constant lightness, 0ms 180 deg opponent flips.
        base_rot = (dom_chroma * 15.0 + bar_phase * 45.0) % 360.0
        flip_parity = (beat_in_bar + (1 if beat_hit else 0)) % 2
        trans = 0.0
        for i, node in enumerate(nodes):
            pal_idx = (beat_in_bar // 2 + i) % len(oklch_palette) if palette_name != "ai_auto" else 0
            h_a = (oklch_palette[pal_idx][2] + base_rot) % 360.0
            h_b = (h_a + 180.0) % 360.0
            group = (i + flip_parity) % 2
            hs = _max_chroma_hs(0.68, h_a if group == 0 else h_b, 0.37)
            b = max(70, min(95, int(round((78.0 + 16.0 * max(energy, onset)) * scale))))
            targets.append(LightTarget(node.entity_id, hs, b, trans, True))
        interval = max(min_bulb_interval, min(0.32, 0.22 / speed))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "chromostereopsis":
        # Brewster/Einthoven Optical 3D Depth: true OKLCH crimson (~29 deg, L=0.63 -> HSV ~0 deg)
        # vs deep spectral cobalt (~265 deg, L=0.46 -> HSV ~239 deg).
        plane_vals = [node.x + node.y for node in nodes]
        has_2d_span = (max(plane_vals) - min(plane_vals)) >= 0.15
        invert_planes = (beat_in_bar % 2 == 1) or sec_chg > 0.35
        is_swap = beat_hit or downbeat_hit or sec_chg > 0.35
        trans = 0.1 if is_swap else 0.35
        use_spectral = palette_name in ("ai_auto", "optical_opponent", "cyberpunk", "club_neon")
        red_h = (27.0 + bass * 4.0) % 360.0 if use_spectral else oklch_palette[0][2]
        blue_h = (266.0 - high * 4.0) % 360.0 if use_spectral else ((red_h + 180.0) % 360.0)
        for i, node in enumerate(nodes):
            in_front = (node.x + node.y >= 1.0) if has_2d_span else (i % 2 == 0)
            if invert_planes:
                in_front = not in_front
            if in_front:
                hs = _max_chroma_hs(0.63, red_h, 0.37)
                b = int(round(98 * scale))
            else:
                hs = _max_chroma_hs(0.46, blue_h, 0.37)
                b = int(round((22 + 20 * high) * scale))
            targets.append(LightTarget(node.entity_id, hs, max(8, b), trans, True))
        interval = max(min_bulb_interval, 0.22 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "prism_vortex":
        # Polar Phi-Phenomenon Rotational Vortex with bar-reversal and counter-rotating luminance crest.
        xs_u = {round(node.x, 2) for node in nodes}
        ys_u = {round(node.y, 2) for node in nodes}
        collinear = len(xs_u) <= 1 or len(ys_u) <= 1
        bar_dir = 1.0 if ((step_idx // 8) + (1 if downbeat_hit else 0)) % 2 == 0 else -1.0
        beat_jump = beat_in_bar * 60.0 + (45.0 if beat_hit else 0.0)
        crest_angle = (-bar_dir * bar_phase * math.tau + elapsed_sec * 1.5 * speed) % math.tau
        for i, node in enumerate(nodes):
            theta = (
                (i / float(max(1, n))) * math.tau
                if collinear
                else (math.atan2(node.y - 0.5, node.x - 0.5) % math.tau)
            )
            h_deg = (math.degrees(theta) + bar_dir * bar_phase * 360.0 + beat_jump) % 360.0
            hs = _max_chroma_hs(0.70, h_deg, 0.37)
            ang_dist = abs(((theta - crest_angle + math.pi) % math.tau) - math.pi)
            phi_env = math.exp(-0.5 * (ang_dist / 0.85) ** 2)
            bulb_beat = beat_hit or _bulb_anticipated(node.entity_id)
            env = max(phi_env, 0.95 if (bulb_beat and phi_env > 0.35) else phi_env)
            b = int(round((12 + 88 * min(1.0, env)) * scale))
            targets.append(LightTarget(node.entity_id, hs, max(8, b), 0.15 if bulb_beat else 0.25, True))
        interval = max(min_bulb_interval, 0.16 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "purkinje_hypnosis":
        # Mesopic Rod-Cone Purkinje Shift: dim cyan-emerald rods erupt into photopic crimson/magenta cones on kicks.
        kick_drive = min(1.0, max(bass * 1.15, onset * 1.1, 1.0 if beat_hit else 0.0))
        for i, node in enumerate(nodes):
            breath = 0.5 + 0.5 * math.sin(bar_phase * math.tau + i * math.pi)
            local_drive = min(1.0, max(0.0, kick_drive * 0.78 + breath * 0.32 - (0.35 if (not beat_hit and i % 2 == 1) else 0.0)))
            if local_drive >= 0.52:
                # Photopic cone peak (magenta / vermilion / molten amber)
                h_photopic = (330.0 + ((dom_chroma * 11.0 + i * 18.0) % 68.0)) % 360.0
                hs = _max_chroma_hs(0.66, h_photopic, 0.37)
                b = int(round((68 + 32 * local_drive) * scale))
                trans = 0.0 if beat_hit else 0.2
            else:
                # Mesopic rod peak (cyan-emerald / deep sapphire)
                h_mesopic = (176.0 + (i % 3) * 26.0) % 360.0
                hs = _max_chroma_hs(0.58, h_mesopic, 0.32)
                b = int(round((6 + 14 * breath) * scale))
                trans = 0.35
            targets.append(LightTarget(node.entity_id, hs, max(4, b), trans, True))
        interval = max(min_bulb_interval, 0.20 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "cymatic_chladni":
        # Real 2D Chladni Acoustic Standing-Wave Eigenmodes with eerie dark nodal lines & opponent antinodes.
        eigenmodes = ((1, 2), (2, 3), (1, 3), (2, 4), (3, 4), (1, 4), (2, 5), (3, 5))
        mode_idx = (dom_chroma + (beat_in_bar // 2) + int(centroid * 4.0)) % len(eigenmodes)
        m_mode, n_mode = eigenmodes[mode_idx]
        xs_span = max(nd.x for nd in nodes) - min(nd.x for nd in nodes)
        ys_span = max(nd.y for nd in nodes) - min(nd.y for nd in nodes)
        is_1d = xs_span < 0.05 or ys_span < 0.05
        polarity = 1.0 if math.cos(beat_phase * math.pi) >= 0.0 else -1.0
        if beat_hit:
            polarity = 1.0 if (beat_in_bar % 2 == 0) else -1.0
        pos_hue = (oklch_palette[0][2] + dom_chroma * 12.0) % 360.0
        neg_hue = (pos_hue + 180.0) % 360.0
        trans = 0.1 if (beat_hit or harm_chg > 0.28) else 0.3
        for i, node in enumerate(nodes):
            if is_1d:
                u = 0.12 + 0.76 * ((i * PHI) % 1.0)
                v = 0.12 + 0.76 * (((i + 0.5) / float(max(1, n))) % 1.0)
            else:
                u = 0.10 + 0.80 * node.x
                v = 0.10 + 0.80 * node.y
            z_raw = (
                math.cos(m_mode * math.pi * u) * math.cos(n_mode * math.pi * v)
                - math.cos(n_mode * math.pi * u) * math.cos(m_mode * math.pi * v)
            )
            z = z_raw * polarity
            if abs(z) < 0.22:
                hs = _max_chroma_hs(0.42, (242.0 + mid * 16.0) % 360.0, 0.30)
                b = int(round((8 + 12 * mid) * scale))
            elif z >= 0.0:
                hs = _max_chroma_hs(0.69, pos_hue, 0.37)
                b = int(round((55 + 45 * min(1.0, max(abs(z), bass))) * scale))
            else:
                hs = _max_chroma_hs(0.71, neg_hue, 0.37)
                b = int(round((55 + 45 * min(1.0, max(abs(z), high))) * scale))
            targets.append(LightTarget(node.entity_id, hs, max(5, b), trans, True))
        interval = max(min_bulb_interval, 0.18 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "hypnagogic_ganzfeld":
        # Klüver Log-Polar Vortex: vivid full-chroma spiral rotation across all room bulbs + deep 8%..98% wave.
        hyp_hs = PALETTE_PRESETS["hypnagogic_aura"] if palette_name == "ai_auto" else colors
        cadence = max(min_bulb_interval, 0.28 / speed)
        trans = round(max(0.25, min(0.5, 0.32 / speed)), 1)
        rot = elapsed_sec * 1.95 * speed
        for i, node in enumerate(nodes):
            dx = node.x - 0.5
            dy = node.y - 0.5
            bulb_theta = (i / float(max(1, n))) * math.tau
            if abs(dx) + abs(dy) <= 1e-4:
                r = ((i + 1) / float(n + 1)) * 0.5
                theta = bulb_theta
            else:
                r = math.hypot(dx, dy)
                theta = 0.5 * (math.atan2(dy, dx) % math.tau) + 0.5 * bulb_theta
            spiral = math.log(r + 0.18) * 1.35 + theta - rot
            focus = (0.5 + 0.5 * math.cos(spiral)) ** 1.6
            pal_pos = ((spiral / math.tau) % 1.0) * len(hyp_hs)
            idx_a = int(math.floor(pal_pos)) % len(hyp_hs)
            idx_b = (idx_a + 1) % len(hyp_hs)
            frac = pal_pos % 1.0
            h1, s1 = hyp_hs[idx_a]
            h2, s2 = hyp_hs[idx_b]
            dh = ((h2 - h1 + 180.0) % 360.0) - 180.0
            hue = round((h1 + frac * dh) % 360.0, 1)
            sat_raw = s1 + frac * (s2 - s1)
            sat = round(max(85.0 if palette_name == "ai_auto" else 0.0, min(100.0, sat_raw)), 1)
            level = 8 + 90 * focus
            targets.append(LightTarget(node.entity_id, (hue, sat), max(2, min(100, round(level * scale))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "pendulum_trance":
        # James Braid / Ericksonian Oculomotor Smooth-Pursuit Pendulum: incandescent Gold 100% over 3% Midnight Cobalt!
        swing = 0.5 + 0.5 * math.sin(elapsed_sec * 1.15 * speed)
        cadence = max(min_bulb_interval, 0.34 / speed)
        trans = round(max(0.3, min(0.6, 0.45 / speed)), 1)
        is_extremum = abs(swing - 0.5) > 0.38
        focal_h = (28.0 if is_extremum else 38.0) if palette_name == "ai_auto" else oklch_palette[0][2]
        bg_h = 238.0 if palette_name == "ai_auto" else oklch_palette[min(1, len(oklch_palette) - 1)][2]
        for i, node in enumerate(nodes):
            if n == 1:
                beam = swing
            else:
                pos = i / float(n - 1)
                beam = math.exp(-0.5 * ((pos - swing) / 0.24) ** 2)
            hs = _max_chroma_hs(0.74, focal_h, 0.37) if beam >= 0.40 else _max_chroma_hs(0.45, bg_h, 0.36)
            level = 3 + 97 * beam
            targets.append(LightTarget(node.entity_id, hs, max(2, min(100, round(level * scale))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "respiratory_pacer":
        # Lehrer & Gevirtz 0.1 Hz Cardiac Coherence / Schultz Autogenic Breathing (4s in, 0.5s hold, 5s out, 0.5s rest).
        period = 10.0 / speed
        cadence = max(min_bulb_interval, 0.35 / speed)
        trans = round(max(0.3, min(0.6, 0.45 / speed)), 1)
        for i, node in enumerate(nodes):
            u = ((elapsed_sec - i * 0.18) % period) / period
            if u < 0.40:
                breath = 0.5 - 0.5 * math.cos((u / 0.40) * math.pi)
                hue = 230.0 - 45.0 * breath if u < 0.20 else 185.0 - 151.0 * ((u - 0.20) / 0.20)
            elif u < 0.45:
                breath = 1.0
                hue = 34.0
            elif u < 0.95:
                exh = (u - 0.45) / 0.50
                breath = 0.5 + 0.5 * math.cos(exh * math.pi)
                hue = (342.0 - 112.0 * exh) % 360.0
            else:
                breath = 0.0
                hue = 230.0
            if palette_name != "ai_auto":
                c_mix = interpolate_oklch(oklch_palette[0], oklch_palette[min(1, len(oklch_palette) - 1)], breath)
                hue = c_mix[2]
            hs = _max_chroma_hs(0.45 + 0.27 * breath, hue % 360.0, 0.36)
            level = 6 + 90 * breath
            targets.append(LightTarget(node.entity_id, hs, max(2, min(100, round(level * scale))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "theta_ganzfeld":
        # Walter & Walter Theta Photic Entrainment + Dual-Frequency Interference Beat + Hering Opponent-Process.
        cadence = max(min_bulb_interval, 0.20 / speed)
        trans = round(max(0.2, min(0.35, 0.25 / speed)), 1)
        base_h = (248.0 + elapsed_sec * 10.0 * speed) % 360.0 if palette_name == "ai_auto" else oklch_palette[0][2]
        opp_h = (base_h + 180.0) % 360.0 if palette_name == "ai_auto" else oklch_palette[min(1, len(oklch_palette) - 1)][2]
        for i, node in enumerate(nodes):
            f_bulb = (1.25 if i % 2 == 0 else 1.42) * speed
            wave = 0.5 + 0.5 * math.sin(elapsed_sec * f_bulb * math.tau + i * 0.4)
            hue = base_h if i % 2 == 0 else opp_h
            hs = _max_chroma_hs(0.68, hue, 0.37)
            level = 10 + 86 * (wave ** 1.3)
            targets.append(LightTarget(node.entity_id, hs, max(3, min(100, round(level * scale))), trans, False))
        return (targets, cadence, round(1.0 / cadence, 1))

    if effect == "police_laser":
        # Classic double-tap club/police strobe: crisp 0ms crimson/electric-blue bursts separated by 1% dark gaps.
        pat = step_idx % 8
        red_hs = (0.0, 100.0)
        blue_hs = (235.0, 100.0)
        for i, eid in enumerate(entity_ids):
            is_red_side = (i % 2 == 0) if n > 1 else (pat < 4)
            active_side = pat in (0, 2) if is_red_side else pat in (4, 6)
            hs = red_hs if is_red_side else blue_hs
            b = int(round(100 * scale)) if active_side else 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(0.06, min(0.18, min_bulb_interval / speed))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "lightning_storm":
        # Midnight storm baseline (4%) ripped by unpredictable 0ms lightning bolts (100%) and violet thunder glow.
        slot = int(elapsed_sec * 4.5 * speed)
        h_val = (slot * 2654435761) & 0xFFFFFFFF
        prev_h = ((max(0, slot - 1)) * 2654435761) & 0xFFFFFFFF
        is_bolt = (h_val % 100) < 34
        sheet_bolt = ((h_val >> 8) % 3) == 0
        strike_bulb = h_val % max(1, n)
        is_afterglow = (not is_bolt) and ((prev_h % 100) < 34)
        for i, eid in enumerate(entity_ids):
            if is_bolt and (sheet_bolt or i == strike_bulb):
                hs = (212.0, 6.0)
                b = int(round(100 * scale))
                tr = 0.0
            elif is_afterglow:
                hs = (262.0, 92.0)
                b = int(round(26 * scale))
                tr = 0.2
            else:
                hs = (232.0, 95.0)
                b = 4
                tr = 0.1
            targets.append(LightTarget(eid, hs, max(1, b), tr, True))
        interval = max(0.08, min(0.20, min_bulb_interval / speed))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "spatial_strobe":
        # Kinetic 0ms Phi-phenomenon jumper: dark bulbs hold constant hue so Delta Splitting skips them.
        if n == 1:
            flash_on = beat_hit or (step_idx % 2 == 0)
            bar_c = oklch_palette[(beat_in_bar + (step_idx // 4)) % len(oklch_palette)]
            hs = _max_chroma_hs(0.74, bar_c[2], 0.37)
            targets.append(LightTarget(entity_ids[0], hs, max(1, int(round(100 * scale))) if flash_on else 1, 0.0, True))
            interval = max(0.08, min(0.20, min_bulb_interval / speed))
            return (targets, interval, round(1.0 / interval, 1))
        anchor = (beat_in_bar + (step_idx // 2)) % n if live_audio else (step_idx % n)
        active_pair = (anchor, (anchor + max(1, n // 2)) % n)
        bar_c = oklch_palette[(beat_in_bar + (step_idx // 8)) % len(oklch_palette)]
        dark_hs = _max_chroma_hs(0.55, oklch_palette[0][2], 0.30)
        for i, eid in enumerate(entity_ids):
            if i == active_pair[0]:
                hs = _max_chroma_hs(0.74, bar_c[2], 0.37)
                b = int(round(100 * scale))
            elif n >= 3 and i == active_pair[1]:
                hs = _max_chroma_hs(0.72, (bar_c[2] + 180.0) % 360.0, 0.37)
                b = int(round(98 * scale))
            else:
                hs = dark_hs
                b = 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        sub_step = max(0.05, min(0.14 if n >= 6 else 0.10, (min_bulb_interval * 1.1) / max(1.0, n / 2.0) / speed))
        return (targets, sub_step, round(1.0 / sub_step, 1))

    if effect == "hyper_strobe":
        # Punchy 0ms strobe without turn_off: interleaved 2-bank multiplier (n >= 3) + dark-phase color pre-staging.
        beat_window = (0.0 < beat_phase < 0.25) and (bass >= 0.45 or energy >= 0.55)
        locked_strobe = ((210.0, 5.0), (328.0, 100.0), (188.0, 100.0))
        phrase_idx = (step_idx // 8) % 3
        next_phrase_idx = ((step_idx + 1) // 8) % 3
        active_bank = step_idx % 2
        for i, eid in enumerate(entity_ids):
            bulb_beat = beat_hit or _bulb_anticipated(eid)
            if n >= 3 and not downbeat_hit:
                bank_active = (i % 2) == active_bank
                flash_on = bulb_beat or (bank_active and (beat_window if live_audio else True))
            else:
                flash_on = bulb_beat or (beat_window if live_audio else (step_idx % 2 == 0))
            # Pre-stage next phrase color ONLY while dark (1%) so 1% -> 100% is a single LevelControl command.
            c_idx = phrase_idx if flash_on else next_phrase_idx
            hs = locked_strobe[c_idx] if palette_name == "ai_auto" else colors[c_idx % len(colors)]
            b = int(round(100 * scale)) if flash_on else 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(0.08, min(0.26, min_bulb_interval / speed))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "bass_reactor":
        # Visceral low-end slam (5% -> 100% on kick), harmonic mid sweep, and crisp high-hat sparkles.
        for i, eid in enumerate(entity_ids):
            role = plan.roles.get(eid, "bass_punch")
            bulb_beat = beat_hit or _bulb_anticipated(eid)
            if role in ("lead_strobe", "bass_punch"):
                hue = (oklch_palette[beat_in_bar % len(oklch_palette)][2] + (180.0 if downbeat_hit else 0.0)) % 360.0
                hs = _max_chroma_hs(0.68, hue, 0.37)
                drive = max(bass * 1.25, onset * 1.15, 1.0 if bulb_beat else 0.0)
                b = int(round((5 + 95 * min(1.0, drive)) * scale))
                trans = 0.0
            elif role == "sparkle_high":
                spark = high > 0.42 or onset > 0.45 or bulb_beat
                hs = _max_chroma_hs(0.76, (188.0 + high * 75.0) % 360.0, 0.36)
                b = int(round((100 if spark else 6) * scale))
                trans = 0.0
            else:
                hue = (dom_chroma * 30.0 + mid * 95.0 + i * 35.0) % 360.0
                hs = _max_chroma_hs(0.68, hue, 0.35)
                b = int(round((18 + 80 * min(1.0, max(bass * 0.45, mid * 1.1))) * scale))
                trans = 0.15 if bulb_beat else 0.25
            targets.append(LightTarget(eid, hs, max(3, b), trans, True))
        interval = max(min_bulb_interval, 0.18 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect in ("color_chase", "color_waves", "spatial_chase"):
        # True Beta-motion traveling luminance crest + full OKLCH rainbow sweep.
        trans = max(0.25, min(1.1, (40.0 / max(60.0, bpm)) / speed))
        for i, node in enumerate(nodes):
            pos = (node.x * 0.7 + node.y * 0.3 + bar_phase + (0.15 if beat_hit else 0.0)) % 1.0
            idx_a = int(math.floor(pos * len(oklch_palette))) % len(oklch_palette)
            idx_b = (idx_a + 1) % len(oklch_palette)
            col = interpolate_oklch(oklch_palette[idx_a], oklch_palette[idx_b], (pos * len(oklch_palette)) % 1.0)
            crest = 0.5 + 0.5 * math.sin((pos * math.tau) - beat_phase * math.tau * 0.25)
            hs = _max_chroma_hs(0.70, col[2], 0.37)
            b = perceptual_brightness_pct((0.14 + 0.86 * (crest ** 1.3)) * scale, min_pct=12, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.20, trans * 0.75), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect in ("aurora_borealis", "aurora", "ambient_flow", "chill"):
        aurora_cols = (
            [hs_to_oklch(h, s, v=0.88) for h, s in PALETTE_PRESETS["aurora"]]
            if palette_name == "ai_auto" and effect in ("aurora_borealis", "aurora")
            else oklch_palette
        )
        trans = max(0.6, min(2.4, (1.2 if effect == "aurora_borealis" else 1.8) / speed))
        for i, node in enumerate(nodes):
            wave = 0.5 + 0.5 * math.sin((bar_phase * math.tau) + node.x * 2.4 + i * PHI)
            c1 = aurora_cols[i % len(aurora_cols)]
            c2 = aurora_cols[(i + 1) % len(aurora_cols)]
            l_val, c_val, h_val = interpolate_oklch(c1, c2, wave)
            hs = oklch_to_hs(l_val, max(c_val, 0.22), h_val)
            b_norm = (0.28 + 0.48 * energy + 0.24 * wave) * scale
            b = perceptual_brightness_pct(b_norm, min_pct=8, max_pct=96)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.45, trans * 0.72), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect == "harmonic_flow":
        # Scriabin/Newton synesthetic pitch-class wheel with dramatic chord-change luminance surges.
        chroma_hue = ((dom_chroma * 30.0) if live_audio and audio is not None else (bar_phase * 360.0)) % 360.0
        trans = 0.15 if harm_chg > 0.32 or beat_hit else max(0.35, min(1.3, 0.85 / speed))
        for i, node in enumerate(nodes):
            target_h = (chroma_hue + node.x * 55.0 + node.y * 35.0 + (180.0 if harm_chg > 0.40 and i % 2 == 1 else 0.0)) % 360.0
            hs = _max_chroma_hs(0.70, target_h, 0.37)
            swell = 0.5 + 0.5 * math.sin(beat_phase * math.tau + i * 0.9)
            b = perceptual_brightness_pct((0.18 + 0.52 * energy + 0.30 * max(swell, harm_chg)) * scale, min_pct=12, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.22, trans * 0.7), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect in ("jazz_lounge", "classical"):
        trans = 1.4 if effect == "jazz_lounge" else 1.9
        loud = audio.loudness if live_audio and audio is not None else 0.55
        base_cols = [(0.66, 0.22, 34.0), (0.62, 0.24, 248.0), (0.68, 0.22, 22.0), (0.60, 0.24, 290.0)]
        for i, node in enumerate(nodes):
            c1 = base_cols[i % len(base_cols)]
            c2 = base_cols[(i + 1) % len(base_cols)]
            u = 0.5 + 0.5 * math.sin(bar_phase * math.tau + node.x * 1.7 + centroid * 2.4)
            hs = oklch_to_hs(*interpolate_oklch(c1, c2, u))
            b = perceptual_brightness_pct((0.20 + 0.65 * loud + 0.15 * harm_chg) * scale, min_pct=8, max_pct=94)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans / speed, 1), False))
        sleep_s = round(max(0.5, (trans / speed) * 0.72), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect == "immersive_room":
        # Concentric beat shockwaves expanding radially outward from room center (0.5, 0.5).
        shock = beat_phase
        trans = 0.15 if beat_hit else 0.35
        for i, node in enumerate(nodes):
            radial = math.hypot(node.x - 0.5, node.y - 0.5) * 1.414
            ring_wave = 0.5 + 0.5 * math.cos((radial - shock) * math.tau)
            hue = (oklch_palette[beat_in_bar % len(oklch_palette)][2] + radial * 150.0 + bar_phase * 90.0) % 360.0
            hs = _max_chroma_hs(0.70, hue, 0.37)
            b = perceptual_brightness_pct((0.18 + 0.82 * max(ring_wave, 0.9 if beat_hit else 0.0) * (0.55 + 0.45 * energy)) * scale, min_pct=12, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, trans, True if beat_hit else False))
        sleep_s = round(max(0.18, 0.28 / speed), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect == "cyberpunk_overdrive":
        # Crisp 3-step Blade Runner loop: Neon Magenta -> Laser Cyan -> Ultraviolet with 100% <-> 3% dimmer cuts.
        cyber = ((328.0, 100.0), (185.0, 100.0), (272.0, 100.0)) if palette_name == "ai_auto" else colors[:3]
        step_sec = max(0.45, min(1.1, 0.75 / speed))
        c_slot = int(elapsed_sec / step_sec) if elapsed_sec > 0.0 else step_idx
        for i, node in enumerate(nodes):
            hs = cyber[(i + c_slot) % len(cyber)]
            hot = ((i + c_slot) % 2 == 0) or beat_hit or n == 1
            b = int(round((100 if hot else 3) * scale))
            targets.append(LightTarget(node.entity_id, hs, max(1, b), 0.0 if hot else 0.1, True))
        interval = max(min_bulb_interval, min(0.40, step_sec / 2.0))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "electronic":
        # Four-on-the-floor sidechain pump: sharp beat attack + elastic swell + acid chord snaps per beat.
        sidechain = (1.0 - beat_phase) ** 2.4 if live_audio else (1.0 if step_idx % 2 == 0 else 0.12)
        acid_palette = (318.0, 185.0, 92.0, 265.0)
        for i, eid in enumerate(entity_ids):
            h_src = acid_palette[(beat_in_bar + i) % 4] if palette_name == "ai_auto" else colors[(beat_in_bar + i) % len(colors)][0]
            hs = _max_chroma_hs(0.72, h_src, 0.37)
            b_lvl = 2 + 98 * min(1.0, max(sidechain, 1.0 if beat_hit else 0.0))
            targets.append(LightTarget(eid, hs, max(2, int(round(b_lvl * scale))), 0.0 if beat_hit else 0.1, True))
        interval = max(min_bulb_interval, 0.18 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "inferno_ember":
        # Deep ember charcoal (2%) exploding into bass-fanned incandescent white-gold (100%) on kicks.
        for i, eid in enumerate(entity_ids):
            t_p = elapsed_sec * 3.1 * speed + i * PHI * 2.0
            flicker = 0.35 + 0.40 * math.sin(t_p) + 0.25 * math.cos(t_p * 2.3 + i)
            burst = max(flicker, min(1.0, bass * 1.25), 1.0 if beat_hit else 0.0)
            hue = 4.0 + 40.0 * max(0.0, min(1.0, burst))
            sat = max(58.0, 100.0 - 38.0 * max(0.0, burst - 0.72) / 0.28)
            b = int(round((2 + 98 * max(0.0, min(1.0, burst))) * scale))
            targets.append(LightTarget(eid, (round(hue, 1), round(sat, 1)), max(2, b), 0.0 if beat_hit else 0.18, True))
        interval = max(min_bulb_interval, 0.20 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect in ("cinema_ambient", "cinematic_ambient"):
        for i, eid in enumerate(entity_ids):
            hs = (228.0, 84.0) if (i % 2 == 0) else (28.0, 78.0)
            b = 12 if (i % 2 == 0) else 18
            targets.append(LightTarget(eid, hs, b, 3.0, False))
        return (targets, 4.0, 0.25)

    if effect == "custom_choreography":
        trans = max(0.25, min(1.2, 0.65 / speed))
        for i, node in enumerate(nodes):
            u = ((i / float(max(1, n))) + bar_phase) % 1.0
            idx = int(u * len(oklch_palette)) % len(oklch_palette)
            nxt = (idx + 1) % len(oklch_palette)
            col = interpolate_oklch(oklch_palette[idx], oklch_palette[nxt], (u * len(oklch_palette)) % 1.0)
            hs = _max_chroma_hs(0.70, col[2], 0.37)
            b = perceptual_brightness_pct((0.22 + 0.78 * max(1.0 - beat_phase, onset)) * scale, min_pct=10, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.22, trans * 0.72), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    # concert_drop: musical bar tension ramp (6% -> 98%) -> beat 3 dark 1% blackout dip -> downbeat supernova burst!
    beat_16 = ((beat_in_bar + (step_idx // 4) * 4) % 16) if live_audio else (step_idx % 16)
    drop_dip = (live_audio and beat_in_bar == 3 and beat_phase > 0.55) or (beat_16 == 15)
    drop_hit = downbeat_hit or (beat_16 in (0, 1))
    if drop_dip:
        for eid in entity_ids:
            targets.append(LightTarget(eid, _max_chroma_hs(0.45, oklch_palette[0][2], 0.35), 1, 0.0, True))
        interval = max(min_bulb_interval, 0.22 / speed)
        return (targets, interval, round(1.0 / interval, 1))
    if drop_hit:
        for i, eid in enumerate(entity_ids):
            hs = _max_chroma_hs(0.74, (oklch_palette[i % len(oklch_palette)][2] + i * 35.0) % 360.0, 0.37)
            b = int(round((100 if (beat_in_bar + i) % 2 == 0 or downbeat_hit else 4) * scale))
            targets.append(LightTarget(eid, hs, max(2, b), 0.0, True))
        interval = max(min_bulb_interval, 0.18 / speed)
        return (targets, interval, round(1.0 / interval, 1))
    ramp = 6 + int(92 * ((beat_in_bar + beat_phase) / 3.0))
    for i, eid in enumerate(entity_ids):
        hs = _max_chroma_hs(0.68, (oklch_palette[(i + beat_in_bar) % len(oklch_palette)][2] + energy * 25.0) % 360.0, 0.36)
        targets.append(LightTarget(eid, hs, max(2, min(98, int(round(ramp * scale)))), 0.15, True))
    interval = max(min_bulb_interval, 0.22 / speed)
    return (targets, interval, round(1.0 / interval, 1))
