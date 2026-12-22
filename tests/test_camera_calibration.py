from __future__ import annotations

import math
import unittest
from pathlib import Path
from unittest import mock

from core.camera_calibration import (
    FloorHomography,
    LocalCameraClient,
    PhoneCameraClient,
    detect_beam_spot,
    discover_local_cameras,
    is_local_camera_source,
    open_camera_client,
    run_batch_auto_calibration,
)
from core.floor_calibration import FloorCalibrationModel
from models.fixture import Fixture, FixtureProfile
from models.venue import FixturePlacement, VenueConfig


def _render_synthetic_frame(
    w: int,
    h: int,
    spots_px: list[tuple[float, float, float]],
    bg_level: int = 20,
) -> bytes:
    buf = bytearray([bg_level] * (w * h))
    for sx, sy, amp in spots_px:
        x0 = max(0, int(sx) - 6)
        x1 = min(w - 1, int(sx) + 6)
        y0 = max(0, int(sy) - 6)
        y1 = min(h - 1, int(sy) + 6)
        for py in range(y0, y1 + 1):
            row = py * w
            dy = py - sy
            for px in range(x0, x1 + 1):
                dx = px - sx
                val = int(round(amp * math.exp(-(dx * dx + dy * dy) / 3.5)))
                if val > 0:
                    buf[row + px] = min(255, buf[row + px] + val)
    return bytes(buf)


class CameraCalibrationTests(unittest.TestCase):
    def setUp(self) -> None:
        # Перспективная трапеция танцпола 20x9 м в кадре 320x240
        self.corners = [(40.0, 210.0), (280.0, 210.0), (245.0, 70.0), (75.0, 70.0)]
        self.hom = FloorHomography(self.corners, floor_width_m=20.0, floor_length_m=9.0)

    def test_homography_roundtrip_corners_and_center(self) -> None:
        expected_world = [(0.0, 0.0), (20.0, 0.0), (20.0, 9.0), (0.0, 9.0)]
        for (px, py), (wx, wy) in zip(self.corners, expected_world):
            res = self.hom.pixel_to_floor(px, py)
            self.assertIsNotNone(res)
            assert res is not None
            self.assertAlmostEqual(res[0], wx, places=4)
            self.assertAlmostEqual(res[1], wy, places=4)

        c_px = self.hom.floor_to_pixel(10.0, 4.5)
        self.assertIsNotNone(c_px)
        assert c_px is not None
        c_back = self.hom.pixel_to_floor(*c_px)
        self.assertIsNotNone(c_back)
        assert c_back is not None
        self.assertAlmostEqual(c_back[0], 10.0, places=4)
        self.assertAlmostEqual(c_back[1], 4.5, places=4)

    def test_detect_beam_spot_ignores_out_of_floor_glare(self) -> None:
        w, h = 320, 240
        dark = _render_synthetic_frame(w, h, [], bg_level=22)
        target_px = self.hom.floor_to_pixel(12.5, 5.2)
        assert target_px is not None
        # Ярчайшая лампа пушки на ферме вне танцпола (160, 15) + реальное пятно на полу
        lit = _render_synthetic_frame(w, h, [(160.0, 15.0, 235.0), (target_px[0], target_px[1], 170.0)], bg_level=22)

        det = detect_beam_spot(dark, lit, w, h, self.hom)
        self.assertIsNotNone(det)
        assert det is not None
        self.assertLess(math.hypot(det.floor_x - 12.5, det.floor_y - 5.2), 0.15)

    def test_batch_auto_calibration_end_to_end_9pt_and_5pt(self) -> None:
        profile = FixtureProfile.from_json(Path("config/profiles/generic_beam_16ch.json"))
        true_models = {
            "fx_1": FloorCalibrationModel(
                gun_x=10.0, gun_y=-2.0, gun_h=3.6, pan_offset_deg=12.0, tilt_off_deg=-8.0,
                sign_pan=1, sign_tilt=1, width_m=20.0, length_m=9.0,
            ),
            "fx_2": FloorCalibrationModel(
                gun_x=2.5, gun_y=-1.5, gun_h=4.2, pan_offset_deg=-25.0, tilt_off_deg=-15.0,
                sign_pan=1, sign_tilt=1, width_m=20.0, length_m=9.0,
            ),
        }
        placements = [
            FixturePlacement(id="fx_1", name="Head 1", profile_file="generic_beam_16ch.json", start_address=1, x_m=10.0, y_m=0.0, z_m=3.6, mount="floor"),
            FixturePlacement(id="fx_2", name="Head 2", profile_file="generic_beam_16ch.json", start_address=17, x_m=2.5, y_m=0.0, z_m=4.2, mount="floor"),
        ]
        fixtures_map = {
            pl.id: Fixture(id=pl.id, name=pl.name, profile=profile, start_address=pl.start_address)
            for pl in placements
        }

        w, h = 320, 240

        def virtual_camera() -> tuple[int, int, bytes, float, float]:
            spots: list[tuple[float, float, float]] = []
            for fid, fx in fixtures_map.items():
                if fx.blanked or fx.dimmer <= 10:
                    continue
                hit = true_models[fid].project_raw_to_floor(fx.target_pan, fx.target_tilt, min_grazing_deg=0.5)
                if hit is not None and self.hom.is_inside_floor(hit[0], hit[1], margin_m=0.6):
                    px_pt = self.hom.floor_to_pixel(hit[0], hit[1])
                    if px_pt is not None:
                        spots.append((px_pt[0], px_pt[1], 190.0))
            return w, h, _render_synthetic_frame(w, h, spots, bg_level=18), 1.0, 1.0

        # 9-точечная массовая автокалибровка 2 пушек подряд с нуля (без предыдущей floor_cal)
        res9 = run_batch_auto_calibration(
            placements=placements,
            fixtures_map=fixtures_map,
            venue_w=20.0,
            venue_d=9.0,
            homography=self.hom,
            capture_gray_fn=virtual_camera,
            num_points=9,
            settle_s=0.0,
            dark_settle_s=0.0,
        )
        self.assertEqual(len(res9), 2)
        for r in res9:
            self.assertIsNotNone(r.model, msg=f"AutoCal failed for {r.fixture_name}: {r.error}")
            assert r.model is not None
            self.assertEqual(r.points_captured, 9)
            self.assertLess(r.model.rms_cm, 15.0)
            tm = true_models[r.fixture_id]
            self.assertLess(math.hypot(r.model.gun_x - tm.gun_x, r.model.gun_y - tm.gun_y), 0.35)

        # 5-точечный режим для одной пушки
        res5 = run_batch_auto_calibration(
            placements=[placements[0]],
            fixtures_map=fixtures_map,
            venue_w=20.0,
            venue_d=9.0,
            homography=self.hom,
            capture_gray_fn=virtual_camera,
            num_points=5,
            settle_s=0.0,
            dark_settle_s=0.0,
        )
        self.assertEqual(len(res5), 1)
        self.assertIsNotNone(res5[0].model)
        self.assertEqual(res5[0].points_captured, 5)

    def test_phone_camera_url_normalization(self) -> None:
        c1 = PhoneCameraClient("192.168.43.1:8080")
        self.assertEqual(c1.shot_url, "http://192.168.43.1:8080/shot.jpg")
        self.assertEqual(c1.stream_url, "http://192.168.43.1:8080/video")

        c2 = PhoneCameraClient("http://192.168.43.1:4747")
        self.assertEqual(c2.stream_url, "http://192.168.43.1:4747/video")

    def test_local_camera_discovery_iriun_scrcpy_and_factory(self) -> None:
        import tempfile

        self.assertTrue(is_local_camera_source("v4l2:///dev/video2"))
        self.assertTrue(is_local_camera_source("/dev/video0"))
        self.assertTrue(is_local_camera_source("cam://0"))
        self.assertTrue(is_local_camera_source("1"))
        self.assertFalse(is_local_camera_source("http://192.168.43.1:8080/video"))

        c_v4l2 = open_camera_client("v4l2:///dev/video2")
        self.assertIsInstance(c_v4l2, LocalCameraClient)
        assert isinstance(c_v4l2, LocalCameraClient)
        self.assertEqual(c_v4l2.device, "/dev/video2")

        c_http = open_camera_client("http://192.168.43.1:8080/video")
        self.assertIsInstance(c_http, PhoneCameraClient)

        with tempfile.TemporaryDirectory() as tmp:
            sysfs = Path(tmp)
            (sysfs / "video0").mkdir()
            (sysfs / "video0" / "name").write_text("Integrated Webcam\n", encoding="utf-8")
            (sysfs / "video2").mkdir()
            (sysfs / "video2" / "name").write_text("Iriun Webcam\n", encoding="utf-8")
            (sysfs / "video4").mkdir()
            (sysfs / "video4" / "name").write_text("scrcpy-cam\n", encoding="utf-8")

            cams = discover_local_cameras(sysfs_root=sysfs)
            self.assertEqual(len(cams), 3)
            # Виртуальные камеры телефона (Iriun / scrcpy) должны идти раньше встроенной вебки
            self.assertIn("Iriun Webcam", cams[0].app_name)
            self.assertEqual(cams[0].stream_url, "v4l2:///dev/video2")
            self.assertIn("scrcpy-cam", cams[1].app_name)
            self.assertEqual(cams[1].stream_url, "v4l2:///dev/video4")
            self.assertIn("Integrated Webcam", cams[2].app_name)

        # Проверка ffmpeg-пайпа для /dev/video2 на Linux без cv2
        fake_jpeg = b"\xff\xd8\xff\xe0FAKEJPEG\xff\xd9"
        fake_proc = mock.MagicMock(returncode=0, stdout=fake_jpeg, stderr=b"")
        with mock.patch("core.camera_calibration.shutil.which", return_value="/usr/bin/ffmpeg"), mock.patch(
            "core.camera_calibration.subprocess.run", return_value=fake_proc
        ) as run_mock:
            data = c_v4l2._grab_via_ffmpeg(3.0)
            self.assertEqual(data, fake_jpeg)
            run_mock.assert_called_once()

    def test_3d_canvas_updates_fixture_height_immediately(self) -> None:
        from PySide6.QtWidgets import QApplication
        from ui.canvas_3d import Stage3DWidget
        from ui.canvas_widget import StageScene

        app = QApplication.instance() or QApplication([])
        _ = app
        pl = FixturePlacement(
            id="h1", name="Beam", profile_file="generic_beam_16ch.json",
            start_address=1, x_m=10.0, y_m=0.0, z_m=2.0, mount="floor",
        )
        venue = VenueConfig(fixtures=[pl])
        c3d = Stage3DWidget(venue=venue, stage_scene=StageScene(venue))

        pos1, _ = c3d._fixture_pos_and_ray(pl, None)
        self.assertAlmostEqual(pos1[2], 2.0, places=3)

        pl.z_m = 6.75
        pos2, _ = c3d._fixture_pos_and_ray(pl, None)
        self.assertAlmostEqual(pos2[2], 6.75, places=3)

        # Даже при наличии floor_cal изменение z_m сразу отражается на 3D-канвасе
        pl.apply_floor_calibration(FloorCalibrationModel(gun_x=10.0, gun_y=-1.0, gun_h=3.0))
        pl.z_m = 7.4
        pos3, _ = c3d._fixture_pos_and_ray(pl, None)
        self.assertAlmostEqual(pos3[2], 7.4, places=3)


if __name__ == "__main__":
    unittest.main()
