from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock as umock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.dmx_engine import DMXEngine
from core.drivers.lshard_driver import LsHardDriver
from core.drivers.mock_driver import MockDriver
from core.path_player import evaluate_path_targets, fan_offsets, sample_polyline
from core.script_exporter import export_standalone_script
from models.scene import CuePlayer, FixtureCueState, SceneCue, ShowBook
from models.venue import VenueConfig
from tools.import_sunlite_scenes import import_sunlite_light_data
from ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parent.parent


class CalibrationMotionShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_path_player_wave_pingpong_and_fan(self) -> None:
        self.assertEqual(fan_offsets(3, 0.4), [-0.2, 0.0, 0.2])
        open_pts = [(0.0, 0.5), (1.0, 0.5)]
        u, v = sample_polyline(open_pts, 1.5, closed=False)
        self.assertAlmostEqual(u, 0.5, places=3)
        self.assertAlmostEqual(v, 0.5, places=3)

        targets = evaluate_path_targets(
            [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)],
            count=4,
            elapsed_s=1.0,
            bpm=60.0,
            closed=True,
            phase_spread=0.5,
        )
        self.assertEqual(len(targets), 4)
        self.assertNotEqual(targets[0], targets[1])

    def test_cues_3d_z_crossfade_dp_chase_and_standalone_script_export(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock)
        mock.open()
        venue = VenueConfig.load(ROOT / "config/venue.json")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            win = MainWindow(
                engine=engine,
                venue=venue,
                venue_path=tmp_dir / "venue.json",
                profiles_dir=ROOT / "config/profiles",
                show_path=tmp_dir / "show.json",
            )
            win._on_aim_changed(0.2, 0.3)
            win.fade_spin.setValue(0.2)
            win.hold_spin.setValue(0.08)
            c1 = win._save_static_cue(name="Intro")
            self.assertIsNotNone(c1)

            win._on_path_drawn([(0.2, 0.2), (0.8, 0.5), (0.3, 0.8)])
            c2 = win._save_chase_cue(name="Wave")
            self.assertIsNotNone(c2)

            reloaded = ShowBook.load(tmp_dir / "show.json")
            self.assertEqual(len(reloaded.cues), 2)

            # Verify 3D Z crossfade never drops Z to 0.0 mid-transition
            player = CuePlayer()
            fid0 = venue.fixtures[0].id
            venue.fixtures[0].target_u = 0.0
            venue.fixtures[0].target_z = 2.0
            cue_z = SceneCue(
                name="Aerial",
                fade_time=1.0,
                hold_time=0.1,
                states={fid0: FixtureCueState(u=0.4, v=0.5, z_m=4.0)},
            )
            player.trigger(cue_z, venue, win.canvas.stage_scene.fixtures_map, now_t=10.0)
            player.update(venue, win.canvas.stage_scene.fixtures_map, now_t=10.0)
            self.assertAlmostEqual(venue.fixtures[0].target_z, 2.0, places=3)
            player.update(venue, win.canvas.stage_scene.fixtures_map, now_t=10.5)
            self.assertAlmostEqual(venue.fixtures[0].target_u, 0.2, places=3)
            self.assertAlmostEqual(venue.fixtures[0].target_z, 3.0, places=3)

            # Saved closed chase smoothly updates fixture targets through per-frame IK
            player.trigger(reloaded.cues[1], venue, win.canvas.stage_scene.fixtures_map, now_t=20.0)
            player.update(venue, win.canvas.stage_scene.fixtures_map, now_t=20.25)
            u_start = venue.fixtures[0].target_u
            player.update(venue, win.canvas.stage_scene.fixtures_map, now_t=20.75)
            self.assertNotAlmostEqual(venue.fixtures[0].target_u, u_start, places=3)

            # Export standalone Python script and execute it end-to-end
            script_path = export_standalone_script(
                tmp_dir / "exported_show.py",
                venue=venue,
                cues=reloaded,
                profiles_dir=ROOT / "config/profiles",
            )
            res = subprocess.run(
                [sys.executable, str(script_path), "--driver", "mock"],
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            win.close()
        mock.close()

    def test_sunlite_importer_and_lshard_driver_wrapper(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        profiles_dir = ROOT / "config/profiles"
        light_data = ROOT / "Light_data"
        if light_data.is_dir():
            imported = import_sunlite_light_data(light_data, venue, profiles_dir)
            names = {c.name for c in imported}
            self.assertIn("SL: orta", names)
            self.assertNotIn("SL: 0", names)

        # Verify LsHardDriver open/send/close & process cwd restoration with mocked CDLL
        orig_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            fake_lib_path = tdir / "libLsHardDevKit.so.1"
            fake_lib_path.write_bytes(b"fake")
            (tdir / "napDb").write_bytes(b"db")

            fake_cdll = umock.MagicMock()
            fake_cdll.DHDK_enumerate.return_value = True
            fake_cdll.DHDK_getDeviceCount.return_value = 1
            fake_cdll.DHDK_getDevice.return_value = 77
            fake_cdll.DHDK_openDevice.return_value = True
            fake_cdll.DHDK_getDmxUniverseCount.return_value = 1
            fake_cdll.DHDK_getDmxUniverse.return_value = 99
            fake_cdll.DHDK_configureDmxUniverse.return_value = True

            drv = LsHardDriver(dll_path=fake_lib_path)
            with umock.patch.object(drv, "_load_lib", return_value=(fake_cdll, tdir)):
                drv.open()
                self.assertEqual(os.getcwd(), orig_cwd)
                drv.send(bytearray(512))
                fake_cdll.DHDK_sendDmx.assert_called_once()
                drv.close()
                fake_cdll.DHDK_closeDevice.assert_called_once_with(77)
                fake_cdll.DHDK_deinit.assert_called_once()

    def test_sunlite_raw_dmx_scenes_are_calibration_independent_and_preserve_3d_ik(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        book = ShowBook.load(ROOT / "config/show.json")
        cues_by_name = {c.name: c for c in book.cues}
        profiles_dir = ROOT / "config/profiles"

        self.assertNotIn("SL: 0", cues_by_name)
        self.assertIn("SL: hayal + 2", cues_by_name)
        self.assertIn("SL: lazer", cues_by_name)

        def render_cue(v_cfg: VenueConfig, cue_name: str, dt: float = 2.0) -> bytearray:
            fx_map = {
                pl.id: pl.create_fixture(profiles_dir, v_cfg.front_edge, v_cfg.width_m, v_cfg.depth_m)
                for pl in v_cfg.fixtures
            }
            player = CuePlayer()
            cue = cues_by_name[cue_name]
            player.trigger(cue, v_cfg, fx_map, now_t=0.0)
            player.update(v_cfg, fx_map, now_t=dt)
            buf = bytearray(512)
            for fx in fx_map.values():
                fx.step_smoothing(1.0, now=dt)
                fx.write_dmx(buf, now=dt)
            return buf

        b_wals = render_cue(venue, "SL: wals + 1 + wals2", dt=2.0)
        self.assertEqual((b_wals[0], b_wals[1], b_wals[6], b_wals[7]), (176, 50, 255, 255))
        self.assertEqual((b_wals[16], b_wals[17]), (6, 54))
        self.assertEqual((b_wals[400], b_wals[401]), (8, 194))
        self.assertEqual((b_wals[436], b_wals[437]), (0, 197))
        self.assertEqual((b_wals[235], b_wals[236], b_wals[235 + 17]), (0, 64, 0))

        b_disko2 = render_cue(venue, "SL: Сцена 2 + 4 + disko2", dt=1.5)
        self.assertEqual((b_disko2[406], b_disko2[407]), (255, 255))

        b_hayal = render_cue(venue, "SL: hayal + 2", dt=1.5)
        self.assertEqual((b_hayal[0], b_hayal[16], b_hayal[96], b_hayal[112]), (0, 0, 0, 0))

        b_orta = render_cue(venue, "SL: orta", dt=1.5)
        self.assertEqual([b_orta[160 + i] for i in range(10)], [242, 48, 0, 10, 0, 0, 43, 85, 127, 20])
        b_wals2 = render_cue(venue, "SL: wals2", dt=1.5)
        self.assertEqual((b_wals2[13], b_wals2[14]), (182, 193))

        # Calibration independence: wiping floor_cal & flipping invert_pan produces IDENTICAL DMX bytes
        venue_uncal = VenueConfig.load(ROOT / "config/venue.json")
        for pl in venue_uncal.fixtures:
            pl.floor_cal = None
            pl.invert_pan = True
            pl.invert_tilt = True
        for sl_name in ("SL: wals + 1 + wals2", "SL: hayal + 2", "SL: Сцена 2 + 4 + disko2", "SL: orta", "SL: lazer"):
            b_cal = render_cue(venue, sl_name, dt=1.5)
            b_unc = render_cue(venue_uncal, sl_name, dt=1.5)
            cue_states = cues_by_name[sl_name].states
            for pl in venue.fixtures:
                if pl.id not in cue_states:
                    continue
                cnt = 18 if "250" in pl.profile_file or "330" in pl.profile_file else (17 if "rgbw" in pl.profile_file else 16)
                s0 = pl.start_address - 1
                self.assertEqual(b_cal[s0 : s0 + cnt], b_unc[s0 : s0 + cnt], f"{sl_name} / {pl.id}")

        fx_map = {
            pl.id: pl.create_fixture(profiles_dir, venue.front_edge, venue.width_m, venue.depth_m)
            for pl in venue.fixtures
        }
        player = CuePlayer()
        player.trigger(cues_by_name["SL: wals2"], venue, fx_map, now_t=0.0)
        player.update(venue, fx_map, now_t=1.5)
        self.assertTrue(fx_map["7r_1"].raw_wire_mode)
        self.assertEqual(fx_map["7r_1"].extra_channels.get(15), 193)

        # Copy-on-write dict check: mutating role never mutates old dict reference in-place
        old_extra_ref = fx_map["7r_1"].extra_channels
        fx_map["7r_1"].set_prism_mode(None)
        self.assertIn(15, old_extra_ref)
        self.assertNotIn(15, fx_map["7r_1"].extra_channels)

        player.trigger(cues_by_name["💫 Вальс 3D (Медленный)"], venue, fx_map, now_t=2.0)
        player.update(venue, fx_map, now_t=4.0)
        self.assertFalse(fx_map["7r_1"].raw_wire_mode)
        self.assertEqual(fx_map["7r_1"].extra_channels, {})
        self.assertFalse(fx_map["7r_1"].blanked)


if __name__ == "__main__":
    unittest.main()
