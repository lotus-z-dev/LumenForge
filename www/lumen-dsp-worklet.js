/**
 * LumenDSP AudioWorkletProcessor — Off-Main-Thread Real-Time Audio Analysis
 *
 * Runs inside the dedicated Web Audio AudioWorklet thread (never blocked by UI),
 * accumulates 128-sample render quanta into a preallocated hop=512 / fft=1024 buffer,
 * and posts bounded DSP frames at <= 20 Hz while immediately forwarding beat events.
 */

import { LumenDspEngine } from "./lumen-dsp-core.js?v=3.3.0";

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
  }

  process(inputs) {
    const input = inputs && inputs[0];
    if (!input || input.length === 0 || !input[0]) return true;
    const ch0 = input[0];
    const ch1 = input.length > 1 ? input[1] : null;
    const n = ch0.length;
    const t = typeof currentTime !== "undefined" ? currentTime : null;

    for (let i = 0; i < n; i++) {
      this._hopAcc[this._hopFill++] = ch1 ? 0.5 * (ch0[i] + ch1[i]) : ch0[i];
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
  }
}

if (typeof registerProcessor !== "undefined") {
  registerProcessor("lumen-dsp-worklet", LumenDspWorkletProcessor);
}
