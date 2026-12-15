/**
 * LumenForge — Privacy-First Matter Hyper-Engine Lovelace Card
 *
 * Security & Performance guarantees:
 * - Zero external dependencies; strictly uses textContent/DOM APIs (no dynamic innerHTML).
 * - Sample-rate-aware Web Audio FFT + multi-bin half-wave Spectral Flux runs 100% in browser RAM.
 *   Zero audio bytes ever leave the device; only bounded floats travel over Home Assistant's
 *   authenticated WebSocket.
 * - Dynamic entity discovery (no hardcoded personal entity IDs) and explicit error reporting.
 * - Uses content-visibility: auto + contentvisibilityautostatechange + visibilitychange
 *   to pause canvas rendering and telemetry polling when off-screen.
 */

const WORKLET_URL = "/local/lumen-dsp-worklet.js?v=2.4.0-dev";

const EFFECTS = [
  { id: "ai_director", label: "AI Director" },
  { id: "spatial_strobe", label: "Spatial Strobe" },
  { id: "hyper_strobe", label: "Hyper Strobe" },
  { id: "bass_reactor", label: "Bass Reactor" },
  { id: "color_chase", label: "Color Chase" },
  { id: "cyberpunk_overdrive", label: "Cyberpunk" },
  { id: "aurora_borealis", label: "Aurora" },
  { id: "inferno_ember", label: "Inferno" },
  { id: "cinema_ambient", label: "Cinema" },
  { id: "concert_drop", label: "Concert Drop" },
  { id: "ambient_flow", label: "Ambient Flow" },
  { id: "harmonic_flow", label: "Harmonic Flow" },
  { id: "chill", label: "Chill" },
  { id: "jazz_lounge", label: "Jazz Lounge" },
  { id: "classical", label: "Classical" },
  { id: "electronic", label: "Electronic" },
  { id: "immersive_room", label: "Immersive Room" },
  { id: "custom_choreography", label: "Custom" },
];

const PALETTES = [
  "ai_auto",
  "cyberpunk",
  "aurora",
  "inferno",
  "club_neon",
  "sunset_vapor",
  "deep_ocean",
  "monochrome_strobe",
];

export function hzToBin(freqHz, sampleRate, fftSize) {
  const sr = Math.max(8000, Number(sampleRate) || 48000);
  const size = Math.max(256, Number(fftSize) || 2048);
  const binCount = Math.floor(size / 2);
  const binHz = sr / size;
  return Math.max(0, Math.min(binCount - 1, Math.round(freqHz / binHz)));
}

export function computeSpectrumFeatures(bins, prevSpectrum, sampleRate, fftSize) {
  const sr = Math.max(8000, Number(sampleRate) || 48000);
  const size = Math.max(256, Number(fftSize) || bins.length * 2);

  const avgBins = (loHz, hiHz) => {
    const lo = Math.max(1, hzToBin(loHz, sr, size));
    const hi = Math.min(bins.length, Math.max(lo + 1, hzToBin(hiHz, sr, size) + 1));
    let sum = 0;
    for (let i = lo; i < hi; i++) sum += bins[i];
    return Math.min(1, sum / Math.max(1, (hi - lo) * 255));
  };

  const bass = avgBins(20, 180);
  const mid = avgBins(180, 2200);
  const high = avgBins(2200, Math.min(11000, sr * 0.45));
  const energy = Math.min(1, bass * 0.55 + mid * 0.30 + high * 0.15);

  const fluxLo = Math.max(1, hzToBin(20, sr, size));
  const fluxHi = Math.min(bins.length, Math.max(fluxLo + 1, hzToBin(8000, sr, size) + 1));
  let fluxSum = 0;
  for (let i = fluxLo; i < fluxHi; i++) {
    const cur = bins[i] / 255;
    const prev = prevSpectrum ? prevSpectrum[i] : cur;
    const diff = cur - prev;
    if (diff > 0) fluxSum += diff;
    if (prevSpectrum) prevSpectrum[i] = cur;
  }
  const flux = Math.min(1, (fluxSum / Math.max(1, fluxHi - fluxLo)) * 6.0);

  return { bass, mid, high, energy, flux };
}

export function discoverLumenForgeEntities(states, overrides = {}) {
  const resolved = {
    master_switch: overrides.master_switch || null,
    live_show_switch: overrides.live_show_switch || null,
    calibrate_button: overrides.calibrate_button || null,
    effect_select: overrides.effect_select || null,
    palette_select: overrides.palette_select || null,
    intensity_number: overrides.intensity_number || null,
    speed_number: overrides.speed_number || null,
    budget_number: overrides.budget_number || null,
    sync_offset_number: overrides.sync_offset_number || null,
    status_sensor: overrides.status_sensor || null,
  };

  const entries = Object.entries(states || {});
  const isCandidate = (eid, st) => {
    const low = eid.toLowerCase();
    if (low.includes("ai_music_lights") || low.includes("lumenforge")) return true;
    const attrs = st && st.attributes ? st.attributes : {};
    return attrs.ai_backend !== undefined && attrs.security_preempted !== undefined;
  };

  for (const [eid, st] of entries) {
    if (!isCandidate(eid, st)) continue;
    const low = eid.toLowerCase();
    if (low.startsWith("switch.")) {
      if (low.includes("live_show") || low.includes("force_show")) {
        resolved.live_show_switch = resolved.live_show_switch || eid;
      } else {
        resolved.master_switch = resolved.master_switch || eid;
      }
    } else if (low.startsWith("button.") && low.includes("calibrate")) {
      resolved.calibrate_button = resolved.calibrate_button || eid;
    } else if (low.startsWith("select.")) {
      if (low.includes("effect")) resolved.effect_select = resolved.effect_select || eid;
      else if (low.includes("palette")) resolved.palette_select = resolved.palette_select || eid;
    } else if (low.startsWith("number.")) {
      if (low.includes("intensity")) resolved.intensity_number = resolved.intensity_number || eid;
      else if (low.includes("speed")) resolved.speed_number = resolved.speed_number || eid;
      else if (low.includes("budget")) resolved.budget_number = resolved.budget_number || eid;
      else if (low.includes("sync")) resolved.sync_offset_number = resolved.sync_offset_number || eid;
    } else if (low.startsWith("sensor.")) {
      resolved.status_sensor = resolved.status_sensor || eid;
    }
  }
  return resolved;
}

const BaseElement = typeof HTMLElement !== "undefined" ? HTMLElement : class {};

export class AiMusicLightsCard extends BaseElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._built = false;
    this._inViewport = true;
    this._docVisible = typeof document !== "undefined" ? !document.hidden : true;
    this._visible = this._inViewport && this._docVisible;
    this._telemetryTimer = null;
    this._rafId = null;
    this._entities = {};
    this._lastError = "";

    // Local Web Audio DSP state
    this._audioCtx = null;
    this._analyser = null;
    this._workletNode = null;
    this._mediaStream = null;
    this._audioSourceMode = "none";
    this._dspTimer = null;
    this._prevSpectrum = null;
    this._fluxHistory = [];
    this._beatTimestamps = [];
    this._lastBeatTime = 0;
    this._bpm = 124;
    this._frameSeq = 0;
    this._sessionId = `card_${Math.random().toString(36).slice(2, 10)}`;
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };

    this._els = {};
  }

  setConfig(config) {
    this._config = config || {};
    if (!this._built) {
      this._buildDom();
    }
    this._syncFromHass();
  }

  getCardSize() {
    return 6;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) {
      this._buildDom();
    }
    this._syncFromHass();
  }

  connectedCallback() {
    this.addEventListener("contentvisibilityautostatechange", (ev) => {
      this._inViewport = !ev.skipped;
      this._visible = this._inViewport && this._docVisible;
      this._handleVisibilityChange();
    });
    this._visHandler = () => {
      this._docVisible = !document.hidden;
      this._visible = this._inViewport && this._docVisible;
      this._handleVisibilityChange();
    };
    document.addEventListener("visibilitychange", this._visHandler);
    this._startTelemetryPoll();
    this._startCanvasLoop();
  }

  disconnectedCallback() {
    if (this._visHandler) {
      document.removeEventListener("visibilitychange", this._visHandler);
    }
    this._stopTelemetryPoll();
    this._stopCanvasLoop();
    this._stopAudioCapture();
  }

  _handleVisibilityChange() {
    if (this._visible) {
      this._startTelemetryPoll();
      this._startCanvasLoop();
    } else {
      this._stopTelemetryPoll();
      this._stopCanvasLoop();
    }
  }

  _el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  _setError(msg) {
    this._lastError = msg || "";
    if (!this._built || !this._els.errorBanner) return;
    if (this._lastError) {
      this._els.errorBanner.textContent = this._lastError;
      this._els.errorBanner.className = "banner err";
    } else {
      this._els.errorBanner.textContent = "";
      this._els.errorBanner.className = "banner";
    }
  }

  _buildDom() {
    this._built = true;
    const root = this.shadowRoot;
    while (root.firstChild) root.removeChild(root.firstChild);

    const style = document.createElement("style");
    style.textContent = `
      :host {
        display: block;
        content-visibility: auto;
        contain-intrinsic-size: auto 460px;
        font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif);
      }
      ha-card {
        padding: 16px;
        border-radius: var(--ha-card-border-radius, 14px);
        background: var(--ha-card-background, var(--card-background-color, #181a20));
        color: var(--primary-text-color, #f1f5f9);
      }
      .hdr {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
        margin-bottom: 12px;
      }
      .title {
        font-size: 1.1rem;
        font-weight: 700;
      }
      .sub {
        font-size: 0.8rem;
        opacity: 0.75;
      }
      .row {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-bottom: 12px;
      }
      button {
        cursor: pointer;
        border: 1px solid rgba(255,255,255,0.16);
        background: rgba(255,255,255,0.06);
        color: inherit;
        border-radius: 10px;
        padding: 7px 11px;
        font-size: 0.82rem;
        font-weight: 600;
        transition: transform 0.08s ease, background 0.15s ease;
      }
      button:active { transform: scale(0.97); }
      button.active {
        background: var(--primary-color, #03a9f4);
        color: #fff;
        border-color: transparent;
      }
      button.danger {
        background: #b91c1c;
        color: #fff;
        border-color: transparent;
      }
      .banner {
        display: none;
        padding: 8px 12px;
        border-radius: 8px;
        font-size: 0.8rem;
        font-weight: 700;
        margin-bottom: 10px;
      }
      .banner.mic {
        display: block;
        background: rgba(220, 38, 38, 0.2);
        border: 1px solid #ef4444;
        color: #fecaca;
      }
      .banner.nixsoc {
        display: block;
        background: rgba(245, 158, 11, 0.2);
        border: 1px solid #f59e0b;
        color: #fde68a;
      }
      .banner.err {
        display: block;
        background: rgba(239, 68, 68, 0.16);
        border: 1px solid #f87171;
        color: #fecaca;
        font-weight: 500;
      }
      .metrics {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 8px;
        margin-bottom: 12px;
      }
      .metric {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 10px;
        padding: 8px;
        text-align: center;
      }
      .metric-val {
        font-size: 0.95rem;
        font-weight: 700;
      }
      .metric-lbl {
        font-size: 0.7rem;
        opacity: 0.72;
      }
      .sliders {
        display: grid;
        gap: 8px;
        margin-bottom: 12px;
      }
      .slider-row {
        display: grid;
        grid-template-columns: 110px 1fr 56px;
        align-items: center;
        gap: 8px;
        font-size: 0.82rem;
      }
      input[type="range"] { width: 100%; }
      canvas {
        width: 100%;
        height: 54px;
        border-radius: 10px;
        background: rgba(0,0,0,0.28);
        display: block;
        margin-bottom: 10px;
      }
      .sec-lbl {
        font-size: 0.74rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        opacity: 0.7;
        margin-bottom: 6px;
      }
    `;
    root.appendChild(style);

    const card = document.createElement("ha-card");

    // Header
    const hdr = this._el("div", "hdr");
    const hdrLeft = this._el("div");
    this._els.title = this._el("div", "title", "LumenForge — Matter Hyper-Engine");
    this._els.subtitle = this._el("div", "sub", "Idle");
    hdrLeft.append(this._els.title, this._els.subtitle);

    const hdrBtns = this._el("div", "row");
    hdrBtns.style.marginBottom = "0";
    this._els.btnMaster = this._el("button", "", "ON / OFF");
    this._els.btnMaster.addEventListener("click", () => this._toggleSwitch(this._entities.master_switch, "Master switch"));
    this._els.btnShow = this._el("button", "", "Live Show");
    this._els.btnShow.addEventListener("click", () => this._toggleSwitch(this._entities.live_show_switch, "Live Show switch"));
    this._els.btnCalibrate = this._el("button", "", "Calibrate 3s");
    this._els.btnCalibrate.addEventListener("click", () => {
      this._callEntityService("button", "press", this._entities.calibrate_button, "Calibrate button", {});
    });
    hdrBtns.append(this._els.btnMaster, this._els.btnShow, this._els.btnCalibrate);
    hdr.append(hdrLeft, hdrBtns);
    card.appendChild(hdr);

    // Preemption, privacy, and contextual error banners
    this._els.nixBanner = this._el("div", "banner", "SECURITY ALERT ACTIVE — LUMENFORGE YIELDED");
    this._els.micBanner = this._el("div", "banner", "MICROPHONE ACTIVE — 100% LOCAL BROWSER RAM DSP (ZERO AUDIO UPLOAD)");
    this._els.errorBanner = this._el("div", "banner", "");
    this._els.errorBanner.setAttribute("role", "alert");
    card.append(this._els.nixBanner, this._els.micBanner, this._els.errorBanner);

    // Honest Live Telemetry Grid
    const metrics = this._el("div", "metrics");
    this._els.mRtt = this._makeMetric(metrics, "HA Call P50/P95");
    this._els.mHz = this._makeMetric(metrics, "Actual TX/s");
    this._els.mDelta = this._makeMetric(metrics, "Cluster Saved");
    this._els.mBpm = this._makeMetric(metrics, "Audio BPM");
    card.appendChild(metrics);

    // Spectrum Canvas + Local Audio DSP Controls
    this._els.canvas = document.createElement("canvas");
    this._els.canvas.width = 480;
    this._els.canvas.height = 54;
    card.appendChild(this._els.canvas);

    const audioRow = this._el("div", "row");
    this._els.btnTabAudio = this._el("button", "", "PC / Tab Audio (No Mic)");
    this._els.btnTabAudio.addEventListener("click", () => this._startTabCapture());
    this._els.btnMicAudio = this._el("button", "", "Phone / Room Mic (Local Only)");
    this._els.btnMicAudio.addEventListener("click", () => this._startMicCapture());
    this._els.btnStopAudio = this._el("button", "danger", "Stop Audio DSP");
    this._els.btnStopAudio.style.display = "none";
    this._els.btnStopAudio.addEventListener("click", () => this._stopAudioCapture());
    audioRow.append(this._els.btnTabAudio, this._els.btnMicAudio, this._els.btnStopAudio);
    card.appendChild(audioRow);

    // Effects
    card.appendChild(this._el("div", "sec-lbl", "Choreography Engine"));
    const effRow = this._el("div", "row");
    this._els.effectBtns = {};
    for (const eff of EFFECTS) {
      const b = this._el("button", "", eff.label);
      b.addEventListener("click", () =>
        this._callEntityService("select", "select_option", this._entities.effect_select, "Effect selector", {
          option: eff.id,
        })
      );
      this._els.effectBtns[eff.id] = b;
      effRow.appendChild(b);
    }
    card.appendChild(effRow);

    // Palettes
    card.appendChild(this._el("div", "sec-lbl", "Color Palette"));
    const palRow = this._el("div", "row");
    this._els.paletteBtns = {};
    for (const pal of PALETTES) {
      const b = this._el("button", "", pal.replace("_", " "));
      b.addEventListener("click", () =>
        this._callEntityService("select", "select_option", this._entities.palette_select, "Palette selector", {
          option: pal,
        })
      );
      this._els.paletteBtns[pal] = b;
      palRow.appendChild(b);
    }
    card.appendChild(palRow);

    // Sliders
    const sliders = this._el("div", "sliders");
    this._els.slIntensity = this._makeSlider(sliders, "Intensity", 10, 100, 5, "%", () => this._entities.intensity_number, "Intensity slider");
    this._els.slSpeed = this._makeSlider(sliders, "Speed", 0.5, 2.5, 0.1, "x", () => this._entities.speed_number, "Speed slider");
    this._els.slBudget = this._makeSlider(sliders, "Matter Budget", 8, 40, 1, " cmd/s", () => this._entities.budget_number, "Matter budget slider");
    this._els.slSync = this._makeSlider(
      sliders,
      "Music Sync",
      -250,
      250,
      10,
      " ms",
      () => this._entities.sync_offset_number,
      "Music Sync Timing"
    );
    this._els.slSync.input.title = "Negative: lights ahead of music | Positive: lights behind music";
    const syncHint = this._el("div", "sub", "Sync timing: - lights earlier <- 0 -> + lights later");
    sliders.appendChild(syncHint);
    card.appendChild(sliders);

    root.appendChild(card);
  }

  _makeMetric(parent, label) {
    const box = this._el("div", "metric");
    const val = this._el("div", "metric-val", "--");
    const lbl = this._el("div", "metric-lbl", label);
    box.append(val, lbl);
    parent.appendChild(box);
    return val;
  }

  _makeSlider(parent, label, min, max, step, unit, getEntityId, friendlyName) {
    const row = this._el("div", "slider-row");
    const lbl = this._el("span", "", label);
    const input = document.createElement("input");
    input.type = "range";
    input.min = String(min);
    input.max = String(max);
    input.step = String(step);
    const valLbl = this._el("span", "", "--");
    input.addEventListener("change", () => {
      this._callEntityService("number", "set_value", getEntityId(), friendlyName, { value: Number(input.value) });
    });
    input.addEventListener("input", () => {
      valLbl.textContent = `${input.value}${unit}`;
    });
    row.append(lbl, input, valLbl);
    parent.appendChild(row);
    return { input, valLbl, unit };
  }

  async _callEntityService(domain, service, entityId, friendlyName, extraData) {
    if (!this._hass) {
      this._setError("Home Assistant connection is not ready yet.");
      return;
    }
    if (!entityId) {
      this._setError(
        `${friendlyName} entity was not discovered. Check Settings -> Devices & Services -> LumenForge.`
      );
      return;
    }
    try {
      await this._hass.callService(domain, service, { entity_id: entityId, ...extraData });
      this._setError("");
    } catch (err) {
      const detail = err?.message || String(err || "unknown error");
      this._setError(`Action '${friendlyName}' failed (${detail}).`);
    }
  }

  _toggleSwitch(entityId, friendlyName) {
    if (!this._hass || !entityId) {
      this._callEntityService("switch", "toggle", entityId, friendlyName, {});
      return;
    }
    const st = this._hass.states[entityId];
    const svc = st && st.state === "on" ? "turn_off" : "turn_on";
    this._callEntityService("switch", svc, entityId, friendlyName, {});
  }

  _syncFromHass() {
    if (!this._hass || !this._built) return;
    const s = this._hass.states || {};
    this._entities = discoverLumenForgeEntities(s, this._config.entities || {});

    if (!this._entities.master_switch && !this._entities.status_sensor) {
      this._setError(
        "LumenForge integration entities not found in Home Assistant. Configure LumenForge under Devices & Services."
      );
      return;
    }

    const masterOn = Boolean(this._entities.master_switch && s[this._entities.master_switch]?.state === "on");
    this._els.btnMaster.classList.toggle("active", masterOn);

    const showOn = Boolean(this._entities.live_show_switch && s[this._entities.live_show_switch]?.state === "on");
    this._els.btnShow.classList.toggle("active", showOn);

    const eff = this._entities.effect_select ? s[this._entities.effect_select]?.state : null;
    for (const [id, btn] of Object.entries(this._els.effectBtns)) {
      btn.classList.toggle("active", id === eff);
    }

    const pal = this._entities.palette_select ? s[this._entities.palette_select]?.state : null;
    for (const [id, btn] of Object.entries(this._els.paletteBtns)) {
      btn.classList.toggle("active", id === pal);
    }

    if (this._entities.intensity_number) {
      this._syncSlider(this._els.slIntensity, s[this._entities.intensity_number]?.state);
    }
    if (this._entities.speed_number) {
      this._syncSlider(this._els.slSpeed, s[this._entities.speed_number]?.state);
    }
    if (this._entities.budget_number) {
      this._syncSlider(this._els.slBudget, s[this._entities.budget_number]?.state);
    }
    if (this._entities.sync_offset_number) {
      this._syncSlider(this._els.slSync, s[this._entities.sync_offset_number]?.state);
    }

    const status = this._entities.status_sensor ? s[this._entities.status_sensor] : null;
    if (status) {
      const a = status.attributes || {};
      this._els.subtitle.textContent = `${status.state} | ${a.mood || "auto"} | ${a.ai_backend || "local"}`;
      this._els.nixBanner.className = a.security_preempted ? "banner nixsoc" : "banner";
    }
  }

  _syncSlider(sl, rawVal) {
    if (rawVal === undefined || rawVal === "unknown" || rawVal === "unavailable") return;
    if (document.activeElement !== sl.input) {
      sl.input.value = String(rawVal);
      sl.valLbl.textContent = `${rawVal}${sl.unit}`;
    }
  }

  _startTelemetryPoll() {
    if (this._telemetryTimer) return;
    this._telemetryTimer = setInterval(async () => {
      if (!this._hass || !this._visible || !this._hass.connection) return;
      try {
        const t = await this._hass.connection.sendMessagePromise({ type: "ai_music_lights/telemetry" });
        if (t && this._built) {
          const p50 = t.ha_call_latency_p50_ms ?? t.avg_rtt_ms;
          const p95 = t.ha_call_latency_p95_ms ?? p50;
          this._els.mRtt.textContent = p50 !== undefined ? `${p50}/${p95} ms` : "--";
          this._els.mHz.textContent = `${t.actual_tx_rate_hz ?? 0} TX/s`;
          this._els.mDelta.textContent = `${t.delta_savings_pct ?? 0}%`;
          this._els.mBpm.textContent = t.bpm ? `${t.bpm} BPM` : "--";
          this._els.nixBanner.className = t.security_preempted ? "banner nixsoc" : "banner";
        }
      } catch (err) {
        if (err && err.code === "unauthorized") {
          this._setError("Telemetry requires an authenticated administrator session.");
        }
      }
    }, 1500);
  }

  _stopTelemetryPoll() {
    if (this._telemetryTimer) {
      clearInterval(this._telemetryTimer);
      this._telemetryTimer = null;
    }
  }

  async _startTabCapture() {
    this._stopAudioCapture();
    if (!navigator.mediaDevices?.getDisplayMedia) {
      this._setError(
        "Tab/system audio capture (getDisplayMedia) is not supported by this browser. Use a desktop Chromium browser or linux_audio_bridge.py."
      );
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ audio: true, video: true });
      for (const vt of stream.getVideoTracks()) {
        vt.stop();
        stream.removeTrack(vt);
      }
      if (stream.getAudioTracks().length === 0) {
        this._setError(
          "No audio track was shared. Re-try and enable 'Also share tab/system audio' in the browser prompt."
        );
        return;
      }
      this._setError("");
      this._attachDspStream(stream, "tab");
    } catch (err) {
      this._stopAudioCapture();
      this._setError(`Tab audio capture failed (${err?.message || "permission denied or cancelled"}).`);
    }
  }

  async _startMicCapture() {
    this._stopAudioCapture();
    if (!navigator.mediaDevices?.getUserMedia) {
      this._setError("Microphone API (getUserMedia) is unavailable in this browser context (HTTPS required).");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      this._setError("");
      this._attachDspStream(stream, "mic");
    } catch (err) {
      this._stopAudioCapture();
      this._setError(`Microphone capture failed (${err?.message || "permission denied"}).`);
    }
  }

  async _attachDspStream(stream, mode) {
    this._mediaStream = stream;
    this._audioSourceMode = mode;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    this._audioCtx = new AudioCtx();
    const src = this._audioCtx.createMediaStreamSource(stream);

    this._els.btnStopAudio.style.display = "inline-block";
    this._els.btnTabAudio.classList.toggle("active", mode === "tab");
    this._els.btnMicAudio.classList.toggle("active", mode === "mic");
    this._els.micBanner.className = mode === "mic" ? "banner mic" : "banner";

    for (const track of stream.getAudioTracks()) {
      track.addEventListener("ended", () => this._stopAudioCapture());
    }

    // Prefer off-main-thread AudioWorklet LumenDSP + NeuralBeat when supported.
    if (this._audioCtx.audioWorklet && typeof AudioWorkletNode !== "undefined") {
      try {
        await this._audioCtx.audioWorklet.addModule(WORKLET_URL);
        if (!this._audioCtx || this._audioSourceMode !== mode) return;
        const worklet = new AudioWorkletNode(this._audioCtx, "lumen-dsp-worklet");
        worklet.port.onmessage = (ev) => {
          if (ev && ev.data) this._sendDspTelemetry(ev.data);
        };
        src.connect(worklet);
        this._workletNode = worklet;
        return;
      } catch (_err) {
        // Clean automatic fallback to AnalyserNode if AudioWorklet is unavailable.
      }
    }

    this._analyser = this._audioCtx.createAnalyser();
    this._analyser.fftSize = 2048;
    this._analyser.smoothingTimeConstant = 0.55;
    src.connect(this._analyser);

    const binCount = this._analyser.frequencyBinCount;
    const bins = new Uint8Array(binCount);
    this._prevSpectrum = new Float32Array(binCount);
    this._dspTimer = setInterval(() => this._processDspFrame(bins), 66); // ~15 Hz bounded fallback
  }

  _stopAudioCapture() {
    if (this._dspTimer) {
      clearInterval(this._dspTimer);
      this._dspTimer = null;
    }
    if (this._workletNode) {
      try {
        this._workletNode.port.onmessage = null;
        this._workletNode.disconnect();
      } catch (_e) {}
      this._workletNode = null;
    }
    if (this._mediaStream) {
      for (const tr of this._mediaStream.getTracks()) tr.stop();
      this._mediaStream = null;
    }
    if (this._audioCtx) {
      this._audioCtx.close().catch(() => {});
      this._audioCtx = null;
    }
    this._analyser = null;
    this._prevSpectrum = null;
    this._audioSourceMode = "none";
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };
    if (this._built) {
      this._els.btnStopAudio.style.display = "none";
      this._els.btnTabAudio.classList.remove("active");
      this._els.btnMicAudio.classList.remove("active");
      this._els.micBanner.className = "banner";
    }
  }

  _sendDspTelemetry(res) {
    if (!this._hass?.connection || this._audioSourceMode === "none") return;
    const now = performance.now();
    this._bands = {
      bass: res.bass ?? 0,
      mid: res.mid ?? 0,
      high: res.high ?? 0,
      energy: res.energy ?? 0,
      beat: Boolean(res.beat),
    };
    this._frameSeq += 1;
    const payload = {
      type: "ai_music_lights/audio_frame",
      bass: Number((res.bass ?? 0).toFixed(3)),
      mid: Number((res.mid ?? 0).toFixed(3)),
      high: Number((res.high ?? 0).toFixed(3)),
      energy: Number((res.energy ?? 0).toFixed(3)),
      beat: Boolean(res.beat),
      bpm: Number(res.bpm ?? 122),
      next_beat_ms: Math.round(res.next_beat_ms ?? 0),
      source: this._audioSourceMode,
      source_ts_ms: Math.round(now),
      seq: this._frameSeq,
      session_id: this._sessionId,
      confidence: Number((res.bpm_confidence ?? 0).toFixed(3)),
    };
    if (res.beat_phase !== undefined) {
      payload.beat_phase = Number(res.beat_phase);
      payload.downbeat = Boolean(res.downbeat);
      payload.beat_in_bar = Number(res.beat_in_bar ?? 0);
      payload.onset_strength = Number(res.onset_strength ?? 0);
      payload.spectral_centroid = Number(res.spectral_centroid ?? 0);
      payload.spectral_rolloff = Number(res.spectral_rolloff ?? 0);
      payload.harmonic_change = Number(res.harmonic_change ?? 0);
      payload.dominant_chroma = Number(res.dominant_chroma ?? 0);
      payload.section_change = Number(res.section_change ?? 0);
      payload.is_silent = Boolean(res.is_silent);
      payload.loudness = Number(res.loudness ?? 0);
    }

    this._hass.connection.sendMessagePromise(payload).catch((err) => {
      if (err && err.code === "unauthorized") {
        this._setError(
          "Audio stream rejected (unauthorized). Grant admin or add this user to LumenForge 'audio_allowed_users'."
        );
        this._stopAudioCapture();
      }
    });
  }

  _processDspFrame(bins) {
    if (!this._analyser || !this._hass?.connection || !this._audioCtx) return;
    this._analyser.getByteFrequencyData(bins);

    const { bass, mid, high, energy, flux } = computeSpectrumFeatures(
      bins,
      this._prevSpectrum,
      this._audioCtx.sampleRate,
      this._analyser.fftSize
    );

    this._fluxHistory.push(flux);
    if (this._fluxHistory.length > 24) this._fluxHistory.shift();
    const meanFlux = this._fluxHistory.reduce((a, b) => a + b, 0) / this._fluxHistory.length;

    const now = performance.now();
    const beat = flux > Math.max(0.05, meanFlux * 1.85) && (now - this._lastBeatTime) > 220;
    if (beat) {
      this._lastBeatTime = now;
      this._beatTimestamps.push(now);
      if (this._beatTimestamps.length > 8) this._beatTimestamps.shift();
      if (this._beatTimestamps.length >= 3) {
        const span = this._beatTimestamps[this._beatTimestamps.length - 1] - this._beatTimestamps[0];
        const avgInterval = span / (this._beatTimestamps.length - 1);
        if (avgInterval > 240 && avgInterval < 1500) {
          this._bpm = Math.round(60000 / avgInterval);
        }
      }
    }

    const beatIntervalMs = 60000 / Math.max(60, this._bpm);
    const nextBeatMs = Math.max(0, Math.min(2000, beatIntervalMs - (now - this._lastBeatTime)));
    this._sendDspTelemetry({
      bass,
      mid,
      high,
      energy,
      beat,
      bpm: this._bpm,
      next_beat_ms: nextBeatMs,
      bpm_confidence: this._beatTimestamps.length >= 3 ? 0.5 : 0.0,
    });
  }

  _startCanvasLoop() {
    if (this._rafId) return;
    const draw = () => {
      if (!this._visible) {
        this._rafId = null;
        return;
      }
      this._drawSpectrum();
      this._rafId = requestAnimationFrame(draw);
    };
    this._rafId = requestAnimationFrame(draw);
  }

  _stopCanvasLoop() {
    if (this._rafId) {
      cancelAnimationFrame(this._rafId);
      this._rafId = null;
    }
  }

  _drawSpectrum() {
    const canvas = this._els.canvas;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const { bass, mid, high, beat } = this._bands;
    const vals = [
      { v: bass, c: "#ff2d78" },
      { v: mid, c: "#00e5ff" },
      { v: high, c: "#a855f7" },
    ];
    const barW = (w - 80) / 3;
    vals.forEach((b, idx) => {
      const x = 12 + idx * (barW + 10);
      const bh = Math.max(4, b.v * (h - 14));
      ctx.fillStyle = b.c;
      ctx.fillRect(x, h - 6 - bh, barW, bh);
    });
    ctx.beginPath();
    ctx.arc(w - 28, h / 2, beat ? 14 : 8, 0, Math.PI * 2);
    ctx.fillStyle = beat ? "#22c55e" : "rgba(255,255,255,0.2)";
    ctx.fill();
  }
}

if (typeof customElements !== "undefined" && !customElements.get("ai-music-lights-card")) {
  customElements.define("ai-music-lights-card", AiMusicLightsCard);
}
if (typeof window !== "undefined") {
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "ai-music-lights-card")) {
    window.customCards.push({
      type: "ai-music-lights-card",
      name: "LumenForge — Matter Hyper-Engine",
      description: "Zero-cloud local Web Audio DSP and Matter telemetry controller.",
    });
  }
}
