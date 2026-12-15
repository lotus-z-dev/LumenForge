# Comprehensive Home Assistant Security Audit Report (`LumenForge v3.0.0`)

- **Audit Date:** 2026-12-15
- **Target Scope:** Complete `LumenForge` codebase (`custom_components/ai_music_lights/`, `clients/`, `www/`, `benchmarks/`, `hacs.json`, `sbom.spdx.json`, `manifest.json`)
- **Evidence Basis:** Direct code inspection, static security scans, regression unit tests (`32` Python + `5` Node tests), and live read-only schema verification on the reference `nixcenter` Home Assistant `2026.12.2` / `matter-server/1.6.1` stack.

---

## 1. Executive Summary & Overall Verdict

- **Static & Architectural Audit Verdict (`v3.0.0`):** **PASS (2 Hardening Findings Identified & Remediated During Audit)**
- **Runtime Penetration / Physical Bulb Hardware Status:** **`UNKNOWN` (offline unit/mock verified; live bulb/HA runtime deployment pending owner authorization)**

During this pre-release audit, two defense-in-depth hardening gaps were discovered and patched immediately before tagging `v3.0.0`:
1. **Matter Server DNS Rebinding / Metadata SSRF Vector (`matter_native.py`):** `is_safe_matter_server_url()` validated literal private/loopback IP addresses statically, but `.local` / `.lan` / `.internal` hostnames were passed to `asyncio.open_connection()` without verifying resolved A/AAAA records at connect time — theoretically allowing DNS rebinding to `169.254.169.254` or a public WAN IP on a compromised LAN resolver. Control-character checks on `ws_url` and `server_sdk_version` were also tightened.
   - **Fix Applied:** Added `async_verify_matter_host_resolution()` using `socket.getaddrinfo()` + strict `ipaddress` validation (`is_loopback or is_private` and NOT `is_link_local / is_multicast / is_unspecified`), and bound non-TLS sockets directly to the verified IP. Control characters are stripped from `server_sdk_version`.
   - **Regression Test:** `test_security_audit_regressions_dns_rebinding_and_nan_validation` (PASS).
2. **Non-Finite Numeric & Palette Allowlist Input Validation (`__init__.py`):** `set_intensity()`, `set_speed()`, `set_matter_budget()` clamped values with `min`/`max` without rejecting `NaN`/`+/-inf`, and `set_palette_name()` did not check `PALETTE_OPTIONS`.
   - **Fix Applied:** Added explicit `math.isfinite()` guards on numeric setters and `palette_name in PALETTE_OPTIONS` allowlist check.
   - **Regression Test:** `test_security_audit_regressions_dns_rebinding_and_nan_validation` (PASS).

---

## 2. Detailed Control-by-Control Audit Matrix

| Security Domain | Controls Verified | Evidence / File Reference | Status |
| :--- | :--- | :--- | :--- |
| **1. Supply Chain & Zero Unvetted Deps** | `"requirements": []` in `manifest.json`; pure stdlib Python + native ES browser JS; SPDX SBOM provided; zero `awk`. | `manifest.json`, `sbom.spdx.json` | **PASS** |
| **2. Authentication & Least Privilege** | All HA services (`enable`, `disable`, `calibrate_lights`, `set_effect`) enforce `user.is_admin`. `ws_telemetry` and `ws_export_diagnostics` enforce `@websocket_api.require_admin`. `ws_audio_frame` enforces `is_authorized_audio_user` (admin OR explicit `audio_allowed_users`). | `__init__.py`, `audio_ws.py` | **PASS** |
| **3. XSS / Injection Resistance** | Static grep across `custom_components/`, `clients/`, `www/` confirms zero `eval()`, `exec()`, `subprocess(..., shell=True)`, `pickle.loads`, `yaml.load`, `innerHTML`, `outerHTML`, `document.write`, or `insertAdjacentHTML`. Card builds DOM exclusively via `createElement` + `textContent`. | Static scan + `www/ai-music-lights-card.js` | **PASS** |
| **4. Audio Privacy & Zero Mic Capture** | Browser audio analyzed exclusively in client RAM (`AudioWorklet` / `AnalyserNode`); WS allows strictly validated bounded scalar keys (`_ALLOWED_MSG_KEYS`) with replay/seq check. `linux_audio_bridge.py` requires `.monitor` or `Audio/Sink` + `stream.capture.sink=true`, fails closed if absent, and enforces `wss://` on non-loopback hosts. | `audio_ws.py`, `clients/linux_audio_bridge.py`, `www/lumen-dsp-worklet.js` | **PASS** |
| **5. SSRF & Prompt-Injection Defense** | Ollama opt-in (`False` default), DNS/IP loopback verified (`async_verify_host_resolution`), blocked HA/infra ports, `allow_redirects=False`, `65536` byte read cap, track sanitization. Matter Native validates `ws(s)://`, rejects credentials/queries/public/link-local IPs, and pins verified DNS IP. | `director.py`, `matter_native.py` | **PASS** |
| **6. Matter Controller Least Privilege** | `MatterNativeBridge` never reads controller LevelDB/SQLite files or fabric keys; allows ONLY explicitly configured `light_entities` and lighting clusters `{0x0006, 0x0008, 0x0300}`; `MatterGroupManager` restricts `Groups` IDs to `0x0001..0xFEFF`. | `matter_native.py`, `matter_groupcast.py` | **PASS** |
| **7. Fail-Closed Safety & Photosensitive Guard** | `PhotosensitiveGuard` sits inside dispatch path (`<= 2.5 Hz` high-contrast ceiling) and cannot be disabled by effects or `quality` profile (`LumenAdaptiveGovernor.security_intact` always `True`). `PreemptionManager` fails closed on missing/`unknown`/`unavailable`/incoherent states, fences in-flight RPCs, invokes `StopWithOnOff`, and deletes stale pre-alert scenes. | `lumen_guard.py`, `preemption.py`, `scheduler.py`, `lumen_adaptive.py` | **PASS** |
| **8. Bounded Memory & Recorder Protection** | Single-slot `_LatestMailbox`, fixed `deque(maxlen=...)` rings, zero unbounded background tasks, zero volatile attributes on `sensor.ai_music_lights_status`, deduplicated HA entity state writes (`0` steady-state Recorder writes). | `scheduler.py`, `sensor.py`, `lumen_dsp.py`, `lumen_clock.py` | **PASS** |
| **9. Secrets & Confidentiality Scan** | Zero secrets, tokens, fabric IDs, controller IDs, personal entity names, private keys, or container mount paths in repository source or git history delta. | `grep` leak scan | **PASS** |
