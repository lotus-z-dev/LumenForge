# Security Model (`SECURITY_MODEL.md`)

LumenForge enforces six foundational security pillars:

1. **Deny by Default & Least Privilege:**
   - HA service calls and telemetry/diagnostics WS commands require `user.is_admin`.
   - Non-admin audio clients require explicit opt-in in `audio_allowed_users`.
   - `MatterNativeBridge` allows ONLY configured `light_entities` and clusters `{0x0006, 0x0008, 0x0300}`.
   - Optional Ollama AI is `disabled` (`False`) by default.
2. **Fail Secure (NIX-SOC Preemption & Linux Bridge):**
   - Configured preemption sensors treat missing/`unknown`/`unavailable`/incoherent states as **preempted** (`PreemptionManager`), fence pending frames, issue `StopWithOnOff`, and delete stale pre-alert scenes (`skip_restore=True`).
   - `clients/linux_audio_bridge.py` fails closed with zero fallback if no verified `.monitor` / `Audio/Sink` exists.
3. **Defense in Depth Against SSRF & DNS Rebinding:**
   - `director.py` validates hostnames, loopback DNS IP resolution, safe port allowlist, `allow_redirects=False`, and `65536` byte reads.
   - `matter_native.py` validates local/private `ws(s)://` syntax AND pins DNS resolution (`async_verify_matter_host_resolution`) before opening sockets (blocking `169.254.0.0/16` metadata and public IPs).
4. **Zero XSS Surface:** Frontend DOM is constructed purely via `createElement` + `textContent`; zero dynamic HTML/eval.
5. **Non-Bypassable Health & Safety (`PhotosensitiveGuard`):** Global `<= 2.5 Hz` high-contrast ceiling applied inside `MatterHyperScheduler`.
6. **Zero Third-Party Supply Chain (`requirements: []`):** Verified in `sbom.spdx.json`.
