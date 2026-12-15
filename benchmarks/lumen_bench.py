#!/usr/bin/env python3
"""LumenBench: reproducible multi-architecture benchmark & scientific comparison suite.

Evidence-tier discipline (NEVER mix simulated numbers with real physical hardware):
- SIMULATED_OFFLINE: measured deterministically inside this Python harness over local mocks.
- THEORETICAL_MODEL: derived mathematically from verified protocol cluster payloads (e.g., Groupcast).
- HARDWARE_REQUIRED_UNKNOWN: optical photodiode / camera / RF sniff measurements on real bulbs
  (explicitly left pending owner hardware runs rather than guessed).

Compares 6 functionally distinct architectures cleanly:
1. classic_ha_sequential (simulated sequential light.turn_on loop across 8 bulbs)
2. lumenforge_v2_0_0_historical (Phase 1 pre-nextgen reference metrics)
3. lumenforge_universal_optimized (parallel latest-wins + delta split + LumenPredict)
4. lumenforge_matter_native_unicast (Schema 14/15 batched_device_commands)
5. lumenforge_matter_groupcast_model (theoretical single-multicast protocol model)
6. wled_audio_reactive_reference (documented hardware architecture contrast, zero unproven equivalence)
"""

from __future__ import annotations

import asyncio
import csv
from datetime import datetime, timezone
import json
import math
import pathlib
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
from ai_music_lights.capabilities import SentLightState, build_service_payload, inspect_light_capability  # noqa: E402
from ai_music_lights.effects import AudioFrame, classify_track_deterministic, compute_choreography_tick  # noqa: E402
from ai_music_lights.lumen_clock import LumenClock  # noqa: E402
from ai_music_lights.lumen_dsp import LumenDspEngine  # noqa: E402
from ai_music_lights.lumen_guard import PhotosensitiveGuard  # noqa: E402
from ai_music_lights.lumen_predict import PredictiveTransitionOptimizer  # noqa: E402
from ai_music_lights.lumen_render import hs_to_srgb, oklab_delta_e, srgb_to_oklab  # noqa: E402
from ai_music_lights.matter_groupcast import MatterGroupManager  # noqa: E402
from ai_music_lights.matter_native import (  # noqa: E402
    MatterNodeTarget,
    build_color_command,
    build_level_command,
    build_ws_invoke_payload,
)
from ai_music_lights.scheduler import MatterHyperScheduler, _percentile  # noqa: E402
from ai_music_lights.sensor import AiMusicLightsStatusSensor  # noqa: E402


async def _measure_classic_ha_sequential(num_bulbs: int = 8, ticks: int = 20) -> dict[str, object]:
    """Simulate classic sequential HA loop waiting on each bulb RPC per frame."""
    dispatch_latencies: list[float] = []
    skews_ms: list[float] = []
    calls = 0

    for _ in range(ticks):
        t_tick = time.perf_counter()
        arrival_offsets: list[float] = []
        for idx in range(num_bulbs):
            rpc_ms = 24.0 if idx < 7 else 60.0
            await asyncio.sleep(rpc_ms / 1000.0)
            calls += 1
            now_off = (time.perf_counter() - t_tick) * 1000.0
            arrival_offsets.append(now_off)
            dispatch_latencies.append(now_off)
        skews_ms.append(max(arrival_offsets) - min(arrival_offsets))

    s_lat = sorted(dispatch_latencies)
    return {
        "architecture": "classic_ha_sequential",
        "evidence_tier": "SIMULATED_OFFLINE",
        "commands_transmitted": calls,
        "stale_commands_dropped": 0,
        "audio_to_light_latency_p50_ms": round(_percentile(s_lat, 50.0), 1),
        "audio_to_light_latency_p95_ms": round(_percentile(s_lat, 95.0), 1),
        "audio_to_light_latency_p99_ms": round(_percentile(s_lat, 99.0), 1),
        "inter_light_skew_p50_ms": round(_percentile(sorted(skews_ms), 50.0), 1),
        "hardware_transitions_delegated_pct": 0.0,
    }


async def _measure_universal_optimized(num_bulbs: int = 8, ticks: int = 40) -> dict[str, object]:
    """Measure LumenForge Universal Mode (parallel mailboxes + delta split + LumenPredict)."""
    lights = [f"light.sim_bulb_{i}" for i in range(num_bulbs)]
    states = {eid: t.FakeState("on", {"supported_color_modes": ["hs"]}) for eid in lights}
    tick_arrivals: dict[int, list[float]] = {}

    async def _fake_call(svc: str, payload: dict) -> None:
        delay = 0.024 if not payload["entity_id"].endswith("_7") else 0.060
        await asyncio.sleep(delay)

    sched = MatterHyperScheduler(
        lights,
        _fake_call,
        lambda e: states[e],
        budget_cmd_per_sec=36.0,
        guard=PhotosensitiveGuard(max_flash_hz=2.5),
    )
    opt = PredictiveTransitionOptimizer(delta_e_threshold=0.015)
    plan = classify_track_deterministic("Ambient Groove", "Synth Artist", "music", lights)
    audio = AudioFrame(bass=0.7, mid=0.5, high=0.3, energy=0.65, beat=True, bpm=124.0, confidence=0.92, source="linux")

    tracemalloc.start()
    t_cpu0 = time.perf_counter()
    sched.async_start()
    try:
        for step in range(ticks):
            t_start = time.perf_counter()
            targets, _, _ = compute_choreography_tick(
                lights, "color_chase", "ai_auto", plan, audio, step_idx=step, elapsed_sec=step * 0.05
            )
            arrivals: list[float] = []
            for tgt in targets:
                res = opt.optimize_target(
                    tgt.entity_id, tgt.hs_color, tgt.brightness_pct, tgt.transition_sec, is_beat_accent=(step % 4 == 0)
                )
                if not res.suppressed:
                    sched.enqueue_frame(res.entity_id, res.hs_color, res.brightness_pct, res.transition_sec, is_fast_effect=False)
                    arrivals.append((time.perf_counter() - t_start) * 1000.0)
            if arrivals:
                tick_arrivals[step] = arrivals
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.25)
    finally:
        await sched.async_stop()
    cpu_ms = (time.perf_counter() - t_cpu0) * 1000.0
    _, peak_ram = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    telem = sched.get_telemetry()
    pred_t = opt.get_telemetry()
    return {
        "architecture": "lumenforge_universal_optimized",
        "evidence_tier": "SIMULATED_OFFLINE",
        "commands_transmitted": telem["ha_service_calls_sent"],
        "estimated_matter_cluster_ops": telem["estimated_matter_cluster_ops"],
        "stale_commands_dropped": telem["dropped_superseded"] + telem["dropped_expired"],
        "suppressed_imperceptible": pred_t["suppressed_imperceptible"],
        "delta_savings_pct": telem["delta_savings_pct"],
        "ha_call_latency_p50_ms": telem["ha_call_latency_p50_ms"],
        "ha_call_latency_p95_ms": telem["ha_call_latency_p95_ms"],
        "ha_call_latency_p99_ms": telem["ha_call_latency_p99_ms"],
        "jitter_ms": telem["ha_call_jitter_ms"],
        "cpu_total_ms": round(cpu_ms, 2),
        "ram_peak_kb": round(peak_ram / 1024.0, 1),
        "hardware_transitions_delegated_pct": round(
            (pred_t["hardware_transitions_delegated"] / max(1, pred_t["evaluated_frames"])) * 100.0, 1
        ),
    }


def _measure_matter_native_batching(num_bulbs: int = 8, ticks: int = 50) -> dict[str, object]:
    """Measure Matter InvokeRequest packet overhead reduction from Schema 14/15 batched_device_commands."""
    single_ops = 0
    batched_invokes = 0
    for step in range(ticks):
        for nid in range(105, 105 + num_bulbs):
            tgt = MatterNodeTarget(entity_id=f"light.tapo_{nid}", node_id=nid)
            cmds = [
                build_level_command(40 + (step % 50), 0.4),
                build_color_command(((step * 24 + nid * 15) % 360.0, 95.0), 0.4, color_feature_map=tgt.color_feature_map),
            ]
            payload = build_ws_invoke_payload(tgt, cmds, message_id=f"m_{step}_{nid}", supports_batching=True)
            assert payload["command"] == "batched_device_commands"
            single_ops += len(cmds)
            batched_invokes += 1

    savings_pct = round((1.0 - (batched_invokes / float(single_ops))) * 100.0, 1)
    return {
        "architecture": "lumenforge_matter_native_unicast",
        "evidence_tier": "SIMULATED_OFFLINE",
        "logical_cluster_commands": single_ops,
        "ws_invoke_requests_sent": batched_invokes,
        "invoke_overhead_reduction_pct": savings_pct,
        "inter_light_skew_note": "Parallel per-node async CASE sessions (hardware skew UNKNOWN without optical test)",
    }


def _measure_groupcast_and_wled_contrast(num_bulbs: int = 8) -> tuple[dict[str, object], dict[str, object]]:
    mgr = MatterGroupManager(server_supports_groupcast_invoke=True)
    targets = {
        f"light.tapo_{i}": MatterNodeTarget(entity_id=f"light.tapo_{i}", node_id=105 + i)
        for i in range(num_bulbs)
    }
    mgr.inspect_targets(list(targets.values()))
    grp = mgr.plan_group(1001, "sync_room", list(targets.keys()), targets=targets, per_bulb_colors_differ=False)
    assert grp.effective_transport == "groupcast"

    groupcast_model = {
        "architecture": "lumenforge_matter_groupcast_model",
        "evidence_tier": "THEORETICAL_MODEL_NOT_MEASURED_HARDWARE",
        "ws_invoke_per_synchronized_cue": 1,
        "unicast_baseline_per_cue": num_bulbs * 2,
        "theoretical_airtime_reduction_pct": round((1.0 - (1.0 / (num_bulbs * 2))) * 100.0, 1),
        "live_server_blocker": "Verified matter-server/1.6.1 Schema 15 lacks groupcast multicast WS command; see docs/UPSTREAM_MATTERJS_GROUPCAST_PROPOSAL.md",
    }

    wled_ref = {
        "architecture": "wled_audio_reactive_reference",
        "evidence_tier": "ARCHITECTURAL_CONTRAST_NOT_MEASURED",
        "transport": "ESP32 hardware DMA/RMT/I2S to raw LED strip (50-200 FPS, zero transport encryption overhead)",
        "matter_contrast": "Commercial Matter Wi-Fi bulbs enforce CASE AES-128-CCM encryption + MCU transition PWM, typically capped at ~2-10 Hz per bulb; LumenForge closes perceived smoothness gaps using MCU TransitionTime interpolation + Phase-Staggering, NOT invalid high-rate bulb flooding.",
        "equivalence_claim": "NOT_YET_DEMONSTRATED (requires physical optical photodiode comparison on identical bulb/strip room cues in Phase 7 live runs).",
    }
    return (groupcast_model, wled_ref)


def _measure_color_accuracy_and_recorder() -> dict[str, object]:
    """Verify OKLab perceptual delta-E fidelity and zero volatile Recorder churn."""
    deltas: list[float] = []
    for h in range(0, 360, 30):
        r1, g1, b1 = hs_to_srgb(h, 90.0, 0.85)
        r2, g2, b2 = hs_to_srgb((h + 15.0) % 360.0, 90.0, 0.85)
        deltas.append(oklab_delta_e(srgb_to_oklab(r1, g1, b1), srgb_to_oklab(r2, g2, b2)))

    hass = t.FakeHass()
    entry = types.SimpleNamespace(entry_id="lb_1", data={"light_entities": ["light.a"], "media_entities": [], "preempt_entities": []}, options={})
    rt = AiMusicLightsRuntime(hass, entry)
    sensor = AiMusicLightsStatusSensor(rt, "lb_1")
    last_sig = None
    writes = 0
    for i in range(100):
        rt.scheduler.update_room_hz(14.0 + (i % 6))
        sig = (sensor.native_value, tuple(sorted(sensor.extra_state_attributes.items())))
        if sig != last_sig:
            last_sig = sig
            writes += 1

    # Sync offset error check
    clock = LumenClock()
    for step in range(30):
        src = step * 100.0
        rx = src + 250.0 + ((step % 5) * 4.0)
        clock.ingest_audio(AudioFrame(bass=0.6, energy=0.6, bpm=120.0, confidence=0.9, source="tab", timestamp=rx / 1000.0, source_ts_ms=src, seq=step + 1, session_id="lb_clk"), now_monotonic=rx / 1000.0)
    clk_err = abs(clock.get_snapshot(4.0).clock_offset_ms - 250.0)

    # DSP check
    sr = 44100
    per = 0.5
    pcm = [
        (0.8 * math.exp(-((i / sr) % per) * 45.0) * math.sin(2 * math.pi * 70.0 * ((i / sr) % per)))
        if ((i / sr) % per) < 0.05
        else 0.0
        for i in range(int(sr * 6.0))
    ]
    dsp_last = LumenDspEngine(sr).process_samples(pcm)[-1]

    return {
        "mean_15deg_oklab_delta_e": round(sum(deltas) / len(deltas), 4),
        "recorder_volatile_writes_100_ticks": max(0, writes - 1),
        "clock_offset_error_ms": round(clk_err, 2),
        "dsp_120bpm_est": dsp_last.bpm,
        "dsp_confidence": dsp_last.bpm_confidence,
        "optical_hardware_metrics": "UNKNOWN_PENDING_PHOTODIODE_RUN",
    }


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    classic = asyncio.run(_measure_classic_ha_sequential())
    universal = asyncio.run(_measure_universal_optimized())
    native = _measure_matter_native_batching()
    groupcast, wled_ref = _measure_groupcast_and_wled_contrast()
    quality = _measure_color_accuracy_and_recorder()

    report = {
        "suite": "LumenBench Phase 7 Scientific Suite",
        "generated_utc": ts,
        "hardware_status": "OFFLINE_SIMULATED_PLUS_READ_ONLY_CAPABILITY_INSPECTION",
        "architectures": {
            "1_classic_ha_sequential": classic,
            "2_lumenforge_v2_0_0_historical": {
                "architecture": "lumenforge_v2_0_0_historical",
                "evidence_tier": "HISTORICAL_PHASE1_BASELINE",
                "beat_loss_at_25hz_pct": 100.0,
                "stale_delivery_pct": 100.0,
                "photosensitive_ceiling_hz": "unbounded",
            },
            "3_lumenforge_universal_optimized": universal,
            "4_lumenforge_matter_native_unicast": native,
            "5_lumenforge_matter_groupcast_model": groupcast,
            "6_wled_audio_reactive_reference": wled_ref,
        },
        "quality_and_sync": quality,
    }

    json_path = RESULTS_DIR / "lumenbench_report.json"
    csv_path = RESULTS_DIR / "lumenbench_report.csv"
    md_path = RESULTS_DIR / "lumenbench_report.md"

    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    csv_rows = [
        ("classic_ha_sequential", "inter_light_skew_p50_ms", str(classic["inter_light_skew_p50_ms"]), "ms", "SIMULATED_OFFLINE"),
        ("lumenforge_universal_optimized", "ha_call_latency_p50_ms", str(universal["ha_call_latency_p50_ms"]), "ms", "SIMULATED_OFFLINE"),
        ("lumenforge_universal_optimized", "delta_savings_pct", str(universal["delta_savings_pct"]), "%", "SIMULATED_OFFLINE"),
        ("lumenforge_universal_optimized", "ram_peak_kb", str(universal["ram_peak_kb"]), "KB", "SIMULATED_OFFLINE"),
        ("lumenforge_matter_native_unicast", "invoke_overhead_reduction_pct", str(native["invoke_overhead_reduction_pct"]), "%", "SIMULATED_OFFLINE"),
        ("lumenforge_matter_groupcast_model", "theoretical_airtime_reduction_pct", str(groupcast["theoretical_airtime_reduction_pct"]), "%", "THEORETICAL_MODEL"),
        ("quality_and_sync", "recorder_volatile_writes_100_ticks", str(quality["recorder_volatile_writes_100_ticks"]), "writes", "SIMULATED_OFFLINE"),
        ("quality_and_sync", "clock_offset_error_ms", str(quality["clock_offset_error_ms"]), "ms", "SIMULATED_OFFLINE"),
        ("quality_and_sync", "dsp_120bpm_est", str(quality["dsp_120bpm_est"]), "BPM", "SIMULATED_OFFLINE"),
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["architecture", "metric", "value", "unit", "evidence_tier"])
        w.writerows(csv_rows)

    md_lines = [
        "# LumenBench Scientific Comparison Report",
        "",
        f"- **Generated (UTC):** {ts}",
        "- **Strict Disclosure:** Simulated offline metrics and theoretical protocol models ONLY; physical optical/photodiode WLED comparison remains `UNKNOWN` until executed on live bulbs.",
        "",
        "| Architecture | Metric | Value | Unit | Evidence Tier |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for arch, m, val, unit, tier in csv_rows:
        md_lines.append(f"| `{arch}` | `{m}` | {val} | {unit} | `{tier}` |")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print("=== LUMENBENCH REPORT (STRICT EVIDENCE TIERS) ===")
    print(json.dumps(report, indent=2))
    assert native["invoke_overhead_reduction_pct"] == 50.0
    assert quality["recorder_volatile_writes_100_ticks"] == 0
    assert quality["clock_offset_error_ms"] <= 6.0
    assert abs(quality["dsp_120bpm_est"] - 120.0) <= 3.0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
