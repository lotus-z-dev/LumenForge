# LumenRender & LumenPredict (`lumen_render.py`, `lumen_predict.py`)

## OKLab / OKLCH Perceptual Color Pipeline
1. **Perceptual Uniformity:** Interpolates palettes along **shortest-arc OKLCH** (`interpolate_oklch`), keeping perceived warmth and brightness steady instead of muddy RGB midpoints.
2. **Strict sRGB Gamut Clipping:** `gamut_clip_oklch()` binary-searches chroma `C` so linear sRGB never overflows `[0, 1]`, preserving perceptual hue and lightness.
3. **Hardware Agnostic Transforms:** Emits clean HA HS (`oklch_to_hs`), D65 CIE 1931 xy (`oklch_to_xy`), and gamma-curved perceptual brightness (`perceptual_brightness_pct`).
4. **Virtual Canvas (`VirtualCanvas`):** Assigns normalized `(x, y)` coordinates across logical room zones so spatial waves run independently of bulb brands or Matter addresses.

## `PredictiveTransitionOptimizer` (`LumenPredict`)
- Evaluates Euclidean perceptual difference `oklab_delta_e` between target color and last committed bulb state.
- **Imperceptible Update Suppression:** Drops non-accent frames where `delta_E < 0.015` and `|delta_b| < 2%` (`75.8%` reduction verified in simulated steady motion).
- **MCU Interpolation Delegation:** Quantizes `transition_sec` cleanly to Matter's native `0.1 s` deciseconds (`TransitionTime`) so bulb firmware performs 60–120 FPS PWM ramps internally.
