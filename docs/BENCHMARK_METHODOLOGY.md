# Benchmark Methodology (`BENCHMARK_METHODOLOGY.md`)

## Evidence Tiers (Mandatory Separation)
1. **`SIMULATED_OFFLINE`:** Deterministic software harness using mocked Home Assistant/bulb transports and synthetic deterministic PCM (`benchmarks/run_baseline.py`, `benchmarks/lumen_bench.py`).
2. **`THEORETICAL_MODEL`:** Exact protocol packet math (e.g., 1 multicast Groupcast op vs `2N` unicast ops per synchronized cue).
3. **`HARDWARE_REQUIRED` (`UNKNOWN` until executed live):** Physical photodiode / camera / packet-capture measurements on real commercial bulbs and WLED reference strips.

## Reproducible Local Suites
- `python3 benchmarks/run_baseline.py` -> `benchmarks/results/phase1_4_baseline_simulated.{json,csv,md}`
- `python3 benchmarks/lumen_bench.py` -> `benchmarks/results/lumenbench_report.{json,csv,md}`

## Protocol for Future Live Optical Hardware Validation (On Real Room Hardware)
1. Place an optical photodiode sensor (e.g., ESP32 ADC sampling >= 1 kHz) equidistant from (a) Matter Wi-Fi bulbs driven by LumenForge and (b) a functionally comparable WLED strip playing identical low-contrast smooth transitions and synthetic 120 BPM click/kick tracks.
2. Record audio-to-photon P50/P95/P99 latency, inter-bulb rise-time skew, and transition smoothness separately.
3. Publish raw negative/positive limitations alongside hardware firmware versions (`COMPATIBILITY.md`) without cherry-picking.
