# Security & Privacy Architecture

LumenForge is built on a **Zero-Trust, Zero-Cloud, Privacy-First** model proving that strict security and high real-time performance reinforce each other.

---

## 1. Zero Audio Upload & In-Browser DSP

When using live audio sync (`www/ai-music-lights-card.js`):
- **PC / Chromebook Tab Audio (Zero Mic):** Uses `navigator.mediaDevices.getDisplayMedia({ audio: true, video: true })` and **immediately stops and removes all video tracks**. The microphone stays completely closed and no screen frames are captured.
- **Opt-In Room Microphone:** Requires explicit user interaction, displays an unmistakable red banner (`MICROPHONE ACTIVE — 100% LOCAL BROWSER RAM DSP`), and exposes an immediate Stop button.
- **Local RAM Processing Only:** The 2048-point FFT, spectral flux beat detector, and BPM estimator execute strictly inside the browser's `AudioContext`. **Zero raw audio samples ever leave your device.**
- **Minimal Telemetry:** Only 6 bounded floating-point scalars (`bass`, `mid`, `high`, `energy`, `bpm`, `next_beat_ms`), a `beat` boolean, and `source` (`tab|mic|linux`) travel over Home Assistant's already-authenticated TLS/Tailscale WebSocket.

## 2. Authenticated WebSocket, Strict Bounds & Rate Caps (`audio_ws.py`)

- Audio streaming is available to authenticated Home Assistant administrators and active accounts explicitly allowlisted by user ID. Telemetry and diagnostics require an administrator.
- All numeric fields reject `NaN`/`Infinity` and are strictly clamped (`0.0..1.0` for band energies, `40..240` for BPM, `0..2000` for `next_beat_ms`).
- Audio-store acceptance and choreography wakeups are bounded at `20 Hz`. Beat and downbeat flags can latch between accepted frames. Accepted audio expires after `2.5 s` without a fresh frame. Sequenced clients are checked against a bounded cache keyed by user ID and session ID.

## 3. Hardened Local AI Director (`director.py`, `config_flow.py`)

- **Ollama endpoint:** Plain HTTP is allowed only on verified loopback. The container host `host.containers.internal` requires HTTPS with a certificate trusted by Home Assistant and valid for that name. Requests still use an allowed port, disallow redirects, and have strict timeouts (`3s` probe, `15s` generate). An incompatible stored endpoint leaves the deterministic director active.
- **Prompt-Injection Defense:** External track titles and artist names are untrusted input. `sanitize_metadata()` applies Unicode `NFKC` normalization, strips control/invisible characters (`Cc`, `Cf`) and delimiter tokens, caps length (`80` chars), and isolates metadata inside `json.dumps(..., ensure_ascii=True)`. LLM responses must pass strict JSON schema clamping before affecting any light.
- **Anti-DoS & Resource Caps:** Protected by `asyncio.Semaphore(1)`, a 256-entry LRU cache, `20s` cooldown, `30/hour` rolling limit, 3-failure circuit breaker (`600s` backoff), automatic pause during `03:30–05:30` maintenance windows, and instant `t=0 ms` deterministic fallback when Ollama is unreachable or isolated.

## 4. Hardware Protection & Security Alert Preemption (`capabilities.py`, `preemption.py`)

- **Native Matter endpoint:** Plain `ws://` is allowed only on verified loopback. Other allowed local and private hosts require `wss://` with a certificate trusted by Home Assistant and valid for the configured host. An explicit LumenForge URL takes precedence over discovery. An incompatible endpoint leaves the integration on Universal mode through Home Assistant.
- **Relay & NVRAM Protection:** Plain `onoff`-only switches are automatically excluded from fast strobe/pulse effects to prevent mechanical relay wear. Smart LEDs default to electronic PWM (`1%–100%`) modulation rather than hard power cycling unless explicitly opted in.
- **Security Alert Preemption:** Any configured `input_boolean` or `binary_sensor` security alert entity turning `on` drains all Matter queues in `<10 ms` and prevents LumenForge from overwriting or restoring scenes until the security alert clears. All preemption and session-snapshot transitions are serialized via `asyncio.Lock` to eliminate async race conditions.
- **Admin-Protected Services:** `enable`, `disable`, `calibrate_lights`, and `set_effect` require either internal HA automation context or an authenticated administrator.
