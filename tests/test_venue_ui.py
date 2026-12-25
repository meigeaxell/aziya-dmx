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
        self.assertEqual(len(venue.fixtures), 19)
        venue.background_image = r"plans\hall_plan.png"

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "venue.json"
            venue.save(out)
            reloaded = VenueConfig.load(out)

        self.assertEqual(reloaded.background_image, "plans/hall_plan.png")
        self.assertEqual(len(reloaded.fixtures), 19)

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
            self.assertEqual(len(engine.fixtures()), 19)

            # Switch to Live Follow Spot, set red color + prism + gobo, and aim all heads
            win.mode_btn.setChecked(True)
            win._on_color_clicked("red", "#ff3b30")
            win.prism_spin.setValue(143)
            win.gobo_spin.setValue(17)
            win._on_aim_changed(0.25, 0.75)
            for _ in range(30):
                engine.tick(now=100.0)

            # 7R Beam #1 @ DMX 1: ch7=shutter(255), ch8=dimmer(255), ch9=red(11), ch11=gobo(17), ch14=prism(143)
            self.assertEqual(mock.last_frame[6], 255)
            self.assertEqual(mock.last_frame[7], 255)
            self.assertEqual(mock.last_frame[8], 11)
            self.assertEqual(mock.last_frame[10], 17)
            self.assertEqual(mock.last_frame[13], 143)
            # Laser @ DMX 161 (0-based 160) stays OFF on startup until explicitly toggled
            self.assertEqual(mock.last_frame[160 + 5], 0)
            self.assertEqual(mock.last_frame[160 + 6], 0)
            self.assertEqual(mock.last_frame[160 + 7], 0)
            self.assertEqual(mock.last_frame[160 + 8], 0)

            # Toggle blackout + strike discharge lamps (18 discharge heads, 1 Laser skipped)
            win._on_blackout_toggled(True)
            struck = engine.trigger_lamp("on", now=200.0)
            self.assertEqual(struck, 18)
            engine.tick(now=201.0)
            self.assertEqual(mock.last_frame[6], 0)          # Shutter closed under blackout
            self.assertEqual(mock.last_frame[7], 0)          # Dimmer 0 under blackout
            self.assertEqual(mock.last_frame[15], 202)       # 7R Beam ch16 = Lamp ON (202)
            self.assertEqual(mock.last_frame[96 + 15], 155)  # LT-380W ch16 = Lamp ON (155)
            self.assertEqual(mock.last_frame[235 + 17], 200) # K-Beam #3 ch18 = Lamp ON (200)

            # After 5.0s pulse expires, lamp channels automatically return to idle (49 / 0)
            engine.tick(now=205.5)
            self.assertEqual(mock.last_frame[15], 49)
            self.assertEqual(mock.last_frame[96 + 15], 0)
            self.assertEqual(mock.last_frame[235 + 17], 0)

            # Stress test: 5000 continuous frames with live path animation
            win._on_blackout_toggled(False)
            win._on_path_drawn([(0.1, 0.2), (0.9, 0.2), (0.8, 0.8), (0.2, 0.8)])
            for step in range(5000):
                engine.tick(now=300.0 + step * 0.025)
            self.assertEqual(len(mock.last_frame), 512)

            self.assertEqual(win.main_tabs.count(), 4)
            self.assertEqual(win.main_tabs.tabText(0), "Сцены")
            self.assertEqual(win.main_tabs.tabText(3), "Настройки")
            self.assertEqual(win.side_tabs.count(), 2)
            self.assertFalse(hasattr(win, "blackout_btn"))
            # Scenes tab is now index 0 (first & primary)
            win.main_tabs.setCurrentIndex(0)
            win.flash_btn.setChecked(True)
            self.assertIsNotNone(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[0].id].shutter)
            win._on_sunlite_init()
            self.assertFalse(win.flash_btn.isChecked())
            self.assertIsNone(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[0].id].shutter)
            # Toggle shutter closed -> open
            win.shutter_toggle_btn.click()
            self.assertFalse(win.shutter_toggle_btn.isChecked())
            self.assertEqual(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[0].id].shutter, 0)
            win.shutter_toggle_btn.click()
            self.assertTrue(win.shutter_toggle_btn.isChecked())
            self.assertIsNone(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[0].id].shutter)
            # Toggle gobo & prism on/off
            win._gobo_toggle_btns[0][1].click()
            self.assertEqual(win.gobo_spin.value(), 10)
            win._gobo_toggle_btns[0][1].click()
            self.assertEqual(win.gobo_spin.value(), -1)
            win._prism_toggle_btns[0][1].click()
            self.assertEqual(win.prism_spin.value(), 143)
            win._prism_toggle_btns[0][1].click()
            self.assertEqual(win.prism_spin.value(), -1)
            # Assign hotkey to a Sunlite pad button
            win._assign_button_hotkey("shutter", "f")
            self.assertIn("[F]", win.shutter_toggle_btn.text())
            self.assertTrue(win.hotkeys_path.is_file())
            win.main_tabs.setCurrentIndex(1)
            # Test floor/truss mount + selection-scoped commands
            win.mount_combo.setCurrentIndex(1)  # floor
            self.assertEqual(win.venue.fixtures[0].mount, "floor")
            win.canvas.select_fixture_id(win.venue.fixtures[0].id)
            win._on_dimmer_changed(100)
            self.assertEqual(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[0].id].dimmer, 100)
            self.assertEqual(win.canvas.stage_scene.fixtures_map[win.venue.fixtures[1].id].dimmer, 0)
            win.canvas.select_fixture_id(None)

            # Test motion keyframes playback in CuePlayer
            cue = win._save_static_cue("Test Hotkey")
            assert cue is not None
            cue.hotkey = "5"
            cue.states[win.venue.fixtures[0].id].motion = [[0.1, 0.2, 200.0], [0.9, 0.8, 255.0]]
            cue.states[win.venue.fixtures[0].id].motion_period = 2.0
            win.show_book.save(win.show_path)
            win._refresh_cue_list()
            self.assertIn("[5]", win.cue_list.item(win.cue_list.count() - 1).text())
            win.cue_player.trigger(cue, win.venue, win.canvas.stage_scene.fixtures_map, 0.0)
            win.cue_player.update(win.venue, win.canvas.stage_scene.fixtures_map, 1.0)
            u1 = win.venue.fixtures[0].target_u
            win.cue_player.update(win.venue, win.canvas.stage_scene.fixtures_map, 2.0)
            self.assertNotAlmostEqual(u1, win.venue.fixtures[0].target_u, places=2)

            # Test profile filter on canvas
            idx_7r = win.profile_filter_combo.findData("7r_beam_16ch.json")
            self.assertGreater(idx_7r, 0)
            win.profile_filter_combo.setCurrentIndex(idx_7r)
            vis_count = sum(1 for item in win.canvas._items.values() if item.isVisible())
            self.assertEqual(vis_count, 4)
            win.profile_filter_combo.setCurrentIndex(0)

            # Test independent multi-track paths saved into ONE cue
            win._stop_motion()
            win.canvas.select_fixture_id(win.venue.fixtures[0].id)
            win._on_path_drawn([(0.1, 0.1), (0.3, 0.3)])
            win.canvas.select_fixture_id(win.venue.fixtures[1].id)
            win._on_path_drawn([(0.7, 0.7), (0.9, 0.9)])
            self.assertEqual(len(win._motion_tracks), 2)
            multi_cue = win._save_static_cue("Multi Path Cue")
            assert multi_cue is not None
            self.assertEqual(len(multi_cue.states[win.venue.fixtures[0].id].motion), 32)
            self.assertEqual(len(multi_cue.states[win.venue.fixtures[1].id].motion), 32)
            self.assertEqual(len(multi_cue.states[win.venue.fixtures[2].id].motion), 0)
            win.canvas.select_fixture_id(None)

            # Test stage orientation affects uncalibrated truss Pan/Tilt but leaves floor fixture unchanged
            truss_pl = win.venue.fixtures[4]
            floor_pl = win.venue.fixtures[0]
            self.assertEqual(truss_pl.mount, "truss")
            self.assertEqual(floor_pl.mount, "floor")
            uncal_truss = type(truss_pl).from_dict(truss_pl.to_dict())
            uncal_truss.floor_cal = None
            uncal_floor = type(floor_pl).from_dict(floor_pl.to_dict())
            uncal_floor.floor_cal = None
            self.assertNotEqual(uncal_truss.aim_uv_to_u16(0.2, 0.8, "top"), uncal_truss.aim_uv_to_u16(0.2, 0.8, "bottom"))
            self.assertEqual(uncal_floor.aim_uv_to_u16(0.2, 0.8, "top"), uncal_floor.aim_uv_to_u16(0.2, 0.8, "bottom"))
            if truss_pl.floor_cal is not None:
                # Calibrated fixtures use physical 3D IK, independent of stage_orientation label
                self.assertEqual(truss_pl.aim_uv_to_u16(0.2, 0.8, "top"), truss_pl.aim_uv_to_u16(0.2, 0.8, "bottom"))

            win._save_venue()
            self.assertTrue(venue_file.is_file())
            win.close()
        mock.close()

    def test_live_pad_colors_matched_flash_and_per_profile_gobos_prisms(self) -> None:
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
                show_path=ROOT / "config/show.json",
            )
            win.main_tabs.setCurrentIndex(0)

            # Trigger SL: Центр first (which sets raw_dmx + extra_channels on all 19 fixtures)
            # to prove live pad buttons override active Sunlite scene extra_channels immediately!
            centr_idx = next(i for i, c in enumerate(win.show_book.cues) if c.name == "SL: Центр")
            win._trigger_cue_index(centr_idx)
            win._on_frame_tick()

            # 1. Matched Blue & Yellow across all 4 moving-head models (Sunlite KEY d & KEY s)
            win._on_color_clicked("blue", "#0a84ff")
            engine.tick(now=10.0)
            # 7R(@1 ch9=51), LT-380W(@97 ch9=32), Beam18(@236 ch9=27), Beam250(@401 ch9=80)
            self.assertEqual(mock.last_frame[0 + 8], 51)
            self.assertEqual(mock.last_frame[96 + 8], 32)
            self.assertEqual(mock.last_frame[235 + 8], 27)
            self.assertEqual(mock.last_frame[400 + 8], 80)

            win._on_color_clicked("yellow", "#ffcc00")
            engine.tick(now=11.0)
            # 7R(@1 ch9=83), LT-380W(@97 ch9=22), Beam18(@236 ch9=43), Beam250(@401 ch9=41)
            self.assertEqual(mock.last_frame[0 + 8], 83)
            self.assertEqual(mock.last_frame[96 + 8], 22)
            self.assertEqual(mock.last_frame[235 + 8], 43)
            self.assertEqual(mock.last_frame[400 + 8], 41)

            # 2. FLASH button sends speed-matched synchronous strobe DMX (Sunlite KEY y: 240 / 78 / 237 / 48)
            win.flash_btn.setChecked(True)
            engine.tick(now=12.0)
            self.assertEqual(mock.last_frame[0 + 6], 240)
            self.assertEqual(mock.last_frame[96 + 6], 78)
            self.assertEqual(mock.last_frame[235 + 6], 237)
            self.assertEqual(mock.last_frame[400 + 6], 48)
            win.flash_btn.setChecked(False)
            engine.tick(now=13.0)
            self.assertEqual(mock.last_frame[0 + 6], 255)
            self.assertEqual(mock.last_frame[96 + 6], 255)

            # 3. Gobo presets & Gobo Rotate work per-profile and reset cleanly to gobo_open
            win._gobo_toggle_btns[0][1].click()  # Узор 1
            engine.tick(now=14.0)
            self.assertEqual(mock.last_frame[0 + 10], 10)    # 7R ch11
            self.assertEqual(mock.last_frame[96 + 9], 7)     # LT-380W ch10
            self.assertEqual(mock.last_frame[235 + 10], 10)  # Beam18 ch11
            self.assertEqual(mock.last_frame[400 + 11], 7)   # Beam250 ch12

            win._gobo_toggle_btns[4][1].click()  # Вращ (real rotation, never 191 stop!)
            engine.tick(now=15.0)
            self.assertEqual(mock.last_frame[0 + 10], 215)
            self.assertEqual(mock.last_frame[96 + 9], 100)
            self.assertEqual(mock.last_frame[235 + 10], 215)
            self.assertEqual(mock.last_frame[400 + 11], 215)

            win._gobo_toggle_btns[4][1].click()  # Off -> gobo_open
            engine.tick(now=16.0)
            self.assertEqual(mock.last_frame[0 + 10], 3)
            self.assertEqual(mock.last_frame[96 + 9], 0)
            self.assertEqual(mock.last_frame[235 + 10], 3)
            self.assertEqual(mock.last_frame[400 + 11], 2)

            # 4. Prism & Rotating Prism activate both prism insertion and prism_rot across all 4 models
            win._prism_toggle_btns[1][1].click()  # Призма Вращ
            engine.tick(now=17.0)
            self.assertEqual((mock.last_frame[0 + 13], mock.last_frame[0 + 14]), (143, 159))      # 7R ch14+ch15
            self.assertEqual((mock.last_frame[96 + 10], mock.last_frame[96 + 11]), (95, 227))     # LT-380W ch11+ch12
            self.assertEqual((mock.last_frame[235 + 15], mock.last_frame[235 + 16]), (143, 225))  # Beam18 ch16+ch17
            self.assertEqual((mock.last_frame[400 + 15], mock.last_frame[400 + 16]), (255, 225))  # Beam250 ch16+ch17

            win._prism_toggle_btns[1][1].click()  # Off -> prism_open + prism_rot_idle
            engine.tick(now=18.0)
            self.assertEqual((mock.last_frame[0 + 13], mock.last_frame[0 + 14]), (15, 63))
            self.assertEqual((mock.last_frame[96 + 10], mock.last_frame[96 + 11]), (0, 0))
            self.assertEqual((mock.last_frame[235 + 15], mock.last_frame[235 + 16]), (15, 63))
            self.assertEqual((mock.last_frame[400 + 15], mock.last_frame[400 + 16]), (0, 0))

            # 5. Laser is hidden from profile bar & right-side toggle switches blue circle ON/OFF
            self.assertNotIn("rgbw_moving_head_17ch.json", [f for f, _b in win.sunlite_profile_buttons])
            win.laser_circle_btn.click()
            engine.tick(now=19.0)
            self.assertEqual([mock.last_frame[160 + i] for i in range(10)], [242, 48, 0, 10, 0, 0, 43, 85, 127, 20])
            win.laser_circle_btn.click()
            engine.tick(now=20.0)
            self.assertEqual(mock.last_frame[160 + 5], 0)
            self.assertEqual(mock.last_frame[160 + 7], 0)
            self.assertEqual((mock.last_frame[160 + 0], mock.last_frame[160 + 1]), (0, 0))

            # 6. Switching scenes preserves active FLASH, Color, Gobo, Prism, and Laser toggle
            win._on_color_clicked("blue", "#0a84ff")
            win.flash_btn.setChecked(True)
            win._gobo_toggle_btns[0][1].click()
            win._prism_toggle_btns[1][1].click()
            win.laser_circle_btn.setChecked(True)
            win._trigger_cue_index(0)  # SL: wals + 1 + wals2
            win._on_frame_tick()
            engine.tick(now=21.0)
            self.assertEqual(mock.last_frame[0 + 6], 240)
            self.assertEqual(mock.last_frame[0 + 8], 51)
            self.assertEqual(mock.last_frame[0 + 10], 10)
            self.assertEqual((mock.last_frame[0 + 13], mock.last_frame[0 + 14]), (143, 159))
            self.assertEqual([mock.last_frame[160 + i] for i in range(10)], [242, 48, 0, 10, 0, 0, 43, 85, 127, 20])

            # 7. Color toggle returns to base white on second click; Shutter never loses strobe/flash; INIT toggles ON/OFF
            blue_btn = next(b for c, b in win._color_toggle_btns if c == "blue")
            self.assertTrue(blue_btn.isChecked())
            blue_btn.click()  # uncheck -> returns to white (3 on 7R)
            engine.tick(now=21.5)
            self.assertEqual(mock.last_frame[0 + 8], 3)

            win.shutter_toggle_btn.click()  # close
            self.assertEqual(win.strobe_slider.value(), 100)  # strobe/flash preserved!
            win.shutter_toggle_btn.click()  # open
            self.assertTrue(win.flash_btn.isChecked())
            engine.tick(now=22.0)
            self.assertEqual(mock.last_frame[0 + 6], 240)

            win.init_btn.click()  # INIT ON -> dimmer 0, laser parked at 0
            engine.tick(now=23.0)
            self.assertTrue(win.init_btn.isChecked())
            self.assertEqual(mock.last_frame[0 + 7], 0)
            self.assertEqual((mock.last_frame[160 + 0], mock.last_frame[160 + 1], mock.last_frame[160 + 5]), (0, 0, 0))
            win.init_btn.click()  # INIT OFF -> dimmer restored to 255, laser still OFF
            engine.tick(now=24.0)
            self.assertFalse(win.init_btn.isChecked())
            self.assertEqual(mock.last_frame[0 + 7], 255)
            self.assertEqual(mock.last_frame[160 + 5], 0)

            win.close()
        mock.close()

    def test_3d_operator_canvas_raycast_and_view_toggle(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock)
        mock.open()
        venue = VenueConfig.load(ROOT / "config/venue.json")

        with tempfile.TemporaryDirectory() as tmp:
            win = MainWindow(
                engine=engine,
                venue=venue,
                venue_path=Path(tmp) / "venue.json",
                profiles_dir=ROOT / "config/profiles",
                show_path=ROOT / "config/show.json",
            )
            win.resize(1280, 800)
            win.show()
            self.app.processEvents()

            # Default view is 3D Hall from operator POV ("Я тут")
            self.assertEqual(win.canvas_stack.currentIndex(), 0)
            self.assertTrue(win.view_3d_btn.isChecked())
            self.assertFalse(win.view_2d_btn.isChecked())

            # Round-trip 3D floor projection <-> screen_to_floor_uv ray-cast
            c3d = win.canvas_3d
            eye, right, up, fwd, focal = c3d._camera_basis()
            for u_exp, v_exp in ((0.5, 0.5), (0.25, 0.7), (0.8, 0.3)):
                pt_3d = (u_exp * venue.width_m, v_exp * venue.depth_m, 0.0)
                proj = c3d._project_point(pt_3d, eye, right, up, fwd, focal)
                self.assertIsNotNone(proj)
                assert proj is not None
                uv_hit = c3d.screen_to_floor_uv(proj[0])
                self.assertIsNotNone(uv_hit)
                assert uv_hit is not None
                self.assertAlmostEqual(uv_hit[0], u_exp, places=2)
                self.assertAlmostEqual(uv_hit[1], v_exp, places=2)

            # Orbit/zoom & reset back to operator POV
            c3d.zoom_by(1.25)
            self.assertNotAlmostEqual(c3d._dist_m, c3d.DEFAULT_DIST_M)
            c3d.reset_operator_view()
            self.assertAlmostEqual(c3d._dist_m, c3d.DEFAULT_DIST_M)

            # Shutter closed drops 3D visual beam intensity to 0.0
            fx0 = win.canvas.stage_scene.fixtures_map[venue.fixtures[0].id]
            self.assertGreater(c3d._effective_intensity(fx0, 1.0), 0.9)
            win.shutter_toggle_btn.click()
            self.assertEqual(c3d._effective_intensity(fx0, 1.0), 0.0)
            win.shutter_toggle_btn.click()

            # Render full 3D frame with active Laser cone + switch to 2D Plan and back
            win.laser_circle_btn.setChecked(True)
            pix = c3d.grab()
            self.assertFalse(pix.isNull())

            win.view_2d_btn.click()
            self.assertEqual(win.canvas_stack.currentIndex(), 1)
            self.assertTrue(win.view_2d_btn.isChecked())
            win.view_3d_btn.click()
            self.assertEqual(win.canvas_stack.currentIndex(), 0)

            win.close()
        mock.close()

    def test_ui_ux_audit_fixes_audio_flash_shortcuts_filter_and_target_badge(self) -> None:
        mock = MockDriver()
        engine = DMXEngine(driver=mock)
        mock.open()
        venue = VenueConfig.load(ROOT / "config/venue.json")

        with tempfile.TemporaryDirectory() as tmp:
            win = MainWindow(
                engine=engine,
                venue=venue,
                venue_path=Path(tmp) / "venue.json",
                profiles_dir=ROOT / "config/profiles",
                show_path=ROOT / "config/show.json",
            )
            win.resize(1360, 840)
            win.show()
            self.app.processEvents()

            # No global Blackout / Home buttons
            self.assertFalse(hasattr(win, "blackout_btn"))

            # 1. Audio react_flash must not crash with AttributeError (sc_flash_btn bug fix)
            win.audio_reactor.settings.react_flash = True
            win.audio_panel.set_audio_active(True, force_test=True)
            win._audio_flash_active = True
            win._release_audio_flash()
            win._process_audio_frame(100.0)
            win.audio_panel.set_audio_active(False)

            # 2. Target badge tracks scope and resets cleanly
            self.assertIn("Все", win.target_pill_btn.text())
            win.canvas.select_fixture_id(win.venue.fixtures[0].id)
            win._on_canvas_selection([win.venue.fixtures[0].id])
            self.assertIn("Выбрано", win.target_pill_btn.text())
            win.target_pill_btn.click()
            self.assertIn("Все", win.target_pill_btn.text())

            # 3. Single-key shortcuts disable while focus is in a text input
            self.assertGreater(len(win._cue_shortcut_actions), 0)
            win._on_focus_changed(None, win.cue_search_edit)
            self.assertTrue(all(not a.isEnabled() for a in win._cue_shortcut_actions))
            win._on_focus_changed(win.cue_search_edit, win.init_btn)
            self.assertTrue(all(a.isEnabled() for a in win._cue_shortcut_actions))

            # 4. All cues (>21) render without silent truncation & search filters properly
            while len(win.show_book.cues) < 25:
                win._save_static_cue(f"Extra Scene {len(win.show_book.cues) + 1}")
            win._refresh_cue_list()
            self.assertEqual(win.cue_grid.count(), len(win.show_book.cues))
            win.cue_search_edit.setText("Extra Scene 25")
            self.assertEqual(win.cue_grid.count(), 1)
            win.cue_search_edit.clear()

            # 5. All 4 tabs render cleanly without exceptions
            for idx in range(win.main_tabs.count()):
                win.main_tabs.setCurrentIndex(idx)
                self.app.processEvents()
                pix = win.grab()
                self.assertFalse(pix.isNull())

            win.close()
        mock.close()


if __name__ == "__main__":
    unittest.main()
