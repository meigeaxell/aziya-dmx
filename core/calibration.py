from __future__ import annotations

import math
from dataclasses import dataclass

from models.fixture import U16_CENTER, U16_MAX

CORNER_KEYS = ("p00", "p10", "p01", "p11")


def _clamp_u16(val: float) -> int:
    iv = round(val)
    return 0 if iv < 0 else U16_MAX if iv > U16_MAX else iv


def _solve_linear_8x8(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting (zero external C/AVX dependencies)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-12:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        piv_val = m[col][col]
        for r in range(col + 1, n):
            factor = m[r][col] / piv_val
            if factor != 0.0:
                for c in range(col, n + 1):
                    m[r][c] -= factor * m[col][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))
        x[i] = s / m[i][i]
    return x


@dataclass
class CalibrationCorners:
    p00: tuple[int, int] = (0, 0)
    p10: tuple[int, int] = (U16_MAX, 0)
    p01: tuple[int, int] = (0, U16_MAX)
    p11: tuple[int, int] = (U16_MAX, U16_MAX)
    pc: tuple[int, int] = (U16_CENTER, U16_CENTER)
    calibrated_points: tuple[str, ...] = ()
    mode: str = "3d"  # "3d" (5-point or 1-point center) | legacy "bilinear" | "homography"
    # 3D physical aiming parameters (used when only center is calibrated)
    z_m: float = 5.0
    yaw_offset_deg: float = 0.0
    tilt_offset_deg: float = 0.0
    ref_az_deg: float = 0.0
    ref_el_deg: float = 45.0
    pan_range_deg: float = 540.0
    tilt_range_deg: float = 270.0
    invert_pan_3d: bool = False
    invert_tilt_3d: bool = False

    def has_5pt(self) -> bool:
        pts = set(self.calibrated_points)
        return {"pc", "p00", "p10", "p01", "p11"}.issubset(pts)

    def is_default(self) -> bool:
        return (
            not self.calibrated_points
            and self.p00 == (0, 0)
            and self.p10 == (U16_MAX, 0)
            and self.p01 == (0, U16_MAX)
            and self.p11 == (U16_MAX, U16_MAX)
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "p00": list(self.p00),
            "p10": list(self.p10),
            "p01": list(self.p01),
            "p11": list(self.p11),
            "pc": list(self.pc),
            "calibrated_points": list(self.calibrated_points),
            "mode": self.mode,
            "z_m": round(self.z_m, 2),
            "yaw_offset_deg": round(self.yaw_offset_deg, 2),
            "tilt_offset_deg": round(self.tilt_offset_deg, 2),
            "ref_az_deg": round(self.ref_az_deg, 2),
            "ref_el_deg": round(self.ref_el_deg, 2),
            "pan_range_deg": round(self.pan_range_deg, 1),
            "tilt_range_deg": round(self.tilt_range_deg, 1),
            "invert_pan_3d": self.invert_pan_3d,
            "invert_tilt_3d": self.invert_tilt_3d,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object] | None) -> CalibrationCorners:
        if not raw:
            return cls()

        def pair(key: str, default: tuple[int, int]) -> tuple[int, int]:
            val = raw.get(key)
            if isinstance(val, (list, tuple)) and len(val) == 2:
                return (_clamp_u16(float(val[0])), _clamp_u16(float(val[1])))
            return default

        raw_pts = raw.get("calibrated_points") or []
        return cls(
            p00=pair("p00", (0, 0)),
            p10=pair("p10", (U16_MAX, 0)),
            p01=pair("p01", (0, U16_MAX)),
            p11=pair("p11", (U16_MAX, U16_MAX)),
            pc=pair("pc", (U16_CENTER, U16_CENTER)),
            calibrated_points=tuple(str(x) for x in raw_pts),  # type: ignore[union-attr]
            mode=str(raw.get("mode", "3d")),
            z_m=max(0.2, float(raw.get("z_m", 5.0))),  # type: ignore[arg-type]
            yaw_offset_deg=float(raw.get("yaw_offset_deg", 0.0)),  # type: ignore[arg-type]
            tilt_offset_deg=float(raw.get("tilt_offset_deg", 0.0)),  # type: ignore[arg-type]
            ref_az_deg=float(raw.get("ref_az_deg", 0.0)),  # type: ignore[arg-type]
            ref_el_deg=float(raw.get("ref_el_deg", 45.0)),  # type: ignore[arg-type]
            pan_range_deg=max(90.0, float(raw.get("pan_range_deg", 540.0))),  # type: ignore[arg-type]
            tilt_range_deg=max(60.0, float(raw.get("tilt_range_deg", 270.0))),  # type: ignore[arg-type]
            invert_pan_3d=bool(raw.get("invert_pan_3d", False)),
            invert_tilt_3d=bool(raw.get("invert_tilt_3d", False)),
        )

    def mark_point_calibrated(self, key: str, pan_u16: int, tilt_u16: int) -> None:
        setattr(self, key, (_clamp_u16(pan_u16), _clamp_u16(tilt_u16)))
        pts = set(self.calibrated_points)
        pts.add(key)
        self.calibrated_points = tuple(sorted(pts))
        self.mode = "3d"

    def map_5pt(self, u: float, v: float) -> tuple[int, int]:
        """4-quadrant piecewise bilinear anchored at center pc and 4 boundary corners."""
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        p00, p10, p01, p11, pc = self.p00, self.p10, self.p01, self.p11, self.pc
        mid_top = ((p00[0] + p10[0]) // 2, (p00[1] + p10[1]) // 2)
        mid_bot = ((p01[0] + p11[0]) // 2, (p01[1] + p11[1]) // 2)
        mid_left = ((p00[0] + p01[0]) // 2, (p00[1] + p01[1]) // 2)
        mid_right = ((p10[0] + p11[0]) // 2, (p10[1] + p11[1]) // 2)

        if cu <= 0.5 and cv <= 0.5:
            return bilinear_uv_to_dmx(cu * 2.0, cv * 2.0, p00, mid_top, mid_left, pc)
        if cu > 0.5 and cv <= 0.5:
            return bilinear_uv_to_dmx((cu - 0.5) * 2.0, cv * 2.0, mid_top, p10, pc, mid_right)
        if cu <= 0.5 and cv > 0.5:
            return bilinear_uv_to_dmx(cu * 2.0, (cv - 0.5) * 2.0, mid_left, pc, p01, mid_bot)
        return bilinear_uv_to_dmx((cu - 0.5) * 2.0, (cv - 0.5) * 2.0, pc, mid_right, mid_bot, p11)

    def map_uv(self, u: float, v: float) -> tuple[int, int]:
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        if self.mode == "homography":
            res = homography_uv_to_dmx(cu, cv, self.p00, self.p10, self.p01, self.p11)
            if res is not None:
                return res
        return bilinear_uv_to_dmx(cu, cv, self.p00, self.p10, self.p01, self.p11)

    def calibrate_3d_point(
        self,
        fx_m: float,
        fy_m: float,
        tx_m: float,
        ty_m: float,
        mount: str,
        measured_pan_u16: int,
        measured_tilt_u16: int,
    ) -> None:
        """Anchor 3D kinematics directly to the dancefloor center reference point."""
        az_deg, el_deg = floor_target_angles(fx_m, fy_m, self.z_m, tx_m, ty_m, mount)
        self.ref_az_deg = az_deg
        self.ref_el_deg = el_deg
        self.yaw_offset_deg = ((measured_pan_u16 - U16_CENTER) / U16_MAX) * self.pan_range_deg
        self.tilt_offset_deg = ((measured_tilt_u16 - U16_CENTER) / U16_MAX) * self.tilt_range_deg
        self.mark_point_calibrated("pc", measured_pan_u16, measured_tilt_u16)

    def map_3d(
        self,
        fx_m: float,
        fy_m: float,
        tx_m: float,
        ty_m: float,
        mount: str,
        prev_pan_u16: int = U16_CENTER,
        prev_tilt_u16: int = U16_CENTER,
    ) -> tuple[int, int]:
        return aim_3d_shortest_path(
            fx_m=fx_m,
            fy_m=fy_m,
            fz_m=self.z_m,
            tx_m=tx_m,
            ty_m=ty_m,
            mount=mount,
            yaw_offset_deg=self.yaw_offset_deg,
            tilt_offset_deg=self.tilt_offset_deg,
            ref_az_deg=self.ref_az_deg,
            ref_el_deg=self.ref_el_deg,
            pan_range_deg=self.pan_range_deg,
            tilt_range_deg=self.tilt_range_deg,
            invert_pan_3d=self.invert_pan_3d,
            invert_tilt_3d=self.invert_tilt_3d,
            prev_pan_u16=prev_pan_u16,
            prev_tilt_u16=prev_tilt_u16,
        )


def bilinear_uv_to_dmx(
    u: float,
    v: float,
    p00: tuple[int, int],
    p10: tuple[int, int],
    p01: tuple[int, int],
    p11: tuple[int, int],
) -> tuple[int, int]:
    w00 = (1.0 - u) * (1.0 - v)
    w10 = u * (1.0 - v)
    w01 = (1.0 - u) * v
    w11 = u * v
    pan = w00 * p00[0] + w10 * p10[0] + w01 * p01[0] + w11 * p11[0]
    tilt = w00 * p00[1] + w10 * p10[1] + w01 * p01[1] + w11 * p11[1]
    return (_clamp_u16(pan), _clamp_u16(tilt))


def compute_homography_matrix(
    p00: tuple[int, int],
    p10: tuple[int, int],
    p01: tuple[int, int],
    p11: tuple[int, int],
) -> list[list[float]] | None:
    src = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0))
    dst = (p00, p10, p01, p11)
    a: list[list[float]] = []
    b: list[float] = []
    for (u, v), (x, y) in zip(src, dst):
        a.append([u, v, 1.0, 0.0, 0.0, 0.0, -u * x, -v * x])
        b.append(float(x))
        a.append([0.0, 0.0, 0.0, u, v, 1.0, -u * y, -v * y])
        b.append(float(y))
    h8 = _solve_linear_8x8(a, b)
    if h8 is None:
        return None
    return [
        [h8[0], h8[1], h8[2]],
        [h8[3], h8[4], h8[5]],
        [h8[6], h8[7], 1.0],
    ]


def homography_uv_to_dmx(
    u: float,
    v: float,
    p00: tuple[int, int],
    p10: tuple[int, int],
    p01: tuple[int, int],
    p11: tuple[int, int],
) -> tuple[int, int] | None:
    h = compute_homography_matrix(p00, p10, p01, p11)
    if h is None:
        return None
    # Guard against projective singularity inside [0, 1]^2 (common on spherical pan/tilt heads)
    corner_dens = [h[2][0] * cu + h[2][1] * cv + h[2][2] for cu, cv in ((0, 0), (1, 0), (0, 1), (1, 1))]
    if min(corner_dens) <= 0.05:
        return None
    den = h[2][0] * u + h[2][1] * v + h[2][2]
    if den <= 0.05:
        return None
    pan = (h[0][0] * u + h[0][1] * v + h[0][2]) / den
    tilt = (h[1][0] * u + h[1][1] * v + h[1][2]) / den
    return (_clamp_u16(pan), _clamp_u16(tilt))


def floor_target_angles(
    fx_m: float,
    fy_m: float,
    fz_m: float,
    tx_m: float,
    ty_m: float,
    mount: str = "truss",
) -> tuple[float, float]:
    """Return physical (azimuth_deg, elevation_from_vertical_deg) from fixture to floor target."""
    dx = tx_m - fx_m
    dy = ty_m - fy_m
    horiz = math.hypot(dx, dy)
    dz = max(0.1, float(fz_m))
    az_deg = math.degrees(math.atan2(dy, dx))
    if mount == "floor":
        # Upright head: 0° = straight up, 90° = horizontal, >90° = slightly down to dancefloor
        el_deg = 90.0 + math.degrees(math.atan2(dz, max(0.05, horiz)))
    else:
        # Hanging truss head: 0° = straight down, 90° = horizontal
        el_deg = math.degrees(math.atan2(horiz, dz))
    return az_deg, el_deg


def aim_3d_shortest_path(
    fx_m: float,
    fy_m: float,
    fz_m: float,
    tx_m: float,
    ty_m: float,
    mount: str = "truss",
    yaw_offset_deg: float = 0.0,
    tilt_offset_deg: float = 0.0,
    ref_az_deg: float = 0.0,
    ref_el_deg: float = 45.0,
    pan_range_deg: float = 540.0,
    tilt_range_deg: float = 270.0,
    invert_pan_3d: bool = False,
    invert_tilt_3d: bool = False,
    prev_pan_u16: int = U16_CENTER,
    prev_tilt_u16: int = U16_CENTER,
) -> tuple[int, int]:
    """Single-branch continuous 3D aiming anchored to the calibrated center (zero 180°/360° flips)."""
    az_deg, el_deg = floor_target_angles(fx_m, fy_m, fz_m, tx_m, ty_m, mount)
    d_az = ((az_deg - ref_az_deg + 180.0) % 360.0) - 180.0
    pan_sign = -1.0 if mount == "truss" else 1.0
    if invert_pan_3d:
        pan_sign = -pan_sign
    pan_deg = yaw_offset_deg + pan_sign * d_az

    tilt_sign = -1.0 if tilt_offset_deg < 0.0 else 1.0
    if invert_tilt_3d:
        tilt_sign = -tilt_sign
    tilt_deg = tilt_offset_deg + tilt_sign * (el_deg - ref_el_deg)

    half_pan = pan_range_deg * 0.5
    half_tilt = tilt_range_deg * 0.5
    pan_deg = max(-half_pan, min(half_pan, pan_deg))
    tilt_deg = max(-half_tilt, min(half_tilt, tilt_deg))

    return (
        _clamp_u16(U16_CENTER + (pan_deg / pan_range_deg) * U16_MAX),
        _clamp_u16(U16_CENTER + (tilt_deg / tilt_range_deg) * U16_MAX),
    )
