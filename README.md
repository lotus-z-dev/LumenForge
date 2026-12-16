# LumenForge — Real-Time Matter Music Visualization Engine (`v3.1.0`)

**Privacy-first, local-first, zero-mandatory-cloud real-time audio analysis and musical lighting choreography built specifically for Home Assistant, `matter.js`, and commercial Matter smart bulbs.**

> *"The reference privacy-first, real-time music visualization and lighting engine for Matter."*

[Lire en français](README.fr.md) · [5-Minute Quick Start](QUICK_START.md) · [User Guide](docs/USER_GUIDE.md) · [Guide Utilisateur (FR)](docs/GUIDE_UTILISATEUR.fr.md) · [How Matter.js Is Exploited to Full Capacity](docs/MATTER_PROTOCOL.md)

---

LumenStudio offers **Auto**, **Colour Tide**, **Room Relay**, **Drum Section**, **Colour Counterpoint**, and **Cinema**. The show engine sends sparse targets and lets fixtures interpolate. Master Stop drains the queue without replaying the saved scene. An externally switched-off fixture yields for the rest of the current show.

## How LumenForge Works (Explained Simply)

Most music-lighting tools treat smart bulbs like dumb Christmas lights: they shout dozens of raw "change color right now!" messages every second. On **Matter** (which encrypts every command on your Wi-Fi or Thread network for security), shouting blindly clogs your bulbs, causes jerky colors, and stalls your smart home.

**LumenForge does the exact opposite — it works like a skilled orchestra conductor:**

1. **Listening in Total Privacy (`LumenDSP` + `NeuralBeat`):**  
   Your browser (`AudioWorklet`) or Linux computer listens *locally in RAM* — **not a single byte of audio is ever recorded or sent over the Internet**. It extracts musical beats, tempo (BPM), energy, harmony changes, and a confidence score. If no real rhythm is detected or the room goes quiet, the lights gently glide instead of flashing blindly.
2. **Keeping Perfect Time (`LumenClock`):**  
   Because audio travels through your computer, network, and smart bulbs, LumenForge acts like a sound engineer checking travel delay. It measures how fast each bulb responds and predicts beats slightly ahead of time — and you can nudge it with a single plain-English slider (*"My lights seem ahead / behind the music"*).
3. **Human-Eye Colors & Hardware Gliding (`LumenRender` + `LumenPredict`):**  
   Computers mix colors poorly in raw RGB. LumenForge paints in **OKLab/OKLCH** (how human eyes actually see warmth and brightness), throws away tiny invisible color jitter (`75.8%` reduction in simulated steady-motion noise), and asks **the microchip inside each Matter bulb** to do the smooth 60–120 FPS fade natively using Matter's built-in `TransitionTime` parameter.
4. **Speaking Fluent Matter at Full Capacity (`matter.js` / `MatterHyperScheduler`):**
   - **One Parcel Instead of Two (`batched_device_commands`):** In `matterjs-server` Schema 14/15 (`matter.js/0.18.1`), changing *both* brightness and color normally takes two separate encrypted requests. LumenForge packs both into a **single atomic Matter `InvokeRequest`** — cutting WebSocket invocation overhead in half (`50.0%` reduction verified in offline protocol harness).
   - **Feature-Map Respect (`FeatureMap`):** Every commercial bulb advertises a capabilities card (`FeatureMap`). For example, commercial Wi-Fi bulbs tested live support `LevelControl` transitions (`FeatureMap = 3`) and `HueSaturation` + `XY` + `ColorTemperature` (`FeatureMap = 25`), without `EnhancedHue`. LumenForge reads those bits first and only sends commands your exact bulb actually understands natively.
   - **Delta Channel Splitting:** If only brightness pulses on a beat, LumenForge skips resending color altogether (Universal Mode compatibility + bandwidth savings).
   - **Latest-Wins Mailboxes & Slow-Bulb Isolation:** Each bulb has a 1-slot inbox popped *after* waiting for network airtime, with strict expiration deadlines. If one distant bulb takes 350 ms to answer, fast bulbs stay snappy instead of stalling the whole room.
   - **NIX-SOC preemption:** Configured security alerts block choreography, interrupt local calibration and scene restoration, and request `StopWithOnOff` for connected native Matter lights.
   - **Photosensitive Guard:** An optional limiter dampens rapid brightness and saturated color changes. Effects can still flash. Keep shows off around people sensitive to flashing lights. [Epilepsy Foundation](https://www.epilepsy.com/what-is-epilepsy/seizure-triggers/photosensitivity)

```mermaid
flowchart LR
    A["Local Audio Source<br/>(Browser Tab / Mic / Linux Monitor)"] --> B["LumenDSP + NeuralBeat<br/>(100% RAM, Zero Cloud)"]
    B --> C["LumenClock<br/>(Offset, Drift & Stage Delays)"]
    C --> D["LumenRender + LumenPredict<br/>(OKLab/OKLCH + Delta-E Filter)"]
    D --> E["MatterHyperScheduler<br/>(Optional Photosensitive Guard<br/>1-Slot Mailboxes + AIMD)"]
    E -->|"Universal Mode"| F["Home Assistant light.turn_on"]
    E -->|"Matter Native Mode (Schema 15)"| G["matter.js / matterjs-server<br/>batched_device_commands"]
    G --> H["Commercial Matter Bulbs<br/>Hardware TransitionTime PWM"]
```

---

## Feature Maturity & Honest Scope

| Component | Status | Scope & Notes |
| :--- | :--- | :--- |
| **Phase 1 — Foundation (`LumenGuard`, `Scheduler`, `Preemption`, Linux Monitor)** | **Stable (Offline Verified)** | 31 Python tests + 5 Node tests pass; hardware endurance pending live bulb run. |
| **Phase 2 — `LumenDSP` & `NeuralBeat` (`AudioWorklet` + Linux parity)** | **Stable (Offline Verified)** | 0 external deps; locks 120/140 BPM synthetics (`0.2 BPM` error), 0 vibrato false beats. |
| **Phase 3 — `LumenClock` (`LatencyBreakdown` + Sync Offset)** | **Stable (Offline Verified)** | NTP min-delay offset (`0.5–0.96 ms` error under jitter); `-250..+250 ms` user slider. |
| **Phase 4 — `LumenRender` & `LumenPredict` (OKLab/OKLCH)** | **Stable (Offline Verified)** | Exact OKLab gamut clipping, 18 effects, `75.8%` imperceptible update suppression. |
| **Phase 5 — Matter Native Mode (`matter_native.py`)** | **Experimental (Schema 15 Verified)** | Verified against live `matter-server/1.6.1` (`matter.js/0.18.1`); live optical bulb test pending. |
| **Phase 6 — Matter Groupcast (`matter_groupcast.py`)** | **Experimental (Unicast Fallback Active)** | Inspects `0x0004`/`0x003F`/`0x0065`; falls back safely to unicast until upstream server multicast API lands. |
| **Phase 7 — `LumenBench` Scientific Suite** | **Stable (Offline Simulated)** | Compares 6 architectures honestly; physical photodiode/WLED parity is **NOT YET DEMONSTRATED**. |
| **Phase 8 — `LumenHardware` & `LumenAdaptive`** | **Stable (Offline Verified)** | Local profiles with firmware-hash invalidation, manual anonymized export, load governor. |
| **Phase 9 — `LumenStudio` 3-Tier UI & 11-Step Wizard** | **Stable (Syntax/Helper Verified)** | Zero-dependency EN/FR card (`Simple` / `Advanced` / `Laboratory`), keyboard accessible. |
| **Optional Cloud Features** | **Deferred (Not Implemented)** | 100% local by design; see [ROADMAP.md](ROADMAP.md). |

---

## Why Not Just Compare Directly to WLED?

- **WLED** blasts raw, unencrypted frames over ESP32 hardware DMA/RMT pins directly to hundreds of bare LED pixels at 50–200 FPS.
- **Matter** runs authenticated, encrypted **CASE** sessions (`IPv6`/TCP or Thread) into smart bulbs that are designed as intelligent microcontrollers with hardware `TransitionTime` dimming.
- LumenForge does **not** pretend Matter bulbs are bare NeoPixel strips, and does **not** claim proven WLED visual equivalence until side-by-side optical photodiode benchmarks are completed ([BENCHMARKS.md](BENCHMARKS.md)). Instead, LumenForge extracts every legitimate protocol optimization Matter offers so commercial Matter bulbs look dramatically smoother while remaining 100% secure.

---

## Trace a lighting effect

If the selected effect changes but a light keeps showing the same pattern, an
administrator can run `ai_music_lights.trace_effect` from Home Assistant's
Developer Tools → Actions for one light configured in LumenForge. The action
returns an eight-second sample of the current show. It does not change the
effect or device settings.

Start playback, select the effect, and run the action. Select a second effect
and repeat for the same light. Compare `rendered`, `queued`,
`dispatch_attempt`, and `failed` or `call_returned` in the response. A
returned call confirms completion of the transport call. Confirm physical
application by observing the light. A native batch can also report individual
Matter results in `matter_status`.

## Documentation Index

### Getting Started & Users
- [5-Minute Quick Start](QUICK_START.md) — Install, add your lights, run your first song safely.
- [Complete User Guide (English)](docs/USER_GUIDE.md) — Every setting explained (what it does, why it exists, recommended values, audio limitations, backup & uninstall).
- [Guide Utilisateur Complet (Français)](docs/GUIDE_UTILISATEUR.fr.md) — Guide complet pas à pas pour débutants et utilisateurs avancés.
- [Compatibility Matrix](COMPATIBILITY.md) — Bulb features, audio sources, and browser capabilities.
- [Security Policy & Guarantees](SECURITY.md) — Reporting vulnerabilities, audio privacy, zero-dependency policy.
- [Security Audit Report v3.0.0](docs/SECURITY_AUDIT_v3.0.0.md) — Full Home Assistant security audit & verification results.
- [Benchmarks & Evidence Tiers](BENCHMARKS.md) — Reproducible simulated metrics vs pending hardware optical metrics.
- [Roadmap](ROADMAP.md) & [TODO](TODO.md) & [Changelog](CHANGELOG.md).

### Engineering & Protocol Architecture
- [Architecture Overview](docs/ARCHITECTURE.md) · [Matter Protocol & matter.js](docs/MATTER_PROTOCOL.md) · [Groupcast & Upstream Draft](docs/GROUPCAST.md)
- [DSP Engine](docs/DSP_ENGINE.md) · [Beat Tracking](docs/BEAT_TRACKING.md) · [Clock Synchronization](docs/CLOCK_SYNCHRONIZATION.md)
- [Render Engine](docs/RENDER_ENGINE.md) · [Matter Hyper-Scheduler](docs/SCHEDULER.md) · [Hardware Profiles](docs/HARDWARE_PROFILES.md)
- [Security Model](docs/SECURITY_MODEL.md) · [Threat Model](docs/THREAT_MODEL.md) · [Benchmark Methodology](docs/BENCHMARK_METHODOLOGY.md)
- [Development Guide](docs/DEVELOPMENT.md) · [Testing Guide](docs/TESTING.md) · [WebSocket & Service API](docs/API.md)

---

## Repository Integrity & Dependencies

- **Zero External Runtime Dependencies:** `"requirements": []` in `custom_components/ai_music_lights/manifest.json`. Software Bill of Materials documented in [sbom.spdx.json](sbom.spdx.json).
- **License:** Governed by the unchanged [LumenForge Source-Available Noncommercial & Domestic Use License (v1.0)](LICENSE) (`lotus-z-dev`). Open for auditing, domestic home automation, and noncommercial sharing; commercial monetization is prohibited without prior written agreement, and shared contributions assign rights under Section 4 ([CONTRIBUTING.md](CONTRIBUTING.md)).
