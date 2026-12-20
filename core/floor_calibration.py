from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

RAW_MAX = 65535.0
SCHEMA_VERSION = 3
ALGO_VERSION = "3.1-global-ray-ik-dp"

# Канонические размеры танцпола зала Aziya Hall (X вдоль длины 20.0 м, Y вдоль глубины 9.0 м, Z вверх).
FLOOR_WIDTH_M = 20.0
FLOOR_LENGTH_M = 9.0


def build_global_control_points(
    width_m: float = FLOOR_WIDTH_M,
    length_m: float = FLOOR_LENGTH_M,
) -> tuple[tuple[str, str, float, float], ...]:
    """9 канонических точек пола [0..width_m] x [0..length_m]: 5 базовых (центр + 4 угла) и 4 середины сторон."""
    uv_specs: tuple[tuple[str, str, float, float], ...] = (
        ("C", "Центр", 0.5, 0.5),
        ("P1", "Угол 1", 0.0, 0.0),
        ("P2", "Угол 2", 1.0, 0.0),
        ("P3", "Угол 3", 1.0, 1.0),
        ("P4", "Угол 4", 0.0, 1.0),
        ("M12", "Середина 1–2", 0.5, 0.0),
        ("M23", "Середина 2–3", 1.0, 0.5),
        ("M34", "Середина 3–4", 0.5, 1.0),
        ("M41", "Середина 4–1", 0.0, 0.5),
    )
    return tuple(
        (pid, f"{title} ({u * width_m:g}, {v * length_m:g})", round(u * width_m, 4), round(v * length_m, 4))
        for pid, title, u, v in uv_specs
    )


GLOBAL_CONTROL_POINTS: tuple[tuple[str, str, float, float], ...] = build_global_control_points(
    FLOOR_WIDTH_M, FLOOR_LENGTH_M
)

POINT_NAMES_RU = tuple(title.split("(")[0].strip() for _, title, _, _ in GLOBAL_CONTROL_POINTS)


class CalibrationError(ValueError):
    """Человекочитаемая ошибка калибровки."""


def quantize_raw(raw_val: float, bits: int = 16) -> float:
    """Одношаговое квантование DMX обратно в шкалу 0..65535 без двойного округления."""
    if bits == 8:
        b8 = max(0, min(255, round(raw_val * 255.0 / RAW_MAX)))
        return b8 * (RAW_MAX / 255.0)
    return float(max(0, min(65535, round(raw_val))))


@dataclass(slots=True)
class IKCandidate:
    pan_raw: float
    tilt_raw: float
    pan_deg: float
    tilt_deg: float
    branch_id: int  # 0 = обычная лира, 1 = перевёрнутая лира
    pan_turn: int   # целый оборот 360°
    limit_margin_raw: float
    quantized_error_cm: float


@dataclass
class PointDiagnostic:
    point_id: str
    expected_x: float
    expected_y: float
    predicted_x: float
    predicted_y: float
    error_x_m: float
    error_y_m: float
    error_cm: float
    pan_raw: float
    tilt_raw: float
    pan_deg: float
    tilt_deg: float
    branch_id: int
    grazing_deg: float
    sensitivity_m_per_deg: float
    quant_limit_cm: float
    status: str  # "GOOD" | "DEGRADED" | "UNRELIABLE"

    def to_dict(self) -> dict[str, object]:
        return {
            "point_id": self.point_id,
            "expected_x": round(self.expected_x, 3),
            "expected_y": round(self.expected_y, 3),
            "predicted_x": round(self.predicted_x, 3),
            "predicted_y": round(self.predicted_y, 3),
            "error_x_m": round(self.error_x_m, 4),
            "error_y_m": round(self.error_y_m, 4),
            "error_cm": round(self.error_cm, 2),
            "pan_raw": round(self.pan_raw, 1),
            "tilt_raw": round(self.tilt_raw, 1),
            "pan_deg": round(self.pan_deg, 2),
            "tilt_deg": round(self.tilt_deg, 2),
            "branch_id": self.branch_id,
            "grazing_deg": round(self.grazing_deg, 2),
            "sensitivity_m_per_deg": round(self.sensitivity_m_per_deg, 3),
            "quant_limit_cm": round(self.quant_limit_cm, 2),
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> PointDiagnostic:
        return cls(
            point_id=str(raw.get("point_id", "")),
            expected_x=float(raw.get("expected_x", 0.0)),  # type: ignore[arg-type]
            expected_y=float(raw.get("expected_y", 0.0)),  # type: ignore[arg-type]
            predicted_x=float(raw.get("predicted_x", 0.0)),  # type: ignore[arg-type]
            predicted_y=float(raw.get("predicted_y", 0.0)),  # type: ignore[arg-type]
            error_x_m=float(raw.get("error_x_m", 0.0)),  # type: ignore[arg-type]
            error_y_m=float(raw.get("error_y_m", 0.0)),  # type: ignore[arg-type]
            error_cm=float(raw.get("error_cm", 0.0)),  # type: ignore[arg-type]
            pan_raw=float(raw.get("pan_raw", 0.0)),  # type: ignore[arg-type]
            tilt_raw=float(raw.get("tilt_raw", 0.0)),  # type: ignore[arg-type]
            pan_deg=float(raw.get("pan_deg", 0.0)),  # type: ignore[arg-type]
            tilt_deg=float(raw.get("tilt_deg", 0.0)),  # type: ignore[arg-type]
            branch_id=int(raw.get("branch_id", 0)),  # type: ignore[arg-type]
            grazing_deg=float(raw.get("grazing_deg", 90.0)),  # type: ignore[arg-type]
            sensitivity_m_per_deg=float(raw.get("sensitivity_m_per_deg", 0.1)),  # type: ignore[arg-type]
            quant_limit_cm=float(raw.get("quant_limit_cm", 1.0)),  # type: ignore[arg-type]
            status=str(raw.get("status", "GOOD")),
        )


@dataclass
class CalibrationMeasurement:
    point_id: str
    target_x: float
    target_y: float
    pan_raw: float
    tilt_raw: float
    confidence: float = 1.0


@dataclass
class FloorCalibrationModel:
    """Единая глобальная 3D-модель вращающейся головы на общем танцполе (5 или 9 точек)."""

    schema_version: int = SCHEMA_VERSION
    algo_version: str = ALGO_VERSION
    calibrated_at: str = ""
    anchor_mode: str = "global"
    anchor_value: float = 1.7

    pan_range_deg: float = 540.0
    tilt_range_deg: float = 270.0
    pan_offset_deg: float = 0.0
    tilt_off_deg: float = 0.0
    k_pan: float = 1.0
    k_tilt: float = 1.0
    sign_pan: int = 1
    sign_tilt: int = 1
    mount: str = "floor"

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

    # Размеры общего танцпола и 3D-положение пушки
    width_m: float = FLOOR_WIDTH_M
    length_m: float = FLOOR_LENGTH_M
    gun_x: float = 0.0
    gun_y: float = 0.0
    gun_h: float = 1.7

    # Метрики качества и диагностика наблюдаемости
    status: str = "GOOD"  # "GOOD" | "DEGRADED" | "UNRELIABLE" | "FAILED"
    rms_cm: float = 0.0
    mae_cm: float = 0.0
    max_error_cm: float = 0.0
    rect_error_cm: float = 0.0
    center_error_cm: float = 0.0
    point_errors_cm: list[float] = field(default_factory=list)
    worst_point_idx: int = 0
    min_grazing_deg: float = 90.0
    condition_number: float = 1.0
    unreliable_fraction: float = 0.0
    param_uncertainties: dict[str, float] = field(default_factory=dict)
    observability_notes: list[str] = field(default_factory=list)
    point_diagnostics: list[PointDiagnostic] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw_points: list[list[float]] = field(default_factory=list)

    def raw_to_angles_deg(self, pan_raw: float, tilt_raw: float) -> tuple[float, float]:
        pan_deg = self.pan_offset_deg + self.sign_pan * (pan_raw / RAW_MAX) * self.pan_range_deg * self.k_pan
        tilt_deg = self.tilt_off_deg + self.sign_tilt * (tilt_raw / RAW_MAX) * self.tilt_range_deg * self.k_tilt
        return (pan_deg, tilt_deg)

    def angles_deg_to_raw(self, pan_deg: float, tilt_deg: float) -> tuple[float, float] | None:
        """Точная обратная функция raw_to_angles_deg без скрытого зажатия (clamping)."""
        p_den = self.sign_pan * self.pan_range_deg * self.k_pan
        t_den = self.sign_tilt * self.tilt_range_deg * self.k_tilt
        if abs(p_den) < 1e-9 or abs(t_den) < 1e-9:
            return None
        pan_raw = ((pan_deg - self.pan_offset_deg) / p_den) * RAW_MAX
        tilt_raw = ((tilt_deg - self.tilt_off_deg) / t_den) * RAW_MAX
        if not (math.isfinite(pan_raw) and math.isfinite(tilt_raw)):
            return None
        return (pan_raw, tilt_raw)

    def forward_ray(self, pan_raw: float, tilt_raw: float) -> tuple[float, float, float] | None:
        pan_deg, tilt_deg = self.raw_to_angles_deg(pan_raw, tilt_raw)
        p = math.radians(pan_deg)
        t = math.radians(tilt_deg)
        ct = math.cos(t)
        ux = math.sin(p) * ct
        uy = math.cos(p) * ct
        uz = math.sin(t)
        if not (math.isfinite(ux) and math.isfinite(uy) and math.isfinite(uz)):
            return None
        return (ux, uy, uz)

    def project_raw_to_floor(
        self,
        pan_raw: float,
        tilt_raw: float,
        min_grazing_deg: float = 0.05,
        max_distance_m: float = 400.0,
    ) -> tuple[float, float] | None:
        """Пересечение луча из (gun_x, gun_y, gun_h) с плоскостью пола Z = 0."""
        if self.gun_h <= 0.0:
            return None
        ray = self.forward_ray(pan_raw, tilt_raw)
        if ray is None:
            return None
        ux, uy, uz = ray
        min_uz = -math.sin(math.radians(max(0.005, min_grazing_deg)))
        if uz > min_uz:
            return None
        dist = -self.gun_h / uz
        if not math.isfinite(dist) or dist <= 0.0 or dist > max_distance_m:
            return None
        return (self.gun_x + ux * dist, self.gun_y + uy * dist)

    def point_sensitivity(self, x: float, y: float) -> tuple[float, float, float, float]:
        """Возвращает (grazing_deg, s_tilt_m_per_deg, s_pan_m_per_deg, quant_err_cm) в точке пола (x, y)."""
        vx, vy, vz = self.floor_to_gun_vec(x, y)
        r_horiz = math.hypot(vx, vy)
        h = max(1e-4, -vz)
        alpha_rad = math.atan2(h, max(1e-6, r_horiz))
        alpha_deg = math.degrees(alpha_rad)
        sin_a = max(1e-4, math.sin(alpha_rad))
        s_tilt = math.radians(1.0) * h / (sin_a * sin_a)
        s_pan = math.radians(1.0) * r_horiz
        pan_lsb = (self.pan_range_deg * self.k_pan) / (255.0 if self.pan_bits == 8 else RAW_MAX)
        tilt_lsb = (self.tilt_range_deg * self.k_tilt) / (255.0 if self.tilt_bits == 8 else RAW_MAX)
        quant_cm = 0.5 * math.hypot(s_pan * pan_lsb, s_tilt * tilt_lsb) * 100.0
        return (alpha_deg, s_tilt, s_pan, quant_cm)

    def uv_to_floor_xy(self, u: float, v: float) -> tuple[float, float]:
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        return (cu * self.width_m, cv * self.length_m)

    def floor_to_gun_vec(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        return (x - self.gun_x, y - self.gun_y, z - self.gun_h)

    def ik_candidates(self, x: float, y: float, z: float = 0.0) -> tuple[list[IKCandidate], str]:
        """Генерирует все физически допустимые и проверенные прямой моделью ветви IK для 3D-точки (x, y, z)."""
        if self.gun_h <= 0.0 or not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            return ([], "invalid_geometry")
        vx, vy, vz = self.floor_to_gun_vec(x, y, z)
        r_horiz = math.hypot(vx, vy)
        v_len = math.sqrt(vx * vx + vy * vy + vz * vz)
        if v_len < 1e-6:
            return ([], "degenerate_target")
        t_unit = (vx / v_len, vy / v_len, vz / v_len)
        is_aerial = abs(z) > 1e-6
        p0_deg = math.degrees(math.atan2(vx, vy))
        t0_deg = math.degrees(math.atan2(vz, r_horiz))

        p_span = self.sign_pan * self.pan_range_deg * self.k_pan
        t_span = self.sign_tilt * self.tilt_range_deg * self.k_tilt
        if abs(p_span) < 1e-9 or abs(t_span) < 1e-9:
            return ([], "invalid_geometry")

        p_deg_lo = min(self.pan_offset_deg, self.pan_offset_deg + p_span) - 1.0
        p_deg_hi = max(self.pan_offset_deg, self.pan_offset_deg + p_span) + 1.0
        t_deg_lo = min(self.tilt_off_deg, self.tilt_off_deg + t_span) - 1.0
        t_deg_hi = max(self.tilt_off_deg, self.tilt_off_deg + t_span) + 1.0

        out: list[IKCandidate] = []
        saw_pan_oob = False
        saw_tilt_oob = False
        had_valid_tilt = False
        had_valid_pan = False
        seen_raw: list[tuple[float, float]] = []

        branches = (
            (0, p0_deg, t0_deg),
            (1, p0_deg + 180.0, -180.0 - t0_deg),
        )

        # Прямой расчёт допустимых целых оборотов 360° за O(1) вместо перебора 90 комбинаций
        for branch_id, p_base, t_base in branches:
            tt_min = math.ceil((t_deg_lo - t_base) / 360.0)
            tt_max = math.floor((t_deg_hi - t_base) / 360.0)
            pt_min = math.ceil((p_deg_lo - p_base) / 360.0)
            pt_max = math.floor((p_deg_hi - p_base) / 360.0)
            for p_turn in range(pt_min, pt_max + 1):
                pr_chk = ((p_base + 360.0 * p_turn - self.pan_offset_deg) / p_span) * RAW_MAX
                if self.pan_raw_min <= pr_chk <= self.pan_raw_max:
                    had_valid_pan = True
            if tt_min > tt_max:
                saw_tilt_oob = True
                continue

            for t_turn in range(tt_min, tt_max + 1):
                t_deg = t_base + 360.0 * t_turn
                tr = ((t_deg - self.tilt_off_deg) / t_span) * RAW_MAX
                if not (self.tilt_raw_min <= tr <= self.tilt_raw_max):
                    saw_tilt_oob = True
                    continue
                had_valid_tilt = True
                if pt_min > pt_max:
                    saw_pan_oob = True
                    continue
                for p_turn in range(pt_min, pt_max + 1):
                    p_deg = p_base + 360.0 * p_turn
                    pr = ((p_deg - self.pan_offset_deg) / p_span) * RAW_MAX
                    if not (self.pan_raw_min <= pr <= self.pan_raw_max):
                        saw_pan_oob = True
                        continue
                    if any(abs(pr - sp) < 1e-3 and abs(tr - st) < 1e-3 for sp, st in seen_raw):
                        continue

                    pq = quantize_raw(pr, self.pan_bits)
                    tq = quantize_raw(tr, self.tilt_bits)

                    if is_aerial:
                        ray = self.forward_ray(pr, tr)
                        if ray is None or (ray[0] * t_unit[0] + ray[1] * t_unit[1] + ray[2] * t_unit[2]) < 0.9999:
                            continue
                        q_ray = self.forward_ray(pq, tq)
                        if q_ray is not None:
                            q_dot = max(-1.0, min(1.0, q_ray[0] * t_unit[0] + q_ray[1] * t_unit[1] + q_ray[2] * t_unit[2]))
                            q_err_cm = math.acos(q_dot) * v_len * 100.0
                        else:
                            q_err_cm = 999.0
                    else:
                        hit = self.project_raw_to_floor(pr, tr, min_grazing_deg=0.01)
                        if hit is None:
                            continue
                        _al, s_t, s_p, _qc = self.point_sensitivity(x, y)
                        tol_m = max(1e-3, 1e-4 * max(s_t, s_p))
                        if math.hypot(hit[0] - x, hit[1] - y) > tol_m:
                            continue
                        q_hit = self.project_raw_to_floor(pq, tq, min_grazing_deg=0.005, max_distance_m=1000.0)
                        q_err_cm = math.hypot(q_hit[0] - x, q_hit[1] - y) * 100.0 if q_hit is not None else 999.0

                    margin = min(
                        pr - self.pan_raw_min,
                        self.pan_raw_max - pr,
                        tr - self.tilt_raw_min,
                        self.tilt_raw_max - tr,
                    )
                    seen_raw.append((pr, tr))
                    out.append(
                        IKCandidate(
                            pan_raw=pr,
                            tilt_raw=tr,
                            pan_deg=p_deg,
                            tilt_deg=t_deg,
                            branch_id=branch_id,
                            pan_turn=p_turn,
                            limit_margin_raw=margin,
                            quantized_error_cm=q_err_cm,
                        )
                    )

        if out:
            return (out, "OK")
        if had_valid_tilt and saw_pan_oob:
            return ([], "pan_limit")
        if had_valid_pan and saw_tilt_oob:
            return ([], "tilt_limit")
        if saw_tilt_oob and not saw_pan_oob:
            return ([], "tilt_limit")
        if saw_pan_oob and not saw_tilt_oob:
            return ([], "pan_limit")
        return ([], "unreachable_limits")

    def solve_ik(
        self,
        x: float,
        y: float,
        prev_pan_raw: float = RAW_MAX * 0.5,
        prev_tilt_raw: float = RAW_MAX * 0.5,
        prev_branch_id: int | None = None,
        pan_weight: float = 1.5,
        tilt_weight: float = 1.0,
        branch_switch_penalty_deg: float = 25.0,
        limit_margin_weight: float = 4.0,
        z: float = 0.0,
    ) -> tuple[IKCandidate | None, str]:
        """Выбирает физически оптимальную ветвь IK без зажатия недостижимых целей."""
        cands, reason = self.ik_candidates(x, y, z=z)
        if not cands:
            return (None, reason)

        prev_p_deg, prev_t_deg = self.raw_to_angles_deg(prev_pan_raw, prev_tilt_raw)

        def cost(c: IKCandidate) -> float:
            dp = abs(c.pan_deg - prev_p_deg)
            dt = abs(c.tilt_deg - prev_t_deg)
            b_pen = branch_switch_penalty_deg if (prev_branch_id is not None and c.branch_id != prev_branch_id) else 0.0
            lim_pen = limit_margin_weight * max(0.0, 1.0 - c.limit_margin_raw / 1500.0)
            return pan_weight * dp + tilt_weight * dt + b_pen + lim_pen

        return (min(cands, key=cost), "OK")

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "algo_version": self.algo_version,
            "calibrated_at": self.calibrated_at,
            "anchor_mode": "global",
            "anchor_value": round(self.anchor_value, 4),
            "pan_range_deg": round(self.pan_range_deg, 3),
            "tilt_range_deg": round(self.tilt_range_deg, 3),
            "pan_offset_deg": round(self.pan_offset_deg, 4),
            "tilt_off_deg": round(self.tilt_off_deg, 4),
            "k_pan": round(self.k_pan, 6),
            "k_tilt": round(self.k_tilt, 6),
            "sign_pan": self.sign_pan,
            "sign_tilt": self.sign_tilt,
            "mount": self.mount,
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
            "width_m": round(self.width_m, 4),
            "length_m": round(self.length_m, 4),
            "gun_x": round(self.gun_x, 4),
            "gun_y": round(self.gun_y, 4),
            "gun_h": round(self.gun_h, 4),
            "use_global_frame": True,
            "status": self.status,
            "rms_cm": round(self.rms_cm, 2),
            "mae_cm": round(self.mae_cm, 2),
            "max_error_cm": round(self.max_error_cm, 2),
            "rect_error_cm": round(self.rect_error_cm, 2),
            "center_error_cm": round(self.center_error_cm, 2),
            "point_errors_cm": [round(e, 2) for e in self.point_errors_cm],
            "worst_point_idx": self.worst_point_idx,
            "min_grazing_deg": round(self.min_grazing_deg, 2),
            "condition_number": round(self.condition_number, 2),
            "unreliable_fraction": round(self.unreliable_fraction, 3),
            "param_uncertainties": {k: round(v, 4) for k, v in self.param_uncertainties.items()},
            "observability_notes": list(self.observability_notes),
            "point_diagnostics": [d.to_dict() for d in self.point_diagnostics],
            "warnings": list(self.warnings),
            "raw_points": [[round(p[0], 2), round(p[1], 2)] for p in self.raw_points],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> FloorCalibrationModel:
        raw_uncs = raw.get("param_uncertainties")
        uncs = {str(k): float(v) for k, v in raw_uncs.items()} if isinstance(raw_uncs, dict) else {}
        raw_diags = raw.get("point_diagnostics")
        diags = [PointDiagnostic.from_dict(d) for d in raw_diags if isinstance(d, dict)] if isinstance(raw_diags, list) else []
        gun_h = float(raw.get("gun_h", raw.get("anchor_value", 1.7)))  # type: ignore[arg-type]

        return cls(
            schema_version=int(raw.get("schema_version", SCHEMA_VERSION)),  # type: ignore[arg-type]
            algo_version=str(raw.get("algo_version", ALGO_VERSION)),
            calibrated_at=str(raw.get("calibrated_at", "")),
            anchor_mode="global",
            anchor_value=float(raw.get("anchor_value", gun_h)),  # type: ignore[arg-type]
            pan_range_deg=float(raw.get("pan_range_deg", 540.0)),  # type: ignore[arg-type]
            tilt_range_deg=float(raw.get("tilt_range_deg", 270.0)),  # type: ignore[arg-type]
            pan_offset_deg=float(raw.get("pan_offset_deg", 0.0)),  # type: ignore[arg-type]
            tilt_off_deg=float(raw.get("tilt_off_deg", 0.0)),  # type: ignore[arg-type]
            k_pan=float(raw.get("k_pan", 1.0)),  # type: ignore[arg-type]
            k_tilt=float(raw.get("k_tilt", 1.0)),  # type: ignore[arg-type]
            sign_pan=int(raw.get("sign_pan", 1)),  # type: ignore[arg-type]
            sign_tilt=int(raw.get("sign_tilt", 1)),  # type: ignore[arg-type]
            mount=str(raw.get("mount", "floor")),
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
            width_m=float(raw.get("width_m", FLOOR_WIDTH_M)),  # type: ignore[arg-type]
            length_m=float(raw.get("length_m", FLOOR_LENGTH_M)),  # type: ignore[arg-type]
            gun_x=float(raw.get("gun_x", 0.0)),  # type: ignore[arg-type]
            gun_y=float(raw.get("gun_y", 0.0)),  # type: ignore[arg-type]
            gun_h=gun_h,
            status=str(raw.get("status", "GOOD")),
            rms_cm=float(raw.get("rms_cm", 0.0)),  # type: ignore[arg-type]
            mae_cm=float(raw.get("mae_cm", 0.0)),  # type: ignore[arg-type]
            max_error_cm=float(raw.get("max_error_cm", 0.0)),  # type: ignore[arg-type]
            rect_error_cm=float(raw.get("rect_error_cm", 0.0)),  # type: ignore[arg-type]
            center_error_cm=float(raw.get("center_error_cm", 0.0)),  # type: ignore[arg-type]
            point_errors_cm=[float(e) for e in (raw.get("point_errors_cm") or [])],  # type: ignore[union-attr]
            worst_point_idx=int(raw.get("worst_point_idx", 0)),  # type: ignore[arg-type]
            min_grazing_deg=float(raw.get("min_grazing_deg", 90.0)),  # type: ignore[arg-type]
            condition_number=float(raw.get("condition_number", 1.0)),  # type: ignore[arg-type]
            unreliable_fraction=float(raw.get("unreliable_fraction", 0.0)),  # type: ignore[arg-type]
            param_uncertainties=uncs,
            observability_notes=[str(s) for s in (raw.get("observability_notes") or [])],  # type: ignore[union-attr]
            point_diagnostics=diags,
            warnings=[str(w) for w in (raw.get("warnings") or [])],  # type: ignore[union-attr]
            raw_points=[[float(p[0]), float(p[1])] for p in (raw.get("raw_points") or [])],  # type: ignore[union-attr]
        )


@dataclass(slots=True)
class TrajectorySample:
    x: float
    y: float
    pan_raw: float
    tilt_raw: float
    branch_id: int = 0
    pan_turn: int = 0
    blank: bool = False
    blank_hold_s: float = 0.0


def _solve_linear_nxn(a: list[list[float]], b: list[float]) -> list[float] | None:
    n = len(b)
    m = [a[i][:] + [b[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-12:
            return None
        m[col], m[piv] = m[piv], m[col]
        pv = m[col][col]
        for r in range(col + 1, n):
            f = m[r][col] / pv
            if f != 0.0:
                for c in range(col, n + 1):
                    m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def _invert_matrix_nxn(a: list[list[float]]) -> list[list[float]] | None:
    n = len(a)
    cols: list[list[float]] = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        col = _solve_linear_nxn(a, e)
        if col is None:
            return None
        cols.append(col)
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def _huber_scale(val: float, delta: float = 2.0) -> float:
    """Pseudo-Huber: отображает r -> r_eff так, что 0.5*r_eff^2 даёт функцию потерь Хьюбера."""
    av = abs(val)
    if av <= delta:
        return val
    loss = delta * (av - 0.5 * delta)
    return math.copysign(math.sqrt(2.0 * loss), val)


def _damped_lm_general(
    fn_res,
    x0: list[float],
    lo: list[float],
    hi: list[float],
    eps: list[float],
    max_iter: int = 45,
) -> tuple[list[float], float, list[list[float]]]:
    n = len(x0)
    x = [max(lo[j], min(hi[j], x0[j])) for j in range(n)]
    r = fn_res(x)
    cost = 0.5 * sum(v * v for v in r)
    jtj = [[1.0 if a == b else 0.0 for b in range(n)] for a in range(n)]
    if cost >= 1e7:
        return x, cost, jtj

    lam = 1e-2
    for _ in range(max_iter):
        m_res = len(r)
        jac = [[0.0] * n for _ in range(m_res)]
        for j in range(n):
            xp = list(x)
            step_e = eps[j]
            xp[j] += step_e
            rp = fn_res(xp)
            inv_e = 1.0 / step_e
            for i in range(m_res):
                jac[i][j] = (rp[i] - r[i]) * inv_e

        jtj = [[0.0] * n for _ in range(n)]
        jtr = [0.0] * n
        for i in range(m_res):
            ji = jac[i]
            ri = r[i]
            for a in range(n):
                jtr[a] -= ji[a] * ri
                for b in range(n):
                    jtj[a][b] += ji[a] * ji[b]

        accepted = False
        for _ in range(7):
            mat = [row[:] for row in jtj]
            for d in range(n):
                mat[d][d] += lam * max(1e-6, mat[d][d])
            dx = _solve_linear_nxn(mat, jtr)
            if dx is None:
                lam *= 5.0
                continue
            xn = [max(lo[j], min(hi[j], x[j] + dx[j])) for j in range(n)]
            rn = fn_res(xn)
            cn = 0.5 * sum(v * v for v in rn)
            if cn < cost:
                imp = cost - cn
                x, r, cost = xn, rn, cn
                lam = max(1e-7, lam / 3.0)
                accepted = True
                if imp < 1e-11:
                    return x, cost, jtj
                break
            lam = min(1e7, lam * 5.0)
        if not accepted:
            break
    return x, cost, jtj


def _check_targets_non_collinear(targets: Sequence[tuple[float, float]]) -> None:
    if len(targets) < 3:
        raise CalibrationError("Недостаточно контрольных точек для 2D калибровки пола.")
    x0, y0 = targets[0]
    max_area = 0.0
    for i in range(1, len(targets)):
        for j in range(i + 1, len(targets)):
            ax, ay = targets[i][0] - x0, targets[i][1] - y0
            bx, by = targets[j][0] - x0, targets[j][1] - y0
            max_area = max(max_area, abs(ax * by - ay * bx))
    if max_area < 0.25:
        raise CalibrationError("Контрольные точки лежат почти на одной прямой — выберите точки по разным краям танцпола.")


def calibrate_fixture_global(
    measurements: Sequence[CalibrationMeasurement],
    known_height_m: float = 1.7,
    floor_width_m: float = FLOOR_WIDTH_M,
    floor_length_m: float = FLOOR_LENGTH_M,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    pan_bits: int = 16,
    tilt_bits: int = 16,
    pan_raw_min: float = 0.0,
    pan_raw_max: float = RAW_MAX,
    tilt_raw_min: float = 0.0,
    tilt_raw_max: float = RAW_MAX,
    mount: str = "floor",
    solve_scales: bool | None = None,
    max_pan_speed_deg_s: float = 210.0,
    max_tilt_speed_deg_s: float = 160.0,
    hint_xy: tuple[float, float] | None = None,
) -> FloorCalibrationModel:
    """
    Калибровка прибора по 5 или 9 известным точкам общего танцпола.
    Невязка вычисляется гладко на единичной 3D-сфере лучей (без обрыва и деления на ноль у горизонта)
    с робастной функцией Хьюбера. На 5 точках масштабы k_pan=k_tilt=1.0 жёстко зафиксированы; на 9 — уточняются.
    """
    n_pts = len(measurements)
    if n_pts not in (5, 9):
        raise CalibrationError(f"Поддерживаются ровно 5 точек (Центр + 4 угла) или 9 (+ середины сторон), получено: {n_pts}.")
    for m in measurements:
        if not (0.0 <= m.pan_raw <= RAW_MAX and 0.0 <= m.tilt_raw <= RAW_MAX):
            raise CalibrationError(f"Точка «{m.point_id}» имеет raw вне 0..65535.")
    if known_height_m <= 0.05 or not math.isfinite(known_height_m):
        raise CalibrationError(f"Некорректная высота прибора h = {known_height_m} м.")

    _check_targets_non_collinear([(m.target_x, m.target_y) for m in measurements])

    pan_span = max(m.pan_raw for m in measurements) - min(m.pan_raw for m in measurements)
    tilt_span = max(m.tilt_raw for m in measurements) - min(m.tilt_raw for m in measurements)
    if pan_span < 120.0 or tilt_span < 40.0:
        raise CalibrationError("Измерения Pan или Tilt почти не меняются — проверьте, что точки наведены в разные углы пола.")

    obs_notes: list[str] = []
    want_scales = (n_pts >= 9) if solve_scales is None else bool(solve_scales)
    if not want_scales:
        obs_notes.append(
            "По 5 точкам калибруются геометрия (Xg, Yg) и нули (pan_offset, tilt_offset); масштаб k_pan=k_tilt=1.0 жёстко зафиксирован."
        )

    pan_lsb_deg = pan_range_deg / (255.0 if pan_bits == 8 else RAW_MAX)
    tilt_lsb_deg = tilt_range_deg / (255.0 if tilt_bits == 8 else RAW_MAX)
    base_ang_sigma_rad = math.radians(max(0.12, 0.75 * max(pan_lsb_deg, tilt_lsb_deg)))

    def make_res_fn(sp: int, st: int, free_scales: bool):
        def res_fn(vec: list[float]) -> list[float]:
            xg, yg, p_off, t_off = vec[0], vec[1], vec[2], vec[3]
            kp = vec[4] if free_scales else 1.0
            kt = vec[5] if free_scales else 1.0

            out_r: list[float] = []
            for m in measurements:
                p_rad = math.radians(p_off + sp * (m.pan_raw / RAW_MAX) * pan_range_deg * kp)
                t_rad = math.radians(t_off + st * (m.tilt_raw / RAW_MAX) * tilt_range_deg * kt)
                ct = math.cos(t_rad)
                ux = math.sin(p_rad) * ct
                uy = math.cos(p_rad) * ct
                uz = math.sin(t_rad)

                vx = m.target_x - xg
                vy = m.target_y - yg
                vz = -known_height_m
                vn = math.sqrt(vx * vx + vy * vy + vz * vz)
                tx_u, ty_u, tz_u = vx / vn, vy / vn, vz / vn

                inv_sig = math.sqrt(max(0.1, m.confidence)) / base_ang_sigma_rad
                dx_u = (ux - tx_u) * inv_sig
                dy_u = (uy - ty_u) * inv_sig
                dz_u = (uz - tz_u) * inv_sig
                e_norm = math.sqrt(dx_u * dx_u + dy_u * dy_u + dz_u * dz_u)
                if e_norm > 1e-12:
                    h_scale = _huber_scale(e_norm, delta=2.2) / e_norm
                    out_r.append(dx_u * h_scale)
                    out_r.append(dy_u * h_scale)
                    out_r.append(dz_u * h_scale)
                else:
                    out_r.extend((0.0, 0.0, 0.0))
                # Мягкий гладкий штраф, если луч пытается уйти выше горизонта (без разрывной ступеньки 400.0)
                if uz > -1e-4:
                    out_r.append((uz + 1e-4) * 80.0)
                else:
                    out_r.append(0.0)

            if free_scales:
                out_r.append((kp - 1.0) / 0.08)
                out_r.append((kt - 1.0) / 0.08)
            return out_r

        return res_fn

    cx_f, cy_f = 0.5 * floor_width_m, 0.5 * floor_length_m
    seed_xys = [
        (cx_f, -1.2),
        (cx_f, floor_length_m + 1.2),
        (-1.2, cy_f),
        (floor_width_m + 1.2, cy_f),
        (-1.2, 1.5),
        (-1.2, floor_length_m - 1.5),
        (floor_width_m + 1.2, 1.5),
        (cx_f, cy_f),
    ]
    if hint_xy is not None and math.isfinite(hint_xy[0]) and math.isfinite(hint_xy[1]):
        seed_xys.insert(0, (float(hint_xy[0]), float(hint_xy[1])))
    lo4 = [-18.0, -18.0, -720.0, -540.0]
    hi4 = [floor_width_m + 18.0, floor_length_m + 18.0, 720.0, 540.0]
    eps4 = [1e-3, 1e-3, 1e-2, 1e-2]

    best_4: tuple[float, list[float], int, int, list[list[float]]] | None = None
    m_center = measurements[0]

    for sp in (1, -1):
        for st in (1, -1):
            res4 = make_res_fn(sp, st, free_scales=False)
            for sx, sy in seed_xys:
                dx0 = m_center.target_x - sx
                dy0 = m_center.target_y - sy
                p0_true = math.degrees(math.atan2(dx0, dy0))
                t0_true = math.degrees(math.atan2(-known_height_m, max(0.2, math.hypot(dx0, dy0))))
                p_raw_deg = (m_center.pan_raw / RAW_MAX) * pan_range_deg
                t_raw_deg = (m_center.tilt_raw / RAW_MAX) * tilt_range_deg
                for branch_seed in (0, 1):
                    pb = p0_true if branch_seed == 0 else (p0_true + 180.0)
                    tb = t0_true if branch_seed == 0 else (-180.0 - t0_true)
                    poff_seed = ((pb - sp * p_raw_deg + 180.0) % 360.0) - 180.0
                    toff_seed = ((tb - st * t_raw_deg + 180.0) % 360.0) - 180.0
                    x_init = [sx, sy, poff_seed, toff_seed]
                    sol, cost, jtj = _damped_lm_general(res4, x_init, lo4, hi4, eps4, max_iter=40)
                    if best_4 is None or cost < best_4[0]:
                        best_4 = (cost, sol, sp, st, jtj)

    if best_4 is None or best_4[0] >= 5e4:
        raise CalibrationError(
            "Не удалось найти физически допустимое положение прибора (луч выше горизонта или точки перепутаны местами)."
        )

    cost_final, sol4, sp_best, st_best, jtj_final = best_4
    xg, yg, p_off, t_off = sol4[0], sol4[1], sol4[2], sol4[3]
    kp, kt = 1.0, 1.0

    if want_scales:
        x_ext = [xg, yg, p_off, t_off, 1.0, 1.0]
        lo_ext = lo4 + [0.75, 0.75]
        hi_ext = hi4 + [1.25, 1.25]
        eps_ext = eps4 + [1e-4, 1e-4]
        res_ext = make_res_fn(sp_best, st_best, free_scales=True)
        sol_e, cost_e, jtj_e = _damped_lm_general(res_ext, x_ext, lo_ext, hi_ext, eps_ext, max_iter=45)
        # Оцениваем наблюдаемость масштабов по чисто-данному J^T J (без вклада приора 1/0.08^2)
        prior_prec = 1.0 / (0.08 * 0.08)
        jtj_data = [row[:] for row in jtj_e]
        jtj_data[4][4] -= prior_prec
        jtj_data[5][5] -= prior_prec
        cov_data = _invert_matrix_nxn(jtj_data)
        if cov_data is not None and all(cov_data[d][d] > 0.0 for d in range(6)):
            dof_e = max(1, 2 * n_pts - 6)
            s2_e = max(0.25, (2.0 * cost_e) / dof_e)
            if math.sqrt(cov_data[4][4] * s2_e) <= 0.08 and math.sqrt(cov_data[5][5] * s2_e) <= 0.08:
                xg, yg, p_off, t_off, kp, kt = sol_e[0], sol_e[1], sol_e[2], sol_e[3], sol_e[4], sol_e[5]
                cost_final, jtj_final = cost_e, jtj_e
            else:
                obs_notes.append("Масштабы k_pan/k_tilt слабо наблюдаемы на данном наборе точек — оставлены k_pan=k_tilt=1.0.")
        else:
            obs_notes.append("Масштабы k_pan/k_tilt слабо наблюдаемы на данном наборе точек — оставлены k_pan=k_tilt=1.0.")

    param_names = ["gun_x_m", "gun_y_m", "pan_offset_deg", "tilt_off_deg"]
    if len(jtj_final) >= 6:
        param_names.extend(["k_pan", "k_tilt"])

    cov = _invert_matrix_nxn(jtj_final)
    param_uncs: dict[str, float] = {}
    if cov is not None and all(cov[i][i] > 0.0 for i in range(len(jtj_final))):
        dof = max(1, 2 * n_pts - len(jtj_final))
        s2 = max(0.25, (2.0 * cost_final) / dof)
        for name, i in zip(param_names, range(len(jtj_final))):
            param_uncs[name] = math.sqrt(cov[i][i] * s2)
        # Масштабно-инвариантный индекс обусловленности (sqrt(max VIF)), не зависящий от единиц измерения осей
        cond_num = max(
            math.sqrt(max(1.0, jtj_final[i][i] * cov[i][i]))
            for i in range(len(jtj_final))
        )
    else:
        cond_num = 1e6
        obs_notes.append("Матрица нормальных уравнений плохо обусловлена — геометрия точек близка к вырожденной.")

    p_off = ((p_off + 180.0) % 360.0) - 180.0
    t_off = ((t_off + 180.0) % 360.0) - 180.0

    model = FloorCalibrationModel(
        schema_version=SCHEMA_VERSION,
        algo_version=ALGO_VERSION,
        calibrated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        anchor_mode="global",
        anchor_value=known_height_m,
        pan_range_deg=pan_range_deg,
        tilt_range_deg=tilt_range_deg,
        pan_offset_deg=p_off,
        tilt_off_deg=t_off,
        k_pan=kp,
        k_tilt=kt,
        sign_pan=sp_best,
        sign_tilt=st_best,
        mount=mount,
        pan_raw_min=pan_raw_min,
        pan_raw_max=pan_raw_max,
        tilt_raw_min=tilt_raw_min,
        tilt_raw_max=tilt_raw_max,
        pan_bits=pan_bits,
        tilt_bits=tilt_bits,
        max_pan_speed_deg_s=max_pan_speed_deg_s,
        max_tilt_speed_deg_s=max_tilt_speed_deg_s,
        width_m=floor_width_m,
        length_m=floor_length_m,
        gun_x=xg,
        gun_y=yg,
        gun_h=known_height_m,
        condition_number=cond_num,
        param_uncertainties=param_uncs,
        observability_notes=obs_notes,
        raw_points=[[m.pan_raw, m.tilt_raw] for m in measurements],
    )

    diags: list[PointDiagnostic] = []
    errs_cm: list[float] = []
    reliable_errs_cm: list[float] = []
    min_graz = 90.0
    unreliable_cnt = 0

    for m in measurements:
        hit = model.project_raw_to_floor(m.pan_raw, m.tilt_raw, min_grazing_deg=0.01, max_distance_m=1000.0)
        if hit is None:
            raise CalibrationError(f"После оптимизации луч точки «{m.point_id}» не пересекает пол (u_z ≥ 0).")
        angs = model.raw_to_angles_deg(m.pan_raw, m.tilt_raw)
        graz, s_tilt, s_pan, q_cm = model.point_sensitivity(m.target_x, m.target_y)
        min_graz = min(min_graz, graz)
        ex_m = hit[0] - m.target_x
        ey_m = hit[1] - m.target_y
        err_cm = math.hypot(ex_m, ey_m) * 100.0
        errs_cm.append(err_cm)

        phys_budget_cm = max(3.5, 1.5 * q_cm + 0.15 * max(s_tilt, s_pan) * 100.0)
        if graz < 4.0 or q_cm > 25.0:
            unreliable_cnt += 1
            pt_status = "DEGRADED" if err_cm <= 2.5 * phys_budget_cm else "UNRELIABLE"
        else:
            reliable_errs_cm.append(err_cm)
            if err_cm <= max(6.0, 1.4 * phys_budget_cm):
                pt_status = "GOOD"
            elif err_cm <= 2.8 * phys_budget_cm:
                pt_status = "DEGRADED"
            else:
                pt_status = "UNRELIABLE"

        branch_id = 1 if math.cos(math.radians(angs[1])) < 0.0 else 0
        diags.append(
            PointDiagnostic(
                point_id=m.point_id,
                expected_x=m.target_x,
                expected_y=m.target_y,
                predicted_x=hit[0],
                predicted_y=hit[1],
                error_x_m=ex_m,
                error_y_m=ey_m,
                error_cm=err_cm,
                pan_raw=m.pan_raw,
                tilt_raw=m.tilt_raw,
                pan_deg=angs[0],
                tilt_deg=angs[1],
                branch_id=branch_id,
                grazing_deg=graz,
                sensitivity_m_per_deg=max(s_tilt, s_pan),
                quant_limit_cm=q_cm,
                status=pt_status,
            )
        )

    model.point_diagnostics = diags
    model.point_errors_cm = errs_cm
    model.rms_cm = math.sqrt(sum(e * e for e in errs_cm) / len(errs_cm))
    model.mae_cm = sum(errs_cm) / len(errs_cm)
    model.max_error_cm = max(errs_cm)
    model.worst_point_idx = max(range(len(errs_cm)), key=lambda i: errs_cm[i])
    model.min_grazing_deg = min_graz
    model.unreliable_fraction = unreliable_cnt / len(errs_cm)
    model.center_error_cm = diags[0].error_cm if diags and diags[0].point_id == "C" else 0.0
    corner_errs = [d.error_cm for d in diags if d.point_id in ("P1", "P2", "P3", "P4")]
    model.rect_error_cm = max(corner_errs) if corner_errs else model.max_error_cm

    warnings: list[str] = []
    is_8bit = pan_bits == 8 or tilt_bits == 8
    if is_8bit:
        warnings.append(f"8-битный прибор (шаг ~{pan_lsb_deg:.2f}°): точность ограничена дискретностью DMX.")
    if min_graz < 15.0:
        warnings.append(
            f"Пологие лучи (мин. угол к полу {min_graz:.1f}°, чувствительность до {max(d.sensitivity_m_per_deg for d in diags):.1f} м/°) — дальняя зона физически менее точна."
        )
    if any(
        m.pan_raw <= pan_raw_min + 400 or m.pan_raw >= pan_raw_max - 400
        or m.tilt_raw <= tilt_raw_min + 400 or m.tilt_raw >= tilt_raw_max - 400
        for m in measurements
    ):
        warnings.append("Измерения близки к механическому упору Pan/Tilt.")

    bad_pts = [d for d in diags if d.status == "UNRELIABLE"]
    if bad_pts:
        worst_d = max(bad_pts, key=lambda d: d.error_cm)
        warnings.append(
            f"Перекалибруй / проверь точку «{worst_d.point_id}» (ошибка {worst_d.error_cm:.1f} см превышает физический допуск)."
        )

    rel_rms = math.sqrt(sum(e * e for e in reliable_errs_cm) / len(reliable_errs_cm)) if reliable_errs_cm else model.rms_cm
    if cond_num > 1e5 or len(bad_pts) > len(diags) // 2:
        model.status = "UNRELIABLE"
    elif bad_pts or is_8bit or model.unreliable_fraction > 0.25 or rel_rms > 8.0:
        model.status = "DEGRADED"
    else:
        model.status = "GOOD"

    model.warnings = warnings
    return model


def calibrate_floor(
    raw_points: Sequence[Sequence[float]],
    known_height_m: float = 1.7,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    mount: str = "floor",
    pan_bits: int = 16,
    tilt_bits: int = 16,
    pan_raw_min: float = 0.0,
    pan_raw_max: float = RAW_MAX,
    tilt_raw_min: float = 0.0,
    tilt_raw_max: float = RAW_MAX,
    floor_width_m: float = FLOOR_WIDTH_M,
    floor_length_m: float = FLOOR_LENGTH_M,
    max_pan_speed_deg_s: float = 210.0,
    max_tilt_speed_deg_s: float = 160.0,
    hint_xy: tuple[float, float] | None = None,
) -> FloorCalibrationModel:
    """Калибровка по 5 или 9 каноническим точкам общего танцпола при заданной высоте пушки h."""
    if len(raw_points) not in (5, 9):
        raise CalibrationError(f"Нужно ровно 5 точек (Центр + 4 угла) или 9 (+ середины сторон), получено: {len(raw_points)}.")
    ctrl_pts = build_global_control_points(floor_width_m, floor_length_m)[: len(raw_points)]
    meas = [
        CalibrationMeasurement(point_id=pid, target_x=tx, target_y=ty, pan_raw=float(r[0]), tilt_raw=float(r[1]))
        for (pid, _lbl, tx, ty), r in zip(ctrl_pts, raw_points)
    ]
    return calibrate_fixture_global(
        meas,
        known_height_m=known_height_m,
        floor_width_m=floor_width_m,
        floor_length_m=floor_length_m,
        pan_range_deg=pan_range_deg,
        tilt_range_deg=tilt_range_deg,
        pan_bits=pan_bits,
        tilt_bits=tilt_bits,
        pan_raw_min=pan_raw_min,
        pan_raw_max=pan_raw_max,
        tilt_raw_min=tilt_raw_min,
        tilt_raw_max=tilt_raw_max,
        mount=mount,
        max_pan_speed_deg_s=max_pan_speed_deg_s,
        max_tilt_speed_deg_s=max_tilt_speed_deg_s,
        hint_xy=hint_xy,
    )


def compute_floor_error_map(
    model: FloorCalibrationModel,
    nx: int = 10,
    ny: int = 15,
    aim_uncertainty_deg: float = 0.1,
) -> list[dict[str, object]]:
    """Карта достижимости, угла скольжения, шага DMX и ожидаемой ошибки (см) по сетке танцпола."""
    grid: list[dict[str, object]] = []
    for iy in range(ny):
        v = iy / max(1, ny - 1)
        for ix in range(nx):
            u = ix / max(1, nx - 1)
            x, y = model.uv_to_floor_xy(u, v)
            cands, reason = model.ik_candidates(x, y)
            graz, s_tilt, s_pan, q_cm = model.point_sensitivity(x, y)
            expected_cm = q_cm + math.hypot(s_tilt * aim_uncertainty_deg, s_pan * aim_uncertainty_deg) * 100.0
            if not cands:
                zone_status = "UNREACHABLE"
            elif graz < 4.0 or expected_cm > 35.0:
                zone_status = "LOW_PRECISION"
            elif expected_cm > 12.0:
                zone_status = "MODERATE"
            else:
                zone_status = "HIGH_PRECISION"
            grid.append(
                {
                    "x": round(x, 2),
                    "y": round(y, 2),
                    "reachable": bool(cands),
                    "reason": reason,
                    "branches": len(cands),
                    "grazing_deg": round(graz, 2),
                    "sensitivity_m_per_deg": round(max(s_tilt, s_pan), 3),
                    "quant_error_cm": round(q_cm, 2),
                    "expected_error_cm": round(expected_cm, 1),
                    "status": zone_status,
                }
            )
    return grid


def _principal_ray_angles(model: FloorCalibrationModel, x: float, y: float) -> tuple[float, float]:
    vx, vy, vz = model.floor_to_gun_vec(x, y)
    return (math.degrees(math.atan2(vx, vy)), math.degrees(math.atan2(vz, math.hypot(vx, vy))))


def subdivide_floor_polyline(
    floor_points: Sequence[tuple[float, float]],
    max_step_m: float = 0.08,
    closed: bool = False,
    model: FloorCalibrationModel | None = None,
    max_angle_step_deg: float = 1.2,
    min_step_m: float = 0.008,
) -> list[tuple[float, float]]:
    """Адаптивное дробление ломаной в координатах пола по метрам и угловой чувствительности вблизи пушки."""
    if len(floor_points) < 2:
        return list(floor_points)
    pts = list(floor_points)
    if closed and pts[0] != pts[-1]:
        pts.append(pts[0])

    step_lim = max(0.01, float(max_step_m))
    min_lim = max(0.002, float(min_step_m))
    out: list[tuple[float, float]] = [pts[0]]

    def refine_seg(a: tuple[float, float], b: tuple[float, float], depth: int = 0) -> None:
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        need_split = dist > step_lim
        if not need_split and model is not None and dist > min_lim and depth < 9:
            pa, ta = _principal_ray_angles(model, a[0], a[1])
            pb, tb = _principal_ray_angles(model, b[0], b[1])
            d_az = abs(((pb - pa + 180.0) % 360.0) - 180.0)
            d_el = abs(tb - ta)
            if max(d_az, d_el) > max_angle_step_deg:
                need_split = True
        if need_split and dist > min_lim and depth < 10:
            mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
            refine_seg(a, mid, depth + 1)
            refine_seg(mid, b, depth + 1)
        else:
            out.append(b)

    for a, b in zip(pts, pts[1:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
            refine_seg(a, b, 0)
    return out


def plan_floor_trajectory(
    model: FloorCalibrationModel,
    floor_points: Sequence[tuple[float, float]],
    max_step_m: float = 0.08,
    closed: bool = False,
    start_pan_raw: float | None = None,
    start_tilt_raw: float | None = None,
    pan_weight: float = 1.5,
    tilt_weight: float = 1.0,
    total_duration_s: float = 4.0,
) -> list[TrajectorySample]:
    """Глобально оптимальное планирование ветвей IK по траектории на полу через динамическое программирование."""
    dense = subdivide_floor_polyline(floor_points, max_step_m=max_step_m, closed=closed, model=model)
    if not dense:
        return []

    cand_lists: list[list[IKCandidate]] = []
    valid_pts: list[tuple[float, float]] = []
    gap_before: list[bool] = []
    had_gap = False

    for x, y in dense:
        cands, _reason = model.ik_candidates(x, y)
        if cands:
            cand_lists.append(cands)
            valid_pts.append((x, y))
            gap_before.append(had_gap)
            had_gap = False
        else:
            had_gap = True

    if not cand_lists:
        return []

    n = len(cand_lists)
    base_dt = max(0.01, float(total_duration_s) / max(1, n - 1))
    seg_dists = [0.0] + [
        math.hypot(valid_pts[i][0] - valid_pts[i - 1][0], valid_pts[i][1] - valid_pts[i - 1][1])
        for i in range(1, n)
    ]
    total_len = sum(seg_dists)
    if total_len > 1e-6:
        dt_steps = [base_dt] + [max(0.005, float(total_duration_s) * (seg_dists[i] / total_len)) for i in range(1, n)]
    else:
        dt_steps = [base_dt] * n

    def solve_dp_from(init_costs: list[float]) -> tuple[list[float], list[list[int]]]:
        costs_tbl: list[list[float]] = [init_costs]
        prev_tbl: list[list[int]] = [[-1] * len(cand_lists[0])]
        vel_tbl: list[list[tuple[float, float]]] = [[(0.0, 0.0)] * len(cand_lists[0])]

        for i in range(1, n):
            dt_i = dt_steps[i]
            max_dp_step = model.max_pan_speed_deg_s * dt_i
            max_dt_step = model.max_tilt_speed_deg_s * dt_i
            prev_cands = cand_lists[i - 1]
            prev_costs = costs_tbl[i - 1]
            prev_vels = vel_tbl[i - 1]
            cur_cands = cand_lists[i]

            cur_costs: list[float] = []
            cur_prev: list[int] = []
            cur_vels: list[tuple[float, float]] = []

            for c_cur in cur_cands:
                best_c = float("inf")
                best_k = 0
                best_v = (0.0, 0.0)
                lim_pen = 4.0 * max(0.0, 1.0 - c_cur.limit_margin_raw / 1500.0)

                for k, c_pre in enumerate(prev_cands):
                    dp_signed = c_cur.pan_deg - c_pre.pan_deg
                    dt_signed = c_cur.tilt_deg - c_pre.tilt_deg
                    adp, adt = abs(dp_signed), abs(dt_signed)

                    physical_reconfig = (c_cur.branch_id != c_pre.branch_id) or (adp > 90.0) or (adt > 60.0)
                    b_pen = 400.0 if physical_reconfig else 0.0

                    v_excess = max(0.0, adp - max_dp_step) * 35.0 + max(0.0, adt - max_dt_step) * 35.0
                    vp_cur = dp_signed / dt_i
                    vt_cur = dt_signed / dt_i
                    vp_pre, vt_pre = prev_vels[k]
                    acc_p_deg_s2 = abs(vp_cur - vp_pre) / dt_i
                    acc_t_deg_s2 = abs(vt_cur - vt_pre) / dt_i
                    acc_p_step = acc_p_deg_s2 * dt_i * dt_i
                    acc_t_step = acc_t_deg_s2 * dt_i * dt_i
                    a_pen = (
                        0.4 * (acc_p_step + acc_t_step)
                        + max(0.0, acc_p_deg_s2 - model.max_pan_accel_deg_s2) * (dt_i * dt_i * 15.0)
                        + max(0.0, acc_t_deg_s2 - model.max_tilt_accel_deg_s2) * (dt_i * dt_i * 15.0)
                    )

                    tot = prev_costs[k] + pan_weight * adp + tilt_weight * adt + b_pen + v_excess + a_pen + lim_pen
                    if tot < best_c:
                        best_c = tot
                        best_k = k
                        best_v = (vp_cur, vt_cur)

                cur_costs.append(best_c)
                cur_prev.append(best_k)
                cur_vels.append(best_v)

            costs_tbl.append(cur_costs)
            prev_tbl.append(cur_prev)
            vel_tbl.append(cur_vels)
        return costs_tbl[-1], prev_tbl

    if start_pan_raw is not None and start_tilt_raw is not None:
        sp_deg, st_deg = model.raw_to_angles_deg(start_pan_raw, start_tilt_raw)
        base_c0 = [pan_weight * abs(c.pan_deg - sp_deg) + tilt_weight * abs(c.tilt_deg - st_deg) for c in cand_lists[0]]
    else:
        base_c0 = [max(0.0, 2.0 * (1.0 - c.limit_margin_raw / 1500.0)) for c in cand_lists[0]]

    is_cyclic = (
        closed
        and n >= 3
        and math.hypot(valid_pts[0][0] - valid_pts[-1][0], valid_pts[0][1] - valid_pts[-1][1]) < 1e-4
        and len(cand_lists[0]) == len(cand_lists[-1])
        and len(cand_lists[0]) <= 8
    )

    if is_cyclic:
        best_total = float("inf")
        best_end_idx = 0
        best_prev_tbl: list[list[int]] = []
        for s0 in range(len(cand_lists[0])):
            init_c = [base_c0[k] if k == s0 else 1e12 for k in range(len(cand_lists[0]))]
            end_costs, p_tbl = solve_dp_from(init_c)
            c_start = cand_lists[0][s0]
            for e_idx, c_end in enumerate(cand_lists[-1]):
                adp_seam = abs(c_end.pan_deg - c_start.pan_deg)
                adt_seam = abs(c_end.tilt_deg - c_start.tilt_deg)
                seam_pen = (
                    pan_weight * adp_seam + tilt_weight * adt_seam
                    if (c_end.branch_id == c_start.branch_id and adp_seam <= 90.0 and adt_seam <= 60.0)
                    else (400.0 + pan_weight * adp_seam + tilt_weight * adt_seam)
                )
                if end_costs[e_idx] + seam_pen < best_total:
                    best_total = end_costs[e_idx] + seam_pen
                    best_end_idx = e_idx
                    best_prev_tbl = p_tbl
        idx = best_end_idx
        dp_prev = best_prev_tbl
    else:
        end_costs, dp_prev = solve_dp_from(base_c0)
        idx = min(range(len(end_costs)), key=lambda k: end_costs[k])

    chosen: list[IKCandidate] = [cand_lists[-1][idx]]
    for i in range(n - 1, 0, -1):
        idx = dp_prev[i][idx]
        chosen.append(cand_lists[i - 1][idx])
    chosen.reverse()

    samples: list[TrajectorySample] = []
    for i, ((x, y), cand) in enumerate(zip(valid_pts, chosen)):
        blank = False
        hold_s = 0.0
        if i > 0:
            prev_c = chosen[i - 1]
            adp = abs(cand.pan_deg - prev_c.pan_deg)
            adt = abs(cand.tilt_deg - prev_c.tilt_deg)
            physical_reconfig = (cand.branch_id != prev_c.branch_id) or (adp > 90.0) or (adt > 60.0)
            step_dt = dt_steps[i]
            speed_exceeded = (adp > model.max_pan_speed_deg_s * step_dt * 1.25 and adp > 8.0) or (
                adt > model.max_tilt_speed_deg_s * step_dt * 1.25 and adt > 8.0
            )
            if physical_reconfig or speed_exceeded or gap_before[i]:
                blank = True
                slew_p = adp / max(10.0, model.max_pan_speed_deg_s)
                slew_t = adt / max(10.0, model.max_tilt_speed_deg_s)
                hold_s = max(0.08, max(slew_p, slew_t) + 0.06)
        samples.append(
            TrajectorySample(
                x=x,
                y=y,
                pan_raw=cand.pan_raw,
                tilt_raw=cand.tilt_raw,
                branch_id=cand.branch_id,
                pan_turn=cand.pan_turn,
                blank=blank,
                blank_hold_s=hold_s,
            )
        )
    return samples


def append_calibration_log(log_path: str | Path, fixture_name: str, model: FloorCalibrationModel) -> None:
    p = Path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = (
        f"[{model.calibrated_at}] {fixture_name} (v{model.schema_version}, status={model.status}): "
        f"floor={model.width_m:.2f}x{model.length_m:.2f} "
        f"gun=({model.gun_x:.2f},{model.gun_y:.2f},h={model.gun_h:.2f}) "
        f"off=({model.pan_offset_deg:.2f},{model.tilt_off_deg:.2f}) "
        f"k=({model.k_pan:.4f},{model.k_tilt:.4f}) signs=({model.sign_pan:+d},{model.sign_tilt:+d}) "
        f"cond={model.condition_number:.1f} rms={model.rms_cm:.2f}cm max={model.max_error_cm:.2f}cm "
        f"min_alpha={model.min_grazing_deg:.2f}deg pts={[round(e, 1) for e in model.point_errors_cm]}\n"
    )
    with p.open("a", encoding="utf-8") as fh:
        fh.write(line)
