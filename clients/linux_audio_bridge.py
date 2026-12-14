#!/usr/bin/env python3
"""Optional headless Linux/Crostini PipeWire/PulseAudio monitor loopback bridge.

Captures ONLY internal desktop playback monitor audio (zero microphone!) and
streams 6-float DSP energy/beat telemetry to Home Assistant's authenticated
WebSocket API. Requires HA_URL and HA_TOKEN in environment variables.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from urllib.parse import urlparse

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def build_ws_url(ha_url: str) -> str:
    """Validate HA_URL and enforce TLS (wss://) for all non-loopback hosts."""
    parsed = urlparse(ha_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("HA_URL must be a valid http(s):// URL.")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise ValueError("Refusing plaintext http/ws for non-loopback HA_URL; use https://.")
    ws_scheme = "wss" if parsed.scheme == "https" else "ws"
    return f"{ws_scheme}://{parsed.netloc}/api/websocket"


def compute_band_energies(pcm_s16le: bytes) -> tuple[float, float, float, float]:
    """Compute rough Bass, Mid, High, and RMS energy from 16-bit mono PCM samples."""
    count = len(pcm_s16le) // 2
    if count < 4:
        return (0.0, 0.0, 0.0, 0.0)
    samples = struct.unpack(f"<{count}h", pcm_s16le[: count * 2])

    lp = 0.0
    bass_sq = 0.0
    mid_sq = 0.0
    high_sq = 0.0
    prev = 0.0
    alpha = 0.085
    for raw in samples:
        s = raw / 32768.0
        lp = lp + alpha * (s - lp)
        diff = s - prev
        prev = s
        hp = diff * 0.5
        mid = s - lp - hp
        bass_sq += lp * lp
        mid_sq += mid * mid
        high_sq += hp * hp

    bass = min(1.0, math.sqrt(bass_sq / count) * 3.5)
    mid = min(1.0, math.sqrt(mid_sq / count) * 3.5)
    high = min(1.0, math.sqrt(high_sq / count) * 4.5)
    energy = min(1.0, bass * 0.55 + mid * 0.30 + high * 0.15)
    return (round(bass, 3), round(mid, 3), round(high, 3), round(energy, 3))


def detect_monitor_command() -> list[str]:
    """Select PipeWire or PulseAudio monitor loopback command (never microphone)."""
    if shutil.which("parec"):
        return ["parec", "--format=s16le", "--channels=1", "--rate=16000", "--device=@DEFAULT_MONITOR@"]
    if shutil.which("pw-cat"):
        return ["pw-cat", "--record", "--format=s16", "--channels=1", "--rate=16000", "-"]
    raise RuntimeError("Neither parec nor pw-cat found on this system.")


async def stream_loopback(ha_url: str, ha_token: str) -> None:
    """Connect to Home Assistant WebSocket and stream 6-float DSP frames at ~15 Hz."""
    try:
        import websockets  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("Install Python 'websockets' package to run linux_audio_bridge.py") from exc

    ws_url = build_ws_url(ha_url)
    cmd = detect_monitor_command()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    prev_bass = 0.0
    last_beat = 0.0
    bpm = 122.0
    msg_id = 1
    chunk_bytes = 2048  # 1024 samples @ 16kHz (~64 ms)

    try:
        async with websockets.connect(ws_url) as ws:
            await ws.recv()  # auth_required
            await ws.send(json.dumps({"type": "auth", "access_token": ha_token}))
            auth_resp = json.loads(await ws.recv())
            if auth_resp.get("type") != "auth_ok":
                raise RuntimeError("Home Assistant WebSocket authentication failed.")

            print(f"Connected to {ws_url}; streaming loopback DSP (zero microphone).")
            while proc.stdout is not None:
                raw = await asyncio.to_thread(proc.stdout.read, chunk_bytes)
                if not raw:
                    break
                bass, mid, high, energy = compute_band_energies(raw)
                now = time.monotonic()
                beat = (bass - prev_bass) > 0.14 and (now - last_beat) > 0.24
                if beat:
                    dt = now - last_beat
                    if 0.25 <= dt <= 1.5:
                        bpm = round(0.7 * bpm + 0.3 * (60.0 / dt), 1)
                    last_beat = now
                prev_bass = bass

                await ws.send(
                    json.dumps({
                        "id": msg_id,
                        "type": "ai_music_lights/audio_frame",
                        "bass": bass,
                        "mid": mid,
                        "high": high,
                        "energy": energy,
                        "beat": beat,
                        "bpm": bpm,
                        "next_beat_ms": 0,
                        "source": "linux",
                    })
                )
                msg_id += 1
                await ws.recv()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)


def main() -> int:
    ha_url = os.environ.get("HA_URL", "").strip()
    ha_token = os.environ.get("HA_TOKEN", "").strip()
    if not ha_url or not ha_token:
        print("ERROR: HA_URL and HA_TOKEN environment variables are required.", file=sys.stderr)
        return 1
    try:
        asyncio.run(stream_loopback(ha_url, ha_token))
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
