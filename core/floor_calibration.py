from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

RAW_MAX = 65535.0
SCHEMA_VERSION = 3
ALGO_VERSION = "3.0-global-ik-dp"

# Global dancefloor coordinate system (Spec §1.1):
# Origin at P1=(0,0), X along width 9.0m, Y along length 20.0m, Z vertically up.
FLOOR_WIDTH_M = 9.0
FLOOR_LENGTH_M = 20.0

def build_global_control_points(
    width_m: float = FLOOR_WIDTH_M,
    length_m: float = FLOOR_LENGTH_M,
) -> tuple[tuple[str, str, float, float], ...]:
    """Build the 17 canonical floor control points on [0, width_m] x [0, length_m] (Spec §1.1)."""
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
        ("Q1", "Квадрант 1", 0.25, 0.25),
        ("Q2", "Квадрант 2", 0.75, 0.25),
        ("Q3", "Квадрант 3", 0.75, 0.75),
        ("Q4", "Квадрант 4", 0.25, 0.75),
        ("N1", "Ближняя 1", 0.25, 0.125),
        ("N2", "Ближняя 2", 0.75, 0.125),
        ("N3", "Средняя 1", 0.25, 0.5),
        ("N4", "Средняя 2", 0.75, 0.5),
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
    """Human-readable calibration failure."""


def quantize_raw(raw_val: float, bits: int = 16) -> float:
    """Single-step DMX quantization back to 0..65535 scale without intermediate double rounding."""
    if bits == 8:
        b8 = max(0, min(255, round(raw_val * 255.0 / RAW_MAX)))
        return b8 * (RAW_MAX / 255.0)
    return float(max(0, min(65535, round(raw_val))))


@dataclass
class AxisLUT:
    """Strictly monotone Fritsch-Carlson PCHIP LUT mapping raw [0..65535] <-> relative angle (deg)."""

    raw_knots: list[float]
    deg_knots: list[float]
    version: int = 1
    boundary_policy: str = "reject"  # "reject" | "clamp"
    _slopes: list[float] = field(default_factory=list, repr=False)
    _increasing: bool = field(default=True, repr=False)

    def __post_init__(self) -> None:
        if len(self.raw_knots) < 2 or len(self.raw_knots) != len(self.deg_knots):
            raise CalibrationError("LUT требует минимум 2 пар (raw, deg) одинаковой длины.")
        for i, r in enumerate(self.raw_knots):
            if not (0.0 <= r <= RAW_MAX) or not math.isfinite(r) or not math.isfinite(self.deg_knots[i]):
                raise CalibrationError("LUT содержит некорректные значения raw/deg.")
            if i > 0 and r <= self.raw_knots[i - 1]:
                raise CalibrationError("Узлы raw в LUT должны строго возрастать.")

        diffs = [self.deg_knots[i + 1] - self.deg_knots[i] for i in range(len(self.deg_knots) - 1)]
        if all(d > 1e-6 for d in diffs):
            self._increasing = True
        elif all(d < -1e-6 for d in diffs):
            self._increasing = False
        else:
            raise CalibrationError("LUT должна быть строго монотонной по углу.")
        self._slopes = self._compute_pchip_slopes()

    def _compute_pchip_slopes(self) -> list[float]:
        n = len(self.raw_knots)
        h = [self.raw_knots[i + 1] - self.raw_knots[i] for i in range(n - 1)]
        delta = [(self.deg_knots[i + 1] - self.deg_knots[i]) / h[i] for i in range(n - 1)]
        if n == 2:
            return [delta[0], delta[0]]

        d = [0.0] * n
        for i in range(1, n - 1):
            if delta[i - 1] * delta[i] > 0.0:
                w1 = 2.0 * h[i] + h[i - 1]
                w2 = h[i] + 2.0 * h[i - 1]
                d[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])
            else:
                d[i] = 0.0

        # Endpoint slopes (shape-preserving)
        d0 = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
        if d0 * delta[0] <= 0.0:
            d0 = 0.0
        elif abs(d0) > 3.0 * abs(delta[0]):
            d0 = 3.0 * delta[0]
        d[0] = d0

        dn = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
        if dn * delta[-1] <= 0.0:
            dn = 0.0
        elif abs(dn) > 3.0 * abs(delta[-1]):
            dn = 3.0 * delta[-1]
        d[-1] = dn
        return d

    def raw_to_deg(self, raw: float) -> float | None:
        r_min, r_max = self.raw_knots[0], self.raw_knots[-1]
        if raw < r_min - 1e-6 or raw > r_max + 1e-6:
            if self.boundary_policy == "clamp":
                raw = max(r_min, min(r_max, raw))
            else:
                return None
        raw = max(r_min, min(r_max, raw))
        # Binary search interval
        lo, hi = 0, len(self.raw_knots) - 2
        while lo <= hi:
            mid = (lo + hi) // 2
            if raw < self.raw_knots[mid]:
                hi = mid - 1
            elif raw > self.raw_knots[mid + 1]:
                lo = mid + 1
            else:
                lo = mid
                break
        i = max(0, min(len(self.raw_knots) - 2, lo))
        h = self.raw_knots[i + 1] - self.raw_knots[i]
        t = (raw - self.raw_knots[i]) / h
        t2, t3 = t * t, t * t * t
        h00 = 2.0 * t3 - 3.0 * t2 + 1.0
        h10 = t3 - 2.0 * t2 + t
        h01 = -2.0 * t3 + 3.0 * t2
        h11 = t3 - t2
        return (
            h00 * self.deg_knots[i]
            + h10 * h * self._slopes[i]
            + h01 * self.deg_knots[i + 1]
            + h11 * h * self._slopes[i + 1]
        )

    def deg_to_raw(self, deg: float) -> float | None:
        d_first, d_last = self.deg_knots[0], self.deg_knots[-1]
        d_min, d_max = (d_first, d_last) if self._increasing else (d_last, d_first)
        if deg < d_min - 1e-6 or deg > d_max + 1e-6:
            if self.boundary_policy == "clamp":
                deg = max(d_min, min(d_max, deg))
            else:
                return None
        lo, hi = self.raw_knots[0], self.raw_knots[-1]
        for _ in range(42):
            mid = 0.5 * (lo + hi)
            val = self.raw_to_deg(mid)
            assert val is not None
            err = val - deg
            if abs(err) < 1e-7 or (hi - lo) < 1e-6:
                return mid
            if (err < 0.0 and self._increasing) or (err > 0.0 and not self._increasing):
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    def verify_invertibility(self, samples: int = 64) -> float:
        max_raw_err = 0.0
        r0, r1 = self.raw_knots[0], self.raw_knots[-1]
        for i in range(samples + 1):
            r = r0 + (r1 - r0) * (i / samples)
            d = self.raw_to_deg(r)
            assert d is not None
            r_back = self.deg_to_raw(d)
            assert r_back is not None
            max_raw_err = max(max_raw_err, abs(r_back - r))
        return max_raw_err

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "boundary_policy": self.boundary_policy,
            "raw_knots": [round(r, 3) for r in self.raw_knots],
            "deg_knots": [round(d, 5) for d in self.deg_knots],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object] | None) -> AxisLUT | None:
        if not raw or not isinstance(raw, dict):
            return None
        rk = raw.get("raw_knots")
        dk = raw.get("deg_knots")
        if not isinstance(rk, list) or not isinstance(dk, list) or len(rk) < 2:
            return None
        return cls(
            raw_knots=[float(x) for x in rk],
            deg_knots=[float(x) for x in dk],
            version=int(raw.get("version", 1)),  # type: ignore[arg-type]
            boundary_policy=str(raw.get("boundary_policy", "reject")),
        )


@dataclass(slots=True)
class IKCandidate:
    pan_raw: float
    tilt_raw: float
    pan_deg: float
    tilt_deg: float
    branch_id: int  # 0 = normal, 1 = flipped yoke
    pan_turn: int   # integer multiple of 360°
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
    """Unified v3 inverse-camera model of a moving head on the shared 9 x 20 m dancefloor."""

    schema_version: int = SCHEMA_VERSION
    algo_version: str = ALGO_VERSION
    calibrated_at: str = ""
    anchor_mode: str = "global"  # "global" | "height" | "side_w" | "side_l" | "none"
    anchor_value: float = 0.7
    is_relative: bool = False
    first_corner_name: str = "Угол 1 (0, 0)"

    pan_range_deg: float = 540.0
    tilt_range_deg: float = 270.0
    pan_offset_deg: float = 0.0
    tilt_off_deg: float = 0.0
    k_pan: float = 1.0
    k_tilt: float = 1.0
    sign_pan: int = 1
    sign_tilt: int = 1
    mount: str = "floor"

    # Mechanical limits & resolution
    pan_raw_min: float = 0.0
    pan_raw_max: float = RAW_MAX
    tilt_raw_min: float = 0.0
    tilt_raw_max: float = RAW_MAX
    pan_bits: int = 16
    tilt_bits: int = 16
    max_pan_speed_deg_s: float = 360.0
    max_tilt_speed_deg_s: float = 270.0
    max_pan_accel_deg_s2: float = 1200.0
    max_tilt_accel_deg_s2: float = 1000.0
    pan_lut: AxisLUT | None = None
    tilt_lut: AxisLUT | None = None

    # Unified global dancefloor dimensions (width_m along X = 9m, length_m along Y = 20m) & gun pose
    width_m: float = FLOOR_WIDTH_M
    length_m: float = FLOOR_LENGTH_M
    gun_x: float = 0.0
    gun_y: float = 0.0
    gun_h: float = 0.7

    # Legacy v2 local-frame basis (kept only so v2 models load & operate identically until re-calibrated)
    use_global_frame: bool = True
    center_gun_xy: tuple[float, float] = (0.0, 0.0)
    axis_x_gun: tuple[float, float] = (1.0, 0.0)
    axis_y_gun: tuple[float, float] = (0.0, 1.0)

    # Quality metrics & observability diagnostics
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

    def raw_to_angles_deg(self, pan_raw: float, tilt_raw: float) -> tuple[float, float] | None:
        if self.pan_lut is not None:
            p_rel = self.pan_lut.raw_to_deg(pan_raw)
            if p_rel is None:
                return None
            pan_deg = self.pan_offset_deg + self.sign_pan * p_rel
        else:
            pan_deg = self.pan_offset_deg + self.sign_pan * (pan_raw / RAW_MAX) * self.pan_range_deg * self.k_pan

        if self.tilt_lut is not None:
            t_rel = self.tilt_lut.raw_to_deg(tilt_raw)
            if t_rel is None:
                return None
            tilt_deg = self.tilt_off_deg + self.sign_tilt * t_rel
        else:
            tilt_deg = self.tilt_off_deg + self.sign_tilt * (tilt_raw / RAW_MAX) * self.tilt_range_deg * self.k_tilt
        return (pan_deg, tilt_deg)

    def angles_deg_to_raw(self, pan_deg: float, tilt_deg: float) -> tuple[float, float] | None:
        """Exact inverse of raw_to_angles_deg WITHOUT any silent clamping."""
        if self.pan_lut is not None:
            p_rel = (pan_deg - self.pan_offset_deg) * self.sign_pan
            pan_raw = self.pan_lut.deg_to_raw(p_rel)
            if pan_raw is None:
                return None
        else:
            p_den = self.sign_pan * self.pan_range_deg * self.k_pan
            if abs(p_den) < 1e-9:
                return None
            pan_raw = ((pan_deg - self.pan_offset_deg) / p_den) * RAW_MAX

        if self.tilt_lut is not None:
            t_rel = (tilt_deg - self.tilt_off_deg) * self.sign_tilt
            tilt_raw = self.tilt_lut.deg_to_raw(t_rel)
            if tilt_raw is None:
                return None
        else:
            t_den = self.sign_tilt * self.tilt_range_deg * self.k_tilt
            if abs(t_den) < 1e-9:
                return None
            tilt_raw = ((tilt_deg - self.tilt_off_deg) / t_den) * RAW_MAX

        if not (math.isfinite(pan_raw) and math.isfinite(tilt_raw)):
            return None
        return (pan_raw, tilt_raw)

    def forward_ray(self, pan_raw: float, tilt_raw: float) -> tuple[float, float, float] | None:
        angs = self.raw_to_angles_deg(pan_raw, tilt_raw)
        if angs is None:
            return None
        p = math.radians(angs[0])
        t = math.radians(angs[1])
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
        """Forward model: intersect beam ray from (gun_x, gun_y, gun_h) with floor Z = 0."""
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
        if self.use_global_frame:
            return (self.gun_x + ux * dist, self.gun_y + uy * dist)
        # Legacy v2 gun-centered local projection -> centered floor (x, y)
        lx, ly = ux * dist, uy * dist
        dx, dy = lx - self.center_gun_xy[0], ly - self.center_gun_xy[1]
        return (
            dx * self.axis_x_gun[0] + dy * self.axis_x_gun[1],
            dx * self.axis_y_gun[0] + dy * self.axis_y_gun[1],
        )

    def point_sensitivity(self, x: float, y: float) -> tuple[float, float, float, float]:
        """Return (grazing_deg, s_tilt_m_per_deg, s_pan_m_per_deg, quant_err_cm) at floor point (x, y)."""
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
        """Map Canvas (U, V) in [0, 1]^2 to floor (X, Y): global [0..9]x[0..20] in v3, centered in v2."""
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        if self.use_global_frame:
            return (cu * self.width_m, cv * self.length_m)
        return ((cu - 0.5) * self.width_m, (cv - 0.5) * self.length_m)

    def floor_to_gun_vec(self, x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
        if self.use_global_frame:
            return (x - self.gun_x, y - self.gun_y, z - self.gun_h)
        gx = self.center_gun_xy[0] + x * self.axis_x_gun[0] + y * self.axis_y_gun[0]
        gy = self.center_gun_xy[1] + x * self.axis_x_gun[1] + y * self.axis_y_gun[1]
        return (gx, gy, z - self.gun_h)

    def ik_candidates(self, x: float, y: float, z: float = 0.0) -> tuple[list[IKCandidate], str]:
        """Generate all physically valid, forward-verified IK candidates for 3D point (x, y, z) (NO CLAMP)."""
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
        t0_deg = math.degrees(math.atan2(vz, r_horiz))  # (-90, +90)

        out: list[IKCandidate] = []
        saw_pan_oob = False
        saw_tilt_oob = False
        saw_lut_oob = False

        branches = (
            (0, p0_deg, t0_deg),
            (1, p0_deg + 180.0, -180.0 - t0_deg),
        )
        seen_raw: list[tuple[float, float]] = []

        for branch_id, p_base, t_base in branches:
            for t_turn in range(-2, 3):
                t_deg = t_base + 360.0 * t_turn
                for p_turn in range(-4, 5):
                    p_deg = p_base + 360.0 * p_turn
                    raw_pair = self.angles_deg_to_raw(p_deg, t_deg)
                    if raw_pair is None:
                        saw_lut_oob = True
                        continue
                    pr, tr = raw_pair
                    if not (self.pan_raw_min <= pr <= self.pan_raw_max):
                        saw_pan_oob = True
                        continue
                    if not (self.tilt_raw_min <= tr <= self.tilt_raw_max):
                        saw_tilt_oob = True
                        continue
                    if any(abs(pr - sp) < 1e-3 and abs(tr - st) < 1e-3 for sp, st in seen_raw):
                        continue

                    pq = quantize_raw(pr, self.pan_bits)
                    tq = quantize_raw(tr, self.tilt_bits)

                    if is_aerial:
                        # 3D aerial forward ray verification (supports horizontal & upward beams Z >= gun_h)
                        ray = self.forward_ray(pr, tr)
                        if ray is None:
                            continue
                        if ray[0] * t_unit[0] + ray[1] * t_unit[1] + ray[2] * t_unit[2] < 0.9999:
                            continue
                        q_ray = self.forward_ray(pq, tq)
                        if q_ray is not None:
                            q_dot = max(-1.0, min(1.0, q_ray[0] * t_unit[0] + q_ray[1] * t_unit[1] + q_ray[2] * t_unit[2]))
                            q_err_cm = math.acos(q_dot) * v_len * 100.0
                        else:
                            q_err_cm = 999.0
                    else:
                        # Floor-plane forward verification in continuous float space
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
        if saw_tilt_oob and not saw_pan_oob:
            return ([], "tilt_limit")
        if saw_pan_oob and not saw_tilt_oob:
            return ([], "pan_limit")
        if saw_lut_oob:
            return ([], "lut_domain")
        return ([], "unreachable_limits")

    def candidates_for_floor(self, x: float, y: float) -> list[tuple[float, float]]:
        cands, _ = self.ik_candidates(x, y)
        return [(c.pan_raw, c.tilt_raw) for c in cands]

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
        """Select physically best verified IK candidate without clamping unreachable targets."""
        cands, reason = self.ik_candidates(x, y, z=z)
        if not cands:
            return (None, reason)

        prev_angs = self.raw_to_angles_deg(prev_pan_raw, prev_tilt_raw)

        def cost(c: IKCandidate) -> float:
            if prev_angs is not None:
                dp = abs(c.pan_deg - prev_angs[0])
                dt = abs(c.tilt_deg - prev_angs[1])
            else:
                dp = abs(c.pan_raw - prev_pan_raw) * (self.pan_range_deg / RAW_MAX)
                dt = abs(c.tilt_raw - prev_tilt_raw) * (self.tilt_range_deg / RAW_MAX)
            b_pen = branch_switch_penalty_deg if (prev_branch_id is not None and c.branch_id != prev_branch_id) else 0.0
            # Soft penalty when within ~1500 raw (~12°) of mechanical stop
            lim_pen = limit_margin_weight * max(0.0, 1.0 - c.limit_margin_raw / 1500.0)
            return pan_weight * dp + tilt_weight * dt + b_pen + lim_pen

        return (min(cands, key=cost), "OK")

    def solve_point_raw(
        self,
        x: float,
        y: float,
        prev_pan_raw: float = RAW_MAX * 0.5,
        prev_tilt_raw: float = RAW_MAX * 0.5,
        pan_weight: float = 1.5,
        tilt_weight: float = 1.0,
    ) -> tuple[float, float] | None:
        cand, _ = self.solve_ik(
            x, y, prev_pan_raw=prev_pan_raw, prev_tilt_raw=prev_tilt_raw,
            pan_weight=pan_weight, tilt_weight=tilt_weight,
        )
        return (cand.pan_raw, cand.tilt_raw) if cand is not None else None

    def solve_uv_raw(
        self,
        u: float,
        v: float,
        prev_pan_raw: float = RAW_MAX * 0.5,
        prev_tilt_raw: float = RAW_MAX * 0.5,
    ) -> tuple[float, float] | None:
        x, y = self.uv_to_floor_xy(u, v)
        return self.solve_point_raw(x, y, prev_pan_raw=prev_pan_raw, prev_tilt_raw=prev_tilt_raw)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "algo_version": self.algo_version,
            "calibrated_at": self.calibrated_at,
            "anchor_mode": self.anchor_mode,
            "anchor_value": round(self.anchor_value, 4),
            "is_relative": self.is_relative,
            "first_corner_name": self.first_corner_name,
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
            "pan_lut": self.pan_lut.to_dict() if self.pan_lut else None,
            "tilt_lut": self.tilt_lut.to_dict() if self.tilt_lut else None,
            "width_m": round(self.width_m, 4),
            "length_m": round(self.length_m, 4),
            "gun_x": round(self.gun_x, 4),
            "gun_y": round(self.gun_y, 4),
            "gun_h": round(self.gun_h, 4),
            "use_global_frame": self.use_global_frame,
            "center_gun_xy": [round(self.center_gun_xy[0], 5), round(self.center_gun_xy[1], 5)],
            "axis_x_gun": [round(self.axis_x_gun[0], 6), round(self.axis_x_gun[1], 6)],
            "axis_y_gun": [round(self.axis_y_gun[0], 6), round(self.axis_y_gun[1], 6)],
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
        def pair2(k: str, default: tuple[float, float]) -> tuple[float, float]:
            v = raw.get(k)
            if isinstance(v, (list, tuple)) and len(v) == 2:
                return (float(v[0]), float(v[1]))
            return default

        ver = int(raw.get("schema_version", 2))  # type: ignore[arg-type]
        # Safe v2 -> v3 migration: v2 models did not store use_global_frame (they used local center_gun_xy)
        use_global = bool(raw.get("use_global_frame", ver >= 3))
        raw_uncs = raw.get("param_uncertainties")
        uncs = {str(k): float(v) for k, v in raw_uncs.items()} if isinstance(raw_uncs, dict) else {}
        raw_diags = raw.get("point_diagnostics")
        diags = [PointDiagnostic.from_dict(d) for d in raw_diags if isinstance(d, dict)] if isinstance(raw_diags, list) else []

        return cls(
            schema_version=ver,
            algo_version=str(raw.get("algo_version", ALGO_VERSION)),
            calibrated_at=str(raw.get("calibrated_at", "")),
            anchor_mode=str(raw.get("anchor_mode", "global" if use_global else "height")),
            anchor_value=float(raw.get("anchor_value", 0.7)),  # type: ignore[arg-type]
            is_relative=bool(raw.get("is_relative", False)),
            first_corner_name=str(raw.get("first_corner_name", "Угол 1 (0, 0)")),
            pan_range_deg=float(raw.get("pan_range_deg", 540.0)),  # type: ignore[arg-type]
            tilt_range_deg=float(raw.get("tilt_range_deg", 270.0)),  # type: ignore[arg-type]
            pan_offset_deg=float(raw.get("pan_offset_deg", 0.0)),  # type: ignore[arg-type]
            tilt_off_deg=float(raw.get("tilt_off_deg", 0.0)),  # type: ignore[arg-type]
            k_pan=float(raw.get("k_pan", 1.0)),  # type: ignore[arg-type]
            k_tilt=float(raw.get("k_tilt", 1.0)),  # type: ignore[arg-type]
            sign_pan=int(raw.get("sign_pan", 1)),  # type: ignore[arg-type]
            sign_tilt=int(raw.get("sign_tilt", 1)),  # type: ignore[arg-type]
            mount=str(raw.get("mount", "truss")),
            pan_raw_min=float(raw.get("pan_raw_min", 0.0)),  # type: ignore[arg-type]
            pan_raw_max=float(raw.get("pan_raw_max", RAW_MAX)),  # type: ignore[arg-type]
            tilt_raw_min=float(raw.get("tilt_raw_min", 0.0)),  # type: ignore[arg-type]
            tilt_raw_max=float(raw.get("tilt_raw_max", RAW_MAX)),  # type: ignore[arg-type]
            pan_bits=int(raw.get("pan_bits", 16)),  # type: ignore[arg-type]
            tilt_bits=int(raw.get("tilt_bits", 16)),  # type: ignore[arg-type]
            max_pan_speed_deg_s=float(raw.get("max_pan_speed_deg_s", 360.0)),  # type: ignore[arg-type]
            max_tilt_speed_deg_s=float(raw.get("max_tilt_speed_deg_s", 270.0)),  # type: ignore[arg-type]
            max_pan_accel_deg_s2=float(raw.get("max_pan_accel_deg_s2", 1200.0)),  # type: ignore[arg-type]
            max_tilt_accel_deg_s2=float(raw.get("max_tilt_accel_deg_s2", 1000.0)),  # type: ignore[arg-type]
            pan_lut=AxisLUT.from_dict(raw.get("pan_lut")),  # type: ignore[arg-type]
            tilt_lut=AxisLUT.from_dict(raw.get("tilt_lut")),  # type: ignore[arg-type]
            width_m=float(raw.get("width_m", FLOOR_WIDTH_M)),  # type: ignore[arg-type]
            length_m=float(raw.get("length_m", FLOOR_LENGTH_M)),  # type: ignore[arg-type]
            gun_x=float(raw.get("gun_x", 0.0)),  # type: ignore[arg-type]
            gun_y=float(raw.get("gun_y", 0.0)),  # type: ignore[arg-type]
            gun_h=float(raw.get("gun_h", 5.0)),  # type: ignore[arg-type]
            use_global_frame=use_global,
            center_gun_xy=pair2("center_gun_xy", (0.0, 0.0)),
            axis_x_gun=pair2("axis_x_gun", (1.0, 0.0)),
            axis_y_gun=pair2("axis_y_gun", (0.0, 1.0)),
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


def to_floor(
    raw: Sequence[float],
    h: float,
    kp: float,
    kt: float,
    tilt_off_deg: float,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    sign_pan: int = 1,
    sign_tilt: int = 1,
    pan_offset_deg: float = 0.0,
    gun_x: float = 0.0,
    gun_y: float = 0.0,
) -> tuple[float, float] | None:
    """Forward model: project 16-bit (pan_raw, tilt_raw) ray onto horizontal floor Z = 0 from (gun_x, gun_y, h)."""
    if h <= 0.0:
        return None
    p = math.radians(pan_offset_deg + sign_pan * (raw[0] / RAW_MAX) * pan_range_deg * kp)
    t = math.radians(tilt_off_deg + sign_tilt * (raw[1] / RAW_MAX) * tilt_range_deg * kt)
    ct = math.cos(t)
    ux = math.sin(p) * ct
    uy = math.cos(p) * ct
    uz = math.sin(t)
    if not (math.isfinite(ux) and math.isfinite(uy) and math.isfinite(uz)) or uz > -1e-4:
        return None
    dist = h / -uz
    if dist > 500.0:
        return None
    return (gun_x + ux * dist, gun_y + uy * dist)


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
    """Pseudo-Huber residual mapping r -> r_eff so 0.5*r_eff^2 equals Huber loss."""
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
    known_height_m: float = 0.7,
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
    solve_height: bool = False,
    pan_lut: AxisLUT | None = None,
    tilt_lut: AxisLUT | None = None,
    max_pan_speed_deg_s: float = 360.0,
    max_tilt_speed_deg_s: float = 270.0,
    hint_xy: tuple[float, float] | None = None,
) -> FloorCalibrationModel:
    """
    Phase C: Calibrate an individual fixture against KNOWN global floor coordinates (X in [0..9], Y in [0..20]).
    Uses sensitivity-weighted Huber robust loss, observability analysis, and resolution-aware quality diagnostics.
    """
    n_pts = len(measurements)
    if n_pts < 5:
        raise CalibrationError(f"Для надёжной калибровки нужно минимум 5 точек, получено: {n_pts}.")
    for m in measurements:
        if not (0.0 <= m.pan_raw <= RAW_MAX and 0.0 <= m.tilt_raw <= RAW_MAX):
            raise CalibrationError(f"Точка «{m.point_id}» имеет raw вне 0..65535.")
    if known_height_m <= 0.05 or not math.isfinite(known_height_m):
        raise CalibrationError(f"Некорректная высота прибора h = {known_height_m} м.")

    _check_targets_non_collinear([(m.target_x, m.target_y) for m in measurements])

    # Check raw spread (detect duplicated/collinear measurements)
    pan_span = max(m.pan_raw for m in measurements) - min(m.pan_raw for m in measurements)
    tilt_span = max(m.tilt_raw for m in measurements) - min(m.tilt_raw for m in measurements)
    if pan_span < 120.0 or tilt_span < 40.0:
        raise CalibrationError("Измерения Pan или Tilt почти не меняются — проверьте, что точки наведены в разные углы пола.")

    # Observability separation:
    # - 4 core geometric parameters [Xg, Yg, pan_offset, tilt_off] are always observable from >= 5 points.
    # - Mechanics scales [k_pan, k_tilt] require >= 7 points (or explicit request) and conditioning verification.
    obs_notes: list[str] = []
    want_scales = (n_pts >= 7) if solve_scales is None else bool(solve_scales)
    if pan_lut is not None or tilt_lut is not None:
        want_scales = False
        obs_notes.append("Активна индивидуальная LUT: линейные коэффициенты k_pan/k_tilt зафиксированы на 1.0.")
    elif not want_scales:
        obs_notes.append("По 5 точкам калибруются геометрия (Xg, Yg) и нули (pan_offset, tilt_offset); масштаб k_pan=k_tilt=1.0 зафиксирован (для оценки масштаба используйте ≥9 точек).")

    if solve_height and n_pts < 9:
        solve_height = False
        obs_notes.append("Независимая оценка высоты Hg отключена (сильная корреляция с tilt_offset при <9 точках); использована заданная высота.")

    pan_lsb_deg = pan_range_deg / (255.0 if pan_bits == 8 else RAW_MAX)
    tilt_lsb_deg = tilt_range_deg / (255.0 if tilt_bits == 8 else RAW_MAX)
    base_ang_sigma_deg = max(0.12, 0.75 * max(pan_lsb_deg, tilt_lsb_deg))

    def eval_point(
        m: CalibrationMeasurement,
        xg: float,
        yg: float,
        hg: float,
        p_off: float,
        t_off: float,
        kp: float,
        kt: float,
        sp: int,
        st: int,
    ) -> tuple[float, float] | None:
        if pan_lut is not None:
            pr_deg = pan_lut.raw_to_deg(m.pan_raw)
            if pr_deg is None:
                return None
            p_deg = p_off + sp * pr_deg
        else:
            p_deg = p_off + sp * (m.pan_raw / RAW_MAX) * pan_range_deg * kp

        if tilt_lut is not None:
            tr_deg = tilt_lut.raw_to_deg(m.tilt_raw)
            if tr_deg is None:
                return None
            t_deg = t_off + st * tr_deg
        else:
            t_deg = t_off + st * (m.tilt_raw / RAW_MAX) * tilt_range_deg * kt

        p_rad = math.radians(p_deg)
        t_rad = math.radians(t_deg)
        ct = math.cos(t_rad)
        uz = math.sin(t_rad)
        if uz > -1e-4:
            return None
        dist = hg / -uz
        if dist > 400.0:
            return None
        return (xg + math.sin(p_rad) * ct * dist, yg + math.cos(p_rad) * ct * dist)

    def make_res_fn(sp: int, st: int, free_scales: bool, free_h: bool):
        def res_fn(vec: list[float]) -> list[float]:
            xg, yg, p_off, t_off = vec[0], vec[1], vec[2], vec[3]
            idx = 4
            kp = vec[idx] if free_scales else 1.0
            kt = vec[idx + 1] if free_scales else 1.0
            if free_scales:
                idx += 2
            hg = vec[idx] if free_h else known_height_m

            out_r: list[float] = []
            for m in measurements:
                # Expected floor uncertainty sigma_m at target geometry (prevents 2° far corner from dominating)
                r_dist = math.hypot(m.target_x - xg, m.target_y - yg)
                alpha = math.atan2(max(0.05, hg), max(0.2, r_dist))
                sin_a = max(0.02, math.sin(alpha))
                s_rad = math.radians(1.0) * hg / (sin_a * sin_a)
                s_tan = math.radians(1.0) * max(0.5, r_dist)
                # Isotropic conservative floor sigma in meters (clamped [0.03 .. 2.5] m)
                sigma_m = max(0.03, min(2.5, 0.7 * (s_rad + s_tan) * base_ang_sigma_deg)) / math.sqrt(max(0.1, m.confidence))

                pred = eval_point(m, xg, yg, hg, p_off, t_off, kp, kt, sp, st)
                if pred is None:
                    out_r.extend([400.0, 400.0])
                    continue
                rx = (pred[0] - m.target_x) / sigma_m
                ry = (pred[1] - m.target_y) / sigma_m
                out_r.append(_huber_scale(rx, delta=2.2))
                out_r.append(_huber_scale(ry, delta=2.2))

            if free_scales:
                out_r.append((kp - 1.0) / 0.08)
                out_r.append((kt - 1.0) / 0.08)
            if free_h:
                out_r.append((hg - known_height_m) / max(0.15, 0.2 * known_height_m))
            return out_r

        return res_fn

    # Multistart candidates over fixture floor location, yaw, tilt_off, and axis signs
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
            res4 = make_res_fn(sp, st, free_scales=False, free_h=False)
            for sx, sy in seed_xys:
                # Analytical seed for pan_offset & tilt_offset from measurement 0!
                dx0 = m_center.target_x - sx
                dy0 = m_center.target_y - sy
                p0_true = math.degrees(math.atan2(dx0, dy0))
                t0_true = math.degrees(math.atan2(-known_height_m, max(0.2, math.hypot(dx0, dy0))))
                for branch_seed in (0, 1):
                    pb = p0_true if branch_seed == 0 else (p0_true + 180.0)
                    tb = t0_true if branch_seed == 0 else (-180.0 - t0_true)
                    p_raw_deg = (
                        pan_lut.raw_to_deg(m_center.pan_raw)
                        if pan_lut is not None
                        else (m_center.pan_raw / RAW_MAX) * pan_range_deg
                    )
                    t_raw_deg = (
                        tilt_lut.raw_to_deg(m_center.tilt_raw)
                        if tilt_lut is not None
                        else (m_center.tilt_raw / RAW_MAX) * tilt_range_deg
                    )
                    if p_raw_deg is None or t_raw_deg is None:
                        continue
                    poff_seed = pb - sp * p_raw_deg
                    toff_seed = tb - st * t_raw_deg
                    if pan_lut is None:
                        poff_seed = ((poff_seed + 180.0) % 360.0) - 180.0
                    if tilt_lut is None:
                        toff_seed = ((toff_seed + 180.0) % 360.0) - 180.0
                    x_init = [sx, sy, poff_seed, toff_seed]
                    r_init = res4(x_init)
                    if sum(v * v for v in r_init) >= 2e5:
                        continue
                    sol, cost, jtj = _damped_lm_general(res4, x_init, lo4, hi4, eps4, max_iter=35)
                    if best_4 is None or cost < best_4[0]:
                        best_4 = (cost, sol, sp, st, jtj)

    if best_4 is None or best_4[0] >= 5e4:
        raise CalibrationError(
            "Не удалось найти физически допустимое положение прибора (луч выше горизонта или точки перепутаны местами)."
        )

    cost_final, sol4, sp_best, st_best, jtj_final = best_4
    xg, yg, p_off, t_off = sol4[0], sol4[1], sol4[2], sol4[3]
    kp, kt, hg = 1.0, 1.0, known_height_m

    # Stage 2: refine (k_pan, k_tilt) and optionally Hg ONLY if well-conditioned & observable
    if want_scales or solve_height:
        x_ext = [xg, yg, p_off, t_off]
        lo_ext, hi_ext, eps_ext = list(lo4), list(hi4), list(eps4)
        if want_scales:
            x_ext.extend([1.0, 1.0])
            lo_ext.extend([0.75, 0.75])
            hi_ext.extend([1.25, 1.25])
            eps_ext.extend([1e-4, 1e-4])
        if solve_height:
            x_ext.append(known_height_m)
            lo_ext.append(max(0.15, known_height_m * 0.4))
            hi_ext.append(known_height_m * 2.2)
            eps_ext.append(1e-3)

        res_ext = make_res_fn(sp_best, st_best, free_scales=want_scales, free_h=solve_height)
        sol_e, cost_e, jtj_e = _damped_lm_general(res_ext, x_ext, lo_ext, hi_ext, eps_ext, max_iter=40)
        cov_e = _invert_matrix_nxn(jtj_e)
        if cov_e is not None and all(cov_e[d][d] > 0.0 for d in range(len(sol_e))):
            scale_std_ok = True
            if want_scales and (math.sqrt(cov_e[4][4]) > 0.08 or math.sqrt(cov_e[5][5]) > 0.08):
                scale_std_ok = False
                obs_notes.append("Масштабы k_pan/k_tilt слабо наблюдаемы на данном наборе точек — оставлены k_pan=k_tilt=1.0.")
            if scale_std_ok:
                xg, yg, p_off, t_off = sol_e[0], sol_e[1], sol_e[2], sol_e[3]
                idx = 4
                if want_scales:
                    kp, kt = sol_e[4], sol_e[5]
                    idx = 6
                if solve_height:
                    hg = sol_e[idx]
                cost_final, jtj_final = cost_e, jtj_e

    # Compute parameter uncertainties & conditioning estimate from (J^T W J)^-1
    param_names = ["gun_x_m", "gun_y_m", "pan_offset_deg", "tilt_off_deg"]
    if len(jtj_final) >= 6:
        param_names.extend(["k_pan", "k_tilt"])
    if len(jtj_final) == 7:
        param_names.append("gun_h_m")

    cov = _invert_matrix_nxn(jtj_final)
    param_uncs: dict[str, float] = {}
    if cov is not None and all(cov[i][i] > 0.0 for i in range(len(jtj_final))):
        dof = max(1, 2 * n_pts - len(jtj_final))
        s2 = max(0.25, (2.0 * cost_final) / dof)
        for name, i in zip(param_names, range(len(jtj_final))):
            param_uncs[name] = math.sqrt(cov[i][i] * s2)
        diag_j = [max(1e-12, jtj_final[i][i]) for i in range(len(jtj_final))]
        diag_c = [max(1e-12, cov[i][i]) for i in range(len(jtj_final))]
        cond_num = math.sqrt(max(diag_j) * max(diag_c))
    else:
        cond_num = 1e6
        obs_notes.append("Матрица нормальных уравнений плохо обусловлена — геометрия точек близка к вырожденной.")

    if pan_lut is None:
        p_off = ((p_off + 180.0) % 360.0) - 180.0
    if tilt_lut is None:
        t_off = ((t_off + 180.0) % 360.0) - 180.0

    model = FloorCalibrationModel(
        schema_version=SCHEMA_VERSION,
        algo_version=ALGO_VERSION,
        calibrated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        anchor_mode="global",
        anchor_value=hg,
        is_relative=False,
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
        pan_lut=pan_lut,
        tilt_lut=tilt_lut,
        width_m=floor_width_m,
        length_m=floor_length_m,
        gun_x=xg,
        gun_y=yg,
        gun_h=hg,
        use_global_frame=True,
        condition_number=cond_num,
        param_uncertainties=param_uncs,
        observability_notes=obs_notes,
        raw_points=[[m.pan_raw, m.tilt_raw] for m in measurements],
    )

    # Populate detailed per-point diagnostics & resolution-aware status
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
        assert angs is not None
        graz, s_tilt, s_pan, q_cm = model.point_sensitivity(m.target_x, m.target_y)
        min_graz = min(min_graz, graz)
        ex_m = hit[0] - m.target_x
        ey_m = hit[1] - m.target_y
        err_cm = math.hypot(ex_m, ey_m) * 100.0
        errs_cm.append(err_cm)

        # Expected physical 1-sigma precision at this point given DMX resolution + 0.15° aiming tolerance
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


def compute_floor_error_map(
    model: FloorCalibrationModel,
    nx: int = 10,
    ny: int = 21,
    aim_uncertainty_deg: float = 0.1,
) -> list[dict[str, object]]:
    """Evaluate reachability, grazing sensitivity, DMX quantization step, and expected cm error across the 9x20m floor."""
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


# --- Free-rectangle solver (v2 anchor compatibility & unknown-size discovery) ---

def _point_to_line_dist(pt: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = math.hypot(dx, dy)
    return 1e3 if denom < 1e-9 else (dx * (pt[1] - a[1]) - dy * (pt[0] - a[0])) / denom


def _check_collinearity(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], p4: tuple[float, float]) -> str | None:
    triples = (
        (p1, p2, p3, "точки 1, 2 и 3 почти на одной линии, перенаведите угол 2"),
        (p2, p3, p4, "точки 2, 3 и 4 почти на одной линии, перенаведите угол 3"),
        (p3, p4, p1, "точки 3, 4 и 1 почти на одной линии, перенаведите угол 4"),
        (p4, p1, p2, "точки 4, 1 и 2 почти на одной линии, перенаведите угол 1"),
    )
    for a, b, c, msg in triples:
        abx, aby = b[0] - a[0], b[1] - a[1]
        bcx, bcy = c[0] - b[0], c[1] - b[1]
        la, lb = math.hypot(abx, aby), math.hypot(bcx, bcy)
        if la < 1e-4 or lb < 1e-4 or abs(abx * bcy - aby * bcx) / (la * lb) < 0.12:
            return msg
    return None


def calibrate_floor(
    raw_points: Sequence[Sequence[float]],
    anchor_mode: str = "height",
    anchor_value: float = 5.0,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    mount: str = "truss",
    first_corner_name: str = "Левый дальний",
    known_targets: Sequence[tuple[str, float, float]] | None = None,
    pan_bits: int = 16,
    tilt_bits: int = 16,
    pan_raw_min: float = 0.0,
    pan_raw_max: float = RAW_MAX,
    tilt_raw_min: float = 0.0,
    tilt_raw_max: float = RAW_MAX,
    pan_lut: AxisLUT | None = None,
    tilt_lut: AxisLUT | None = None,
    floor_width_m: float = FLOOR_WIDTH_M,
    floor_length_m: float = FLOOR_LENGTH_M,
    max_pan_speed_deg_s: float = 360.0,
    max_tilt_speed_deg_s: float = 270.0,
    hint_xy: tuple[float, float] | None = None,
) -> FloorCalibrationModel:
    """
    Calibrate a fixture either against known global floor coordinates (when anchor_mode=='global' or known_targets is given)
    or via free-rectangle self-consistency (height / side_w / side_l / none).
    """
    if anchor_mode == "global" or known_targets is not None:
        ctrl_pts = build_global_control_points(floor_width_m, floor_length_m)
        targets = (
            list(known_targets)
            if known_targets is not None
            else [(pid, gx, gy) for pid, _lbl, gx, gy in ctrl_pts[: len(raw_points)]]
        )
        if len(targets) != len(raw_points):
            raise CalibrationError("Количество измерений не совпадает с количеством контрольных точек пола.")
        meas = [
            CalibrationMeasurement(point_id=pid, target_x=tx, target_y=ty, pan_raw=float(r[0]), tilt_raw=float(r[1]))
            for (pid, tx, ty), r in zip(targets, raw_points)
        ]
        return calibrate_fixture_global(
            meas,
            known_height_m=anchor_value if anchor_value > 0 else (0.7 if mount == "floor" else 5.0),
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
            pan_lut=pan_lut,
            tilt_lut=tilt_lut,
            max_pan_speed_deg_s=max_pan_speed_deg_s,
            max_tilt_speed_deg_s=max_tilt_speed_deg_s,
            hint_xy=hint_xy,
        )

    # Free-rectangle discovery mode (5 or 9 points)
    if len(raw_points) not in (5, 9):
        raise CalibrationError(f"Нужно ровно 5 точек (центр + 4 угла) или 9 (с серединами), получено: {len(raw_points)}.")
    for idx, pt in enumerate(raw_points):
        if len(pt) != 2 or not (0.0 <= pt[0] <= RAW_MAX and 0.0 <= pt[1] <= RAW_MAX):
            raise CalibrationError(f"Точка {POINT_NAMES_RU[idx]} вне диапазона 0..65535.")

    is_relative = anchor_mode == "none" or anchor_value <= 0.0
    solve_h = float(anchor_value) if (anchor_mode == "height" and anchor_value > 0.0) else 1.0
    n_ext = max(0, len(raw_points) - 5)

    def rect_res(sp: int, st: int):
        def fn(vec: list[float]) -> list[float]:
            off, kp, kt = vec[0], vec[1], vec[2]
            pts = [to_floor(r, solve_h, kp, kt, off, pan_range_deg, tilt_range_deg, sp, st) for r in raw_points]
            if any(p is None for p in pts):
                return [1e3] * (7 + n_ext)
            c, p1, p2, p3, p4 = pts[0], pts[1], pts[2], pts[3], pts[4]  # type: ignore[misc]
            assert c and p1 and p2 and p3 and p4
            ax, ay = p1[0] - p2[0], p1[1] - p2[1]
            bx, by = p3[0] - p2[0], p3[1] - p2[1]
            na, nb = math.hypot(ax, ay), math.hypot(bx, by)
            if na < 1e-6 or nb < 1e-6:
                return [1e3] * (7 + n_ext)
            res = [
                p1[0] + p3[0] - p2[0] - p4[0],
                p1[1] + p3[1] - p2[1] - p4[1],
                c[0] - 0.5 * (p1[0] + p3[0]),
                c[1] - 0.5 * (p1[1] + p3[1]),
                ((ax * bx + ay * by) / (na * nb)) * solve_h,
                0.3 * (kp - 1.0) * solve_h,
                0.3 * (kt - 1.0) * solve_h,
            ]
            if n_ext > 0:
                edges = ((p1, p2), (p2, p3), (p3, p4), (p4, p1))
                for i in range(min(4, n_ext)):
                    mp = pts[5 + i]
                    assert mp is not None
                    res.append(_point_to_line_dist(mp, edges[i][0], edges[i][1]))
            return res
        return fn

    best_tuple: tuple[float, list[float], int, int] | None = None
    for sp in (1, -1):
        for st in (1, -1):
            fn = rect_res(sp, st)
            for off0 in range(-180, 181, 15):
                if any(to_floor(r, solve_h, 1.0, 1.0, float(off0), pan_range_deg, tilt_range_deg, sp, st) is None for r in raw_points):
                    continue
                sol, cost, _ = _damped_lm_general(fn, [float(off0), 1.0, 1.0], [-270.0, 0.65, 0.65], [270.0, 1.35, 1.35], [1e-3, 1e-5, 1e-5], max_iter=35)
                if best_tuple is None or cost < best_tuple[0]:
                    best_tuple = (cost, sol, sp, st)

    if best_tuple is None or best_tuple[0] >= 1e5:
        raise CalibrationError("Луч не достигает пола (u_z ≥ 0) ни при одном положении осей — проверьте наведение точек.")

    _cost, (tilt_off, kp, kt), sign_pan, sign_tilt = best_tuple
    pts = [to_floor(r, solve_h, kp, kt, tilt_off, pan_range_deg, tilt_range_deg, sign_pan, sign_tilt) for r in raw_points]
    if any(p is None for p in pts):
        raise CalibrationError("Один из лучей направлен выше горизонта (u_z ≥ 0) — перенаведите проблемную точку.")
    c, p1, p2, p3, p4 = pts[0], pts[1], pts[2], pts[3], pts[4]  # type: ignore[misc]
    assert c and p1 and p2 and p3 and p4

    col_err = _check_collinearity(p1, p2, p3, p4)
    if col_err is not None:
        raise CalibrationError(f"Вырожденная геометрия: {col_err}.")

    w_raw = 0.5 * (math.hypot(p2[0] - p1[0], p2[1] - p1[1]) + math.hypot(p3[0] - p4[0], p3[1] - p4[1]))
    l_raw = 0.5 * (math.hypot(p3[0] - p2[0], p3[1] - p2[1]) + math.hypot(p4[0] - p1[0], p4[1] - p1[1]))
    scale = (float(anchor_value) / w_raw) if (anchor_mode == "side_w" and anchor_value > 0) else (float(anchor_value) / l_raw) if (anchor_mode == "side_l" and anchor_value > 0) else 1.0

    h = solve_h * scale
    pts_scaled = [(p[0] * scale, p[1] * scale) for p in pts if p is not None]
    c, p1, p2, p3, p4 = pts_scaled[0], pts_scaled[1], pts_scaled[2], pts_scaled[3], pts_scaled[4]
    width_m, length_m = w_raw * scale, l_raw * scale

    vx, vy = p2[0] - p1[0], p2[1] - p1[1]
    vlen = math.hypot(vx, vy)
    ex = (vx / vlen, vy / vlen)
    ey_ccw = (-ex[1], ex[0])
    ey = ey_ccw if ((p3[0] - p2[0]) * ey_ccw[0] + (p3[1] - p2[1]) * ey_ccw[1] >= 0.0) else (ex[1], -ex[0])
    gun_x = -(c[0] * ex[0] + c[1] * ex[1])
    gun_y = -(c[0] * ey[0] + c[1] * ey[1])

    ideal_floor = [(0.0, 0.0), (-0.5 * width_m, -0.5 * length_m), (0.5 * width_m, -0.5 * length_m), (0.5 * width_m, 0.5 * length_m), (-0.5 * width_m, 0.5 * length_m)]
    if len(pts_scaled) == 9:
        ideal_floor.extend([(0.0, -0.5 * length_m), (0.5 * width_m, 0.0), (0.0, 0.5 * length_m), (-0.5 * width_m, 0.0)])

    point_errors_cm = [
        math.hypot((pg[0] - c[0]) * ex[0] + (pg[1] - c[1]) * ex[1] - ix, (pg[0] - c[0]) * ey[0] + (pg[1] - c[1]) * ey[1] - iy) * 100.0
        for pg, (ix, iy) in zip(pts_scaled, ideal_floor)
    ]
    rect_error_cm = max(point_errors_cm[1:5])
    center_error_cm = math.hypot(c[0] - 0.5 * (p1[0] + p3[0]), c[1] - 0.5 * (p1[1] + p3[1])) * 100.0
    rms_cm = math.sqrt(sum(e * e for e in point_errors_cm) / len(point_errors_cm))
    worst_idx = max(range(len(point_errors_cm)), key=lambda i: point_errors_cm[i])
    min_grazing = min(math.degrees(math.atan2(h, max(1e-6, math.hypot(pg[0], pg[1])))) for pg in pts_scaled)

    warnings: list[str] = []
    if is_relative:
        warnings.append("Якорь не задан: размеры относительные (h = 1), не в метрах.")
    if min_grazing < 15.0:
        warnings.append(f"Слишком пологий луч ({min_grazing:.1f}° к полу) — ошибка 0.2° наведения даёт десятки см на полу.")
    if rect_error_cm > 10.0 or rms_cm > 5.0:
        warnings.append(f"Перекалибруй: непрямоугольность {rect_error_cm:.1f} см, RMS {rms_cm:.1f} см — проверь точку «{POINT_NAMES_RU[worst_idx]}».")

    return FloorCalibrationModel(
        schema_version=2,
        calibrated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        anchor_mode=anchor_mode,
        anchor_value=float(anchor_value) if anchor_value > 0.0 else 1.0,
        is_relative=is_relative,
        first_corner_name=first_corner_name,
        pan_range_deg=pan_range_deg,
        tilt_range_deg=tilt_range_deg,
        tilt_off_deg=tilt_off,
        k_pan=kp,
        k_tilt=kt,
        sign_pan=sign_pan,
        sign_tilt=sign_tilt,
        mount=mount,
        pan_bits=pan_bits,
        tilt_bits=tilt_bits,
        pan_raw_min=pan_raw_min,
        pan_raw_max=pan_raw_max,
        tilt_raw_min=tilt_raw_min,
        tilt_raw_max=tilt_raw_max,
        width_m=width_m,
        length_m=length_m,
        gun_h=h,
        gun_x=gun_x,
        gun_y=gun_y,
        use_global_frame=False,
        center_gun_xy=c,
        axis_x_gun=ex,
        axis_y_gun=ey,
        status="GOOD" if (rect_error_cm <= 10.0 and rms_cm <= 5.0) else "DEGRADED",
        rms_cm=rms_cm,
        mae_cm=sum(point_errors_cm) / len(point_errors_cm),
        max_error_cm=max(point_errors_cm),
        rect_error_cm=rect_error_cm,
        center_error_cm=center_error_cm,
        point_errors_cm=point_errors_cm,
        worst_point_idx=worst_idx,
        min_grazing_deg=min_grazing,
        warnings=warnings,
        raw_points=[[float(r[0]), float(r[1])] for r in raw_points],
    )


# --- Phase E: Adaptive Floor-Space Discretization & Velocity/Accel-Aware DP Planner ---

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
    """
    Adaptive floor-space polyline subdivision: refines both by metric floor step (<= max_step_m)
    and by angular velocity / sensitivity near the fixture (<= max_angle_step_deg).
    """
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
    """
    Subdivide trajectory strictly in floor coordinates and solve globally optimal IK branches via DP
    accounting for Pan/Tilt travel, speed, acceleration, mechanical limits, and physics-based blanking.
    """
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
    dt = max(0.01, float(total_duration_s) / max(1, n - 1))
    max_dp_step = model.max_pan_speed_deg_s * dt
    max_dt_step = model.max_tilt_speed_deg_s * dt
    max_dv_pan = model.max_pan_accel_deg_s2 * dt * dt
    max_dv_tilt = model.max_tilt_accel_deg_s2 * dt * dt

    def solve_dp_from(init_costs: list[float]) -> tuple[list[float], list[list[int]]]:
        costs_tbl: list[list[float]] = [init_costs]
        prev_tbl: list[list[int]] = [[-1] * len(cand_lists[0])]
        vel_tbl: list[list[tuple[float, float]]] = [[(0.0, 0.0)] * len(cand_lists[0])]

        for i in range(1, n):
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

                    # Penalize exceeding mechanical velocity & acceleration limits strongly so DP avoids whips
                    v_excess = max(0.0, adp - max_dp_step) * 35.0 + max(0.0, adt - max_dt_step) * 35.0
                    vp_pre, vt_pre = prev_vels[k]
                    acc_p = abs(dp_signed - vp_pre)
                    acc_t = abs(dt_signed - vt_pre)
                    a_pen = 0.4 * (acc_p + acc_t) + max(0.0, acc_p - max_dv_pan) * 15.0 + max(0.0, acc_t - max_dv_tilt) * 15.0

                    tot = prev_costs[k] + pan_weight * adp + tilt_weight * adt + b_pen + v_excess + a_pen + lim_pen
                    if tot < best_c:
                        best_c = tot
                        best_k = k
                        best_v = (dp_signed, dt_signed)

                cur_costs.append(best_c)
                cur_prev.append(best_k)
                cur_vels.append(best_v)

            costs_tbl.append(cur_costs)
            prev_tbl.append(cur_prev)
            vel_tbl.append(cur_vels)
        return costs_tbl[-1], prev_tbl

    if start_pan_raw is not None and start_tilt_raw is not None:
        s_angs = model.raw_to_angles_deg(start_pan_raw, start_tilt_raw)
        if s_angs is not None:
            base_c0 = [pan_weight * abs(c.pan_deg - s_angs[0]) + tilt_weight * abs(c.tilt_deg - s_angs[1]) for c in cand_lists[0]]
        else:
            base_c0 = [0.0 for _ in cand_lists[0]]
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
        # True cyclic DP: evaluate starting at each candidate s0 and add seam closure penalty back to s0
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
            speed_exceeded = (adp > max_dp_step * 1.25 and adp > 8.0) or (adt > max_dt_step * 1.25 and adt > 8.0)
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
    """Append diagnostic residuals, conditioning, and status to calibration.log."""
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
