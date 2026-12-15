# LumenForge Next Generation Roadmap

LumenForge is evolving into a privacy-first, local-first, scientifically benchmarked real-time music visualization and lighting engine for Matter.

## Phase Status Overview

- **Phase 1 — Foundation (`v2.1.0-dev`, Current):** Security hardening (fail-closed NIX-SOC preemption, zero-accidental-mic Linux monitor bridge, SSRF-hardened opt-in Ollama, least-privilege audio ingestion, centralized `PhotosensitiveGuard`), scheduler correctness (latest-wins after token bucket, deadlines, generations, per-bulb AIMD, P50/P95/P99/jitter), honest telemetry, zero volatile Recorder writes, offline simulated baseline harness.
- **Phase 2 — Audio Intelligence (`v2.2.0-dev`):** `LumenDSP` (`AudioWorklet`, dynamic sample-rate multiresolution FFT/STFT, Mel filterbanks, true SuperFlux, noise floor, silence detection) and `NeuralBeat` (causal beat/tempo/phase/downbeat tracking + confidence scoring), algorithmically unified across browser and Linux.
- **Phase 3 — Temporal Engine (`v2.3.0-dev`):** `LumenClock` monotonic shared reference, clock offset/drift estimation, per-stage latency decomposition, and accessible user sync controls.
- **Phase 4 — Adaptive Rendering (`v2.4.0-dev`):** `LumenRender` & `LumenPredict` (OKLab/OKLCH perceptual color space, virtual canvas, native hardware MCU transitions, musical-clock choreography).
- **Phase 5 — Matter Native Mode (`v2.5.0-dev`):** Universal / Matter Native / Research modes, least-privilege intermediary for `matterjs-server` (`batched_device_commands`, `LevelControl`, `ColorControl`, `FeatureMap`).
- **Phase 6 — Groupcast (`v2.6.0-dev`):** Matter 1.6.1 / `matter.js` Groupcast capability discovery, safe group/key management via standard Matter primitives, automatic unicast fallback, and upstream proposals where server APIs lag.
- **Phase 7 — LumenBench (`v2.7.0-dev`):** Reproducible scientific benchmarking suite (audio-to-light latency, inter-light skew, optical measurements, Recorder growth, WLED Audio Reactive comparison).
- **Phase 8 — Hardware & Adaptive Intelligence (`v2.8.0-dev`):** `LumenHardware` local compatibility matrix + manual anonymized JSON export, and `LumenAdaptive` (`Eco`, `Balanced`, `Quality`, `Adaptive`) resource/load governor.
- **Phase 9 — Universal Experience / LumenStudio (`v2.9.0-dev`):** Simple / Advanced / Laboratory UI modes, 11-step setup wizard, accessibility, EN/FR i18n, `prefers-reduced-motion`.
- **Phase 10 — Public Reference Release (`v3.0.0`):** Complete user & engineering documentation, HACS packaging, SBOM, release signing, reproducible public benchmarks.

---

## Future Optional Cloud Infrastructure — Deferred

All cloud features are strictly **deferred** and **optional**. No cloud backend, telemetry upload, or remote account system is implemented, and every core feature works 100% locally without Internet access.

Planned future optional ecosystem capabilities (only after local engine maturity and explicit owner approval):
- Community hardware compatibility database (built from voluntary, user-exported anonymized JSON profiles).
- Voluntary submission of anonymized benchmark reports.
- Community effect catalog.
- Palette and choreography sharing.
- Public comparative Matter performance dashboard.
- Hosted interactive documentation.
- Optional opt-in configuration sync.
- Complementary community tools.
