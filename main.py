from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

from core.app_paths import bundle_root, ensure_user_config_seeded, resource_path
from core.dmx_engine import DMXEngine
from core.drivers.artnet_driver import ArtNetDriver
from core.drivers.base import BaseDMXDriver
from core.drivers.dashard_win32 import DasHardDriver
from core.drivers.lshard_driver import LsHardDriver
from core.drivers.mock_driver import MockDriver
from models.fixture import U16_CENTER, Fixture, FixtureProfile
from models.venue import VenueConfig

ROOT_DIR = bundle_root()


def _resolve_profiles_dir(venue_file: Path) -> Path:
    local_profiles = venue_file.parent / "profiles"
    if local_profiles.is_dir() and any(local_profiles.glob("*.json")):
        return local_profiles.resolve()
    return resource_path("config/profiles").resolve()


def create_driver(kind: str, artnet_host: str, artnet_universe: int) -> BaseDMXDriver:
    if kind == "auto":
        kind = "lshard"
    if kind == "mock":
        return MockDriver()
    if kind == "artnet":
        return ArtNetDriver(host=artnet_host, universe=artnet_universe)
    if kind == "lshard":
        return LsHardDriver(universe=artnet_universe)
    if kind == "dashard":
        return DasHardDriver()
    raise ValueError(f"Unknown driver: {kind}")


def start_engine_with_fallback(
    driver: BaseDMXDriver,
    artnet_host: str,
    universe: int,
    try_dashard_fallback: bool = False,
) -> DMXEngine:
    engine = DMXEngine(driver=driver)
    try:
        engine.start()
        return engine
    except (FileNotFoundError, RuntimeError, OSError) as exc:
        if not isinstance(driver, (LsHardDriver, DasHardDriver)):
            raise
        print(f"[WARN] {driver.__class__.__name__} unavailable ({exc})")
        if try_dashard_fallback and isinstance(driver, LsHardDriver) and sys.platform == "win32":
            try:
                dh_engine = DMXEngine(driver=DasHardDriver())
                dh_engine.start()
                print("[INFO] Connected to SIUDI via DasHardDriver fallback.")
                return dh_engine
            except (FileNotFoundError, RuntimeError, OSError) as dh_exc:
                print(f"[WARN] DasHardDriver unavailable ({dh_exc})")
        print(f"[WARN] Falling back to Art-Net {artnet_host}:6454")
        fallback = DMXEngine(driver=ArtNetDriver(host=artnet_host, universe=universe))
        fallback.start()
        return fallback


def run_demo(engine: DMXEngine, seconds: float) -> None:
    profile = FixtureProfile.from_json(resource_path("config/profiles/generic_beam_16ch.json"))
    left = Fixture("head_1", "Beam Left", profile, start_address=1, group="left")
    right = Fixture("head_2", "Beam Right", profile, start_address=17, group="right", invert_pan=True)
    for fx in (left, right):
        fx.dimmer = 255
        fx.set_color_name("cyan")
        engine.add_fixture(fx)

    print(f"DMXEngine started at {engine.fps:.0f} Hz via {engine.driver.__class__.__name__} ({seconds:.1f}s demo)")
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < seconds:
            t = time.monotonic() - t0
            pan = int(U16_CENTER + math.sin(t * 2.0) * 16000)
            tilt = int(U16_CENTER + math.cos(t * 2.0) * 10000)
            left.set_aim_u16(pan, tilt)
            right.set_aim_u16(pan, tilt)
            time.sleep(0.025)
    finally:
        engine.stop()
        print("DMXEngine stopped cleanly.")


def run_show_headless(
    engine: DMXEngine,
    venue_file: Path,
    show_file: Path,
    loop: bool = False,
) -> int:
    from models.scene import CuePlayer, ShowBook

    venue = VenueConfig.load(venue_file)
    profiles_dir = _resolve_profiles_dir(venue_file)
    book = ShowBook.load(show_file)
    fx_map = {}
    for pl in venue.fixtures:
        fx = pl.create_fixture(profiles_dir, venue.front_edge, venue.width_m, venue.depth_m)
        engine.add_fixture(fx)
        fx_map[pl.id] = fx
    player = CuePlayer()
    try:
        while book.cues:
            for cue in book.cues:
                t0 = time.monotonic()
                player.trigger(cue, venue, fx_map, t0)
                while time.monotonic() - t0 < cue.hold_time:
                    player.update(venue, fx_map, time.monotonic())
                    time.sleep(0.025)
            if not loop:
                break
        return 0
    finally:
        engine.stop()


def run_gui(engine: DMXEngine, venue_file: Path, use_theme: bool = True) -> int:
    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    venue = VenueConfig.load(venue_file) if venue_file.is_file() else VenueConfig()
    profiles_dir = _resolve_profiles_dir(venue_file)
    app = QApplication(sys.argv)
    if use_theme:
        from ui.dmx_theme import apply_theme
        apply_theme(app)
    win = MainWindow(engine=engine, venue=venue, venue_path=venue_file, profiles_dir=profiles_dir)
    win.show()
    try:
        return app.exec()
    finally:
        engine.stop()


def _ensure_linux_lshard_env() -> None:
    if sys.platform == "win32":
        return
    lib_dir = ROOT_DIR / "LsHardDevKit" / "LsHardDevKit" / "bin" / "linux64"
    if not (lib_dir / "libLsHardDevKit.so.1").is_file():
        return
    ld = os.environ.get("LD_LIBRARY_PATH", "")
    if str(lib_dir) not in ld.split(":"):
        os.environ["LD_LIBRARY_PATH"] = f"{lib_dir}:{ld}" if ld else str(lib_dir)
        os.execv(sys.executable, [sys.executable, *sys.argv])


def main() -> int:
    _ensure_linux_lshard_env()
    parser = argparse.ArgumentParser(description="2D DMX Canvas Controller")
    parser.add_argument("--driver", choices=("auto", "lshard", "mock", "artnet", "dashard"), default="auto")
    parser.add_argument("--artnet-host", default="127.0.0.1")
    parser.add_argument("--universe", type=int, default=0)
    parser.add_argument("--venue", default="", help="Path to venue.json (defaults to persistent user config)")
    parser.add_argument("--demo", type=float, default=0.0, help="Run headless motion demo for N seconds instead of GUI")
    parser.add_argument("--play-show", default="", help="Play show.json headlessly via real DMXEngine without GUI")
    parser.add_argument("--loop", action="store_true", help="Loop headless --play-show indefinitely")
    parser.add_argument("--ui-demo", action="store_true", help="Launch dark studio theme & widgets preview")
    parser.add_argument("--theme", action="store_true", default=True, help="Apply dark studio theme (default: enabled)")
    parser.add_argument("--no-theme", dest="theme", action="store_false", help="Disable dark studio theme")
    args = parser.parse_args()

    if args.ui_demo:
        from ui.dmx_theme import run_theme_demo
        return run_theme_demo()

    if args.venue:
        venue_path = Path(args.venue).resolve()
    else:
        cfg_dir = ensure_user_config_seeded()
        venue_path = (cfg_dir / "venue.json").resolve()
    driver = create_driver(args.driver, args.artnet_host, args.universe)
    engine = start_engine_with_fallback(
        driver, args.artnet_host, args.universe, try_dashard_fallback=(args.driver == "auto")
    )
    if args.demo > 0:
        run_demo(engine, args.demo)
        return 0
    if args.play_show:
        return run_show_headless(engine, venue_path, Path(args.play_show).resolve(), loop=args.loop)
    return run_gui(engine, venue_path, use_theme=args.theme)


if __name__ == "__main__":
    raise SystemExit(main())
