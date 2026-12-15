# Hardware Profiles (`lumen_hardware.py`) & Adaptive Governor (`lumen_adaptive.py`)

## Local Compatibility Matrix (`HardwareProfileRegistry`)
- Records per-bulb vendor, model, firmware version, transport (`wifi`/`thread`), `LevelControl` & `ColorControl` `FeatureMap` flags, group clusters, empirical P50/P95/jitter, and observed anomalies.
- **Automatic Firmware Invalidation:** Computes a SHA-256 fingerprint (`compute_hardware_hash`) over vendor, model, firmware, FeatureMaps, and clusters; firmware updates automatically invalidate stale capabilities/anomalies (`invalidations += 1`).
- **Manual Anonymized JSON Export Only:** `export_anonymized_json()` strips `entity_id`, `node_id`, IPs, friendly names, and fabric IDs. Zero automatic upload occurs (future optional community sharing remains deferred in `ROADMAP.md`).

## Dynamic Load Governor (`LumenAdaptiveGovernor`)
Adapts cadence smoothly across `eco`, `balanced`, `quality`, and `adaptive` profiles following strict priority order:
1. Security (**never** compromised — `security_intact == True` invariant)
2. System stability
3. Music synchronization
4. Visual smoothness
5. Artistic fidelity
6. Optional features (`Ollama` suspended first under CPU/RAM/lag pressure; minimal wakeups when idle).
