"""LumenRender: perceptual OKLab/OKLCH color management, VirtualCanvas, and musical-clock choreography."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING

from .const import EFFECTS, PALETTE_PRESETS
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
    zone: str
    role: str


class VirtualCanvas:
    """Normalized 2D spatial layout engine independent of Matter transport."""

    def __init__(
        self,
        entity_ids: list[str],
        roles: dict[str, str] | None = None,
        coords_override: dict[str, tuple[float, float]] | None = None,
    ) -> None:
        self.nodes: list[SpatialLightNode] = []
        zone_buckets: dict[str, list[str]] = {}
        for eid in entity_ids:
            z = room_group_of(eid)
            zone_buckets.setdefault(z, []).append(eid)

        zone_names = list(zone_buckets.keys())
        num_zones = max(1, len(zone_names))
        pos_map: dict[str, tuple[float, float]] = {}
        for z_idx, z in enumerate(zone_names):
            bulbs = zone_buckets[z]
            y_pos = 0.5 if num_zones == 1 else z_idx / float(num_zones - 1)
            for b_idx, eid in enumerate(bulbs):
                x_pos = 0.5 if len(bulbs) == 1 else b_idx / float(len(bulbs) - 1)
                pos_map[eid] = (round(x_pos, 4), round(y_pos, 4))

        for eid in entity_ids:
            x, y = (
                coords_override[eid]
                if coords_override and eid in coords_override
                else pos_map[eid]
            )
            role = roles.get(eid, "color_wave") if roles else "color_wave"
            self.nodes.append(
                SpatialLightNode(
                    entity_id=eid,
                    x=max(0.0, min(1.0, float(x))),
                    y=max(0.0, min(1.0, float(y))),
                    zone=room_group_of(eid),
                    role=role,
                )
            )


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
) -> tuple[list[LightTarget], float, float]:
    """Compute perceptual OKLab/OKLCH light targets synchronized to LumenClock + audio."""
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

    canvas = VirtualCanvas(entity_ids, roles=plan.roles)
    oklch_palette = [hs_to_oklch(h, s, v=0.88) for h, s in colors]

    # Resolve musical clock state
    bpm = (
        audio.bpm
        if live_audio
        else (clock_snap.bpm if clock_snap and clock_snap.is_synced else plan.bpm)
    )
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

    # Confidence-gated calm fallback: never fabricate artificial flashes during silence
    # or uncertain rhythm unless an immediate beat or anticipated beat is present.
    anticipated_any = bool(
        live_audio
        and lead_times
        and audio is not None
        and audio.next_beat_ms > 0.0
        and any(audio.next_beat_ms <= lead_times.get(eid, 0.0) * 1000.0 for eid in entity_ids)
    )
    rhythmic_effects = {
        "spatial_strobe",
        "hyper_strobe",
        "bass_reactor",
        "cyberpunk_overdrive",
        "concert_drop",
        "electronic",
    }
    if live_audio and audio is not None and effect in rhythmic_effects:
        if audio.is_silent or (
            audio.confidence < 0.25
            and not audio.beat
            and audio.onset_strength < 0.35
            and not anticipated_any
        ):
            effect = "ambient_flow"

    targets: list[LightTarget] = []

    if effect == "spatial_strobe":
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
                b = 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        sub_step = max(0.042, min(0.11, (min_bulb_interval * 1.15) / max(1.0, n / 2.0) / speed))
        return (targets, sub_step, round(1.0 / sub_step, 1))

    if effect == "hyper_strobe":
        color_idx = (step_idx // 8) % len(colors)
        base_flash = (step_idx % 2) == 0
        for eid in entity_ids:
            lead_ms = (lead_times.get(eid, 0.0) * 1000.0) if lead_times else 0.0
            anticipated = live_audio and audio is not None and audio.next_beat_ms > 0.0 and audio.next_beat_ms <= lead_ms
            flash_on = base_flash or (live_audio and audio is not None and (audio.beat or anticipated))
            hs = colors[color_idx]
            b = int(round(100 * scale)) if flash_on else 1
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(min_bulb_interval, min(0.45, (0.24 / speed)))
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "bass_reactor":
        assert audio is not None or not live_audio
        bass = audio.bass if live_audio and audio is not None else (0.95 if (step_idx % 2 == 0) else 0.18)
        mid = audio.mid if live_audio and audio is not None else (0.5 + 0.45 * math.sin(beat_phase * math.tau))
        high = audio.high if live_audio and audio is not None else (0.90 if (step_idx % 4 == 1) else 0.15)
        beat = audio.beat if live_audio and audio is not None else (step_idx % 2 == 0)

        for i, eid in enumerate(entity_ids):
            role = plan.roles.get(eid, "bass_punch")
            lead_ms = (lead_times.get(eid, 0.0) * 1000.0) if lead_times else 0.0
            bulb_beat = beat or (live_audio and audio is not None and audio.next_beat_ms > 0.0 and audio.next_beat_ms <= lead_ms)
            if role in ("lead_strobe", "bass_punch"):
                hs = colors[0 if not bulb_beat else (beat_in_bar % len(colors))]
                b = int(round((12 + 88 * min(1.0, (1.0 if bulb_beat else bass) * 1.15)) * scale))
                trans = 0.0
            elif role == "sparkle_high":
                hs = ((colors[1 % len(colors)][0] + high * 60.0) % 360.0, 98.0)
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

    if effect in ("color_chase", "color_waves", "spatial_chase"):
        trans = max(0.5, min(1.6, (60.0 / max(60.0, bpm)) / speed))
        for i, node in enumerate(canvas.nodes):
            pos = (node.x + node.y * 0.5 + bar_phase) % 1.0
            idx_a = int(math.floor(pos * len(oklch_palette))) % len(oklch_palette)
            idx_b = (idx_a + 1) % len(oklch_palette)
            frac = (pos * len(oklch_palette)) % 1.0
            col = interpolate_oklch(oklch_palette[idx_a], oklch_palette[idx_b], frac)
            hs = oklch_to_hs(*col)
            b = perceptual_brightness_pct(0.88 * scale, min_pct=10, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.25, trans * 0.8), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect in ("aurora_borealis", "aurora", "ambient_flow", "chill"):
        aurora_cols = (
            [hs_to_oklch(h, s, v=0.85) for h, s in PALETTE_PRESETS["aurora"]]
            if palette_name == "ai_auto" and effect in ("aurora_borealis", "aurora")
            else oklch_palette
        )
        energy = audio.energy if live_audio and audio is not None else 0.45
        silent = bool(audio.is_silent) if live_audio and audio is not None else False
        trans = max(0.8, min(3.0, 2.0 / speed))
        for i, node in enumerate(canvas.nodes):
            wave = 0.5 + 0.5 * math.sin((bar_phase * math.tau) + node.x * 2.2 + i * PHI)
            c1 = aurora_cols[i % len(aurora_cols)]
            c2 = aurora_cols[(i + 1) % len(aurora_cols)]
            l_val, c_val, h_val = interpolate_oklch(c1, c2, wave)
            hs = oklch_to_hs(l_val, c_val, h_val)
            b_norm = (0.14 if silent else (0.35 + 0.45 * energy + 0.2 * wave)) * scale
            b = perceptual_brightness_pct(b_norm, min_pct=6, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.5, trans * 0.75), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect == "harmonic_flow":
        chroma_hue = ((audio.dominant_chroma * 30.0) if live_audio and audio is not None else (bar_phase * 360.0)) % 360.0
        harm_chg = audio.harmonic_change if live_audio and audio is not None else 0.3
        energy = audio.energy if live_audio and audio is not None else 0.55
        trans = max(0.6, min(2.0, 1.1 / speed))
        for i, node in enumerate(canvas.nodes):
            base = oklch_palette[i % len(oklch_palette)]
            target = (0.68, 0.20, (chroma_hue + node.x * 45.0 + node.y * 30.0) % 360.0)
            col = interpolate_oklch(base, target, min(1.0, 0.35 + harm_chg * 0.65))
            hs = oklch_to_hs(*col)
            b = perceptual_brightness_pct((0.35 + 0.6 * energy) * scale, min_pct=10, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(trans * 0.7, 2)
        return (targets, sleep_s, round(1.0 / max(0.2, sleep_s), 1))

    if effect in ("jazz_lounge", "classical"):
        trans = 1.6 if effect == "jazz_lounge" else 2.2
        loud = audio.loudness if live_audio and audio is not None else 0.5
        centroid = audio.spectral_centroid if live_audio and audio is not None else 0.35
        base_cols = [(0.65, 0.14, 38.0), (0.62, 0.12, 240.0), (0.68, 0.15, 25.0), (0.60, 0.16, 285.0)]
        for i, node in enumerate(canvas.nodes):
            c1 = base_cols[i % len(base_cols)]
            c2 = base_cols[(i + 1) % len(base_cols)]
            u = (0.5 + 0.5 * math.sin(bar_phase * math.tau + node.x * 1.5 + centroid * 2.0))
            hs = oklch_to_hs(*interpolate_oklch(c1, c2, u))
            b = perceptual_brightness_pct((0.25 + 0.55 * loud) * scale, min_pct=8, max_pct=92)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans / speed, 1), False))
        sleep_s = round(max(0.6, (trans / speed) * 0.75), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect == "immersive_room":
        energy = audio.energy if live_audio and audio is not None else 0.6
        sec_chg = audio.section_change if live_audio and audio is not None else 0.2
        trans = max(0.5, min(1.8, (0.9 + sec_chg * 0.6) / speed))
        for i, node in enumerate(canvas.nodes):
            radial = math.hypot(node.x - 0.5, node.y - 0.5)
            idx = int(math.floor((bar_phase + radial + sec_chg) * len(oklch_palette))) % len(oklch_palette)
            nxt = (idx + 1) % len(oklch_palette)
            col = interpolate_oklch(oklch_palette[idx], oklch_palette[nxt], beat_phase)
            hs = oklch_to_hs(*col)
            b = perceptual_brightness_pct((0.35 + 0.65 * energy) * scale, min_pct=12, max_pct=100)
            targets.append(LightTarget(node.entity_id, hs, b, round(trans, 1), False))
        sleep_s = round(max(0.3, trans * 0.7), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    if effect in ("cyberpunk_overdrive", "electronic"):
        neon = PALETTE_PRESETS["cyberpunk"] if palette_name == "ai_auto" else colors
        pulse = audio.beat if live_audio and audio is not None else (beat_phase < 0.25)
        for i, eid in enumerate(entity_ids):
            role = plan.roles.get(eid, "color_wave")
            if role == "lead_strobe":
                hs = neon[(beat_in_bar + i) % len(neon)]
                b = 100 if (pulse or (step_idx % 2 == 0)) else 12
                trans = 0.0
            elif role == "sparkle_high":
                hs = neon[(beat_in_bar + 2) % len(neon)]
                b = 100 if ((step_idx + i) % 3 == 0) else 24
                trans = 0.0
            else:
                hs = neon[(beat_in_bar + i) % len(neon)]
                b = 86
                trans = 0.2
            targets.append(LightTarget(eid, hs, max(1, int(round(b * scale))), trans, True))
        interval = max(min_bulb_interval, 0.24 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect == "inferno_ember":
        for i, eid in enumerate(entity_ids):
            t_p = elapsed_sec * 2.8 * speed + i * PHI * 2.0
            flicker = 0.5 + 0.32 * math.sin(t_p) + 0.18 * math.cos(t_p * 2.3 + i)
            hue = 6.0 + 30.0 * max(0.0, min(1.0, flicker))
            b = int(round((32 + 68 * max(0.0, min(1.0, flicker))) * scale))
            targets.append(LightTarget(eid, (round(hue, 1), 98.0), max(12, b), 0.22, True))
        interval = max(min_bulb_interval, 0.28 / speed)
        return (targets, interval, round(1.0 / interval, 1))

    if effect in ("cinema_ambient", "cinematic_ambient"):
        for i, eid in enumerate(entity_ids):
            hs = (228.0, 82.0) if (i % 2 == 0) else (28.0, 75.0)
            b = 12 if (i % 2 == 0) else 18
            targets.append(LightTarget(eid, hs, b, 3.0, False))
        return (targets, 4.0, 0.25)

    if effect == "custom_choreography":
        trans = max(0.4, min(1.5, 0.8 / speed))
        for i, node in enumerate(canvas.nodes):
            u = ((i / float(max(1, n))) + bar_phase) % 1.0
            idx = int(u * len(oklch_palette)) % len(oklch_palette)
            nxt = (idx + 1) % len(oklch_palette)
            col = interpolate_oklch(oklch_palette[idx], oklch_palette[nxt], (u * len(oklch_palette)) % 1.0)
            b = perceptual_brightness_pct((0.45 + 0.45 * (1.0 - beat_phase)) * scale, min_pct=10, max_pct=100)
            targets.append(LightTarget(node.entity_id, oklch_to_hs(*col), b, round(trans, 1), False))
        sleep_s = round(max(0.3, trans * 0.75), 2)
        return (targets, sleep_s, round(1.0 / sleep_s, 1))

    # concert_drop: 16-beat musical buildup -> 1-beat dramatic dip -> synchronized drop!
    beat_16 = ((beat_in_bar + (step_idx // 4) * 4) % 16) if live_audio else (step_idx % 16)
    if beat_16 == 15:
        for eid in entity_ids:
            targets.append(LightTarget(eid, colors[0], 1, 0.0, True))
        interval = max(min_bulb_interval, 0.32 / speed)
        return (targets, interval, round(1.0 / interval, 1))
    if beat_16 in (0, 1, 2, 3):
        for i, eid in enumerate(entity_ids):
            hs = colors[(i + beat_16) % len(colors)]
            b = int(round((100 if (beat_16 + i) % 2 == 0 else 25) * scale))
            targets.append(LightTarget(eid, hs, max(1, b), 0.0, True))
        interval = max(min_bulb_interval, 0.24 / speed)
        return (targets, interval, round(1.0 / interval, 1))
    ramp = 35 + int(60 * ((beat_16 - 3) / 11.0))
    for i, eid in enumerate(entity_ids):
        hs = colors[(i + beat_16) % len(colors)]
        targets.append(LightTarget(eid, hs, max(10, int(round(ramp * scale))), 0.25, True))
    interval = max(min_bulb_interval, (0.45 - 0.015 * beat_16) / speed)
    return (targets, interval, round(1.0 / interval, 1))
