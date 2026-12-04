from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from core.calibration import CalibrationCorners
from models.fixture import U16_MAX, Fixture, FixtureProfile

COLOR_HEX: dict[str, str] = {
    "white": "#ffffff",
    "red": "#ff3b30",
    "orange": "#ff9500",
    "yellow": "#ffcc00",
    "green": "#34c759",
    "blue": "#0a84ff",
    "magenta": "#ff2d55",
    "cyan": "#5ac8fa",
}


@dataclass
class FixturePlacement:
    id: str
    name: str
    profile_file: str
    start_address: int
    x_m: float
    y_m: float
    group: str = "left"
    invert_pan: bool = False
    invert_tilt: bool = False
    pan_min: int = 0
    pan_max: int = U16_MAX
    tilt_min: int = 0
    tilt_max: int = U16_MAX
    target_u: float = 0.5
    target_v: float = 0.5
    beam_hex: str = "#5ac8fa"
    calibration: CalibrationCorners = field(default_factory=CalibrationCorners)

    def aim_uv_to_u16(self, u: float, v: float) -> tuple[int, int]:
        return self.calibration.map_uv(u, v)

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "profile_file": self.profile_file.replace("\\", "/"),
            "start_address": self.start_address,
            "x_m": round(self.x_m, 3),
            "y_m": round(self.y_m, 3),
            "group": self.group,
            "invert_pan": self.invert_pan,
            "invert_tilt": self.invert_tilt,
            "pan_min": self.pan_min,
            "pan_max": self.pan_max,
            "tilt_min": self.tilt_min,
            "tilt_max": self.tilt_max,
            "target_u": round(self.target_u, 4),
            "target_v": round(self.target_v, 4),
            "beam_hex": self.beam_hex,
            "calibration": self.calibration.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> FixturePlacement:
        return cls(
            id=str(raw["id"]),
            name=str(raw["name"]),
            profile_file=str(raw["profile_file"]).replace("\\", "/"),
            start_address=int(raw["start_address"]),
            x_m=float(raw["x_m"]),
            y_m=float(raw["y_m"]),
            group=str(raw.get("group", "left")),
            invert_pan=bool(raw.get("invert_pan", False)),
            invert_tilt=bool(raw.get("invert_tilt", False)),
            pan_min=int(raw.get("pan_min", 0)),
            pan_max=int(raw.get("pan_max", U16_MAX)),
            tilt_min=int(raw.get("tilt_min", 0)),
            tilt_max=int(raw.get("tilt_max", U16_MAX)),
            target_u=float(raw.get("target_u", 0.5)),
            target_v=float(raw.get("target_v", 0.5)),
            beam_hex=str(raw.get("beam_hex", "#5ac8fa")),
            calibration=CalibrationCorners.from_dict(raw.get("calibration")),  # type: ignore[arg-type]
        )

    def create_fixture(self, profiles_dir: Path) -> Fixture:
        profile = FixtureProfile.from_json(profiles_dir / self.profile_file)
        fx = Fixture(
            id=self.id,
            name=self.name,
            profile=profile,
            start_address=self.start_address,
            group=self.group,
            invert_pan=self.invert_pan,
            invert_tilt=self.invert_tilt,
            pan_min=self.pan_min,
            pan_max=self.pan_max,
            tilt_min=self.tilt_min,
            tilt_max=self.tilt_max,
        )
        fx.dimmer = 255
        pan, tilt = self.aim_uv_to_u16(self.target_u, self.target_v)
        fx.set_aim_u16(pan, tilt, snap=True)
        return fx


@dataclass
class VenueConfig:
    name: str = "Main Hall"
    width_m: float = 10.0
    depth_m: float = 8.0
    background_image: str | None = None
    fixtures: list[FixturePlacement] = field(default_factory=list)

    def save(self, path: str | Path) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "name": self.name,
            "width_m": round(self.width_m, 2),
            "depth_m": round(self.depth_m, 2),
            "background_image": self.background_image.replace("\\", "/") if self.background_image else None,
            "fixtures": [f.to_dict() for f in self.fixtures],
        }
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> VenueConfig:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        bg = raw.get("background_image")
        return cls(
            name=str(raw.get("name", "Main Hall")),
            width_m=max(1.0, float(raw.get("width_m", 10.0))),
            depth_m=max(1.0, float(raw.get("depth_m", 8.0))),
            background_image=str(bg).replace("\\", "/") if bg else None,
            fixtures=[FixturePlacement.from_dict(item) for item in raw.get("fixtures", [])],
        )
