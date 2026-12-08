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
    AxisLUT,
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
    to_floor,
)
from models.fixture import Fixture, FixtureProfile
from models.venue import FixturePlacement, VenueConfig
from ui.calibration_ui import CalibrationDialog

ROOT = Path(__file__).resolve().parents[1]


def _synth_raw_for_gun_point(
    gx: float,
    gy: float,
    h: float,
    pan_range: float = 540.0,
    tilt_range: float = 270.0,
    tilt_off: float = -90.0,
    kp: float = 1.0,
    kt: float = 1.0,
    sign_pan: int = 1,
    sign_tilt: int = 1,
    noise_pan_deg: float = 0.0,
    noise_tilt_deg: float = 0.0,
) -> tuple[float, float]:
    """Generate true 16-bit quantized (pan_raw, tilt_raw) for a floor point (gx, gy, -h) in gun frame."""
    p_deg = math.degrees(math.atan2(gx, gy)) + noise_pan_deg
    t_deg = math.degrees(math.atan2(-h, math.hypot(gx, gy))) + noise_tilt_deg
    p_denom = pan_range * kp * sign_pan
    t_denom = tilt_range * kt * sign_tilt
    best = None
    for p_wrap in (-360.0, 0.0, 360.0):
        pr = ((p_deg + p_wrap) / p_denom) * RAW_MAX
        if 0.0 <= pr <= RAW_MAX:
            tr = ((t_deg - tilt_off) / t_denom) * RAW_MAX
            if 0.0 <= tr <= RAW_MAX:
                best = (float(round(pr)), float(round(tr)))
                break
    assert best is not None, f"Synthetic point unreachable: ({gx}, {gy}, -{h})"
    return best


def _build_synthetic_scene(
    true_w: float,
    true_l: float,
    true_h: float,
    gun_x: float,
    gun_y: float,
    floor_rot_deg: float = 22.0,
    tilt_off: float = -135.0,
    kp: float = 1.01,
    kt: float = 0.99,
    sign_pan: int = -1,
    sign_tilt: int = 1,
    noise_deg: float = 0.0,
    seed: int = 42,
    extended_9pt: bool = False,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    rng = random.Random(seed)
    rad = math.radians(floor_rot_deg)
    ex = (math.cos(rad), math.sin(rad))
    ey = (-math.sin(rad), math.cos(rad))

    floor_pts = [
        (0.0, 0.0),
        (-0.5 * true_w, -0.5 * true_l),
        (0.5 * true_w, -0.5 * true_l),
        (0.5 * true_w, 0.5 * true_l),
        (-0.5 * true_w, 0.5 * true_l),
    ]
    if extended_9pt:
        floor_pts.extend([
            (0.0, -0.5 * true_l),
            (0.5 * true_w, 0.0),
            (0.0, 0.5 * true_l),
            (-0.5 * true_w, 0.0),
        ])

    raws: list[tuple[float, float]] = []
    for fx, fy in floor_pts:
        dx = fx - gun_x
        dy = fy - gun_y
        gx = dx * ex[0] + dy * ey[0]
        gy = dx * ex[1] + dy * ey[1]
        np_d = rng.uniform(-noise_deg, noise_deg) if noise_deg > 0 else 0.0
        nt_d = rng.uniform(-noise_deg, noise_deg) if noise_deg > 0 else 0.0
        raws.append(
            _synth_raw_for_gun_point(
                gx, gy, true_h, tilt_off=tilt_off, kp=kp, kt=kt,
                sign_pan=sign_pan, sign_tilt=sign_tilt,
                noise_pan_deg=np_d, noise_tilt_deg=nt_d,
            )
        )
    return raws, floor_pts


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

    # --- Preserved v2 regression tests ---

    def test_synthetic_noisy_recovery_under_3pct_and_5cm_rms(self) -> None:
        true_w, true_l, true_h = 10.0, 7.0, 5.5
        gun_x, gun_y = -6.5, -1.0
        raws, _ = _build_synthetic_scene(
            true_w, true_l, true_h, gun_x, gun_y,
            floor_rot_deg=18.0, tilt_off=-135.0, kp=1.01, kt=0.99,
            sign_pan=-1, sign_tilt=1, noise_deg=0.2, seed=7,
        )
        model = calibrate_floor(raws, anchor_mode="height", anchor_value=true_h)
        w_err_pct = abs(model.width_m - true_w) / true_w * 100.0
        l_err_pct = abs(model.length_m - true_l) / true_l * 100.0
        self.assertLess(w_err_pct, 3.0)
        self.assertLess(l_err_pct, 3.0)
        self.assertLess(model.rms_cm, 5.0)
        self.assertLess(model.rect_error_cm, 10.0)

        errs_cm: list[float] = []
        for u in (0.15, 0.5, 0.85):
            for v in (0.15, 0.5, 0.85):
                x, y = model.uv_to_floor_xy(u, v)
                sol = model.solve_point_raw(x, y)
                self.assertIsNotNone(sol)
                assert sol is not None
                proj = to_floor(
                    sol, model.gun_h, model.k_pan, model.k_tilt, model.tilt_off_deg,
                    model.pan_range_deg, model.tilt_range_deg, model.sign_pan, model.sign_tilt,
                )
                self.assertIsNotNone(proj)
                assert proj is not None
                gx_exp, gy_exp, _ = model.floor_to_gun_vec(x, y)
                errs_cm.append(math.hypot(proj[0] - gx_exp, proj[1] - gy_exp) * 100.0)
        self.assertLess(max(errs_cm), 0.5)

    def test_side_anchor_and_relative_no_anchor_and_extended_9pt(self) -> None:
        true_w, true_l, true_h = 8.0, 6.0, 5.0
        raws9, _ = _build_synthetic_scene(
            true_w, true_l, true_h, -5.0, 0.5,
            tilt_off=-135.0, sign_pan=1, sign_tilt=1, noise_deg=0.15, seed=11, extended_9pt=True,
        )
        m_side = calibrate_floor(raws9, anchor_mode="side_w", anchor_value=true_w)
        self.assertFalse(m_side.is_relative)
        self.assertAlmostEqual(m_side.width_m, true_w, delta=0.05)
        self.assertLess(abs(m_side.length_m - true_l) / true_l * 100.0, 3.0)
        self.assertLess(abs(m_side.gun_h - true_h) / true_h * 100.0, 3.0)
        self.assertEqual(len(m_side.point_errors_cm), 9)

        m_rel = calibrate_floor(raws9[:5], anchor_mode="none", anchor_value=0.0)
        self.assertTrue(m_rel.is_relative)
        self.assertAlmostEqual(m_rel.gun_h, 1.0, places=4)
        self.assertTrue(any("относительные" in w for w in m_rel.warnings))

    def test_perimeter_walk_dp_smooth_and_within_10cm(self) -> None:
        true_w, true_l, true_h = 10.0, 6.0, 5.0
        raws, _ = _build_synthetic_scene(
            true_w, true_l, true_h, -5.5, 0.0,
            tilt_off=-135.0, sign_pan=1, sign_tilt=1, noise_deg=0.1, seed=3,
        )
        model = calibrate_floor(raws, anchor_mode="height", anchor_value=true_h)
        hw, hl = model.width_m * 0.5, model.length_m * 0.5
        perim = [(-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl)]
        traj = plan_floor_trajectory(model, perim, max_step_m=0.08, closed=True)
        self.assertGreater(len(traj), 100)

        for i, smp in enumerate(traj):
            proj = to_floor(
                (smp.pan_raw, smp.tilt_raw), model.gun_h, model.k_pan, model.k_tilt, model.tilt_off_deg,
                model.pan_range_deg, model.tilt_range_deg, model.sign_pan, model.sign_tilt,
            )
            self.assertIsNotNone(proj)
            assert proj is not None
            gx_exp, gy_exp, _ = model.floor_to_gun_vec(smp.x, smp.y)
            self.assertLess(math.hypot(proj[0] - gx_exp, proj[1] - gy_exp) * 100.0, 10.0)
            if i > 0:
                self.assertFalse(smp.blank)
                self.assertLess(abs(smp.pan_raw - traj[i - 1].pan_raw), 2500.0)

    def test_degenerate_cases_and_serialization(self) -> None:
        raws, _ = _build_synthetic_scene(8.0, 6.0, 5.0, -5.0, 0.0, noise_deg=0.0)
        bad_col = [raws[0], raws[1], raws[2], raws[2], raws[4]]
        with self.assertRaises(CalibrationError):
            calibrate_floor(bad_col, anchor_mode="height", anchor_value=5.0)

        raws_noisy, _ = _build_synthetic_scene(8.0, 6.0, 5.0, -5.0, 0.0, noise_deg=2.2, seed=99)
        m_noisy = calibrate_floor(raws_noisy, anchor_mode="height", anchor_value=5.0)
        self.assertTrue(any("Перекалибруй" in w for w in m_noisy.warnings))

        with self.assertRaises(CalibrationError):
            calibrate_floor([(70000, 1000)] * 5, anchor_mode="height", anchor_value=5.0)

        m_ok = calibrate_floor(raws, anchor_mode="height", anchor_value=5.0)
        restored = FloorCalibrationModel.from_dict(m_ok.to_dict())
        self.assertAlmostEqual(restored.width_m, m_ok.width_m, places=3)
        self.assertAlmostEqual(restored.tilt_off_deg, m_ok.tilt_off_deg, places=3)
        self.assertEqual(restored.schema_version, 2)
        self.assertFalse(restored.use_global_frame)

    def test_no_raw_interpolation_in_runtime_and_rollback(self) -> None:
        banned = ("bilinear_uv_to_dmx", "homography_uv_to_dmx", ".map_5pt(", ".map_uv(", "compute_homography_matrix")
        for rel in (
            "models/venue.py",
            "models/scene.py",
            "ui/main_window.py",
            "core/floor_calibration.py",
            "core/script_exporter.py",
        ):
            src = (ROOT / rel).read_text(encoding="utf-8")
            for tok in banned:
                self.assertNotIn(tok, src, f"Forbidden raw pan/tilt interpolation '{tok}' found in {rel}")

        raws1, _ = _build_synthetic_scene(8.0, 6.0, 5.0, -5.0, 0.0, noise_deg=0.0)
        raws2, _ = _build_synthetic_scene(12.0, 8.0, 6.0, -7.0, 0.0, noise_deg=0.0)
        m1 = calibrate_floor(raws1, anchor_mode="height", anchor_value=5.0)
        m2 = calibrate_floor(raws2, anchor_mode="height", anchor_value=6.0)
        pl = FixturePlacement("f1", "Test", "7r_beam_16ch.json", 1, 1.0, 1.0)
        pl.apply_floor_calibration(m1)
        pl.apply_floor_calibration(m2)
        self.assertAlmostEqual(pl.floor_cal.width_m, m2.width_m, places=4)  # type: ignore[union-attr]
        self.assertTrue(pl.rollback_floor_calibration())
        self.assertAlmostEqual(pl.floor_cal.width_m, m1.width_m, places=4)  # type: ignore[union-attr]

        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "calibration.log"
            append_calibration_log(log_file, "TestHead", m1)
            self.assertIn("TestHead", log_file.read_text(encoding="utf-8"))

    # --- Part III Mandatory v3 Verification Suite ---

    def test_part3_1_geometry_global_9x20_heights_and_horizon(self) -> None:
        # 1. Verify canonical 9 x 20 m global coordinate table (Spec §1.1)
        self.assertEqual((FLOOR_WIDTH_M, FLOOR_LENGTH_M), (9.0, 20.0))
        pts_map = {pid: (gx, gy) for pid, _t, gx, gy in GLOBAL_CONTROL_POINTS}
        self.assertEqual(pts_map["P1"], (0.0, 0.0))
        self.assertEqual(pts_map["P2"], (9.0, 0.0))
        self.assertEqual(pts_map["P3"], (9.0, 20.0))
        self.assertEqual(pts_map["P4"], (0.0, 20.0))
        self.assertEqual(pts_map["C"], (4.5, 10.0))
        self.assertEqual(pts_map["M12"], (4.5, 0.0))
        self.assertEqual(pts_map["M23"], (9.0, 10.0))
        self.assertEqual(pts_map["M34"], (4.5, 20.0))
        self.assertEqual(pts_map["M41"], (0.0, 10.0))

        floor_head = FloorCalibrationModel(gun_x=4.5, gun_y=0.0, gun_h=0.7, pan_offset_deg=-180.0, tilt_off_deg=-135.0)
        truss_head = FloorCalibrationModel(gun_x=-1.0, gun_y=10.0, gun_h=5.0, pan_offset_deg=-90.0, tilt_off_deg=-135.0)

        # Both heads share exact X = U*9, Y = V*20 floor coordinates
        for u, v in ((0.0, 0.0), (0.5, 0.5), (1.0, 1.0), (0.25, 0.8)):
            self.assertEqual(floor_head.uv_to_floor_xy(u, v), (u * 9.0, v * 20.0))
            self.assertEqual(truss_head.uv_to_floor_xy(u, v), (u * 9.0, v * 20.0))

        # 2. Low-height grazing physics at 20 m (h = 0.7 m -> alpha ≈ 2.005°, S ≈ 10.0 m/deg)
        alpha_deg, s_tilt, _s_pan, _q_cm = floor_head.point_sensitivity(4.5, 20.0)
        self.assertAlmostEqual(alpha_deg, math.degrees(math.atan2(0.7, 20.0)), places=4)
        self.assertAlmostEqual(alpha_deg, 2.005, delta=0.01)
        self.assertAlmostEqual(s_tilt, 10.0, delta=0.15)

        # 3. Rays at or above horizon (tilt >= 0°) or beyond max distance return None safely
        raw_horizon = floor_head.angles_deg_to_raw(0.0, 0.0)
        raw_sky = floor_head.angles_deg_to_raw(0.0, 15.0)
        assert raw_horizon is not None and raw_sky is not None
        self.assertIsNone(floor_head.project_raw_to_floor(*raw_horizon))
        self.assertIsNone(floor_head.project_raw_to_floor(*raw_sky))
        # Out-of-workspace very far point (10 km away) rejected by project_raw_to_floor max_distance_m
        raw_far = floor_head.angles_deg_to_raw(0.0, -0.004)
        assert raw_far is not None
        self.assertIsNone(floor_head.project_raw_to_floor(*raw_far))

    def test_part3_2_ik_all_branches_turns_and_no_clamp_unreachable(self) -> None:
        # Symmetric hanging truss head: tilt_raw=32768 points straight down (-90°), so tilt_off=-225° spans [-225°, +45°]
        model = FloorCalibrationModel(
            gun_x=4.5,
            gun_y=10.0,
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

        for x in (0.5, 4.5, 8.5):
            for y in (1.0, 10.5, 19.0):
                cands, reason = model.ik_candidates(x, y)
                self.assertEqual(reason, "OK")
                self.assertGreaterEqual(len(cands), 2)
                b_ids = {c.branch_id for c in cands}
                if len(cands) > len(b_ids):
                    saw_multi_turn = True
                for c in cands:
                    if c.branch_id == 0:
                        saw_branch0 = True
                    if c.branch_id == 1:
                        saw_branch1 = True
                    self.assertTrue(model.pan_raw_min <= c.pan_raw <= model.pan_raw_max)
                    self.assertTrue(model.tilt_raw_min <= c.tilt_raw <= model.tilt_raw_max)
                    hit = model.project_raw_to_floor(c.pan_raw, c.tilt_raw)
                    self.assertIsNotNone(hit)
                    assert hit is not None
                    self.assertLess(math.hypot(hit[0] - x, hit[1] - y), 1e-3)

        self.assertTrue(saw_branch0 and saw_branch1, "Both physical yoke branches must be generated")
        self.assertTrue(saw_multi_turn, "540° pan range must generate multiple pan turns")

        # Strict mechanical limits: unreachable targets MUST return None + explicit reason, NEVER clamp!
        restricted = FloorCalibrationModel(
            gun_x=4.5,
            gun_y=-1.0,
            gun_h=5.0,
            pan_offset_deg=-270.0,
            tilt_off_deg=-135.0,
            pan_raw_min=31000.0,
            pan_raw_max=34000.0,  # Very narrow ~25° pan window around straight ahead
            tilt_raw_min=0.0,
            tilt_raw_max=65535.0,
        )
        # Far side point (9.0, 1.0) requires large pan angle outside [31000..34000]
        cands_oob, reason_oob = restricted.ik_candidates(9.0, 1.0)
        self.assertEqual(cands_oob, [])
        self.assertEqual(reason_oob, "pan_limit")
        cand_sol, sol_reason = restricted.solve_ik(9.0, 1.0)
        self.assertIsNone(cand_sol)
        self.assertEqual(sol_reason, "pan_limit")

        # FixturePlacement.aim_uv_ik must NOT fall back to (u*65535, v*65535) or clamp!
        pl = FixturePlacement("f_lim", "Limited", "7r_beam_16ch.json", 1, 4.5, 0.0, pan_min=31000, pan_max=34000)
        pl.apply_floor_calibration(restricted)
        sol_uv, uv_reason, _hold = pl.aim_uv_ik(1.0, 0.05, prev_pan=32500.0, prev_tilt=25000.0)
        self.assertIsNone(sol_uv)
        self.assertEqual(uv_reason, "pan_limit")
        self.assertEqual(pl.aim_uv_to_u16(1.0, 0.05, prev_pan=32500.0, prev_tilt=25000.0), (32500.0, 25000.0))

    def test_part3_3_calibration_global_9x20_variants_huber_and_lut(self) -> None:
        # 1. Ideal 5-point truss head + observability note that k_pan/k_tilt are held at 1.0 on 5 pts
        true_ideal = FloorCalibrationModel(
            gun_x=-1.2, gun_y=9.5, gun_h=5.0, pan_offset_deg=-195.0, tilt_off_deg=-135.0, sign_pan=1, sign_tilt=1
        )
        m5 = _synth_global_measurements(true_ideal, count=5)
        cal_ideal = calibrate_fixture_global(m5, known_height_m=5.0, mount="truss")
        self.assertEqual(cal_ideal.status, "GOOD")
        self.assertLess(cal_ideal.rms_cm, 1.0)
        self.assertAlmostEqual(cal_ideal.gun_x, -1.2, delta=0.05)
        self.assertAlmostEqual(cal_ideal.gun_y, 9.5, delta=0.05)
        self.assertTrue(any("k_pan=k_tilt=1.0" in n for n in cal_ideal.observability_notes))

        # 2–5 & 7. Shifted zero, wrong scale (k_pan=1.04, k_tilt=0.96), inverted Pan, inverted Tilt, restricted range
        true_scaled = FloorCalibrationModel(
            gun_x=10.4,
            gun_y=8.0,
            gun_h=5.0,
            pan_offset_deg=142.0,
            tilt_off_deg=118.0,
            k_pan=1.04,
            k_tilt=0.96,
            sign_pan=-1,
            sign_tilt=-1,
            pan_raw_min=4000.0,
            pan_raw_max=61000.0,
        )
        m13 = _synth_global_measurements(true_scaled, count=13, noise_deg=0.05, seed=17)
        cal_scaled = calibrate_fixture_global(
            m13,
            known_height_m=5.0,
            mount="truss",
            pan_raw_min=4000.0,
            pan_raw_max=61000.0,
        )
        self.assertEqual(cal_scaled.sign_pan, -1)
        # Note: (p_off, t_off, sign_tilt=-1) and (p_off+180°, -180°-t_off, sign_tilt=+1) are exact gauge equivalents;
        # verify forward projection matches true_scaled across arbitrary raw pairs within < 10 cm!
        for test_m in m13:
            true_hit = true_scaled.project_raw_to_floor(test_m.pan_raw, test_m.tilt_raw)
            cal_hit = cal_scaled.project_raw_to_floor(test_m.pan_raw, test_m.tilt_raw)
            assert true_hit is not None and cal_hit is not None
            self.assertLess(math.hypot(true_hit[0] - cal_hit[0], true_hit[1] - cal_hit[1]) * 100.0, 10.0)
        self.assertAlmostEqual(cal_scaled.gun_x, 10.4, delta=0.12)
        self.assertAlmostEqual(cal_scaled.gun_y, 8.0, delta=0.12)
        self.assertAlmostEqual(cal_scaled.k_pan, 1.04, delta=0.02)
        self.assertAlmostEqual(cal_scaled.k_tilt, 0.96, delta=0.02)
        self.assertLess(cal_scaled.rms_cm, 5.0)
        self.assertIn("gun_x_m", cal_scaled.param_uncertainties)

        # 6. Non-linear head with Fritsch-Carlson monotone PCHIP LUT
        with self.assertRaises(CalibrationError):
            AxisLUT([0.0, 32768.0, 65535.0], [0.0, 200.0, 180.0])  # Non-monotone rejected!

        pan_lut = AxisLUT(
            raw_knots=[0.0, 16384.0, 32768.0, 49152.0, 65535.0],
            deg_knots=[0.0, 122.0, 270.0, 418.0, 540.0],  # S-curve belt non-linearity (±13°)
            boundary_policy="reject",
        )
        self.assertLess(pan_lut.verify_invertibility(samples=80), 1e-3)
        self.assertIsNone(pan_lut.raw_to_deg(-10.0))
        self.assertIsNone(pan_lut.deg_to_raw(560.0))

        true_lut_head = FloorCalibrationModel(
            gun_x=4.5, gun_y=-1.5, gun_h=5.0, pan_offset_deg=-270.0, tilt_off_deg=-135.0, pan_lut=pan_lut
        )
        m_lut = _synth_global_measurements(true_lut_head, count=9)
        cal_lut = calibrate_fixture_global(m_lut, known_height_m=5.0, pan_lut=pan_lut)
        self.assertLess(cal_lut.rms_cm, 1.0)
        self.assertAlmostEqual(cal_lut.gun_x, 4.5, delta=0.05)
        self.assertAlmostEqual(cal_lut.gun_y, -1.5, delta=0.05)
        # Serialization roundtrip preserves LUT & v3 diagnostics
        cal_lut_rt = FloorCalibrationModel.from_dict(cal_lut.to_dict())
        self.assertIsNotNone(cal_lut_rt.pan_lut)
        self.assertEqual(cal_lut_rt.schema_version, 3)

        # 8. Insufficient data (<5 pts) and collinear control points rejected clearly
        with self.assertRaises(CalibrationError):
            calibrate_fixture_global(m5[:4], known_height_m=5.0)
        collinear_meas = [
            CalibrationMeasurement(f"L{i}", 4.5, float(i * 4), m5[0].pan_raw + i * 200, m5[0].tilt_raw + i * 100)
            for i in range(5)
        ]
        with self.assertRaises(CalibrationError):
            calibrate_fixture_global(collinear_meas, known_height_m=5.0)

        # 9. Huber robust loss against 1 gross outlier + low-height h=0.7m floor head honesty
        m9_outlier = _synth_global_measurements(true_ideal, count=9, noise_deg=0.03, seed=5)
        m9_outlier[6] = CalibrationMeasurement(
            m9_outlier[6].point_id,
            m9_outlier[6].target_x,
            m9_outlier[6].target_y,
            m9_outlier[6].pan_raw + 2800.0,  # ~23° gross human mis-aim on M23!
            m9_outlier[6].tilt_raw,
        )
        cal_rob = calibrate_fixture_global(m9_outlier, known_height_m=5.0)
        self.assertAlmostEqual(cal_rob.gun_x, -1.2, delta=0.35)
        self.assertAlmostEqual(cal_rob.gun_y, 9.5, delta=0.35)
        self.assertEqual(cal_rob.point_diagnostics[6].status, "UNRELIABLE")
        self.assertEqual(cal_rob.status, "DEGRADED")

        # Low-height h=0.7m floor head on 9x20m floor: no 0.15m collapse, honest DEGRADED grazing status
        true_low = FloorCalibrationModel(
            gun_x=4.5, gun_y=-1.2, gun_h=0.7, pan_offset_deg=-270.0, tilt_off_deg=-135.0
        )
        m9_low = _synth_global_measurements(true_low, count=9, noise_deg=0.08, seed=23)
        cal_low = calibrate_fixture_global(m9_low, known_height_m=0.7, mount="floor")
        self.assertAlmostEqual(cal_low.gun_x, 4.5, delta=0.15)
        self.assertAlmostEqual(cal_low.gun_y, -1.2, delta=0.25)
        self.assertLess(cal_low.min_grazing_deg, 3.0)
        self.assertEqual(cal_low.status, "DEGRADED")
        self.assertTrue(any("Пологие лучи" in w for w in cal_low.warnings))

    def test_part3_4_8bit_vs_16bit_dmx_encoding_and_realistic_status(self) -> None:
        prof_8 = FixtureProfile.from_json(ROOT / "config/profiles/beam_250_18ch.json")
        prof_16 = FixtureProfile.from_json(ROOT / "config/profiles/7r_beam_16ch.json")
        self.assertEqual((prof_8.pan_bits, prof_8.tilt_bits, prof_8.is_8bit_xy), (8, 8, True))
        self.assertEqual((prof_16.pan_bits, prof_16.tilt_bits, prof_16.is_8bit_xy), (16, 16, False))

        # 8-bit single rounding check: raw = 256.8 * (65535/255) -> rounds to 128 for 32896, whereas >> 8 truncates 32767 to 127
        fx8 = Fixture("b8", "Beam250", prof_8, start_address=1, invert_pan=True, calibrated_raw_mode=True)
        fx16 = Fixture("b16", "7R", prof_16, start_address=1, invert_pan=True, calibrated_raw_mode=True)
        # Value 32767: 32767 * 255 / 65535 = 127.498 -> 127; value 32890: 32890 * 255 / 65535 = 127.976 -> 128!
        # Note: 32890 >> 8 is still 128, whereas 32700 * 255 / 65535 = 127.23 -> 127, and 32640 (127*257=32639):
        # Take 32760: 32760 >> 8 = 127, while 32800 >> 8 = 128; take 256: 256 >> 8 = 1, 200 >> 8 = 0, while 200*255/65535 = 0.778 -> rounds to 1!
        fx8.set_aim_u16(200.0, 41234.0, snap=True)
        fx16.set_aim_u16(41234.0, 12345.0, snap=True)
        buf8 = bytearray(512)
        buf16 = bytearray(512)
        fx8.write_dmx(buf8)
        fx16.write_dmx(buf16)
        self.assertEqual(buf8[prof_8.channels["pan"] - 1], 1)  # Rounded (0.78 -> 1), NOT truncated (200 >> 8 == 0)!
        # calibrated_raw_mode=True must NOT apply post-IK invert_pan!
        self.assertEqual(buf16[prof_16.channels["pan"] - 1], 41234 >> 8)
        self.assertEqual(buf16[prof_16.channels["pan_fine"] - 1], 41234 & 0xFF)
        self.assertEqual(buf16[prof_16.channels["tilt"] - 1], 12345 >> 8)
        self.assertEqual(buf16[prof_16.channels["tilt_fine"] - 1], 12345 & 0xFF)

        # Calibrating an 8-bit head on the 9 x 20 m floor succeeds with realistic DEGRADED status
        true_8bit = FloorCalibrationModel(
            gun_x=-0.5, gun_y=6.0, gun_h=5.0, pan_offset_deg=-220.0, tilt_off_deg=-135.0, pan_bits=8, tilt_bits=8
        )
        m9_8bit = _synth_global_measurements(true_8bit, count=9)
        cal_8bit = calibrate_fixture_global(m9_8bit, known_height_m=5.0, pan_bits=8, tilt_bits=8)
        self.assertEqual(cal_8bit.status, "DEGRADED")
        self.assertTrue(any("8-битный" in w for w in cal_8bit.warnings))
        err_map = compute_floor_error_map(cal_8bit, nx=5, ny=5)
        self.assertEqual(len(err_map), 25)
        self.assertGreater(float(err_map[-1]["quant_error_cm"]), 10.0)  # type: ignore[arg-type]

    def test_part3_5_trajectories_lines_circles_branch_switch_limits_and_blanking(self) -> None:
        # 1. Adaptive floor discretization: segment passing right by a h=0.7m head refines finer than 8 cm!
        low_head = FloorCalibrationModel(
            gun_x=4.5, gun_y=2.0, gun_h=0.7, pan_offset_deg=-270.0, tilt_off_deg=-135.0
        )
        near_sub = subdivide_floor_polyline([(4.0, 2.2), (5.0, 2.2)], max_step_m=0.08, model=low_head)
        far_sub = subdivide_floor_polyline([(4.0, 19.0), (5.0, 19.0)], max_step_m=0.08, model=low_head)
        self.assertGreater(len(near_sub), len(far_sub) + 15)

        # 2. Straight line, diagonal, and full 9 x 20 m perimeter walk on calibrated truss head
        truss = FloorCalibrationModel(
            gun_x=-1.5, gun_y=10.0, gun_h=5.0, pan_offset_deg=-180.0, tilt_off_deg=-135.0
        )
        for path, is_closed in (
            ([(1.0, 1.0), (8.0, 19.0)], False),
            ([(0.0, 0.0), (9.0, 0.0), (9.0, 20.0), (0.0, 20.0)], True),
        ):
            traj = plan_floor_trajectory(truss, path, max_step_m=0.12, closed=is_closed, total_duration_s=6.0)
            self.assertGreater(len(traj), 50)
            self.assertFalse(any(s.blank for s in traj))
            if is_closed:
                self.assertEqual(traj[0].branch_id, traj[-1].branch_id)
                self.assertLess(abs(traj[0].pan_raw - traj[-1].pan_raw), 50.0)
            for s in traj:
                hit = truss.project_raw_to_floor(s.pan_raw, s.tilt_raw)
                assert hit is not None
                self.assertLess(math.hypot(hit[0] - s.x, hit[1] - s.y) * 100.0, 0.5)

        # 3. Multiple circles around nadir directly under an overhead head (pan_range=370° forces branch/turn switch!)
        overhead = FloorCalibrationModel(
            gun_x=4.5,
            gun_y=10.0,
            gun_h=5.0,
            pan_range_deg=370.0,
            tilt_range_deg=270.0,
            pan_offset_deg=-185.0,
            tilt_off_deg=-135.0,
            max_pan_speed_deg_s=300.0,
            max_tilt_speed_deg_s=240.0,
        )
        two_loops = [
            (4.5 + 2.0 * math.cos(2.0 * math.pi * k / 40), 10.0 + 2.0 * math.sin(2.0 * math.pi * k / 40))
            for k in range(81)
        ]
        circle_traj = plan_floor_trajectory(overhead, two_loops, max_step_m=0.25, closed=False, total_duration_s=8.0)
        blanks = [s for s in circle_traj if s.blank]
        self.assertGreaterEqual(len(blanks), 1, "Unavoidable wrap beyond 370° pan must trigger physics blanking")
        self.assertGreater(blanks[0].blank_hold_s, 0.3)

        # Verify DMXEngine + Fixture.hold_blanking keeps shutter closed and snaps Pan without EMA drag
        mock = MockDriver()
        mock.open()
        eng = DMXEngine(driver=mock, smoothing=0.25)
        prof = FixtureProfile.from_json(ROOT / "config/profiles/7r_beam_16ch.json")
        fx = Fixture("ov1", "Overhead", prof, start_address=1, calibrated_raw_mode=True)
        fx.dimmer = 255
        fx.set_aim_u16(5000.0, 32000.0, snap=True)
        eng.add_fixture(fx)
        fx.hold_blanking(0.5, now=10.0)
        fx.set_aim_u16(58000.0, 32000.0)
        frame_during = eng.tick(now=10.1)
        self.assertEqual(frame_during[prof.channels["dimmer"] - 1], 0)
        self.assertEqual(frame_during[prof.channels["shutter"] - 1], prof.shutter_closed)
        self.assertEqual(fx.current_pan, 58000.0)  # Snapped immediately while blanked!
        frame_after = eng.tick(now=10.6)
        self.assertEqual(frame_after[prof.channels["dimmer"] - 1], 255)
        mock.close()

        # 4. Trajectory crossing an unreachable zone bridges gap with blank=True
        narrow = FloorCalibrationModel(
            gun_x=4.5,
            gun_y=-1.0,
            gun_h=5.0,
            pan_offset_deg=-270.0,
            tilt_off_deg=-135.0,
            tilt_raw_min=19000.0,
            tilt_raw_max=24000.0,  # Annular reachable band (~3..6 m); Y=0.1 m right under head is unreachable
        )
        # Path goes from reachable Y=3 -> unreachable Y=0.2 -> reachable Y=3
        gapped = plan_floor_trajectory(narrow, [(4.5, 3.5), (4.5, 0.1), (4.5, 3.5)], max_step_m=0.15)
        self.assertGreater(len(gapped), 4)
        self.assertTrue(any(s.blank for s in gapped))

    def test_part3_6_calibration_wizard_ui_and_diagnostics(self) -> None:
        venue = VenueConfig.load(ROOT / "config/venue.json")
        pl = venue.fixtures[0]
        fx = pl.create_fixture(ROOT / "config/profiles")
        true_m = FloorCalibrationModel(
            width_m=venue.width_m,
            length_m=venue.depth_m,
            gun_x=1.2,
            gun_y=6.1,
            gun_h=0.7,
            pan_offset_deg=-180.0,
            tilt_off_deg=-135.0,
        )
        meas9 = _synth_global_measurements(true_m, count=9)

        markers: list[tuple[float, float]] = []
        dlg = CalibrationDialog(pl, fx, lambda u, v: markers.append((u, v)), venue_w=venue.width_m, venue_d=venue.depth_m)
        self.assertTrue(fx.calibrated_raw_mode)
        dlg.pts_combo.setCurrentIndex(1)  # 9 points
        self.assertEqual(dlg._required_count(), 9)
        for idx, m in enumerate(meas9):
            dlg._select_point(idx)
            dlg._set_sliders(m.pan_raw, m.tilt_raw)
            dlg._record_active_point()

        self.assertIsNotNone(dlg._candidate_model)
        assert dlg._candidate_model is not None
        self.assertEqual(dlg.diag_table.rowCount(), 9)
        self.assertEqual(len(dlg.preview.error_grid), 150)
        dlg._on_accept()
        self.assertIsNotNone(dlg.accepted_model)

    def test_3d_aerial_ik_and_waltz_concert_scenes_playback(self) -> None:
        from models.scene import CuePlayer, ShowBook

        venue = VenueConfig.load(ROOT / "config/venue.json")
        show = ShowBook.load(ROOT / "config/show.json")
        fmap = {pl.id: pl.create_fixture(ROOT / "config/profiles") for pl in venue.fixtures}

        # 1. Verify 3D aerial IK (including Z > gun_h pointing upward into air!) on real 7R Beam 2
        pl_7r2 = next(pl for pl in venue.fixtures if pl.id == "7r_2")
        assert pl_7r2.floor_cal is not None
        fc = pl_7r2.floor_cal
        for z in (0.0, 2.5, 5.5, 7.5):
            cands, reason = fc.ik_candidates(10.0, 4.5, z=z)
            self.assertEqual(reason, "OK")
            self.assertGreaterEqual(len(cands), 1)
            vx, vy, vz = fc.floor_to_gun_vec(10.0, 4.5, z=z)
            vn = math.sqrt(vx * vx + vy * vy + vz * vz)
            ray = fc.forward_ray(cands[0].pan_raw, cands[0].tilt_raw)
            assert ray is not None
            dot = (ray[0] * vx + ray[1] * vy + ray[2] * vz) / vn
            self.assertGreater(dot, 0.99995, f"3D forward mismatch at z={z}: dot={dot}")

        # 2. Verify both new 3D scenes ([6] Waltz & [7] Concert) play across a full cycle with 0 dropouts
        by_hk = {c.hotkey: c for c in show.cues if c.hotkey}
        self.assertIn("6", by_hk)
        self.assertIn("7", by_hk)
        cal_ids = [pl.id for pl in venue.fixtures if pl.floor_cal is not None]
        self.assertEqual(len(cal_ids), 14)

        player = CuePlayer()
        for hk in ("6", "7"):
            cue = by_hk[hk]
            player.trigger(cue, venue, fmap, now_t=0.0)
            for step in range(40):
                player.update(venue, fmap, now_t=2.5 + step * 0.25)
                for fid in cal_ids:
                    self.assertFalse(fmap[fid].blanked, f"Unexpected blank/unreachable on {fid} in [{hk}] at step {step}")


if __name__ == "__main__":
    unittest.main()
