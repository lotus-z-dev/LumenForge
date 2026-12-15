"""LumenDSP + NeuralBeat: pure-stdlib real-time audio intelligence engine.

Algorithmic mirror of www/lumen-dsp-core.js with zero third-party dependencies:
- Dynamic sample-rate Hann-windowed Radix-2 FFT (precomputed tables)
- 24-band log-Mel filterbank
- Causal SuperFlux onset detection (local frequency max-filter + lag suppresses vibrato)
- Spectral Centroid, Rolloff, 12-bin Chroma harmonic novelty, and structural section novelty
- Adaptive noise floor and silence gating
- Causal NeuralBeat autocorrelation comb + Phase-Locked Loop (60..190 BPM)
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import struct


def hz_to_mel(freq_hz: float) -> float:
    """Convert frequency in Hz to Mel scale."""
    return 2595.0 * math.log10(1.0 + max(0.0, freq_hz) / 700.0)


def mel_to_hz(mel: float) -> float:
    """Convert Mel scale back to Hz."""
    return 700.0 * (10.0 ** (max(0.0, mel) / 2595.0) - 1.0)


def build_mel_filterbank(
    sample_rate: int,
    fft_size: int,
    num_bands: int = 24,
    fmin_hz: float = 30.0,
    fmax_hz: float = 12000.0,
) -> list[tuple[int, list[float]]]:
    """Build sparse triangular Mel filterbank [(start_bin, weights), ...]."""
    nyquist = sample_rate * 0.5
    hi_hz = min(fmax_hz, nyquist * 0.92)
    lo_mel = hz_to_mel(fmin_hz)
    hi_mel = hz_to_mel(max(fmin_hz + 100.0, hi_hz))
    mel_pts = [
        lo_mel + (hi_mel - lo_mel) * i / float(num_bands + 1)
        for i in range(num_bands + 2)
    ]
    hz_pts = [mel_to_hz(m) for m in mel_pts]
    bin_hz = sample_rate / float(fft_size)
    num_bins = fft_size // 2
    bins = [max(0, min(num_bins - 1, int(round(h / bin_hz)))) for h in hz_pts]

    filters: list[tuple[int, list[float]]] = []
    for m in range(1, num_bands + 1):
        left = bins[m - 1]
        center = bins[m]
        right = bins[m + 1]
        if right <= left:
            right = min(num_bins - 1, left + 1)
        weights: list[float] = []
        for k in range(left, right + 1):
            if k <= center:
                w = (k - left) / float(max(1, center - left))
            else:
                w = (right - k) / float(max(1, right - center))
            weights.append(max(0.0, w))
        # Ensure at least center bin has weight 1.0 when narrow
        if sum(weights) <= 0.0:
            weights = [1.0]
        filters.append((left, weights))
    return filters


@dataclass(frozen=True)
class DspResult:
    """Bounded per-hop output from LumenDSP + NeuralBeat."""

    bass: float
    mid: float
    high: float
    energy: float
    loudness: float
    spectral_centroid: float
    spectral_rolloff: float
    dominant_chroma: int
    harmonic_change: float
    section_change: float
    onset_strength: float
    beat: bool
    downbeat: bool
    beat_in_bar: int
    beat_phase: float
    bpm: float
    bpm_confidence: float
    next_beat_ms: float
    is_silent: bool
    timestamp_sec: float


class LumenDspEngine:
    """Real-time causal audio intelligence engine (pure Python stdlib)."""

    def __init__(
        self,
        sample_rate: int = 44100,
        fft_size: int = 1024,
        hop_size: int = 512,
        num_mel_bands: int = 24,
        superflux_lag: int = 2,
    ) -> None:
        self.sample_rate = max(8000, int(sample_rate))
        self.fft_size = 1 << max(8, int(round(math.log2(fft_size))))
        self.hop_size = max(128, min(self.fft_size, int(hop_size)))
        self.num_mel_bands = max(8, int(num_mel_bands))
        self.superflux_lag = max(1, int(superflux_lag))

        self.frame_rate = self.sample_rate / float(self.hop_size)
        self.half_bins = self.fft_size // 2
        self.bin_hz = self.sample_rate / float(self.fft_size)

        # Precompute Hann window, bit-reversal permutation, and FFT twiddles.
        n = self.fft_size
        self._window = [
            0.5 * (1.0 - math.cos(2.0 * math.pi * i / float(n)))
            for i in range(n)
        ]
        log2_n = int(round(math.log2(n)))
        self._bit_rev = [0] * n
        for i in range(n):
            rev = 0
            x = i
            for _ in range(log2_n):
                rev = (rev << 1) | (x & 1)
                x >>= 1
            self._bit_rev[i] = rev

        self._cos_tab: list[list[float]] = []
        self._sin_tab: list[list[float]] = []
        size = 2
        while size <= n:
            half = size // 2
            step = -2.0 * math.pi / float(size)
            self._cos_tab.append([math.cos(step * k) for k in range(half)])
            self._sin_tab.append([math.sin(step * k) for k in range(half)])
            size <<= 1

        self._mel_filters = build_mel_filterbank(
            self.sample_rate, self.fft_size, num_bands=self.num_mel_bands
        )

        # Precompute band bin boundaries (bandwidth-invariant RMS bands).
        self._bass_bins = self._bin_range(20.0, 180.0)
        self._mid_bins = self._bin_range(180.0, 2200.0)
        self._high_bins = self._bin_range(2200.0, min(11000.0, self.sample_rate * 0.45))

        # Precompute pitch-class mapping for bins in 65..2000 Hz.
        self._chroma_bins: list[tuple[int, int]] = []
        for k in range(1, self.half_bins):
            freq = k * self.bin_hz
            if 65.0 <= freq <= 2000.0:
                midi = 69.0 + 12.0 * math.log2(freq / 440.0)
                pc = int(round(midi)) % 12
                self._chroma_bins.append((k, pc))

        # Rolling state buffers (bounded memory).
        self._ring = [0.0] * self.fft_size
        self._ring_filled = 0
        self._mel_history: deque[list[float]] = deque(maxlen=self.superflux_lag + 1)
        self._flux_history: deque[float] = deque(maxlen=max(16, int(round(0.6 * self.frame_rate))))
        onset_buf_len = max(64, int(round(6.0 * self.frame_rate)))
        self._onset_ring: deque[float] = deque(maxlen=onset_buf_len)

        self._chroma_ema = [0.0] * 12
        self._mel_short_ema = [0.0] * self.num_mel_bands
        self._mel_long_ema = [0.0] * self.num_mel_bands

        self._noise_floor = 0.002
        self._bass_ema = 0.0
        self._silent_frames = 0
        self._silence_frames_threshold = max(8, int(round(0.9 * self.frame_rate)))
        self._frame_count = 0
        self._sim_time_sec = 0.0

        # NeuralBeat PLL & tempo state.
        self._bpm = 120.0
        self._bpm_confidence = 0.0
        self._beat_phase = 0.0
        self._beat_in_bar = 0
        self._last_beat_time = -10.0

        # Precomputed lag candidates for 60..190 BPM.
        min_lag = max(4, int(round(60.0 * self.frame_rate / 190.0)))
        max_lag = max(min_lag + 1, int(round(60.0 * self.frame_rate / 60.0)))
        self._candidate_lags = list(range(min_lag, max_lag + 1))

    def _bin_range(self, lo_hz: float, hi_hz: float) -> tuple[int, int]:
        lo = max(1, int(math.floor(lo_hz / self.bin_hz)))
        hi = min(self.half_bins, max(lo + 1, int(math.ceil(hi_hz / self.bin_hz))))
        return (lo, hi)

    def _compute_mag_spectrum(self, frame: list[float]) -> list[float]:
        n = self.fft_size
        bit_rev = self._bit_rev
        win = self._window
        re = [frame[bit_rev[i]] * win[bit_rev[i]] for i in range(n)]
        im = [0.0] * n

        size = 2
        stage = 0
        while size <= n:
            half = size // 2
            cos_t = self._cos_tab[stage]
            sin_t = self._sin_tab[stage]
            for start in range(0, n, size):
                for k in range(half):
                    idx1 = start + k
                    idx2 = idx1 + half
                    c = cos_t[k]
                    s = sin_t[k]
                    tr = re[idx2] * c - im[idx2] * s
                    ti = re[idx2] * s + im[idx2] * c
                    re[idx2] = re[idx1] - tr
                    im[idx2] = im[idx1] - ti
                    re[idx1] += tr
                    im[idx1] += ti
            size <<= 1
            stage += 1

        scale = 2.0 / float(n)
        return [math.hypot(re[k], im[k]) * scale for k in range(self.half_bins)]

    def _estimate_tempo_from_onsets(self) -> tuple[float, float]:
        n = len(self._onset_ring)
        if n < max(40, int(round(2.0 * self.frame_rate))):
            return (self._bpm, 0.0)

        vals = list(self._onset_ring)
        mean_val = sum(vals) / float(n)
        raw_centered = [max(0.0, v - mean_val * 0.5) for v in vals]
        # 3-tap binomial smoothing bridges fractional beat lags (e.g. 40.38 frames at 128 BPM).
        centered = [
            0.25 * (raw_centered[i - 1] if i > 0 else 0.0)
            + 0.5 * raw_centered[i]
            + 0.25 * (raw_centered[i + 1] if i + 1 < n else 0.0)
            for i in range(n)
        ]
        total_energy = sum(x * x for x in centered)
        if total_energy <= 1e-8:
            return (self._bpm, 0.0)

        scores: list[tuple[int, float]] = []
        for lag in self._candidate_lags:
            limit = n - lag
            if limit <= 8:
                continue
            r1 = sum(centered[i] * centered[i + lag] for i in range(limit)) / float(limit)
            r2 = 0.0
            lag2 = lag * 2
            if lag2 < n - 8:
                lim2 = n - lag2
                r2 = sum(centered[i] * centered[i + lag2] for i in range(lim2)) / float(lim2)
            bpm_cand = 60.0 * self.frame_rate / float(lag)
            # Standard perceptual tempo resonance prior (~122 BPM) resolves subharmonic octaves cleanly.
            prior = math.exp(-0.5 * ((bpm_cand - 122.0) / 38.0) ** 2)
            scores.append((lag, (r1 + 0.45 * r2) * (0.62 + 0.38 * prior)))

        if not scores:
            return (self._bpm, 0.0)

        best_lag, best_score = max(scores, key=lambda x: x[1])
        mean_score = sum(s for _, s in scores) / float(len(scores))
        if mean_score <= 1e-9:
            return (self._bpm, 0.0)

        ratio = best_score / mean_score
        conf = max(0.0, min(1.0, (ratio - 1.18) / 1.9))
        bpm_est = max(60.0, min(190.0, 60.0 * self.frame_rate / float(best_lag)))
        return (bpm_est, conf)

    def process_frame(
        self, frame: list[float], timestamp_sec: float | None = None
    ) -> DspResult:
        """Process exactly ``fft_size`` float samples in [-1, 1] and advance NeuralBeat."""
        if len(frame) < self.fft_size:
            padded = list(frame) + [0.0] * (self.fft_size - len(frame))
        else:
            padded = frame[: self.fft_size]

        self._frame_count += 1
        dt_hop = self.hop_size / float(self.sample_rate)
        self._sim_time_sec += dt_hop
        now = self._sim_time_sec if timestamp_sec is None else float(timestamp_sec)

        rms = math.sqrt(sum(x * x for x in padded) / float(self.fft_size))
        if rms < self._noise_floor * 2.0:
            self._noise_floor = 0.98 * self._noise_floor + 0.02 * rms
        else:
            self._noise_floor = 0.998 * self._noise_floor + 0.002 * rms
        self._noise_floor = max(1e-4, min(0.08, self._noise_floor))

        raw_silent = rms < max(0.004, self._noise_floor * 1.4)
        if raw_silent:
            self._silent_frames += 1
        else:
            self._silent_frames = 0
        is_silent = self._silent_frames >= self._silence_frames_threshold
        loudness = min(1.0, rms * 3.0)

        mag = self._compute_mag_spectrum(padded)

        def _band_rms(bounds: tuple[int, int]) -> float:
            lo, hi = bounds
            if lo >= hi:
                return 0.0
            s2 = sum(mag[k] * mag[k] for k in range(lo, hi))
            return min(1.0, math.sqrt(s2) * 2.5)

        bass = _band_rms(self._bass_bins)
        bass_transient = max(0.0, bass - max(0.06, self._bass_ema * 1.22))
        self._bass_ema = 0.88 * self._bass_ema + 0.12 * bass
        mid = _band_rms(self._mid_bins)
        high = _band_rms(self._high_bins)
        energy = min(1.0, bass * 0.55 + mid * 0.30 + high * 0.15)

        # Spectral centroid & 85% rolloff
        mag_sum = sum(mag[1:])
        if mag_sum > 1e-8:
            nyquist = self.sample_rate * 0.5
            weighted_f = sum((k * self.bin_hz) * mag[k] for k in range(1, self.half_bins))
            centroid = max(0.0, min(1.0, (weighted_f / mag_sum) / nyquist))
            target_sum = 0.85 * mag_sum
            acc = 0.0
            rolloff_bin = self.half_bins - 1
            for k in range(1, self.half_bins):
                acc += mag[k]
                if acc >= target_sum:
                    rolloff_bin = k
                    break
            rolloff = max(0.0, min(1.0, (rolloff_bin * self.bin_hz) / nyquist))
        else:
            centroid = 0.0
            rolloff = 0.0

        # 24-band log-Mel spectrum
        mel_log = [0.0] * self.num_mel_bands
        for idx, (start_bin, weights) in enumerate(self._mel_filters):
            acc = 0.0
            end_bin = min(self.half_bins, start_bin + len(weights))
            for offset, k in enumerate(range(start_bin, end_bin)):
                acc += mag[k] * weights[offset]
            mel_log[idx] = math.log1p(10.0 * acc)

        # Causal SuperFlux with local max-filter over frequency neighbors across buffered lag frames
        superflux = 0.0
        if len(self._mel_history) >= self.superflux_lag:
            sf_acc = 0.0
            for b in range(self.num_mel_bands):
                b_lo = max(0, b - 1)
                b_hi = min(self.num_mel_bands, b + 2)
                max_ref = 0.0
                for ref in self._mel_history:
                    cand = max(ref[b_lo:b_hi])
                    if cand > max_ref:
                        max_ref = cand
                diff = mel_log[b] - max_ref
                if diff > 0.0:
                    sf_acc += diff
            superflux = sf_acc / float(self.num_mel_bands)
        self._mel_history.append(mel_log)

        # 12-bin Chroma + harmonic novelty
        chroma = [0.0] * 12
        for k, pc in self._chroma_bins:
            chroma[pc] += mag[k] * mag[k]
        chroma_sum = sum(chroma)
        if chroma_sum > 1e-9:
            chroma_norm = [c / chroma_sum for c in chroma]
            dominant_chroma = max(range(12), key=lambda idx: chroma_norm[idx])
            harm_diff = sum(abs(chroma_norm[i] - self._chroma_ema[i]) for i in range(12)) * 0.5
            harmonic_change = max(0.0, min(1.0, harm_diff))
            for i in range(12):
                self._chroma_ema[i] = 0.85 * self._chroma_ema[i] + 0.15 * chroma_norm[i]
        else:
            dominant_chroma = 0
            harmonic_change = 0.0

        # Structural section change: short-term (1s) vs long-term (6s) Mel EMA distance
        alpha_short = min(1.0, dt_hop / 1.0)
        alpha_long = min(1.0, dt_hop / 6.0)
        sec_diff = 0.0
        for i in range(self.num_mel_bands):
            self._mel_short_ema[i] = (1.0 - alpha_short) * self._mel_short_ema[i] + alpha_short * mel_log[i]
            self._mel_long_ema[i] = (1.0 - alpha_long) * self._mel_long_ema[i] + alpha_long * mel_log[i]
            sec_diff += abs(self._mel_short_ema[i] - self._mel_long_ema[i])
        section_change = max(0.0, min(1.0, (sec_diff / float(self.num_mel_bands)) * 1.5))

        # Adaptive SuperFlux + bass-kick thresholding -> onset strength
        combined_flux = superflux + 0.22 * bass_transient
        self._flux_history.append(combined_flux)
        mean_flux = sum(self._flux_history) / float(len(self._flux_history))
        onset_raw = max(0.0, combined_flux - max(0.015, 1.22 * mean_flux))
        onset_strength = 0.0 if is_silent else min(1.0, onset_raw * 7.5)
        self._onset_ring.append(0.0 if is_silent else onset_raw)

        # NeuralBeat tempo & PLL tracking
        beat = False
        downbeat = False
        if is_silent:
            self._bpm_confidence *= 0.80
            if self._bpm_confidence < 0.01:
                self._bpm_confidence = 0.0
            self._beat_phase = (self._beat_phase + dt_hop * (self._bpm / 60.0)) % 1.0
        else:
            if self._frame_count % 6 == 0:
                est_bpm, est_conf = self._estimate_tempo_from_onsets()
                if est_conf > 0.15:
                    if self._bpm_confidence < 0.25:
                        self._bpm = est_bpm
                    else:
                        self._bpm = 0.85 * self._bpm + 0.15 * est_bpm
                    self._bpm_confidence = 0.65 * self._bpm_confidence + 0.35 * est_conf
                else:
                    self._bpm_confidence *= 0.96

            prev_phase = self._beat_phase
            phase_inc = dt_hop * (self._bpm / 60.0)
            self._beat_phase = (prev_phase + phase_inc) % 1.0

            # PLL phase nudge toward 0.0 on strong causal onset
            if onset_strength > 0.18:
                err = self._beat_phase
                if err > 0.5:
                    err -= 1.0
                self._beat_phase = (self._beat_phase - 0.34 * onset_strength * err) % 1.0

            wrapped = (prev_phase + phase_inc) >= 1.0
            strong_onset_beat = (
                onset_strength > 0.34
                and (now - self._last_beat_time) >= 0.23
                and (self._beat_phase < 0.20 or self._beat_phase > 0.80 or self._bpm_confidence < 0.35)
            )
            if (wrapped and (self._bpm_confidence >= 0.22 or onset_strength > 0.12)) or strong_onset_beat:
                if (now - self._last_beat_time) >= 0.22:
                    beat = True
                    self._last_beat_time = now
                    self._beat_in_bar = (self._beat_in_bar + 1) % 4
                    downbeat = self._beat_in_bar == 0

        beat_period_ms = 60000.0 / max(40.0, self._bpm)
        next_beat_ms = max(0.0, min(2000.0, (1.0 - self._beat_phase) * beat_period_ms))

        return DspResult(
            bass=round(bass, 3),
            mid=round(mid, 3),
            high=round(high, 3),
            energy=round(energy, 3),
            loudness=round(loudness, 3),
            spectral_centroid=round(centroid, 3),
            spectral_rolloff=round(rolloff, 3),
            dominant_chroma=dominant_chroma,
            harmonic_change=round(harmonic_change, 3),
            section_change=round(section_change, 3),
            onset_strength=round(onset_strength, 3),
            beat=beat,
            downbeat=downbeat,
            beat_in_bar=self._beat_in_bar,
            beat_phase=round(self._beat_phase, 4),
            bpm=round(self._bpm, 1),
            bpm_confidence=round(self._bpm_confidence, 3),
            next_beat_ms=round(next_beat_ms, 1),
            is_silent=is_silent,
            timestamp_sec=now,
        )

    def process_samples(
        self, samples: list[float], timestamp_sec: float | None = None
    ) -> list[DspResult]:
        """Feed arbitrary-length float samples and return one DspResult per hop."""
        results: list[DspResult] = []
        idx = 0
        n = len(samples)
        while idx < n:
            take = min(self.hop_size, n - idx)
            # Shift ring left by take and append
            if take >= self.fft_size:
                self._ring = list(samples[idx + take - self.fft_size : idx + take])
                self._ring_filled = self.fft_size
            else:
                self._ring = self._ring[take:] + list(samples[idx : idx + take])
                self._ring_filled = min(self.fft_size, self._ring_filled + take)
            idx += take
            if self._ring_filled >= self.fft_size:
                results.append(self.process_frame(self._ring, timestamp_sec=timestamp_sec))
        return results

    def process_pcm_s16le(
        self, pcm_bytes: bytes, timestamp_sec: float | None = None
    ) -> list[DspResult]:
        """Decode signed 16-bit mono little-endian PCM bytes and run hop analysis."""
        count = len(pcm_bytes) // 2
        if count <= 0:
            return []
        raw = struct.unpack(f"<{count}h", pcm_bytes[: count * 2])
        samples = [s / 32768.0 for s in raw]
        return self.process_samples(samples, timestamp_sec=timestamp_sec)
