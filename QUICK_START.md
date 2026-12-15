# LumenForge 5-Minute Quick Start

Get your Matter bulbs dancing safely to local music with zero cloud accounts.

---

## Step 1 — Prerequisites

- Home Assistant `2024.12+` (verified on `2026.12.2`).
- At least one **Matter smart light** (`light.*` entity) already paired to Home Assistant / `matter-server`.
- **Optional:** For *Matter Native Mode* (`batched_device_commands`), `matterjs-server` supporting WebSocket Schema `>= 14` (e.g. `matter-server/1.6.1` with `matter.js/0.18.1`). Otherwise, *Universal Mode* works automatically out of the box through standard Home Assistant `light.turn_on` services!

---

## Step 2 — Install LumenForge

### Option A — HACS (Custom Repository)
1. In Home Assistant, open **HACS** -> **Integrations** -> top-right menu -> **Custom repositories**.
2. Add `https://github.com/lotus-z-dev/LumenForge` as **Integration** and download **LumenForge**.
3. Restart Home Assistant.

### Option B — Manual Installation
1. Copy `custom_components/ai_music_lights/` into your Home Assistant `/config/custom_components/ai_music_lights/` folder.
2. Copy all 3 frontend files (`www/ai-music-lights-card.js`, `www/lumen-dsp-core.js`, `www/lumen-dsp-worklet.js`) into Home Assistant `/config/www/`.
3. Restart Home Assistant.

---

## Step 3 — Add Integration & Select Your Lights

1. Go to **Settings -> Devices & Services -> Add Integration -> LumenForge (AI Music Lights)**.
2. Pick your **Matter Light Entities** (monochrome/CT bulbs and switches are safely handled automatically).
3. Pick optional **Media Players** (for track mood classification) and optional **Security Alert Preemption Entities** (`binary_sensor.*` / `input_boolean.*` — leave empty if you do not use NIX-SOC or security preemption).
4. Leave Ollama **disabled** (`False`) unless you intentionally run a local Ollama server and want creative palette hints.

---

## Step 4 — Add the LumenStudio Card

1. Open your dashboard -> **Edit Dashboard -> Add Card -> Manual** (or search *LumenStudio*):
   ```yaml
   type: custom:ai-music-lights-card
   ```
2. Open the **Setup Wizard** tab (`11` quick guided steps) for your first calibration:
   - Press **Calibrate 3s** to measure how fast your bulbs actually react.
   - Click **PC / Tab Audio (No Mic)** on a Chromium desktop browser *or* **Room Mic (Local Only)** on mobile *or* run `clients/linux_audio_bridge.py` on Linux PipeWire/PulseAudio.
3. Enjoy! If lights feel slightly early or late, open **Advanced** and nudge **Music Sync** in plain English (`-` earlier / `+` later).

---

## Troubleshooting in 30 Seconds

- **"Entity missing" banner:** Verify LumenForge is configured under **Devices & Services** and your bulbs are added to the integration options.
- **"Tab audio unsupported" on Android/iOS:** Mobile browsers restrict `getDisplayMedia` system audio capture. Use **Room Mic (Local Only)** or run `clients/linux_audio_bridge.py` on a desktop.
- **"Unauthorized" on audio stream for a family member:** Add their non-admin Home Assistant username to **Non-admin Audio Stream Users** in LumenForge integration options (never share admin tokens unnecessarily).
