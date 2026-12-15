# WebSocket, Service & Data API Reference (`API.md`)

## 1. Home Assistant Services (Admin Required)
- `ai_music_lights.enable` — Enables choreography engine.
- `ai_music_lights.disable` — Drains queues, stops native level transitions where supported, and discards the snapshot.
- `ai_music_lights.calibrate_lights` — Runs a bounded RTT probe across configured bulbs and updates local `HardwareProfileRegistry` P50/P95/jitter.
- `ai_music_lights.refresh_matter_nodes` — Re-runs read-only Matter node, `FeatureMap`, and Groupcast capability auto-discovery.
- `ai_music_lights.set_effect` — Switches to a current effect, with legacy effect IDs mapped to the closest current mode. Existing Home Assistant automations that call `select.select_option` with a retired option can use this action or a current option.

## 2. Home Assistant WebSocket Commands
- `ai_music_lights/audio_frame` (Admin or user ID in `audio_allowed_users`):
  - Bounded inputs: `bass`, `mid`, `high`, `energy` (`0..1`), `beat` (`bool`), `bpm` (`40..240`), `next_beat_ms` (`0..2000`), `source` (`tab|mic|linux`), optional `source_ts_ms`, `seq`, `session_id`, `confidence`, `beat_phase`, `downbeat`, `beat_in_bar`, `onset_strength`, `spectral_centroid`, `spectral_rolloff`, `harmonic_change`, `dominant_chroma`, `section_change`, `is_silent`, `loudness`. Extra keys are rejected.
- `ai_music_lights/telemetry` (`@require_admin`): Returns separated HA RTT P50/P95/P99, jitter, `actual_tx_rate_hz`, `effect_calc_hz`, clock snapshot, render optimizer metrics, Matter Native & Groupcast state, adaptive decision, and per-bulb stats.
- `ai_music_lights/export_diagnostics` (`@require_admin`): Returns anonymized hardware compatibility matrix (`export_anonymized_json`) + redacted summary for manual local download.

## 3. Matter Server WS Usage (`matter_native.py`)
- Validates local/private `ws(s)://` + DNS pinning, restricts dispatch to approved LevelControl and ColorControl commands on configured `light_entities`, emits `batched_device_commands` (`Schema >= 14`) when Level + Color both change or individual `device_command` calls otherwise.
