from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

from core.app_paths import ensure_user_config_seeded
from core.audio_reactor import AudioAnalyzer, AudioSettings, DEFAULT_SAMPLE_RATE
from core.dmx_engine import DMXEngine
from core.drivers.mock_driver import MockDriver
from models.scene import CuePlayer, FixtureCueState, SceneCue
from models.venue import FixturePlacement, VenueConfig


class AppPathsUpdateSafetyTests(unittest.TestCase):
    def test_seed_copies_defaults_once_and_never_overwrites_user_data(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bundled = root / "bundled_config"
            (bundled / "profiles").mkdir(parents=True)
            (bundled / "venue.json").write_text('{"name":"Default"}', encoding="utf-8")
            (bundled / "show.json").write_text('{"cues":[]}', encoding="utf-8")
            (bundled / "hotkeys.json").write_text('{"flash":"f"}', encoding="utf-8")
            (bundled / "profiles" / "beam.json").write_text('{"name":"Beam"}', encoding="utf-8")

            user_dir = root / "appdata_dmxcanvas"
            ensure_user_config_seeded(target_dir=user_dir, bundled_config_dir=bundled)

            self.assertEqual((user_dir / "venue.json").read_text(encoding="utf-8"), '{"name":"Default"}')
            self.assertTrue((user_dir / "profiles" / "beam.json").is_file())

            # Simulate user calibrating fixtures and customizing hotkeys
            (user_dir / "venue.json").write_text('{"name":"MyCalibratedHall"}', encoding="utf-8")
            (user_dir / "hotkeys.json").write_text('{"flash":"x"}', encoding="utf-8")

            # Simulate app update shipping new bundled defaults + a new profile
            (bundled / "venue.json").write_text('{"name":"NewReleaseDefault"}', encoding="utf-8")
            (bundled / "profiles" / "new_spot.json").write_text('{"name":"Spot"}', encoding="utf-8")

            ensure_user_config_seeded(target_dir=user_dir, bundled_config_dir=bundled)

            # User calibrations & hotkeys must survive untouched, while new profile is added
            self.assertEqual((user_dir / "venue.json").read_text(encoding="utf-8"), '{"name":"MyCalibratedHall"}')
            self.assertEqual((user_dir / "hotkeys.json").read_text(encoding="utf-8"), '{"flash":"x"}')
            self.assertTrue((user_dir / "profiles" / "new_spot.json").is_file())


class AudioAnalyzerTests(unittest.TestCase):
    def test_detects_120_bpm_kick_and_respects_noise_gate(self) -> None:
        sr = DEFAULT_SAMPLE_RATE
        settings = AudioSettings(agc_enabled=False, gain=1.0, beat_threshold=0.30, noise_gate=0.05, cooldown_ms=250)
        an = AudioAnalyzer(settings, sample_rate=sr)

        # Feed 4 seconds of clean 120 BPM (0.5 s period) 70 Hz kick pulses
        block = 1024
        t = 0.0
        n_blocks = int(4.0 * sr / block)
        saw_active = False
        for b in range(n_blocks):
            kick = []
            for i in range(block):
                ts = (b * block + i) / sr
                phase = ts % 0.5
                kick.append(0.8 * math.exp(-phase * 18.0) * math.sin(2.0 * math.pi * 70.0 * phase))
            frame = an.feed(kick, now_t=t)
            if not frame.is_silent:
                saw_active = True
            t += block / sr

        self.assertGreaterEqual(frame.beat_count, 5)
        self.assertAlmostEqual(frame.bpm, 120.0, delta=12.0)
        self.assertTrue(saw_active)

        # Now feed pure silence -> noise gate must flag silence and not fire new beats
        prev_beats = frame.beat_count
        silence = [0.0] * block
        for _ in range(10):
            frame = an.feed(silence, now_t=t)
            t += block / sr
        self.assertTrue(frame.is_silent)
        self.assertEqual(frame.beat_count, prev_beats)

    def test_audio_settings_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "audio.json"
            s = AudioSettings(beat_threshold=0.58, noise_gate=0.14, bass_high_hz=180.0, react_color=True, color_every_beats=8)
            s.save(p)
            loaded = AudioSettings.load(p)
            self.assertAlmostEqual(loaded.beat_threshold, 0.58, places=4)
            self.assertAlmostEqual(loaded.noise_gate, 0.14, places=4)
            self.assertAlmostEqual(loaded.bass_high_hz, 180.0, places=4)
            self.assertTrue(loaded.react_color)
            self.assertEqual(loaded.color_every_beats, 8)

    def test_cue_player_speed_scale_accumulates_smoothly(self) -> None:
        venue = VenueConfig(
            fixtures=[
                FixturePlacement(
                    id="f1", name="F1", profile_file="generic_beam_16ch.json", start_address=1, x_m=1.0, y_m=1.0
                )
            ]
        )
        profiles_dir = Path(__file__).resolve().parent.parent / "config" / "profiles"
        fx = venue.fixtures[0].create_fixture(profiles_dir, venue.front_edge, venue.width_m, venue.depth_m)
        fx_map = {"f1": fx}
        cue = SceneCue(
            name="Wave",
            fade_time=0.0,
            states={
                "f1": FixtureCueState(
                    u=0.0,
                    v=0.5,
                    motion=[[0.0, 0.5, 255], [1.0, 0.5, 255]],
                    motion_period=2.0,
                )
            },
        )
        player = CuePlayer()
        player.trigger(cue, venue, fx_map, now_t=10.0)
        # 0.25 s at 2.0x speed = 0.5 s motion time -> 50% of first segment -> u = 0.5
        player.update(venue, fx_map, now_t=10.25, speed_scale=2.0)
        self.assertAlmostEqual(venue.fixtures[0].target_u, 0.5, places=3)
        # 0.25 s at 0.0x speed -> stays at 0.5 without jumping backward
        player.update(venue, fx_map, now_t=10.50, speed_scale=0.0)
        self.assertAlmostEqual(venue.fixtures[0].target_u, 0.5, places=3)


class AudioPanelQtSmokeTests(unittest.TestCase):
    def test_audio_tab_renders_and_runs_test_beat(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        repo = Path(__file__).resolve().parent.parent
        venue_path = repo / "config" / "venue.json"
        venue = VenueConfig.load(venue_path)
        engine = DMXEngine(driver=MockDriver())
        engine.start()
        try:
            win = MainWindow(engine=engine, venue=venue, venue_path=venue_path, profiles_dir=repo / "config" / "profiles")
            self.assertEqual(win.main_tabs.count(), 4)
            self.assertEqual(win.main_tabs.tabText(0), "Сцены")
            self.assertEqual(win.main_tabs.tabText(2), "Аудио")
            self.assertEqual(win.main_tabs.tabText(3), "Настройки")
            win.main_tabs.setCurrentIndex(2)
            ok = win.audio_panel.set_audio_active(True, force_test=True)
            self.assertTrue(ok)
            app.processEvents()
            win.audio_panel.set_audio_active(False)
            win.close()
        finally:
            engine.stop()


if __name__ == "__main__":
    unittest.main()
