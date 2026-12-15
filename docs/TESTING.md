# Testing Guide (`TESTING.md`)

## Automated Offline Verification Suite

Run all checks cleanly from the repository root (zero external pytest/npm test runners needed):

```bash
python3 -m unittest discover -s tests -v
node --check www/lumen-dsp-core.js && node --check www/lumen-dsp-worklet.js && node --check www/ai-music-lights-card.js
node --test tests/test_card_dsp.mjs
python3 benchmarks/run_baseline.py
python3 benchmarks/lumen_bench.py
```

## What Is Covered
- **Security & Auth:** Admin service/telemetry/export checks, `audio_allowed_users` least-privilege, replay sequence rejection, SSRF + DNS-rebinding rejection (Ollama + Matter WS), `NaN`/palette input fuzzing, monitor-only Linux capture fail-closed checks, and optional brightness/color damping on outgoing frames, plus cancellation of scene restores and calibration when NIX-SOC preempts.
- **Preemption & Concurrency:** Fail-closed missing/`unknown`/`unavailable` preemption, state mutex race prevention, generation fencing, in-flight RPC cancellation, stale-scene deletion, slow-bulb isolation, latest-wins mailbox after token bucket acquisition, circuit breaker.
- **DSP, Sync & Render:** 120/140 BPM tracking, FM vibrato zero-false-beat immunity, `0.9 s` silence hysteresis, Python-vs-JS parity, NTP min-delay clock offset & discontinuity recovery, OKLab gamut clipping, confidence-gated fallback, `delta_E` suppression, `FeatureMap` + `batched_device_commands`, `Groupcast` unicast fallback, firmware hash invalidation, `LumenStudio` i18n/wizard/export.
- **SQLite Recorder Health:** Verifies `0` volatile status sensor attributes and deduplicated HA state writes.
