# Hardware, Matter & Audio Source Compatibility Matrix

## 1. Matter Server & Home Assistant Compatibility

| Platform / Component | Supported Versions | Empirically Verified | Notes |
| :--- | :--- | :--- | :--- |
| **Home Assistant** | `2024.12+` | `2026.12.2` (rootless Podman) | Universal Mode (`light.turn_on`) works on any HA installation. |
| **`matterjs-server`** | Schema `11–15+` (`matter.js/0.17+`–`0.18.1`) | `matter-server/1.6.1 (matter.js/0.18.1)` Schema `15` | `batched_device_commands` active on Schema `>= 14`; Schema `< 14` falls back cleanly to single invokes or Universal Mode. |

---

## 2. Smart Bulb Capability Tiers

| Bulb Type | Universal Mode | Matter Native Mode | Behavior |
| :--- | :--- | :--- | :--- |
| **Color + Transition Matter Bulbs** (e.g., Tapo Smart Multicolor Bulb fw `1.3.0`, `LevelControl FeatureMap=3`, `ColorControl FeatureMap=25`) | Yes | Yes (`batched_device_commands`) | Full OKLab/OKLCH palette, native `TransitionTime` hardware interpolation, HS + XY + CT support; `EnhancedHue` omitted automatically when `FeatureMap` bit 1 is `0`. |
| **XY-Only Color Matter Bulbs** | Yes | Yes (`MoveToColor`) | Uses exact CIE 1931 D65 `oklch_to_xy()` coordinates. |
| **Color Temperature (CT) Only Matter Bulbs** | Yes | Yes (`MoveToColorTemperature`) | Safe warm/cool Kelvin modulation + brightness pulse. |
| **Dimmable White Only** | Yes | Yes (`MoveToLevelWithOnOff`) | Clean `LevelControl` brightness envelope; skips all color packets. |
| **On/Off Switches & Relays** | Safe Excluded | Safe Excluded | Hardware relay protection (`RELAY_EXCLUSION`) prevents rapid mechanical clicking. |

> **Important Note on Matter Groups (`0x0004`) vs Matter 1.6.1 Groupcast (`0x0065`):**  
> Verified `matter-server/1.6.1` Schema `15` currently exposes per-node `device_command` / `batched_device_commands`, and Tapo fw `1.3.0` exposes `Groups` (`0x0004`) + `GroupKeyManagement` (`0x003F`) without `Groupcast` (`0x0065`). `MatterGroupManager` inspects these clusters automatically and falls back safely to synchronized parallel unicast until server multicast WebSocket APIs arrive ([docs/GROUPCAST.md](docs/GROUPCAST.md)).

---

## 3. Honest Audio Source Compatibility

No webpage can universally capture encrypted system/speaker audio from third-party devices. Here is what actually works:

| Source | Platform | Audio Quality & BPM Lock | Limitations |
| :--- | :--- | :--- | :--- |
| **Browser Tab Audio (`getDisplayMedia`)** | Desktop Chromium / Chrome / Edge | Excellent (`AudioWorklet` in RAM, zero mic noise) | Only captures audio from the shared browser tab (or desktop OS audio where Chromium supports it). **Unavailable on Android/iOS mobile browsers.** |
| **Local Microphone (`getUserMedia`)** | Desktop / Phone / Tablet (HTTPS) | Good in quiet/normal rooms | Requires HTTPS (`Tailscale` / local TLS). Picks up conversation noise; zero audio leaves RAM. |
| **Linux Monitor Bridge (`clients/linux_audio_bridge.py`)** | Linux / PipeWire / PulseAudio | Excellent (system output monitor, zero mic) | Linux desktop hosts only. Fails closed if no `.monitor` / `Audio/Sink` exists. |
| **Google Cast / Spotify Connect / Closed Smart Speakers** | Hardware Speakers | **Direct PCM Not Exposed** | Closed smart speakers do not expose raw PCM to Home Assistant or browsers; use **Room Mic** or play via desktop Chromium / Linux monitor. |
