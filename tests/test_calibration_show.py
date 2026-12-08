from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.calibration import CalibrationCorners
from core.dmx_engine import DMXEngine
from core.drivers.mock_driver import MockDriver
from core.path_player import evaluate_path_targets, fan_offsets, sample_polyline
from core.script_exporter import export_standalone_script
from models.scene import CuePlayer, ShowBook
from models.venue import VenueConfig
from ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parent.parent


class CalibrationMotionShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_4point_homography_and_bilinear_corners(self) -> None:
        cal = CalibrationCorners(
            p00=(10000, 12000),
            p10=(52000, 14000),
            p01=(8000, 48000),
            p11=(56000, 50000),
            mode="homography",
        )
        self.assertEqual(cal.map_uv(0.0, 0.0), (10000, 12000))
        self.assertEqual(cal.map_uv(1.0, 0.0), (52000, 14000))
        self.assertEqual(cal.map_uv(0.0, 1.0), (8000, 48000))
        self.assertEqual(cal.map_uv(1.0, 1.0), (56000, 50000))

        mid_h = cal.map_uv(0.5, 0.5)
        cal.mode = "bilinear"
        mid_b = cal.map_uv(0.5, 0.5)
        self.assertTrue(20000 < mid_h[0] < 40000)
        self.assertTrue(25000 < mid_b[1] < 38000)

    def test_3d_center_calibration_and_no_pan_whip_under_truss(self) -> None:
        cal = CalibrationCorners(z_m=5.0, pan_range_deg=540.0, tilt_range_deg=270.0)
        cal.calibrate_3d_point(
            fx_m=1.9, fy_m=5.25, tx_m=11.0, ty_m=5.25, mount="truss",
            measured_pan_u16=38000, measured_tilt_u16=48000,
        )
        self.assertEqual(cal.mode, "3d")
        p_c, t_c = cal.map_3d(1.9, 5.25, 11.0, 5.25, "truss", prev_pan_u16=38000, prev_tilt_u16=48000)
        self.assertAlmostEqual(p_c, 38000, delta=4)
        self.assertAlmostEqual(t_c, 48000, delta=4)

        # Sweep smoothly across the entire dancefloor (y = 1.0 -> 9.5): pan must move continuously with zero flips
        prev_p, prev_t = p_c, t_c
        for step in range(20):
            ty = 1.0 + step * 0.45
            np, nt = cal.map_3d(1.9, 5.25, 11.0, ty, "truss", prev_pan_u16=prev_p, prev_tilt_u16=prev_t)
            if step > 0:
                self.assertLess(abs(np - prev_p), 2000, f"Unexpected pan jump at ty={ty}: {prev_p} -> {np}")
            prev_p, prev_t = np, nt

        # 5-point calibration: center + 4 boundaries must hit every point exactly and stay strictly bounded
        cal.mark_point_calibrated("p00", 20000, 30000)
        cal.mark_point_calibrated("p10", 45000, 32000)
        cal.mark_point_calibrated("p01", 22000, 52000)
        cal.mark_point_calibrated("p11", 48000, 54000)
        self.assertTrue(cal.has_5pt())
        self.assertEqual(cal.map_5pt(0.5, 0.5), (38000, 48000))
        self.assertEqual(cal.map_5pt(0.0, 0.0), (20000, 30000))
        self.assertEqual(cal.map_5pt(1.0, 0.0), (45000, 32000))
        self.assertEqual(cal.map_5pt(0.0, 1.0), (22000, 52000))
        self.assertEqual(cal.map_5pt(1.0, 1.0), (48000, 54000))

    def test_path_player_wave_pingpong_and_fan(self) -> None:
        self.assertEqual(fan_offsets(3, 0.4), [-0.2, 0.0, 0.2])
        open_pts = [(0.0, 0.5), (1.0, 0.5)]
        # Ping-pong at t=1.5 should be halfway back at u=0.5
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

    def test_cues_crossfade_and_standalone_script_export(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock)
        mock.open()
        venue = VenueConfig.load(ROOT / "config/venue.json")
        venue.fixtures[0].calibration = CalibrationCorners(
            p00=(5000, 5000), p10=(60000, 5000), p01=(5000, 60000), p11=(60000, 60000)
        )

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

            # Verify CuePlayer crossfade interpolation at 50% fade
            player = CuePlayer()
            venue.fixtures[0].target_u = 0.0
            player.trigger(reloaded.cues[0], venue, win.canvas.stage_scene.fixtures_map, now_t=10.0)
            player.update(venue, win.canvas.stage_scene.fixtures_map, now_t=10.1)
            self.assertAlmostEqual(venue.fixtures[0].target_u, 0.1, places=3)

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

    def test_sunlite_raw_dmx_scenes_are_calibration_independent_and_preserve_3d_ik(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        book = ShowBook.load(ROOT / "config/show.json")
        cues_by_name = {c.name: c for c in book.cues}
        profiles_dir = ROOT / "config/profiles"

        # Dangerous lamp-kill/strike utility buttons must never be imported as show cues
        self.assertNotIn("SL: 0", cues_by_name)
        self.assertIn("SL: hayal + 2", cues_by_name)
        self.assertIn("SL: lazer", cues_by_name)

        def render_cue(v_cfg: VenueConfig, cue_name: str, dt: float = 2.0) -> bytearray:
            fx_map = {pl.id: pl.create_fixture(profiles_dir) for pl in v_cfg.fixtures}
            player = CuePlayer()
            cue = cues_by_name[cue_name]
            player.trigger(cue, v_cfg, fx_map, now_t=0.0)
            player.update(v_cfg, fx_map, now_t=dt)
            buf = bytearray(512)
            for fx in fx_map.values():
                fx.step_smoothing(1.0, now=dt)
                fx.write_dmx(buf, now=dt)
            return buf

        # 1. Exact Sunlite wire bytes on calibrated venue
        b_wals = render_cue(venue, "SL: wals + 1 + wals2", dt=2.0)
        # 7r_1 (@1): Pan=176, Tilt=50, Shutter(ch7)=255, Dimmer(ch8)=255
        self.assertEqual((b_wals[0], b_wals[1], b_wals[6], b_wals[7]), (176, 50, 255, 255))
        # 7r_2 (@17): Pan=6, Tilt=54 (mounted rotated 180 deg in hall)
        self.assertEqual((b_wals[16], b_wals[17]), (6, 54))
        # b250_1 (@401): Pan=8, Tilt=194; b250_3 (@437): Pan=0 (NOT 128!), Tilt=197
        self.assertEqual((b_wals[400], b_wals[401]), (8, 194))
        self.assertEqual((b_wals[436], b_wals[437]), (0, 197))
        # k_beam_3 (@236): Pan=0 (NOT 128!), Tilt=64, Lamp(ch18)=0 idle
        self.assertEqual((b_wals[235], b_wals[236], b_wals[235 + 17]), (0, 64, 0))

        # 2. disko2 [4]: Beam 250 shutter must be 255 OPEN (not blacked out by b0=0!)
        b_disko2 = render_cue(venue, "SL: Сцена 2 + 4 + disko2", dt=1.5)
        self.assertEqual((b_disko2[406], b_disko2[407]), (255, 255))

        # 3. hayal [2]: 7R & LT-380W explicit Pan=0 preserved (not turned into 128 center!)
        b_hayal = render_cue(venue, "SL: hayal + 2", dt=1.5)
        self.assertEqual((b_hayal[0], b_hayal[16], b_hayal[96], b_hayal[112]), (0, 0, 0, 0))

        # 4. Laser orta [M] (@161) & 7R wals2 prism rotation (ch15=193)
        b_orta = render_cue(venue, "SL: orta", dt=1.5)
        self.assertEqual(
            [b_orta[160 + i] for i in range(10)],
            [242, 48, 0, 10, 0, 0, 43, 85, 127, 20],
        )
        b_wals2 = render_cue(venue, "SL: wals2", dt=1.5)
        self.assertEqual((b_wals2[13], b_wals2[14]), (182, 193))

        # 5. Calibration independence: wiping floor_cal & flipping invert_pan produces IDENTICAL DMX bytes
        venue_uncal = VenueConfig.load(ROOT / "config/venue.json")
        for pl in venue_uncal.fixtures:
            pl.floor_cal = None
            pl.use_inverse_camera = False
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

        # 6. Switching from raw Sunlite cue (with extra_channels) to 3D IK cue clears overrides cleanly
        fx_map = {pl.id: pl.create_fixture(profiles_dir) for pl in venue.fixtures}
        player = CuePlayer()
        player.trigger(cues_by_name["SL: wals2"], venue, fx_map, now_t=0.0)
        player.update(venue, fx_map, now_t=1.5)
        self.assertTrue(fx_map["7r_1"].raw_wire_mode)
        self.assertEqual(fx_map["7r_1"].extra_channels.get(15), 193)

        player.trigger(cues_by_name["💫 Вальс 3D (Медленный)"], venue, fx_map, now_t=2.0)
        player.update(venue, fx_map, now_t=4.0)
        self.assertFalse(fx_map["7r_1"].raw_wire_mode)
        self.assertEqual(fx_map["7r_1"].extra_channels, {})
        self.assertFalse(fx_map["7r_1"].blanked)


if __name__ == "__main__":
    unittest.main()
