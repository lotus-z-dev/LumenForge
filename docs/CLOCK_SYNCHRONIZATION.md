# LumenClock Temporal Synchronization (`lumen_clock.py`)

`LumenClock` aligns what the listener *hears* with when each physical smart bulb changes state.

## Architecture
- **NTP-Style Minimum-Delay Offset Estimator:** Collects bounded `(rx_ms, rx_ms - source_ts_ms)` tuples in a 32-slot deque. Detrends linear quartz drift (`clock_drift_ppm`, clamped +/- 500 ppm) and selects the 10th-percentile minimum-delay baseline so positive Wi-Fi queuing spikes never bias the clock offset (`0.5–0.96 ms` error measured under `0–30 ms` jitter).
- **Resilience & Discontinuity Resets:** Automatically resets offset/drift tracking on `session_id` change, sender clock jump `> 500 ms`, or resumption after `> 1.5 s` silence.
- **Late-Event Drop (`> 250 ms`):** Drops stale telemetry arriving past `max_late_ms` instead of flashing late beats.
- **6-Stage Latency Model (`LatencyBreakdown`):**
  - `audio_capture_ms` + `dsp_ms` + `transport_ms` + `scheduler_queue_ms` + empirical `matter_rpc_ms` + `physical_response_ms` + `user_sync_offset_ms` (`-250..+250 ms`), clamped safely to `[0, 450] ms`.
- **Anti-Drift Choreography Loop (`__init__.py`):** Advances monotonic `next_deadline += sleep_sec` instead of cumulative relative `asyncio.sleep()` drift.
