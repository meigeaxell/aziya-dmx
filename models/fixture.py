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


def _clamp(val: int, lo: int, hi: int) -> int:
    return lo if val < lo else hi if val > hi else val


@dataclass(slots=True)
class FixtureProfile:
    name: str
    channel_count: int
    channels: dict[str, int]
    shutter_open: int = 255
    colors: dict[str, int] = field(default_factory=dict)
    defaults: dict[int, int] = field(default_factory=dict)
    lamp: dict[str, float | int] = field(default_factory=dict)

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
        return cls(
            name=str(raw["name"]),
            channel_count=count,
            channels=channels,
            shutter_open=int(raw.get("shutter_open", 255)),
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

    target_pan: int = U16_CENTER
    target_tilt: int = U16_CENTER
    current_pan: float = float(U16_CENTER)
    current_tilt: float = float(U16_CENTER)
    dimmer: int = 0
    shutter: int | None = None
    speed: int = 0
    color: int = 0
    gobo: int | None = None
    prism: int | None = None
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

    def set_aim_u16(self, pan: int, tilt: int, snap: bool = False) -> None:
        self.target_pan = _clamp(int(pan), 0, U16_MAX)
        self.target_tilt = _clamp(int(tilt), 0, U16_MAX)
        if snap:
            self.current_pan = float(self.target_pan)
            self.current_tilt = float(self.target_tilt)

    def set_color_name(self, name: str) -> None:
        if name in self.profile.colors:
            self.color = self.profile.colors[name]
        if name in NAMED_RGBW:
            self.rgbw = NAMED_RGBW[name]
        if name not in self.profile.colors and not any(c in self.profile.channels for c in ("red", "green", "blue")):
            raise KeyError(f"Unknown color '{name}' for {self.profile.name}")

    def trigger_lamp(self, action: str, now: float | None = None) -> bool:
        lamp = self.profile.lamp
        if "channel" not in lamp or action not in lamp:
            return False
        t_now = time.monotonic() if now is None else now
        self._lamp_value = _clamp(int(lamp[action]), 0, 255)
        self._lamp_until = t_now + float(lamp.get("hold_s", 5.0))
        return True

    def step_smoothing(self, alpha: float) -> None:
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

        pan = round(self.current_pan)
        tilt = round(self.current_tilt)
        if self.invert_pan:
            pan = U16_MAX - pan
        if self.invert_tilt:
            tilt = U16_MAX - tilt

        pan = _clamp(pan, self.pan_min, self.pan_max)
        tilt = _clamp(tilt, self.tilt_min, self.tilt_max)

        put("pan", pan >> 8)
        put("pan_fine", pan & 0xFF)
        put("tilt", tilt >> 8)
        put("tilt_fine", tilt & 0xFF)
        put("speed", self.speed)
        put("color", self.color)
        if self.gobo is not None:
            put("gobo", self.gobo)
        if self.prism is not None:
            put("prism", self.prism)
        if self.focus is not None:
            put("focus", self.focus)

        scale = 0.0 if blackout else max(0.0, min(1.0, master_dimmer))
        eff_dimmer = round(_clamp(self.dimmer, 0, 255) * scale)
        put("dimmer", eff_dimmer)

        if self.shutter is not None:
            put("shutter", 0 if blackout else self.shutter)
        elif eff_dimmer > 0:
            put("shutter", self.profile.shutter_open)
        else:
            put("shutter", 0)

        for idx, role in enumerate(("red", "green", "blue", "white")):
            put(role, round(_clamp(self.rgbw[idx], 0, 255) * scale))

        # Lamp strike/off/reset pulse works independently of Blackout
        lamp = self.profile.lamp
        if "channel" in lamp:
            lch = int(lamp["channel"])
            t_now = time.monotonic() if now is None else now
            if self._lamp_value is not None and t_now < self._lamp_until:
                universe[base + lch - 1] = self._lamp_value
            else:
                self._lamp_value = None
                universe[base + lch - 1] = _clamp(int(lamp.get("idle", 0)), 0, 255)
