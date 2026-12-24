from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAW_MAX = 65535.0
DEFAULT_TILT_VERTICAL_RAW = 32768.0
SCHEMA_VERSION = 4
ALGO_VERSION = "4.0-single-point-zero-pan"

# Канонические размеры танцпола (центр площадки (0, 0, 0)):
#   +X -> Молодожёны (+W/2),   -X -> Пульт / Я тут (-W/2)
#   -Y -> Вход — Выход (-L/2), +Y -> Лазер (+L/2)
FLOOR_WIDTH_M = 20.0
FLOOR_LENGTH_M = 9.0

# Ориентиры зала вместо N/S/E/W: (id, название, азимут_deg в системе (0,0)=центр)
HALL_LANDMARKS: tuple[tuple[str, str, float], ...] = (
    ("newlyweds", "Молодожёны (+X)", 0.0),
    ("newlyweds_laser", "Молодожёны / Лазер (+45°)", 45.0),
    ("laser", "Лазер (+Y)", 90.0),
    ("booth_laser", "Пульт / Лазер (+135°)", 135.0),
    ("booth", "Пульт — Я тут (−X)", 180.0),
    ("booth_entrance", "Пульт / Вход — Выход (−135°)", -135.0),
    ("entrance", "Вход — Выход (−Y)", -90.0),
    ("newlyweds_entrance", "Молодожёны / Вход — Выход (−45°)", -45.0),
)

LANDMARK_DEG_BY_ID: dict[str, float] = {lid: deg for lid, _lbl, deg in HALL_LANDMARKS}


class CalibrationError(ValueError):
    """Понятная ошибка 1-точечной калибровки."""


@dataclass(slots=True)
class IKCandidate:
    pan_raw: float
    tilt_raw: float
    pan_deg: float
    tilt_deg: float
    branch_id: int  # 0 = прямая лира, 1 = перевёрнутая лира
    limit_margin_raw: float


@dataclass
class FixtureCalibration:
    """
    Простая аналитическая 1-точечная 3D-калибровка прибора относительно центра площадки (0, 0, 0).
    Известна только высота пушки `gun_h`; координаты `(gun_x, gun_y)` вычисляются из нулевого Pan
    (ориентир зала) и наведения луча в центр `(0, 0)`.
    """

    schema_version: int = SCHEMA_VERSION
    algo_version: str = ALGO_VERSION
    calibrated_at: str = ""

    # Геометрия площадки и вычисленное положение пушки (в системе (0, 0) = центр танцпола)
    width_m: float = FLOOR_WIDTH_M
    length_m: float = FLOOR_LENGTH_M
    gun_x: float = 0.0
    gun_y: float = 0.0
    gun_h: float = 5.0

    # Ориентация и кинематика головы
    landmark_id: str = "newlyweds"
    landmark_deg: float = 0.0
    pan_fine_deg: float = 0.0
    tilt_vertical_raw: float = DEFAULT_TILT_VERTICAL_RAW
    sign_pan: int = 1
    sign_tilt: int = 1
    pan_range_deg: float = 540.0
    tilt_range_deg: float = 270.0
    mount: str = "truss"  # "truss" (верх/леса: alpha=0 вниз) | "floor" (пол/стойка: alpha=0 вверх)

    # Зафиксированная точка наведения в центр (0, 0)
    center_pan_raw: float = DEFAULT_TILT_VERTICAL_RAW
    center_tilt_raw: float = DEFAULT_TILT_VERTICAL_RAW

    # Механические лимиты и разрядность DMX
    pan_raw_min: float = 0.0
    pan_raw_max: float = RAW_MAX
    tilt_raw_min: float = 0.0
    tilt_raw_max: float = RAW_MAX
    pan_bits: int = 16
    tilt_bits: int = 16
    max_pan_speed_deg_s: float = 210.0
    max_tilt_speed_deg_s: float = 160.0
    max_pan_accel_deg_s2: float = 900.0
    max_tilt_accel_deg_s2: float = 750.0

    status: str = "OK"

    @property
    def pan_zero_deg(self) -> float:
        return self.landmark_deg + self.pan_fine_deg

    @property
    def stage_gun_x(self) -> float:
        """X пушки в экранных координатах канваса [0..width_m] (где центр = width_m / 2)."""
        return self.gun_x + self.width_m * 0.5

    @property
    def stage_gun_y(self) -> float:
        """Y пушки в экранных координатах канваса [0..length_m] (где центр = length_m / 2)."""
        return self.gun_y + self.length_m * 0.5

    def uv_to_centered_xy(self, u: float, v: float) -> tuple[float, float]:
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        return ((cu - 0.5) * self.width_m, (cv - 0.5) * self.length_m)

    def raw_to_angles_deg(self, pan_raw: float, tilt_raw: float) -> tuple[float, float]:
        """Возвращает (phi_deg, alpha_deg): азимут в плане и угол отклонения от вертикали."""
        phi_deg = self.pan_zero_deg + self.sign_pan * (pan_raw / RAW_MAX) * self.pan_range_deg
        alpha_deg = self.sign_tilt * ((tilt_raw - self.tilt_vertical_raw) / RAW_MAX) * self.tilt_range_deg
        return (phi_deg, alpha_deg)

    def forward_ray(self, pan_raw: float, tilt_raw: float) -> tuple[float, float, float] | None:
        """Единичный 3D-вектор луча (ux, uy, uz) в координатах зала (+X Молодожёны, +Y Лазер, +Z вверх)."""
        phi_deg, alpha_deg = self.raw_to_angles_deg(pan_raw, tilt_raw)
        phi = math.radians(phi_deg)
        alpha = math.radians(alpha_deg)
        sa = math.sin(alpha)
        s_z = -1.0 if self.mount == "truss" else 1.0
        ux = sa * math.cos(phi)
        uy = sa * math.sin(phi)
        uz = s_z * math.cos(alpha)
        if not (math.isfinite(ux) and math.isfinite(uy) and math.isfinite(uz)):
            return None
        return (ux, uy, uz)

    def project_raw_to_floor(
        self,
        pan_raw: float,
        tilt_raw: float,
        min_grazing_deg: float = 0.1,
        max_distance_m: float = 400.0,
    ) -> tuple[float, float] | None:
        """Пересечение луча из (gun_x, gun_y, gun_h) с плоскостью пола Z = 0 в центрированных координатах."""
        if self.gun_h <= 0.0:
            return None
        ray = self.forward_ray(pan_raw, tilt_raw)
        if ray is None:
            return None
        ux, uy, uz = ray
        min_uz = -math.sin(math.radians(max(0.01, min_grazing_deg)))
        if uz > min_uz:
            return None
        dist = -self.gun_h / uz
        if not math.isfinite(dist) or dist <= 0.0 or dist > max_distance_m:
            return None
        return (self.gun_x + ux * dist, self.gun_y + uy * dist)

    def ik_candidates(self, x: float, y: float, z: float = 0.0) -> tuple[list[IKCandidate], str]:
        """Возвращает все физически допустимые ветви IK для 3D-точки (x, y, z) в центрированных координатах."""
        if self.gun_h <= 0.0 or not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            return ([], "invalid_geometry")
        vx = x - self.gun_x
        vy = y - self.gun_y
        vz = z - self.gun_h
        v_len = math.sqrt(vx * vx + vy * vy + vz * vz)
        if v_len < 1e-6:
            return ([], "degenerate_target")

        p_span = self.sign_pan * self.pan_range_deg
        t_span = self.sign_tilt * self.tilt_range_deg
        if abs(p_span) < 1e-9 or abs(t_span) < 1e-9:
            return ([], "invalid_geometry")

        s_z = -1.0 if self.mount == "truss" else 1.0
        cos_a = max(-1.0, min(1.0, (s_z * vz) / v_len))
        alpha0 = math.degrees(math.acos(cos_a))
        phi0 = math.degrees(math.atan2(vy, vx))

        p_zero = self.pan_zero_deg
        p_lo = min(p_zero, p_zero + p_span) - 1.0
        p_hi = max(p_zero, p_zero + p_span) + 1.0
        a_start = self.sign_tilt * ((0.0 - self.tilt_vertical_raw) / RAW_MAX) * self.tilt_range_deg
        a_end = self.sign_tilt * ((RAW_MAX - self.tilt_vertical_raw) / RAW_MAX) * self.tilt_range_deg
        a_lo, a_hi = min(a_start, a_end) - 1.0, max(a_start, a_end) + 1.0

        out: list[IKCandidate] = []
        seen: list[tuple[float, float]] = []

        for branch_id, p_base, a_base in ((0, phi0, alpha0), (1, phi0 + 180.0, -alpha0)):
            at_min = math.ceil((a_lo - a_base) / 360.0)
            at_max = math.floor((a_hi - a_base) / 360.0)
            pt_min = math.ceil((p_lo - p_base) / 360.0)
            pt_max = math.floor((p_hi - p_base) / 360.0)
            for a_turn in range(at_min, at_max + 1):
                a_deg = a_base + 360.0 * a_turn
                tr = self.tilt_vertical_raw + (a_deg / t_span) * RAW_MAX
                if not (self.tilt_raw_min <= tr <= self.tilt_raw_max):
                    continue
                for p_turn in range(pt_min, pt_max + 1):
                    p_deg = p_base + 360.0 * p_turn
                    pr = ((p_deg - p_zero) / p_span) * RAW_MAX
                    if not (self.pan_raw_min <= pr <= self.pan_raw_max):
                        continue
                    if any(abs(pr - sp) < 1e-2 and abs(tr - st) < 1e-2 for sp, st in seen):
                        continue
                    margin = min(
                        pr - self.pan_raw_min,
                        self.pan_raw_max - pr,
                        tr - self.tilt_raw_min,
                        self.tilt_raw_max - tr,
                    )
                    seen.append((pr, tr))
                    out.append(
                        IKCandidate(
                            pan_raw=pr,
                            tilt_raw=tr,
                            pan_deg=p_deg,
                            tilt_deg=a_deg,
                            branch_id=branch_id,
                            limit_margin_raw=margin,
                        )
                    )

        if not out:
            return ([], "unreachable_limits")
        return (out, "OK")

    def solve_ik(
        self,
        x: float,
        y: float,
        prev_pan_raw: float = RAW_MAX * 0.5,
        prev_tilt_raw: float = RAW_MAX * 0.5,
        z: float = 0.0,
        pan_weight: float = 1.5,
        tilt_weight: float = 1.0,
        limit_margin_weight: float = 4.0,
    ) -> tuple[IKCandidate | None, str]:
        """Выбирает ближайшую физически допустимую ветвь IK к текущему положению головы."""
        cands, reason = self.ik_candidates(x, y, z=z)
        if not cands:
            return (None, reason)
        prev_p_deg, prev_a_deg = self.raw_to_angles_deg(prev_pan_raw, prev_tilt_raw)

        def cost(c: IKCandidate) -> float:
            dp = abs(c.pan_deg - prev_p_deg)
            dt = abs(c.tilt_deg - prev_a_deg)
            lim_pen = limit_margin_weight * max(0.0, 1.0 - c.limit_margin_raw / 1500.0)
            return pan_weight * dp + tilt_weight * dt + lim_pen

        return (min(cands, key=cost), "OK")

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "algo_version": self.algo_version,
            "calibrated_at": self.calibrated_at,
            "width_m": round(self.width_m, 4),
            "length_m": round(self.length_m, 4),
            "gun_x": round(self.gun_x, 4),
            "gun_y": round(self.gun_y, 4),
            "gun_h": round(self.gun_h, 4),
            "landmark_id": self.landmark_id,
            "landmark_deg": round(self.landmark_deg, 3),
            "pan_fine_deg": round(self.pan_fine_deg, 3),
            "tilt_vertical_raw": round(self.tilt_vertical_raw, 2),
            "sign_pan": self.sign_pan,
            "sign_tilt": self.sign_tilt,
            "pan_range_deg": round(self.pan_range_deg, 3),
            "tilt_range_deg": round(self.tilt_range_deg, 3),
            "mount": self.mount,
            "center_pan_raw": round(self.center_pan_raw, 2),
            "center_tilt_raw": round(self.center_tilt_raw, 2),
            "pan_raw_min": round(self.pan_raw_min, 1),
            "pan_raw_max": round(self.pan_raw_max, 1),
            "tilt_raw_min": round(self.tilt_raw_min, 1),
            "tilt_raw_max": round(self.tilt_raw_max, 1),
            "pan_bits": self.pan_bits,
            "tilt_bits": self.tilt_bits,
            "max_pan_speed_deg_s": round(self.max_pan_speed_deg_s, 1),
            "max_tilt_speed_deg_s": round(self.max_tilt_speed_deg_s, 1),
            "max_pan_accel_deg_s2": round(self.max_pan_accel_deg_s2, 1),
            "max_tilt_accel_deg_s2": round(self.max_tilt_accel_deg_s2, 1),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> FixtureCalibration | None:
        # Игнорируем устаревшие v3-калибровки (старый 5/9-точечный метод удалён)
        if int(raw.get("schema_version", 0)) < SCHEMA_VERSION:  # type: ignore[arg-type]
            return None
        lid = str(raw.get("landmark_id", "newlyweds"))
        return cls(
            schema_version=int(raw.get("schema_version", SCHEMA_VERSION)),  # type: ignore[arg-type]
            algo_version=str(raw.get("algo_version", ALGO_VERSION)),
            calibrated_at=str(raw.get("calibrated_at", "")),
            width_m=float(raw.get("width_m", FLOOR_WIDTH_M)),  # type: ignore[arg-type]
            length_m=float(raw.get("length_m", FLOOR_LENGTH_M)),  # type: ignore[arg-type]
            gun_x=float(raw.get("gun_x", 0.0)),  # type: ignore[arg-type]
            gun_y=float(raw.get("gun_y", 0.0)),  # type: ignore[arg-type]
            gun_h=float(raw.get("gun_h", 5.0)),  # type: ignore[arg-type]
            landmark_id=lid,
            landmark_deg=float(raw.get("landmark_deg", LANDMARK_DEG_BY_ID.get(lid, 0.0))),  # type: ignore[arg-type]
            pan_fine_deg=float(raw.get("pan_fine_deg", 0.0)),  # type: ignore[arg-type]
            tilt_vertical_raw=float(raw.get("tilt_vertical_raw", DEFAULT_TILT_VERTICAL_RAW)),  # type: ignore[arg-type]
            sign_pan=1 if int(raw.get("sign_pan", 1)) >= 0 else -1,  # type: ignore[arg-type]
            sign_tilt=1 if int(raw.get("sign_tilt", 1)) >= 0 else -1,  # type: ignore[arg-type]
            pan_range_deg=float(raw.get("pan_range_deg", 540.0)),  # type: ignore[arg-type]
            tilt_range_deg=float(raw.get("tilt_range_deg", 270.0)),  # type: ignore[arg-type]
            mount=str(raw.get("mount", "truss")),
            center_pan_raw=float(raw.get("center_pan_raw", DEFAULT_TILT_VERTICAL_RAW)),  # type: ignore[arg-type]
            center_tilt_raw=float(raw.get("center_tilt_raw", DEFAULT_TILT_VERTICAL_RAW)),  # type: ignore[arg-type]
            pan_raw_min=float(raw.get("pan_raw_min", 0.0)),  # type: ignore[arg-type]
            pan_raw_max=float(raw.get("pan_raw_max", RAW_MAX)),  # type: ignore[arg-type]
            tilt_raw_min=float(raw.get("tilt_raw_min", 0.0)),  # type: ignore[arg-type]
            tilt_raw_max=float(raw.get("tilt_raw_max", RAW_MAX)),  # type: ignore[arg-type]
            pan_bits=int(raw.get("pan_bits", 16)),  # type: ignore[arg-type]
            tilt_bits=int(raw.get("tilt_bits", 16)),  # type: ignore[arg-type]
            max_pan_speed_deg_s=float(raw.get("max_pan_speed_deg_s", 210.0)),  # type: ignore[arg-type]
            max_tilt_speed_deg_s=float(raw.get("max_tilt_speed_deg_s", 160.0)),  # type: ignore[arg-type]
            max_pan_accel_deg_s2=float(raw.get("max_pan_accel_deg_s2", 900.0)),  # type: ignore[arg-type]
            max_tilt_accel_deg_s2=float(raw.get("max_tilt_accel_deg_s2", 750.0)),  # type: ignore[arg-type]
            status=str(raw.get("status", "OK")),
        )


def calibrate_single_point(
    known_height_m: float,
    center_pan_raw: float,
    center_tilt_raw: float,
    landmark_id: str = "newlyweds",
    pan_fine_deg: float = 0.0,
    tilt_vertical_raw: float = DEFAULT_TILT_VERTICAL_RAW,
    sign_pan: int = 1,
    sign_tilt: int = 1,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    mount: str = "truss",
    floor_width_m: float = FLOOR_WIDTH_M,
    floor_length_m: float = FLOOR_LENGTH_M,
    pan_bits: int = 16,
    tilt_bits: int = 16,
    pan_raw_min: float = 0.0,
    pan_raw_max: float = RAW_MAX,
    tilt_raw_min: float = 0.0,
    tilt_raw_max: float = RAW_MAX,
    max_pan_speed_deg_s: float = 210.0,
    max_tilt_speed_deg_s: float = 160.0,
) -> FixtureCalibration:
    """
    Аналитическая 1-точечная калибровка по высоте `known_height_m`, ориентиру при `Pan = 0`
    и наведению луча в центр площадки `(0, 0, 0)`.
    """
    if known_height_m <= 0.05 or not math.isfinite(known_height_m):
        raise CalibrationError(f"Некорректная высота пушки h = {known_height_m} м.")
    if not (0.0 <= center_pan_raw <= RAW_MAX and 0.0 <= center_tilt_raw <= RAW_MAX):
        raise CalibrationError("Значения Pan / Tilt центра вне диапазона 0..65535.")
    if landmark_id not in LANDMARK_DEG_BY_ID:
        raise CalibrationError(f"Неизвестный ориентир: {landmark_id}")

    landmark_deg = LANDMARK_DEG_BY_ID[landmark_id]
    model = FixtureCalibration(
        calibrated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        width_m=float(floor_width_m),
        length_m=float(floor_length_m),
        gun_h=float(known_height_m),
        landmark_id=landmark_id,
        landmark_deg=landmark_deg,
        pan_fine_deg=float(pan_fine_deg),
        tilt_vertical_raw=float(tilt_vertical_raw),
        sign_pan=1 if sign_pan >= 0 else -1,
        sign_tilt=1 if sign_tilt >= 0 else -1,
        pan_range_deg=float(pan_range_deg),
        tilt_range_deg=float(tilt_range_deg),
        mount="floor" if mount == "floor" else "truss",
        center_pan_raw=float(center_pan_raw),
        center_tilt_raw=float(center_tilt_raw),
        pan_raw_min=float(pan_raw_min),
        pan_raw_max=float(pan_raw_max),
        tilt_raw_min=float(tilt_raw_min),
        tilt_raw_max=float(tilt_raw_max),
        pan_bits=int(pan_bits),
        tilt_bits=int(tilt_bits),
        max_pan_speed_deg_s=float(max_pan_speed_deg_s),
        max_tilt_speed_deg_s=float(max_tilt_speed_deg_s),
        status="OK",
    )

    ray = model.forward_ray(center_pan_raw, center_tilt_raw)
    if ray is None:
        raise CalibrationError("Не удалось вычислить направление луча.")
    ux, uy, uz = ray
    if uz >= -0.02:
        raise CalibrationError(
            "При наведении в центр луч не направлен вниз к полу (uz ≥ 0). "
            "Проверь тип монтажа (Верх/Пол), знак Tilt или значение вертикали."
        )

    dist = -model.gun_h / uz
    model.gun_x = -ux * dist
    model.gun_y = -uy * dist
    return model


def append_calibration_log(log_path: str | Path, fixture_name: str, model: FixtureCalibration) -> None:
    p = Path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = (
        f"[{model.calibrated_at}] {fixture_name} (v{model.schema_version}, {model.mount}): "
        f"gun=({model.gun_x:+.2f},{model.gun_y:+.2f},h={model.gun_h:.2f}) "
        f"zero={model.landmark_id}({model.pan_zero_deg:+.1f}deg) "
        f"center_raw=({model.center_pan_raw:.0f},{model.center_tilt_raw:.0f}) "
        f"tilt_vert={model.tilt_vertical_raw:.0f} signs=({model.sign_pan:+d},{model.sign_tilt:+d})\n"
    )
    with p.open("a", encoding="utf-8") as fh:
        fh.write(line)
