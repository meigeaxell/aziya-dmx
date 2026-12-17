from __future__ import annotations

import math

PointUV = tuple[float, float]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def fan_offsets(count: int, fan: float) -> list[float]:
    if count <= 1 or abs(fan) < 1e-6:
        return [0.0] * max(0, count)
    half = count - 1
    return [((i / half) - 0.5) * fan for i in range(count)]


def _prepare_polyline(points: list[PointUV], closed: bool) -> tuple[list[tuple[float, PointUV, PointUV]], float, PointUV]:
    pts = list(points)
    if closed and len(pts) >= 2 and pts[0] != pts[-1]:
        pts.append(pts[0])
    segs: list[tuple[float, PointUV, PointUV]] = []
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        dist = math.hypot(b[0] - a[0], b[1] - a[1])
        if dist > 1e-9:
            segs.append((dist, a, b))
            total += dist
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    return segs, total, (cx, cy)


def _sample_prepared(
    points: list[PointUV],
    segs: list[tuple[float, PointUV, PointUV]],
    total: float,
    center: PointUV,
    t: float,
    closed: bool,
    size: float,
) -> PointUV:
    if closed:
        phase = t % 1.0
    else:
        cycle = t % 2.0
        phase = cycle if cycle <= 1.0 else 2.0 - cycle

    if total <= 1e-9 or not segs:
        u, v = points[0]
    else:
        target_d = phase * total
        acc = 0.0
        u, v = segs[-1][2]
        for dist, a, b in segs:
            if acc + dist >= target_d:
                ratio = (target_d - acc) / dist
                u = a[0] + (b[0] - a[0]) * ratio
                v = a[1] + (b[1] - a[1]) * ratio
                break
            acc += dist

    if abs(size - 1.0) > 1e-6:
        u = center[0] + (u - center[0]) * size
        v = center[1] + (v - center[1]) * size
    return (_clamp01(u), _clamp01(v))


def sample_polyline(
    points: list[PointUV],
    t: float,
    closed: bool = True,
    size: float = 1.0,
) -> PointUV:
    if not points:
        return (0.5, 0.5)
    if len(points) == 1:
        return (_clamp01(points[0][0]), _clamp01(points[0][1]))
    segs, total, center = _prepare_polyline(points, closed)
    return _sample_prepared(points, segs, total, center, t, closed=closed, size=size)


def evaluate_path_targets(
    points: list[PointUV],
    count: int,
    elapsed_s: float,
    bpm: float = 30.0,
    closed: bool = True,
    size: float = 1.0,
    phase_spread: float = 0.25,
    fan: float = 0.0,
) -> list[PointUV]:
    if count <= 0:
        return []
    if not points:
        return [(0.5, 0.5)] * count
    if len(points) == 1:
        pt = (_clamp01(points[0][0]), _clamp01(points[0][1]))
        return [pt] * count
    segs, total, center = _prepare_polyline(points, closed)
    cycles_per_sec = max(0.01, bpm / 60.0 / 4.0)
    f_offs = fan_offsets(count, fan)
    out: list[PointUV] = []
    for idx in range(count):
        phase = elapsed_s * cycles_per_sec - (idx * phase_spread / max(1, count))
        u, v = _sample_prepared(points, segs, total, center, phase, closed=closed, size=size)
        out.append((_clamp01(u + f_offs[idx]), v))
    return out
