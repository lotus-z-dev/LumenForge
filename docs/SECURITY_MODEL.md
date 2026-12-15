# Security Model (`SECURITY_MODEL.md`)

LumenForge enforces six foundational security pillars:

1. **Deny by Default & Least Privilege:**
   - LumenForge entity controls and integration services require an active admin for user-issued actions. Telemetry and diagnostics require an admin.
   - Non-admin audio clients require explicit opt-in by user ID in `audio_allowed_users`.
   - `MatterNativeBridge` permits specific LevelControl and ColorControl commands on configured `light_entities`.
   - Optional Ollama AI is `disabled` (`False`) by default.
2. **Fail Secure (NIX-SOC Preemption & Linux Bridge):**
   - Configured preemption sensors treat missing/`unknown`/`unavailable`/incoherent states as **preempted** (`PreemptionManager`), fence pending frames, issue `StopWithOnOff`, and delete stale pre-alert scenes (`skip_restore=True`).
   - `clients/linux_audio_bridge.py` fails closed with zero fallback if no verified `.monitor` / `Audio/Sink` exists.
3. **Defense in Depth Against SSRF & DNS Rebinding:**
   - `director.py` validates hostnames and ports, pins approved DNS results for HTTP(S), and enforces `allow_redirects=False`, and `65536` byte reads.
   - `matter_native.py` validates local/private `ws(s)://` syntax AND pins DNS resolution (`async_verify_matter_host_resolution`) before opening sockets (blocking `169.254.0.0/16` metadata and public IPs).
4. **Zero XSS Surface:** Frontend DOM is constructed purely via `createElement` + `textContent`; zero dynamic HTML/eval.
5. **Optional visual damping.** `PhotosensitiveGuard` dampens rapid contrast and color commands when enabled. Its switch is independent of NIX-SOC and authorization.
6. **Zero Third-Party Supply Chain (`requirements: []`):** Verified in `sbom.spdx.json`.
