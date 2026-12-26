"""LumenClock: shared monotonic musical clock, offset/drift estimator, and stage latency compensation."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import time
from typing import Any

from .effects import AudioFrame


@dataclass(frozen=True)
class LatencyBreakdown:
    """Explicit stage-by-stage timing model from sound card to bulb photon."""

    audio_capture_ms: float
    dsp_ms: float
    transport_ms: float
    scheduler_queue_ms: float
    matter_rpc_ms: float
    physical_response_ms: float
    user_sync_offset_ms: float

    @property
    def pipeline_ms(self) -> float:
        """Total uncompensated pipeline latency in milliseconds."""
        return round(
            max(0.0, self.audio_capture_ms)
            + max(0.0, self.dsp_ms)
            + max(0.0, self.transport_ms)
            + max(0.0, self.scheduler_queue_ms)
            + max(0.0, self.matter_rpc_ms)
            + max(0.0, self.physical_response_ms),
            2,
        )

    @property
    def effective_lead_ms(self) -> float:
        """Compensated per-bulb anticipation window clamped safely to [0, 450] ms."""
        return round(max(0.0, min(450.0, self.pipeline_ms + self.user_sync_offset_ms)), 2)


@dataclass(frozen=True)
class ClockSnapshot:
    """Projected monotonic musical clock state."""

    bpm: float
    bpm_confidence: float
    beat_phase: float
    beat_in_bar: int
    bar_phase: float
    next_beat_ms: float
    clock_offset_ms: float
    clock_drift_ppm: float
    is_synced: bool
    late_events_dropped: int
    sync_resets: int
    user_sync_offset_ms: float


class LumenClock:
    """NTP-style minimum-delay offset & drift estimator + musical phase projector."""

    def __init__(
        self,
        *,
        user_sync_offset_ms: float = 0.0,
        max_late_ms: float = 250.0,
        discontinuity_ms: float = 500.0,
        window_size: int = 32,
    ) -> None:
        self._user_sync_offset_ms = self._clamp_user_offset(user_sync_offset_ms)
        self._max_late_ms = max(40.0, float(max_late_ms))
        self._discontinuity_ms = max(100.0, float(discontinuity_ms))
        self._offset_samples: deque[tuple[float, float]] = deque(maxlen=max(8, int(window_size)))

        self._has_offset = False
        self._clock_offset_ms = 0.0
        self._clock_drift_ppm = 0.0
        self._session_id = ""
        self._is_synced = False
        self._late_events_dropped = 0
        self._sync_resets = 0
        self._last_discontinuity_reset_ts = -10.0

        now = time.monotonic()
        self._anchor_time = now
        self._anchor_phase = 0.0
        self._bpm = 122.0
        self._bpm_confidence = 0.0
        self._beat_in_bar = 0
        self._was_silent = False
        self._silent_since: float | None = None

    @staticmethod
    def _clamp_user_offset(offset_ms: float) -> float:
        val = float(offset_ms)
        if not math.isfinite(val):
            return 0.0
        return max(-250.0, min(250.0, val))

    @property
    def user_sync_offset_ms(self) -> float:
        return self._user_sync_offset_ms

    def set_user_sync_offset_ms(self, offset_ms: float) -> float:
        if isinstance(offset_ms, bool):
            return self._user_sync_offset_ms
        try:
            val = float(offset_ms)
        except (TypeError, ValueError):
            return self._user_sync_offset_ms
        if not math.isfinite(val):
            return self._user_sync_offset_ms
        self._user_sync_offset_ms = max(-250.0, min(250.0, val))
        return self._user_sync_offset_ms

    def reset(self, *, count_reset: bool = False) -> None:
        """Clear offset/drift estimators and reset phase anchor cleanly."""
        self._offset_samples.clear()
        self._has_offset = False
        self._clock_offset_ms = 0.0
        self._clock_drift_ppm = 0.0
        self._is_synced = False
        self._bpm_confidence = 0.0
        self._was_silent = False
        self._silent_since = None
        if count_reset:
            self._sync_resets += 1

    def _update_offset_and_drift(self, rx_ms: float, src_ms: float) -> bool:
        """Update min-delay offset & drift estimator; returns True if a discontinuity reset occurred."""
        raw_offset_ms = rx_ms - src_ms
        if not self._has_offset:
            self._offset_samples.append((rx_ms, raw_offset_ms))
            self._clock_offset_ms = raw_offset_ms
            self._has_offset = True
            return False

        # Re-establish baseline on sudden sender clock jumps (> 500 ms), rate-limited to prevent reset floods.
        if abs(raw_offset_ms - self._clock_offset_ms) > self._discontinuity_ms:
            now_sec = rx_ms / 1000.0
            if (now_sec - self._last_discontinuity_reset_ts) >= 2.0:
                self._last_discontinuity_reset_ts = now_sec
                self._offset_samples.clear()
                self._offset_samples.append((rx_ms, raw_offset_ms))
                self._clock_offset_ms = raw_offset_ms
                self._clock_drift_ppm = 0.0
                self._sync_resets += 1
                return True
            return False

        self._offset_samples.append((rx_ms, raw_offset_ms))
        n = len(self._offset_samples)
        xs = [p[0] for p in self._offset_samples]
        ys = [p[1] for p in self._offset_samples]
        span_ms = xs[-1] - xs[0]

        slope = 0.0
        if n >= 8 and span_ms >= 2000.0:
            mean_x = sum(xs) / float(n)
            mean_y = sum(ys) / float(n)
            denom = sum((x - mean_x) ** 2 for x in xs)
            if denom > 1e-6:
                slope = sum((x - mean_x) * (y - mean_y) for x, y in self._offset_samples) / denom
                # Clamp extreme transient slopes to physical quartz bounds (+/- 500 ppm)
                slope = max(-500e-6, min(500e-6, slope))
            self._clock_drift_ppm = round(slope * 1_000_000.0, 2)
        else:
            self._clock_drift_ppm = 0.0

        # Project every window sample along estimated drift to rx_ms, then take the low-percentile
        # minimum-delay envelope so positive network queuing jitter does not skew the offset.
        detrended = sorted(y + slope * (rx_ms - x) for x, y in self._offset_samples)
        idx = min(len(detrended) - 1, max(0, int(0.1 * len(detrended))))
        self._clock_offset_ms = detrended[idx]
        return False

    def ingest_audio(
        self, frame: AudioFrame, now_monotonic: float | None = None
    ) -> bool:
        """Ingest one validated AudioFrame, enforce late-event drop, and sync musical phase."""
        now = time.monotonic() if now_monotonic is None else float(now_monotonic)
        if frame.session_id and frame.session_id != self._session_id:
            if self._session_id:
                self.reset(count_reset=True)
            self._session_id = frame.session_id

        # Silence recovery reset after > 1.5s continuous silence
        if frame.is_silent:
            if self._silent_since is None:
                self._silent_since = now
            self._was_silent = True
        else:
            if self._was_silent and self._silent_since is not None and (now - self._silent_since) > 1.5:
                self._sync_resets += 1
                self._anchor_time = now
            self._was_silent = False
            self._silent_since = None

        rx_ms = now * 1000.0
        discontinuity = False
        if frame.source_ts_ms is not None:
            discontinuity = self._update_offset_and_drift(rx_ms, float(frame.source_ts_ms))
            expected_rx_ms = float(frame.source_ts_ms) + self._clock_offset_ms
            event_age_ms = max(0.0, rx_ms - expected_rx_ms)
        else:
            event_age_ms = max(0.0, (now - frame.timestamp) * 1000.0)

        if (not discontinuity) and event_age_ms > self._max_late_ms:
            self._late_events_dropped += 1
            return False

        self._bpm = max(40.0, min(240.0, float(frame.bpm)))
        self._bpm_confidence = max(0.0, min(1.0, float(frame.confidence)))
        self._beat_in_bar = max(0, min(3, int(frame.beat_in_bar)))

        # Anchor at exact arrival/event time with phase derived from explicit beat or beat_phase/next_beat_ms
        if frame.beat:
            anchor_phase = 0.0
        elif frame.beat_phase > 0.0:
            anchor_phase = float(frame.beat_phase) % 1.0
        elif frame.next_beat_ms > 0.0:
            period_ms = 60000.0 / self._bpm
            anchor_phase = max(0.0, min(0.999, 1.0 - (frame.next_beat_ms / period_ms)))
        else:
            anchor_phase = self.project_phase(now)[0]

        event_offset_sec = min(0.15, event_age_ms / 1000.0)
        self._anchor_time = now - event_offset_sec
        self._anchor_phase = anchor_phase
        self._is_synced = True
        return True

    def project_phase(
        self, now_monotonic: float, lead_time_sec: float = 0.0
    ) -> tuple[float, int, float, float]:
        """Project continuous (beat_phase, beat_in_bar, bar_phase, next_beat_ms) ahead by lead_time_sec."""
        dt = max(0.0, (float(now_monotonic) - self._anchor_time) + float(lead_time_sec))
        beats_elapsed = dt * (self._bpm / 60.0)
        total_phase = self._anchor_phase + beats_elapsed
        beat_phase = total_phase % 1.0
        whole_beats = int(math.floor(total_phase))
        beat_in_bar = (self._beat_in_bar + whole_beats) % 4
        bar_phase = ((beat_in_bar + beat_phase) / 4.0) % 1.0
        period_ms = 60000.0 / max(40.0, self._bpm)
        next_beat_ms = max(0.0, min(2000.0, (1.0 - beat_phase) * period_ms))
        return (beat_phase, beat_in_bar, bar_phase, next_beat_ms)

    def get_latency_breakdown(
        self,
        matter_rpc_ms: float,
        *,
        audio_capture_ms: float = 11.6,
        dsp_ms: float = 2.0,
        transport_ms: float = 8.0,
        scheduler_queue_ms: float = 5.0,
        physical_response_ms: float = 15.0,
    ) -> LatencyBreakdown:
        """Build explicit per-stage latency model for a bulb."""
        return LatencyBreakdown(
            audio_capture_ms=audio_capture_ms,
            dsp_ms=dsp_ms,
            transport_ms=transport_ms,
            scheduler_queue_ms=scheduler_queue_ms,
            matter_rpc_ms=max(0.0, float(matter_rpc_ms)),
            physical_response_ms=physical_response_ms,
            user_sync_offset_ms=self._user_sync_offset_ms,
        )

    def get_bulb_lead_time_sec(
        self,
        matter_rpc_ms: float,
        *,
        audio_capture_ms: float = 11.6,
        dsp_ms: float = 2.0,
        transport_ms: float = 8.0,
        scheduler_queue_ms: float = 5.0,
        physical_response_ms: float = 15.0,
    ) -> float:
        """Return compensated per-bulb lead window in seconds."""
        bd = self.get_latency_breakdown(
            matter_rpc_ms,
            audio_capture_ms=audio_capture_ms,
            dsp_ms=dsp_ms,
            transport_ms=transport_ms,
            scheduler_queue_ms=scheduler_queue_ms,
            physical_response_ms=physical_response_ms,
        )
        return bd.effective_lead_ms / 1000.0

    def get_snapshot(self, now_monotonic: float | None = None) -> ClockSnapshot:
        now = time.monotonic() if now_monotonic is None else float(now_monotonic)
        beat_phase, beat_in_bar, bar_phase, next_beat_ms = self.project_phase(now)
        return ClockSnapshot(
            bpm=round(self._bpm, 1),
            bpm_confidence=round(self._bpm_confidence, 3),
            beat_phase=round(beat_phase, 4),
            beat_in_bar=beat_in_bar,
            bar_phase=round(bar_phase, 4),
            next_beat_ms=round(next_beat_ms, 1),
            clock_offset_ms=round(self._clock_offset_ms, 2),
            clock_drift_ppm=round(self._clock_drift_ppm, 2),
            is_synced=self._is_synced,
            late_events_dropped=self._late_events_dropped,
            sync_resets=self._sync_resets,
            user_sync_offset_ms=round(self._user_sync_offset_ms, 1),
        )

    def get_telemetry(self, now_monotonic: float | None = None) -> dict[str, Any]:
        snap = self.get_snapshot(now_monotonic)
        return {
            "bpm": snap.bpm,
            "bpm_confidence": snap.bpm_confidence,
            "beat_phase": snap.beat_phase,
            "beat_in_bar": snap.beat_in_bar,
            "bar_phase": snap.bar_phase,
            "next_beat_ms": snap.next_beat_ms,
            "clock_offset_ms": snap.clock_offset_ms,
            "clock_drift_ppm": snap.clock_drift_ppm,
            "is_synced": snap.is_synced,
            "late_events_dropped": snap.late_events_dropped,
            "sync_resets": snap.sync_resets,
            "user_sync_offset_ms": snap.user_sync_offset_ms,
        }
