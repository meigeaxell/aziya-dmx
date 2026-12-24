from __future__ import annotations

import json
from pathlib import Path

from models.fixture import NAMED_RGBW, FixtureProfile
from models.scene import SceneCue, ShowBook
from models.venue import VenueConfig, atomic_write_text

STANDALONE_TEMPLATE = '''#!/usr/bin/env python3
"""Автономный скрипт DMX-шоу, сгенерированный Aziya DMX Console."""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

SHOW_DATA = json.loads(__SHOW_JSON_STR__)
NAMED_RGBW = __NAMED_RGBW_STR__


def clamp(val: int, lo: int, hi: int) -> int:
    return lo if val < lo else hi if val > hi else val


def clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def solve_floor_ik(fx_cfg: dict, u: float, v: float, prev_pan: float, prev_tilt: float, z_m: float = 0.0) -> tuple[float, float, bool]:
    cu, cv = clamp01(u), clamp01(v)
    fc = fx_cfg.get("floor_cal")
    if fc is None:
        return cu * 65535.0, cv * 65535.0, False

    if fc.get("gun_h", 0.0) <= 0.0:
        return prev_pan, prev_tilt, True
    x, y = (cu - 0.5) * fc["width_m"], (cv - 0.5) * fc["length_m"]
    vx, vy, vz = x - fc["gun_x"], y - fc["gun_y"], z_m - fc["gun_h"]
    v_len = math.sqrt(vx * vx + vy * vy + vz * vz)
    if v_len < 1e-6:
        return prev_pan, prev_tilt, True
    p_den = fc["sign_pan"] * fc["pan_range_deg"]
    t_den = fc["sign_tilt"] * fc["tilt_range_deg"]
    if abs(p_den) < 1e-9 or abs(t_den) < 1e-9:
        return prev_pan, prev_tilt, True

    p_zero = fc.get("landmark_deg", 0.0) + fc.get("pan_fine_deg", 0.0)
    t_vert = fc.get("tilt_vertical_raw", 32768.0)
    s_z = -1.0 if fc.get("mount", "truss") == "truss" else 1.0
    cos_a = max(-1.0, min(1.0, (s_z * vz) / v_len))
    alpha0 = math.degrees(math.acos(cos_a))
    phi0 = math.degrees(math.atan2(vy, vx))

    p_min, p_max = fc.get("pan_raw_min", 0.0), fc.get("pan_raw_max", 65535.0)
    t_min, t_max = fc.get("tilt_raw_min", 0.0), fc.get("tilt_raw_max", 65535.0)

    prev_p_deg = p_zero + (prev_pan / 65535.0) * p_den
    prev_a_deg = ((prev_tilt - t_vert) / 65535.0) * t_den
    p_lo, p_hi = min(p_zero, p_zero + p_den) - 1.0, max(p_zero, p_zero + p_den) + 1.0
    a_start = ((0.0 - t_vert) / 65535.0) * t_den
    a_end = ((65535.0 - t_vert) / 65535.0) * t_den
    a_lo, a_hi = min(a_start, a_end) - 1.0, max(a_start, a_end) + 1.0

    best = None
    best_cost = 1e18
    for pb, ab in ((phi0, alpha0), (phi0 + 180.0, -alpha0)):
        for at in range(math.ceil((a_lo - ab) / 360.0), math.floor((a_hi - ab) / 360.0) + 1):
            a_deg = ab + 360.0 * at
            tr = t_vert + (a_deg / t_den) * 65535.0
            if not (t_min <= tr <= t_max):
                continue
            for pt in range(math.ceil((p_lo - pb) / 360.0), math.floor((p_hi - pb) / 360.0) + 1):
                p_deg = pb + 360.0 * pt
                pr = ((p_deg - p_zero) / p_den) * 65535.0
                if not (p_min <= pr <= p_max):
                    continue
                margin = min(pr - p_min, p_max - pr, tr - t_min, t_max - tr)
                lim_pen = 4.0 * max(0.0, 1.0 - margin / 1500.0)
                cost = 1.5 * abs(p_deg - prev_p_deg) + abs(a_deg - prev_a_deg) + lim_pen
                if cost < best_cost:
                    best_cost = cost
                    best = (pr, tr, p_deg, a_deg)
    if best is None:
        return prev_pan, prev_tilt, True
    jump = abs(best[2] - prev_p_deg) > 95.0 or abs(best[3] - prev_a_deg) > 75.0
    return best[0], best[1], jump


def sample_polyline(points: list, t: float, closed: bool, size: float) -> tuple[float, float]:
    if not points:
        return (0.5, 0.5)
    if len(points) == 1:
        return (clamp01(points[0][0]), clamp01(points[0][1]))
    pts = list(points) + ([points[0]] if closed and points[0] != points[-1] else [])
    phase = (t % 1.0) if closed else (t % 2.0 if (t % 2.0) <= 1.0 else 2.0 - (t % 2.0))
    segs, total = [], 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d > 1e-9:
            segs.append((d, a, b))
            total += d
    u, v = pts[-1]
    if total > 1e-9:
        acc, target = 0.0, phase * total
        for d, a, b in segs:
            if acc + d >= target:
                r = (target - acc) / d
                u, v = a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r
                break
            acc += d
    if abs(size - 1.0) > 1e-6:
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        u, v = cx + (u - cx) * size, cy + (v - cy) * size
    return (clamp01(u), clamp01(v))


class ArtNetOut:
    def __init__(self, host: str, universe: int) -> None:
        self.host, self.universe, self.seq = host, universe, 1
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, frame: bytearray) -> None:
        hdr = (
            b"Art-Net\\x00"
            + struct.pack("<H", 0x5000)
            + struct.pack(">H", 14)
            + struct.pack("BB", self.seq, 0)
            + struct.pack("<H", self.universe)
            + struct.pack(">H", 512)
        )
        self.seq = 1 if self.seq >= 255 else self.seq + 1
        self.sock.sendto(hdr + frame, (self.host, 6454))

    def close(self) -> None:
        self.send(bytearray(512))
        self.sock.close()


class LsHardOut:
    def __init__(self, lib_path: Path, universe: int = 0) -> None:
        self.lib = None
        self.dev = 0
        self.univ = 0
        lib_dir = lib_path.parent
        if sys.platform == "win32":
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(lib_dir))
            lib = ctypes.WinDLL(str(lib_path))
        else:
            lib = ctypes.CDLL(str(lib_path))
        lib.DHDK_init.argtypes = [ctypes.c_size_t, ctypes.c_char_p]
        lib.DHDK_deinit.argtypes = []
        lib.DHDK_enumerate.restype = ctypes.c_bool
        lib.DHDK_getDeviceCount.restype = ctypes.c_size_t
        lib.DHDK_getDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDevice.restype = ctypes.c_size_t
        lib.DHDK_openDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_openDevice.restype = ctypes.c_bool
        lib.DHDK_closeDevice.argtypes = [ctypes.c_size_t]
        lib.DHDK_getDmxUniverse.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        lib.DHDK_getDmxUniverse.restype = ctypes.c_size_t
        lib.DHDK_configureDmxUniverse.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        lib.DHDK_configureDmxUniverse.restype = ctypes.c_bool
        lib.DHDK_sendDmx.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        lib.DHDK_sendDmx.restype = ctypes.c_bool

        prev_cwd = os.getcwd()
        nap_dir = next((d for d in (lib_dir, lib_dir.parent.parent / "assets", Path.cwd()) if (d / "napDb").is_file()), lib_dir)
        try:
            os.chdir(nap_dir)
            lib.DHDK_init(1, b"DMXCanvas")
            if not lib.DHDK_enumerate() or int(lib.DHDK_getDeviceCount()) == 0:
                lib.DHDK_deinit()
                raise RuntimeError("SIUDI not found via LsHardDevKit")
            dev = int(lib.DHDK_getDevice(0))
            if not lib.DHDK_openDevice(dev):
                lib.DHDK_deinit()
                raise RuntimeError("Failed to open SIUDI via LsHardDevKit")
            univ = int(lib.DHDK_getDmxUniverse(dev, universe))
            lib.DHDK_configureDmxUniverse(univ, 1)
            self.lib, self.dev, self.univ = lib, dev, univ
        finally:
            os.chdir(prev_cwd)

    def send(self, frame: bytearray) -> None:
        if self.lib and self.univ:
            self.lib.DHDK_sendDmx(self.univ, bytes(frame), 512)

    def close(self) -> None:
        if self.lib:
            if self.dev:
                self.lib.DHDK_closeDevice(self.dev)
            self.lib.DHDK_deinit()
            self.lib = None


def open_output(driver: str, host: str, universe: int):
    if driver == "mock":
        return None
    here = Path(__file__).resolve().parent
    if driver in ("auto", "lshard"):
        lname = "LsHardDevKit.dll" if sys.platform == "win32" else "libLsHardDevKit.so.1"
        sub = "win64" if sys.platform == "win32" else "linux64"
        for cand in (Path.cwd() / lname, here / lname, here / "LsHardDevKit" / "LsHardDevKit" / "bin" / sub / lname):
            if cand.is_file():
                try:
                    return LsHardOut(cand, universe)
                except Exception as exc:
                    if driver == "lshard":
                        raise
                    print(f"[WARN] {exc}; falling back to Art-Net")
                    break
    return ArtNetOut(host, universe)


def send_lamp_pulse(out, fixtures: list, action: str) -> None:
    if out is None:
        return
    buf = bytearray(512)
    hold_s = 5.0
    for f in fixtures:
        lamp = f.get("lamp") or {}
        if "channel" in lamp and action in lamp:
            buf[f["start_address"] - 1 + int(lamp["channel"]) - 1] = int(lamp[action])
            hold_s = max(hold_s, float(lamp.get("hold_s", 5.0)))
    t0 = time.monotonic()
    while time.monotonic() - t0 < hold_s:
        out.send(buf)
        time.sleep(0.025)
    for f in fixtures:
        lamp = f.get("lamp") or {}
        if "channel" in lamp:
            buf[f["start_address"] - 1 + int(lamp["channel"]) - 1] = int(lamp.get("idle", 0))
    out.send(buf)


def run_show(
    driver: str = "auto",
    host: str = "127.0.0.1",
    universe: int = 0,
    loop: bool = False,
    lamp_action: str | None = None,
) -> int:
    fixtures = SHOW_DATA["fixtures"]
    cues = SHOW_DATA["cues"]
    out = open_output(driver, host, universe)
    cur_u = {f["id"]: 0.5 for f in fixtures}
    cur_v = {f["id"]: 0.5 for f in fixtures}
    cur_z = {f["id"]: 0.0 for f in fixtures}
    cur_dim = {f["id"]: 0 for f in fixtures}
    cur_pan = {f["id"]: 32768.0 for f in fixtures}
    cur_tilt = {f["id"]: 32768.0 for f in fixtures}
    universe_buf = bytearray(512)
    smoothing = float(SHOW_DATA.get("smoothing", 0.42))

    try:
        if lamp_action in ("on", "off", "reset"):
            send_lamp_pulse(out, fixtures, lamp_action)
            if lamp_action == "off" or not cues:
                return 0
        if not cues:
            return 0
        while True:
            for cue in cues:
                from_uvzd = {fid: (cur_u[fid], cur_v[fid], cur_z[fid], cur_dim[fid]) for fid in cur_u}
                from_raw = {fid: (clamp01(cur_pan[fid] / 65535.0), clamp01(cur_tilt[fid] / 65535.0)) for fid in cur_pan}
                hold = float(cue.get("hold_time", 6.0))
                fade = float(cue.get("fade_time", 1.5))
                t0 = time.monotonic()
                while True:
                    elapsed = time.monotonic() - t0
                    if elapsed >= hold:
                        break
                    alpha = 1.0 if fade <= 0.001 else min(1.0, elapsed / fade)
                    grp = cue.get("group", "all")
                    active = [f for f in fixtures if grp == "all" or f["group"] == grp]
                    chase_map = {}
                    if cue["kind"] == "chase" and cue["points"] and active:
                        n = len(active)
                        cps = max(0.01, float(cue["bpm"]) / 60.0 / 4.0)
                        fan = float(cue.get("fan", 0.0))
                        for i, f in enumerate(active):
                            ph = elapsed * cps - (i * float(cue["phase_spread"]) / n)
                            pu, pv = sample_polyline(cue["points"], ph, cue["closed"], float(cue["size"]))
                            foff = (((i / (n - 1)) - 0.5) * fan) if n > 1 else 0.0
                            chase_map[f["id"]] = (clamp01(pu + foff), pv)

                    universe_buf[:] = b"\\x00" * 512
                    for f in fixtures:
                        fid = f["id"]
                        base = f["start_address"] - 1
                        for ch_str, dval in f.get("defaults", {}).items():
                            universe_buf[base + int(ch_str) - 1] = dval

                        st = cue["states"].get(fid)
                        is_raw = bool(st and st.get("raw_dmx") and fid not in chase_map)
                        ddim = st["dimmer"] if st is not None else cur_dim[fid]
                        dz = float(st.get("z_m", 0.0)) if st is not None else 0.0
                        if fid in chase_map:
                            du, dv = chase_map[fid]
                            dz = 0.0
                        elif st is not None and len(st.get("motion") or []) >= 2:
                            mot = st["motion"]
                            per = max(0.2, float(st.get("motion_period", 4.0)))
                            pos = ((elapsed % per) / per) * len(mot)
                            i0 = int(pos) % len(mot)
                            i1 = (i0 + 1) % len(mot)
                            fr = pos - int(pos)
                            p0, p1 = mot[i0], mot[i1]
                            du = p0[0] + (p1[0] - p0[0]) * fr
                            dv = p0[1] + (p1[1] - p0[1]) * fr
                            ddim = round(p0[2] + (p1[2] - p0[2]) * fr)
                            if len(p0) >= 4 and len(p1) >= 4:
                                dz = p0[3] + (p1[3] - p0[3]) * fr
                        elif st is not None:
                            du, dv = st["u"], st["v"]
                        else:
                            du, dv = cur_u[fid], cur_v[fid]

                        su, sv, sz, sdim = from_uvzd[fid]
                        cur_dim[fid] = round(sdim + (ddim - sdim) * alpha)

                        if is_raw:
                            sru, srv = from_raw[fid]
                            ru = sru + (du - sru) * alpha
                            rv = srv + (dv - srv) * alpha
                            tpan, ttilt, blank_jump = clamp01(ru) * 65535.0, clamp01(rv) * 65535.0, False
                        else:
                            cur_u[fid] = su + (du - su) * alpha
                            cur_v[fid] = sv + (dv - sv) * alpha
                            cur_z[fid] = sz + (dz - sz) * alpha
                            tpan, ttilt, blank_jump = solve_floor_ik(
                                f, cur_u[fid], cur_v[fid], cur_pan[fid], cur_tilt[fid], z_m=cur_z[fid]
                            )

                        if blank_jump:
                            cur_pan[fid], cur_tilt[fid] = tpan, ttilt
                        else:
                            cur_pan[fid] += (tpan - cur_pan[fid]) * smoothing
                            cur_tilt[fid] += (ttilt - cur_tilt[fid]) * smoothing

                        pan_f, tilt_f = cur_pan[fid], cur_tilt[fid]
                        if f.get("floor_cal") is None and not is_raw:
                            if f["invert_pan"]:
                                pan_f = 65535.0 - pan_f
                            if f["invert_tilt"]:
                                tilt_f = 65535.0 - tilt_f
                            pan_f = float(clamp(round(pan_f), f["pan_min"], f["pan_max"]))
                            tilt_f = float(clamp(round(tilt_f), f["tilt_min"], f["tilt_max"]))

                        ch = f["channels"]
                        if "pan_fine" in ch:
                            pan16 = clamp(round(pan_f), 0, 65535)
                            if "pan" in ch:
                                universe_buf[base + ch["pan"] - 1] = (pan16 >> 8) & 0xFF
                            universe_buf[base + ch["pan_fine"] - 1] = pan16 & 0xFF
                        elif "pan" in ch:
                            universe_buf[base + ch["pan"] - 1] = clamp(round(pan_f * 255.0 / 65535.0), 0, 255)
                        if "tilt_fine" in ch:
                            tilt16 = clamp(round(tilt_f), 0, 65535)
                            if "tilt" in ch:
                                universe_buf[base + ch["tilt"] - 1] = (tilt16 >> 8) & 0xFF
                            universe_buf[base + ch["tilt_fine"] - 1] = tilt16 & 0xFF
                        elif "tilt" in ch:
                            universe_buf[base + ch["tilt"] - 1] = clamp(round(tilt_f * 255.0 / 65535.0), 0, 255)

                        dim_val = 0 if blank_jump else clamp(cur_dim[fid], 0, 255)
                        if "dimmer" in ch:
                            universe_buf[base + ch["dimmer"] - 1] = dim_val
                        if "shutter" in ch:
                            sh = None if blank_jump else (st.get("shutter") if st else None)
                            universe_buf[base + ch["shutter"] - 1] = (
                                sh if sh is not None else (f["shutter_open"] if dim_val > 0 else 0)
                            )
                        cname = st["color_name"] if st else "white"
                        if "color" in ch and cname in f["colors"]:
                            universe_buf[base + ch["color"] - 1] = f["colors"][cname]
                        if "gobo" in ch:
                            gv = st.get("gobo") if st else None
                            universe_buf[base + ch["gobo"] - 1] = clamp(int(gv if gv is not None else f.get("gobo_open", 0)), 0, 255)
                        if "prism" in ch:
                            pv = st.get("prism") if st else None
                            universe_buf[base + ch["prism"] - 1] = clamp(int(pv if pv is not None else f.get("prism_open", 0)), 0, 255)
                        if "prism_rot" in ch:
                            prv = st.get("prism_rot") if st else None
                            universe_buf[base + ch["prism_rot"] - 1] = clamp(int(prv if prv is not None else f.get("prism_rot_idle", 0)), 0, 255)
                        if st:
                            for opt_role in ("speed", "focus"):
                                if opt_role in ch and st.get(opt_role) is not None:
                                    universe_buf[base + ch[opt_role] - 1] = clamp(int(st[opt_role]), 0, 255)
                        rgbw = NAMED_RGBW.get(cname, (255, 255, 255, 0))
                        scale = dim_val / 255.0
                        for idx, role in enumerate(("red", "green", "blue", "white")):
                            if role in ch:
                                universe_buf[base + ch[role] - 1] = round(rgbw[idx] * scale)
                        if is_raw and not blank_jump and st.get("extra_channels"):
                            lamp_ch = int((f.get("lamp") or {}).get("channel", -1))
                            for ch_str, eval_v in st["extra_channels"].items():
                                c1b = int(ch_str)
                                if c1b != lamp_ch:
                                    universe_buf[base + c1b - 1] = clamp(int(eval_v), 0, 255)

                    if out is not None:
                        out.send(universe_buf)
                    time.sleep(0.025)
            if not loop:
                break
    finally:
        if out is not None:
            out.close()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Play exported DMX light show")
    p.add_argument("--driver", choices=("auto", "lshard", "artnet", "mock"), default="auto")
    p.add_argument("--artnet-host", default="127.0.0.1")
    p.add_argument("--universe", type=int, default=0)
    p.add_argument("--loop", action="store_true", help="Loop show indefinitely")
    p.add_argument("--lamp", choices=("on", "off", "reset"), default=None, help="Send 5s lamp command")
    args = p.parse_args()
    return run_show(args.driver, args.artnet_host, args.universe, args.loop, args.lamp)


if __name__ == "__main__":
    raise SystemExit(main())
'''


def export_standalone_script(
    out_path: str | Path,
    venue: VenueConfig,
    cues: list[SceneCue] | ShowBook,
    profiles_dir: Path,
    smoothing: float = 0.42,
) -> Path:
    cue_list = cues.cues if isinstance(cues, ShowBook) else list(cues)
    packed_fixtures = []
    for pl in venue.fixtures:
        prof = FixtureProfile.from_json(profiles_dir / pl.profile_file)
        packed_fixtures.append(
            {
                "id": pl.id,
                "name": pl.name,
                "start_address": pl.start_address,
                "group": pl.group,
                "invert_pan": pl.invert_pan,
                "invert_tilt": pl.invert_tilt,
                "pan_min": pl.pan_min,
                "pan_max": pl.pan_max,
                "tilt_min": pl.tilt_min,
                "tilt_max": pl.tilt_max,
                "channels": prof.channels,
                "shutter_open": prof.shutter_open,
                "gobo_open": prof.gobo_open,
                "prism_open": prof.prism_open,
                "prism_rot_idle": prof.prism_rot_idle,
                "colors": prof.colors,
                "defaults": {str(k): v for k, v in prof.defaults.items()},
                "lamp": prof.lamp,
                "floor_cal": pl.floor_cal.to_dict() if pl.floor_cal is not None else None,
            }
        )

    show_payload = {
        "venue": venue.name,
        "smoothing": smoothing,
        "fixtures": packed_fixtures,
        "cues": [c.to_dict() for c in cue_list],
    }
    json_str = json.dumps(show_payload, ensure_ascii=False)
    code = (
        STANDALONE_TEMPLATE
        .replace("__SHOW_JSON_STR__", repr(json_str))
        .replace("__NAMED_RGBW_STR__", repr(NAMED_RGBW))
    )
    out = Path(out_path)
    atomic_write_text(out, code)
    out.chmod(0o755)
    return out
