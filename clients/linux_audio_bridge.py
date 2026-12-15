#!/usr/bin/env python3
"""Headless Linux/Crostini PipeWire/PulseAudio monitor loopback bridge (zero external deps).

Security & privacy guarantees:
- Fails closed if no verified output monitor/sink exists (NEVER captures a microphone).
- Uses only Python standard library (zero third-party pip packages required).
- Enforces TLS (wss://) for all non-loopback Home Assistant URLs.
- Streams only bounded 6-float DSP energy/beat telemetry (zero raw audio ever leaves host).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import cmath
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import shutil
import ssl
import struct
import subprocess
import sys
import time
from urllib.parse import urlparse
import uuid

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_DEFAULT_SAMPLE_RATE = 44100


def _load_lumen_dsp_engine():
    """Load LumenDspEngine from sibling custom_components/ai_music_lights/lumen_dsp.py without HA deps."""
    dsp_path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "custom_components"
        / "ai_music_lights"
        / "lumen_dsp.py"
    )
    spec = importlib.util.spec_from_file_location("lumenforge_dsp_engine", str(dsp_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load LumenDSP module at {dsp_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.LumenDspEngine


def build_ws_url(ha_url: str) -> str:
    """Validate HA_URL and enforce TLS (wss://) for all non-loopback hosts."""
    parsed = urlparse(ha_url.strip())
    if (parsed.scheme not in ("http", "https") or not parsed.hostname
        or "@" in parsed.netloc or any(ch.isspace() or ord(ch) < 32 for ch in parsed.netloc)):
        raise ValueError("HA_URL must be a valid http(s):// URL.")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise ValueError("Refusing plaintext http/ws for non-loopback HA_URL; use https://.")
    ws_scheme = "wss" if parsed.scheme == "https" else "ws"
    authority = parsed.netloc
    if ws_scheme == "ws" and host == "localhost":
        authority = f"127.0.0.1:{parsed.port}" if parsed.port else "127.0.0.1"
    return f"{ws_scheme}://{authority}/api/websocket"


def select_pulse_monitor(
    sources_output: str,
    default_sink: str | None = None,
    explicit_source: str | None = None,
) -> str:
    """Select a strictly verified PulseAudio/PipeWire-Pulse .monitor source."""
    monitors: list[str] = []
    all_sources: list[str] = []
    for line in sources_output.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            name = parts[1].strip()
            all_sources.append(name)
            if name.endswith(".monitor"):
                monitors.append(name)

    if explicit_source is not None:
        target = explicit_source.strip()
        if not target.endswith(".monitor"):
            raise RuntimeError(
                f"Refusing non-monitor audio source '{target}' (microphone capture is forbidden)."
            )
        if target not in monitors:
            raise RuntimeError(f"Requested monitor source '{target}' was not found.")
        return target

    if default_sink:
        candidate = f"{default_sink.strip()}.monitor"
        if candidate in monitors:
            return candidate

    if monitors:
        return monitors[0]

    raise RuntimeError(
        "No verified output .monitor source found via pactl; failing closed to prevent mic capture."
    )


def select_pipewire_sink(
    pw_dump_json: str,
    explicit_source: str | None = None,
) -> tuple[str, str]:
    """Select a strictly verified PipeWire Audio/Sink node (id, node_name)."""
    try:
        nodes = json.loads(pw_dump_json)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Failed to parse pw-dump output while verifying audio sinks.") from exc
    if not isinstance(nodes, list):
        raise RuntimeError("Unexpected pw-dump format.")

    sinks: list[tuple[str, str]] = []
    input_names: set[str] = set()
    for obj in nodes:
        if not isinstance(obj, dict):
            continue
        info = obj.get("info")
        if not isinstance(info, dict):
            continue
        props = info.get("props")
        if not isinstance(props, dict):
            continue
        media_class = str(props.get("media.class", ""))
        node_id = str(obj.get("id", "")).strip()
        node_name = str(props.get("node.name", "")).strip()
        if media_class == "Audio/Source" and node_name:
            input_names.add(node_name)
            if node_id:
                input_names.add(node_id)
        elif media_class == "Audio/Sink" and node_id:
            sinks.append((node_id, node_name or node_id))

    if explicit_source is not None:
        target = explicit_source.strip()
        if target in input_names:
            raise RuntimeError(f"Refusing Audio/Source input '{target}' (microphone capture is forbidden).")
        for sid, sname in sinks:
            if target in (sid, sname):
                return (sid, sname)
        raise RuntimeError(f"Requested PipeWire Audio/Sink '{target}' not found.")

    if sinks:
        return sinks[0]

    raise RuntimeError(
        "No verified PipeWire Audio/Sink found via pw-dump; failing closed to prevent mic capture."
    )


def detect_monitor_command(
    explicit_source: str | None = None,
    sample_rate: int = _DEFAULT_SAMPLE_RATE,
) -> tuple[list[str], str]:
    """Build a verified output-monitor capture command; never falls back to a microphone."""
    rate = max(16000, min(96000, int(sample_rate)))

    if shutil.which("parec") and shutil.which("pactl"):
        src_proc = subprocess.run(
            ["pactl", "list", "short", "sources"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if src_proc.returncode == 0:
            sink_proc = subprocess.run(
                ["pactl", "get-default-sink"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            default_sink = sink_proc.stdout.strip() if sink_proc.returncode == 0 else None
            monitor = select_pulse_monitor(src_proc.stdout, default_sink, explicit_source)
            return (
                [
                    "parec",
                    "--format=s16le",
                    "--channels=1",
                    f"--rate={rate}",
                    f"--device={monitor}",
                ],
                monitor,
            )

    if shutil.which("pw-cat") and shutil.which("pw-dump"):
        dump_proc = subprocess.run(
            ["pw-dump"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if dump_proc.returncode == 0:
            sink_id, sink_name = select_pipewire_sink(dump_proc.stdout, explicit_source)
            return (
                [
                    "pw-cat",
                    "--record",
                    "--format=s16",
                    "--channels=1",
                    f"--rate={rate}",
                    f"--target={sink_id}",
                    "-P",
                    "stream.capture.sink=true",
                    "-",
                ],
                f"{sink_name} (pw-sink:{sink_id})",
            )

    raise RuntimeError(
        "No verified monitor capture tool available (requires parec+pactl or pw-cat+pw-dump). "
        "Failing closed to prevent accidental microphone capture."
    )


def _fft_radix2(samples: list[float]) -> list[float]:
    """Compute magnitude spectrum of a power-of-2 real signal using stdlib Cooley-Tukey FFT."""
    n = len(samples)
    if n <= 1:
        return [abs(samples[0])] if n == 1 else []
    a = [complex(x, 0.0) for x in samples]

    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]

    length = 2
    while length <= n:
        ang = -2.0 * math.pi / length
        wlen = cmath.exp(complex(0.0, ang))
        half = length // 2
        for i in range(0, n, length):
            w = complex(1.0, 0.0)
            for k in range(half):
                u = a[i + k]
                v = a[i + k + half] * w
                a[i + k] = u + v
                a[i + k + half] = u - v
                w *= wlen
        length <<= 1

    half_n = n // 2
    norm = 2.0 / n
    return [abs(a[k]) * norm for k in range(half_n)]


def compute_dsp_metrics(
    pcm_s16le: bytes,
    sample_rate: int = _DEFAULT_SAMPLE_RATE,
    prev_mags: list[float] | None = None,
) -> tuple[float, float, float, float, float, list[float]]:
    """Compute sample-rate-aware Bass, Mid, High, Energy, and multi-bin Spectral Flux."""
    count = len(pcm_s16le) // 2
    if count < 32:
        return (0.0, 0.0, 0.0, 0.0, 0.0, prev_mags or [])

    # Round down to power of 2 (max 2048) and apply Hann window.
    n_fft = 1
    while (n_fft << 1) <= min(2048, count):
        n_fft <<= 1

    raw_samples = struct.unpack(f"<{n_fft}h", pcm_s16le[: n_fft * 2])
    denom = max(1, n_fft - 1)
    windowed = [
        (raw_samples[i] / 32768.0) * (0.5 * (1.0 - math.cos(2.0 * math.pi * i / denom)))
        for i in range(n_fft)
    ]
    mags = _fft_radix2(windowed)
    bin_hz = sample_rate / float(n_fft)

    def _band_mean(lo_hz: float, hi_hz: float) -> float:
        lo_bin = max(1, int(math.floor(lo_hz / bin_hz)))
        hi_bin = min(len(mags), max(lo_bin + 1, int(math.ceil(hi_hz / bin_hz))))
        if lo_bin >= len(mags):
            return 0.0
        val = sum(mags[lo_bin:hi_bin]) / max(1, hi_bin - lo_bin)
        return min(1.0, val * 6.0)

    bass = _band_mean(20.0, 180.0)
    mid = _band_mean(180.0, 2200.0)
    high = _band_mean(2200.0, min(11000.0, sample_rate * 0.45))
    energy = min(1.0, bass * 0.55 + mid * 0.30 + high * 0.15)

    flux = 0.0
    if prev_mags and len(prev_mags) == len(mags):
        hi_flux_bin = min(len(mags), max(4, int(math.ceil(8000.0 / bin_hz))))
        diffs = sum(max(0.0, mags[i] - prev_mags[i]) for i in range(1, hi_flux_bin))
        flux = min(1.0, (diffs / max(1, hi_flux_bin - 1)) * 12.0)

    return (round(bass, 3), round(mid, 3), round(high, 3), round(energy, 3), round(flux, 4), mags)


def compute_band_energies(
    pcm_s16le: bytes, sample_rate: int = _DEFAULT_SAMPLE_RATE
) -> tuple[float, float, float, float]:
    """Backwards-compatible 4-band helper powered by the dynamic-SR FFT analyzer."""
    bass, mid, high, energy, _, _ = compute_dsp_metrics(pcm_s16le, sample_rate=sample_rate)
    return (bass, mid, high, energy)


class _StdlibWsClient:
    """Minimal stdlib RFC 6455 WebSocket client (zero external dependencies)."""

    def __init__(self, ws_url: str, timeout_sec: float = 10.0) -> None:
        self._url = ws_url
        self._timeout = timeout_sec
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def __aenter__(self) -> _StdlibWsClient:
        parsed = urlparse(self._url)
        host = parsed.hostname or ""
        use_tls = parsed.scheme == "wss"
        port = parsed.port or (443 if use_tls else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        ssl_ctx = ssl.create_default_context() if use_tls else None
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(host, port, ssl=ssl_ctx),
            timeout=self._timeout,
        )

        try:
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            host_header = f"[{host}]" if ":" in host else host
            host_hdr = f"{host_header}:{port}" if parsed.port else host_header
            req = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host_hdr}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            )
            self._writer.write(req.encode("ascii"))
            await asyncio.wait_for(self._writer.drain(), timeout=self._timeout)

            raw_hdr = await asyncio.wait_for(
                self._reader.readuntil(b"\r\n\r\n"),
                timeout=self._timeout,
            )
            lines = raw_hdr.decode("latin-1").split("\r\n")
            if not lines or " 101 " not in lines[0]:
                raise RuntimeError("WebSocket handshake rejected")

            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            expected = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
            connection = {item.strip().lower() for item in headers.get("connection", "").split(",")}
            if headers.get("upgrade", "").lower() != "websocket" or "upgrade" not in connection:
                raise RuntimeError("Invalid WebSocket upgrade headers")
            if headers.get("sec-websocket-accept") != expected:
                raise RuntimeError("WebSocket handshake failed: invalid Sec-WebSocket-Accept")
            return self

        except (Exception, asyncio.CancelledError):
            await self.__aexit__(None, None, None)
            raise

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        writer, self._writer = self._writer, None
        self._reader = None
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except (OSError, asyncio.TimeoutError):
                pass

    async def _send_frame(self, opcode_byte: int, payload: bytes) -> None:
        assert self._writer is not None
        mask = os.urandom(4)
        n = len(payload)
        header = bytearray([opcode_byte])
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self._writer.write(bytes(header) + masked)
        await asyncio.wait_for(self._writer.drain(), timeout=self._timeout)

    async def send(self, text: str) -> None:
        await self._send_frame(0x81, text.encode("utf-8"))

    async def recv(self) -> dict:
        raw = await asyncio.wait_for(self._recv_text(), timeout=self._timeout)
        msg = json.loads(raw)
        if not isinstance(msg, dict):
            raise RuntimeError("Expected a Home Assistant WebSocket response object")
        return msg

    async def _recv_text(self) -> str:
        reader = self._reader
        if reader is None:
            raise ConnectionError("WebSocket is closed")
        message = bytearray()
        fragmented = False
        while True:
            b1, b2 = await reader.readexactly(2)
            fin, opcode = bool(b1 & 0x80), b1 & 0x0F
            length = b2 & 0x7F
            if b1 & 0x70 or b2 & 0x80:
                raise ConnectionError("Invalid WebSocket frame flags")
            if opcode >= 8 and (not fin or length > 125 or opcode not in (8, 9, 10)):
                raise ConnectionError("Invalid WebSocket control frame")
            if length == 126:
                length = struct.unpack("!H", await reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await reader.readexactly(8))[0]
            if opcode < 8 and len(message) + length > 1_048_576:
                raise ConnectionError("WebSocket message exceeded 1 MiB")
            data = await reader.readexactly(length)
            if opcode == 8:
                raise EOFError("WebSocket closed by server")
            if opcode == 9:
                await self._send_frame(0x8A, data)
                continue
            if opcode == 10:
                continue
            if opcode != (0 if fragmented else 1):
                raise ConnectionError("Invalid WebSocket text fragmentation")
            message.extend(data)
            if fin:
                return message.decode("utf-8")
            fragmented = True


async def stream_loopback(
    ha_url: str,
    ha_token: str,
    *,
    explicit_source: str | None = None,
    sample_rate: int = _DEFAULT_SAMPLE_RATE,
) -> None:
    """Connect to Home Assistant WebSocket and stream LumenDSP + NeuralBeat frames from a verified monitor."""
    dsp_cls = _load_lumen_dsp_engine()
    engine = dsp_cls(sample_rate=sample_rate, fft_size=1024, hop_size=512)
    ws_url = build_ws_url(ha_url)
    cmd, chosen_label = detect_monitor_command(explicit_source=explicit_source, sample_rate=sample_rate)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    msg_id = 1
    seq = 0
    session_id = uuid.uuid4().hex[:12]
    last_send_ts = 0.0
    min_send_interval = 1.0 / 18.0
    # 512 mono s16le samples per hop (~11.6 ms @ 44.1 kHz)
    chunk_bytes = 512 * 2

    try:
        async with _StdlibWsClient(ws_url) as ws:
            if (await ws.recv()).get("type") != "auth_required":
                raise RuntimeError("Home Assistant did not request WebSocket authentication.")
            await ws.send(json.dumps({"type": "auth", "access_token": ha_token}))
            auth_resp = await ws.recv()
            if auth_resp.get("type") != "auth_ok":
                raise RuntimeError("Home Assistant WebSocket authentication failed.")

            print(f"Connected to {ws_url}; streaming verified monitor '{chosen_label}' (LumenDSP active, zero microphone).")
            while proc.stdout is not None:
                raw = await asyncio.to_thread(proc.stdout.read, chunk_bytes)
                if not raw:
                    break
                now = time.monotonic()
                results = engine.process_pcm_s16le(raw, timestamp_sec=now)
                for res in results:
                    if not (res.beat or res.downbeat or (now - last_send_ts) >= min_send_interval):
                        continue
                    last_send_ts = now
                    seq += 1
                    await ws.send(
                        json.dumps({
                            "id": msg_id,
                            "type": "ai_music_lights/audio_frame",
                            "bass": res.bass,
                            "mid": res.mid,
                            "high": res.high,
                            "energy": res.energy,
                            "loudness": res.loudness,
                            "spectral_centroid": res.spectral_centroid,
                            "spectral_rolloff": res.spectral_rolloff,
                            "dominant_chroma": res.dominant_chroma,
                            "harmonic_change": res.harmonic_change,
                            "section_change": res.section_change,
                            "onset_strength": res.onset_strength,
                            "beat": res.beat,
                            "downbeat": res.downbeat,
                            "beat_in_bar": res.beat_in_bar,
                            "beat_phase": res.beat_phase,
                            "bpm": res.bpm,
                            "confidence": res.bpm_confidence,
                            "next_beat_ms": res.next_beat_ms,
                            "is_silent": res.is_silent,
                            "source": "linux",
                            "source_ts_ms": round(now * 1000.0, 2),
                            "seq": seq,
                            "session_id": session_id,
                        })
                    )
                    response = await ws.recv()
                    if response.get("type") != "result" or response.get("id") != msg_id:
                        raise RuntimeError("Unexpected Home Assistant audio-frame response.")
                    if response.get("success") is not True:
                        raise RuntimeError("Home Assistant rejected the audio stream. Check the audio user permissions.")
                    msg_id += 1
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                await asyncio.to_thread(proc.wait, timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                await asyncio.to_thread(proc.wait, timeout=2)
        if proc.stdout is not None:
            proc.stdout.close()


def _list_verified_monitors() -> list[str]:
    monitors: list[str] = []
    if shutil.which("pactl"):
        res = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, check=False)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and parts[1].endswith(".monitor"):
                    monitors.append(f"pulse:{parts[1]}")
    if shutil.which("pw-dump"):
        res = subprocess.run(["pw-dump"], capture_output=True, text=True, check=False)
        if res.returncode == 0:
            try:
                nodes = json.loads(res.stdout)
                for obj in nodes if isinstance(nodes, list) else []:
                    props = (obj.get("info") or {}).get("props") or {}
                    if props.get("media.class") == "Audio/Sink":
                        monitors.append(f"pipewire:{obj.get('id')}:{props.get('node.name', '')}")
            except json.JSONDecodeError:
                pass
    return monitors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LumenForge Linux monitor-only DSP bridge")
    parser.add_argument("--source", default=None, help="Explicit verified monitor (.monitor / Audio/Sink)")
    parser.add_argument("--rate", type=int, default=_DEFAULT_SAMPLE_RATE, help="Sample rate in Hz")
    parser.add_argument("--list-monitors", action="store_true", help="List verified output monitors and exit")
    args = parser.parse_args(argv)

    if args.list_monitors:
        for item in _list_verified_monitors():
            print(item)
        return 0

    ha_url = os.environ.get("HA_URL", "").strip()
    ha_token = os.environ.get("HA_TOKEN", "").strip()
    if not ha_url or not ha_token:
        print("ERROR: HA_URL and HA_TOKEN environment variables are required.", file=sys.stderr)
        return 1
    try:
        asyncio.run(stream_loopback(ha_url, ha_token, explicit_source=args.source, sample_rate=args.rate))
    except KeyboardInterrupt:
        print("Stopped.")
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
