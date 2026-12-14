# System Architecture

LumenForge replaces polling loops and database-heavy helpers with a purely event-driven, in-memory pipeline inside Home Assistant (`2026.12+`).

## Data & Control Flow

```mermaid
flowchart LR
    subgraph Inputs["Privacy-First Inputs (Zero Raw Audio Upload)"]
        MW["MediaWatcher\n(media_player + Companion sensors)"]
        DSP["Lovelace Web Audio DSP\n(2048-pt FFT in Browser RAM)"]
        LIN["Optional Linux Loopback\n(PipeWire/PulseAudio Monitor)"]
    end

    subgraph Core["LumenForge Runtime (In-Memory)"]
        WS["Authenticated HA WebSocket\nai_music_lights/audio_frame (<=20 Hz)"]
        PR["PreemptionManager\n(<10 ms Security Yield + Scene Restore)"]
        AI["Hardened AI Director\n(Local Ollama + t=0 ms Classifier)"]
        CH["10-Engine Multi-Role Choreography\n(Spatial Phase Ring + Lead Anticipation)"]
    end

    subgraph Matter["Matter Hyper-Scheduler"]
        CAP["Per-Bulb Capability Matrix\n(HS / RGB / XY / Kelvin / Relay Guard)"]
        TB["Global Token Bucket\n(8..40 cmd/s Ceiling)"]
        W1["Bulb 1 Worker: Queue(1)\nDelta Splitter + AIMD RTT"]
        WN["Bulb N Worker: Queue(1)\nDelta Splitter + Circuit Breaker"]
    end

    MW --> AI
    DSP -->|"6 floats (~80 B)"| WS
    LIN -->|"6 floats (~80 B)"| WS
    WS --> CH
    AI --> CH
    PR -->|"Instant Drain"| Matter
    CH --> CAP --> TB
    TB --> W1
    TB --> WN
```

## Key Architectural Modules

| Module | Responsibility |
| :--- | :--- |
| `__init__.py` | `AiMusicLightsRuntime` lifecycle, ConfigEntry reload/unload, unified `DeviceInfo`, admin-guarded services |
| `capabilities.py` | Inspects `supported_color_modes` & Kelvin bounds; builds minimal `LevelControl` or `ColorControl` payloads |
| `scheduler.py` | `GlobalTokenBucket`, per-bulb `asyncio.Queue(maxsize=1)` latest-wins workers, AIMD RTT estimator, 3s Calibrator |
| `effects.py` | 10 spatial & psycho-acoustic engines, Golden-Ratio room phases, and deterministic track classifier |
| `director.py` | Hardened Ollama client (loopback SSRF check, NFKC sanitizer, LRU cache, hourly cap, maintenance pause) |
| `media_watcher.py` | Event-driven `async_track_state_change_event` watcher for `media_player.*` and Companion `media_session` sensors |
| `preemption.py` | Race-safe `asyncio.Lock` around `scene.create`/`turn_on`/`delete` and instant security alert preemption |
| `audio_ws.py` | Admin-authenticated HA WebSocket commands (`audio_frame` & `telemetry`) with zero SQLite Recorder writes |
| `config_flow.py` | HA `ConfigFlow` + `OptionsFlow` with native `EntitySelector`s and loopback URL enforcement |

## Zero SQLite Recorder Bloat

Traditional Home Assistant visualizers push beat/level values into `input_number` or `sensor` states at 10–20 Hz, writing up to **~1.7 million rows/day** into `home-assistant_v2.db`.

LumenForge avoids this completely:
1. Live FFT frames travel over Home Assistant's native WebSocket (`ai_music_lights/audio_frame`) directly into an in-memory `AudioFrameStore` slot.
2. UI status updates to `sensor.ai_music_lights_status` are strictly throttled (`>= 5.0 s` intervals) and carry only 11 small scalar attributes.
