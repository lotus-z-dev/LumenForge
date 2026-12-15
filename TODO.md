# LumenForge Active TODO

## Phase 1 — Foundation (Completed on `feat/nextgen-phase1-foundation`, awaiting owner merge/hardware validation)
- [x] Centralized non-bypassable `PhotosensitiveGuard` (`<= 2.5 Hz` high-contrast ceiling).
- [x] Fail-closed NIX-SOC preemption + generation fence + in-flight RPC cancellation + stale-scene restore prevention.
- [x] Scheduler refactor: latest-wins mailbox popped after token bucket, deadlines, per-bulb true AIMD, P50/P95/P99 & jitter, slow-bulb isolation, bounded calibration calls.
- [x] Honest telemetry separation & zero volatile SQLite Recorder attributes.
- [x] Strict SSRF + explicit opt-in (`ollama_enabled=False` default) + bounded response reads in `AiLightingDirector`.
- [x] Least-privilege WebSocket audio auth (`audio_allowed_users`) + zero-loss beat latching + replay protection.
- [x] Strict monitor-only `clients/linux_audio_bridge.py` (never captures microphone; zero external pip deps).
- [x] Generic zone/media naming, dynamic card entity discovery, sample-rate-aware FFT, multi-bin spectral flux, explicit UI error banners.
- [x] Offline simulated baseline benchmark harness (`benchmarks/run_baseline.py`).

## Upcoming Phases
- [ ] **Hardware Validation (Pending Owner):** Test `feat/nextgen-phase1-foundation` against real Home Assistant + `matterjs-server` + physical Matter bulbs and record real hardware baseline.
- [ ] **Phase 2 (Audio Intelligence):** `AudioWorklet` DSP engine, Mel bands, causal SuperFlux + PLL beat/tempo tracking + confidence gating.
- [ ] **Phase 3 (Temporal Engine):** `LumenClock` drift/offset calibration and stage-by-stage latency compensation.
- [ ] **Phase 4 (Adaptive Rendering):** OKLab/OKLCH perceptual rendering, virtual canvas, native transition optimization.
- [ ] **Phase 5 (Matter Native Mode):** Inspect live `matterjs-server` WebSocket schema on `nixcenter` and implement least-privilege `batched_device_commands` bridge.
- [ ] **Phase 6 (Groupcast):** Matter 1.6.1 Groupcast discovery, unicast fallback, upstream PR proposal if needed.
- [ ] **Phase 7-10:** `LumenBench` optical/hardware WLED comparison, `LumenHardware`, `LumenAdaptive`, `LumenStudio` 3-tier UI + wizard, complete bilingual user & engineering docs, HACS + SBOM.

## Future Optional Cloud Infrastructure — Deferred
- [ ] Community hardware compatibility database (voluntary anonymized JSON uploads).
- [ ] Voluntary anonymized benchmark submission portal & Matter performance leaderboard.
- [ ] Community effect, palette, and choreography sharing catalog.
- [ ] Hosted interactive documentation & optional config sync.
