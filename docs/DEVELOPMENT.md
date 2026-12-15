# Development Guide (`DEVELOPMENT.md`)

## Repository Layout
- `custom_components/ai_music_lights/` — Home Assistant integration (`requirements: []`, pure Python 3.11+ stdlib).
- `www/` — Zero-dependency ES modules (`lumen-dsp-core.js`, `lumen-dsp-worklet.js`, `ai-music-lights-card.js`).
- `clients/linux_audio_bridge.py` — Standalone monitor-only PipeWire/PulseAudio DSP client.
- `benchmarks/` — Reproducible `run_baseline.py` and `lumen_bench.py` suites.
- `tests/` — Offline Python `unittest` (`test_ai_music_lights.py`) and Node test (`test_card_dsp.mjs`).

## Development Principles
1. Zero third-party pip or npm dependencies unless proven impossible in stdlib.
2. Maintain strict Python/JS parity between `lumen_dsp.py` and `www/lumen-dsp-core.js`.
3. Never weaken `PhotosensitiveGuard`, `PreemptionManager`, SSRF validators, or entity/cluster allowlists.
4. Never use `awk` in scripts or helpers.
5. Bump cache-busting query strings (`?v=X.Y.Z`) together across `const.py`, `manifest.json`, and `www/ai-music-lights-card.js`.
