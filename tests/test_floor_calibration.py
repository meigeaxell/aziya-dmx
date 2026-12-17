from __future__ import annotations

import math
import os
import random
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core.dmx_engine import DMXEngine
from core.drivers.mock_driver import MockDriver
from core.floor_calibration import (
    FLOOR_LENGTH_M,
    FLOOR_WIDTH_M,
    GLOBAL_CONTROL_POINTS,
    RAW_MAX,
    CalibrationError,
    CalibrationMeasurement,
    FloorCalibrationModel,
    append_calibration_log,
    build_global_control_points,
    calibrate_fixture_global,
    calibrate_floor,
    compute_floor_error_map,
    plan_floor_trajectory,
    quantize_raw,
    subdivide_floor_polyline,
)
from models.fixture import Fixture, FixtureProfile
from models.venue import FixturePlacement, VenueConfig
from ui.calibration_ui import CalibrationDialog

ROOT = Path(__file__).resolve().parents[1]


def _synth_global_measurements(
    true_model: FloorCalibrationModel,
    count: int = 9,
    noise_deg: float = 0.0,
    seed: int = 101,
) -> list[CalibrationMeasurement]:
    rng = random.Random(seed)
    ctrl = build_global_control_points(true_model.width_m, true_model.length_m)[:count]
    out: list[CalibrationMeasurement] = []
    prev_p, prev_t = RAW_MAX * 0.5, RAW_MAX * 0.5
    for pid, _lbl, tx, ty in ctrl:
        vx, vy, vz = tx - true_model.gun_x, ty - true_model.gun_y, -true_model.gun_h
        p_deg = math.degrees(math.atan2(vx, vy)) + (rng.uniform(-noise_deg, noise_deg) if noise_deg > 0 else 0.0)
        t_deg = math.degrees(math.atan2(vz, math.hypot(vx, vy))) + (
            rng.uniform(-noise_deg, noise_deg) if noise_deg > 0 else 0.0
        )
        chosen: tuple[float, float] | None = None
        best_d = 1e18
        for pb, tb in ((p_deg, t_deg), (p_deg + 180.0, -180.0 - t_deg)):
            for tt in range(-2, 3):
                for pt in range(-4, 5):
                    rp = true_model.angles_deg_to_raw(pb + 360.0 * pt, tb + 360.0 * tt)
                    if rp is None:
                        continue
                    pr, tr = rp
                    if (
                        true_model.pan_raw_min <= pr <= true_model.pan_raw_max
                        and true_model.tilt_raw_min <= tr <= true_model.tilt_raw_max
                    ):
                        d = abs(pr - prev_p) + abs(tr - prev_t)
                        if d < best_d:
                            best_d = d
                            chosen = (
                                quantize_raw(pr, true_model.pan_bits),
                                quantize_raw(tr, true_model.tilt_bits),
                            )
        assert chosen is not None, f"Control point {pid}=({tx},{ty}) unreachable for synthetic model"
        prev_p, prev_t = chosen
        out.append(CalibrationMeasurement(pid, tx, ty, chosen[0], chosen[1]))
    return out


class FloorCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_no_legacy_calibration_in_runtime_and_rollback(self) -> None:
        self.assertFalse((ROOT / "core/calibration.py").exists(), "Legacy core/calibration.py must stay deleted")
        banned = ("bilinear_uv_to_dmx", "homography_uv_to_dmx", ".map_5pt(", ".map_uv(", "CalibrationCorners", "AxisLUT")
        for rel in (
            "models/venue.py",
            "models/scene.py",
            "ui/main_window.py",
            "core/floor_calibration.py",
            "core/script_exporter.py",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            for tok in banned:
                self.assertNotIn(tok, src, f"Deleted symbol '{tok}' still present in {rel}")

        true_m1 = FloorCalibrationModel(gun_x=-2.0, gun_y=4.5, gun_h=5.0, pan_offset_deg=-90.0, tilt_off_deg=-135.0)
        true_m2 = FloorCalibrationModel(gun_x=-3.0, gun_y=4.5, gun_h=7.0, pan_offset_deg=-90.0, tilt_off_deg=-135.0)
        raws1 = [[m.pan_raw, m.tilt_raw] for m in _synth_global_measurements(true_m1, count=5)]
        raws2 = [[m.pan_raw, m.tilt_raw] for m in _synth_global_measurements(true_m2, count=5)]
        m1 = calibrate_floor(raws1, known_height_m=5.0)
        m2 = calibrate_floor(raws2, known_height_m=7.0)
        pl = FixturePlacement("f1", "Test", "7r_beam_16ch.json", 1, 1.0, 1.0)
        pl.apply_floor_calibration(m1)
        pl.apply_floor_calibration(m2)
        self.assertAlmostEqual(pl.floor_cal.gun_h, 7.0, places=3)  # type: ignore[union-attr]
        self.assertTrue(pl.rollback_floor_calibration())
        self.assertAlmostEqual(pl.floor_cal.gun_h, 5.0, places=3)  # type: ignore[union-attr]

        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "calibration.log"
            append_calibration_log(log_file, "TestHead", m1)
            self.assertIn("TestHead", log_file.read_text(encoding="utf-8"))

    def test_global_20x9_geometry_9_points_heights_and_horizon(self) -> None:
        self.assertEqual((FLOOR_WIDTH_M, FLOOR_LENGTH_M), (20.0, 9.0))
        self.assertEqual(len(GLOBAL_CONTROL_POINTS), 9)
        pts_map = {pid: (gx, gy) for pid, _t, gx, gy in GLOBAL_CONTROL_POINTS}
        self.assertEqual(pts_map["P1"], (0.0, 0.0))
        self.assertEqual(pts_map["P2"], (20.0, 0.0))
        self.assertEqual(pts_map["P3"], (20.0, 9.0))
        self.assertEqual(pts_map["P4"], (0.0, 9.0))
        self.assertEqual(pts_map["C"], (10.0, 4.5))
        self.assertEqual(pts_map["M12"], (10.0, 0.0))
        self.assertEqual(pts_map["M23"], (20.0, 4.5))
        self.assertEqual(pts_map["M34"], (10.0, 9.0))
        self.assertEqual(pts_map["M41"], (0.0, 4.5))

        floor_head = FloorCalibrationModel(gun_x=0.0, gun_y=4.5, gun_h=0.7, pan_offset_deg=-90.0, tilt_off_deg=-135.0)
        for u, v in ((0.0, 0.0), (0.5, 0.5), (1.0, 1.0), (0.25, 0.8)):
            self.assertEqual(floor_head.uv_to_floor_xy(u, v), (u * 20.0, v * 9.0))

        # Grazing sensitivity at 20 m distance with h = 0.7 m -> alpha ≈ 2.005°, S ≈ 10.0 m/deg
        alpha_deg, s_tilt, _s_pan, _q_cm = floor_head.point_sensitivity(20.0, 4.5)
        self.assertAlmostEqual(alpha_deg, 2.005, delta=0.01)
        self.assertAlmostEqual(s_tilt, 10.0, delta=0.15)

        # Rays at or above horizon return None safely
        raw_horizon = floor_head.angles_deg_to_raw(90.0, 0.0)
        raw_sky = floor_head.angles_deg_to_raw(90.0, 15.0)
        assert raw_horizon is not None and raw_sky is not None
        self.assertIsNone(floor_head.project_raw_to_floor(*raw_horizon))
        self.assertIsNone(floor_head.project_raw_to_floor(*raw_sky))

    def test_fast_ik_all_branches_turns_and_no_clamp_unreachable(self) -> None:
        model = FloorCalibrationModel(
            gun_x=10.0,
            gun_y=4.5,
            gun_h=5.0,
            pan_range_deg=540.0,
            tilt_range_deg=270.0,
            pan_offset_deg=-270.0,
            tilt_off_deg=-225.0,
            sign_pan=1,
            sign_tilt=1,
        )
        saw_branch0 = False
        saw_branch1 = False
        saw_multi_turn = False

        for x in (1.0, 10.5, 19.0):
            for y in (0.5, 4.5, 8.5):
                cands, reason = model.ik_candidates(x, y)
                self.assertEqual(reason, "OK")
                self.assertGreaterEqual(len(cands), 2)
                if len(cands) > len({c.branch_id for c in cands}):
                    saw_multi_turn = True
                for c in cands:
                    if c.branch_id == 0:
                        saw_branch0 = True
                    if c.branch_id == 1:
                        saw_branch1 = True
                    hit = model.project_raw_to_floor(c.pan_raw, c.tilt_raw)
                    assert hit is not None
                    self.assertLess(math.hypot(hit[0] - x, hit[1] - y), 1e-3)

        self.assertTrue(saw_branch0 and saw_branch1)
        self.assertTrue(saw_multi_turn)

        restricted = FloorCalibrationModel(
            gun_x=10.0,
            gun_y=-1.0,
            gun_h=5.0,
            pan_offset_deg=-270.0,
            tilt_off_deg=-135.0,
            pan_raw_min=31000.0,
            pan_raw_max=34000.0,
        )
        cands_oob, reason_oob = restricted.ik_candidates(20.0, 1.0)
        self.assertEqual(cands_oob, [])
        self.assertEqual(reason_oob, "pan_limit")

        pl = FixturePlacement("f_lim", "Limited", "7r_beam_16ch.json", 1, 10.0, 0.0, pan_min=31000, pan_max=34000)
        pl.apply_floor_calibration(restricted)
        sol_uv, uv_reason, _hold = pl.aim_uv_ik(1.0, 0.1, prev_pan=32500.0, prev_tilt=25000.0)
        self.assertIsNone(sol_uv)
        self.assertEqual(uv_reason, "pan_limit")

    def test_global_5_and_9_point_ray_calibration_and_huber(self) -> None:
        # 1. 5-point calibration: rigid k_pan=k_tilt=1.0 lock
        true_ideal = FloorCalibrationModel(
            gun_x=-2.5, gun_y=4.5, gun_h=7.0, pan_offset_deg=-195.0, tilt_off_deg=-135.0, sign_pan=1, sign_tilt=1
        )
        m5 = _synth_global_measurements(true_ideal, count=5)
        cal_5 = calibrate_fixture_global(m5, known_height_m=7.0, mount="truss")
        self.assertEqual(cal_5.status, "GOOD")
        self.assertLess(cal_5.rms_cm, 1.0)
        self.assertEqual((cal_5.k_pan, cal_5.k_tilt), (1.0, 1.0))
        self.assertAlmostEqual(cal_5.gun_x, -2.5, delta=0.05)
        self.assertAlmostEqual(cal_5.gun_y, 4.5, delta=0.05)

        # Only 5 or 9 points accepted (4, 7, 13 rejected cleanly)
        with self.assertRaises(CalibrationError):
            calibrate_fixture_global(m5[:4], known_height_m=7.0)
        with self.assertRaises(CalibrationError):
            calibrate_floor([[0.0, 0.0]] * 7, known_height_m=7.0)

        # 2. 9-point calibration: recovers inverted axes + motor scale k_pan/k_tilt
        true_scaled = FloorCalibrationModel(
            gun_x=21.5,
            gun_y=4.2,
            gun_h=7.0,
            pan_offset_deg=142.0,
            tilt_off_deg=118.0,
            k_pan=1.04,
            k_tilt=0.96,
            sign_pan=-1,
            sign_tilt=-1,
        )
        m9 = _synth_global_measurements(true_scaled, count=9, noise_deg=0.04, seed=17)
        cal_9 = calibrate_fixture_global(m9, known_height_m=7.0, mount="truss")
        for test_m in m9:
            true_hit = true_scaled.project_raw_to_floor(test_m.pan_raw, test_m.tilt_raw)
            cal_hit = cal_9.project_raw_to_floor(test_m.pan_raw, test_m.tilt_raw)
            assert true_hit is not None and cal_hit is not None
            self.assertLess(math.hypot(true_hit[0] - cal_hit[0], true_hit[1] - cal_hit[1]) * 100.0, 10.0)
        self.assertAlmostEqual(cal_9.gun_x, 21.5, delta=0.15)
        self.assertAlmostEqual(cal_9.gun_y, 4.2, delta=0.15)
        self.assertLess(cal_9.rms_cm, 5.0)

        # 3. Huber robustness against 1 gross outlier + low-height h=0.7m smooth convergence without horizon cliff
        m9_out = _synth_global_measurements(true_ideal, count=9, noise_deg=0.03, seed=5)
        m9_out[6] = CalibrationMeasurement(
            m9_out[6].point_id, m9_out[6].target_x, m9_out[6].target_y, m9_out[6].pan_raw + 2800.0, m9_out[6].tilt_raw
        )
        cal_rob = calibrate_fixture_global(m9_out, known_height_m=7.0)
        self.assertAlmostEqual(cal_rob.gun_x, -2.5, delta=0.35)
        self.assertEqual(cal_rob.point_diagnostics[6].status, "UNRELIABLE")

        true_low = FloorCalibrationModel(gun_x=-1.5, gun_y=4.5, gun_h=0.7, pan_offset_deg=-180.0, tilt_off_deg=-135.0)
        m9_low = _synth_global_measurements(true_low, count=9, noise_deg=0.08, seed=23)
        cal_low = calibrate_fixture_global(m9_low, known_height_m=0.7, mount="floor")
        self.assertAlmostEqual(cal_low.gun_x, -1.5, delta=0.25)
        self.assertLess(cal_low.min_grazing_deg, 3.0)
        self.assertEqual(cal_low.status, "DEGRADED")

    def test_8bit_vs_16bit_dmx_encoding_and_dp_trajectories(self) -> None:
        prof_8 = FixtureProfile.from_json(ROOT / "config/profiles/beam_250_18ch.json")
        prof_16 = FixtureProfile.from_json(ROOT / "config/profiles/7r_beam_16ch.json")
        fx8 = Fixture("b8", "Beam250", prof_8, start_address=1, invert_pan=True, calibrated_raw_mode=True)
        fx16 = Fixture("b16", "7R", prof_16, start_address=1, invert_pan=True, calibrated_raw_mode=True)
        fx8.set_aim_u16(200.0, 41234.0, snap=True)
        fx16.set_aim_u16(41234.0, 12345.0, snap=True)
        buf8, buf16 = bytearray(512), bytearray(512)
        fx8.write_dmx(buf8)
        fx16.write_dmx(buf16)
        self.assertEqual(buf8[prof_8.channels["pan"] - 1], 1)
        self.assertEqual(buf16[prof_16.channels["pan"] - 1], 41234 >> 8)
        self.assertEqual(buf16[prof_16.channels["pan_fine"] - 1], 41234 & 0xFF)

        truss = FloorCalibrationModel(gun_x=-2.0, gun_y=4.5, gun_h=7.0, pan_offset_deg=-180.0, tilt_off_deg=-135.0)
        perim = [(0.0, 0.0), (20.0, 0.0), (20.0, 9.0), (0.0, 9.0)]
        traj = plan_floor_trajectory(truss, perim, max_step_m=0.12, closed=True, total_duration_s=6.0)
        self.assertGreater(len(traj), 50)
        self.assertFalse(any(s.blank for s in traj))
        self.assertEqual(traj[0].branch_id, traj[-1].branch_id)

        # Unavoidable wrap beyond 370° pan triggers physics blanking
        overhead = FloorCalibrationModel(
            gun_x=10.0, gun_y=4.5, gun_h=5.0, pan_range_deg=370.0, tilt_range_deg=270.0,
            pan_offset_deg=-185.0, tilt_off_deg=-135.0,
        )
        two_loops = [(10.0 + 2.0 * math.cos(math.tau * k / 40), 4.5 + 2.0 * math.sin(math.tau * k / 40)) for k in range(81)]
        circle_traj = plan_floor_trajectory(overhead, two_loops, max_step_m=0.25, closed=False, total_duration_s=8.0)
        self.assertTrue(any(s.blank for s in circle_traj))

    def test_calibration_wizard_5_9_only_and_sibling_height_inheritance(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        # Uncalibrated LT-380W inherits height from calibrated truss sibling (10.0 m), NOT blind 5.0 m!
        uncal_pl = next(pl for pl in venue.fixtures if pl.floor_cal is None and pl.id != "rgbw_1")
        fx_uncal = uncal_pl.create_fixture(ROOT / "config/profiles", venue.front_edge, venue.width_m, venue.depth_m)
        dlg_uncal = CalibrationDialog(
            uncal_pl, fx_uncal, lambda _u, _v: None,
            venue_w=venue.width_m, venue_d=venue.depth_m, siblings=venue.fixtures,
        )
        self.assertEqual([dlg_uncal.pts_combo.itemData(i) for i in range(dlg_uncal.pts_combo.count())], [5, 9])
        self.assertNotEqual(dlg_uncal.anchor_spin.value(), 5.0)
        dlg_uncal.reject()

        # Full 9-point wizard solve & accept
        pl = venue.fixtures[0]
        fx = pl.create_fixture(ROOT / "config/profiles", venue.front_edge, venue.width_m, venue.depth_m)
        true_m = FloorCalibrationModel(
            width_m=venue.width_m, length_m=venue.depth_m,
            gun_x=-2.2, gun_y=6.1, gun_h=1.7, pan_offset_deg=-180.0, tilt_off_deg=-135.0,
        )
        meas9 = _synth_global_measurements(true_m, count=9)
        dlg = CalibrationDialog(pl, fx, lambda _u, _v: None, venue_w=venue.width_m, venue_d=venue.depth_m, siblings=venue.fixtures)
        dlg.pts_combo.setCurrentIndex(1)  # 9 points
        self.assertEqual(dlg._required_count(), 9)
        for idx, m in enumerate(meas9):
            dlg._select_point(idx)
            dlg._set_sliders(m.pan_raw, m.tilt_raw)
            dlg._record_active_point()
        self.assertIsNotNone(dlg._candidate_model)
        self.assertEqual(dlg.diag_table.rowCount(), 9)
        dlg._on_accept()
        self.assertIsNotNone(dlg.accepted_model)

    def test_3d_aerial_ik_and_waltz_concert_scenes_playback(self) -> None:
        from models.scene import CuePlayer, ShowBook

        venue = VenueConfig.load(ROOT / "config/venue.json")
        show = ShowBook.load(ROOT / "config/show.json")
        fmap = {
            pl.id: pl.create_fixture(ROOT / "config/profiles", venue.front_edge, venue.width_m, venue.depth_m)
            for pl in venue.fixtures
        }

        pl_7r2 = next(pl for pl in venue.fixtures if pl.id == "7r_2")
        assert pl_7r2.floor_cal is not None
        fc = pl_7r2.floor_cal
        for z in (0.0, 2.5, 5.5, 7.5):
            cands, reason = fc.ik_candidates(10.0, 4.5, z=z)
            self.assertEqual(reason, "OK")
            vx, vy, vz = fc.floor_to_gun_vec(10.0, 4.5, z=z)
            vn = math.sqrt(vx * vx + vy * vy + vz * vz)
            ray = fc.forward_ray(cands[0].pan_raw, cands[0].tilt_raw)
            assert ray is not None
            self.assertGreater((ray[0] * vx + ray[1] * vy + ray[2] * vz) / vn, 0.99995)

        by_hk = {c.hotkey: c for c in show.cues if c.hotkey}
        cal_ids = [pl.id for pl in venue.fixtures if pl.floor_cal is not None]
        player = CuePlayer()
        for hk in ("6", "7"):
            player.trigger(by_hk[hk], venue, fmap, now_t=0.0)
            for step in range(40):
                player.update(venue, fmap, now_t=2.5 + step * 0.25)
                for fid in cal_ids:
                    self.assertFalse(fmap[fid].blanked)


if __name__ == "__main__":
    unittest.main()
