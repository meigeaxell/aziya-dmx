from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from models.fixture import U16_MAX

CORNER_KEYS = ("p00", "p10", "p01", "p11")


def _clamp_u16(val: float) -> int:
    iv = round(val)
    return 0 if iv < 0 else U16_MAX if iv > U16_MAX else iv


@dataclass
class CalibrationCorners:
    p00: tuple[int, int] = (0, 0)
    p10: tuple[int, int] = (U16_MAX, 0)
    p01: tuple[int, int] = (0, U16_MAX)
    p11: tuple[int, int] = (U16_MAX, U16_MAX)
    mode: str = "homography"

    def to_dict(self) -> dict[str, object]:
        return {
            "p00": list(self.p00),
            "p10": list(self.p10),
            "p01": list(self.p01),
            "p11": list(self.p11),
            "mode": self.mode,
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

        return cls(
            p00=pair("p00", (0, 0)),
            p10=pair("p10", (U16_MAX, 0)),
            p01=pair("p01", (0, U16_MAX)),
            p11=pair("p11", (U16_MAX, U16_MAX)),
            mode=str(raw.get("mode", "homography")),
        )

    def map_uv(self, u: float, v: float) -> tuple[int, int]:
        cu = 0.0 if u < 0.0 else 1.0 if u > 1.0 else float(u)
        cv = 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)
        if self.mode == "homography":
            res = homography_uv_to_dmx(cu, cv, self.p00, self.p10, self.p01, self.p11)
            if res is not None:
                return res
        return bilinear_uv_to_dmx(cu, cv, self.p00, self.p10, self.p01, self.p11)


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
) -> np.ndarray | None:
    src = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0))
    dst = (p00, p10, p01, p11)
    a = np.zeros((8, 8), dtype=np.float64)
    b = np.zeros(8, dtype=np.float64)
    for i, ((u, v), (x, y)) in enumerate(zip(src, dst)):
        r0 = i * 2
        r1 = r0 + 1
        a[r0] = [u, v, 1.0, 0.0, 0.0, 0.0, -u * x, -v * x]
        b[r0] = x
        a[r1] = [0.0, 0.0, 0.0, u, v, 1.0, -u * y, -v * y]
        b[r1] = y
    try:
        h8 = np.linalg.solve(a, b)
    except np.linalg.LinAlgError:
        return None
    h = np.append(h8, 1.0).reshape((3, 3))
    return h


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
    vec = h @ np.array([u, v, 1.0], dtype=np.float64)
    if abs(vec[2]) < 1e-9:
        return None
    return (_clamp_u16(vec[0] / vec[2]), _clamp_u16(vec[1] / vec[2]))
