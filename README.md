# LumenForge — Matter Hyper-Engine for Home Assistant

**LumenForge** is a zero-cloud, privacy-first Home Assistant integration (`custom_components/ai_music_lights`) and real-time browser Web Audio DSP Lovelace card (`custom:ai-music-lights-card`) engineered to unlock **WLED-class visual responsiveness on standard encrypted Matter bulbs** (`CASE`/`IPv6`).

> **Short GitHub Description:**  
> *LumenForge — Zero-cloud, privacy-first Home Assistant integration pushing local encrypted Matter lights to WLED-class responsiveness with Delta Channel Splitting, spatial phase-staggered strobing, in-browser local Web Audio FFT, and hardened local AI choreography.*

---

## Why LumenForge Exists

Most smart-home users assume **Matter** is "too slow" for music visualization compared to unencrypted UDP LED protocols like WLED—forcing an unfair trade-off between **privacy/security** and **performance**.

LumenForge proves that assumption wrong. By engineering *with* Matter's protocol mechanics (`LevelControl` vs `ColorControl` cluster splitting, spatial phase-staggering, native bulb MCU interpolation, per-bulb latest-wins queues, and AIMD RTT pacing), LumenForge achieves **18–28 Hz room-wide spatial effects** and **~45% lower Matter packet overhead**—while keeping **100% of audio DSP in browser RAM**, **zero SQLite Recorder bloat**, and **instant hardware-safe security alert preemption**.

## Feature Highlights

- **Matter Hyper-Scheduler:**
  - **Delta Channel Splitting:** Emits `LevelControl`-only (`brightness_pct`) or `ColorControl`-only (`hs_color` / `color_temp_kelvin`) updates instead of redundant dual-cluster bursts.
  - **Spatial Phase-Staggered Strobing (`spatial_strobe`):** Staggers flash pairs across all room lights for WLED-class room motion while keeping each bulb at a rock-solid `3–4 Hz`.
  - **Native MCU Keyframing:** Offloads smooth gradients (`aurora_borealis`, `color_chase`, `cinema_ambient`) to each bulb's own microcontroller at 60–120 FPS PWM.
  - **Per-Bulb Latest-Wins Queues (`Queue(maxsize=1)`) + AIMD RTT + Circuit Breaker:** One slow or offline bulb never blocks fast bulbs.
  - **3-Second Empirical Active Calibrator:** Measures real `LevelControl` vs `ColorControl` RTT (ms) on your actual hardware.
- **10 Multi-Role Choreography Engines:** `ai_director`, `spatial_strobe`, `hyper_strobe`, `bass_reactor`, `color_chase`, `cyberpunk_overdrive`, `aurora_borealis`, `inferno_ember`, `cinema_ambient`, and `concert_drop`.
- **100% Local Browser Web Audio DSP (`www/ai-music-lights-card.js`):**
  - **PC / Chromebook Tab Audio Mode (Zero Mic):** Captures browser tab/system playback via `getDisplayMedia` (video track closed immediately).
  - **Opt-In Microphone Mode:** Explicit active-mic banner, 2048-pt FFT computed in local RAM; only 6 bounded floats (~80 bytes) travel over Home Assistant's authenticated WebSocket.
- **Hardened Local AI Choreography:** Auto-probes local Ollama (`/api/tags`), enforces prompt-injection sanitization, loopback-only SSRF guards, maintenance-window pauses, and instant `t=0 ms` deterministic psycho-acoustic fallback.
- **Hardware & Security Safe:** Excludes mechanical `onoff` relays from rapid strobing, preserves pre-session scenes, and yields in `<10 ms` to configured security alert entities.

## Documentation Index

| Guide | Topic |
| :--- | :--- |
| [Architecture](docs/ARCHITECTURE.md) | Event-driven pipeline, WebSocket RAM ring buffer, ConfigFlow, and HA Device model |
| [Matter Engineering](docs/MATTER_ENGINEERING.md) | Protocol math behind Delta Splitting, Spatial Strobe, AIMD, and Beat Anticipation |
| [Security & Privacy](docs/SECURITY_AND_PRIVACY.md) | Zero-Trust threat model, prompt-injection & SSRF guards, audio privacy, relay safety |
| [Installation & Card](docs/INSTALLATION_AND_CARD.md) | Setup walkthrough, Lovelace card guide, Linux loopback bridge, and Ollama tips |

## Repository Structure

```text
LumenForge/
├── custom_components/ai_music_lights/   # Home Assistant v2 integration & Matter Hyper-Scheduler
├── www/ai-music-lights-card.js           # Zero-dependency XSS-safe Lovelace card + Web Audio DSP
├── clients/linux_audio_bridge.py         # Optional PipeWire/PulseAudio loopback DSP bridge
├── tests/test_ai_music_lights.py         # Offline unit & security test suite
├── docs/                                 # Multi-page technical documentation
├── LICENSE                               # Domestic Noncommercial + Contributor Assignment License
└── CONTRIBUTING.md                       # Contribution & ownership terms
```

## License

Copyright (c) 2026 **lotus-z-dev**. All rights reserved.  
Source code is open for auditing, learning, domestic at-home use, and noncommercial improvement/sharing. **Commercialization is strictly prohibited without prior written agreement**, and all shared contributions are assigned to `lotus-z-dev`. See [LICENSE](LICENSE).
