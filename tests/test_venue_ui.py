from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.dmx_engine import DMXEngine
from core.drivers.mock_driver import MockDriver
from models.venue import VenueConfig
from tools.dashard_dll import inspect_pe
from ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parent.parent


class VenueAndUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_venue_roundtrip_and_real_dashard_dll(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        self.assertEqual(len(venue.fixtures), 21)
        venue.background_image = r"plans\hall_plan.png"

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "venue.json"
            venue.save(out)
            reloaded = VenueConfig.load(out)

        self.assertEqual(reloaded.background_image, "plans/hall_plan.png")
        self.assertEqual(len(reloaded.fixtures), 21)

        dll = ROOT / "DasHard.dll"
        if dll.is_file():
            info = inspect_pe(dll)
            self.assertEqual(info["bits"], 32)
            self.assertIn("DasHardCommand", info["exports"])

    def test_main_window_real_sunlite_patch_lamp_strike_and_stress(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock)
        mock.open()
        venue = VenueConfig.load(ROOT / "config/venue.json")

        with tempfile.TemporaryDirectory() as tmp:
            venue_file = Path(tmp) / "venue.json"
            win = MainWindow(
                engine=engine,
                venue=venue,
                venue_path=venue_file,
                profiles_dir=ROOT / "config/profiles",
            )
            self.assertEqual(len(engine.fixtures()), 21)

            # Switch to Live Follow Spot, set red color + prism + gobo, and aim all heads
            win.mode_btn.setChecked(True)
            win._on_color_clicked("red", "#ff3b30")
            win.prism_spin.setValue(143)
            win.gobo_spin.setValue(17)
            win._on_aim_changed(0.25, 0.75)
            for _ in range(30):
                engine.tick(now=100.0)

            # 7R Beam #1 @ DMX 1: ch7=shutter(247), ch8=dimmer(255), ch9=red(11), ch11=gobo(17), ch14=prism(143)
            self.assertEqual(mock.last_frame[6], 247)
            self.assertEqual(mock.last_frame[7], 255)
            self.assertEqual(mock.last_frame[8], 11)
            self.assertEqual(mock.last_frame[10], 17)
            self.assertEqual(mock.last_frame[13], 143)
            # RGBW Wash @ DMX 161 (0-based 160): ch6=dimmer(255), ch7=shutter(127), ch8=red(255), ch9=green(0)
            self.assertEqual(mock.last_frame[160 + 5], 255)
            self.assertEqual(mock.last_frame[160 + 6], 127)
            self.assertEqual(mock.last_frame[160 + 7], 255)
            self.assertEqual(mock.last_frame[160 + 8], 0)

            # Toggle blackout + strike discharge lamps (20 discharge heads, 1 LED RGBW skipped)
            win.blackout_btn.setChecked(True)
            struck = engine.trigger_lamp("on", now=200.0)
            self.assertEqual(struck, 20)
            engine.tick(now=201.0)
            self.assertEqual(mock.last_frame[6], 0)          # Shutter closed under blackout
            self.assertEqual(mock.last_frame[7], 0)          # Dimmer 0 under blackout
            self.assertEqual(mock.last_frame[15], 202)       # 7R Beam ch16 = Lamp ON (202)
            self.assertEqual(mock.last_frame[96 + 15], 155)  # LT-380W ch16 = Lamp ON (155)
            self.assertEqual(mock.last_frame[199 + 17], 200) # K-Beam ch18 = Lamp ON (200)

            # After 5.0s pulse expires, lamp channels automatically return to idle (49 / 0)
            engine.tick(now=205.5)
            self.assertEqual(mock.last_frame[15], 49)
            self.assertEqual(mock.last_frame[96 + 15], 49)
            self.assertEqual(mock.last_frame[199 + 17], 0)

            # Stress test: 5000 continuous frames with live path animation
            win.blackout_btn.setChecked(False)
            win._on_path_drawn([(0.1, 0.2), (0.9, 0.2), (0.8, 0.8), (0.2, 0.8)])
            for step in range(5000):
                engine.tick(now=300.0 + step * 0.025)
            self.assertEqual(len(mock.last_frame), 512)

            win._save_venue()
            self.assertTrue(venue_file.is_file())
            win.close()
        mock.close()


if __name__ == "__main__":
    unittest.main()
