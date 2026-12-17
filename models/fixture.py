from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

U16_MAX = 65535
U16_CENTER = 32768

NAMED_RGBW: dict[str, tuple[int, int, int, int]] = {
    "white": (255, 255, 255, 255),
    "red": (255, 0, 0, 0),
    "orange": (255, 110, 0, 0),
    "yellow": (255, 220, 0, 0),
    "green": (0, 255, 0, 0),
    "blue": (0, 60, 255, 0),
    "magenta": (255, 0, 180, 0),
    "cyan": (0, 220, 255, 0),
}

DEFAULT_GOBO_PRESETS: dict[str, int] = {
    "gobo1": 10,
    "gobo2": 24,
    "gobo3": 38,
    "gobo4": 52,
    "rotate": 215,
}


def _clamp(val: int, lo: int, hi: int) -> int:
    return lo if val < lo else hi if val > hi else val


@dataclass(slots=True)
class FixtureProfile:
    name: str
    channel_count: int
    channels: dict[str, int]
    shutter_open: int = 255
    shutter_closed: int = 0
    strobe_min: int = 16
    strobe_max: int = 240
    gobo_open: int = 0
    gobos: dict[str, int] = field(default_factory=dict)
    prism_open: int = 0
    prism_on: int = 143
    prism_rot_idle: int = 0
    prism_rot_spin: int = 200
    pan_range_deg: float = 540.0
    tilt_range_deg: float = 270.0
    max_pan_speed_deg_s: float = 210.0
    max_tilt_speed_deg_s: float = 160.0
    max_pan_accel_deg_s2: float = 900.0
    max_tilt_accel_deg_s2: float = 750.0
    colors: dict[str, int] = field(default_factory=dict)
    defaults: dict[int, int] = field(default_factory=dict)
    lamp: dict[str, float | int] = field(default_factory=dict)

    @property
    def pan_bits(self) -> int:
        return 16 if "pan_fine" in self.channels else 8

    @property
    def tilt_bits(self) -> int:
        return 16 if "tilt_fine" in self.channels else 8

    @property
    def is_8bit_xy(self) -> bool:
        return self.pan_bits == 8 or self.tilt_bits == 8

    @classmethod
    def from_json(cls, path: str | Path) -> FixtureProfile:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        count = int(raw["channel_count"])
        channels = {k: int(v) for k, v in raw["channels"].items()}
        if "pan" not in channels or "tilt" not in channels:
            raise ValueError(f"{path}: profile must define 'pan' and 'tilt' channels")
        for role, ch in channels.items():
            if not 1 <= ch <= count:
                raise ValueError(f"{path}: channel '{role}'={ch} outside 1..{count}")
        defaults = {int(k): _clamp(int(v), 0, 255) for k, v in raw.get("defaults", {}).items()}
        raw_lamp = raw.get("lamp") or {}
        lamp = {str(k): (float(v) if k == "hold_s" else int(v)) for k, v in raw_lamp.items()}
        gobo_def = defaults.get(channels.get("gobo", -1), 0)
        prism_def = defaults.get(channels.get("prism", -1), 0)
        prism_rot_def = defaults.get(channels.get("prism_rot", -1), 0)
        return cls(
            name=str(raw["name"]),
            channel_count=count,
            channels=channels,
            shutter_open=int(raw.get("shutter_open", 255)),
            shutter_closed=int(raw.get("shutter_closed", 0)),
            strobe_min=int(raw.get("strobe_min", 16)),
            strobe_max=int(raw.get("strobe_max", 240)),
            gobo_open=int(raw.get("gobo_open", gobo_def)),
            gobos={str(k): _clamp(int(v), 0, 255) for k, v in (raw.get("gobos") or {}).items()},
            prism_open=int(raw.get("prism_open", prism_def)),
            prism_on=int(raw.get("prism_on", 143)),
            prism_rot_idle=int(raw.get("prism_rot_idle", prism_rot_def)),
            prism_rot_spin=int(raw.get("prism_rot_spin", 200)),
            pan_range_deg=float(raw.get("pan_range_deg", 540.0)),
            tilt_range_deg=float(raw.get("tilt_range_deg", 270.0)),
            max_pan_speed_deg_s=float(raw.get("max_pan_speed_deg_s", 210.0)),
            max_tilt_speed_deg_s=float(raw.get("max_tilt_speed_deg_s", 160.0)),
            max_pan_accel_deg_s2=float(raw.get("max_pan_accel_deg_s2", 900.0)),
            max_tilt_accel_deg_s2=float(raw.get("max_tilt_accel_deg_s2", 750.0)),
            colors={str(k): int(v) for k, v in raw.get("colors", {}).items()},
            defaults=defaults,
            lamp=lamp,
        )


@dataclass
class Fixture:
    id: str
    name: str
    profile: FixtureProfile
    start_address: int
    group: str = "all"
    invert_pan: bool = False
    invert_tilt: bool = False
    pan_min: int = 0
    pan_max: int = U16_MAX
    tilt_min: int = 0
    tilt_max: int = U16_MAX

    target_pan: float = float(U16_CENTER)
    target_tilt: float = float(U16_CENTER)
    current_pan: float = float(U16_CENTER)
    current_tilt: float = float(U16_CENTER)
    dimmer: int = 0
    shutter: int | None = None
    blanked: bool = False  # True during unavoidable DP branch switch to prevent beam sweep
    _blank_until: float = field(default=0.0, repr=False)
    calibrated_raw_mode: bool = False  # When True, raw already includes axis signs & limits from IK
    raw_wire_mode: bool = False  # When True, cue sends exact raw DMX wire values independent of calibration
    extra_channels: dict[int, int] = field(default_factory=dict)
    speed: int = 0
    color: int = 0
    gobo: int | None = None
    prism: int | None = None
    prism_rot: int | None = None
    focus: int | None = None
    rgbw: tuple[int, int, int, int] = (255, 255, 255, 0)

    _lamp_value: int | None = field(default=None, repr=False)
    _lamp_until: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        end_addr = self.start_address + self.profile.channel_count - 1
        if not (1 <= self.start_address <= 512 and end_addr <= 512):
            raise ValueError(f"Fixture '{self.name}' address {self.start_address}..{end_addr} exceeds 1..512")
        if "white" in self.profile.colors and self.color == 0:
            self.color = self.profile.colors["white"]

    def set_aim_u16(self, pan: float, tilt: float, snap: bool = False) -> None:
        self.target_pan = max(0.0, min(float(U16_MAX), float(pan)))
        self.target_tilt = max(0.0, min(float(U16_MAX), float(tilt)))
        if snap:
            self.current_pan = self.target_pan
            self.current_tilt = self.target_tilt

    def _drop_extra_roles(self, *roles: str) -> None:
        if not self.extra_channels:
            return
        drop = {self.profile.channels[r] for r in roles if r in self.profile.channels}
        if drop:
            self.extra_channels = {k: v for k, v in self.extra_channels.items() if k not in drop}

    def set_color_name(self, name: str) -> None:
        self._drop_extra_roles("color", "red", "green", "blue", "white")
        if name in self.profile.colors:
            self.color = self.profile.colors[name]
        if name in NAMED_RGBW:
            self.rgbw = NAMED_RGBW[name]
        if name not in self.profile.colors and not any(c in self.profile.channels for c in ("red", "green", "blue")):
            raise KeyError(f"Unknown color '{name}' for {self.profile.name}")

    def set_strobe_percent(self, pct: int) -> None:
        """0% = normal open shutter (no strobe); 1..100% = per-profile strobe range."""
        self._drop_extra_roles("shutter")
        p = _clamp(int(pct), 0, 100)
        if p == 0:
            self.shutter = None
        else:
            lo = self.profile.strobe_min
            hi = self.profile.strobe_max
            self.shutter = round(lo + (hi - lo) * ((p - 1) / 99.0))

    def set_shutter_closed(self) -> None:
        self._drop_extra_roles("shutter")
        self.shutter = self.profile.shutter_closed

    def set_shutter_open(self) -> None:
        self._drop_extra_roles("shutter")
        self.shutter = None

    def set_gobo_preset(self, preset: str | None) -> None:
        self._drop_extra_roles("gobo")
        if preset is None:
            self.gobo = None
        else:
            self.gobo = self.profile.gobos.get(preset, DEFAULT_GOBO_PRESETS.get(preset, 10))

    def set_prism_mode(self, mode: str | None) -> None:
        self._drop_extra_roles("prism", "prism_rot")
        if mode is None:
            self.prism = None
            self.prism_rot = None
        elif mode == "spin":
            if "prism_rot" in self.profile.channels:
                self.prism = self.profile.prism_on
                self.prism_rot = self.profile.prism_rot_spin
            else:
                self.prism = self.profile.prism_rot_spin
                self.prism_rot = None
        else:
            self.prism = self.profile.prism_on
            self.prism_rot = None

    def clear_raw_override(self) -> None:
        self.raw_wire_mode = False
        if self.extra_channels:
            self.extra_channels = {}

    def trigger_lamp(self, action: str, now: float | None = None) -> bool:
        lamp = self.profile.lamp
        if "channel" not in lamp or action not in lamp:
            return False
        t_now = time.monotonic() if now is None else now
        self._lamp_value = _clamp(int(lamp[action]), 0, 255)
        self._lamp_until = t_now + float(lamp.get("hold_s", 5.0))
        return True

    def hold_blanking(self, duration_s: float, now: float | None = None) -> None:
        t_now = time.monotonic() if now is None else now
        self._blank_until = max(self._blank_until, t_now + max(0.0, duration_s))

    def is_blanked(self, now: float | None = None) -> bool:
        if self.blanked:
            return True
        if self._blank_until <= 0.0:
            return False
        t_now = time.monotonic() if now is None else now
        return t_now < self._blank_until

    def step_smoothing(self, alpha: float, now: float | None = None) -> None:
        if self.is_blanked(now):
            # Snap immediately during blanked branch slew so EMA does not drag across 360° after unblanking
            self.current_pan = self.target_pan
            self.current_tilt = self.target_tilt
            return
        a = 1.0 if alpha >= 1.0 else 0.0 if alpha <= 0.0 else alpha
        self.current_pan += (self.target_pan - self.current_pan) * a
        self.current_tilt += (self.target_tilt - self.current_tilt) * a

    def write_dmx(
        self,
        universe: bytearray,
        master_dimmer: float = 1.0,
        blackout: bool = False,
        now: float | None = None,
    ) -> None:
        ch_map = self.profile.channels
        base = self.start_address - 1

        for ch_1b, dval in self.profile.defaults.items():
            if 1 <= ch_1b <= self.profile.channel_count:
                universe[base + ch_1b - 1] = dval

        def put(role: str, val: int) -> None:
            offset = ch_map.get(role)
            if offset is not None:
                universe[base + offset - 1] = _clamp(val, 0, 255)

        pan_f = self.current_pan
        tilt_f = self.current_tilt
        if not (self.calibrated_raw_mode or self.raw_wire_mode):
            if self.invert_pan:
                pan_f = float(U16_MAX) - pan_f
            if self.invert_tilt:
                tilt_f = float(U16_MAX) - tilt_f
            pan_f = float(self.pan_min) if pan_f < self.pan_min else float(self.pan_max) if pan_f > self.pan_max else pan_f
            tilt_f = float(self.tilt_min) if tilt_f < self.tilt_min else float(self.tilt_max) if tilt_f > self.tilt_max else tilt_f

        # Single rounding right at DMX encoding: proper 16-bit (coarse/fine) vs true 8-bit rounding
        if self.profile.pan_bits == 16:
            pan_u16 = _clamp(round(pan_f), 0, U16_MAX)
            put("pan", pan_u16 >> 8)
            put("pan_fine", pan_u16 & 0xFF)
        else:
            pan_u8 = _clamp(round(pan_f * 255.0 / U16_MAX), 0, 255)
            put("pan", pan_u8)

        if self.profile.tilt_bits == 16:
            tilt_u16 = _clamp(round(tilt_f), 0, U16_MAX)
            put("tilt", tilt_u16 >> 8)
            put("tilt_fine", tilt_u16 & 0xFF)
        else:
            tilt_u8 = _clamp(round(tilt_f * 255.0 / U16_MAX), 0, 255)
            put("tilt", tilt_u8)
        put("speed", self.speed)
        put("color", self.color)
        put("gobo", self.gobo if self.gobo is not None else self.profile.gobo_open)
        put("prism", self.prism if self.prism is not None else self.profile.prism_open)
        put("prism_rot", self.prism_rot if self.prism_rot is not None else self.profile.prism_rot_idle)
        if self.focus is not None:
            put("focus", self.focus)

        t_now = time.monotonic() if now is None else now
        eff_blackout = blackout or self.is_blanked(t_now)
        scale = 0.0 if eff_blackout else max(0.0, min(1.0, master_dimmer))
        eff_dimmer = round(_clamp(self.dimmer, 0, 255) * scale)
        put("dimmer", eff_dimmer)

        if self.shutter is not None:
            put("shutter", self.profile.shutter_closed if eff_blackout else self.shutter)
        elif eff_dimmer > 0:
            put("shutter", self.profile.shutter_open)
        else:
            put("shutter", self.profile.shutter_closed)

        for idx, role in enumerate(("red", "green", "blue", "white")):
            put(role, round(_clamp(self.rgbw[idx], 0, 255) * scale))

        extra = self.extra_channels
        if extra and not eff_blackout:
            lamp_ch = int(self.profile.lamp["channel"]) if "channel" in self.profile.lamp else -1
            for ch_1b, val in tuple(extra.items()):
                if 1 <= ch_1b <= self.profile.channel_count and ch_1b != lamp_ch:
                    universe[base + ch_1b - 1] = _clamp(val, 0, 255)

        # Lamp strike/off/reset pulse works independently of Blackout
        lamp = self.profile.lamp
        if "channel" in lamp:
            lch = int(lamp["channel"])
            if self._lamp_value is not None and t_now < self._lamp_until:
                universe[base + lch - 1] = self._lamp_value
            else:
                self._lamp_value = None
                universe[base + lch - 1] = _clamp(int(lamp.get("idle", 0)), 0, 255)
