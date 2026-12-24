from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from core.calibration import FLOOR_LENGTH_M, FLOOR_WIDTH_M, FixtureCalibration
from models.fixture import U16_CENTER, U16_MAX, Fixture, FixtureProfile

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


def atomic_write_text(path: str | Path, content: str) -> None:
    """Атомарная запись файла через временный файл в той же директории (защита от обнуления при сбое питания)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(out)


@dataclass
class FixturePlacement:
    id: str
    name: str
    profile_file: str
    start_address: int
    x_m: float
    y_m: float
    z_m: float | None = None
    group: str = "left"
    mount: str = "truss"  # "truss" (верх/леса) | "floor" (пол/земля)
    invert_pan: bool = False
    invert_tilt: bool = False
    pan_min: int = 0
    pan_max: int = U16_MAX
    tilt_min: int = 0
    tilt_max: int = U16_MAX
    target_u: float = 0.5
    target_v: float = 0.5
    target_z: float = 0.0
    beam_hex: str = "#5ac8fa"
    floor_cal: FixtureCalibration | None = None
    previous_floor_cal: FixtureCalibration | None = None

    def effective_height_m(self) -> float:
        if self.z_m is not None and self.z_m > 0.05:
            return float(self.z_m)
        if self.floor_cal is not None and self.floor_cal.gun_h > 0.05:
            return float(self.floor_cal.gun_h)
        return 8.5 if self.mount == "truss" else 1.5

    def apply_floor_calibration(self, model: FixtureCalibration) -> None:
        if self.floor_cal is not None:
            self.previous_floor_cal = self.floor_cal
        self.floor_cal = model
        self.z_m = float(model.gun_h)
        self.mount = model.mount

    def rollback_floor_calibration(self) -> bool:
        if self.previous_floor_cal is None:
            return False
        self.floor_cal, self.previous_floor_cal = self.previous_floor_cal, self.floor_cal
        return True

    def sync_fixture_calibration_flags(self, fx: Fixture) -> None:
        fx.calibrated_raw_mode = self.floor_cal is not None
        if self.floor_cal is not None:
            self.floor_cal.pan_raw_min = float(self.pan_min)
            self.floor_cal.pan_raw_max = float(self.pan_max)
            self.floor_cal.tilt_raw_min = float(self.tilt_min)
            self.floor_cal.tilt_raw_max = float(self.tilt_max)
            self.floor_cal.pan_bits = fx.profile.pan_bits
            self.floor_cal.tilt_bits = fx.profile.tilt_bits
            self.floor_cal.max_pan_speed_deg_s = fx.profile.max_pan_speed_deg_s
            self.floor_cal.max_tilt_speed_deg_s = fx.profile.max_tilt_speed_deg_s
            self.floor_cal.max_pan_accel_deg_s2 = fx.profile.max_pan_accel_deg_s2
            self.floor_cal.max_tilt_accel_deg_s2 = fx.profile.max_tilt_accel_deg_s2

    def aim_uv_ik(
        self,
        u: float,
        v: float,
        front_edge: str = "right",
        venue_w: float = FLOOR_WIDTH_M,
        venue_d: float = FLOOR_LENGTH_M,
        prev_pan: float = float(U16_CENTER),
        prev_tilt: float = float(U16_CENTER),
        z_m: float = 0.0,
    ) -> tuple[tuple[float, float] | None, str, float]:
        """Решает (u, v, z_m) -> проверенные (pan_raw, tilt_raw), возвращая (raw_pair | None, reason, blank_hold_s)."""
        if self.floor_cal is not None:
            cal = self.floor_cal
            x, y = cal.uv_to_centered_xy(u, v)
            cand, reason = cal.solve_ik(x, y, prev_pan_raw=prev_pan, prev_tilt_raw=prev_tilt, z=z_m)
            if cand is None:
                return (None, reason, 0.0)
            hold_s = 0.0
            prev_p_deg, prev_t_deg = cal.raw_to_angles_deg(prev_pan, prev_tilt)
            adp = abs(cand.pan_deg - prev_p_deg)
            adt = abs(cand.tilt_deg - prev_t_deg)
            if adp > 95.0 or adt > 75.0:
                hold_s = max(
                    adp / max(10.0, cal.max_pan_speed_deg_s),
                    adt / max(10.0, cal.max_tilt_speed_deg_s),
                ) + 0.05
            return ((cand.pan_raw, cand.tilt_raw), "OK", hold_s)

        if self.mount == "truss":
            if front_edge == "bottom":
                u, v = 1.0 - u, 1.0 - v
            elif front_edge == "left":
                u, v = 1.0 - v, u
            elif front_edge == "right":
                u, v = v, 1.0 - u
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        return ((cu * U16_MAX, cv * U16_MAX), "UNRATED", 0.0)

    def aim_uv_to_u16(
        self,
        u: float,
        v: float,
        front_edge: str = "right",
        venue_w: float = FLOOR_WIDTH_M,
        venue_d: float = FLOOR_LENGTH_M,
        prev_pan: float = float(U16_CENTER),
        prev_tilt: float = float(U16_CENTER),
    ) -> tuple[float, float]:
        sol, _reason, _hold = self.aim_uv_ik(
            u, v, front_edge=front_edge, venue_w=venue_w, venue_d=venue_d, prev_pan=prev_pan, prev_tilt=prev_tilt
        )
        return sol if sol is not None else (prev_pan, prev_tilt)

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "profile_file": self.profile_file.replace("\\", "/"),
            "start_address": self.start_address,
            "x_m": round(self.x_m, 3),
            "y_m": round(self.y_m, 3),
            "z_m": round(self.z_m, 3) if self.z_m is not None else None,
            "group": self.group,
            "mount": self.mount,
            "invert_pan": self.invert_pan,
            "invert_tilt": self.invert_tilt,
            "pan_min": self.pan_min,
            "pan_max": self.pan_max,
            "tilt_min": self.tilt_min,
            "tilt_max": self.tilt_max,
            "target_u": round(self.target_u, 4),
            "target_v": round(self.target_v, 4),
            "beam_hex": self.beam_hex,
            "floor_cal": self.floor_cal.to_dict() if self.floor_cal is not None else None,
            "previous_floor_cal": self.previous_floor_cal.to_dict() if self.previous_floor_cal is not None else None,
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
            z_m=float(raw["z_m"]) if raw.get("z_m") is not None else None,  # type: ignore[arg-type]
            group=str(raw.get("group", "left")),
            mount=str(raw.get("mount", "truss")),
            invert_pan=bool(raw.get("invert_pan", False)),
            invert_tilt=bool(raw.get("invert_tilt", False)),
            pan_min=int(raw.get("pan_min", 0)),
            pan_max=int(raw.get("pan_max", U16_MAX)),
            tilt_min=int(raw.get("tilt_min", 0)),
            tilt_max=int(raw.get("tilt_max", U16_MAX)),
            target_u=float(raw.get("target_u", 0.5)),
            target_v=float(raw.get("target_v", 0.5)),
            beam_hex=str(raw.get("beam_hex", "#5ac8fa")),
            floor_cal=FixtureCalibration.from_dict(raw["floor_cal"]) if isinstance(raw.get("floor_cal"), dict) else None,  # type: ignore[arg-type]
            previous_floor_cal=(
                FixtureCalibration.from_dict(raw["previous_floor_cal"])
                if isinstance(raw.get("previous_floor_cal"), dict)
                else None
            ),  # type: ignore[arg-type]
        )

    def create_fixture(
        self,
        profiles_dir: Path,
        front_edge: str = "right",
        venue_w: float = FLOOR_WIDTH_M,
        venue_d: float = FLOOR_LENGTH_M,
    ) -> Fixture:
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
        self.sync_fixture_calibration_flags(fx)
        pan, tilt = self.aim_uv_to_u16(self.target_u, self.target_v, front_edge=front_edge, venue_w=venue_w, venue_d=venue_d)
        fx.set_aim_u16(pan, tilt, snap=True)
        return fx


@dataclass
class VenueConfig:
    name: str = "Aziya Hall"
    width_m: float = FLOOR_WIDTH_M
    depth_m: float = FLOOR_LENGTH_M
    front_edge: str = "right"  # "top" | "bottom" | "left" | "right"
    background_image: str | None = None
    fixtures: list[FixturePlacement] = field(default_factory=list)

    def save(self, path: str | Path) -> None:
        payload = {
            "name": self.name,
            "width_m": round(self.width_m, 2),
            "depth_m": round(self.depth_m, 2),
            "front_edge": self.front_edge,
            "background_image": self.background_image.replace("\\", "/") if self.background_image else None,
            "fixtures": [f.to_dict() for f in self.fixtures],
        }
        atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    @classmethod
    def load(cls, path: str | Path) -> VenueConfig:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        bg = raw.get("background_image")
        return cls(
            name=str(raw.get("name", "Aziya Hall")),
            width_m=max(1.0, float(raw.get("width_m", FLOOR_WIDTH_M))),
            depth_m=max(1.0, float(raw.get("depth_m", FLOOR_LENGTH_M))),
            front_edge=str(raw.get("front_edge", "right")),
            background_image=str(bg).replace("\\", "/") if bg else None,
            fixtures=[FixturePlacement.from_dict(item) for item in raw.get("fixtures", [])],
        )
