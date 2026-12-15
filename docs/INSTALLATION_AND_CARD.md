# Installation, Configuration & Lovelace DSP Card Guide

## 1. Installing the Integration & Lovelace Card

1. Copy `custom_components/ai_music_lights/` into your Home Assistant `/config/custom_components/ai_music_lights/` directory.
2. Copy `www/ai-music-lights-card.js` into your Home Assistant `/config/www/ai-music-lights-card.js` directory.
3. Restart Home Assistant.
4. Go to **Settings -> Devices & Services -> Add Integration -> LumenForge (AI Music Lights)** (or import cleanly via `ai_music_lights:` in `configuration.yaml`).

### Configuration Options (UI ConfigFlow & OptionsFlow)

- **Matter Light Entities:** Select all smart lights to include in multi-role choreography.
- **Media Players & Sensors:** Select `media_player.*` entities and/or Home Assistant Companion `sensor.*_media_session` entities.
- **Security Alert Preemption Entities (Optional):** Select any `input_boolean` or `binary_sensor` security lighting alert entities so LumenForge yields instantaneously during active security alerts.
- **Global Matter Bridge Budget.** Tune `8–80 cmd/s` (default `40 cmd/s` for new configurations).
- **Photosensitive Guard.** Set the startup preference in integration options. The Advanced switch applies immediately for the current integration session. Upgraded installations retain their previous limiter by default.
- **Audio permissions.** Enter Home Assistant user IDs in `audio_allowed_users` for non-admin streaming. Replace any display names carried over from v3.2.
- **Restore Scene / Cinema Auto / Hard Blackout Opt-In / Local Ollama URL & Model:** Configurable live from **Configure** on the integration card.

---

## 2. Adding the Custom Lovelace Card

Add the resource (if not auto-loaded via `frontend.add_extra_js_url`) under **Settings -> Dashboards -> Resources**:
- **URL:** `/local/ai-music-lights-card.js?v=2.0.0`
- **Resource type:** `JavaScript Module`

Then add a manual card on any dashboard:

```yaml
type: custom:ai-music-lights-card
```

### Live Audio DSP Modes in the Card

- **PC / Tab Audio (No Mic):** Click and select your music browser tab or desktop audio output (check "Also share tab audio"). Works cleanly on ChromeOS and Linux/Windows browsers with the microphone completely off.
- **Phone / Room Mic (Local Only):** Uses local browser RAM FFT for speaker playback on mobile devices. An unmistakable red banner confirms local-only processing; tap **Stop Audio DSP** at any time to terminate immediately.

---

## 3. Optional Headless Linux Loopback Bridge

For headless Linux / Crostini desktops running PipeWire or PulseAudio (`parec` or `pw-cat`), `clients/linux_audio_bridge.py` captures the internal `@DEFAULT_MONITOR@` stream (zero microphone) and sends 6-float DSP frames over authenticated TLS WebSocket:

```bash
export HA_URL="https://your-home-assistant.example.ts.net:8443"
export HA_TOKEN="your_admin_long_lived_token"
python3 clients/linux_audio_bridge.py
```

*(Note: Non-loopback `http://` URLs are rejected to protect your token in transit.)*

---

## 4. Optional Local Ollama Sandboxed Container Note

If your Home Assistant container runs inside a network-isolated sandbox (such as rootless Podman `pasta`) that blocks `127.0.0.1:11434`, LumenForge automatically detects the isolation once on startup and operates at full speed using its deterministic psycho-acoustic track classifier. To enable Ollama LLM enrichment in `pasta`, expose `-T,11434` alongside your other local loopback forwards and restart Home Assistant.
