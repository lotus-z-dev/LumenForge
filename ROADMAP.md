# LumenForge Next Generation Roadmap

LumenForge is a privacy-first, local-first, scientifically benchmarked real-time music visualization and lighting engine for Home Assistant and Matter.

## Phase Status Overview (`v3.0.0` Local Reference Complete — Physical Optical Run Pending)

- **Phase 1 — Foundation (`v2.1.0-dev`, Offline Completed / Hardware `UNKNOWN`):** Security hardening (`PhotosensitiveGuard`, fail-closed NIX-SOC preemption, zero-mic Linux monitor bridge, SSRF-hardened opt-in Ollama, least-privilege WS audio), scheduler correctness (latest-wins after token bucket, deadlines, generations, per-bulb AIMD, P50/P95/P99/jitter), zero volatile Recorder writes.
- **Phase 2 — Audio Intelligence (`v2.2.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `LumenDSP` (`AudioWorklet`, dynamic SR Radix-2 FFT, 24-band Mel, causal anti-vibrato SuperFlux, `0.9 s` silence hysteresis) & `NeuralBeat` (autocorrelation + PLL `60–190 BPM`), Python/JS unified.
- **Phase 3 — Temporal Engine (`v2.3.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `LumenClock` NTP min-delay offset/drift estimation, 6-stage `LatencyBreakdown`, late-event protection, and `-250..+250 ms` user sync control.
- **Phase 4 — Adaptive Rendering (`v2.4.0-dev`, Offline Completed / Hardware `UNKNOWN`):** OKLab/OKLCH perceptual color space, gamut clipping, `VirtualCanvas`, confidence-gated calm fallback, `PredictiveTransitionOptimizer` (`delta_E < 0.015`, `0.1 s` MCU quantization).
- **Phase 5 — Matter Native Mode (`v2.5.0-dev`, Live Server Schema Verified / Optical Hardware `UNKNOWN`):** Verified live `matter-server/1.6.1 (matter.js/0.18.1)` Schema `15` and Tapo fw `1.3.0` capabilities; implemented least-privilege `MatterNativeBridge` (`batched_device_commands`, `FeatureMap` enforcement, automatic Universal fallback).
- **Phase 6 — Groupcast (`v2.6.0-dev`, Capability Discovery + Safe Unicast Fallback):** `MatterGroupManager` (`0x0004` / `0x003F` / `0x0065`), drift reconciliation, automatic unicast fallback, plus ready-to-review upstream Schema 16 proposal (`docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md`).
- **Phase 7 — `LumenBench` (`v2.7.0-dev`, Offline Completed / Photodiode Hardware `UNKNOWN`):** 6-architecture comparative harness separating `SIMULATED_OFFLINE`, `THEORETICAL_MODEL`, and `HARDWARE_REQUIRED`.
- **Phase 8 — Hardware & Adaptive Intelligence (`v2.8.0-dev`, Offline Completed / Hardware `UNKNOWN`):** `HardwareProfileRegistry` (firmware-hash invalidation + manual anonymized JSON export) and `LumenAdaptiveGovernor` (`eco`/`balanced`/`quality`/`adaptive`).
- **Phase 9 — Universal Experience / `LumenStudio` (`v2.9.0-dev`, Syntax/Helper Verified):** 3-tier UI (`Simple`, `Advanced`, `Laboratory`), 11-step setup wizard, EN/FR i18n, keyboard tablist accessibility, contextual errors, `prefers-reduced-motion`.
- **Phase 10 — Public Reference Release (`v3.0.0`, Current):** Complete bilingual user & engineering documentation, `hacs.json`, `sbom.spdx.json`, full Home Assistant Security Audit (`docs/SECURITY_AUDIT_v3.0.0.md`), 31 Python + 5 Node automated tests.

---

## Operational Governance & Continuity

- **Minimum-Libraries Security Rule:** `"requirements": []` enforced in `manifest.json`; all DSP, clock sync, OKLab rendering, and WebSocket clients run on pure stdlib and native Web Audio/DOM APIs.
- **Regular GitHub Synchronization:** Atomic phase commits + milestone tags (`checkpoint/phase1-foundation` through `checkpoint/phase10-v3.0.0`); `main` stays protected until explicit owner validation.
- **Continuous Per-Project `CONTEXTE.md` Handoffs:** Maintained continuously without secrets so any AI assistant can resume immediately.

---

## Future Optional Cloud Infrastructure — Deferred

All cloud features are strictly **deferred** and **optional**. Zero cloud backend, telemetry upload, or remote account system is implemented, and every core feature works 100% locally without Internet access:
- Community hardware compatibility database (built strictly from voluntary, user-exported anonymized JSON profiles).
- Voluntary submission of anonymized benchmark reports.
- Community effect, palette, and choreography catalog.
- Public comparative Matter performance dashboard.
- Hosted interactive documentation & optional opt-in config sync.
