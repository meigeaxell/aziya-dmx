from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from core.path_player import PointUV
from models.fixture import Fixture, U16_MAX
from models.venue import FixturePlacement, VenueConfig
from ui.canvas_widget import StageScene

Vec3 = tuple[float, float, float]
NEAR_Z = 0.25


def _v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_norm(a: Vec3) -> Vec3:
    n = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if n < 1e-9:
        return (1.0, 0.0, 0.0)
    return (a[0] / n, a[1] / n, a[2] / n)


class Stage3DWidget(QWidget):
    """
    3D-визуализатор зала от лица оператора («Я тут» на схеме зала).
    Разделяет единый StageScene с 2D-планом (fixtures_map, master_dimmer, blackout, траектории).
    """

    aimChanged = Signal(float, float)
    pathDrawn = Signal(list)
    fixtureClicked = Signal(object)  # str | None

    # Дефолтный ракурс из угла оператора «Я тут» (чуть позади пульта, чтобы видеть и левые леса, и молодожёнов, и лазер)
    DEFAULT_YAW_DEG = -21.5
    DEFAULT_PITCH_DEG = 14.5
    DEFAULT_DIST_M = 24.5

    def __init__(
        self,
        venue: VenueConfig,
        stage_scene: StageScene,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.venue = venue
        self.stage_scene = stage_scene
        self.tool_mode = "setup"  # "setup" | "spot" | "draw"

        self._yaw_deg = self.DEFAULT_YAW_DEG
        self._pitch_deg = self.DEFAULT_PITCH_DEG
        self._dist_m = self.DEFAULT_DIST_M
        self._fov_deg = 64.0

        self._orbiting = False
        self._dragging_floor = False
        self._last_mouse = QPointF()
        self._stroke: list[PointUV] = []
        self._projected_fixtures: list[tuple[str, QPointF, float]] = []

        self.setMinimumSize(260, 200)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def reset_operator_view(self) -> None:
        """Вернуть камеру в точку оператора «Я тут»."""
        self._yaw_deg = self.DEFAULT_YAW_DEG
        self._pitch_deg = self.DEFAULT_PITCH_DEG
        self._dist_m = self.DEFAULT_DIST_M
        self.update()

    def fit_stage(self) -> None:
        self.reset_operator_view()

    def zoom_by(self, factor: float) -> None:
        if factor > 0:
            self._dist_m = max(7.0, min(42.0, self._dist_m / factor))
            self.update()

    def set_tool_mode(self, mode: str) -> None:
        self.tool_mode = mode
        if mode in ("spot", "draw"):
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    # ---------------------------------------------------------------- геометрия зала и камеры
    def _room_bounds(self) -> tuple[float, float, float, float, float]:
        w = max(4.0, self.venue.width_m)
        d = max(4.0, self.venue.depth_m)
        x0, x1 = -6.6, w + 3.0
        y0, y1 = -1.6, d + 1.6
        z1 = 10.6
        for pl in self.venue.fixtures:
            fc = pl.floor_cal
            if fc is not None:
                x0 = min(x0, fc.stage_gun_x - 0.8)
                x1 = max(x1, fc.stage_gun_x + 0.8)
                y0 = min(y0, fc.stage_gun_y - 0.8)
                y1 = max(y1, fc.stage_gun_y + 0.8)
                z1 = max(z1, pl.effective_height_m() + 0.6)
            else:
                z1 = max(z1, pl.effective_height_m() + 0.6)
        return (x0, x1, y0, y1, z1)

    def _camera_target(self) -> Vec3:
        return (self.venue.width_m * 0.42, self.venue.depth_m * 0.46, 3.6)

    def _camera_basis(self) -> tuple[Vec3, Vec3, Vec3, Vec3, float]:
        """
        Возвращает (eye, right, up, forward, focal_px).
        В координатах схемы: X (0..20 вправо к молодожёнам), Y (0..9 вниз к лазеру), Z (0..10.6 вверх).
        При взгляде вдоль +X право экрана направлено вдоль +Y, верх экрана — вдоль +Z.
        """
        target = self._camera_target()
        yaw = math.radians(self._yaw_deg)
        pitch = math.radians(self._pitch_deg)
        cp = math.cos(pitch)
        # Вектор от target к eye: при yaw=-18.5°, pitch=10.5° камера стоит в левом-нижнем углу «Я тут» (-X, +Y)
        back = (-cp * math.cos(yaw), -cp * math.sin(yaw), math.sin(pitch))
        eye = _v_add(target, _v_scale(back, self._dist_m))
        fwd = _v_norm(_v_sub(target, eye))
        horiz = math.hypot(fwd[0], fwd[1])
        if horiz < 1e-6:
            right: Vec3 = (0.0, 1.0, 0.0)
        else:
            # WorldUp(0,0,1) x fwd в системе с Y-вниз на плане даёт правую руку оператора (-fy, fx, 0)
            right = (-fwd[1] / horiz, fwd[0] / horiz, 0.0)
        # up = fwd x right (строго согласовано с Z+ вверх)
        up = _v_norm((
            -fwd[2] * right[1],
            fwd[2] * right[0],
            fwd[0] * right[1] - fwd[1] * right[0],
        ))
        if up[2] < 0.0:
            up = _v_scale(up, -1.0)
        half_w = max(1.0, self.width() * 0.5)
        focal = half_w / math.tan(math.radians(self._fov_deg * 0.5))
        return (eye, right, up, fwd, focal)

    def _world_to_cam(self, pt: Vec3, eye: Vec3, right: Vec3, up: Vec3, fwd: Vec3) -> Vec3:
        rel = _v_sub(pt, eye)
        return (_v_dot(rel, right), _v_dot(rel, up), _v_dot(rel, fwd))

    def _cam_to_screen(self, cp: Vec3, focal: float) -> QPointF:
        cx = self.width() * 0.5
        cy = self.height() * 0.5
        z = max(0.05, cp[2])
        return QPointF(cx + focal * (cp[0] / z), cy - focal * (cp[1] / z))

    def _project_point(
        self, pt: Vec3, eye: Vec3, right: Vec3, up: Vec3, fwd: Vec3, focal: float
    ) -> tuple[QPointF, float] | None:
        cp = self._world_to_cam(pt, eye, right, up, fwd)
        if cp[2] < NEAR_Z:
            return None
        return (self._cam_to_screen(cp, focal), cp[2])

    def _project_poly(
        self, pts: list[Vec3], eye: Vec3, right: Vec3, up: Vec3, fwd: Vec3, focal: float
    ) -> QPolygonF | None:
        cam_pts = [self._world_to_cam(p, eye, right, up, fwd) for p in pts]
        clipped: list[Vec3] = []
        n = len(cam_pts)
        for i in range(n):
            a = cam_pts[i]
            b = cam_pts[(i + 1) % n]
            a_in = a[2] >= NEAR_Z
            b_in = b[2] >= NEAR_Z
            if a_in:
                clipped.append(a)
            if a_in != b_in:
                t = (NEAR_Z - a[2]) / (b[2] - a[2])
                clipped.append((
                    a[0] + (b[0] - a[0]) * t,
                    a[1] + (b[1] - a[1]) * t,
                    NEAR_Z,
                ))
        if len(clipped) < 3:
            return None
        return QPolygonF([self._cam_to_screen(c, focal) for c in clipped])

    def _project_segment(
        self, a: Vec3, b: Vec3, eye: Vec3, right: Vec3, up: Vec3, fwd: Vec3, focal: float
    ) -> tuple[QPointF, QPointF] | None:
        ca = self._world_to_cam(a, eye, right, up, fwd)
        cb = self._world_to_cam(b, eye, right, up, fwd)
        if ca[2] < NEAR_Z and cb[2] < NEAR_Z:
            return None
        if ca[2] < NEAR_Z:
            t = (NEAR_Z - ca[2]) / (cb[2] - ca[2])
            ca = (ca[0] + (cb[0] - ca[0]) * t, ca[1] + (cb[1] - ca[1]) * t, NEAR_Z)
        elif cb[2] < NEAR_Z:
            t = (NEAR_Z - cb[2]) / (ca[2] - cb[2])
            cb = (cb[0] + (ca[0] - cb[0]) * t, cb[1] + (ca[1] - cb[1]) * t, NEAR_Z)
        return (self._cam_to_screen(ca, focal), self._cam_to_screen(cb, focal))

    def screen_to_floor_uv(self, pos: QPointF) -> PointUV | None:
        """Луч из экранного пикселя в плоскость пола Z = 0 -> (u, v) танцпола."""
        eye, right, up, fwd, focal = self._camera_basis()
        nx = (pos.x() - self.width() * 0.5) / focal
        ny = (self.height() * 0.5 - pos.y()) / focal
        ray = _v_norm((
            fwd[0] + right[0] * nx + up[0] * ny,
            fwd[1] + right[1] * nx + up[1] * ny,
            fwd[2] + right[2] * nx + up[2] * ny,
        ))
        if abs(ray[2]) < 1e-5:
            return None
        t = -eye[2] / ray[2]
        if t <= 0.0:
            return None
        hx = eye[0] + ray[0] * t
        hy = eye[1] + ray[1] * t
        w = max(1.0, self.venue.width_m)
        d = max(1.0, self.venue.depth_m)
        u = max(0.0, min(1.0, hx / w))
        v = max(0.0, min(1.0, hy / d))
        return (u, v)

    # ---------------------------------------------------------------- физика лучей пушек
    def _fixture_pos_and_ray(self, pl: FixturePlacement, fx: Fixture | None) -> tuple[Vec3, Vec3]:
        w = self.venue.width_m
        d = self.venue.depth_m
        if pl.id == "rgbw_1":
            pos: Vec3 = (pl.x_m, d + 1.0, pl.z_m if pl.z_m is not None else 10.0)
            aim: Vec3 = (w * 0.5, d * 0.5, 0.0)
            return (pos, _v_norm(_v_sub(aim, pos)))

        if pl.floor_cal is not None:
            fc = pl.floor_cal
            pos = (fc.stage_gun_x, fc.stage_gun_y, max(0.3, pl.effective_height_m()))
            if fx is not None:
                ray = fc.forward_ray(fx.current_pan, fx.current_tilt)
                if ray is not None:
                    return (pos, _v_norm(ray))
        else:
            if pl.x_m <= 0.4:
                gx = -5.0
            elif pl.x_m >= w - 0.4:
                gx = w + 1.8
            else:
                gx = pl.x_m
            gz = max(0.3, pl.effective_height_m())
            pos = (gx, pl.y_m, gz)
            if fx is not None and fx.raw_wire_mode:
                pn = (fx.current_pan / U16_MAX) - 0.5
                tn = (fx.current_tilt / U16_MAX) - 0.5
                aim_raw: Vec3 = (w * 0.5 + pn * 11.0, d * 0.5 + tn * 6.0, 1.0)
                return (pos, _v_norm(_v_sub(aim_raw, pos)))

        aim = (pl.target_u * w, pl.target_v * d, 0.0)
        return (pos, _v_norm(_v_sub(aim, pos)))

    def _intersect_room(
        self, pos: Vec3, ray: Vec3, bounds: tuple[float, float, float, float, float]
    ) -> tuple[Vec3, str, float]:
        x0, x1, y0, y1, z1 = bounds
        best_t = 60.0
        hit_face = "air"
        candidates = (
            (0, 0.0, "floor", 2),
            (0, z1, "ceiling", 2),
            (0, x0, "wall_x", 0),
            (0, x1, "wall_x", 0),
            (0, y0, "wall_y", 1),
            (0, y1, "wall_y", 1),
        )
        for _unused, plane_v, face, axis in candidates:
            rv = ray[axis]
            if abs(rv) < 1e-6:
                continue
            t = (plane_v - pos[axis]) / rv
            if 0.12 < t < best_t:
                best_t = t
                hit_face = face
        hit = _v_add(pos, _v_scale(ray, best_t))
        return (hit, hit_face, best_t)

    def _effective_intensity(self, fx: Fixture | None, now: float) -> float:
        if self.stage_scene.blackout or self.stage_scene.master_dimmer <= 0.005:
            return 0.0
        if fx is None:
            return self.stage_scene.master_dimmer
        if fx.blanked:
            return 0.0
        prof = fx.profile
        if (
            fx.shutter is not None
            and prof.shutter_closed != prof.shutter_open
            and fx.shutter == prof.shutter_closed
        ):
            return 0.0
        base = (fx.dimmer / 255.0) * self.stage_scene.master_dimmer
        if base <= 0.01:
            return 0.0
        # Визуальная пульсация при активном стробе/FLASH (мягкая частота ~7 Гц для отклика на экране)
        if fx.shutter is not None and prof.strobe_min <= fx.shutter <= prof.strobe_max:
            span = max(1, prof.strobe_max - prof.strobe_min)
            rate_hz = 3.5 + 5.5 * ((fx.shutter - prof.strobe_min) / span)
            pulse = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(now * rate_hz * math.tau))
            base *= pulse
        return base

    # ---------------------------------------------------------------- отрисовка 3D-сцены
    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#12151c"))

        bounds = self._room_bounds()
        x0, x1, y0, y1, z1 = bounds
        w = self.venue.width_m
        d = self.venue.depth_m
        eye, right, up, fwd, focal = self._camera_basis()
        now = time.monotonic()

        # 1. Архитектурная коробка зала в стиле EasyView / Daslight 5 (матовые серые стены, тёмный пол и потолок)
        faces: list[tuple[float, list[Vec3], str, str]] = []
        room_quads = [
            ([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)], "#191c23", "#232833"),  # пол
            ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], "#14171e", "#1e222c"),      # потолок
            ([(x1, y0, 0.0), (x1, y1, 0.0), (x1, y1, z1), (x1, y0, z1)], "#2d323d", "#39404e"),    # стена Молодожёнов
            ([(x0, y0, 0.0), (x1, y0, 0.0), (x1, y0, z1), (x0, y0, z1)], "#272c36", "#343a47"),    # стена Вход-Выход
            ([(x0, y1, 0.0), (x1, y1, 0.0), (x1, y1, z1), (x0, y1, z1)], "#232730", "#2f3542"),    # стена Лазера
            ([(x0, y0, 0.0), (x0, y1, 0.0), (x0, y1, z1), (x0, y0, z1)], "#21252e", "#2d3340"),    # стена левых лесов
        ]
        # Рисуем только те стены, которые находятся дальше камеры (чтобы ближние стены за спиной оператора не закрывали обзор)
        wall_normals = [
            ((0.0, 0.0, 1.0), (0.0, 0.0, 0.0)),
            ((0.0, 0.0, -1.0), (0.0, 0.0, z1)),
            ((-1.0, 0.0, 0.0), (x1, 0.0, 0.0)),
            ((0.0, 1.0, 0.0), (0.0, y0, 0.0)),
            ((0.0, -1.0, 0.0), (0.0, y1, 0.0)),
            ((1.0, 0.0, 0.0), (x0, 0.0, 0.0)),
        ]
        for (quad, fill_hex, edge_hex), (nrm, ref_pt) in zip(room_quads, wall_normals):
            # Внутренняя грань видна, если камера находится со стороны внутренней нормали
            if _v_dot(_v_sub(eye, ref_pt), nrm) <= 0.15:
                continue
            cx_m = sum(v[0] for v in quad) * 0.25
            cy_m = sum(v[1] for v in quad) * 0.25
            cz_m = sum(v[2] for v in quad) * 0.25
            dist = math.dist(eye, (cx_m, cy_m, cz_m))
            faces.append((dist, quad, fill_hex, edge_hex))

        faces.sort(key=lambda item: item[0], reverse=True)
        for _dist, quad, fill_hex, edge_hex in faces:
            poly = self._project_poly(quad, eye, right, up, fwd, focal)
            if poly is not None:
                p.setPen(QPen(QColor(edge_hex), 1.0))
                p.setBrush(QColor(fill_hex))
                p.drawPolygon(poly)

        # 2. Танцпол [0..W] x [0..D] с деликатной 2-метровой разметкой и подиум «МОЛОДОЖЕНЫ»
        df_poly = self._project_poly(
            [(0.0, 0.0, 0.01), (w, 0.0, 0.01), (w, d, 0.01), (0.0, d, 0.01)],
            eye, right, up, fwd, focal,
        )
        if df_poly is not None:
            p.setPen(QPen(QColor(71, 159, 250, 95), 1.3))
            p.setBrush(QColor("#1e232d"))
            p.drawPolygon(df_poly)

        grid_pen = QPen(QColor(255, 255, 255, 16), 1.0)
        p.setPen(grid_pen)
        step_m = 2
        for xm in range(step_m, int(w), step_m):
            seg = self._project_segment((float(xm), 0.0, 0.01), (float(xm), d, 0.01), eye, right, up, fwd, focal)
            if seg:
                p.drawLine(seg[0], seg[1])
        for ym in range(step_m, int(d), step_m):
            seg = self._project_segment((0.0, float(ym), 0.01), (w, float(ym), 0.01), eye, right, up, fwd, focal)
            if seg:
                p.drawLine(seg[0], seg[1])

        # Подиум молодожёнов справа от танцпола (как на SCHEME)
        stage_poly = self._project_poly(
            [(w, d * 0.24, 0.18), (w + 1.45, d * 0.24, 0.18), (w + 1.45, d * 0.76, 0.18), (w, d * 0.76, 0.18)],
            eye, right, up, fwd, focal,
        )
        if stage_poly is not None:
            p.setPen(QPen(QColor(229, 154, 56, 110), 1.1))
            p.setBrush(QColor("#262a34"))
            p.drawPolygon(stage_poly)

        # Ориентиры зала (спокойные подписи без визуального шума)
        lbl_font = QFont(self.font())
        lbl_font.setPointSizeF(8.5)
        lbl_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(lbl_font)
        landmarks: list[tuple[Vec3, str, QColor]] = [
            ((w + 0.7, d * 0.5, 0.55), "Молодожёны", QColor(229, 193, 133, 175)),
            ((w * 0.5, y0 + 0.08, 2.3), "Вход — Выход", QColor(175, 186, 206, 145)),
            ((w * 0.5, d * 0.5, 0.02), "Танцпол", QColor(200, 210, 228, 70)),
            ((-5.6, d + 0.6, 1.1), "Пульт (Я тут)", QColor(120, 178, 245, 155)),
        ]
        for l_pt, l_txt, l_col in landmarks:
            pr = self._project_point(l_pt, eye, right, up, fwd, focal)
            if pr is not None:
                sp, _z = pr
                p.setPen(l_col)
                p.drawText(QRectF(sp.x() - 65, sp.y() - 10, 130, 20), Qt.AlignmentFlag.AlignCenter, l_txt)

        # 3. Траектории на полу (сохранённые и рисуемая кистью)
        self._draw_floor_paths(p, eye, right, up, fwd, focal)

        # Маркер калибровки на полу (если открыто окно калибровки)
        if self.stage_scene.calibration_marker is not None:
            cu, cv = self.stage_scene.calibration_marker
            c_pr = self._project_point((cu * w, cv * d, 0.02), eye, right, up, fwd, focal)
            if c_pr is not None:
                cp_s, _cz = c_pr
                p.setPen(QPen(QColor("#e2525e"), 2.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(cp_s, 10.0, 10.0)
                p.drawLine(QPointF(cp_s.x() - 14, cp_s.y()), QPointF(cp_s.x() + 14, cp_s.y()))
                p.drawLine(QPointF(cp_s.x(), cp_s.y() - 14), QPointF(cp_s.x(), cp_s.y() + 14))

        # 4. Собираем пушки и активные лучи, сортируем от дальних к ближним (корректное наложение полупрозрачных конусов)
        pf = self.stage_scene.profile_filter
        selected_set = set(self._selected_ids_safe())
        render_list: list[tuple[float, FixturePlacement, Fixture | None, Vec3, Vec3, float]] = []
        for pl in self.venue.fixtures:
            if pf is not None and pl.profile_file != pf and pl.id != "rgbw_1":
                continue
            fx = self.stage_scene.fixtures_map.get(pl.id)
            pos, ray = self._fixture_pos_and_ray(pl, fx)
            intensity = self._effective_intensity(fx, now)
            mid = _v_add(pos, _v_scale(ray, 5.0))
            render_list.append((math.dist(eye, mid), pl, fx, pos, ray, intensity))

        render_list.sort(key=lambda item: item[0], reverse=True)

        # 5. Пятна света на полу и стенах + объёмные конусы лучей
        for _dist, pl, fx, pos, ray, intensity in render_list:
            if intensity <= 0.01:
                continue
            if pl.id == "rgbw_1":
                self._draw_laser_3d(p, pos, intensity, eye, right, up, fwd, focal)
            else:
                hit, hit_face, hit_t = self._intersect_room(pos, ray, bounds)
                prism_on = fx is not None and (
                    fx.prism is not None or "prism" in getattr(fx, "extra_channels", {})
                )
                self._draw_beam_3d(
                    p,
                    pos=pos,
                    hit=hit,
                    hit_face=hit_face,
                    hit_t=hit_t,
                    color=QColor(pl.beam_hex),
                    intensity=intensity,
                    prism_on=prism_on,
                    eye=eye,
                    right=right,
                    up=up,
                    fwd=fwd,
                    focal=focal,
                )

        # 6. Силуэты самих световых голов (как в Daslight 5 / EasyView)
        self._projected_fixtures.clear()
        for _dist, pl, _fx, pos, ray, intensity in render_list:
            pr = self._project_point(pos, eye, right, up, fwd, focal)
            if pr is None:
                continue
            sp, z_depth = pr
            scale = max(0.45, min(1.6, 13.0 / z_depth))
            is_sel = pl.id in selected_set
            self._draw_fixture_housing(p, sp, scale, pl, ray, intensity, is_sel, eye, right, up, fwd, focal, pos)
            self._projected_fixtures.append((pl.id, sp, 13.0 * scale))

        # 7. Компактная ненавязчивая подсказка управления камерой в углу
        hint_font = QFont(self.font())
        hint_font.setPointSizeF(8.5)
        p.setFont(hint_font)
        mode_names = {"setup": "Выбор пушек", "spot": "Указка (ЛКМ по полу)", "draw": "Кисть (ЛКМ по полу)"}
        hint = f"3D Зал · {mode_names.get(self.tool_mode, '')} · ПКМ: вращение · Колесо: зум"
        hw = p.fontMetrics().horizontalAdvance(hint) + 18
        pill = QRectF(10, self.height() - 28, hw, 20)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 18, 24, 175))
        p.drawRoundedRect(pill, 5.0, 5.0)
        p.setPen(QColor(186, 196, 214, 175))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, hint)

    def _draw_floor_paths(
        self, p: QPainter, eye: Vec3, right: Vec3, up: Vec3, fwd: Vec3, focal: float
    ) -> None:
        w = self.venue.width_m
        d = self.venue.depth_m
        for pts, closed in self.stage_scene.active_paths:
            self._stroke_uv_list(p, pts, closed, QPen(QColor(148, 122, 245, 145), 1.6, Qt.PenStyle.DashLine), w, d, eye, right, up, fwd, focal)
        if len(self.stage_scene.drawn_points) >= 2:
            self._stroke_uv_list(
                p,
                self.stage_scene.drawn_points,
                self.stage_scene.path_closed,
                QPen(QColor("#9a7ff5"), 2.0),
                w, d, eye, right, up, fwd, focal,
            )

    def _stroke_uv_list(
        self,
        p: QPainter,
        pts: list[PointUV],
        closed: bool,
        pen: QPen,
        w: float,
        d: float,
        eye: Vec3,
        right: Vec3,
        up: Vec3,
        fwd: Vec3,
        focal: float,
    ) -> None:
        if len(pts) < 2:
            return
        p.setPen(pen)
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            a = (seq[i][0] * w, seq[i][1] * d, 0.03)
            b = (seq[i + 1][0] * w, seq[i + 1][1] * d, 0.03)
            seg = self._project_segment(a, b, eye, right, up, fwd, focal)
            if seg:
                p.drawLine(seg[0], seg[1])

    def _draw_beam_3d(
        self,
        p: QPainter,
        pos: Vec3,
        hit: Vec3,
        hit_face: str,
        hit_t: float,
        color: QColor,
        intensity: float,
        prism_on: bool,
        eye: Vec3,
        right: Vec3,
        up: Vec3,
        fwd: Vec3,
        focal: float,
    ) -> None:
        seg = self._project_segment(pos, hit, eye, right, up, fwd, focal)
        if seg is None:
            return
        s0, s1 = seg
        dx = s1.x() - s0.x()
        dy = s1.y() - s0.y()
        slen = math.hypot(dx, dy)
        if slen < 2.0:
            return
        nx, ny = -dy / slen, dx / slen

        # Радиус конуса у линзы и у точки падения (с учётом перспективы расстояния до камеры)
        cam_hit = self._world_to_cam(hit, eye, right, up, fwd)
        cam_pos = self._world_to_cam(pos, eye, right, up, fwd)
        z_pos = max(0.6, cam_pos[2])
        z_hit = max(0.6, cam_hit[2])

        beam_angle_rad = math.radians(3.0 if prism_on else 1.55)
        world_r_end = max(0.18, min(0.95, hit_t * math.tan(beam_angle_rad)))
        r0 = max(1.8, focal * (0.065 / z_pos))
        r1 = max(4.0, min(54.0, focal * (world_r_end / z_hit)))

        # Внешняя мягкая дымка луча (haze cone — без резких контурных линий, как в EasyView / Daslight 5)
        outer = QPolygonF([
            QPointF(s0.x() + nx * r0, s0.y() + ny * r0),
            QPointF(s1.x() + nx * r1, s1.y() + ny * r1),
            QPointF(s1.x() - nx * r1, s1.y() - ny * r1),
            QPointF(s0.x() - nx * r0, s0.y() - ny * r0),
        ])
        g_out = QLinearGradient(s0, s1)
        c_head = QColor(color).lighter(115)
        c_head.setAlpha(int(72 * intensity))
        c_mid = QColor(color)
        c_mid.setAlpha(int(34 * intensity))
        c_tail = QColor(color)
        c_tail.setAlpha(int(10 * intensity))
        g_out.setColorAt(0.0, c_head)
        g_out.setColorAt(0.45, c_mid)
        g_out.setColorAt(1.0, c_tail)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g_out)
        p.drawPolygon(outer)

        # Внутреннее яркое ядро луча (или веер мягких суб-лучей при включённой призме)
        sub_offsets = (-0.52, 0.0, 0.52) if prism_on else (0.0,)
        core_scale = 0.24 if prism_on else 0.38
        core_alpha = 92 if prism_on else 135
        for k_off in sub_offsets:
            s1_sub = QPointF(s1.x() + nx * r1 * k_off, s1.y() + ny * r1 * k_off)
            core = QPolygonF([
                QPointF(s0.x() + nx * (r0 * 0.44), s0.y() + ny * (r0 * 0.44)),
                QPointF(s1_sub.x() + nx * (r1 * core_scale), s1_sub.y() + ny * (r1 * core_scale)),
                QPointF(s1_sub.x() - nx * (r1 * core_scale), s1_sub.y() - ny * (r1 * core_scale)),
                QPointF(s0.x() - nx * (r0 * 0.44), s0.y() - ny * (r0 * 0.44)),
            ])
            g_core = QLinearGradient(s0, s1_sub)
            c_core0 = QColor(color).lighter(150)
            c_core0.setAlpha(int(core_alpha * intensity))
            c_core1 = QColor(color).lighter(120)
            c_core1.setAlpha(int(22 * intensity))
            g_core.setColorAt(0.0, c_core0)
            g_core.setColorAt(1.0, c_core1)
            p.setBrush(g_core)
            p.drawPolygon(core)

        # Световое пятно (ellipse) на полу или стене
        if cam_hit[2] >= NEAR_Z and hit_face in ("floor", "wall_x", "wall_y", "ceiling"):
            self._draw_surface_spot(p, hit, hit_face, world_r_end, color, intensity, eye, right, up, fwd, focal)

    def _draw_surface_spot(
        self,
        p: QPainter,
        hit: Vec3,
        hit_face: str,
        radius_m: float,
        color: QColor,
        intensity: float,
        eye: Vec3,
        right: Vec3,
        up: Vec3,
        fwd: Vec3,
        focal: float,
    ) -> None:
        # Строим 16-угольник пятна прямо в плоскости поверхности (компактный реалистичный beam-spot)
        n_seg = 16
        pts_3d: list[Vec3] = []
        r = min(0.88, max(0.22, radius_m * 1.05))
        for i in range(n_seg):
            ang = (i / n_seg) * math.tau
            ca, sa = math.cos(ang) * r, math.sin(ang) * r
            if hit_face in ("floor", "ceiling"):
                pts_3d.append((hit[0] + ca, hit[1] + sa, hit[2]))
            elif hit_face == "wall_x":
                pts_3d.append((hit[0], hit[1] + ca, max(0.0, hit[2] + sa)))
            else:
                pts_3d.append((hit[0] + ca, hit[1], max(0.0, hit[2] + sa)))
        poly = self._project_poly(pts_3d, eye, right, up, fwd, focal)
        pr_c = self._project_point(hit, eye, right, up, fwd, focal)
        if poly is None or pr_c is None:
            return
        sc, _zc = pr_c
        br = poly.boundingRect()
        rad_px = max(4.5, max(br.width(), br.height()) * 0.52)
        rg = QRadialGradient(sc, rad_px)
        c0 = QColor(color).lighter(155)
        c0.setAlpha(int(145 * intensity))
        c1 = QColor(color)
        c1.setAlpha(int(52 * intensity))
        c2 = QColor(color)
        c2.setAlpha(0)
        rg.setColorAt(0.0, c0)
        rg.setColorAt(0.55, c1)
        rg.setColorAt(1.0, c2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rg)
        p.drawPolygon(poly)

    def _draw_laser_3d(
        self,
        p: QPainter,
        pos: Vec3,
        intensity: float,
        eye: Vec3,
        right: Vec3,
        up: Vec3,
        fwd: Vec3,
        focal: float,
    ) -> None:
        """Объёмный синий лазерный шатёр с высоты 10 м в центр танцпола + светящееся кольцо на полу."""
        cx = self.venue.width_m * 0.5
        cy = self.venue.depth_m * 0.5
        ring_r = 2.25
        n_pts = 28
        ring_3d: list[Vec3] = [
            (cx + math.cos(i * math.tau / n_pts) * ring_r, cy + math.sin(i * math.tau / n_pts) * ring_r, 0.02)
            for i in range(n_pts)
        ]

        # Полупрозрачные грани лазерного конуса
        laser_col = QColor("#2ea8ff")
        for i in range(n_pts):
            tri = self._project_poly([pos, ring_3d[i], ring_3d[(i + 1) % n_pts]], eye, right, up, fwd, focal)
            if tri is not None:
                fc = QColor(laser_col)
                fc.setAlpha(int(26 * intensity))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fc)
                p.drawPolygon(tri)

        # Тонкие сканирующие лучи по образующим шатра
        ray_pen = QPen(QColor(80, 188, 255, int(85 * intensity)), 1.0)
        p.setPen(ray_pen)
        for i in range(0, n_pts, 2):
            seg = self._project_segment(pos, ring_3d[i], eye, right, up, fwd, focal)
            if seg:
                p.drawLine(seg[0], seg[1])

        # Чёткое светящееся синее кольцо на танцполе (фирменный круг для вальса молодожёнов)
        ring_poly = self._project_poly(ring_3d, eye, right, up, fwd, focal)
        if ring_poly is not None:
            path = QPainterPath()
            path.addPolygon(ring_poly)
            path.closeSubpath()
            glow_pen = QPen(QColor(46, 168, 255, int(90 * intensity)), 6.0)
            p.setPen(glow_pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            core_pen = QPen(QColor(150, 220, 255, int(230 * intensity)), 2.0)
            p.setPen(core_pen)
            p.drawPath(path)

    def _draw_fixture_housing(
        self,
        p: QPainter,
        sp: QPointF,
        scale: float,
        pl: FixturePlacement,
        ray: Vec3,
        intensity: float,
        selected: bool,
        eye: Vec3,
        right: Vec3,
        up: Vec3,
        fwd: Vec3,
        focal: float,
        pos: Vec3,
    ) -> None:
        # Компактный тёмный силуэт лиры + головы (как чёрные головы под потолком в Daslight 5)
        body_r = 7.5 * scale
        base_y = -6.0 * scale if pl.mount == "truss" else 6.0 * scale
        p.setPen(QPen(QColor("#479ffa") if selected else QColor("#2d3444"), 1.8 if selected else 1.0))
        p.setBrush(QColor("#0d1016"))
        # База крепления
        p.drawRoundedRect(QRectF(sp.x() - body_r * 0.85, sp.y() + base_y - 2.5 * scale, body_r * 1.7, 5.0 * scale), 2.0, 2.0)
        # Голова
        p.drawEllipse(sp, body_r, body_r * 0.88)

        # Светящаяся линза со стороны направления луча
        lens_pt_3d = _v_add(pos, _v_scale(ray, 0.22))
        pr_lens = self._project_point(lens_pt_3d, eye, right, up, fwd, focal)
        lens_sp = pr_lens[0] if pr_lens is not None else sp
        lens_col = QColor("#2ea8ff" if pl.id == "rgbw_1" else pl.beam_hex)
        if intensity <= 0.02:
            lens_col = QColor("#2b3240")
        else:
            lens_col = lens_col.lighter(125)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(lens_col)
        p.drawEllipse(lens_sp, max(2.2, 3.3 * scale), max(2.2, 3.3 * scale))

        if selected:
            f = QFont(self.font())
            f.setPointSizeF(8.0)
            f.setWeight(QFont.Weight.DemiBold)
            p.setFont(f)
            p.setPen(QColor("#dce6f7"))
            p.drawText(
                QRectF(sp.x() - 55, sp.y() + body_r + 3, 110, 16),
                Qt.AlignmentFlag.AlignCenter,
                pl.name,
            )

    def _selected_ids_safe(self) -> list[str]:
        parent_view = self.stage_scene.views()
        if parent_view:
            v0 = parent_view[0]
            if hasattr(v0, "selected_ids"):
                return v0.selected_ids()  # type: ignore[no-any-return]
        return []

    def _hit_test_fixture(self, pos: QPointF) -> str | None:
        # Ищем ближайший прибор под курсором (приоритет тем, что ближе на экране)
        for fid, sp, rad in reversed(self._projected_fixtures):
            if math.hypot(pos.x() - sp.x(), pos.y() - sp.y()) <= max(10.0, rad + 4.0):
                return fid
        return None

    # ---------------------------------------------------------------- мышь: орбита камеры, выбор пушек и рисование по полу
    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        pos = event.position()
        btn = event.button()
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)

        if btn in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton) or (
            btn == Qt.MouseButton.LeftButton and alt
        ):
            self._orbiting = True
            self._last_mouse = pos
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if btn == Qt.MouseButton.LeftButton:
            hit_fid = self._hit_test_fixture(pos)
            if self.tool_mode == "setup" or hit_fid is not None:
                self.fixtureClicked.emit(hit_fid)
                self.update()
                event.accept()
                return

            uv = self.screen_to_floor_uv(pos)
            if uv is not None:
                self._dragging_floor = True
                if self.tool_mode == "spot":
                    self.aimChanged.emit(uv[0], uv[1])
                elif self.tool_mode == "draw":
                    self._stroke = [uv]
                    self.stage_scene.drawn_points = list(self._stroke)
                self.update()
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        pos = event.position()
        if self._orbiting:
            dx = pos.x() - self._last_mouse.x()
            dy = pos.y() - self._last_mouse.y()
            self._last_mouse = pos
            self._yaw_deg = (self._yaw_deg - dx * 0.35 + 180.0) % 360.0 - 180.0
            self._pitch_deg = max(-8.0, min(82.0, self._pitch_deg + dy * 0.28))
            self.update()
            event.accept()
            return

        if self._dragging_floor and self.tool_mode in ("spot", "draw"):
            uv = self.screen_to_floor_uv(pos)
            if uv is not None:
                if self.tool_mode == "spot":
                    self.aimChanged.emit(uv[0], uv[1])
                elif self.tool_mode == "draw":
                    if not self._stroke or math.hypot(uv[0] - self._stroke[-1][0], uv[1] - self._stroke[-1][1]) >= 0.015:
                        self._stroke.append(uv)
                        self.stage_scene.drawn_points = list(self._stroke)
                self.update()
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._orbiting:
            self._orbiting = False
            self.set_tool_mode(self.tool_mode)
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton and self._dragging_floor:
            self._dragging_floor = False
            if self.tool_mode == "draw" and len(self._stroke) >= 2:
                self.pathDrawn.emit(list(self._stroke))
            self.update()
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.RightButton:
            self.reset_operator_view()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        factor = 1.16 if event.angleDelta().y() > 0 else 1.0 / 1.16
        self.zoom_by(factor)
