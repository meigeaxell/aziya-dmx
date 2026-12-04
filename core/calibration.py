from __future__ import annotations

from dataclasses import dataclass

from models.fixture import U16_MAX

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
    den = h[2][0] * u + h[2][1] * v + h[2][2]
    if abs(den) < 1e-9:
        return None
    pan = (h[0][0] * u + h[0][1] * v + h[0][2]) / den
    tilt = (h[1][0] * u + h[1][1] * v + h[1][2]) / den
    return (_clamp_u16(pan), _clamp_u16(tilt))
