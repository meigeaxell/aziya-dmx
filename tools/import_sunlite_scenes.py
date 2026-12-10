from __future__ import annotations

import struct
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.fixture import U16_MAX, FixtureProfile
from models.scene import FixtureCueState, SceneCue, ShowBook
from models.venue import COLOR_HEX, VenueConfig

AUTO_PREFIXES = (
    "цвет",
    "гобо",
    "призма",
    "затвор",
    "регулятор",
    "reset",
    "стробоскоп",
    "фокус",
    "x-y",
    "i n i t",
    "скорость",
    "макрос",
    "вращен",
    "col ",
    "zoom",
    "диммер",
    "красный",
    "зелёный",
    "зеленый",
    "синий",
    "белый",
    "uv",
    "эффект",
    "@",
    "резкое уменьшение света",
    "узор ",
    "диафрагма",
    "панорамирование",
    "choose цвет",
    "auto_sound",
    "xy motor",
    "xy скорость",
    "изменение фокусного",
    "общий ",
)

SKIP_EXACT = {"click", "555", "rgbmix", "0", "lampa"}
SCENE_HOTKEYS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "m"}


def _is_user_scene(stem: str) -> bool:
    s = stem.strip().lower()
    if not s or s in SKIP_EXACT:
        return False
    return not any(s.startswith(pref) for pref in AUTO_PREFIXES)


def _nearest_color(profile: FixtureProfile, val: int) -> tuple[str, str]:
    if not profile.colors:
        return "white", COLOR_HEX["white"]
    best_name = min(profile.colors, key=lambda k: abs(profile.colors[k] - val))
    return best_name, COLOR_HEX.get(best_name, COLOR_HEX["white"])


def _parse_sca(sca_path: Path) -> dict[int, tuple[list[int], float]]:
    """Parse Sunlite .sca wave file -> {dmx_ch_1based: (samples_0_255, period_s)}."""
    if not sca_path.is_file():
        return {}
    b = sca_path.read_bytes()
    if len(b) <= 4096:
        return {}
    pos = 0
    ch = 0
    curves: dict[int, tuple[list[int], float]] = {}
    while pos + 2 <= len(b) and ch < 2048:
        n = struct.unpack("<H", b[pos : pos + 2])[0]
        pos += 2
        if n > 0 and pos + 4 + n <= len(b):
            _mode, speed = struct.unpack("<HH", b[pos : pos + 4])
            pos += 4
            samples = list(b[pos : pos + n])
            pos += n
            # Sunlite EasyStep: ~25 samples/sec at speed=100
            spd = max(10, speed) if speed else 100
            period = max(0.8, (n / 25.0) * (100.0 / spd))
            curves[ch + 1] = (samples, period)
        ch += 1
    return curves


def _parse_ste(ste_path: Path, page_start: int) -> tuple[list[bytes], float]:
    """Parse Sunlite .ste multi-step file -> ([step_bytes_from_page_start, ...], total_period_s)."""
    if not ste_path.is_file():
        return [], 0.0
    b = ste_path.read_bytes()
    if len(b) <= 313:
        return [], 0.0
    _zero, nb_ch, nb_steps = struct.unpack("<III", b[:12])
    if nb_steps < 2 or nb_ch <= 0:
        return [], 0.0
    stride = 8 + nb_ch
    steps: list[bytes] = []
    total_s = 0.0
    for s in range(nb_steps):
        off = 313 + s * stride
        if off + stride > len(b):
            break
        hold_cs = struct.unpack("<H", b[off : off + 2])[0]
        total_s += max(0.3, hold_cs / 100.0) if hold_cs else 1.5
        steps.append(b[off + 8 : off + 8 + nb_ch])
    return (steps if len(steps) >= 2 else []), max(0.8, total_s)


def _read_page_range(group_dir: Path) -> tuple[int, int]:
    ini = group_dir / "_Page.ini"
    if not ini.is_file():
        return 1, 512
    for line in ini.read_text(encoding="cp1251", errors="ignore").splitlines():
        if line.startswith("PAGE="):
            try:
                parts = line.split("=", 1)[1].split("|")
                return int(parts[0].strip()), int(parts[1].strip())
            except (ValueError, IndexError):
                pass
    return 1, 512


def _downsample(seq: list[list[float]], max_pts: int = 32) -> list[list[float]]:
    if len(seq) <= max_pts:
        return seq
    step = len(seq) / max_pts
    return [seq[int(i * step)] for i in range(max_pts)]


def _encode_axis_norm(bits: int, hi: int, lo: int = 0) -> float:
    if bits == 16:
        return (((hi & 0xFF) << 8) | (lo & 0xFF)) / float(U16_MAX)
    return (hi & 0xFF) / 255.0


def _extract_but_states(
    but_file: Path,
    page_range: tuple[int, int],
    venue: VenueConfig,
    profiles: dict[str, FixtureProfile],
) -> dict[str, FixtureCueState]:
    raw = but_file.read_bytes()
    if len(raw) < 70:
        return {}
    nch = struct.unpack("<H", raw[32:34])[0]
    if nch > 0 and len(raw) >= 70 + 4 * nch:
        b0 = raw[70 : 70 + nch]
        b1 = raw[70 + nch : 70 + 2 * nch]
        flags = raw[70 + 3 * nch : 70 + 4 * nch]
    else:
        nch = min(512, len(raw) - 70)
        b0 = b1 = raw[70 : 70 + nch]
        flags = bytes([0x0D]) * nch

    sca_curves = _parse_sca(but_file.with_suffix(".sca"))
    ste_steps, ste_period = _parse_ste(but_file.with_suffix(".ste"), page_range[0])
    p_start, p_end = page_range

    states: dict[str, FixtureCueState] = {}
    for pl in venue.fixtures:
        if not (p_start <= pl.start_address <= p_end):
            continue
        prof = profiles[pl.profile_file]
        a0 = pl.start_address - 1
        cnt = prof.channel_count
        if a0 < 0 or a0 + cnt > nch:
            continue

        f_slice = flags[a0 : a0 + cnt]
        if all(flg == 0xF9 for flg in f_slice):
            continue

        pan_ch = pl.start_address + prof.channels["pan"] - 1
        pan_fine_ch = pl.start_address + prof.channels["pan_fine"] - 1 if "pan_fine" in prof.channels else -1
        tilt_ch = pl.start_address + prof.channels["tilt"] - 1
        tilt_fine_ch = pl.start_address + prof.channels["tilt_fine"] - 1 if "tilt_fine" in prof.channels else -1
        dim_ch = pl.start_address + prof.channels["dimmer"] - 1 if "dimmer" in prof.channels else -1
        has_sca = any(c in sca_curves for c in (pan_ch, pan_fine_ch, tilt_ch, tilt_fine_ch, dim_ch) if c > 0)
        has_ste = bool(ste_steps) and a0 + cnt <= len(ste_steps[0])

        def resolve_ch(off_1b: int) -> int | None:
            idx = off_1b - 1
            flg = f_slice[idx]
            if flg == 0xF9:
                return None
            dmx_c = pl.start_address + idx
            if dmx_c in sca_curves and sca_curves[dmx_c][0]:
                return int(sca_curves[dmx_c][0][0])
            if flg == 0x0C:
                if has_ste:
                    return int(ste_steps[0][a0 + idx])
                return int(b1[a0 + idx] or b0[a0 + idx])
            if flg == 0x0D:
                return int(b0[a0 + idx])
            v1, v0 = int(b1[a0 + idx]), int(b0[a0 + idx])
            if v1 != 0 or v0 != 0:
                return v1 if v1 != 0 else v0
            return None

        resolved = {c1b: resolve_ch(c1b) for c1b in range(1, cnt + 1)}
        max_val = max((v for v in resolved.values() if v is not None), default=0)
        if max_val == 0 and not has_sca and not has_ste:
            continue

        def get_ch(role: str) -> int | None:
            off = prof.channels.get(role)
            return resolved.get(off) if off is not None else None

        pan_hi = get_ch("pan") or 0
        pan_lo = get_ch("pan_fine") or 0
        tilt_hi = get_ch("tilt") or 0
        tilt_lo = get_ch("tilt_fine") or 0
        u = _encode_axis_norm(prof.pan_bits, pan_hi, pan_lo)
        v = _encode_axis_norm(prof.tilt_bits, tilt_hi, tilt_lo)

        is_rgb_profile = any(r in prof.channels for r in ("red", "green", "blue"))
        dim_raw = get_ch("dimmer")
        dim = dim_raw if (dim_raw is not None and dim_raw > 0) else 255

        sh_raw = get_ch("shutter")
        if is_rgb_profile:
            shutter: int | None = None
        elif sh_raw is None or sh_raw <= prof.shutter_closed:
            # Never turn an unenabled/zero shutter byte into a closed shutter on an active lighting scene
            shutter = None
        elif sh_raw == prof.shutter_open or (prof.shutter_open >= 240 and sh_raw >= 245):
            shutter = None
        else:
            shutter = sh_raw

        col_raw = get_ch("color")
        if col_raw is not None and col_raw > 0:
            cname, chex = _nearest_color(prof, col_raw)
        else:
            cname, chex = "white", COLOR_HEX["white"]

        motion: list[list[float]] = []
        motion_period = 4.0

        # Priority 1: .sca continuous wave curves (pan / pan_fine / tilt / tilt_fine / dimmer)
        if has_sca:
            pan_s, pan_p = sca_curves.get(pan_ch, ([], 0.0))
            pan_fs, pan_fp = sca_curves.get(pan_fine_ch, ([], 0.0)) if pan_fine_ch > 0 else ([], 0.0)
            tilt_s, tilt_p = sca_curves.get(tilt_ch, ([], 0.0))
            tilt_fs, tilt_fp = sca_curves.get(tilt_fine_ch, ([], 0.0)) if tilt_fine_ch > 0 else ([], 0.0)
            dim_s, dim_p = sca_curves.get(dim_ch, ([], 0.0)) if dim_ch > 0 else ([], 0.0)
            n_max = max(len(pan_s), len(pan_fs), len(tilt_s), len(tilt_fs), len(dim_s))
            if n_max >= 2:
                motion_period = max(pan_p, pan_fp, tilt_p, tilt_fp, dim_p, 1.0)
                kf: list[list[float]] = []
                for i in range(n_max):
                    phi = pan_s[i % len(pan_s)] if pan_s else pan_hi
                    plo = pan_fs[i % len(pan_fs)] if pan_fs else (0 if pan_s else pan_lo)
                    thi = tilt_s[i % len(tilt_s)] if tilt_s else tilt_hi
                    tlo = tilt_fs[i % len(tilt_fs)] if tilt_fs else (0 if tilt_s else tilt_lo)
                    ku = _encode_axis_norm(prof.pan_bits, phi, plo)
                    kv = _encode_axis_norm(prof.tilt_bits, thi, tlo)
                    kd = float(dim_s[i % len(dim_s)]) if dim_s else float(dim)
                    kf.append([ku, kv, kd])
                motion = _downsample(kf, 32)
        # Priority 2: .ste multi-step sequence (respect explicit 0 values when channel mode is 0x0C!)
        elif has_ste:
            kf = []
            pan_off = prof.channels["pan"] - 1
            pan_f_off = prof.channels["pan_fine"] - 1 if "pan_fine" in prof.channels else -1
            tilt_off = prof.channels["tilt"] - 1
            tilt_f_off = prof.channels["tilt_fine"] - 1 if "tilt_fine" in prof.channels else -1
            dim_off = prof.channels["dimmer"] - 1 if "dimmer" in prof.channels else -1
            for st_bytes in ste_steps:
                seg = st_bytes[a0 : a0 + cnt]
                phi = int(seg[pan_off]) if f_slice[pan_off] == 0x0C else pan_hi
                plo = (int(seg[pan_f_off]) if f_slice[pan_f_off] == 0x0C else pan_lo) if pan_f_off >= 0 else 0
                thi = int(seg[tilt_off]) if f_slice[tilt_off] == 0x0C else tilt_hi
                tlo = (int(seg[tilt_f_off]) if f_slice[tilt_f_off] == 0x0C else tilt_lo) if tilt_f_off >= 0 else 0
                sd = int(seg[dim_off]) if (dim_off >= 0 and f_slice[dim_off] == 0x0C) else dim
                ku = _encode_axis_norm(prof.pan_bits, phi, plo)
                kv = _encode_axis_norm(prof.tilt_bits, thi, tlo)
                kd = float(sd) if sd > 0 else float(dim)
                kf.append([ku, kv, kd])
            if any(p != kf[0] for p in kf[1:]):
                motion = kf
                motion_period = ste_period

        gobo = get_ch("gobo")
        prism = get_ch("prism")
        prism_rot = get_ch("prism_rot")
        focus = get_ch("focus")
        speed = get_ch("speed") or 0

        # Preserve exact extra fixture channels (Prism2/Rotation, Frost, Laser channels) excluding lamp control
        lamp_ch = int(prof.lamp["channel"]) if "channel" in prof.lamp else -1
        xy_chs = {
            prof.channels[r]
            for r in ("pan", "pan_fine", "tilt", "tilt_fine")
            if r in prof.channels
        }
        skip_chs = set(xy_chs)
        if not is_rgb_profile:
            for r in ("dimmer", "shutter"):
                if r in prof.channels:
                    skip_chs.add(prof.channels[r])
        extra_channels: dict[int, int] = {}
        for c1b, cval in resolved.items():
            if c1b in skip_chs or c1b == lamp_ch or cval is None:
                continue
            dmx_c = pl.start_address + c1b - 1
            if dmx_c in sca_curves:
                continue
            if is_rgb_profile or cval > 0:
                extra_channels[c1b] = int(cval)

        states[pl.id] = FixtureCueState(
            u=u,
            v=v,
            dimmer=dim,
            color_name=cname,
            beam_hex=chex,
            shutter=shutter,
            gobo=gobo if gobo else None,
            prism=prism if prism else None,
            prism_rot=prism_rot if prism_rot else None,
            focus=focus if focus else None,
            speed=speed,
            raw_dmx=True,
            extra_channels=extra_channels,
            motion=motion,
            motion_period=motion_period,
        )
    return states


def import_sunlite_light_data(
    light_data_dir: str | Path,
    venue: VenueConfig,
    profiles_dir: str | Path,
) -> list[SceneCue]:
    """Import Sunlite Suite 2 (.but + .sca + .ste) scenes, merging cross-group scenes by hotkey."""
    ld = Path(light_data_dir)
    pdir = Path(profiles_dir)
    if not ld.is_dir():
        raise FileNotFoundError(f"Папка Light_data не найдена: {ld}")

    profiles: dict[str, FixtureProfile] = {}
    for pl in venue.fixtures:
        if pl.profile_file not in profiles:
            profiles[pl.profile_file] = FixtureProfile.from_json(pdir / pl.profile_file)

    by_hotkey: dict[str, dict[str, FixtureCueState]] = {}
    hotkey_parts: dict[str, list[str]] = {}
    by_name: dict[str, dict[str, FixtureCueState]] = {}

    for group_dir in sorted(ld.iterdir()):
        if not group_dir.is_dir():
            continue
        page_range = _read_page_range(group_dir)
        for but_file in sorted(group_dir.glob("*.but")):
            if not _is_user_scene(but_file.stem):
                continue
            raw = but_file.read_bytes()
            if len(raw) < 70:
                continue

            states = _extract_but_states(but_file, page_range, venue, profiles)
            if not states:
                continue

            hk_byte = raw[38]
            hk = chr(hk_byte).lower() if 32 <= hk_byte < 127 else ""
            stem = but_file.stem.strip()

            if hk in SCENE_HOTKEYS:
                by_hotkey.setdefault(hk, {}).update(states)
                parts = hotkey_parts.setdefault(hk, [])
                if stem not in parts:
                    parts.append(stem)
            else:
                by_name.setdefault(stem, {}).update(states)

    cues: list[SceneCue] = []
    for hk in sorted(by_hotkey):
        label = " + ".join(hotkey_parts[hk][:3])
        cues.append(
            SceneCue(
                name=f"SL: {label}",
                kind="static",
                fade_time=0.35,
                hold_time=6.0,
                group="all",
                states=by_hotkey[hk],
                hotkey=hk,
            )
        )

    for name in sorted(by_name, key=lambda s: (0 if s == "Центр" else 1 if s == "lazer" else 2, s.lower())):
        cues.append(
            SceneCue(
                name=f"SL: {name}",
                kind="static",
                fade_time=0.35,
                hold_time=6.0,
                group="all",
                states=by_name[name],
            )
        )
    return cues


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    venue = VenueConfig.load(root / "config" / "venue.json")
    show_path = root / "config" / "show.json"
    ld = root / "Light_data"
    if not ld.is_dir():
        ld = Path("/home/ken/SL2006_clean/Light_data")

    sl_cues = import_sunlite_light_data(ld, venue, root / "config" / "profiles")
    existing = ShowBook.load(show_path)
    preserved = [c for c in existing.cues if not c.name.startswith("SL:")]

    # Keep numeric hotkeys [1..5], then preserved 3D/custom cues [6..7], then [M] and named SL scenes
    hk_num = [c for c in sl_cues if c.hotkey.isdigit()]
    hk_other = [c for c in sl_cues if c.hotkey and not c.hotkey.isdigit()]
    unkeyed = [c for c in sl_cues if not c.hotkey]
    cues = hk_num + preserved + hk_other + unkeyed

    book = ShowBook(cues=cues)
    book.save(show_path)
    print(f"Imported {len(cues)} Sunlite scenes -> {show_path}")
    for c in cues:
        hk = f"[{c.hotkey.upper()}] " if c.hotkey else "    "
        moving = sum(1 for st in c.states.values() if len(st.motion) >= 2)
        m_tag = f", moving={moving}" if moving else ""
        print(f"  {hk}{c.name:34s} ({len(c.states)} fixtures{m_tag})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
