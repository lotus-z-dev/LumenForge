# Matter Protocol Engineering: Reaching WLED-Class Performance

Matter runs over **encrypted CASE/IPv6** with **MRP (Message Reliability Protocol)** acknowledgements. Naive Home Assistant loops treat Matter like stateless UDP/DMX—flooding bridges with redundant dual-cluster commands and stalling whenever a single bulb lags.

LumenForge achieves **2x–6x higher visual speed and smoothness** by engineering directly around Matter's cluster and transport model.

---

## 1. Delta Channel Splitting (`capabilities.py`)

In Matter, changing **color** (`ColorControl` cluster `0x0300`) and changing **brightness** (`LevelControl` cluster `0x0008`) are distinct cluster operations. Sending both `hs_color` and `brightness_pct` on every tick doubles network traffic and ACK latency.

LumenForge maintains `SentLightState(color_sig, brightness_pct, is_on)` per bulb:
- **Strobe ticks (`hyper_strobe`, `spatial_strobe`):** Color is transmitted once when the bar color changes; every flash/floor tick emits **only `brightness_pct`** (`LevelControl` alone = **~44–50% fewer Matter packets**).
- **Color wave ticks (`color_chase`):** Brightness stays steady, so frames emit **only native `hs_color`** (`MoveToHueAndSaturation`, zero RGB conversion overhead).
- **Identical frames:** Skipped completely (`skipped_redundant`).

## 2. Spatial Phase-Staggered Ring (`spatial_strobe`)

Sending simultaneous 15 Hz commands to 8 bulbs requires `120 cmd/s`, saturating Thread/Wi-Fi MRP queues.

Instead, `spatial_strobe` fires staggered flash pairs (`(i, i + N/2)`) around the room on fast sub-steps (`~42–55 ms`):
- **Room perception:** **18–24 Hz** crisp spatial strobe sweeping across your lights, rivaling WLED chases.
- **Per-bulb load:** Each individual bulb only transitions at **~2.5–3.5 Hz**—comfortably inside Matter's sweet spot with zero packet loss.

## 3. Native Hardware MCU Keyframing

For smooth atmospheric effects (`aurora_borealis`, `color_chase`, `cinema_ambient`), LumenForge passes Matter's native `transition` parameter (`1.0–3.0 s`). Each bulb's internal microcontroller interpolates **60–120 FPS PWM** smoothly in hardware while receiving `<1.5 packets/sec` over the air.

## 4. Per-Bulb Latest-Wins Queues, AIMD RTT & Predictive Beat Anticipation

Each light owns an independent worker task (`LightWorker`) backed by `asyncio.Queue(maxsize=1)`:
- **Isolation:** A slow or offline bulb drops stale frames (`dropped_stale`) and trips a 15-second circuit breaker after 3 errors—never delaying healthy bulbs.
- **AIMD RTT Pacing:** Each ACK updates `ema_rtt_sec` (fast backoff on spikes, smooth decay on fast ACKs) to dynamically tune safe strobe speed.
- **Predictive Beat Anticipation:** When live Web Audio DSP reports `next_beat_ms`, bulbs whose measured lead time (`~0.55 * ema_rtt_sec`, capped at `90 ms`) exceeds `next_beat_ms` fire slightly early so slower bulbs land on the beat in physical lockstep with faster bulbs.
- **Global Token Bucket:** Enforces a strict `8..40 cmd/s` ceiling protecting the Matter bridge (`matter-js` / `python-matter-server`).

## 5. 3-Second Empirical Active Calibrator

Pressing **Calibrate Matter** runs a bounded 3-second test probing `LevelControl` (`brightness_pct`) and `ColorControl` (`hs_color` / `rgb_color` / `xy_color` / `color_temp_kelvin`) RTT separately on each online bulb, automatically restoring the pre-calibration scene afterwards and publishing real hardware metrics to the Lovelace card.
