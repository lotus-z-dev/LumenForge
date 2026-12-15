#!/usr/bin/env python3
"""Offline simulated baseline benchmark suite for LumenForge Phase 1 (Foundation).

IMPORTANT: All measurements produced by this script are SIMULATED OFFLINE HARNESS
METRICS (not real Matter hardware or optical measurements). Real hardware validation
requires physical Matter bulbs and an external matterjs-server/HA environment.
"""

from __future__ import annotations

import asyncio
import csv
from datetime import datetime, timezone
import json
import pathlib
import statistics
import sys
import time
import tracemalloc
import types

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS_DIR = REPO_ROOT / "tests"
RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
sys.path.insert(0, str(TESTS_DIR))

import test_ai_music_lights as t  # noqa: E402
from ai_music_lights import AiMusicLightsRuntime  # noqa: E402
from ai_music_lights.audio_ws import AudioFrameStore  # noqa: E402
from ai_music_lights.effects import classify_track_deterministic, compute_choreography_tick  # noqa: E402
from ai_music_lights.lumen_guard import PhotosensitiveGuard  # noqa: E402
from ai_music_lights.scheduler import MatterHyperScheduler  # noqa: E402
from ai_music_lights.sensor import AiMusicLightsStatusSensor  # noqa: E402


async def _bench_scheduler_heterogeneous() -> dict[str, object]:
    lights = [f"light.sim_bulb_{i}" for i in range(8)]
    states = {eid: t.FakeState("on", {"supported_color_modes": ["hs"]}) for eid in lights}

    async def _fake_call(svc: str, payload: dict) -> None:
        eid = payload["entity_id"]
        delay = 0.350 if eid == "light.sim_bulb_7" else 0.025
        await asyncio.sleep(delay)

    sched = MatterHyperScheduler(
        lights,
        _fake_call,
        lambda e: states[e],
        budget_cmd_per_sec=28.0,
        guard=PhotosensitiveGuard(max_flash_hz=2.5),
    )
    sched.async_start()
    try:
        for step in range(40):
            for i, eid in enumerate(lights):
                sched.enqueue_frame(
                    eid,
                    ((step * 15 + i * 30) % 360, 100.0),
                    20 + (step % 4) * 5,
                    0.0,
                    is_fast_effect=True,
                )
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.4)
    finally:
        await sched.async_stop()

    telem = sched.get_telemetry()
    fast_sent = [b["sent"] for b in telem["bulbs"] if b["entity_id"] != "light.sim_bulb_7"]
    slow_sent = [b["sent"] for b in telem["bulbs"] if b["entity_id"] == "light.sim_bulb_7"][0]
    fast_p50 = statistics.median([b["p50_ms"] for b in telem["bulbs"] if b["entity_id"] != "light.sim_bulb_7"])
    slow_p50 = [b["p50_ms"] for b in telem["bulbs"] if b["entity_id"] == "light.sim_bulb_7"][0]
    return {
        "fast_bulb_sent_median": statistics.median(fast_sent),
        "slow_bulb_sent": slow_sent,
        "fast_bulb_p50_ms": round(fast_p50, 1),
        "slow_bulb_p50_ms": round(slow_p50, 1),
        "recommended_min_bulb_interval_s": round(sched.recommended_min_bulb_interval(), 3),
        "ha_call_latency_p50_ms": telem["ha_call_latency_p50_ms"],
        "ha_call_latency_p95_ms": telem["ha_call_latency_p95_ms"],
        "ha_call_latency_p99_ms": telem["ha_call_latency_p99_ms"],
        "ha_call_jitter_ms": telem["ha_call_jitter_ms"],
        "ha_service_calls_sent": telem["ha_service_calls_sent"],
        "dropped_superseded": telem["dropped_superseded"],
        "dropped_expired": telem["dropped_expired"],
    }


async def _bench_latest_wins_contention() -> dict[str, object]:
    states = {"light.b0": t.FakeState("on", {"supported_color_modes": ["hs"]})}
    dispatched: list[int] = []

    async def _fake_call(svc: str, payload: dict) -> None:
        dispatched.append(int(payload.get("brightness_pct", -1)))

    sched = MatterHyperScheduler(
        ["light.b0"],
        _fake_call,
        lambda e: states[e],
        budget_cmd_per_sec=4.0,
        default_fast_ttl_sec=0.50,
    )
    sched._bucket._tokens = 0.0
    sched._bucket._last_refill = time.monotonic()
    sched.async_start()
    try:
        sched.enqueue_frame("light.b0", (180.0, 100.0), 10, 0.0, is_fast_effect=True)
        await asyncio.sleep(0.02)
        sched.enqueue_frame("light.b0", (180.0, 100.0), 90, 0.0, is_fast_effect=True)
        await asyncio.sleep(0.32)
    finally:
        await sched.async_stop()

    stale_delivered = 1 if 10 in dispatched else 0
    return {
        "dispatched_values": dispatched,
        "stale_command_delivered": stale_delivered,
        "stale_delivery_pct": round((stale_delivered / max(1, len(dispatched))) * 100.0, 1),
    }


def _bench_choreography_cpu() -> dict[str, object]:
    lights = [f"light.sim_bulb_{i}" for i in range(8)]
    plan = classify_track_deterministic("Test Track", "Test Artist", "music", lights)
    tracemalloc.start()
    t0 = time.perf_counter()
    for i in range(1000):
        compute_choreography_tick(lights, "spatial_strobe", "ai_auto", plan, None, step_idx=i, elapsed_sec=i * 0.05)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "ticks": 1000,
        "total_ms": round(dt_ms, 2),
        "per_tick_us": round(dt_ms, 2),
        "peak_mem_kb": round(peak_bytes / 1024.0, 1),
    }


def _bench_audio_beat_preservation() -> dict[str, object]:
    store = AudioFrameStore(max_hz=20.0, timeout_sec=2.5)
    beats_sent = 0
    beats_consumed = 0
    for i in range(125):  # 5s @ 25Hz (40ms step vs 50ms rate cap)
        now = 100.0 + i * 0.04
        is_beat = (i % 12 == 1)
        if is_beat:
            beats_sent += 1
        store.ingest(
            {"bass": 0.9 if is_beat else 0.2, "mid": 0.3, "high": 0.2, "energy": 0.5, "beat": is_beat, "source": "tab"},
            now=now,
        )
        frame = store.get_active_frame(now=now + 0.005, consume_beat=True)
        if frame and frame.beat:
            beats_consumed += 1
    loss_pct = round((1.0 - (beats_consumed / max(1, beats_sent))) * 100.0, 1)
    return {
        "beats_sent": beats_sent,
        "beats_consumed": beats_consumed,
        "beat_loss_pct": loss_pct,
        "rate_dropped_scalar_frames": store.rate_dropped_frames,
    }


def _bench_photosensitive_guard() -> dict[str, object]:
    guard = PhotosensitiveGuard(max_flash_hz=2.5)
    high_contrast_jumps = 0
    prev_b = 100
    duration_sec = 4.0
    steps = int(duration_sec / 0.1)  # 10 Hz strobe stress test
    for i in range(steps):
        now = 10.0 + i * 0.1
        target_b = 100 if i % 2 == 0 else 1
        res = guard.enforce("light.sim_0", target_b, 0.0, prev_brightness_pct=prev_b, now=now)
        if abs(res.brightness_pct - prev_b) >= 25 and res.transition_sec < 0.25:
            high_contrast_jumps += 1
        prev_b = res.brightness_pct
    observed_hz = round(high_contrast_jumps / duration_sec, 2)
    return {
        "attempted_hz": 10.0,
        "observed_high_contrast_hz": observed_hz,
        "clamped_frames": guard.clamped_frames,
        "ceiling_hz": guard.max_flash_hz,
    }


def _bench_recorder_writes() -> dict[str, object]:
    hass = t.FakeHass()
    entry = types.SimpleNamespace(
        entry_id="bench_e1",
        data={"light_entities": [f"light.sim_{i}" for i in range(8)], "media_entities": [], "preempt_entities": []},
        options={},
    )
    rt = AiMusicLightsRuntime(hass, entry)
    sensor = AiMusicLightsStatusSensor(rt, "bench_e1")
    last_sig = None
    writes = 0
    # Simulate 100 steady playback UI notification checks
    for i in range(100):
        rt.scheduler.update_room_hz(18.0 + (i % 5))
        sig = (sensor.native_value, tuple(sorted(sensor.extra_state_attributes.items())))
        if sig != last_sig:
            last_sig = sig
            writes += 1
    return {
        "steady_playback_ticks": 100,
        "status_sensor_state_writes": writes,
        "volatile_writes_after_init": max(0, writes - 1),
    }


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    cpu = _bench_choreography_cpu()
    audio = _bench_audio_beat_preservation()
    contention = asyncio.run(_bench_latest_wins_contention())
    hetero = asyncio.run(_bench_scheduler_heterogeneous())
    guard = _bench_photosensitive_guard()
    recorder = _bench_recorder_writes()

    report = {
        "benchmark_type": "SIMULATED_OFFLINE_HARNESS_NOT_REAL_HARDWARE",
        "phase": "Phase 1 — Foundation (v2.1.0-dev)",
        "generated_utc": ts,
        "metrics": {
            "choreography_cpu": cpu,
            "audio_beat_preservation": audio,
            "latest_wins_contention": contention,
            "scheduler_heterogeneous_1x350ms": hetero,
            "photosensitive_guard": guard,
            "recorder_churn": recorder,
        },
    }

    json_path = RESULTS_DIR / "phase1_baseline_simulated.json"
    csv_path = RESULTS_DIR / "phase1_baseline_simulated.csv"
    md_path = RESULTS_DIR / "phase1_baseline_simulated.md"

    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    rows = [
        ("beat_loss_pct_at_25hz", "100.0", str(audio["beat_loss_pct"]), "%", "SIMULATED"),
        ("stale_cmd_delivery_pct", "100.0", str(contention["stale_delivery_pct"]), "%", "SIMULATED"),
        ("fast_bulb_p50_ms_with_350ms_peer", "n/a", str(hetero["fast_bulb_p50_ms"]), "ms", "SIMULATED"),
        ("slow_bulb_p50_ms", "n/a", str(hetero["slow_bulb_p50_ms"]), "ms", "SIMULATED"),
        ("recommended_min_bulb_interval_s", "0.200+", str(hetero["recommended_min_bulb_interval_s"]), "s", "SIMULATED"),
        ("photosensitive_high_contrast_hz", "10.0 (unbounded)", str(guard["observed_high_contrast_hz"]), "Hz", "SIMULATED"),
        ("volatile_recorder_writes_100_ticks", "up to 100", str(recorder["volatile_writes_after_init"]), "writes", "SIMULATED"),
        ("choreography_1000_ticks_ms", "46.23", str(cpu["total_ms"]), "ms", "SIMULATED"),
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "v2_0_0_baseline", "phase1_measured", "unit", "evidence_tier"])
        writer.writerows(rows)

    md_lines = [
        "# LumenForge Phase 1 Simulated Baseline Report",
        "",
        f"- **Generated (UTC):** {ts}",
        "- **Evidence Tier:** `SIMULATED_OFFLINE_HARNESS_NOT_REAL_HARDWARE`",
        "",
        "| Metric | v2.0.0 Baseline | Phase 1 Measured | Unit |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for m, b, p, u, _ in rows:
        md_lines.append(f"| `{m}` | {b} | {p} | {u} |")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("=== SIMULATED (OFFLINE HARNESS — NOT REAL HARDWARE) ===")
    print(json.dumps(report, indent=2))
    print(f"Exported JSON: {json_path}")
    print(f"Exported CSV:  {csv_path}")
    print(f"Exported MD:   {md_path}")

    assert audio["beat_loss_pct"] == 0.0, f"Expected 0% beat loss, got {audio['beat_loss_pct']}"
    assert contention["stale_command_delivered"] == 0, "Stale command was delivered under contention"
    assert guard["observed_high_contrast_hz"] <= 2.5, "Photosensitive guard exceeded 2.5 Hz ceiling"
    assert recorder["volatile_writes_after_init"] == 0, "Unexpected volatile Recorder writes"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
