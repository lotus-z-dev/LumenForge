# LumenForge Active TODO

## Phase 1–4 — Completed Offline on `feat/nextgen-phases-2-4` (`v2.4.0-dev`, awaiting owner hardware test)
- [x] **Phase 1 — Foundation:** Centralized `PhotosensitiveGuard` (`<= 2.5 Hz`), fail-closed NIX-SOC preemption + generation fence, latest-wins scheduler after token bucket + per-bulb AIMD + P50/P95/P99/jitter, honest telemetry, zero volatile Recorder attributes, SSRF-safe opt-in Ollama, least-privilege WS auth + monitor-only Linux bridge, generic entities/UI, offline simulated baseline harness.
- [x] **Phase 2 — Audio Intelligence:** `LumenDSP` + `NeuralBeat` (zero third-party libs, `AudioWorklet` + Linux unified DSP, 24-band Mel, causal SuperFlux vibrato immunity, `0.9 s` silence gating, downbeat/beat latching).
- [x] **Phase 3 — Temporal Engine:** `LumenClock` NTP min-delay offset & drift estimator, 6-stage `LatencyBreakdown`, late-event rejection, accessible `Music Sync Offset` control (`-250..+250 ms`).
- [x] **Phase 4 — Adaptive Rendering:** OKLab/OKLCH perceptual color engine + gamut clipping + `VirtualCanvas`, confidence-gated calm fallback, `PredictiveTransitionOptimizer` (`delta_E < 0.015` suppression + `0.1 s` Matter hardware transition quantization), 18 musical effects under non-bypassable `PhotosensitiveGuard`.

## Operational Governance & Continuity Requirements
- [x] Minimum-libraries policy strictly enforced (`"requirements": []`, zero unvetted external runtime packages).
- [x] Continuous per-project `CONTEXTE.md` updates and milestone tags (`backup/v2.0.0-pre-nextgen`, `checkpoint/phase1-foundation` through `checkpoint/phase4-render`).
- [ ] **GitHub Push (Milestone Sync):** Push `feat/nextgen-phases-2-4` and tags from `crostini-brya` (container lacks GitHub SSH host-key verification).
- [ ] **Phase 5 Gate (Pending Owner & Tailnet):** Inspect live `matterjs-server` and Home Assistant versions on `nixcenter` and evaluate `matterjs-server` upgrade for Matter Groupcast / Groups support.

## Upcoming Phases
- [ ] **Hardware Validation (Pending Owner):** Test `feat/nextgen-phases-2-4` against real Home Assistant + `matterjs-server` + physical Matter bulbs.
- [ ] **Phase 5 (Matter Native Mode):** Implement least-privilege `batched_device_commands` bridge after inspecting live `matterjs-server` version/schema on `nixcenter`.
- [ ] **Phase 6 (Groupcast):** Matter 1.6.1 Groupcast discovery, unicast fallback, upstream PR proposal if needed.
- [ ] **Phase 7-10:** `LumenBench` optical/hardware WLED comparison, `LumenHardware`, `LumenAdaptive`, `LumenStudio` 3-tier UI + wizard, complete bilingual user & engineering docs, HACS + SBOM.

## Future Optional Cloud Infrastructure — Deferred
- [ ] Community hardware compatibility database (voluntary anonymized JSON uploads).
- [ ] Voluntary anonymized benchmark submission portal & Matter performance leaderboard.
- [ ] Community effect, palette, and choreography sharing catalog.
- [ ] Hosted interactive documentation & optional config sync.
