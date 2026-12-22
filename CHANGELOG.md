# Changelog

## `v3.7.1`

- **Fix HA Matter `MatterNodeDevice` Entity-to-Node Resolution (`matter_native.py`):**
  - Extend `parse_matter_entity_address()` to parse modern Home Assistant Matter `unique_id` keys of the form `<16-hex-fabric>-<16-hex-node>-MatterNodeDevice[-<endpoint>]...` directly instead of falling through to `device.identifiers`.
  - Make the `device.identifiers` fallback deterministic by selecting the highest (most recently commissioned) Matter `node_id` instead of an arbitrary element from an unordered Python `set`. Prevents re-commissioned bulbs that still share a Home Assistant device with an orphaned offline node from routing commands to the dead node (`code=0: Operation aborted`) while the live bulb stays stuck on solid white.

## `v3.7.0`

- **Root-Cause Matter Fix (`0/40/21` -> `0/40/22`):**
  - Fix `BasicInformation.MaxPathsPerInvoke` lookup in `matter_native.py`: read attribute `0/40/22` (`0x0016`) instead of `0/40/21` (`SpecificationVersion`, e.g., `16973824`), with strict `1 <= val <= 16` sanity check defaulting to `1`. Eliminates false batching and accidental 300 s Universal Mode fallbacks on Tapo fw `1.3.0` bulbs.
  - Tighten Tapo-safe per-bulb envelope (`1.25 Hz` max / `1.0 Hz` start, `400 ms` post-ACK breathing room, `60 ms` global inter-dispatch spacing, burst `1.5`) and add a **10-minute `0.75 Hz` post-timeout thermal cool-down** (`in_cooldown` telemetry + LumenStudio badge).
  - Skip `scene.turn_on` restore in `PreemptionManager` when no snapshotted bulbs are currently online.
- **Curated 16-Show Catalog (Repeatable LED-Strip Loops, Seasonal Holidays & Deep Hypnosis):**
  - Replace noisy/overlapping presets with 16 unmistakable, repeatable signature shows organized into 3 categories in LumenStudio (`Shows & Rhythm`, `Holidays & Seasonal Themes`, `Hypnosis & Contemplation`):
    - *Shows & Rhythm:* `neon_pulse` (1 s Electric Violet <-> 1 s Crisp White <-> 2% blackout dip), `wave_cascade`, `contrast_surge`, `police_laser`, `lightning_storm`, `hyper_strobe` (locked 3-color phrase strobe), `concert_drop`, `cyberpunk_overdrive`.
    - *Seasonal Holidays:* `christmas_magic` (Emerald/Red/Gold wave/Snow sparkles), `valentine_passion` (Ruby/Rose/Pearl `lub-dub` heartbeat), `saint_jean` (pure Bleu Fleurdelisé & Blanc Pur wave + firework hits), `halloween_haunt` (Pumpkin/Purple swells + 0 ms Toxic Green/Ghost jump-scare), plus automatic holiday track detection in `ai_director` (`Auto`).
    - *Deep Hypnosis:* `hypnotic_abyss` (slow 100%<->2% Deep Indigo vs Molten Gold wave), `pendulum_trance` (100% Gold focal beam over 3% Cobalt abyss), `aurora_breath` (0.1 Hz 4 s/0.5 s/5 s Emerald->Cyan->Violet breathing), `cinema_ambient`.
  - Add `violet_white`, `christmas`, `valentine`, `saint_jean`, and `halloween` palettes while preserving all legacy effect IDs via `canonical_effect()`.

## `v3.6.0`

- **Bulletproof Tapo/Matter Anti-Overload:**
  - Isolate per-bulb UDP/Wi-Fi timeouts (such as switched-off wall-switch lights): never disconnect the shared `MatterNativeBridge` WebSocket on per-node timeouts, and never bounce `MaxPathsPerInvoke=1` nodes into a 5-minute Universal Mode fallback loop on `TimeoutError` or `Operation aborted`.
  - Enforce strict `single_cluster_only` on `MaxPathsPerInvoke=1` / Universal bulbs even on wake-up, recovery, and effect/palette switch (eliminating 100% of 3–6 ms dual-cluster double-taps), with smart pre-staged color updates while dark (`<= 10%`).
  - Tighten per-bulb Tapo-safe envelope (`1.6 Hz` max / `1.25 Hz` start, `300 ms` post-ACK breathing room for subscription `DataReport` + `StatusResponse`, early baseline-relative AIMD at `220 ms` or `2.2x` baseline, `60 s` circuit breaker, `15 s` post-reconnection warmup after `unavailable -> available`, `35 ms` global inter-dispatch spacing, and automatic effective radio ceiling protecting `matter_budget = 30..80`).
  - Space calibration probes safely (`single_cluster_only`, max 2 concurrent bulbs, `>= 0.45 s` gap).
- **Spatial Modes, Numbered Wave Order & Custom Light Groups:**
  - Add `Spatial Mode` selector (`ordered` / `uniform` / `groups` / `ha_areas`) in Home Assistant, `ai_music_lights.set_spatial_mode`, and LumenStudio quick buttons.
  - Add live numbering (`#1..#N`), `▲`/`▼` reordering, custom light groups, and `◀`/`▶` group wave order in LumenStudio's new `Order & Groups` tab (persisted via admin-only `ai_music_lights/set_light_layout` without triggering a Matter WS reload) and in HA OptionsFlow Step 2 (`light_layout`).
- **High-Punch, High-Contrast Dimmer Effects:**
  - Add `wave_cascade` ("Domino Wave" / "Vague Domino") and `contrast_surge` ("Contrast Surge" / "Choc Contraste").
  - Deepen dimmer floors (`1%–4%`) and widen the `Effect Contrast` slider to `0–200%` across strobe, drop, relay, tide, cyberpunk, inferno, and counterpoint effects.

## `v3.5.1` – `v3.5.2`

- Respect Matter `BasicInformation.MaxPathsPerInvoke` (`0/40/21`, defaulting to `1`), gate `batched_device_commands`, interleave single-cluster ticks, align circuit breaker beyond `38.8 s` MRP retries, cap per-bulb rate, and wire `LumenAdaptiveGovernor`.

## `v3.5.0`

- Disable `PhotosensitiveGuard` by default for both new and upgraded entries (available as an opt-in switch under Advanced), and remove hidden strobe throttling and automatic strobe-to-ambient downgrades.
- Emit explicit `"transition": 0` payloads for fast/strobe cues so Matter bulbs snap instantaneously instead of applying default ~450 ms firmware fades, never suppress fast frames in `PredictiveTransitionOptimizer`, and tighten `recommended_min_bulb_interval()` and post-ACK pacing.
- Expose 20 distinct effects in LumenStudio and `ai_music_lights.set_effect`: `hyper_strobe` (0 ms 100%<->1% + downbeat white strobe hits), `spatial_strobe` (constant-hue dark bulbs skipped by Delta Splitting), `police_laser` (crimson/blue double-tap club bursts), `lightning_storm` (4% storm blue + 0 ms lightning strikes), `drum_section` (0 ms kick/snare slam), `concert_drop`, `prism_vortex`, `cymatic_chladni`, `chromatic_mirage`, `cyberpunk_overdrive`, `inferno_ember`, `room_relay`, `color_tide`, `chromatic_counterpoint`, fixed vivid `hypnagogic_ganzfeld` (Klüver log-polar vortex), and 3 new science-grounded hypnosis effects (`pendulum_trance`, `respiratory_pacer` 0.1 Hz cardiac coherence, `theta_ganzfeld` optical interference beat).

## `v3.4.4`

- Fix AIMD rate collapse on healthy Home Assistant Universal Mode RTT (200-350 ms): raise congestion threshold from 120 ms to 550 ms, pace from call start instead of post-ACK, and cap `recommended_min_bulb_interval()` at 0.24 s so half-beats are not aliased.
- Sharpen lighting choreography contrast and responsiveness: snappy 0.1 s transitions and higher dynamic range in `drum_section` (still centrally bounded by `PhotosensitiveGuard` when enabled), distinct per-bulb alternation in `room_relay` and `chromatic_counterpoint` even when all lights share a single Home Assistant room, and deeper breathing in `hypnagogic_ganzfeld`.
- Flush pending mailboxes and increment scheduler generation on `set_effect_mode()` / `set_palette_name()` so an in-flight call from the previous effect cannot repopulate `last_sent`.
- Detect non-zero per-command `status` codes inside `batched_device_commands` replies in Matter Native mode and trigger 300 s fallback backoff for the affected light.
- Keep `ai_music_lights.trace_effect` for post-deploy verification, adding `dispatch_blocked` and `bulb_unavailable` trace stages.

## `v3.4.2`

- Restore Hypnotic Spiral as a selectable effect. Its moving point of focus combines a rotating color palette with gradual changes in brightness.
- Keep Room Relay, Drum Section, and Colour Counterpoint moving through color and brightness changes, including on a single Cast-controlled room.
- Group palette, brightness, contrast, and speed in the LumenStudio Effects panel.
- Keep Cast choreography active when an unrelated browser tab is silent. Route future cues for a light through Home Assistant after Matter Native rejects a cue, and space out persistent failures.

## `v3.4.1`

- Group the selected lights by their Home Assistant areas. An entity assignment takes priority over its device's area. Unassigned lights animate individually and area changes apply without an integration reload.
- Show the number of rooms and unassigned lights in LumenStudio.

## `v3.4.0`

- Master Stop cancels queued work, fences calibration, and drops the saved scene so lighting cannot restart through restoration. A light turned off externally yields for the current show. An active audio capture can stop choreography on detected silence even when a Cast entity still says it is playing.
- Give the master switch an explicit name while retaining its unique ID and area, repairing conflicting empty name overrides on upgrade.
- Keep six modes in the user-facing selector. Colour Tide sends long fades, Room Relay moves a pool of light between areas, Drum Section splits bass and treble cues, and Colour Counterpoint sequences color across zones at steady brightness. Auto and Cinema cover hands-off use. The integration action accepts previous preset IDs.
- Reuse spatial layouts and color conversion, refund transport budget for commands that never dispatch, and leave an ambiguous Matter failure to per-light backoff. Each native send belongs to the connection that created it.

## `v3.3.0`

- NIX-SOC fences queued and in-flight light work during calibration or scene restoration. Starting a show stays blocked until the alert clears and local cleanup finishes.
- Matter Native serializes connection setup, pins the verified peer for both WS and WSS, bounds incoming messages, and restricts dispatch to approved lighting commands. Explicit color modes and unbatched brightness/color pairs are preserved.
- LumenForge entity controls enforce the same active-admin requirement as integration services. Non-admin audio allowlists use Home Assistant user IDs. Replay tracking covers interleaved sessions, and rejected frames stop generating choreography wakeups.
- Linux bridge authentication and response handling have explicit timeouts, and LumenStudio stops stale polling and audio capture when its connection or lifecycle changes.
- Photosensitive Guard is configurable in Home Assistant and available as a session switch under LumenStudio Advanced. New entries default to off, and upgrades retain the previous enabled behavior. The limiter dampens brightness and color changes. Effects can still flash.
- The Matter scheduler budget now spans 8–80 commands per second, with a default of 40 for new configurations.

## `v3.2.0` (2026-12-15) — Freeze Root-Cause Fixes, Real-Music DSP Sync & Optical/Cymatic/Hypnagogic Effects

- **Critical Live Freeze & Deadlock Fixes (`matter_native.py`, `preemption.py`, `scheduler.py`, `__init__.py`, `audio_ws.py`):**
  - Eliminated the `socket.send() raised exception` / circuit-breaker wedge in `MatterNativeBridge` by replacing serial `_io_lock` RPC polling with a continuous background `_reader_loop()` + masked RFC 6455 Pong (`0x0A`) replies to server Pings (`0x09`), concurrent `message_id` future multiplexing (bounded 64 in-flight requests), immediate `async_disconnect()` + reconnect backoff (`15s..300s`) on broken sockets or consecutive timeouts, and bounded parallel `StopWithOnOff` dispatch (`0.6s`).
  - Added strict timeouts (`asyncio.wait_for`) around `scene.create` (`3.0s`), `scene.turn_on` (`3.5s`), and `scene.delete` (`2.0s`) in `PreemptionManager` so an offline bulb can never deadlock the runtime lock.
  - Hardened `MatterHyperScheduler` workers against silent exit (`ensure_workers_alive()`), added `reset_circuit_breakers()`, lowered fast-bulb interval floor (`0.10s`), fixed the `set_enabled(False -> True)` toggle race via monotonic `_toggle_seq` + task cancellation, cleared `predictor` & `scheduler` caches on effect/palette switches, and woke `_choreography_loop()` immediately (`notify_audio_event`) on live beats and strong onsets.
- **Crisper Real-Music Rhythm Sync (`lumen_dsp.py`, `www/lumen-dsp-core.js`, `www/ai-music-lights-card.js`):**
  - Added bass-kick transient fusion (`0.22 * bass_transient`) to SuperFlux onset detection while preserving strict 0-false-beat FM vibrato immunity, plus 3-tap binomial lag smoothing in the autocorrelation comb so fractional beat periods lock cleanly without half-tempo octave drift (verified in lockstep Python/JS parity).
  - Enriched the Web Audio `AnalyserNode` fallback with `onset_strength`, `beat_phase`, `beat_in_bar`, `downbeat`, `loudness`, and `is_silent`, and removed silent effect hijacking of user-chosen rhythmic effects into `ambient_flow` (gently dimming only on real silence).
- **Optical Science, Cymatics & Safe Hypnagogic Light Effects (`lumen_render.py`, `const.py`, `services.yaml`, `www/ai-music-lights-card.js`):**
  - Added 6 peer-reviewed optical/acoustic/hypnagogic effects (`cymatic_chladni`, `hypnagogic_ganzfeld`, `chromatic_mirage`, `chromostereopsis`, `prism_vortex`, `purkinje_hypnosis`) and 3 high-chroma palettes (`optical_opponent`, `psychedelic_prism`, `hypnagogic_aura`), plus dramatic OKLCH gamut-edge contrast and musical punch across existing effects.
  - All visual effects remain strictly governed by non-bypassable `PhotosensitiveGuard <= 2.5 Hz` (high-contrast immersion driven via isoluminant opponent flips, 2D Chladni standing waves, Klüver log-polar spatial flow, and sub-2 Hz Ganzfeld optical beating rather than unsafe 3–30 Hz luminance flashing).

## `v3.1.0` (2026-12-15) — Plug-and-Play Matter Native Auto-Discovery & Live Calibration Sync

- Added automatic Home Assistant Matter registry mapping (`parse_matter_entity_address`, extracting `node_id` & `endpoint_id` strictly without retaining fabric IDs) and automatic local/private WS URL discovery from Home Assistant's built-in `matter` integration (`discover_matter_ws_url_from_hass`).
- Added live `matterjs-server` `get_nodes` parser (`parse_matter_node_attributes`, `detect_node_transport`) automatically populating `MatterNativeBridge` (`batched_device_commands` + `FeatureMap`), `HardwareProfileRegistry`, and `MatterGroupManager`.
- Wired non-blocking startup auto-discovery (`async_discover_matter_targets`), automatic sync of empirical 3s calibration `P50/P95/jitter` into `HardwareProfileRegistry`, and admin-only service `ai_music_lights.refresh_matter_nodes`.

## `v3.0.0` (2026-12-15) — LumenForge Next Generation Reference Release

All 10 roadmap phases implemented modularly with zero third-party runtime packages (`"requirements": []`):

- **Phase 1 — Foundation (`v2.1.0-dev`):**
  - Added centralized non-bypassable `PhotosensitiveGuard` (`<= 2.5 Hz` high-contrast transition ceiling).
  - Hardened `PreemptionManager` with strict fail-closed handling on missing/`unknown`/`unavailable`/incoherent security states, in-flight RPC cancellation fence, and stale-scene restore blocking after alerts.
  - Refactored `MatterHyperScheduler` so `latest-wins` mailboxes are popped *after* acquiring global token bucket airtime, adding explicit deadlines, generation/session fencing, true per-bulb AIMD pacing, empirical P50/P95/P99 & jitter metrics, and slow-bulb isolation.
  - Separated honest metrics (`effect_calc_hz` vs `actual_tx_rate_hz` vs `ha_call_latency_p50_ms`) and eliminated volatile Recorder attributes.
  - Hardened `AiLightingDirector` (opt-in `ollama_enabled=False` default, DNS/loopback SSRF validation, `allow_redirects=False`, 64 KiB cap) and `linux_audio_bridge.py` (strict monitor-only discovery, zero mic fallback, stdlib RFC 6455 TLS WS client).
- **Phase 2 — Audio Intelligence (`v2.2.0-dev`):**
  - Added unified pure Python/JS `LumenDspEngine` + `NeuralBeat` (precomputed Hann/Radix-2 FFT, 24-band log-Mel filterbanks, causal multi-frame SuperFlux anti-vibrato onset detection, 12-bin Chroma harmonic novelty, structural section novelty, adaptive noise floor + `0.9 s` silence hysteresis, causal autocorrelation comb + PLL `60–190 BPM`).
  - Added off-main-thread `AudioWorkletProcessor` (`www/lumen-dsp-worklet.js`) with seamless `AnalyserNode` fallback, plus zero-loss `beat` & `downbeat` latching in `AudioFrameStore`.
- **Phase 3 — Temporal Engine (`v2.3.0-dev`):**
  - Added `LumenClock` (NTP minimum-delay clock offset & ppm drift estimator, discontinuity/silence/session resets, late-event drop `> 250 ms`, 6-stage `LatencyBreakdown`, and `AiMusicLightsSyncOffsetNumber` `-250..+250 ms`).
- **Phase 4 — Adaptive Rendering (`v2.4.0-dev`):**
  - Added `LumenRender` (exact OKLab/OKLCH perceptual color space, binary-search sRGB gamut clipping, CIE xy conversion, `VirtualCanvas`, 18 musical-clock effects, confidence-gated gentle calm fallback) and `LumenPredict` (`delta_E < 0.015` suppression + `0.1 s` Matter hardware transition quantization).
- **Phase 5 — Matter Native Mode (`v2.5.0-dev`):**
  - Verified live `matter-server/1.6.1 (matter.js/0.18.1)` Schema `15` capabilities and commercial Matter bulb `FeatureMap` flags (`LevelControl=3`, `ColorControl=25`).
  - Added `MatterNativeBridge` with strict least-privilege target/cluster allowlist (`{0x0006, 0x0008, 0x0300}`), atomic `batched_device_commands`, `FeatureMap` enforcement, local/private WS SSRF guard, `StopWithOnOff` preemption halt, and automatic Universal Mode fallback.
- **Phase 6 — Matter Groupcast (`v2.6.0-dev`):**
  - Added `MatterGroupManager` (`Groups` `0x0004`, `GroupKeyManagement` `0x003F`, `Groupcast` `0x0065` capability inspection, drift reconciliation, automatic unicast fallback) and `docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md`.
- **Phase 7 — `LumenBench` (`v2.7.0-dev`):**
  - Added multi-architecture offline comparison benchmark suite (`benchmarks/lumen_bench.py`) separating `SIMULATED_OFFLINE`, `THEORETICAL_MODEL`, and `HARDWARE_REQUIRED_UNKNOWN`.
- **Phase 8 — Hardware & Adaptive Intelligence (`v2.8.0-dev`):**
  - Added `HardwareProfileRegistry` (auto-invalidation on firmware/FeatureMap change + manual anonymized JSON export) and `LumenAdaptiveGovernor` (`eco`/`balanced`/`quality`/`adaptive` shedding optional AI first while preserving security).
- **Phase 9 — `LumenStudio` (`v2.9.0-dev`):**
  - Added 3-tier UI (`Simple`, `Advanced`, `Laboratory`), 11-step interactive Setup Wizard, EN/FR i18n, keyboard tablist accessibility, contextual errors, `prefers-reduced-motion`, and anonymized diagnostics download.
- **Phase 10 — Public Reference Release (`v3.0.0`):**
  - Added `hacs.json`, `sbom.spdx.json`, full bilingual user & engineering docs, Home Assistant Security Audit (`docs/SECURITY_AUDIT_v3.0.0.md`), and expanded offline test coverage (31 Python + 5 Node tests).
