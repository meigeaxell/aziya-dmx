from __future__ import annotations

import unittest
from unittest import mock

from core.drivers.artnet_driver import ArtNetDriver
from core.floor_calibration import (
    FloorCalibrationModel,
    build_global_control_points,
    calibrate_floor,
    plan_floor_trajectory,
)
from core.script_exporter import STANDALONE_TEMPLATE


class CalibrationFixesTests(unittest.TestCase):
    def test_from_dict_default_gun_h_and_mount(self) -> None:
        model = FloorCalibrationModel.from_dict({})
        default_model = FloorCalibrationModel()
        self.assertEqual(model.gun_h, 1.7)
        self.assertEqual(model.mount, "floor")
        self.assertEqual(model.gun_h, default_model.gun_h)
        self.assertEqual(model.mount, default_model.mount)

    def test_9pt_calibration_condition_number_and_scales(self) -> None:
        ref = FloorCalibrationModel(
            gun_x=10.0,
            gun_y=-2.0,
            gun_h=3.5,
            pan_offset_deg=15.0,
            tilt_off_deg=-10.0,
            k_pan=1.03,
            k_tilt=0.97,
            sign_pan=1,
            sign_tilt=1,
            width_m=20.0,
            length_m=9.0,
        )
        raw_points: list[tuple[float, float]] = []
        for _pid, _title, tx, ty in build_global_control_points(20.0, 9.0):
            cand, reason = ref.solve_ik(tx, ty)
            self.assertIsNotNone(cand, msg=f"IK failed: {reason}")
            assert cand is not None
            raw_points.append((cand.pan_raw, cand.tilt_raw))

        fitted = calibrate_floor(
            raw_points,
            known_height_m=3.5,
            floor_width_m=20.0,
            floor_length_m=9.0,
            hint_xy=(10.0, -2.0),
        )
        self.assertEqual(fitted.status, "GOOD")
        self.assertGreaterEqual(fitted.condition_number, 1.0)
        self.assertLess(fitted.condition_number, 1000.0)
        self.assertLess(fitted.rms_cm, 1.0)
        self.assertLess(abs(fitted.k_pan - 1.03), 0.02)
        self.assertLess(abs(fitted.k_tilt - 0.97), 0.02)

    def test_dp_trajectory_nonuniform_segments(self) -> None:
        ref = FloorCalibrationModel(
            gun_x=10.0,
            gun_y=-2.0,
            gun_h=3.5,
            pan_offset_deg=15.0,
            tilt_off_deg=-10.0,
            width_m=20.0,
            length_m=9.0,
        )
        samples = plan_floor_trajectory(
            ref,
            [(2.0, 2.0), (18.0, 7.0), (10.0, 4.5)],
            max_step_m=0.5,
            total_duration_s=3.0,
        )
        self.assertGreaterEqual(len(samples), 5)
        self.assertTrue(all(not s.blank for s in samples))

    def test_script_exporter_solve_floor_ik_guards_and_parity(self) -> None:
        namespace: dict[str, object] = {}
        code = STANDALONE_TEMPLATE.replace("__SHOW_JSON_STR__", '"{}"').replace("__NAMED_RGBW_STR__", "{}")
        exec(code, namespace)
        solve_floor_ik = namespace["solve_floor_ik"]  # type: ignore[assignment]

        ref = FloorCalibrationModel(
            gun_x=10.0,
            gun_y=-2.0,
            gun_h=3.5,
            pan_offset_deg=15.0,
            tilt_off_deg=-10.0,
            width_m=20.0,
            length_m=9.0,
        )
        base_fc = ref.to_dict()

        fc_zero_h = dict(base_fc, gun_h=0.0)
        self.assertEqual(solve_floor_ik({"floor_cal": fc_zero_h}, 0.5, 0.5, 32768.0, 32768.0), (32768.0, 32768.0, True))

        fc_zero_k = dict(base_fc, k_pan=0.0)
        self.assertEqual(solve_floor_ik({"floor_cal": fc_zero_k}, 0.5, 0.5, 32768.0, 32768.0), (32768.0, 32768.0, True))

        pan_e, tilt_e, _jump_e = solve_floor_ik({"floor_cal": base_fc}, 0.5, 0.5, 32768.0, 32768.0)
        cand, _ = ref.solve_ik(10.0, 4.5, prev_pan_raw=32768.0, prev_tilt_raw=32768.0)
        self.assertIsNotNone(cand)
        assert cand is not None
        self.assertLess(abs(pan_e - cand.pan_raw), 5.0)
        self.assertLess(abs(tilt_e - cand.tilt_raw), 5.0)
        _, _, small_jump = solve_floor_ik({"floor_cal": base_fc}, 0.52, 0.5, cand.pan_raw, cand.tilt_raw)
        self.assertFalse(small_jump)

    def test_artnet_driver_closes_socket_on_setsockopt_failure(self) -> None:
        mock_sock = mock.MagicMock()
        mock_sock.setsockopt.side_effect = OSError("broadcast denied")
        with mock.patch("core.drivers.artnet_driver.socket.socket", return_value=mock_sock):
            drv = ArtNetDriver(host="255.255.255.255")
            with self.assertRaises(OSError):
                drv.open()
        mock_sock.close.assert_called_once()
        self.assertIsNone(drv._sock)


if __name__ == "__main__":
    unittest.main()
