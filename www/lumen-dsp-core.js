/**
 * LumenDSP + NeuralBeat Core (Zero-Dependency ES Module)
 *
 * Exact algorithmic mirror of custom_components/ai_music_lights/lumen_dsp.py:
 * - Preallocated Float32Array buffers (zero hot-loop heap allocations)
 * - Dynamic sample-rate Hann-windowed Radix-2 FFT
 * - 24-band triangular log-Mel filterbank
 * - Causal SuperFlux onset detection (local frequency max-filter + lag suppresses vibrato)
 * - Spectral Centroid, Rolloff, 12-bin Chroma harmonic change, section novelty
 * - Adaptive noise floor + silence gating
 * - Causal NeuralBeat autocorrelation comb + Phase-Locked Loop (60..190 BPM)
 */

export function hzToMel(freqHz) {
  return 2595.0 * Math.log10(1.0 + Math.max(0.0, freqHz) / 700.0);
}

export function melToHz(mel) {
  return 700.0 * (Math.pow(10.0, Math.max(0.0, mel) / 2595.0) - 1.0);
}

export function buildMelFilterbank(
  sampleRate,
  fftSize,
  numBands = 24,
  fminHz = 30.0,
  fmaxHz = 12000.0
) {
  const nyquist = sampleRate * 0.5;
  const hiHz = Math.min(fmaxHz, nyquist * 0.92);
  const loMel = hzToMel(fminHz);
  const hiMel = hzToMel(Math.max(fminHz + 100.0, hiHz));

  const bins = new Int32Array(numBands + 2);
  const binHz = sampleRate / fftSize;
  const numBins = fftSize >> 1;
  for (let i = 0; i < numBands + 2; i++) {
    const m = loMel + ((hiMel - loMel) * i) / (numBands + 1);
    const hz = melToHz(m);
    bins[i] = Math.max(0, Math.min(numBins - 1, Math.round(hz / binHz)));
  }

  const filters = [];
  for (let m = 1; m <= numBands; m++) {
    const left = bins[m - 1];
    const center = bins[m];
    let right = bins[m + 1];
    if (right <= left) right = Math.min(numBins - 1, left + 1);
    const len = right - left + 1;
    const weights = new Float32Array(len);
    let wsum = 0;
    for (let k = left; k <= right; k++) {
      const w =
        k <= center
          ? (k - left) / Math.max(1, center - left)
          : (right - k) / Math.max(1, right - center);
      const clamped = Math.max(0, w);
      weights[k - left] = clamped;
      wsum += clamped;
    }
    if (wsum <= 0) weights[0] = 1.0;
    filters.push({ startBin: left, weights });
  }
  return filters;
}

export class LumenDspEngine {
  constructor({
    sampleRate = 44100,
    fftSize = 1024,
    hopSize = 512,
    numMelBands = 24,
    superfluxLag = 2,
  } = {}) {
    const safeSr = Number.isFinite(sampleRate) ? sampleRate : 44100;
    const safeFft = Number.isFinite(fftSize) ? fftSize : 1024;
    const safeHop = Number.isFinite(hopSize) ? hopSize : 512;
    const safeBands = Number.isFinite(numMelBands) ? numMelBands : 24;
    const safeLag = Number.isFinite(superfluxLag) ? superfluxLag : 2;
    this.sampleRate = Math.max(8000, Math.min(384000, Math.round(safeSr)));
    const fftPow = Math.max(8, Math.min(13, Math.round(Math.log2(Math.max(256, Math.min(8192, safeFft))))));
    this.fftSize = 1 << fftPow;
    this.hopSize = Math.max(128, Math.min(this.fftSize, Math.round(safeHop)));
    this.numMelBands = Math.max(8, Math.min(128, Math.round(safeBands)));
    this.superfluxLag = Math.max(1, Math.min(16, Math.round(safeLag)));

    this.frameRate = this.sampleRate / this.hopSize;
    this.halfBins = this.fftSize >> 1;
    this.binHz = this.sampleRate / this.fftSize;

    const n = this.fftSize;
    this._window = new Float32Array(n);
    this._bitRev = new Int32Array(n);
    const log2N = Math.round(Math.log2(n));
    for (let i = 0; i < n; i++) {
      this._window[i] = 0.5 * (1.0 - Math.cos((2.0 * Math.PI * i) / n));
      let rev = 0;
      let x = i;
      for (let b = 0; b < log2N; b++) {
        rev = (rev << 1) | (x & 1);
        x >>= 1;
      }
      this._bitRev[i] = rev;
    }

    this._cosTab = [];
    this._sinTab = [];
    for (let size = 2; size <= n; size <<= 1) {
      const half = size >> 1;
      const step = (-2.0 * Math.PI) / size;
      const c = new Float32Array(half);
      const s = new Float32Array(half);
      for (let k = 0; k < half; k++) {
        c[k] = Math.cos(step * k);
        s[k] = Math.sin(step * k);
      }
      this._cosTab.push(c);
      this._sinTab.push(s);
    }

    // Preallocated hot-loop scratch buffers
    this._re = new Float32Array(n);
    this._im = new Float32Array(n);
    this._mag = new Float32Array(this.halfBins);
    this._ring = new Float32Array(n);
    this._ringFilled = 0;
    this._curMel = new Float32Array(this.numMelBands);

    this._melFilters = buildMelFilterbank(this.sampleRate, this.fftSize, this.numMelBands);
    this._bassBins = this._binRange(20.0, 180.0);
    this._midBins = this._binRange(180.0, 2200.0);
    this._highBins = this._binRange(2200.0, Math.min(11000.0, this.sampleRate * 0.45));

    const chromaIdx = [];
    const chromaPc = [];
    for (let k = 1; k < this.halfBins; k++) {
      const freq = k * this.binHz;
      if (freq >= 65.0 && freq <= 2000.0) {
        const midi = 69.0 + 12.0 * Math.log2(freq / 440.0);
        const pc = ((Math.round(midi) % 12) + 12) % 12;
        chromaIdx.push(k);
        chromaPc.push(pc);
      }
    }
    this._chromaIdx = Int32Array.from(chromaIdx);
    this._chromaPc = Int32Array.from(chromaPc);
    this._chroma = new Float32Array(12);
    this._chromaNorm = new Float32Array(12);
    this._chromaEma = new Float32Array(12);

    this._melShortEma = new Float32Array(this.numMelBands);
    this._melLongEma = new Float32Array(this.numMelBands);

    // Circular buffer for Mel superflux lag
    this._melHistCap = this.superfluxLag + 1;
    this._melHist = Array.from({ length: this._melHistCap }, () => new Float32Array(this.numMelBands));
    this._melHistCount = 0;
    this._melHistWrite = 0;

    this._fluxCap = Math.max(16, Math.round(0.6 * this.frameRate));
    this._fluxRing = new Float32Array(this._fluxCap);
    this._fluxCount = 0;
    this._fluxWrite = 0;

    this._onsetCap = Math.max(64, Math.round(6.0 * this.frameRate));
    this._onsetRing = new Float32Array(this._onsetCap);
    this._onsetCentered = new Float32Array(this._onsetCap);
    this._onsetCount = 0;
    this._onsetWrite = 0;

    this._noiseFloor = 0.002;
    this._bassEma = 0.0;
    this._silentFrames = 0;
    this._silenceFramesThreshold = Math.max(8, Math.round(0.9 * this.frameRate));
    this._frameCount = 0;
    this._simTimeSec = 0;

    this._bpm = 120.0;
    this._bpmConfidence = 0.0;
    this._beatPhase = 0.0;
    this._beatInBar = 0;
    this._lastBeatTime = -10.0;

    const minLag = Math.max(4, Math.round((60.0 * this.frameRate) / 190.0));
    const maxLag = Math.max(minLag + 1, Math.round((60.0 * this.frameRate) / 60.0));
    this._minLag = minLag;
    this._maxLag = maxLag;
  }

  _binRange(loHz, hiHz) {
    const lo = Math.max(1, Math.floor(loHz / this.binHz));
    const hi = Math.min(this.halfBins, Math.max(lo + 1, Math.ceil(hiHz / this.binHz)));
    return [lo, hi];
  }

  _computeMagSpectrum(frame) {
    const n = this.fftSize;
    const re = this._re;
    const im = this._im;
    const bitRev = this._bitRev;
    const win = this._window;
    for (let i = 0; i < n; i++) {
      const idx = bitRev[i];
      const raw = idx < frame.length ? frame[idx] : 0;
      const safe = Number.isFinite(raw) ? Math.max(-1.0, Math.min(1.0, raw)) : 0;
      re[i] = safe * win[idx];
      im[i] = 0;
    }

    let stage = 0;
    for (let size = 2; size <= n; size <<= 1) {
      const half = size >> 1;
      const cosT = this._cosTab[stage];
      const sinT = this._sinTab[stage];
      for (let start = 0; start < n; start += size) {
        for (let k = 0; k < half; k++) {
          const i1 = start + k;
          const i2 = i1 + half;
          const c = cosT[k];
          const s = sinT[k];
          const tr = re[i2] * c - im[i2] * s;
          const ti = re[i2] * s + im[i2] * c;
          re[i2] = re[i1] - tr;
          im[i2] = im[i1] - ti;
          re[i1] += tr;
          im[i1] += ti;
        }
      }
      stage++;
    }

    const scale = 2.0 / n;
    for (let k = 0; k < this.halfBins; k++) {
      this._mag[k] = Math.hypot(re[k], im[k]) * scale;
    }
  }

  _estimateTempoFromOnsets() {
    const n = this._onsetCount;
    if (n < Math.max(40, Math.round(2.0 * this.frameRate))) {
      return [this._bpm, 0.0];
    }

    const cap = this._onsetCap;
    const start = (this._onsetWrite - n + cap) % cap;
    let sum = 0;
    for (let i = 0; i < n; i++) sum += this._onsetRing[(start + i) % cap];
    const meanVal = sum / n;

    const centered = this._onsetCentered;
    let totalEnergy = 0;
    for (let i = 0; i < n; i++) {
      const prev = i > 0 ? Math.max(0, this._onsetRing[(start + i - 1) % cap] - meanVal * 0.5) : 0;
      const cur = Math.max(0, this._onsetRing[(start + i) % cap] - meanVal * 0.5);
      const next = i + 1 < n ? Math.max(0, this._onsetRing[(start + i + 1) % cap] - meanVal * 0.5) : 0;
      const v = 0.25 * prev + 0.5 * cur + 0.25 * next;
      centered[i] = v;
      totalEnergy += v * v;
    }
    if (totalEnergy <= 1e-8) return [this._bpm, 0.0];

    let bestLag = this._minLag;
    let bestScore = -1;
    let scoreSum = 0;
    let scoreCount = 0;

    for (let lag = this._minLag; lag <= this._maxLag; lag++) {
      const limit = n - lag;
      if (limit <= 8) continue;
      let s1 = 0;
      for (let i = 0; i < limit; i++) s1 += centered[i] * centered[i + lag];
      const r1 = s1 / limit;

      let r2 = 0;
      const lag2 = lag * 2;
      if (lag2 < n - 8) {
        const lim2 = n - lag2;
        let s2 = 0;
        for (let i = 0; i < lim2; i++) s2 += centered[i] * centered[i + lag2];
        r2 = s2 / lim2;
      }

      const bpmCand = (60.0 * this.frameRate) / lag;
      const prior = Math.exp(-0.5 * Math.pow((bpmCand - 122.0) / 38.0, 2));
      const score = (r1 + 0.45 * r2) * (0.62 + 0.38 * prior);
      scoreSum += score;
      scoreCount++;
      if (score > bestScore) {
        bestScore = score;
        bestLag = lag;
      }
    }

    if (scoreCount === 0) return [this._bpm, 0.0];
    const meanScore = scoreSum / scoreCount;
    if (meanScore <= 1e-9) return [this._bpm, 0.0];

    const ratio = bestScore / meanScore;
    const conf = Math.max(0.0, Math.min(1.0, (ratio - 1.18) / 1.9));
    const bpmEst = Math.max(60.0, Math.min(190.0, (60.0 * this.frameRate) / bestLag));
    return [bpmEst, conf];
  }

  processFrame(frame, timestampSec = null) {
    this._frameCount++;
    const dtHop = this.hopSize / this.sampleRate;
    this._simTimeSec += dtHop;
    const now = timestampSec === null ? this._simTimeSec : Number(timestampSec);

    let sq = 0;
    const n = this.fftSize;
    for (let i = 0; i < n; i++) {
      const raw = i < frame.length ? frame[i] : 0;
      const x = Number.isFinite(raw) ? Math.max(-1.0, Math.min(1.0, raw)) : 0;
      sq += x * x;
    }
    const rms = Math.sqrt(sq / n);
    if (!Number.isFinite(this._noiseFloor)) this._noiseFloor = 0.002;
    if (!Number.isFinite(this._bassEma)) this._bassEma = 0.0;
    if (rms < this._noiseFloor * 2.0) {
      this._noiseFloor = 0.98 * this._noiseFloor + 0.02 * rms;
    } else {
      this._noiseFloor = 0.998 * this._noiseFloor + 0.002 * rms;
    }
    this._noiseFloor = Math.max(1e-4, Math.min(0.08, this._noiseFloor));

    const rawSilent = rms < Math.max(0.004, this._noiseFloor * 1.4);
    this._silentFrames = rawSilent ? this._silentFrames + 1 : 0;
    const isSilent = this._silentFrames >= this._silenceFramesThreshold;
    const loudness = Math.min(1.0, rms * 3.0);

    this._computeMagSpectrum(frame);
    const mag = this._mag;

    const bandRms = ([lo, hi]) => {
      if (lo >= hi) return 0;
      let s2 = 0;
      for (let k = lo; k < hi; k++) s2 += mag[k] * mag[k];
      return Math.min(1.0, Math.sqrt(s2) * 2.5);
    };

    const bass = bandRms(this._bassBins);
    const bassTransient = Math.max(0.0, bass - Math.max(0.06, this._bassEma * 1.22));
    this._bassEma = 0.88 * this._bassEma + 0.12 * bass;
    const mid = bandRms(this._midBins);
    const high = bandRms(this._highBins);
    const energy = Math.min(1.0, bass * 0.55 + mid * 0.30 + high * 0.15);

    let magSum = 0;
    for (let k = 1; k < this.halfBins; k++) magSum += mag[k];
    let centroid = 0;
    let rolloff = 0;
    if (magSum > 1e-8) {
      const nyquist = this.sampleRate * 0.5;
      let weightedF = 0;
      for (let k = 1; k < this.halfBins; k++) weightedF += k * this.binHz * mag[k];
      centroid = Math.max(0, Math.min(1, weightedF / magSum / nyquist));
      const targetSum = 0.85 * magSum;
      let acc = 0;
      let rolloffBin = this.halfBins - 1;
      for (let k = 1; k < this.halfBins; k++) {
        acc += mag[k];
        if (acc >= targetSum) {
          rolloffBin = k;
          break;
        }
      }
      rolloff = Math.max(0, Math.min(1, (rolloffBin * this.binHz) / nyquist));
    }

    const curMel = this._curMel;
    for (let idx = 0; idx < this.numMelBands; idx++) {
      const { startBin, weights } = this._melFilters[idx];
      let acc = 0;
      const endBin = Math.min(this.halfBins, startBin + weights.length);
      for (let k = startBin; k < endBin; k++) acc += mag[k] * weights[k - startBin];
      curMel[idx] = Math.log1p(10.0 * acc);
    }

    let superflux = 0;
    if (this._melHistCount >= this.superfluxLag) {
      let sfAcc = 0;
      for (let b = 0; b < this.numMelBands; b++) {
        const bLo = Math.max(0, b - 1);
        const bHi = Math.min(this.numMelBands - 1, b + 1);
        let maxRef = 0;
        for (let h = 0; h < this._melHistCount; h++) {
          const ref = this._melHist[h];
          for (let nb = bLo; nb <= bHi; nb++) {
            if (ref[nb] > maxRef) maxRef = ref[nb];
          }
        }
        const diff = curMel[b] - maxRef;
        if (diff > 0) sfAcc += diff;
      }
      superflux = sfAcc / this.numMelBands;
    }

    this._melHist[this._melHistWrite].set(curMel);
    this._melHistWrite = (this._melHistWrite + 1) % this._melHistCap;
    if (this._melHistCount < this._melHistCap) this._melHistCount++;

    this._chroma.fill(0);
    for (let i = 0; i < this._chromaIdx.length; i++) {
      const m = mag[this._chromaIdx[i]];
      this._chroma[this._chromaPc[i]] += m * m;
    }
    let chromaSum = 0;
    for (let i = 0; i < 12; i++) chromaSum += this._chroma[i];
    let dominantChroma = 0;
    let harmonicChange = 0;
    if (chromaSum > 1e-9) {
      let bestVal = -1;
      let diffSum = 0;
      for (let i = 0; i < 12; i++) {
        const cn = this._chroma[i] / chromaSum;
        this._chromaNorm[i] = cn;
        if (cn > bestVal) {
          bestVal = cn;
          dominantChroma = i;
        }
        diffSum += Math.abs(cn - this._chromaEma[i]);
        this._chromaEma[i] = 0.85 * this._chromaEma[i] + 0.15 * cn;
      }
      harmonicChange = Math.max(0, Math.min(1, diffSum * 0.5));
    }

    const alphaShort = Math.min(1.0, dtHop / 1.0);
    const alphaLong = Math.min(1.0, dtHop / 6.0);
    let secDiff = 0;
    for (let i = 0; i < this.numMelBands; i++) {
      this._melShortEma[i] = (1 - alphaShort) * this._melShortEma[i] + alphaShort * curMel[i];
      this._melLongEma[i] = (1 - alphaLong) * this._melLongEma[i] + alphaLong * curMel[i];
      secDiff += Math.abs(this._melShortEma[i] - this._melLongEma[i]);
    }
    const sectionChange = Math.max(0, Math.min(1, (secDiff / this.numMelBands) * 1.5));

    const combinedFlux = superflux + 0.22 * bassTransient;
    this._fluxRing[this._fluxWrite] = combinedFlux;
    this._fluxWrite = (this._fluxWrite + 1) % this._fluxCap;
    if (this._fluxCount < this._fluxCap) this._fluxCount++;
    let fluxSum = 0;
    for (let i = 0; i < this._fluxCount; i++) fluxSum += this._fluxRing[i];
    const meanFlux = fluxSum / this._fluxCount;

    const onsetRaw = Math.max(0, combinedFlux - Math.max(0.015, 1.22 * meanFlux));
    const onsetStrength = isSilent ? 0 : Math.min(1.0, onsetRaw * 7.5);
    this._onsetRing[this._onsetWrite] = isSilent ? 0 : onsetRaw;
    this._onsetWrite = (this._onsetWrite + 1) % this._onsetCap;
    if (this._onsetCount < this._onsetCap) this._onsetCount++;

    let beat = false;
    let downbeat = false;
    if (isSilent) {
      this._bpmConfidence *= 0.80;
      if (this._bpmConfidence < 0.01) this._bpmConfidence = 0;
      this._beatPhase = (this._beatPhase + dtHop * (this._bpm / 60.0)) % 1.0;
    } else {
      if (this._frameCount % 6 === 0) {
        const [estBpm, estConf] = this._estimateTempoFromOnsets();
        if (estConf > 0.15) {
          this._bpm = this._bpmConfidence < 0.25 ? estBpm : 0.85 * this._bpm + 0.15 * estBpm;
          this._bpmConfidence = 0.65 * this._bpmConfidence + 0.35 * estConf;
        } else {
          this._bpmConfidence *= 0.96;
        }
      }

      const prevPhase = this._beatPhase;
      const phaseInc = dtHop * (this._bpm / 60.0);
      this._beatPhase = (prevPhase + phaseInc) % 1.0;

      if (onsetStrength > 0.18) {
        let err = this._beatPhase;
        if (err > 0.5) err -= 1.0;
        this._beatPhase = (((this._beatPhase - 0.34 * onsetStrength * err) % 1.0) + 1.0) % 1.0;
      }

      const wrapped = prevPhase + phaseInc >= 1.0;
      const strongOnsetBeat =
        onsetStrength > 0.34 &&
        now - this._lastBeatTime >= 0.23 &&
        (this._beatPhase < 0.20 || this._beatPhase > 0.80 || this._bpmConfidence < 0.35);

      if ((wrapped && (this._bpmConfidence >= 0.22 || onsetStrength > 0.12)) || strongOnsetBeat) {
        if (now - this._lastBeatTime >= 0.22) {
          beat = true;
          this._lastBeatTime = now;
          this._beatInBar = (this._beatInBar + 1) % 4;
          downbeat = this._beatInBar === 0;
        }
      }
    }

    const beatPeriodMs = 60000.0 / Math.max(40.0, this._bpm);
    const nextBeatMs = Math.max(0.0, Math.min(2000.0, (1.0 - this._beatPhase) * beatPeriodMs));

    return {
      bass: Number(bass.toFixed(3)),
      mid: Number(mid.toFixed(3)),
      high: Number(high.toFixed(3)),
      energy: Number(energy.toFixed(3)),
      loudness: Number(loudness.toFixed(3)),
      spectral_centroid: Number(centroid.toFixed(3)),
      spectral_rolloff: Number(rolloff.toFixed(3)),
      dominant_chroma: dominantChroma,
      harmonic_change: Number(harmonicChange.toFixed(3)),
      section_change: Number(sectionChange.toFixed(3)),
      onset_strength: Number(onsetStrength.toFixed(3)),
      beat,
      downbeat,
      beat_in_bar: this._beatInBar,
      beat_phase: Number(this._beatPhase.toFixed(4)),
      bpm: Number(this._bpm.toFixed(1)),
      bpm_confidence: Number(this._bpmConfidence.toFixed(3)),
      next_beat_ms: Number(nextBeatMs.toFixed(1)),
      is_silent: isSilent,
      timestamp_sec: now,
    };
  }

  reset() {
    this._ring.fill(0);
    this._re.fill(0);
    this._im.fill(0);
    this._mag.fill(0);
    this._fluxRing.fill(0);
    this._onsetRing.fill(0);
    this._onsetCentered.fill(0);
    this._melShortEma.fill(0);
    this._melLongEma.fill(0);
    this._chromaEma.fill(0);
    this._ringFilled = 0;
    this._fluxCount = 0;
    this._fluxWrite = 0;
    this._onsetCount = 0;
    this._onsetWrite = 0;
    this._noiseFloor = 0.002;
    this._bassEma = 0.0;
    this._silentFrames = 0;
    this._frameCount = 0;
    this._simTimeSec = 0;
    this._bpm = 120.0;
    this._bpmConfidence = 0.0;
    this._beatPhase = 0.0;
    this._beatInBar = 0;
    this._lastBeatTime = -10.0;
  }

  processSamples(samples, timestampSec = null) {
    const out = [];
    let idx = 0;
    while (idx < samples.length) {
      const take = Math.min(this.hopSize, samples.length - idx);
      if (take >= this.fftSize) {
        const startSrc = idx + take - this.fftSize;
        for (let i = 0; i < this.fftSize; i++) {
          const raw = samples[startSrc + i];
          this._ring[i] = Number.isFinite(raw) ? Math.max(-1.0, Math.min(1.0, raw)) : 0;
        }
        this._ringFilled = this.fftSize;
      } else {
        this._ring.copyWithin(0, take);
        const startDst = this.fftSize - take;
        for (let i = 0; i < take; i++) {
          const raw = samples[idx + i];
          this._ring[startDst + i] = Number.isFinite(raw) ? Math.max(-1.0, Math.min(1.0, raw)) : 0;
        }
        this._ringFilled = Math.min(this.fftSize, this._ringFilled + take);
      }
      idx += take;
      if (this._ringFilled >= this.fftSize) {
        out.push(this.processFrame(this._ring, timestampSec));
      }
    }
    return out;
  }
}
