from __future__ import annotations

import json
import math
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from models.venue import atomic_write_text

try:
    import sounddevice as sd  # type: ignore[import-not-found]
except Exception:
    sd = None

NUM_BARS = 28
DEFAULT_SAMPLE_RATE = 44100
FFT_SIZE = 1024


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
    """Real-time FFT spectrum & bass beat detector (pure numpy, unit-testable)."""

    def __init__(self, settings: AudioSettings | None = None, sample_rate: int = DEFAULT_SAMPLE_RATE) -> None:
        self.settings = settings or AudioSettings()
        self.sample_rate = max(8000, int(sample_rate))
        self._window = np.hanning(FFT_SIZE).astype(np.float32)
        self._ring = np.zeros(FFT_SIZE, dtype=np.float32)
        self._bars = np.zeros(NUM_BARS, dtype=np.float32)
        self._peaks = np.zeros(NUM_BARS, dtype=np.float32)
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
        freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / sr)
        f_min = 35.0
        f_max = min(14000.0, sr * 0.45)
        log_edges = np.geomspace(f_min, f_max, NUM_BARS + 1)
        edges: list[tuple[int, int]] = []
        n_bins = len(freqs)
        for i in range(NUM_BARS):
            lo = int(np.searchsorted(freqs, log_edges[i]))
            hi = int(np.searchsorted(freqs, log_edges[i + 1]))
            lo = max(1, min(n_bins - 1, lo))
            hi = max(lo + 1, min(n_bins, hi))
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
            self._ring.fill(0.0)
            self._bars.fill(0.0)
            self._peaks.fill(0.0)
            self._bass_hist.clear()
            self._beat_times.clear()
            self._beat_pulse = 0.0
            self._bpm = 0.0
            self._latest = AudioFrame()

    def feed(self, samples: np.ndarray, now_t: float | None = None) -> AudioFrame:
        t = time.monotonic() if now_t is None else float(now_t)
        mono = np.asarray(samples, dtype=np.float32)
        if mono.ndim > 1:
            mono = mono.mean(axis=1)
        if mono.size == 0:
            return self.snapshot()

        with self._lock:
            dt = max(0.005, min(0.2, t - self._last_feed_t)) if self._last_feed_t > 0.0 else 0.023
            self._last_feed_t = t

            if mono.size >= FFT_SIZE:
                self._ring[:] = mono[-FFT_SIZE:]
            else:
                shift = mono.size
                self._ring[:-shift] = self._ring[shift:]
                self._ring[-shift:] = mono

            cfg = self.settings
            rms = float(np.sqrt(np.mean(self._ring * self._ring)) + 1e-9)
            if cfg.agc_enabled:
                # Track loud envelope quickly, release slowly so silence isn't boosted instantly
                if rms > self._agc_env:
                    self._agc_env = self._agc_env * 0.85 + rms * 0.15
                else:
                    self._agc_env = max(0.015, self._agc_env * 0.992 + rms * 0.008)
                agc_gain = min(14.0, max(0.4, 0.22 / max(0.015, self._agc_env)))
            else:
                agc_gain = 1.0

            total_gain = max(0.05, float(cfg.gain)) * agc_gain
            scaled = self._ring * total_gain
            level = min(1.0, float(np.sqrt(np.mean(scaled * scaled))) * 2.2)

            spec = np.abs(np.fft.rfft(scaled * self._window)) / (FFT_SIZE * 0.25)
            freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / self.sample_rate)

            raw_bars = np.zeros(NUM_BARS, dtype=np.float32)
            for i, (lo, hi) in enumerate(self._band_edges):
                val = float(np.mean(spec[lo:hi]))
                # Mild perceptual lift for highs + soft compression into [0, 1]
                lift = 1.0 + 0.55 * (i / max(1, NUM_BARS - 1))
                raw_bars[i] = min(1.0, math.sqrt(max(0.0, val * lift * 1.45)))

            # Smooth bar animation + floating peak-hold caps
            atk = 0.65
            rel = 0.22
            for i in range(NUM_BARS):
                target = float(raw_bars[i])
                cur = float(self._bars[i])
                self._bars[i] = cur + (target - cur) * (atk if target > cur else rel)
                if self._bars[i] >= self._peaks[i]:
                    self._peaks[i] = self._bars[i]
                else:
                    self._peaks[i] = max(self._bars[i], self._peaks[i] - 0.55 * dt)

            bass_hi = max(80.0, min(300.0, float(cfg.bass_high_hz)))
            b_lo = max(1, int(np.searchsorted(freqs, 38.0)))
            b_hi = max(b_lo + 1, int(np.searchsorted(freqs, bass_hi)))
            m_hi = max(b_hi + 1, int(np.searchsorted(freqs, 2200.0)))
            h_hi = max(m_hi + 1, int(np.searchsorted(freqs, min(12000.0, self.sample_rate * 0.45))))

            bass_raw = float(np.mean(spec[b_lo:b_hi]))
            mid_raw = float(np.mean(spec[b_hi:m_hi]))
            high_raw = float(np.mean(spec[m_hi:h_hi]))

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
                bars=self._bars.tolist(),
                peaks=self._peaks.tolist(),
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
    """Manages audio capture (sounddevice mic/line-in OR synthetic test beat)."""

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

            def _cb(indata: np.ndarray, _frames: int, _time_info: Any, _status: Any) -> None:
                self.analyzer.feed(indata)

            self._stream = sd.InputStream(
                device=device_index,
                channels=1,
                samplerate=sr,
                blocksize=512,
                dtype="float32",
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
        rng = np.random.default_rng(42)
        while not self._stop_evt.is_set():
            ts = (np.arange(block, dtype=np.float32) + t_pos) / sr
            t_pos += block
            phase_beat = np.mod(ts, beat_period)
            # Punchy 65 Hz kick on every beat
            kick_env = np.exp(-phase_beat * 18.0)
            kick_freq = 55.0 + 75.0 * np.exp(-phase_beat * 32.0)
            kick = 0.72 * kick_env * np.sin(2.0 * np.pi * kick_freq * phase_beat)
            # Off-beat hi-hat & snare on beats 2 and 4
            phase_2 = np.mod(ts - beat_period * 0.5, beat_period)
            hat = 0.14 * np.exp(-phase_2 * 45.0) * rng.standard_normal(block).astype(np.float32)
            bar_phase = np.mod(ts, beat_period * 2.0)
            snare_t = np.maximum(0.0, bar_phase - beat_period)
            snare_mask = (bar_phase >= beat_period).astype(np.float32)
            snare = 0.25 * snare_mask * np.exp(-snare_t * 24.0) * (
                np.sin(2.0 * np.pi * 220.0 * snare_t) + 0.6 * rng.standard_normal(block).astype(np.float32)
            )
            pcm = (kick + hat + snare).astype(np.float32)
            self.analyzer.feed(pcm)
            self._stop_evt.wait(block / sr)
