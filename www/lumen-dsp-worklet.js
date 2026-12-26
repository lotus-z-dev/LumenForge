/**
 * LumenDSP AudioWorkletProcessor — Off-Main-Thread Real-Time Audio Analysis
 *
 * Runs inside the dedicated Web Audio AudioWorklet thread (never blocked by UI),
 * accumulates 128-sample render quanta into a preallocated hop=512 / fft=1024 buffer,
 * sanitizes incoming PCM against non-finite values, zeroizes raw PCM RAM on stop,
 * and posts bounded DSP frames at <= 20 Hz while immediately forwarding beat events.
 */

import { LumenDspEngine } from "./lumen-dsp-core.js?v=3.7.1";

const BaseProcessor =
  typeof AudioWorkletProcessor !== "undefined" ? AudioWorkletProcessor : class {};

class LumenDspWorkletProcessor extends BaseProcessor {
  constructor() {
    super();
    const sr = typeof sampleRate !== "undefined" ? sampleRate : 48000;
    this._engine = new LumenDspEngine({
      sampleRate: sr,
      fftSize: 1024,
      hopSize: 512,
    });
    this._hopAcc = new Float32Array(this._engine.hopSize);
    this._hopFill = 0;
    this._lastPostTime = 0;
    this._minPostIntervalSec = 1.0 / 18.0;
    this._stopped = false;
    if (this.port) {
      this.port.onmessage = (ev) => {
        if (ev?.data && ev.data.type === "stop") {
          this._shutdown();
        }
      };
    }
  }

  _shutdown() {
    this._stopped = true;
    this._hopAcc.fill(0);
    this._hopFill = 0;
    this._engine.reset();
  }

  process(inputs) {
    if (this._stopped) return false;
    try {
      const input = inputs && inputs[0];
      if (!input || input.length === 0 || !input[0]) return true;
      const ch0 = input[0];
      const ch1 = input.length > 1 ? input[1] : null;
      const n = ch0.length;
      const t = typeof currentTime !== "undefined" ? currentTime : null;

      for (let i = 0; i < n; i++) {
        const s0 = Number.isFinite(ch0[i]) ? ch0[i] : 0;
        const s1 = ch1 && Number.isFinite(ch1[i]) ? ch1[i] : s0;
        const mixed = ch1 ? 0.5 * (s0 + s1) : s0;
        this._hopAcc[this._hopFill++] = Math.max(-1.0, Math.min(1.0, mixed));
        if (this._hopFill >= this._hopAcc.length) {
          this._hopFill = 0;
          const results = this._engine.processSamples(this._hopAcc, t);
          for (const res of results) {
            const now = res.timestamp_sec;
            if (res.beat || now - this._lastPostTime >= this._minPostIntervalSec) {
              this._lastPostTime = now;
              this.port.postMessage(res);
            }
          }
        }
      }
      return true;
    } catch (_err) {
      this._shutdown();
      try {
        this.port.postMessage({ type: "processor_error" });
      } catch (_e) {}
      return false;
    }
  }
}

if (typeof registerProcessor !== "undefined") {
  registerProcessor("lumen-dsp-worklet", LumenDspWorkletProcessor);
}
