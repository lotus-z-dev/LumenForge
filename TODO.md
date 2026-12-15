# LumenForge Active TODO (`v3.0.0`)

## Completed Locally Across Phases 1–10 (Offline Simulated + Read-Only Live `nixcenter` Inspection)
- [x] **Phase 1 — Foundation:** `PhotosensitiveGuard`, fail-closed NIX-SOC preemption, latest-wins scheduler + AIMD + P50/P95/P99/jitter, zero volatile Recorder writes, SSRF-safe opt-in Ollama, monitor-only `linux_audio_bridge.py`, baseline harness.
- [x] **Phase 2 — Audio Intelligence:** Pure stdlib/ES `LumenDspEngine` + `NeuralBeat` + `AudioWorklet` + downbeat/beat latching.
- [x] **Phase 3 — Temporal Engine:** `LumenClock` NTP min-delay offset/drift, 6-stage `LatencyBreakdown`, `-250..+250 ms` user sync offset.
- [x] **Phase 4 — Adaptive Rendering:** `LumenRender` (OKLab/OKLCH, gamut clip, `VirtualCanvas`, 18 effects, confidence-gated calm fallback) + `LumenPredict`.
- [x] **Phase 5 — Matter Native Mode:** Inspected live `matter-server/1.6.1 (matter.js/0.18.1)` Schema `15` & HA `2026.12.2`; built least-privilege `MatterNativeBridge` with `batched_device_commands` & `FeatureMap` enforcement.
- [x] **Phase 6 — Groupcast:** Built `MatterGroupManager` + drift reconciliation + unicast fallback + `docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md`.
- [x] **Phase 7 — `LumenBench`:** Built 6-architecture comparative suite cleanly separating offline/theoretical vs physical optical measurements.
- [x] **Phase 8 — Hardware & Adaptive Intelligence:** Built `HardwareProfileRegistry` + manual anonymized JSON export + `LumenAdaptiveGovernor`.
- [x] **Phase 9 — `LumenStudio`:** Built 3-tier UI (`Simple`, `Advanced`, `Laboratory`), 11-step wizard, EN/FR i18n, a11y, `prefers-reduced-motion`.
- [x] **Phase 10 — Release & Security Audit:** `hacs.json`, `sbom.spdx.json`, full bilingual user & engineering docs, `docs/SECURITY_AUDIT_v3.0.0.md`, 31 Python + 5 Node tests passing.

## Next Pending Owner Actions (Live Environment)
- [ ] **GitHub Sync & Main Merge:** Review `feat/nextgen-phases-5-10`, push tags/branches, and merge into `main` when ready.
- [ ] **Live Hardware Validation (`nixcenter` + Tapo Bulbs):** Deploy validated branch to Home Assistant on `nixcenter`, measure real RTT/optical photodiode response vs WLED, and record non-simulated hardware numbers in `BENCHMARKS.md`.
- [ ] **Upstream Contribution (Optional, Requires Owner Approval):** Submit `docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md` after testing a minimal virtual `@matter/main` multicast reproduction.

## Future Optional Cloud Infrastructure — Deferred
- [ ] Community hardware compatibility database (voluntary anonymized JSON uploads).
- [ ] Voluntary anonymized benchmark portal & comparative Matter performance dashboard.
- [ ] Community effect, palette, and choreography sharing catalog.
- [ ] Hosted interactive documentation & optional opt-in config sync.
