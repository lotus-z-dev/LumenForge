# LumenForge Benchmarks & Scientific Evidence Tiers

> **Scientific Integrity Rule:** LumenForge NEVER presents simulated offline numbers as real physical Matter bulb measurements, and NEVER claims unproven equivalence to WLED.

---

## Measured Simulated Offline Baselines (`benchmarks/run_baseline.py` & `benchmarks/lumen_bench.py`)

Reproducible locally with zero hardware:
```bash
python3 benchmarks/run_baseline.py
python3 benchmarks/lumen_bench.py
```

### Summary of Directly Observed Offline Results (`v3.0.0`)

| Metric | v2.0.0 Baseline | LumenForge `v3.0.0` (Measured) | Evidence Tier |
| :--- | :--- | :--- | :--- |
| **Beat loss at 25 Hz audio rate** | Up to `100%` (rate-dropped beats) | **`0.0%`** (`11/11` beats delivered) | `SIMULATED_OFFLINE` |
| **Stale command delivery under contention** | Up to `100%` (FIFO pop before wait) | **`0.0%`** (`0` stale commands delivered) | `SIMULATED_OFFLINE` |
| **Photosensitive high-contrast ceiling** | Unbounded (`10.0 Hz`) | **`1.75 Hz`** (`<= 2.5 Hz` enforced) | `SIMULATED_OFFLINE` |
| **Recorder volatile state writes (100 steady ticks)** | Up to `100` | **`0`** volatile writes after init | `SIMULATED_OFFLINE` |
| **LumenDSP 120 BPM latency & error** | 48 kHz hardcoded, no confidence | **`1.142 ms/hop`**, `120.2 BPM` (`0.2` err), `0` vibrato false beats | `SIMULATED_OFFLINE` |
| **LumenClock offset error (`0–30 ms` jitter)** | None | **`0.5–0.96 ms`** | `SIMULATED_OFFLINE` |
| **LumenPredict imperceptible frame suppression** | `0.0%` | **`75.8%`** (`delta_E < 0.015` filtered) | `SIMULATED_OFFLINE` |
| **Matter Native `batched_device_commands` reduction** | `2` WS invokes (Level + Color) | **`50.0%`** WS invoke reduction (`400` vs `800`) | `SIMULATED_OFFLINE` |
| **Matter Groupcast cue airtime reduction** | `16` unicast ops / 8 bulbs | **`93.8%`** (`1` multicast op / cue) | `THEORETICAL_MODEL` |
| **Optical photodiode skew & WLED parity** | `UNKNOWN` | **`UNKNOWN` (hardware test pending)** | `HARDWARE_REQUIRED` |

Generated machine-readable artifacts live in `benchmarks/results/` (`JSON`, `CSV`, and `Markdown`). See [docs/BENCHMARK_METHODOLOGY.md](docs/BENCHMARK_METHODOLOGY.md) for the protocol to record physical optical measurements on live bulbs.
