from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from core.path_player import PointUV, evaluate_path_targets
from models.fixture import Fixture
from models.venue import VenueConfig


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
    focus: int | None = None
    speed: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "u": round(self.u, 4),
            "v": round(self.v, 4),
            "dimmer": self.dimmer,
            "color_name": self.color_name,
            "beam_hex": self.beam_hex,
            "shutter": self.shutter,
            "gobo": self.gobo,
            "prism": self.prism,
            "focus": self.focus,
            "speed": self.speed,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> FixtureCueState:
        def opt_int(k: str) -> int | None:
            v = raw.get(k)
            return int(v) if v is not None else None  # type: ignore[arg-type]

        return cls(
            u=float(raw.get("u", 0.5)),  # type: ignore[arg-type]
            v=float(raw.get("v", 0.5)),  # type: ignore[arg-type]
            dimmer=int(raw.get("dimmer", 255)),  # type: ignore[arg-type]
            color_name=str(raw.get("color_name", "cyan")),
            beam_hex=str(raw.get("beam_hex", "#5ac8fa")),
            shutter=opt_int("shutter"),
            gobo=opt_int("gobo"),
            prism=opt_int("prism"),
            focus=opt_int("focus"),
            speed=int(raw.get("speed", 0)),  # type: ignore[arg-type]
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
        )


@dataclass
class ShowBook:
    cues: list[SceneCue] = field(default_factory=list)

    def save(self, path: str | Path) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps({"cues": [c.to_dict() for c in self.cues]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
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
        self._from_state: dict[str, tuple[float, float, int]] = {}

    def trigger(
        self,
        cue: SceneCue,
        venue: VenueConfig,
        fixtures_map: dict[str, Fixture],
        now_t: float,
    ) -> None:
        self._from_state = {
            pl.id: (pl.target_u, pl.target_v, fixtures_map[pl.id].dimmer if pl.id in fixtures_map else 255)
            for pl in venue.fixtures
        }
        self.active_cue = cue
        self._start_t = now_t

        for pl in venue.fixtures:
            st = cue.states.get(pl.id)
            fx = fixtures_map.get(pl.id)
            if st is None or fx is None:
                continue
            pl.beam_hex = st.beam_hex
            try:
                fx.set_color_name(st.color_name)
            except KeyError:
                pass
            fx.shutter = st.shutter
            fx.gobo = st.gobo
            fx.prism = st.prism
            fx.focus = st.focus
            fx.speed = st.speed

    def stop(self) -> None:
        self.active_cue = None

    def update(self, venue: VenueConfig, fixtures_map: dict[str, Fixture], now_t: float) -> bool:
        cue = self.active_cue
        if cue is None:
            return False
        elapsed = max(0.0, now_t - self._start_t)
        alpha = 1.0 if cue.fade_time <= 0.001 else min(1.0, elapsed / cue.fade_time)

        if cue.group == "all":
            targets = venue.fixtures
        else:
            targets = [pl for pl in venue.fixtures if pl.group == cue.group]

        chase_uvs: dict[str, PointUV] = {}
        if cue.kind == "chase" and cue.points and targets:
            uv_list = evaluate_path_targets(
                cue.points,
                len(targets),
                elapsed,
                bpm=cue.bpm,
                closed=cue.closed,
                size=cue.size,
                phase_spread=cue.phase_spread,
                fan=cue.fan,
            )
            chase_uvs = {pl.id: uv for pl, uv in zip(targets, uv_list)}

        for pl in venue.fixtures:
            fx = fixtures_map.get(pl.id)
            if fx is None:
                continue
            st = cue.states.get(pl.id)
            if pl.id in chase_uvs:
                dst_u, dst_v = chase_uvs[pl.id]
            elif st is not None:
                dst_u, dst_v = st.u, st.v
            else:
                continue

            dst_dim = st.dimmer if st is not None else fx.dimmer
            src_u, src_v, src_dim = self._from_state.get(pl.id, (dst_u, dst_v, dst_dim))

            u = src_u + (dst_u - src_u) * alpha
            v = src_v + (dst_v - src_v) * alpha
            dim = round(src_dim + (dst_dim - src_dim) * alpha)

            pl.target_u = u
            pl.target_v = v
            fx.dimmer = dim
            pan, tilt = pl.aim_uv_to_u16(u, v)
            fx.set_aim_u16(pan, tilt)

        return True
