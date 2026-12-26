"""Per-light capability matrix and Matter Delta Channel Splitter."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from typing import Any


_STRIP_HINTS: tuple[str, ...] = (
    "strip",
    "lightstrip",
    "light_strip",
    "ruban",
    "bande",
    "led_strip",
    "l900",
    "l920",
    "l930",
    "neon_rope",
    "rope",
)


@dataclass(frozen=True)
class LightCapability:
    """Normalized capabilities for a single Home Assistant light entity."""

    entity_id: str
    available: bool
    preferred_mode: str  # "hs" | "rgb" | "xy" | "color_temp" | "brightness" | "onoff"
    min_kelvin: int
    max_kelvin: int
    is_onoff_only: bool
    supports_color: bool
    supports_brightness: bool
    device_type: str = "bulb"  # "bulb" | "strip"


@dataclass(frozen=True)
class SentLightState:
    """Last transmitted state per bulb for Delta Channel Splitting."""

    color_sig: tuple[Any, ...] | None
    brightness_pct: int | None
    is_on: bool


def inspect_light_capability(entity_id: str, state_obj: Any) -> LightCapability:
    """Inspect a Home Assistant state object to determine safe native light modes."""
    if state_obj is None:
        return LightCapability(
            entity_id=entity_id,
            available=False,
            preferred_mode="hs",
            min_kelvin=2500,
            max_kelvin=6500,
            is_onoff_only=False,
            supports_color=True,
            supports_brightness=True,
        )

    state_val = str(getattr(state_obj, "state", "unavailable")).lower()
    available = state_val not in ("unavailable", "unknown")
    attrs = getattr(state_obj, "attributes", None) or {}
    modes_raw = attrs.get("supported_color_modes") or []
    modes = {str(m).lower() for m in modes_raw}

    raw_min_k = attrs.get("min_color_temp_kelvin")
    raw_max_k = attrs.get("max_color_temp_kelvin")
    min_k = int(raw_min_k) if type(raw_min_k) is int and 1500 <= raw_min_k <= 10000 else 2500
    max_k = int(raw_max_k) if type(raw_max_k) is int and 1500 <= raw_max_k <= 10000 else 6500
    if min_k > max_k:
        min_k, max_k = max_k, min_k

    # Matter natively prefers HS (MoveToHueAndSaturation) before RGB/XY conversion.
    if "hs" in modes:
        preferred = "hs"
    elif modes & {"rgb", "rgbw", "rgbww"}:
        preferred = "rgb"
    elif "xy" in modes:
        preferred = "xy"
    elif "color_temp" in modes:
        preferred = "color_temp"
    elif "brightness" in modes:
        preferred = "brightness"
    elif "onoff" in modes or not modes:
        preferred = "onoff"
    else:
        preferred = "brightness"

    is_onoff_only = preferred == "onoff"
    supports_color = preferred in ("hs", "rgb", "xy", "color_temp")
    supports_brightness = not is_onoff_only
    probe_text = " ".join(
        str(x).lower()
        for x in (
            entity_id,
            attrs.get("friendly_name", ""),
            attrs.get("model", ""),
            attrs.get("product", ""),
        )
        if x
    )
    device_type = "strip" if any(h in probe_text for h in _STRIP_HINTS) else "bulb"
    return LightCapability(
        entity_id=entity_id,
        available=available,
        preferred_mode=preferred,
        min_kelvin=min_k,
        max_kelvin=max_k,
        is_onoff_only=is_onoff_only,
        supports_color=supports_color,
        supports_brightness=supports_brightness,
        device_type=device_type,
    )


def hs_to_rgb(hue_deg: float, sat_pct: float) -> list[int]:
    """Convert HS (0..360, 0..100) to 8-bit RGB."""
    r, g, b = colorsys.hsv_to_rgb((hue_deg % 360.0) / 360.0, max(0.0, min(1.0, sat_pct / 100.0)), 1.0)
    return [int(round(r * 255)), int(round(g * 255)), int(round(b * 255))]


def hs_to_xy(hue_deg: float, sat_pct: float) -> list[float]:
    """Convert HS (0..360, 0..100) to CIE 1931 xy."""
    r, g, b = [c / 255.0 for c in hs_to_rgb(hue_deg, sat_pct)]
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    total = x + y + z
    if total <= 1e-6:
        return [0.3127, 0.3290]
    return [round(x / total, 4), round(y / total, 4)]


def hs_to_kelvin(hue_deg: float, sat_pct: float, min_k: int, max_k: int) -> int:
    """Map hue perceptually onto a Kelvin-only light's warm-cool span."""
    h = hue_deg % 360.0
    # Warm hues (red/orange/gold/magenta: 300..360 or 0..65) -> warm Kelvin; cool hues -> cool Kelvin.
    if h <= 65.0 or h >= 300.0:
        warmth = 0.15 if sat_pct > 40 else 0.35
    elif 140.0 <= h <= 255.0:
        warmth = 0.85
    else:
        warmth = 0.55
    return int(round(min_k + (max_k - min_k) * warmth))


def _quantize_color(
    cap: LightCapability, hs_color: tuple[float, float]
) -> tuple[str, Any, tuple[Any, ...]] | None:
    """Build native Matter color field + quantized signature for delta comparison."""
    h = round(float(hs_color[0]) % 360.0, 1)
    s = round(max(0.0, min(100.0, float(hs_color[1]))), 1)
    if cap.preferred_mode == "hs":
        # Quantize signature to 2 deg / 2% to avoid micro-jitter Matter churn.
        sig = ("hs", round(h / 2.0), round(s / 2.0))
        return ("hs_color", [h, s], sig)
    if cap.preferred_mode == "rgb":
        rgb = hs_to_rgb(h, s)
        sig = ("rgb", rgb[0] // 4, rgb[1] // 4, rgb[2] // 4)
        return ("rgb_color", rgb, sig)
    if cap.preferred_mode == "xy":
        xy = hs_to_xy(h, s)
        sig = ("xy", round(xy[0], 2), round(xy[1], 2))
        return ("xy_color", xy, sig)
    if cap.preferred_mode == "color_temp":
        kelvin = hs_to_kelvin(h, s, cap.min_kelvin, cap.max_kelvin)
        sig = ("ct", kelvin // 75)
        return ("color_temp_kelvin", kelvin, sig)
    return None


def build_service_payload(
    cap: LightCapability,
    hs_color: tuple[float, float],
    brightness_pct: int,
    transition_sec: float,
    prev_state: SentLightState | None,
    *,
    allow_hard_blackout: bool = False,
    is_fast_effect: bool = False,
    force_full: bool = False,
    single_cluster_only: bool = False,
    prefer_color_next: bool = False,
    hold_color: bool = False,
) -> tuple[str, dict[str, Any], SentLightState, bool] | None:
    """Build a minimal Matter service call using Delta Channel Splitting.

    Returns (service_name, payload, new_state, channel_split_saved) or None if
    nothing meaningful changed (or light is an unsafe relay in fast mode).
    """
    if not cap.available:
        return None
    if cap.is_onoff_only and is_fast_effect:
        # Never hammer mechanical on/off relays with rapid music strobing.
        return None

    b_clamped = max(0 if allow_hard_blackout else 1, min(100, int(round(brightness_pct))))
    trans = max(0.0, min(10.0, round(float(transition_sec), 2)))

    if cap.is_onoff_only:
        want_on = b_clamped >= 25
        if prev_state is not None and prev_state.is_on == want_on and not force_full:
            return None
        svc = "turn_on" if want_on else "turn_off"
        return (svc, {"entity_id": cap.entity_id}, SentLightState(None, 100 if want_on else 0, want_on), False)

    # Hard blackout opt-in: use turn_off at brightness 0 for smart bulbs.
    if allow_hard_blackout and b_clamped == 0:
        if prev_state is not None and not prev_state.is_on and not force_full:
            return None
        payload: dict[str, Any] = {"entity_id": cap.entity_id}
        if trans > 0:
            payload["transition"] = trans
        return ("turn_off", payload, SentLightState(prev_state.color_sig if prev_state else None, 0, False), True)

    b_target = max(1, b_clamped)
    color_info = _quantize_color(cap, hs_color)
    color_sig = color_info[2] if color_info else None

    waking_up = prev_state is None or not prev_state.is_on or force_full
    color_changed = color_info is not None and (waking_up or prev_state.color_sig != color_sig)
    brightness_changed = waking_up or prev_state.brightness_pct is None or abs(prev_state.brightness_pct - b_target) >= 2
    if hold_color and not waking_up and brightness_changed:
        color_changed = False

    if not color_changed and not brightness_changed:
        return None

    # For MaxPathsPerInvoke=1 bulbs (and Universal Mode), NEVER fire ColorControl + LevelControl
    # back-to-back 3-6 ms apart — not even on wake-up, recovery, or effect switch!
    # Smart punch priority:
    # - On wake-up/turn-on: send brightness first (MoveToLevelWithOnOff turns on at target level).
    # - While dark (<= 10% -> <= 10%): pre-stage color in the dark so the next beat explodes in 1 cmd.
    # - Otherwise alternate fairly via prefer_color_next (1 cluster per paced tick).
    if single_cluster_only and color_changed and brightness_changed:
        prev_b = prev_state.brightness_pct if (prev_state is not None and prev_state.brightness_pct is not None) else None
        if waking_up:
            color_changed = False
        elif is_fast_effect and prev_b is not None and prev_b <= 10 and b_target <= 10:
            brightness_changed = False
        elif prefer_color_next:
            brightness_changed = False
        else:
            color_changed = False

    payload = {"entity_id": cap.entity_id}
    if color_changed and color_info is not None:
        payload[color_info[0]] = color_info[1]
    if brightness_changed:
        payload["brightness_pct"] = b_target
    if trans > 0 or is_fast_effect:
        payload["transition"] = trans

    # Delta Channel Splitting saved a Matter cluster command whenever exactly one
    # of ColorControl or LevelControl was omitted on an already-on color bulb.
    split_saved = (not waking_up) and (color_info is not None) and (color_changed != brightness_changed)
    new_state = SentLightState(
        color_sig=color_sig if color_changed else (prev_state.color_sig if prev_state else None),
        brightness_pct=b_target if brightness_changed else (prev_state.brightness_pct if prev_state else None),
        is_on=True,
    )
    return ("turn_on", payload, new_state, split_saved)
