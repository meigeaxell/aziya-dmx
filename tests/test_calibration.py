from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from core.calibration import (
    DEFAULT_TILT_VERTICAL_RAW,
    HALL_LANDMARKS,
    RAW_MAX,
    CalibrationError,
    FixtureCalibration,
    append_calibration_log,
    calibrate_single_point,
)
from core.script_exporter import STANDALONE_TEMPLATE
from models.fixture import Fixture, FixtureProfile
from models.venue import FixturePlacement


class SinglePointCalibrationTests(unittest.TestCase):
    def test_truss_single_point_recovers_exact_position_and_ik(self) -> None:
        # Эталонная пушка на ферме h=6.0 м в точке (-4.0, -3.0), Pan=0 смотрит на Вход-Выход (-90°)
        ref = FixtureCalibration(
            gun_x=-4.0,
            gun_y=-3.0,
            gun_h=6.0,
            landmark_id="entrance",
            landmark_deg=-90.0,
            pan_fine_deg=7.5,
            tilt_vertical_raw=DEFAULT_TILT_VERTICAL_RAW,
            sign_pan=1,
            sign_tilt=1,
            mount="truss",
            width_m=20.0,
            length_m=9.0,
        )
        cand_c, reason = ref.solve_ik(0.0, 0.0)
        self.assertEqual(reason, "OK")
        assert cand_c is not None

        # Калибруем только по высоте h=6.0, ориентиру + довороту и наведению в центр (0, 0)
        cal = calibrate_single_point(
            known_height_m=6.0,
            center_pan_raw=cand_c.pan_raw,
            center_tilt_raw=cand_c.tilt_raw,
            landmark_id="entrance",
            pan_fine_deg=7.5,
            mount="truss",
        )
        self.assertAlmostEqual(cal.gun_x, -4.0, places=3)
        self.assertAlmostEqual(cal.gun_y, -3.0, places=3)
        self.assertAlmostEqual(cal.stage_gun_x, 6.0, places=3)
        self.assertAlmostEqual(cal.stage_gun_y, 1.5, places=3)

        # Проекция центральных raw-углов должна бить ровно в (0, 0)
        hit0 = cal.project_raw_to_floor(cal.center_pan_raw, cal.center_tilt_raw)
        self.assertIsNotNone(hit0)
        assert hit0 is not None
        self.assertAlmostEqual(hit0[0], 0.0, places=5)
        self.assertAlmostEqual(hit0[1], 0.0, places=5)

        # Проверка IK на всех 4 ориентирах зала + 3D-точка в воздухе (z=2.5 м)
        for tx, ty in ((0.0, 0.0), (10.0, 0.0), (-10.0, 0.0), (0.0, -4.5), (0.0, 4.5)):
            cand, r = cal.solve_ik(tx, ty)
            self.assertEqual(r, "OK")
            assert cand is not None
            hit = cal.project_raw_to_floor(cand.pan_raw, cand.tilt_raw)
            self.assertIsNotNone(hit)
            assert hit is not None
            self.assertLess(math.hypot(hit[0] - tx, hit[1] - ty), 1e-3)

        air_cand, air_r = cal.solve_ik(5.0, 2.0, z=2.5)
        self.assertEqual(air_r, "OK")
        assert air_cand is not None
        ray = cal.forward_ray(air_cand.pan_raw, air_cand.tilt_raw)
        assert ray is not None
        vx, vy, vz = 5.0 - cal.gun_x, 2.0 - cal.gun_y, 2.5 - cal.gun_h
        vl = math.sqrt(vx * vx + vy * vy + vz * vz)
        dot = (ray[0] * vx + ray[1] * vy + ray[2] * vz) / vl
        self.assertGreater(dot, 0.99999)

    def test_floor_mount_calibration_and_all_landmarks(self) -> None:
        for lid, _lbl, deg in HALL_LANDMARKS:
            ref = FixtureCalibration(
                gun_x=3.0,
                gun_y=2.0,
                gun_h=1.8,
                landmark_id=lid,
                landmark_deg=deg,
                mount="floor",
            )
            cand_c, reason = ref.solve_ik(0.0, 0.0)
            self.assertEqual(reason, "OK")
            assert cand_c is not None
            cal = calibrate_single_point(
                known_height_m=1.8,
                center_pan_raw=cand_c.pan_raw,
                center_tilt_raw=cand_c.tilt_raw,
                landmark_id=lid,
                mount="floor",
            )
            self.assertAlmostEqual(cal.gun_x, 3.0, places=3)
            self.assertAlmostEqual(cal.gun_y, 2.0, places=3)

    def test_rejects_upward_beam_and_ignores_legacy_v3_dict(self) -> None:
        with self.assertRaises(CalibrationError):
            # На полу при tilt=32768 луч смотрит строго вверх (uz = +1) -> ошибка
            calibrate_single_point(
                known_height_m=1.7,
                center_pan_raw=0.0,
                center_tilt_raw=DEFAULT_TILT_VERTICAL_RAW,
                mount="floor",
            )

        self.assertIsNone(FixtureCalibration.from_dict({"schema_version": 3, "gun_x": 1.0}))

        cal = FixtureCalibration(gun_x=-2.5, gun_y=1.2, gun_h=5.5, landmark_id="laser", landmark_deg=90.0)
        restored = FixtureCalibration.from_dict(cal.to_dict())
        self.assertIsNotNone(restored)
        assert restored is not None
        self.assertAlmostEqual(restored.gun_x, -2.5, places=3)
        self.assertAlmostEqual(restored.gun_y, 1.2, places=3)
        self.assertEqual(restored.landmark_id, "laser")

    def test_script_exporter_parity_and_logging(self) -> None:
        ns: dict[str, object] = {}
        code = STANDALONE_TEMPLATE.replace("__SHOW_JSON_STR__", '"{}"').replace("__NAMED_RGBW_STR__", "{}")
        exec(code, ns)
        solve_floor_ik = ns["solve_floor_ik"]  # type: ignore[assignment]

        cal = FixtureCalibration(gun_x=-5.0, gun_y=-2.0, gun_h=6.0, landmark_id="newlyweds", landmark_deg=0.0, mount="truss")
        pan_e, tilt_e, _jump = solve_floor_ik({"floor_cal": cal.to_dict()}, 0.75, 0.25, RAW_MAX * 0.5, RAW_MAX * 0.5)
        tx, ty = cal.uv_to_centered_xy(0.75, 0.25)
        cand, reason = cal.solve_ik(tx, ty, prev_pan_raw=RAW_MAX * 0.5, prev_tilt_raw=RAW_MAX * 0.5)
        self.assertEqual(reason, "OK")
        assert cand is not None
        self.assertLess(abs(pan_e - cand.pan_raw), 2.0)
        self.assertLess(abs(tilt_e - cand.tilt_raw), 2.0)

        with tempfile.TemporaryDirectory() as tmp:
            log_p = Path(tmp) / "cal.log"
            append_calibration_log(log_p, "Beam 1", cal)
            self.assertIn("Beam 1", log_p.read_text(encoding="utf-8"))

    def test_calibration_dialog_ui_workflow(self) -> None:
        from PySide6.QtWidgets import QApplication
        from ui.calibration_dialog import CalibrationDialog

        app = QApplication.instance() or QApplication([])
        _ = app
        profile = FixtureProfile.from_json(Path("config/profiles/generic_beam_16ch.json"))
        pl = FixturePlacement(
            id="h1", name="Head 1", profile_file="generic_beam_16ch.json",
            start_address=1, x_m=10.0, y_m=0.0, z_m=5.0, mount="truss",
        )
        fx = Fixture(id=pl.id, name=pl.name, profile=profile, start_address=pl.start_address)
        dlg = CalibrationDialog(pl, fx, lambda _u, _v: None, venue_w=20.0, venue_d=9.0)
        dlg.height_spin.setValue(5.0)
        dlg._send_raw(12000, 38000)
        dlg._capture_center()
        self.assertIsNotNone(dlg._candidate_model)
        dlg.fine_slider.setValue(100)  # +10.0°
        self.assertAlmostEqual(dlg._candidate_model.pan_fine_deg, 10.0, places=2)  # type: ignore[union-attr]
        dlg._on_accept()
        self.assertIsNotNone(dlg.accepted_model)
        dlg.close()


if __name__ == "__main__":
    unittest.main()
