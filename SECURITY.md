# Security Policy & Guarantees (`LumenForge v3.3.0`)

LumenForge is designed under **Zero-Trust**, **Deny by Default**, **Least Privilege**, **Fail Secure**, and **Data Minimization**.

---

## Core Security Guarantees

1. **Audio Privacy (Zero Raw Audio Storage or Upload):**
   - Browser audio is analyzed strictly inside client RAM (`AudioWorklet` / `AnalyserNode`). Only bounded numeric DSP telemetry floats (`0.0..1.0`, BPM, phase) travel over Home Assistant's authenticated WebSocket.
   - `clients/linux_audio_bridge.py` exclusively discovers verified output `.monitor` sources (`pactl`) or `Audio/Sink` nodes (`pw-dump` with `stream.capture.sink=true`). It **fails closed** rather than ever falling back to a microphone, and refuses non-loopback plaintext `http://` URLs.
2. **Minimum Supply-Chain Surface:**
   - `"requirements": []` in `custom_components/ai_music_lights/manifest.json`. Zero external Python pip or npm runtime dependencies ([sbom.spdx.json](sbom.spdx.json)).
3. **Fail-Closed Security Alert Preemption (NIX-SOC Compatible):**
   - If preemption entities are configured and any entity state is missing, `unknown`, `unavailable`, triggered, or incoherent, animations stop immediately (`StopWithOnOff`, generation bump, in-flight RPC cancel), and stale pre-alert light scenes are deleted rather than restored after an alert.
   - Installations without security preemption entities work normally with zero blocker.
4. **Optional Visual Damping.**
   - `PhotosensitiveGuard` limits rapid brightness and color commands when enabled. Fixture behavior and the viewing environment still determine the optical output. [Epilepsy Foundation](https://www.epilepsy.com/what-is-epilepsy/seizure-triggers/photosensitivity)
5. **Least-Privilege Auth & Matter Native Scoping:**
   - User-issued control actions through services or entities require an active administrator. Telemetry and diagnostics require an administrator.
   - Non-admin streaming users must be explicitly allowlisted by user ID in `audio_allowed_users`.
   - `MatterNativeBridge` maintains an explicit `allowed_targets` entity map and permits a fixed set of LevelControl and ColorControl commands without touching controller databases or fabric keys.
6. **SSRF & Prompt-Injection Defense:**
   - Optional local Ollama AI integration defaults to `disabled` (`False`), validates DNS resolution against loopback/local container IPs, disables HTTP redirects (`allow_redirects=False`), caps responses at `65536` bytes, sanitizes track titles, and treats LLM output as untrusted data.
   - Optional Matter server URLs reject public IPs, cloud metadata IPs (`169.254.0.0/16`), credentials/userinfo, and query strings.

---

## Reporting a Vulnerability

Please report security vulnerabilities **privately** to the project owner (`lotus-z-dev`) with reproduction steps and affected version instead of disclosing exploit details in a public issue.

Full static & architectural audit results are documented in [docs/SECURITY_AUDIT_v3.0.0.md](docs/SECURITY_AUDIT_v3.0.0.md).
