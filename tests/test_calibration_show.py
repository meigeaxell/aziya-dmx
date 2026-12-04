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


if __name__ == "__main__":
    unittest.main()
