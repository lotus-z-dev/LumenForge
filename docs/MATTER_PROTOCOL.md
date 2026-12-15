# How LumenForge Exploits Matter & `matter.js` to Full Capacity

*Explained cleanly in both plain conceptual language and exact Matter 1.x / `matterjs-server` Schema 15 protocol engineering.*

---

## 1. Plain-Language Explanation: Why Standard Matter Feels Slow (and How We Fix It)

Imagine sending commands to 8 musicians wearing blindfolds across a secure walkie-talkie channel:
- **Naive smart-home loop:** You call musician #1, say "step volume to 80%", hang up, call #1 again, say "change shirt to blue", hang up, wait 60 ms, then call musician #2... By the time #8 hears you, #1 is half a beat ahead ("popcorn effect") and the walkie-talkie channel is jammed.
- **LumenForge + `matter.js` at full capacity:**
  1. You put *both* orders ("brightness 80% + blue") onto **one single encrypted envelope** (`batched_device_commands`).
  2. Instead of shouting every 20 milliseconds while fading, you tell the musician: *"Glide smoothly from blue to purple over the next 0.8 seconds"* (`TransitionTime`). Each Matter bulb has a microcontroller inside that fades smoothly at 60–120 FPS on its own!
  3. Every musician gets a **1-slot inbox** (`_LatestMailbox`). If a new beat arrives while waiting for airtime, the stale frame disappears immediately — **no backlog queue, ever**.
  4. Before calling a bulb, you read its exact capability badge (`FeatureMap`) so you never send commands it ignores or trips over.

---

## 2. Verified Live `matter.js` / `matterjs-server` Capabilities (Dec 15, 2026)

Direct read-only WebSocket inspection against the owner's isolated Matter bridge revealed:
- **Server:** `matter-server/1.6.1` built on **`matter.js/0.18.1`** (WebSocket Schema `15`, min supported `11`).
- **Inspected Commercial Wi-Fi Bulbs (Tapo Smart Multicolor Bulb fw `1.3.0`):**
  - `LevelControl` (`0x0008`) `FeatureMap = 3` (`0x01 OnOff | 0x02 Lighting`) -> native hardware `transitionTime` (in `0.1 s` deciseconds) IS supported.
  - `ColorControl` (`0x0300`) `FeatureMap = 25` (`0x01 HueSaturation | 0x08 XY | 0x10 ColorTemperature`) -> supports `MoveToHueAndSaturation`, `MoveToColor`, `MoveToColorTemperature`, and **does NOT advertise `EnhancedHue` (`bit 1 = 0`)**.
  - Endpoint `0` exposes `GroupKeyManagement` (`0x003F`); Endpoint `1` exposes `Groups` (`0x0004`); Matter `1.6.1` `Groupcast` (`0x0065`) and `ScenesManagement` (`0x0062`) are `False` on current bulb firmware `1.3.0`.

```mermaid
flowchart TB
    L["LumenForge Runtime<br/>OKLab Target + Quantized 0.1s Transition"] --> S["MatterHyperScheduler<br/>Global Token Bucket + Per-Bulb AIMD"]
    S -->|"mode = matter_native & Schema >= 14"| MN["MatterNativeBridge<br/>Strict Allowlist: Entities + Clusters {6, 8, 768}"]
    S -->|"mode = universal / auto fallback"| HA["HA Service light.turn_on<br/>Universal Compatibility"]
    MN -->|"Level + Color changed"| B["WS: batched_device_commands<br/>1 Atomic Matter InvokeRequest (50% fewer invokes)"]
    MN -->|"Only Level OR Color changed"| D["WS: device_command<br/>Delta Channel Split"]
    B --> M["matterjs-server (Schema 15 / matter.js 0.18.1)"]
    D --> M
    M -->|"CASE Encrypted Session"| Bulb["Matter Bulb MCU<br/>Executes Native TransitionTime PWM"]
```

---

## 3. Exact Matter Protocol Techniques Implemented

### A. Dual-Path Architecture (`Universal` / `Matter Native` / `Research`)
- **Universal Mode (`light.turn_on`):** Works with *every* Home Assistant installation via `capabilities.py` Delta Channel Splitting (omitting unchanging `hs_color` or `brightness_pct` so Home Assistant / `matter-server` avoids redundant cluster writes).
- **Matter Native Mode (`matter_native.py`):** Connects directly as a **least-privilege intermediary** to a validated local/private `ws(s)://` `matterjs-server` endpoint (auto-discovered from Home Assistant's `matter` config entry in `v3.1.0`, mapping configured lights from HA entity/device registries + `get_nodes` without storing fabric prefixes):
  - Enforces strict cluster allowlist `{OnOff (0x0006), LevelControl (0x0008), ColorControl (0x0300)}`.
  - Coalesces `MoveToLevelWithOnOff` + `ColorControl` commands into **one `batched_device_commands`** frame on Schema `>= 14`, verified in `LumenBench` offline protocol simulation to cut WebSocket invoke count by **`50.0%`** (`400` invokes vs `800` logical commands).
  - Never accesses controller fabric keys or internal LevelDB/SQLite files.
  - Fails back transparently to Universal Mode on any WebSocket disconnect or error.

### B. `FeatureMap`-Driven Command Selection
`build_color_command()` inspects `color_feature_map`:
1. **`COLOR_FEAT_ENHANCED_HUE (0x02)`:** Only emits 16-bit `EnhancedMoveToHueAndSaturation` if bit `1` is set AND requested.
2. **`COLOR_FEAT_HS (0x01)`:** Emits `MoveToHueAndSaturation` (`hue 0..254`, `saturation 0..254`).
3. **`COLOR_FEAT_XY (0x08)`:** Emits `MoveToColor` using D65 CIE 1931 `oklch_to_xy()` (`0..65279`).
4. **`COLOR_FEAT_CT (0x10)`:** Emits `MoveToColorTemperature` (`mireds`) for CT-only bulbs.

### C. Hardware Transition Delegation (`TransitionTime`) & `StopWithOnOff`
- `LumenPredict` quantizes every transition duration to Matter's native **deciseconds** (`0.1 s` units, `0..65534`), matching `MoveToLevelWithOnOff` and `ColorControl` wire formats directly.
- On security preemption or runtime stop, `MatterNativeBridge.async_stop_all_transitions()` immediately invokes `LevelControl.StopWithOnOff` to halt ongoing bulb ramps rather than letting old color sweeps finish.

### D. Important Matter Specification Clarification (`TimedInvoke`)
Matter's `TimedInvoke` mechanism (`TimedRequest` + `InvokeRequest`) is **strictly a freshness/replay-protection deadline window** ensuring stale wireless commands cannot execute seconds later after retransmission — it is **NOT** a wall-clock future scheduler. Timing anticipation in LumenForge is therefore performed by `LumenClock` + `lead_times` before dispatch, combined with deadline expiration inside `MatterHyperScheduler`.

### E. What About `Groupcast`?
See [docs/GROUPCAST.md](GROUPCAST.md) and [docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md](UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md): `MatterGroupManager` discovers `Groups` (`0x0004`), `GroupKeyManagement` (`0x003F`), and Matter `1.6.1` `Groupcast` (`0x0065`) today, while honestly falling back to parallel unicast until `matterjs-server` adds a multicast groupcast WebSocket API (Schema `16` proposal drafted locally).
