# LumenDSP Engine (`lumen_dsp.py` & `www/lumen-dsp-core.js`)

LumenForge runs **one shared zero-dependency real-time DSP algorithm** across both the browser (`AudioWorklet`) and Linux (`clients/linux_audio_bridge.py`).

## Pipeline Stages per 512-Sample Hop
1. **Dynamic Sample-Rate Geometry:** Computes exact bin frequencies from actual `sampleRate` (never assumes 48 kHz).
2. **Precomputed Hann Window + Radix-2 Cooley-Tukey FFT (`N=1024`):** Uses precomputed twiddle tables (`_cos_tab`, `_sin_tab`) and preallocated `Float32Array`s in JS for zero hot-loop heap allocations.
3. **24-Band Triangular Log-Mel Filterbank (`30 Hz .. min(12 kHz, 0.92 * Nyquist)`):** Compresses magnitude spectra via `log1p(10 * E)`.
4. **Causal Anti-Vibrato SuperFlux:** Compares each current Mel band `mel[b]` against the local neighborhood maximum (`b-1..b+1`) over causal lag frames `t-lag .. t-1`, plus an adaptive mean floor (`max(0.02, 1.35 * mean_flux)`). Eliminates false triggers from sinusoidal vibrato (`0` false beats verified on 440 +/- 18 Hz FM vibrato).
5. **Spectral & Harmonic Features:** Extracts Spectral Centroid (`0..1`), 85% Spectral Rolloff (`0..1`), 12-pitch-class Chroma energy + harmonic novelty, short-vs-long Mel EMA structural novelty (`section_change`), and perceptual `loudness`.
6. **Adaptive Noise Floor & `0.9 s` Silence Gate:** Distinguishes inter-beat kick gaps from continuous silence (`>= 0.9 * frame_rate` consecutive silent hops -> `is_silent = True` and smoothly decays BPM confidence).
