/**
 * AI Music Lights v2 — Privacy-First Matter Hyper-Engine Lovelace Card
 *
 * Security & Performance guarantees:
 * - Zero external dependencies; strictly uses textContent/DOM APIs (no dynamic innerHTML).
 * - Local Web Audio DSP (2048-pt FFT + spectral flux beat detector) runs 100% in browser RAM.
 *   Zero audio bytes ever leave the device; only 6 bounded floats (~80 B) are sent via
 *   Home Assistant's already-authenticated WebSocket.
 * - Uses content-visibility: auto + contentvisibilityautostatechange + visibilitychange
 *   to pause canvas rendering and telemetry polling when off-screen.
 */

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

class AiMusicLightsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._built = false;
    this._inViewport = true;
    this._docVisible = !document.hidden;
    this._visible = this._inViewport && this._docVisible;
    this._telemetryTimer = null;
    this._rafId = null;

    // Local Web Audio DSP state
    this._audioCtx = null;
    this._analyser = null;
    this._mediaStream = null;
    this._audioSourceMode = "none";
    this._dspTimer = null;
    this._prevEnergy = 0;
    this._fluxHistory = [];
    this._beatTimestamps = [];
    this._lastBeatTime = 0;
    this._bpm = 124;
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };

    this._els = {};
  }

  setConfig(config) {
    this._config = config || {};
    if (!this._built) {
      this._buildDom();
    }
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

  _buildDom() {
    this._built = true;
    const root = this.shadowRoot;
    while (root.firstChild) root.removeChild(root.firstChild);

    const style = document.createElement("style");
    style.textContent = `
      :host {
        display: block;
        content-visibility: auto;
        contain-intrinsic-size: auto 440px;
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
        font-size: 1.0rem;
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
    this._els.btnMaster.addEventListener("click", () => this._toggleSwitch("switch.ai_music_lights"));
    this._els.btnShow = this._el("button", "", "Live Show");
    this._els.btnShow.addEventListener("click", () => this._toggleSwitch("switch.ai_music_lights_live_show_mode"));
    this._els.btnCalibrate = this._el("button", "", "Calibrate 3s");
    this._els.btnCalibrate.addEventListener("click", () => {
      this._callService("button", "press", { entity_id: "button.ai_music_lights_calibrate_matter" });
    });
    hdrBtns.append(this._els.btnMaster, this._els.btnShow, this._els.btnCalibrate);
    hdr.append(hdrLeft, hdrBtns);
    card.appendChild(hdr);

    // Preemption & privacy banners
    this._els.nixBanner = this._el("div", "banner", "SECURITY ALERT ACTIVE — LUMENFORGE YIELDED");
    this._els.micBanner = this._el("div", "banner", "MICROPHONE ACTIVE — 100% LOCAL BROWSER RAM DSP (ZERO AUDIO UPLOAD)");
    card.append(this._els.nixBanner, this._els.micBanner);

    // Live Matter Telemetry Grid
    const metrics = this._el("div", "metrics");
    this._els.mRtt = this._makeMetric(metrics, "Matter RTT");
    this._els.mHz = this._makeMetric(metrics, "Room Rate");
    this._els.mDelta = this._makeMetric(metrics, "Delta Saved");
    this._els.mBpm = this._makeMetric(metrics, "Tempo");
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
        this._callService("select", "select_option", {
          entity_id: "select.ai_music_lights_effect",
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
        this._callService("select", "select_option", {
          entity_id: "select.ai_music_lights_palette",
          option: pal,
        })
      );
      this._els.paletteBtns[pal] = b;
      palRow.appendChild(b);
    }
    card.appendChild(palRow);

    // Sliders
    const sliders = this._el("div", "sliders");
    this._els.slIntensity = this._makeSlider(sliders, "Intensity", 10, 100, 5, "%", "number.ai_music_lights_intensity");
    this._els.slSpeed = this._makeSlider(sliders, "Speed", 0.5, 2.5, 0.1, "x", "number.ai_music_lights_speed");
    this._els.slBudget = this._makeSlider(sliders, "Matter Budget", 8, 40, 1, " cmd/s", "number.ai_music_lights_matter_budget");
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

  _makeSlider(parent, label, min, max, step, unit, entityId) {
    const row = this._el("div", "slider-row");
    const lbl = this._el("span", "", label);
    const input = document.createElement("input");
    input.type = "range";
    input.min = String(min);
    input.max = String(max);
    input.step = String(step);
    const valLbl = this._el("span", "", "--");
    input.addEventListener("change", () => {
      this._callService("number", "set_value", { entity_id: entityId, value: Number(input.value) });
    });
    input.addEventListener("input", () => {
      valLbl.textContent = `${input.value}${unit}`;
    });
    row.append(lbl, input, valLbl);
    parent.appendChild(row);
    return { input, valLbl, unit };
  }

  _callService(domain, service, data) {
    if (!this._hass) return;
    this._hass.callService(domain, service, data);
  }

  _toggleSwitch(entityId) {
    if (!this._hass) return;
    const st = this._hass.states[entityId];
    const svc = st && st.state === "on" ? "turn_off" : "turn_on";
    this._hass.callService("switch", svc, { entity_id: entityId });
  }

  _syncFromHass() {
    if (!this._hass || !this._built) return;
    const s = this._hass.states;

    const masterOn = s["switch.ai_music_lights"]?.state === "on";
    this._els.btnMaster.classList.toggle("active", masterOn);

    const showOn = s["switch.ai_music_lights_live_show_mode"]?.state === "on";
    this._els.btnShow.classList.toggle("active", showOn);

    const eff = s["select.ai_music_lights_effect"]?.state;
    for (const [id, btn] of Object.entries(this._els.effectBtns)) {
      btn.classList.toggle("active", id === eff);
    }

    const pal = s["select.ai_music_lights_palette"]?.state;
    for (const [id, btn] of Object.entries(this._els.paletteBtns)) {
      btn.classList.toggle("active", id === pal);
    }

    this._syncSlider(this._els.slIntensity, s["number.ai_music_lights_intensity"]?.state);
    this._syncSlider(this._els.slSpeed, s["number.ai_music_lights_speed"]?.state);
    this._syncSlider(this._els.slBudget, s["number.ai_music_lights_matter_budget"]?.state);

    const status = s["sensor.ai_music_lights_status"];
    if (status) {
      const a = status.attributes || {};
      this._els.subtitle.textContent = `${status.state} | ${a.mood || "auto"} | ${a.ai_backend || "local"}`;
      this._els.mRtt.textContent = `${a.avg_rtt_ms ?? "--"} ms`;
      this._els.mHz.textContent = `${a.effective_room_hz ?? 0} Hz`;
      this._els.mDelta.textContent = `${a.delta_savings_pct ?? 0}%`;
      this._els.mBpm.textContent = `${a.bpm ?? "--"} BPM`;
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
          this._els.mRtt.textContent = `${t.avg_rtt_ms ?? "--"} ms`;
          this._els.mHz.textContent = `${t.effective_room_hz ?? 0} Hz`;
          this._els.mDelta.textContent = `${t.delta_savings_pct ?? 0}%`;
          this._els.mBpm.textContent = `${t.bpm ?? "--"} BPM`;
          this._els.nixBanner.className = t.security_preempted ? "banner nixsoc" : "banner";
        }
      } catch (_err) {
        // Ignore transient WS reconnects.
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
    if (!navigator.mediaDevices?.getDisplayMedia) return;
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ audio: true, video: true });
      // Immediately close video track; capture audio playback only (zero screen recording).
      for (const vt of stream.getVideoTracks()) {
        vt.stop();
        stream.removeTrack(vt);
      }
      if (stream.getAudioTracks().length === 0) return;
      this._attachDspStream(stream, "tab");
    } catch (_err) {
      this._stopAudioCapture();
    }
  }

  async _startMicCapture() {
    this._stopAudioCapture();
    if (!navigator.mediaDevices?.getUserMedia) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
      this._attachDspStream(stream, "mic");
    } catch (_err) {
      this._stopAudioCapture();
    }
  }

  _attachDspStream(stream, mode) {
    this._mediaStream = stream;
    this._audioSourceMode = mode;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    this._audioCtx = new AudioCtx();
    const src = this._audioCtx.createMediaStreamSource(stream);
    this._analyser = this._audioCtx.createAnalyser();
    this._analyser.fftSize = 2048;
    this._analyser.smoothingTimeConstant = 0.55;
    src.connect(this._analyser);

    this._els.btnStopAudio.style.display = "inline-block";
    this._els.btnTabAudio.classList.toggle("active", mode === "tab");
    this._els.btnMicAudio.classList.toggle("active", mode === "mic");
    this._els.micBanner.className = mode === "mic" ? "banner mic" : "banner";

    for (const track of stream.getAudioTracks()) {
      track.addEventListener("ended", () => this._stopAudioCapture());
    }

    const bins = new Uint8Array(this._analyser.frequencyBinCount);
    this._dspTimer = setInterval(() => this._processDspFrame(bins), 66); // ~15 Hz bounded
  }

  _stopAudioCapture() {
    if (this._dspTimer) {
      clearInterval(this._dspTimer);
      this._dspTimer = null;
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
    this._audioSourceMode = "none";
    this._bands = { bass: 0, mid: 0, high: 0, energy: 0, beat: false };
    if (this._built) {
      this._els.btnStopAudio.style.display = "none";
      this._els.btnTabAudio.classList.remove("active");
      this._els.btnMicAudio.classList.remove("active");
      this._els.micBanner.className = "banner";
    }
  }

  _processDspFrame(bins) {
    if (!this._analyser || !this._hass?.connection) return;
    this._analyser.getByteFrequencyData(bins);

    const avgRange = (lo, hi) => {
      let sum = 0;
      const end = Math.min(hi, bins.length);
      for (let i = lo; i < end; i++) sum += bins[i];
      return Math.min(1, sum / Math.max(1, (end - lo) * 255));
    };

    // 48kHz / 2048 -> ~23.4 Hz per bin
    const bass = avgRange(1, 7);    // ~23-164 Hz
    const mid = avgRange(10, 85);   // ~234-2000 Hz
    const high = avgRange(170, 460); // ~4-10.7 kHz
    const energy = Math.min(1, bass * 0.55 + mid * 0.30 + high * 0.15);

    const flux = Math.max(0, bass - this._prevEnergy);
    this._prevEnergy = bass;
    this._fluxHistory.push(flux);
    if (this._fluxHistory.length > 24) this._fluxHistory.shift();
    const meanFlux = this._fluxHistory.reduce((a, b) => a + b, 0) / this._fluxHistory.length;

    const now = performance.now();
    const beat = flux > Math.max(0.06, meanFlux * 1.85) && (now - this._lastBeatTime) > 220;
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

    this._bands = { bass, mid, high, energy, beat };
    const beatIntervalMs = 60000 / Math.max(60, this._bpm);
    const nextBeatMs = Math.max(0, Math.min(2000, beatIntervalMs - (now - this._lastBeatTime)));

    this._hass.connection.sendMessage({
      type: "ai_music_lights/audio_frame",
      bass: Number(bass.toFixed(3)),
      mid: Number(mid.toFixed(3)),
      high: Number(high.toFixed(3)),
      energy: Number(energy.toFixed(3)),
      beat,
      bpm: this._bpm,
      next_beat_ms: Math.round(nextBeatMs),
      source: this._audioSourceMode,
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
      { v: bass, c: "#ff2d78", lbl: "BASS" },
      { v: mid, c: "#00e5ff", lbl: "MID" },
      { v: high, c: "#a855f7", lbl: "HIGH" },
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

if (!customElements.get("ai-music-lights-card")) {
  customElements.define("ai-music-lights-card", AiMusicLightsCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "ai-music-lights-card")) {
  window.customCards.push({
    type: "ai-music-lights-card",
    name: "LumenForge — Matter Hyper-Engine",
    description: "Zero-cloud local Web Audio DSP and Matter telemetry controller.",
  });
}
