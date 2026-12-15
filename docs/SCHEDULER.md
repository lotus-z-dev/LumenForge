# Matter Hyper-Scheduler (`scheduler.py`)

`MatterHyperScheduler` protects your Matter bridge and guarantees snappy visual delivery without queue bloat:

1. **1-Slot Latest-Wins Mailboxes (`_LatestMailbox`):** Bounded `O(1)` memory per bulb. While waiting for pacing or network airtime, newer frames overwrite stale ones; workers pop the freshest command **after** `GlobalTokenBucket.acquire()`.
2. **Deadlines, Generations & Session Fencing:** Every `BulbCommand` carries `deadline`, `generation`, and `session_id`. On pause, disable, or security preemption, `async_preempt_and_fence()` increments `generation`, drains mailboxes, and cancels in-flight RPC tasks.
3. **True Per-Bulb AIMD + Slow-Bulb Isolation:** Multiplicative decrease (`* 0.65`) when RPC latency exceeds `120 ms` or errors occur; additive increase (`+ 0.5 Hz`) on healthy ACKs. Room cadence uses the fast-bulb 25th-percentile latency (`recommended_min_bulb_interval`) so a single 350 ms bulb never stalls faster peers.
4. **Circuit Breaker:** Opens for `15 s` after `3` consecutive timeouts/failures.
5. **Optional `PhotosensitiveGuard`.** The worker dampens rapid contrast candidates before channel splitting and applies both brightness and color output. The limiter operates on command estimates, with actual output dependent on the fixture. Calibration uses paced fades when the limiter is enabled.
6. **Honest Separated Telemetry:** Distinguishes `effect_calc_hz`, `actual_tx_rate_hz`, `ha_service_calls_sent`, `estimated_matter_cluster_ops`, `ha_call_latency_p50/p95/p99_ms`, and `ha_call_jitter_ms`.
