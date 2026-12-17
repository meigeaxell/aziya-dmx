from __future__ import annotations

import array
import cmath
import json
import math
import random
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

from models.venue import atomic_write_text

try:
    import sounddevice as sd  # type: ignore[import-not-found]
except Exception:
    sd = None

NUM_BARS = 28
DEFAULT_SAMPLE_RATE = 44100
FFT_SIZE = 1024

# Precomputed Hann window, bit-reversal table, and radix-2 FFT twiddle factors (zero numpy dependency)
_HANN = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (FFT_SIZE - 1)) for i in range(FFT_SIZE)]
_FFT_BITS = FFT_SIZE.bit_length() - 1
_BIT_REV = [int(f"{i:0{_FFT_BITS}b}"[::-1], 2) for i in range(FFT_SIZE)]
_TWIDDLES: list[list[complex]] = []
_len = 2
while _len <= FFT_SIZE:
    _half = _len // 2
    _step = -2.0 * math.pi / _len
    _TWIDDLES.append([cmath.rect(1.0, _step * k) for k in range(_half)])
    _len <<= 1


def _rfft_magnitudes(samples: Sequence[float]) -> list[float]:
    """Pure-Python 1024-point radix-2 FFT returning magnitudes for bins 0..N/2 (~0.8 ms)."""
    a = [complex(samples[_BIT_REV[i]] * _HANN[_BIT_REV[i]], 0.0) for i in range(FFT_SIZE)]
    length = 2
    lvl = 0
    while length <= FFT_SIZE:
        half = length // 2
        w_tbl = _TWIDDLES[lvl]
        for start in range(0, FFT_SIZE, length):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * w_tbl[k]
                a[start + k] = u + v
                a[start + k + half] = u - v
        length <<= 1
        lvl += 1
    inv = 1.0 / (FFT_SIZE * 0.25)
    return [abs(a[i]) * inv for i in range(FFT_SIZE // 2 + 1)]


def _bin_for_freq(freq_hz: float, sr: int) -> int:
    n_bins = FFT_SIZE // 2 + 1
    idx = int(round(freq_hz * FFT_SIZE / max(1, sr)))
    return max(1, min(n_bins - 1, idx))


def sounddevice_available() -> bool:
    return sd is not None


def list_input_devices() -> list[tuple[int, str]]:
    """Return available audio input devices as (device_index, display_name)."""
    if sd is None:
        return []
    out: list[tuple[int, str]] = []
    try:
        default_in = None
        try:
            default_in = sd.default.device[0]
        except Exception:
            pass
        for idx, info in enumerate(sd.query_devices()):
            if int(info.get("max_input_channels", 0)) <= 0:
                continue
            name = str(info.get("name", f"Device {idx}")).strip()
            if idx == default_in:
                name = f"★ {name}"
            out.append((idx, name))
    except Exception:
        return []
    return out


@dataclass
class AudioSettings:
    device_name: str = ""
    gain: float = 1.0
    agc_enabled: bool = True
    beat_threshold: float = 0.42
    noise_gate: float = 0.08
    bass_high_hz: float = 150.0
    cooldown_ms: int = 210
    # Light reaction controls
    react_speed: bool = True
    speed_min: float = 0.35
    speed_max: float = 1.85
    react_dimmer: bool = True
    dimmer_depth: float = 0.45
    react_color: bool = False
    color_every_beats: int = 4
    react_flash: bool = False
    react_scene: bool = False
    scene_every_beats: int = 32

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioSettings:
        valid = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        kwargs = {k: v for k, v in data.items() if k in valid}
        try:
            return cls(**kwargs)
        except Exception:
            return cls()

    def save(self, path: str | Path) -> None:
        atomic_write_text(path, json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n")

    @classmethod
    def load(cls, path: str | Path) -> AudioSettings:
        p = Path(path)
        if not p.is_file():
            return cls()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return cls.from_dict(raw)
        except Exception:
            pass
        return cls()


@dataclass
class AudioFrame:
    bars: list[float] = field(default_factory=lambda: [0.0] * NUM_BARS)
    peaks: list[float] = field(default_factory=lambda: [0.0] * NUM_BARS)
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    level: float = 0.0
    is_silent: bool = True
    beat_pulse: float = 0.0
    beat_count: int = 0
    strong_beat_count: int = 0
    bpm: float = 0.0
    agc_gain: float = 1.0


class AudioAnalyzer:
    """Real-time FFT spectrum & bass beat detector (pure Python stdlib, zero numpy)."""

    def __init__(self, settings: AudioSettings | None = None, sample_rate: int = DEFAULT_SAMPLE_RATE) -> None:
        self.settings = settings or AudioSettings()
        self.sample_rate = max(8000, int(sample_rate))
        self._ring: list[float] = [0.0] * FFT_SIZE
        self._bars: list[float] = [0.0] * NUM_BARS
        self._peaks: list[float] = [0.0] * NUM_BARS
        self._bass_hist: deque[float] = deque(maxlen=28)
        self._beat_times: deque[float] = deque(maxlen=12)
        self._agc_env = 0.12
        self._last_beat_t = -10.0
        self._beat_pulse = 0.0
        self._beat_count = 0
        self._strong_beat_count = 0
        self._bpm = 0.0
        self._last_feed_t = 0.0
        self._band_edges = self._build_band_edges(self.sample_rate)
        self._lock = threading.Lock()
        self._latest = AudioFrame()

    @staticmethod
    def _build_band_edges(sr: int) -> list[tuple[int, int]]:
        n_bins = FFT_SIZE // 2 + 1
        f_min = 35.0
        f_max = min(14000.0, sr * 0.45)
        ratio = f_max / f_min
        edges: list[tuple[int, int]] = []
        for i in range(NUM_BARS):
            f0 = f_min * (ratio ** (i / NUM_BARS))
            f1 = f_min * (ratio ** ((i + 1) / NUM_BARS))
            lo = _bin_for_freq(f0, sr)
            hi = max(lo + 1, min(n_bins, _bin_for_freq(f1, sr)))
            edges.append((lo, hi))
        return edges

    def set_sample_rate(self, sr: int) -> None:
        sr = max(8000, int(sr))
        with self._lock:
            if sr != self.sample_rate:
                self.sample_rate = sr
                self._band_edges = self._build_band_edges(sr)

    def reset(self) -> None:
        with self._lock:
            self._ring = [0.0] * FFT_SIZE
            self._bars = [0.0] * NUM_BARS
            self._peaks = [0.0] * NUM_BARS
            self._bass_hist.clear()
            self._beat_times.clear()
            self._beat_pulse = 0.0
            self._bpm = 0.0
            self._latest = AudioFrame()

    def feed_int16_bytes(self, raw_bytes: bytes | bytearray | memoryview, now_t: float | None = None) -> AudioFrame:
        arr = array.array("h")
        arr.frombytes(raw_bytes)
        inv = 1.0 / 32768.0
        return self.feed([v * inv for v in arr], now_t=now_t)

    def feed(self, samples: Sequence[float], now_t: float | None = None) -> AudioFrame:
        t = time.monotonic() if now_t is None else float(now_t)
        n_in = len(samples)
        if n_in == 0:
            return self.snapshot()

        with self._lock:
            dt = max(0.005, min(0.2, t - self._last_feed_t)) if self._last_feed_t > 0.0 else 0.023
            self._last_feed_t = t

            if n_in >= FFT_SIZE:
                self._ring = [float(x) for x in samples[-FFT_SIZE:]]
            else:
                self._ring = self._ring[n_in:] + [float(x) for x in samples]

            cfg = self.settings
            ring = self._ring
            rms = math.sqrt(sum(x * x for x in ring) / FFT_SIZE + 1e-12)
            if cfg.agc_enabled:
                if rms > self._agc_env:
                    self._agc_env = self._agc_env * 0.85 + rms * 0.15
                else:
                    self._agc_env = max(0.015, self._agc_env * 0.992 + rms * 0.008)
                agc_gain = min(14.0, max(0.4, 0.22 / max(0.015, self._agc_env)))
            else:
                agc_gain = 1.0

            total_gain = max(0.05, float(cfg.gain)) * agc_gain
            scaled = [x * total_gain for x in ring]
            level = min(1.0, rms * total_gain * 2.2)

            spec = _rfft_magnitudes(scaled)
            n_bins = len(spec)

            atk = 0.65
            rel = 0.22
            denom_bars = max(1, NUM_BARS - 1)
            for i, (lo, hi) in enumerate(self._band_edges):
                cnt = max(1, hi - lo)
                val = sum(spec[lo:hi]) / cnt
                lift = 1.0 + 0.55 * (i / denom_bars)
                target = min(1.0, math.sqrt(max(0.0, val * lift * 1.45)))
                cur = self._bars[i]
                nxt = cur + (target - cur) * (atk if target > cur else rel)
                self._bars[i] = nxt
                if nxt >= self._peaks[i]:
                    self._peaks[i] = nxt
                else:
                    self._peaks[i] = max(nxt, self._peaks[i] - 0.55 * dt)

            bass_hi = max(80.0, min(300.0, float(cfg.bass_high_hz)))
            b_lo = _bin_for_freq(38.0, self.sample_rate)
            b_hi = max(b_lo + 1, min(n_bins, _bin_for_freq(bass_hi, self.sample_rate)))
            m_hi = max(b_hi + 1, min(n_bins, _bin_for_freq(2200.0, self.sample_rate)))
            h_hi = max(m_hi + 1, min(n_bins, _bin_for_freq(min(12000.0, self.sample_rate * 0.45), self.sample_rate)))

            bass_raw = sum(spec[b_lo:b_hi]) / max(1, b_hi - b_lo)
            mid_raw = sum(spec[b_hi:m_hi]) / max(1, m_hi - b_hi)
            high_raw = sum(spec[m_hi:h_hi]) / max(1, h_hi - m_hi)

            bass = min(1.0, math.sqrt(max(0.0, bass_raw * 1.65)))
            mid = min(1.0, math.sqrt(max(0.0, mid_raw * 1.85)))
            high = min(1.0, math.sqrt(max(0.0, high_raw * 2.2)))

            is_silent = level < max(0.0, float(cfg.noise_gate))
            avg_bass = (sum(self._bass_hist) / len(self._bass_hist)) if self._bass_hist else 0.0
            self._bass_hist.append(bass)

            cooldown_s = max(0.08, float(cfg.cooldown_ms) / 1000.0)
            thresh = max(0.05, min(0.98, float(cfg.beat_threshold)))
            fired = (
                not is_silent
                and bass >= thresh
                and bass >= avg_bass * 1.08
                and (t - self._last_beat_t) >= cooldown_s
            )
            if fired:
                self._last_beat_t = t
                self._beat_pulse = 1.0
                self._beat_count += 1
                if bass >= min(0.96, thresh * 1.28):
                    self._strong_beat_count += 1
                self._beat_times.append(t)
                if len(self._beat_times) >= 3:
                    intervals = [
                        self._beat_times[i] - self._beat_times[i - 1]
                        for i in range(1, len(self._beat_times))
                        if 0.25 <= (self._beat_times[i] - self._beat_times[i - 1]) <= 1.5
                    ]
                    if intervals:
                        intervals.sort()
                        med = intervals[len(intervals) // 2]
                        self._bpm = round(60.0 / med, 1)
            else:
                self._beat_pulse = max(0.0, self._beat_pulse - dt * 4.2)

            frame = AudioFrame(
                bars=list(self._bars),
                peaks=list(self._peaks),
                bass=bass,
                mid=mid,
                high=high,
                level=level,
                is_silent=is_silent,
                beat_pulse=self._beat_pulse,
                beat_count=self._beat_count,
                strong_beat_count=self._strong_beat_count,
                bpm=self._bpm,
                agc_gain=agc_gain,
            )
            self._latest = frame
            return frame

    def snapshot(self) -> AudioFrame:
        with self._lock:
            f = self._latest
            return AudioFrame(
                bars=list(f.bars),
                peaks=list(f.peaks),
                bass=f.bass,
                mid=f.mid,
                high=f.high,
                level=f.level,
                is_silent=f.is_silent,
                beat_pulse=f.beat_pulse,
                beat_count=f.beat_count,
                strong_beat_count=f.strong_beat_count,
                bpm=f.bpm,
                agc_gain=f.agc_gain,
            )


class AudioReactor:
    """Manages audio capture (sounddevice RawInputStream OR synthetic test beat)."""

    def __init__(self, settings: AudioSettings | None = None) -> None:
        self.settings = settings or AudioSettings()
        self.analyzer = AudioAnalyzer(self.settings)
        self._stream: Any = None
        self._running = False
        self._test_mode = False
        self._test_thread: threading.Thread | None = None
        self._stop_evt = threading.Event()
        self.last_error = ""

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_test_mode(self) -> bool:
        return self._test_mode

    def start(self, device_index: int | None = None, test_mode: bool = False) -> bool:
        self.stop()
        self.last_error = ""
        self.analyzer.reset()
        self._test_mode = bool(test_mode)

        if self._test_mode:
            self._stop_evt.clear()
            self._running = True
            self._test_thread = threading.Thread(target=self._run_test_beat, daemon=True, name="audio-test-beat")
            self._test_thread.start()
            return True

        if sd is None:
            self.last_error = "Модуль sounddevice не установлен (pip install sounddevice)."
            return False

        try:
            dev_info = sd.query_devices(device_index, "input") if device_index is not None else sd.query_devices(kind="input")
            sr = int(dev_info.get("default_samplerate", DEFAULT_SAMPLE_RATE)) if isinstance(dev_info, dict) else DEFAULT_SAMPLE_RATE
            self.analyzer.set_sample_rate(sr)

            def _cb(indata: Any, _frames: int, _time_info: Any, _status: Any) -> None:
                self.analyzer.feed_int16_bytes(bytes(indata))

            self._stream = sd.RawInputStream(
                device=device_index,
                channels=1,
                samplerate=sr,
                blocksize=512,
                dtype="int16",
                callback=_cb,
            )
            self._stream.start()
            self._running = True
            return True
        except Exception as exc:
            self.last_error = f"Не удалось открыть аудиовход: {exc}"
            self._stream = None
            self._running = False
            return False

    def stop(self) -> None:
        self._running = False
        self._stop_evt.set()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._test_thread is not None and self._test_thread.is_alive():
            self._test_thread.join(timeout=0.5)
        self._test_thread = None
        self.analyzer.reset()

    def snapshot(self) -> AudioFrame:
        return self.analyzer.snapshot()

    def _run_test_beat(self) -> None:
        """124 BPM synthetic club loop (kick + snare + hats) for offline UI tuning."""
        sr = DEFAULT_SAMPLE_RATE
        self.analyzer.set_sample_rate(sr)
        block = 1024
        t_pos = 0
        beat_period = 60.0 / 124.0
        rng = random.Random(42)
        two_pi = 2.0 * math.pi
        while not self._stop_evt.is_set():
            pcm: list[float] = []
            for i in range(block):
                ts = (t_pos + i) / sr
                pb = ts % beat_period
                kick = 0.72 * math.exp(-pb * 18.0) * math.sin(two_pi * (55.0 + 75.0 * math.exp(-pb * 32.0)) * pb)
                p2 = (ts - beat_period * 0.5) % beat_period
                hat = 0.14 * math.exp(-p2 * 45.0) * rng.gauss(0.0, 1.0)
                bp = ts % (beat_period * 2.0)
                snare = 0.0
                if bp >= beat_period:
                    st = bp - beat_period
                    snare = 0.25 * math.exp(-st * 24.0) * (math.sin(two_pi * 220.0 * st) + 0.6 * rng.gauss(0.0, 1.0))
                pcm.append(kick + hat + snare)
            t_pos += block
            self.analyzer.feed(pcm)
            self._stop_evt.wait(block / sr)
