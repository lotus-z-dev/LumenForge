# Threat Model (`THREAT_MODEL.md`)

| Threat Vector | Asset Protected | Control Implemented | Residual Risk / Status |
| :--- | :--- | :--- | :--- |
| **Rogue media track title / LLM prompt injection** | Ollama prompt integrity & HA stability | `sanitize_metadata()` strips delimiters/control chars; LLM output strictly schema-validated; zero shell/code execution; LLM never overrides BPM. | Low (Mitigated; LLM disabled by default). |
| **SSRF / DNS rebinding via Ollama or Matter URL** | Internal services & cloud metadata (`169.254.0.0/16`) | `is_safe_local_ollama_url` + `async_verify_host_resolution`; `is_safe_matter_server_url` + `async_verify_matter_host_resolution`; zero redirects. | Low (Mitigated; verified by unit test). |
| **Accidental room eavesdropping (Linux client)** | User household privacy | `select_pulse_monitor` (`.monitor` only) & `select_pipewire_sink` (`Audio/Sink` + `stream.capture.sink=true`); hard fail-closed error if missing. | Minimal (Hardware mute unaffected). |
| **Admin token theft on shared household device** | HA administrative control | Dedicated `audio_allowed_users` allowlist; non-admin users cannot call telemetry/diagnostics/services. | Low (HA user token still must stay protected). |
| **Audio WS spoofing / replay / flood** | Matter bridge & CPU | Per-session monotonic `seq` check, strict finite range & key validation, 20 Hz cap with beat latching. | Low. |
| **Security alert suppressed by light show** | Physical safety / NIX-SOC visual cue | Fail-closed `PreemptionManager`, mutex lock, generation fence, in-flight RPC cancel, `StopWithOnOff`, stale-scene deletion. | Low (Do not rely on LumenForge as sole security alarm). |
| **Photosensitive strobe hazard** | Occupant health | Optional command damping for brightness and color changes. Disable the show around people sensitive to flashes. | Actual risk depends on fixtures, patterns, and environment. |
