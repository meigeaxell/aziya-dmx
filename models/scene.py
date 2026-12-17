from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from core.floor_calibration import TrajectorySample, plan_floor_trajectory
from core.path_player import PointUV, evaluate_path_targets
from models.fixture import U16_MAX, Fixture
from models.venue import FixturePlacement, VenueConfig, atomic_write_text


def _clamp01(val: float) -> float:
    return 0.0 if val < 0.0 else 1.0 if val > 1.0 else val


def _preview_uv_from_raw(
    pl: FixturePlacement,
    pan_raw: float,
    tilt_raw: float,
    ru: float,
    rv: float,
) -> tuple[float, float]:
    """Проецирует сырые DMX-углы в (u, v) канваса только для визуализации (не влияет на DMX)."""
    cal = pl.floor_cal
    if cal is not None:
        xy = cal.project_raw_to_floor(pan_raw, tilt_raw)
        if xy is None:
            ray = cal.forward_ray(pan_raw, tilt_raw)
            if ray is not None:
                xy = (cal.gun_x + ray[0] * 8.0, cal.gun_y + ray[1] * 8.0)
        if xy is not None:
            return (_clamp01(xy[0] / max(1.0, cal.width_m)), _clamp01(xy[1] / max(1.0, cal.length_m)))
    return (_clamp01(ru), _clamp01(rv))


def apply_trajectory_or_ik(
    pl: FixturePlacement,
    fx: Fixture,
    u: float,
    v: float,
    venue: VenueConfig,
    now_t: float,
    z_m: float = 0.0,
    dp_plan: list[TrajectorySample] | None = None,
    dp_frac: float = 0.0,
) -> None:
    """Единое применение DP-траектории или точечного 3D IK с физическим гашением на перебросах."""
    pl.target_u = u
    pl.target_v = v
    pl.target_z = z_m
    if dp_plan and pl.floor_cal is not None and abs(z_m) < 1e-6:
        smp = dp_plan[min(len(dp_plan) - 1, int((dp_frac % 1.0) * len(dp_plan)))]
        if smp.blank:
            fx.hold_blanking(max(0.05, smp.blank_hold_s), now=now_t)
        else:
            fx.blanked = False
        fx.set_aim_u16(smp.pan_raw, smp.tilt_raw)
        return

    sol, _reason, hold_s = pl.aim_uv_ik(
        u, v, venue.front_edge, venue.width_m, venue.depth_m, fx.current_pan, fx.current_tilt, z_m=z_m
    )
    if sol is None:
        fx.blanked = True
    else:
        if hold_s > 0.0:
            fx.hold_blanking(hold_s, now=now_t)
        else:
            fx.blanked = False
        fx.set_aim_u16(sol[0], sol[1])


def build_dp_plans_for_points(
    targets: list[FixturePlacement],
    fixtures_map: dict[str, Fixture],
    points: list[PointUV],
    closed: bool,
    bpm: float,
    size: float = 1.0,
    fan: float = 0.0,
) -> dict[str, list[TrajectorySample]]:
    """Предрасчёт глобально оптимальных DP-траекторий для всех откалиброванных приборов группы."""
    if len(points) < 2 or abs(fan) > 1e-6 or not closed:
        # Для разомкнутого пинг-понга или индивидуального fan_offset используем покадровый IK,
        # для замкнутых кривых — точный циклический DP без риска переворота лиры.
        if len(points) < 2 or abs(fan) > 1e-6:
            return {}
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    scaled = [(_clamp01(cx + (u - cx) * size), _clamp01(cy + (v - cy) * size)) for u, v in points]
    cycle_dur = max(0.4, 240.0 / max(5.0, bpm))
    plans: dict[str, list[TrajectorySample]] = {}
    for pl in targets:
        if pl.floor_cal is None:
            continue
        fx = fixtures_map.get(pl.id)
        floor_pts = [pl.floor_cal.uv_to_floor_xy(u, v) for u, v in scaled]
        plan = plan_floor_trajectory(
            pl.floor_cal,
            floor_pts,
            max_step_m=0.08,
            closed=closed,
            start_pan_raw=fx.current_pan if fx is not None else None,
            start_tilt_raw=fx.current_tilt if fx is not None else None,
            total_duration_s=cycle_dur,
        )
        if plan:
            plans[pl.id] = plan
    return plans


@dataclass
class FixtureCueState:
    u: float = 0.5
    v: float = 0.5
    dimmer: int = 255
    color_name: str = "cyan"
    beam_hex: str = "#5ac8fa"
    shutter: int | None = None
    gobo: int | None = None
    prism: int | None = None
    prism_rot: int | None = None
    focus: int | None = None
    speed: int = 0
    z_m: float = 0.0
    raw_dmx: bool = False
    extra_channels: dict[int, int] = field(default_factory=dict)
    motion: list[list[float]] = field(default_factory=list)
    motion_period: float = 4.0

    def to_dict(self) -> dict[str, object]:
        prec = 6 if self.raw_dmx else 4
        d: dict[str, object] = {
            "u": round(self.u, prec),
            "v": round(self.v, prec),
            "dimmer": self.dimmer,
            "color_name": self.color_name,
            "beam_hex": self.beam_hex,
            "shutter": self.shutter,
            "gobo": self.gobo,
            "prism": self.prism,
            "focus": self.focus,
            "speed": self.speed,
        }
        if self.prism_rot is not None:
            d["prism_rot"] = self.prism_rot
        if self.raw_dmx:
            d["raw_dmx"] = True
        if self.extra_channels:
            d["extra_channels"] = {str(k): int(v) for k, v in sorted(self.extra_channels.items())}
        if abs(self.z_m) > 1e-4:
            d["z_m"] = round(self.z_m, 3)
        if self.motion:
            d["motion"] = [
                (
                    [round(p[0], prec), round(p[1], prec), round(p[2], 1), round(p[3], 3)]
                    if len(p) >= 4
                    else [round(p[0], prec), round(p[1], prec), round(p[2], 1)]
                )
                for p in self.motion
            ]
            d["motion_period"] = round(self.motion_period, 2)
        return d

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> FixtureCueState:
        def opt_int(k: str) -> int | None:
            v = raw.get(k)
            return int(v) if v is not None else None  # type: ignore[arg-type]

        raw_extra = raw.get("extra_channels")
        extra = {int(k): int(v) for k, v in raw_extra.items()} if isinstance(raw_extra, dict) else {}

        return cls(
            u=float(raw.get("u", 0.5)),  # type: ignore[arg-type]
            v=float(raw.get("v", 0.5)),  # type: ignore[arg-type]
            dimmer=int(raw.get("dimmer", 255)),  # type: ignore[arg-type]
            color_name=str(raw.get("color_name", "cyan")),
            beam_hex=str(raw.get("beam_hex", "#5ac8fa")),
            shutter=opt_int("shutter"),
            gobo=opt_int("gobo"),
            prism=opt_int("prism"),
            prism_rot=opt_int("prism_rot"),
            focus=opt_int("focus"),
            speed=int(raw.get("speed", 0)),  # type: ignore[arg-type]
            z_m=float(raw.get("z_m", 0.0)),  # type: ignore[arg-type]
            raw_dmx=bool(raw.get("raw_dmx", False)),
            extra_channels=extra,
            motion=[
                (
                    [float(p[0]), float(p[1]), float(p[2]), float(p[3])]
                    if len(p) >= 4
                    else [float(p[0]), float(p[1]), float(p[2])]
                )
                for p in (raw.get("motion") or [])  # type: ignore[union-attr]
                if isinstance(p, (list, tuple)) and len(p) >= 3
            ],
            motion_period=max(0.2, float(raw.get("motion_period", 4.0))),  # type: ignore[arg-type]
        )


@dataclass
class SceneCue:
    name: str
    kind: str = "static"  # "static" | "chase"
    fade_time: float = 1.5
    hold_time: float = 6.0
    group: str = "all"
    states: dict[str, FixtureCueState] = field(default_factory=dict)
    points: list[PointUV] = field(default_factory=list)
    closed: bool = True
    bpm: float = 60.0
    size: float = 1.0
    phase_spread: float = 0.25
    fan: float = 0.0
    hotkey: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "kind": self.kind,
            "fade_time": round(self.fade_time, 2),
            "hold_time": round(self.hold_time, 2),
            "group": self.group,
            "states": {fid: st.to_dict() for fid, st in self.states.items()},
            "points": [[round(u, 4), round(v, 4)] for u, v in self.points],
            "closed": self.closed,
            "bpm": round(self.bpm, 1),
            "size": round(self.size, 2),
            "phase_spread": round(self.phase_spread, 3),
            "fan": round(self.fan, 3),
            "hotkey": self.hotkey,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> SceneCue:
        raw_states = raw.get("states", {})
        raw_pts = raw.get("points", [])
        return cls(
            name=str(raw["name"]),
            kind=str(raw.get("kind", "static")),
            fade_time=max(0.0, min(10.0, float(raw.get("fade_time", 1.5)))),  # type: ignore[arg-type]
            hold_time=max(0.5, float(raw.get("hold_time", 6.0))),  # type: ignore[arg-type]
            group=str(raw.get("group", "all")),
            states={
                str(k): FixtureCueState.from_dict(v)  # type: ignore[arg-type]
                for k, v in (raw_states.items() if isinstance(raw_states, dict) else [])
            },
            points=[(float(p[0]), float(p[1])) for p in raw_pts if isinstance(p, (list, tuple)) and len(p) == 2],  # type: ignore[union-attr]
            closed=bool(raw.get("closed", True)),
            bpm=float(raw.get("bpm", 60.0)),  # type: ignore[arg-type]
            size=float(raw.get("size", 1.0)),  # type: ignore[arg-type]
            phase_spread=float(raw.get("phase_spread", 0.25)),  # type: ignore[arg-type]
            fan=float(raw.get("fan", 0.0)),  # type: ignore[arg-type]
            hotkey=str(raw.get("hotkey", "")),
        )


@dataclass
class ShowBook:
    cues: list[SceneCue] = field(default_factory=list)

    def save(self, path: str | Path) -> None:
        atomic_write_text(
            path,
            json.dumps({"cues": [c.to_dict() for c in self.cues]}, ensure_ascii=False, indent=2) + "\n",
        )

    @classmethod
    def load(cls, path: str | Path) -> ShowBook:
        p = Path(path)
        if not p.is_file():
            return cls()
        raw = json.loads(p.read_text(encoding="utf-8"))
        return cls(cues=[SceneCue.from_dict(c) for c in raw.get("cues", [])])


class CuePlayer:
    def __init__(self) -> None:
        self.active_cue: SceneCue | None = None
        self._start_t = 0.0
        self._last_t = 0.0
        self._motion_t = 0.0
        self._from_state: dict[str, tuple[float, float, float, int]] = {}
        self._from_raw: dict[str, tuple[float, float]] = {}
        self._only_ids: set[str] | None = None
        self._chase_dp_plans: dict[str, list[TrajectorySample]] = {}

    def trigger(
        self,
        cue: SceneCue,
        venue: VenueConfig,
        fixtures_map: dict[str, Fixture],
        now_t: float,
        only_ids: set[str] | None = None,
    ) -> None:
        self._from_state = {
            pl.id: (
                pl.target_u,
                pl.target_v,
                pl.target_z,
                fixtures_map[pl.id].dimmer if pl.id in fixtures_map else 255,
            )
            for pl in venue.fixtures
        }
        self._from_raw = {}
        for pl in venue.fixtures:
            fx = fixtures_map.get(pl.id)
            if fx is None:
                continue
            pan_w, tilt_w = fx.current_pan, fx.current_tilt
            if not (fx.calibrated_raw_mode or fx.raw_wire_mode):
                if fx.invert_pan:
                    pan_w = float(U16_MAX) - pan_w
                if fx.invert_tilt:
                    tilt_w = float(U16_MAX) - tilt_w
            self._from_raw[pl.id] = (_clamp01(pan_w / U16_MAX), _clamp01(tilt_w / U16_MAX))

        self.active_cue = cue
        self._start_t = now_t
        self._last_t = now_t
        self._motion_t = 0.0
        self._only_ids = set(only_ids) if only_ids else None
        self._chase_dp_plans = {}

        if cue.kind == "chase" and len(cue.points) >= 2 and cue.closed:
            targets = venue.fixtures if cue.group == "all" else [pl for pl in venue.fixtures if pl.group == cue.group]
            if self._only_ids is not None:
                targets = [pl for pl in targets if pl.id in self._only_ids]
            self._chase_dp_plans = build_dp_plans_for_points(
                targets, fixtures_map, cue.points, closed=cue.closed, bpm=cue.bpm, size=cue.size, fan=cue.fan
            )

        for pl in venue.fixtures:
            if self._only_ids is not None and pl.id not in self._only_ids:
                continue
            st = cue.states.get(pl.id)
            fx = fixtures_map.get(pl.id)
            if fx is None:
                continue
            if st is None:
                if cue.kind == "chase":
                    fx.clear_raw_override()
                continue
            pl.beam_hex = st.beam_hex
            try:
                fx.set_color_name(st.color_name)
            except KeyError:
                pass
            fx.shutter = st.shutter
            fx.gobo = st.gobo
            fx.prism = st.prism
            fx.prism_rot = st.prism_rot
            fx.focus = st.focus
            fx.speed = st.speed
            if st.raw_dmx:
                fx.raw_wire_mode = True
                fx.extra_channels = dict(st.extra_channels)
            else:
                fx.clear_raw_override()

    def stop(self) -> None:
        self.active_cue = None
        self._only_ids = None
        self._chase_dp_plans = {}

    def update(
        self,
        venue: VenueConfig,
        fixtures_map: dict[str, Fixture],
        now_t: float,
        speed_scale: float = 1.0,
    ) -> bool:
        cue = self.active_cue
        if cue is None:
            return False
        elapsed = max(0.0, now_t - self._start_t)
        dt = max(0.0, now_t - self._last_t)
        self._last_t = now_t
        self._motion_t += dt * max(0.0, float(speed_scale))
        motion_t = self._motion_t
        alpha = 1.0 if cue.fade_time <= 0.001 else min(1.0, elapsed / cue.fade_time)

        targets = venue.fixtures if cue.group == "all" else [pl for pl in venue.fixtures if pl.group == cue.group]
        if self._only_ids is not None:
            targets = [pl for pl in targets if pl.id in self._only_ids]

        chase_uvs: dict[str, tuple[PointUV, float]] = {}
        if cue.kind == "chase" and cue.points and targets:
            uv_list = evaluate_path_targets(
                cue.points,
                len(targets),
                motion_t,
                bpm=cue.bpm,
                closed=cue.closed,
                size=cue.size,
                phase_spread=cue.phase_spread,
                fan=cue.fan,
            )
            period = max(0.2, 240.0 / max(5.0, cue.bpm))
            n_t = max(1, len(targets))
            chase_uvs = {
                pl.id: (uv, ((motion_t / period) - (idx_t * cue.phase_spread / n_t)) % 1.0)
                for idx_t, (pl, uv) in enumerate(zip(targets, uv_list))
            }

        for pl in venue.fixtures:
            if self._only_ids is not None and pl.id not in self._only_ids:
                continue
            fx = fixtures_map.get(pl.id)
            if fx is None:
                continue
            st = cue.states.get(pl.id)
            dst_dim = st.dimmer if st is not None else fx.dimmer
            dst_z = st.z_m if st is not None else 0.0
            dp_plan: list[TrajectorySample] | None = None
            dp_frac = 0.0

            if pl.id in chase_uvs:
                (dst_u, dst_v), dp_frac = chase_uvs[pl.id]
                dst_z = 0.0
                if alpha >= 1.0:
                    dp_plan = self._chase_dp_plans.get(pl.id)
            elif st is not None and len(st.motion) >= 2:
                n = len(st.motion)
                pos = ((motion_t % st.motion_period) / st.motion_period) * n
                i0 = int(pos) % n
                i1 = (i0 + 1) % n
                frac = pos - int(pos)
                p0, p1 = st.motion[i0], st.motion[i1]
                dst_u = p0[0] + (p1[0] - p0[0]) * frac
                dst_v = p0[1] + (p1[1] - p0[1]) * frac
                dst_dim = round(p0[2] + (p1[2] - p0[2]) * frac)
                if len(p0) >= 4 and len(p1) >= 4:
                    dst_z = p0[3] + (p1[3] - p0[3]) * frac
            elif st is not None:
                dst_u, dst_v = st.u, st.v
            else:
                continue

            src_u, src_v, src_z, src_dim = self._from_state.get(pl.id, (dst_u, dst_v, dst_z, dst_dim))
            fx.dimmer = round(src_dim + (dst_dim - src_dim) * alpha)

            if st is not None and st.raw_dmx and pl.id not in chase_uvs:
                src_ru, src_rv = self._from_raw.get(pl.id, (dst_u, dst_v))
                ru = src_ru + (dst_u - src_ru) * alpha
                rv = src_rv + (dst_v - src_rv) * alpha
                pan_raw = ru * U16_MAX
                tilt_raw = rv * U16_MAX
                fx.blanked = False
                fx.set_aim_u16(pan_raw, tilt_raw)
                pl.target_u, pl.target_v = _preview_uv_from_raw(pl, pan_raw, tilt_raw, ru, rv)
                pl.target_z = 0.0
                continue

            u = src_u + (dst_u - src_u) * alpha
            v = src_v + (dst_v - src_v) * alpha
            z = src_z + (dst_z - src_z) * alpha
            apply_trajectory_or_ik(pl, fx, u, v, venue, now_t, z_m=z, dp_plan=dp_plan, dp_frac=dp_frac)

        return True
