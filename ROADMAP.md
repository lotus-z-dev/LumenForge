# LumenForge Next Generation Roadmap

LumenForge is evolving into a privacy-first, local-first, scientifically benchmarked real-time music visualization and lighting engine for Matter.

## Phase Status Overview

- **Phase 1 — Foundation (`v2.1.0-dev`, Offline Completed / Hardware `UNKNOWN`):** Security hardening (fail-closed NIX-SOC preemption, zero-accidental-mic Linux monitor bridge, SSRF-hardened opt-in Ollama, least-privilege audio ingestion, centralized `PhotosensitiveGuard`), scheduler correctness (latest-wins after token bucket, deadlines, generations, per-bulb AIMD, P50/P95/P99/jitter), honest telemetry, zero volatile Recorder writes, offline simulated baseline harness.
- **Phase 2 — Audio Intelligence (`v2.2.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `LumenDSP` (`AudioWorklet`, dynamic sample-rate Radix-2 FFT, 24-band Mel filterbanks, causal SuperFlux lag-window max filter, noise floor, `0.9 s` silence detection) and `NeuralBeat` (causal autocorrelation comb + PLL beat/tempo/phase/downbeat tracking + confidence scoring), algorithmically unified across browser and Linux with zero third-party libraries.
- **Phase 3 — Temporal Engine (`v2.3.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `LumenClock` monotonic shared reference, NTP min-delay offset/drift estimation, per-stage latency decomposition, late-event protection, and accessible user sync controls (`-250..+250 ms`).
- **Phase 4 — Adaptive Rendering (`v2.4.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `LumenRender` & `LumenPredict` (exact OKLab/OKLCH perceptual color space, gamut clipping, `VirtualCanvas`, confidence-gated calm fallback, `0.1 s` quantized native hardware MCU transitions, imperceptible delta-E suppression, musical-clock choreography).
- **Phase 5 — Matter Native Mode (`v2.5.0-dev`, Gate: Live `matterjs-server` Version Check):** Universal / Matter Native / Research modes, least-privilege intermediary for `matterjs-server` (`batched_device_commands`, `LevelControl`, `ColorControl`, `FeatureMap`).
- **Phase 6 — Groupcast (`v2.6.0-dev`):** Matter 1.6.1 / `matter.js` Groupcast capability discovery, safe group/key management via standard Matter primitives, automatic unicast fallback, and upstream proposals where server APIs lag.
- **Phase 7 — LumenBench (`v2.7.0-dev`):** Reproducible scientific benchmarking suite (audio-to-light latency, inter-light skew, optical measurements, Recorder growth, WLED Audio Reactive comparison).
- **Phase 8 — Hardware & Adaptive Intelligence (`v2.8.0-dev`):** `LumenHardware` local compatibility matrix + manual anonymized JSON export, and `LumenAdaptive` (`Eco`, `Balanced`, `Quality`, `Adaptive`) resource/load governor.
- **Phase 9 — Universal Experience / LumenStudio (`v2.9.0-dev`):** Simple / Advanced / Laboratory UI modes, 11-step setup wizard, accessibility, EN/FR i18n, `prefers-reduced-motion`.
- **Phase 10 — Public Reference Release (`v3.0.0`):** Complete user & engineering documentation, HACS packaging, SBOM, release signing, reproducible public benchmarks.

---

## Operational Governance & Continuity

- **Minimum-Libraries Security Rule:** Every third-party runtime dependency is treated as a supply-chain risk. `manifest.json` keeps `"requirements": []`; core DSP, temporal synchronization, perceptual color math, and RFC 6455 TLS transport run on pure Python stdlib and pure ES browser modules (`AudioWorklet`).
- **Regular GitHub Synchronization:** Every completed phase is committed atomically, tagged cleanly (`checkpoint/phase*`), and pushed to GitHub on its feature branch after each milestone (`main` never receives unvalidated force or auto-pushes without explicit owner approval).
- **Continuous Per-Project `CONTEXTE.md` Handoffs:** `CONTEXTE.md` at the repository root (plus the workspace index) is kept strictly up to date and secret-free after every phase so any AI assistant can resume immediately with exact commits, tags, tests, and hardware verification boundaries.
- **Mandatory Phase 5 Gate:** Before implementing Phase 5 (`Matter Native Mode`), inspect live `matterjs-server` and Home Assistant versions on `nixcenter` with the owner to assess upgrading `matterjs-server` for Matter Groupcast / Groups cluster support.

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
