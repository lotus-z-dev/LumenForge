# Changelog

## `v3.1.0` (2026-12-15) — Plug-and-Play Matter Native Auto-Discovery & Live Calibration Sync

- Added automatic Home Assistant Matter registry mapping (`parse_matter_entity_address`, extracting `node_id` & `endpoint_id` strictly without retaining fabric IDs) and automatic local/private WS URL discovery from Home Assistant's built-in `matter` integration (`discover_matter_ws_url_from_hass`).
- Added live `matterjs-server` `get_nodes` parser (`parse_matter_node_attributes`, `detect_node_transport`) automatically populating `MatterNativeBridge` (`batched_device_commands` + `FeatureMap`), `HardwareProfileRegistry`, and `MatterGroupManager`.
- Wired non-blocking startup auto-discovery (`async_discover_matter_targets`), automatic sync of empirical 3s calibration `P50/P95/jitter` into `HardwareProfileRegistry`, and admin-only service `ai_music_lights.refresh_matter_nodes`.

## `v3.0.0` (2026-12-15) — LumenForge Next Generation Reference Release

All 10 roadmap phases implemented modularly with zero third-party runtime packages (`"requirements": []`):

- **Phase 1 — Foundation (`v2.1.0-dev`):**
  - Added centralized non-bypassable `PhotosensitiveGuard` (`<= 2.5 Hz` high-contrast transition ceiling).
  - Hardened `PreemptionManager` with strict fail-closed handling on missing/`unknown`/`unavailable`/incoherent security states, in-flight RPC cancellation fence, and stale-scene restore blocking after alerts.
  - Refactored `MatterHyperScheduler` so `latest-wins` mailboxes are popped *after* acquiring global token bucket airtime, adding explicit deadlines, generation/session fencing, true per-bulb AIMD pacing, empirical P50/P95/P99 & jitter metrics, and slow-bulb isolation.
  - Separated honest metrics (`effect_calc_hz` vs `actual_tx_rate_hz` vs `ha_call_latency_p50_ms`) and eliminated volatile Recorder attributes.
  - Hardened `AiLightingDirector` (opt-in `ollama_enabled=False` default, DNS/loopback SSRF validation, `allow_redirects=False`, 64 KiB cap) and `linux_audio_bridge.py` (strict monitor-only discovery, zero mic fallback, stdlib RFC 6455 TLS WS client).
- **Phase 2 — Audio Intelligence (`v2.2.0-dev`):**
  - Added unified pure Python/JS `LumenDspEngine` + `NeuralBeat` (precomputed Hann/Radix-2 FFT, 24-band log-Mel filterbanks, causal multi-frame SuperFlux anti-vibrato onset detection, 12-bin Chroma harmonic novelty, structural section novelty, adaptive noise floor + `0.9 s` silence hysteresis, causal autocorrelation comb + PLL `60–190 BPM`).
  - Added off-main-thread `AudioWorkletProcessor` (`www/lumen-dsp-worklet.js`) with seamless `AnalyserNode` fallback, plus zero-loss `beat` & `downbeat` latching in `AudioFrameStore`.
- **Phase 3 — Temporal Engine (`v2.3.0-dev`):**
  - Added `LumenClock` (NTP minimum-delay clock offset & ppm drift estimator, discontinuity/silence/session resets, late-event drop `> 250 ms`, 6-stage `LatencyBreakdown`, and `AiMusicLightsSyncOffsetNumber` `-250..+250 ms`).
- **Phase 4 — Adaptive Rendering (`v2.4.0-dev`):**
  - Added `LumenRender` (exact OKLab/OKLCH perceptual color space, binary-search sRGB gamut clipping, CIE xy conversion, `VirtualCanvas`, 18 musical-clock effects, confidence-gated gentle calm fallback) and `LumenPredict` (`delta_E < 0.015` suppression + `0.1 s` Matter hardware transition quantization).
- **Phase 5 — Matter Native Mode (`v2.5.0-dev`):**
  - Verified live `matter-server/1.6.1 (matter.js/0.18.1)` Schema `15` capabilities and commercial Matter bulb `FeatureMap` flags (`LevelControl=3`, `ColorControl=25`).
  - Added `MatterNativeBridge` with strict least-privilege target/cluster allowlist (`{0x0006, 0x0008, 0x0300}`), atomic `batched_device_commands`, `FeatureMap` enforcement, local/private WS SSRF guard, `StopWithOnOff` preemption halt, and automatic Universal Mode fallback.
- **Phase 6 — Matter Groupcast (`v2.6.0-dev`):**
  - Added `MatterGroupManager` (`Groups` `0x0004`, `GroupKeyManagement` `0x003F`, `Groupcast` `0x0065` capability inspection, drift reconciliation, automatic unicast fallback) and `docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md`.
- **Phase 7 — `LumenBench` (`v2.7.0-dev`):**
  - Added multi-architecture offline comparison benchmark suite (`benchmarks/lumen_bench.py`) separating `SIMULATED_OFFLINE`, `THEORETICAL_MODEL`, and `HARDWARE_REQUIRED_UNKNOWN`.
- **Phase 8 — Hardware & Adaptive Intelligence (`v2.8.0-dev`):**
  - Added `HardwareProfileRegistry` (auto-invalidation on firmware/FeatureMap change + manual anonymized JSON export) and `LumenAdaptiveGovernor` (`eco`/`balanced`/`quality`/`adaptive` shedding optional AI first while preserving security).
- **Phase 9 — `LumenStudio` (`v2.9.0-dev`):**
  - Added 3-tier UI (`Simple`, `Advanced`, `Laboratory`), 11-step interactive Setup Wizard, EN/FR i18n, keyboard tablist accessibility, contextual errors, `prefers-reduced-motion`, and anonymized diagnostics download.
- **Phase 10 — Public Reference Release (`v3.0.0`):**
  - Added `hacs.json`, `sbom.spdx.json`, full bilingual user & engineering docs, Home Assistant Security Audit (`docs/SECURITY_AUDIT_v3.0.0.md`), and expanded offline test coverage (31 Python + 5 Node tests).
