# LumenForge Architecture Overview (`v3.0.0`)

LumenForge is structured as clean, modular Python responsibilities inside a **single Home Assistant integration** (`custom_components/ai_music_lights`) paired with an off-main-thread browser DSP frontend (`www/`) and an optional headless Linux monitor client (`clients/`). Zero extra containers, microservices, or third-party pip packages are required.

```mermaid
flowchart TD
    subgraph Client_Tier["Local Audio Sources (100% RAM, Zero Cloud)"]
        W["www/lumen-dsp-worklet.js<br/>(AudioWorklet Thread)"]
        L["clients/linux_audio_bridge.py<br/>(Verified Output Monitor Only)"]
    end

    W -->|"Bounded Floats <= 20 Hz<br/>Auth WS (seq + session_id)"| WS["audio_ws.py<br/>AudioFrameStore + Beat/Downbeat Latch"]
    L -->|"wss:// RFC 6455 Stdlib"| WS

    subgraph Core_Pipeline["Home Assistant Event-Driven Runtime (__init__.py)"]
        WS --> CLK["lumen_clock.py<br/>LumenClock (Offset, Drift, 6-Stage Delays)"]
        MW["media_watcher.py"] --> DIR["director.py<br/>Deterministic + Safe Opt-In Ollama"]
        CLK --> REN["lumen_render.py<br/>OKLab/OKLCH + VirtualCanvas"]
        DIR --> REN
        REN --> PRD["lumen_predict.py<br/>Delta-E Filter + 0.1s Quantizer"]
        PRD --> SCH["scheduler.py<br/>1-Slot Mailboxes + AIMD + PhotosensitiveGuard"]
        PRE["preemption.py<br/>Fail-Closed NIX-SOC Guard"] -->|"Fence & Stop"| SCH
        GOV["lumen_adaptive.py<br/>Load/Profile Governor"] --> SCH
        HW["lumen_hardware.py<br/>Firmware-Hashed Local Profiles"] --> SCH
    end

    SCH -->|"Universal Mode"| HASS["HA light.turn_on"]
    SCH -->|"Matter Native (Schema >= 14)"| MN["matter_native.py<br/>batched_device_commands + FeatureMap"]
    SCH --> MG["matter_groupcast.py<br/>Capability Discovery & Unicast Fallback"]
```

## Core Responsibilities

| Module | Architectural Name | Responsibility |
| :--- | :--- | :--- |
| `lumen_dsp.py` / `lumen-dsp-core.js` / `lumen-dsp-worklet.js` | **LumenDSP + NeuralBeat** | Unified pure Python/JS STFT, 24-band Mel, anti-vibrato SuperFlux, Chroma, noise-floor `0.9 s` silence gate, autocorrelation + PLL beat tracker. |
| `lumen_clock.py` | **LumenClock** | Shared monotonic timebase, NTP min-delay offset & ppm drift tracking, late-event protection, 6-stage `LatencyBreakdown`. |
| `lumen_render.py` | **LumenRender** | Björn Ottosson OKLab/OKLCH perceptual color space, gamut clipping, CIE xy, `VirtualCanvas`, 18 musical-clock effects, confidence-gated calm fallback. |
| `lumen_predict.py` | **LumenPredict** | Drops imperceptible color updates (`delta_E < 0.015`) and quantizes Matter native `TransitionTime` deciseconds. |
| `scheduler.py` | **LumenScheduler** | Per-bulb 1-slot `latest-wins` mailboxes popped *after* global token bucket, deadlines, generations, true per-bulb AIMD, P50/P95/P99 & jitter. |
| `lumen_guard.py` + `preemption.py` | **LumenGuard** | Non-bypassable `<= 2.5 Hz` high-contrast ceiling + fail-closed NIX-SOC preemption fence + stale-scene deletion. |
| `matter_native.py` + `matter_groupcast.py` | **Matter Native & Groupcast** | Least-privilege `batched_device_commands` bridge, `FeatureMap` adherence, `StopWithOnOff`, `0x0004`/`0x003F`/`0x0065` capability inspection & unicast fallback. |
| `lumen_hardware.py` + `lumen_adaptive.py` | **LumenHardware + LumenAdaptive** | Firmware-hashed capability matrix with manual anonymized export + resource governor (`eco`/`balanced`/`quality`/`adaptive`). |
| `www/ai-music-lights-card.js` | **LumenStudio** | 3-tier (`Simple` / `Advanced` / `Laboratory`) accessible EN/FR Lovelace UI + 11-step setup wizard. |
