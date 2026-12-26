# LumenForge Complete User Guide (`v3.0.0`)

Welcome! You do **not** need to know anything about Matter clusters, digital signal processing (DSP), Linux, or coding to use LumenForge. This guide walks you through installation, daily use, every setting, audio source limitations, backup, and safe removal.

---

For **Room Relay** and other spatial shows, assign the selected lights or their devices to Home Assistant **Areas**, such as Entry or Living Room. An entity's own area takes priority over its device's area. Unassigned lights play as individual steps. LumenStudio's Advanced view shows the number of rooms and unassigned lights. [Home Assistant Areas](https://www.home-assistant.io/docs/organizing/areas/)

## 1. What LumenForge Does (In Plain Words)

Traditional music light controllers fire rapid bursts of raw commands at every bulb, clogging encrypted Wi-Fi/Thread smart bulbs and making lights stutter.

LumenForge listens to music **100% locally in your browser or Linux computer RAM**, finds the beat, chooses colors tailored to human eyes (**OKLab**), strips out invisible color jitter, and hands smooth transition instructions to the microchip already inside each Matter bulb.

- **Works with zero cloud & zero Internet.**
- **Works without any AI/LLM** (Ollama is strictly optional).
- **Photosensitive Guard** dampens rapid brightness and color commands when enabled. Effects can still flash. Keep shows off around people sensitive to flashes. [Epilepsy Foundation](https://www.epilepsy.com/what-is-epilepsy/seizure-triggers/photosensitivity)
- **NIX-SOC** interrupts the show independently when a configured security sensor signals an alert.

---

## 2. Installation

### Option A — HACS (Custom Repository)
1. Open **HACS -> Integrations -> Custom repositories** (3 dots top right).
2. Repository URL: `https://github.com/lotus-z-dev/LumenForge` · Type: **Integration**.
3. Download **LumenForge** and restart Home Assistant.

### Option B — Manual Copy
1. Copy `custom_components/ai_music_lights/` into Home Assistant's `/config/custom_components/ai_music_lights/`.
2. Copy `www/ai-music-lights-card.js`, `www/lumen-dsp-core.js`, and `www/lumen-dsp-worklet.js` into `/config/www/`.
3. Restart Home Assistant.

---

## 3. First-Time Setup & 11-Step Wizard

1. Go to **Settings -> Devices & Services -> Add Integration -> LumenForge**.
2. Select your **Matter Light Entities** and optional **Media Players**.
3. Add dashboard card `type: custom:ai-music-lights-card` (**LumenStudio**).
4. Click the **Setup Wizard** tab and step through the 11 guided screens:
   - Press **Calibrate 3s** once so LumenForge learns how fast each bulb responds.
   - Start your audio source (**PC / Tab Audio** on desktop Chromium or **Room Mic (Local Only)** on mobile/tablet).

---

## 4. Every Setting Explained Simply

Use LumenStudio’s **Effects** tab to choose a show, palette, brightness, brightness
contrast, and speed. Brightness sets the output scale. Contrast changes the distance
between dim and bright moments. At zero contrast, colors can still move at a steady
level. **Hypnotic Spiral** uses a slowly moving focus and breathing fades.
**Room Relay** cycles each Home Assistant room and uses synchronized color and level
changes when all lights share a room. **Drum Section** alternates percussion accents.

| Setting | What It Does | Why It Exists | Recommended Default | When to Change | Consequences If Extreme | How to Reset |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Master Switch (`Start / Stop`)** | Turns music lighting on or off cleanly. | Lets you freeze animations anytime without removing the integration. | `On` when listening | Turn `Off` for normal room lighting. | Turning `Off` restores your previous light scene (unless preempted by security alert). | Toggle back `On`. |
| **Live Show Mode** | Runs effects immediately even when no media player says "playing". | Useful for testing effects or ambient room mood without music. | `Off` | Turn `On` when using external speakers without telemetry. | Lights stay animated continuously until turned `Off`. | Toggle `Off`. |
| **Effect / Mood** | Picks choreography style (`Ambient Flow`, `Aurora`, `Harmonic Flow`, `Color Waves`, etc.). | Different music genres suit calm fades vs beat accents. | `ai_director` (Auto Mood) | Pick `Aurora`/`Chill` for acoustic/relaxing, `Bass Smooth`/`Concert Drop` for electronic. | Fast modes can produce bright or rapidly changing light. | Select `ai_director`. |
| **Palette** | Overrides the automatic track palette (`aurora`, `cyberpunk`, `inferno`, etc.). | Lets you match room decor or personal taste. | `ai_auto` | Whenever you want fixed room colors. | Pure cosmetic choice; safe at all times. | Select `ai_auto`. |
| **Intensity (`%`)** | Master brightness ceiling (`10–100%`). | Keeps evening sessions comfortable in darker rooms. | `95%` | Lower to `40–60%` at night. | Very low values (`10%`) reduce dynamic contrast between beat and sustain. | Click **Reset Defaults** (`95%`). |
| **Speed (`x`)** | Tempo multiplier (`0.5x–2.5x`) for non-beat drift. | Fine-tunes how briskly ambient waves travel across your room. | `1.0x` | Raise to `1.3x` for lively mixes, `0.7x` for calm ambient. | High speed increases Matter message rate (clipped safely by AIMD/budget). | Click **Reset Defaults** (`1.0x`). |
| **Photosensitive Guard** | Dampens rapid brightness and color commands when enabled. | Reduce abrupt changes across effects. | Off for new entries. Existing entries keep it on. | Use the Advanced switch for the current session. | Lamps and rooms can still produce flashes. | Set the startup preference in integration options. |
| **Matter Budget (`cmd/s`)** | Scheduler budget (`8–80 cmd/s`) sent toward your Matter bridge. | Prevents overwhelming Wi-Fi/Thread routers on large bulb groups. | `40 cmd/s` | Lower to `14–18` on older Wi-Fi routers or Thread-only networks; raise to `35` on wired Matter LANs with 8+ Wi-Fi bulbs. | Too high may cause latency spikes (`P95 > 150 ms`); too low slows multi-bulb waves. | Integration options → `40`. |
| **Music Sync (`ms`)** | Shifts light timing (`-250` to `+250 ms`). | Compensates wireless speaker/Bluetooth/room travel delay. | `0 ms` | **Lights seem ahead of music -> move `+` (right).** **Lights seem behind music -> move `-` (left).** | Too extreme shifts beat phase off-rhythm. | Click **Reset Defaults** (`0 ms`). |
| **Performance Profile** | Chooses `eco`, `balanced`, `quality`, or `adaptive`. | Balances visual cadence vs server CPU/RAM. | `adaptive` | Use `eco` on low-power Raspberry Pi / SBC hosts. | None ever weakens security or photosensitive protection! | Click **Reset Defaults** (`adaptive`). |
| **Transport Mode** | Chooses `auto`, `universal`, `matter_native`, or `research`. | Enables direct `batched_device_commands` with a compatible Matter server endpoint. | `auto` | Use `wss://` with a trusted certificate outside loopback. Plain `ws://` is allowed only on loopback. | Falls back to Universal Mode if the connection is unavailable. | Set back to `auto`. |
| **Security Guard** | Preempts animations on configured security binary sensors. | Keeps NIX-SOC or alarm alerts visible immediately (`< 10 ms` fence). | `On` | Leave `On` whenever preemption entities are configured. | Fail-closed: if configured sensor goes `unknown`/`unavailable`, lights stay paused. | Enabled by default. |
| **Ollama AI (`disabled` default)** | Optional local LLM creative palette assistant. | Adds thematic color hints for song titles (never BPM). | **Off (`False`)** | Turn on ONLY if running local Ollama (`127.0.0.1:11434`). | Zero impact if left Off; automatically shed first under high CPU load. | Uncheck `ollama_enabled`. |

---

## 5. Honest Audio Source Guide & Limitations

LumenForge deliberately **cannot** spy on encrypted apps or third-party smart speakers. Choose the source that fits your setup:

1. **PC / Tab Audio (Best Quality, Zero Mic):** Works in desktop **Chromium / Google Chrome / Microsoft Edge** via browser tab sharing (`getDisplayMedia`). Not supported on Android/iOS mobile browsers.
2. **Room Mic (Local Only):** Works on phones, tablets, and desktops over HTTPS (`Tailscale` / local TLS). Analyzes microphone audio inside browser RAM; zero bytes leave the device.
3. **Linux Output Monitor (`clients/linux_audio_bridge.py`):** Captures PipeWire/PulseAudio system output (`.monitor` / `Audio/Sink`) with **zero microphone** fallback.
4. **Google Cast / Sonos / Closed Smart Speakers:** Closed hardware speakers do not expose raw PCM audio streams to Home Assistant or web browsers. Use **Room Mic** near the speaker, or play music from desktop Chromium / Linux monitor.

---

## 6. Backup, Updating, Rollback & Complete Uninstallation

- **Backup:** All integration settings are stored inside Home Assistant's `.storage/core.config_entries`. Create a standard Home Assistant backup before major updates.
- **Updating:** Update via HACS or replace `custom_components/ai_music_lights/` and `www/*.js`, then restart Home Assistant and hard-refresh your browser (`Ctrl+Shift+R`) so the new `AudioWorklet` `?v=3.0.0` loads.
- **Rollback:** Restore previous folder files or revert git tag, clear browser cache, restart Home Assistant.
- **Complete Uninstallation:**
  1. Remove the dashboard card `custom:ai-music-lights-card`.
  2. Go to **Settings -> Devices & Services -> LumenForge -> Delete**.
  3. Delete `/config/custom_components/ai_music_lights/`, `/config/www/ai-music-lights-card.js`, `/config/www/lumen-dsp-core.js`, and `/config/www/lumen-dsp-worklet.js`.
  4. Restart Home Assistant.
