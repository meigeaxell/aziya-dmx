from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.floor_calibration import (
    FLOOR_LENGTH_M,
    FLOOR_WIDTH_M,
    POINT_NAMES_RU,
    CalibrationError,
    FloorCalibrationModel,
    TrajectorySample,
    build_global_control_points,
    calibrate_floor,
    compute_floor_error_map,
    plan_floor_trajectory,
)
from models.fixture import U16_MAX, Fixture
from models.venue import FixturePlacement

# (index, point_id, short_label, canvas_u, canvas_v, grid_row, grid_col)
WIZARD_POINTS_17: tuple[tuple[int, str, str, float, float, int, int], ...] = (
    (0, "C", "🎯 Центр (C)", 0.5, 0.5, 2, 2),
    (1, "P1", "1. Угол P1", 0.0, 0.0, 0, 0),
    (2, "P2", "2. Угол P2", 1.0, 0.0, 0, 4),
    (3, "P3", "3. Угол P3", 1.0, 1.0, 4, 4),
    (4, "P4", "4. Угол P4", 0.0, 1.0, 4, 0),
    (5, "M12", "5. Сер. M12", 0.5, 0.0, 0, 2),
    (6, "M23", "6. Сер. M23", 1.0, 0.5, 2, 4),
    (7, "M34", "7. Сер. M34", 0.5, 1.0, 4, 2),
    (8, "M41", "8. Сер. M41", 0.0, 0.5, 2, 0),
    (9, "Q1", "9. Квадр. Q1", 0.25, 0.25, 1, 1),
    (10, "Q2", "10. Квадр. Q2", 0.75, 0.25, 1, 3),
    (11, "Q3", "11. Квадр. Q3", 0.75, 0.75, 3, 3),
    (12, "Q4", "12. Квадр. Q4", 0.25, 0.75, 3, 1),
    (13, "N1", "13. Ближ. N1", 0.25, 0.125, 0, 1),
    (14, "N2", "14. Ближ. N2", 0.75, 0.125, 0, 3),
    (15, "N3", "15. Сред. N3", 0.25, 0.5, 2, 1),
    (16, "N4", "16. Сред. N4", 0.75, 0.5, 2, 3),
)


class FloorPreviewWidget(QWidget):
    """Scaled top-down diagram of the dancefloor, 2D error/reachability heatmap, gun pose, and residuals."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model: FloorCalibrationModel | None = None
        self.error_grid: list[dict[str, object]] = []
        self._grid_nx = 10
        self._grid_ny = 15
        self.active_floor_xy: tuple[float, float] | None = None
        self.setMinimumSize(290, 185)

    def set_model(self, model: FloorCalibrationModel | None) -> None:
        self.model = model
        self.error_grid = (
            compute_floor_error_map(model, nx=self._grid_nx, ny=self._grid_ny) if model is not None else []
        )
        self.update()

    def set_probe(self, xy: tuple[float, float] | None) -> None:
        self.active_floor_xy = xy
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#12161f"))

        m = self.model
        if m is None:
            painter.setPen(QColor("#8e96a8"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Зафиксируй точки и нажми «Рассчитать»")
            return

        if m.use_global_frame:
            fx0, fx1 = 0.0, m.width_m
            fy0, fy1 = 0.0, m.length_m
        else:
            fx0, fx1 = -0.5 * m.width_m, 0.5 * m.width_m
            fy0, fy1 = -0.5 * m.length_m, 0.5 * m.length_m

        xs = [fx0, fx1, m.gun_x]
        ys = [fy0, fy1, m.gun_y]
        min_x, max_x = min(xs) - 1.2, max(xs) + 1.2
        min_y, max_y = min(ys) - 1.2, max(ys) + 1.2
        span_x = max(0.5, max_x - min_x)
        span_y = max(0.5, max_y - min_y)

        pad = 20.0
        scale = min((self.width() - 2 * pad) / span_x, (self.height() - 2 * pad) / span_y)
        cx_w = self.width() * 0.5
        cy_h = self.height() * 0.5
        mid_x = 0.5 * (min_x + max_x)
        mid_y = 0.5 * (min_y + max_y)

        def to_px(x: float, y: float) -> QPointF:
            return QPointF(cx_w + (x - mid_x) * scale, cy_h + (y - mid_y) * scale)

        # 2D Floor Error & Reachability Heatmap
        if self.error_grid and len(self.error_grid) == self._grid_nx * self._grid_ny:
            cw = (fx1 - fx0) / max(1, self._grid_nx - 1)
            ch = (fy1 - fy0) / max(1, self._grid_ny - 1)
            zone_colors = {
                "HIGH_PRECISION": QColor(52, 199, 89, 48),
                "MODERATE": QColor(255, 214, 10, 52),
                "LOW_PRECISION": QColor(255, 149, 0, 68),
                "UNREACHABLE": QColor(255, 59, 48, 95),
            }
            painter.setPen(Qt.PenStyle.NoPen)
            for cell in self.error_grid:
                cx = float(cell["x"])  # type: ignore[arg-type]
                cy = float(cell["y"])  # type: ignore[arg-type]
                x_lo = max(fx0, cx - 0.5 * cw)
                x_hi = min(fx1, cx + 0.5 * cw)
                y_lo = max(fy0, cy - 0.5 * ch)
                y_hi = min(fy1, cy + 0.5 * ch)
                painter.setBrush(QBrush(zone_colors.get(str(cell["status"]), QColor(74, 158, 255, 28))))
                painter.drawRect(QRectF(to_px(x_lo, y_lo), to_px(x_hi, y_hi)))

        # Dancefloor outline
        tl = to_px(fx0, fy0)
        br = to_px(fx1, fy1)
        floor_rect = QRectF(tl, br)
        painter.setPen(QPen(QColor("#4a9eff"), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(floor_rect)

        unit = "отн." if m.is_relative else "м"
        painter.setFont(QFont("Sans Serif", 8, QFont.Weight.Bold))
        painter.setPen(QColor("#e5e9f0"))
        painter.drawText(
            floor_rect,
            Qt.AlignmentFlag.AlignCenter,
            f"{m.width_m:.1f} × {m.length_m:.1f} {unit}\n[{m.status}]",
        )

        # Draw per-point expected -> predicted vectors & highlight worst residual point
        if m.point_diagnostics:
            for i, d in enumerate(m.point_diagnostics):
                ep = to_px(d.expected_x, d.expected_y)
                pp = to_px(d.predicted_x, d.predicted_y)
                painter.setPen(QPen(QColor("#8e96a8"), 1.0))
                painter.drawLine(ep, pp)
                col = "#ff453a" if i == m.worst_point_idx else ("#ffcc00" if d.status != "GOOD" else "#34c759")
                painter.setPen(QPen(QColor(col), 1.8 if i == m.worst_point_idx else 1.2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(ep, 6.5 if i == m.worst_point_idx else 3.5, 6.5 if i == m.worst_point_idx else 3.5)
        elif m.point_errors_cm:
            hw, hl = 0.5 * m.width_m, 0.5 * m.length_m
            ideal = [
                (0.0, 0.0), (-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl),
                (0.0, -hl), (hw, 0.0), (0.0, hl), (-hw, 0.0),
            ]
            if 0 <= m.worst_point_idx < len(ideal):
                wp = to_px(*ideal[m.worst_point_idx])
                painter.setPen(QPen(QColor("#ff453a"), 2.0))
                painter.drawEllipse(wp, 7.0, 7.0)

        # Gun position
        gp = to_px(m.gun_x, m.gun_y)
        painter.setPen(QPen(QColor("#ffd60a"), 2.0))
        painter.setBrush(QBrush(QColor("#1e2430")))
        painter.drawEllipse(gp, 6.0, 6.0)
        painter.drawText(QPointF(gp.x() + 8, gp.y() + 4), f"Пушка (h={m.gun_h:.2f}{unit})")

        # Active verification beam
        if self.active_floor_xy is not None:
            bp = to_px(*self.active_floor_xy)
            painter.setPen(QPen(QColor("#34c759"), 1.6, Qt.PenStyle.DashLine))
            painter.drawLine(gp, bp)
            painter.setBrush(QBrush(QColor("#34c759")))
            painter.drawEllipse(bp, 4.5, 4.5)


class CalibrationDialog(QDialog):
    """Inverse-camera 5/9/13/17-point global floor calibration wizard with diagnostics & error heatmap."""

    def __init__(
        self,
        placement: FixturePlacement,
        fixture: Fixture,
        on_corner_preview: Callable[[float, float], None],
        parent: QWidget | None = None,
        venue_w: float = FLOOR_WIDTH_M,
        venue_d: float = FLOOR_LENGTH_M,
    ) -> None:
        super().__init__(parent)
        self.placement = placement
        self.fixture = fixture
        self._on_corner_preview = on_corner_preview
        self._venue_w = float(venue_w)
        self._venue_d = float(venue_d)
        self._syncing = False
        self._active_idx = 0
        self._step_raw = 64
        self._recorded: dict[int, tuple[float, float]] = {}
        self._candidate_model: FloorCalibrationModel | None = placement.floor_cal
        self._accepted_model: FloorCalibrationModel | None = None

        # Perimeter walk timer
        self._walk_traj: list[TrajectorySample] = []
        self._walk_idx = 0
        self._walk_timer = QTimer(self)
        self._walk_timer.timeout.connect(self._on_walk_tick)

        # Save fixture state and enable raw-wire calibration beam (no post-slider double inversion)
        self._saved_fx_state = (
            fixture.dimmer,
            fixture.shutter,
            fixture.gobo,
            fixture.prism,
            fixture.blanked,
            fixture.calibrated_raw_mode,
        )
        fixture.dimmer = 255
        fixture.set_shutter_open()
        fixture.gobo = None
        fixture.prism = None
        fixture.blanked = False
        fixture.calibrated_raw_mode = True

        # Pre-load existing recorded raw points if present
        if placement.floor_cal is not None and placement.floor_cal.raw_points:
            for idx, pair in enumerate(placement.floor_cal.raw_points[:17]):
                self._recorded[idx] = (float(pair[0]), float(pair[1]))

        bits_tag = "8-bit" if fixture.profile.is_8bit_xy else "16-bit"
        self.setWindowTitle(f"Мастер 3D-калибровки — {placement.name} [{bits_tag}]")
        self.resize(980, 650)

        root = QVBoxLayout(self)

        # 1. Mode, fixture height & point density bar
        anc_box = QGroupBox(f"1. Режим калибровки (общий танцпол {self._venue_w:g} × {self._venue_d:g} м)")
        anc_h = QHBoxLayout(anc_box)
        self.anchor_combo = QComboBox()
        self.anchor_combo.addItem(f"Общий пол {self._venue_w:g}×{self._venue_d:g} м + высота h", "global")
        self.anchor_combo.addItem("Свободный прямоуг.: высота h (м)", "height")
        self.anchor_combo.addItem("Свободный прямоуг.: сторона 1–2 (м)", "side_w")
        self.anchor_combo.addItem("Свободный прямоуг.: сторона 2–3 (м)", "side_l")
        self.anchor_combo.addItem("Без якоря (h = 1, отн.)", "none")
        if placement.floor_cal is not None:
            ai = self.anchor_combo.findData(placement.floor_cal.anchor_mode)
            if ai >= 0:
                self.anchor_combo.setCurrentIndex(ai)
        self.anchor_combo.currentIndexChanged.connect(self._on_mode_changed)

        self.anchor_spin = QDoubleSpinBox()
        self.anchor_spin.setRange(0.15, 50.0)
        self.anchor_spin.setDecimals(2)
        self.anchor_spin.setSingleStep(0.1)
        default_h = 0.7 if placement.mount == "floor" else 5.0
        self.anchor_spin.setValue(placement.floor_cal.anchor_value if placement.floor_cal else default_h)
        self.anchor_spin.setSuffix(" м")

        self.pts_combo = QComboBox()
        self.pts_combo.addItem("5 точек (Центр + 4 угла)", 5)
        self.pts_combo.addItem("9 точек (+ середины сторон)", 9)
        self.pts_combo.addItem("13 точек (+ 4 квадранта)", 13)
        self.pts_combo.addItem("17 точек (+ сетка ближней зоны)", 17)
        rec_n = len(self._recorded)
        init_pts = 17 if rec_n >= 17 else 13 if rec_n >= 13 else 9 if rec_n >= 9 else 5
        pi = self.pts_combo.findData(init_pts)
        if pi >= 0:
            self.pts_combo.setCurrentIndex(pi)
        self.pts_combo.currentIndexChanged.connect(self._refresh_point_buttons)

        self.first_corner_edit = QLineEdit(
            placement.floor_cal.first_corner_name if placement.floor_cal else "P1 (0, 0)"
        )
        self.first_corner_edit.setMaximumWidth(120)

        anc_h.addWidget(QLabel("Режим:"))
        anc_h.addWidget(self.anchor_combo)
        anc_h.addWidget(QLabel("h / якорь:"))
        anc_h.addWidget(self.anchor_spin)
        anc_h.addWidget(QLabel("Точек:"))
        anc_h.addWidget(self.pts_combo)
        anc_h.addWidget(QLabel("Угол 1:"))
        anc_h.addWidget(self.first_corner_edit)
        root.addWidget(anc_box)

        # Main split: Left = Aiming & Points, Right = Result Preview, Diagnostics & Verification
        body = QHBoxLayout()

        # Left column: Point selection & precision aiming
        left_box = QGroupBox("2. Наведение контрольных точек на полу")
        left_v = QVBoxLayout(left_box)

        self.progress_lbl = QLabel("")
        self.progress_lbl.setStyleSheet("font-weight: bold;")
        left_v.addWidget(self.progress_lbl)

        self._pt_btns: dict[int, QPushButton] = {}
        pt_grid = QGridLayout()
        pt_grid.setSpacing(4)
        for idx, _pid, short_lbl, _u, _v, gr, gc in WIZARD_POINTS_17:
            btn = QPushButton(short_lbl)
            btn.setCheckable(True)
            btn.setMinimumHeight(30)
            btn.clicked.connect(lambda _=False, i=idx: self._select_point(i))
            self._pt_btns[idx] = btn
            pt_grid.addWidget(btn, gr, gc)
        left_v.addLayout(pt_grid)

        # Coarse / Fine step + Arrow joystick
        joy_row = QHBoxLayout()
        self.step_combo = QComboBox()
        if fixture.profile.is_8bit_xy:
            self.step_combo.addItem("Грубо (8 шагов ≈ 2056)", 2056)
            self.step_combo.addItem("1 шаг 8-bit (257)", 257)
            self.step_combo.setCurrentIndex(1)
        else:
            self.step_combo.addItem("Грубо (512)", 512)
            self.step_combo.addItem("Средне (64)", 64)
            self.step_combo.addItem("Точно (8)", 8)
            self.step_combo.addItem("Ультра (1 LSB)", 1)
            self.step_combo.setCurrentIndex(1)
        self.step_combo.currentIndexChanged.connect(self._on_step_changed)
        joy_row.addWidget(QLabel("Шаг:"))
        joy_row.addWidget(self.step_combo)

        for lbl, dp, dt in (("◀ Pan−", -1, 0), ("Pan+ ▶", 1, 0), ("▲ Tilt+", 0, 1), ("▼ Tilt−", 0, -1)):
            b = QPushButton(lbl)
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _=False, x=dp, y=dt: self._nudge(x, y))
            joy_row.addWidget(b)
        left_v.addLayout(joy_row)

        form = QFormLayout()
        self.pan_slider, self.pan_spin, pan_row = self._make_axis_controls(placement.pan_min, placement.pan_max)
        self.tilt_slider, self.tilt_spin, tilt_row = self._make_axis_controls(placement.tilt_min, placement.tilt_max)
        form.addRow(f"Pan raw ({fixture.profile.pan_bits}-bit):", pan_row)
        form.addRow(f"Tilt raw ({fixture.profile.tilt_bits}-bit):", tilt_row)
        left_v.addLayout(form)

        rec_row = QHBoxLayout()
        prev_btn = QPushButton("← Прошлая")
        prev_btn.clicked.connect(self._go_prev_point)
        fix_btn = QPushButton("✓ Зафиксировать точку")
        fix_btn.setMinimumHeight(34)
        fix_btn.setStyleSheet("background: #2e7d32; color: white; font-weight: bold;")
        fix_btn.clicked.connect(self._record_active_point)
        solve_btn = QPushButton("⚡ Рассчитать")
        solve_btn.setMinimumHeight(34)
        solve_btn.setStyleSheet("background: #0a84ff; color: white; font-weight: bold;")
        solve_btn.clicked.connect(self._run_solver)
        rec_row.addWidget(prev_btn)
        rec_row.addWidget(fix_btn, stretch=2)
        rec_row.addWidget(solve_btn, stretch=1)
        left_v.addLayout(rec_row)
        body.addWidget(left_box, stretch=5)

        # Right column: Result heatmap diagram, status/metrics, per-point diagnostic table & perimeter walk
        right_box = QGroupBox("3. Диагностика, карта ошибок танцпола и проверка")
        right_v = QVBoxLayout(right_box)
        self.preview = FloorPreviewWidget()
        right_v.addWidget(self.preview, stretch=2)

        self.metrics_lbl = QLabel("Зафиксируй минимум 5 точек (Центр + 4 угла) и нажми «Рассчитать».")
        self.metrics_lbl.setWordWrap(True)
        right_v.addWidget(self.metrics_lbl)

        self.diag_table = QTableWidget(0, 6)
        self.diag_table.setHorizontalHeaderLabels(["Точка", "Цель м", "Хит м", "Ошибка", "Углы° / Ветвь", "α° / S / Статус"])
        self.diag_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.diag_table.verticalHeader().setVisible(False)
        self.diag_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.diag_table.setMinimumHeight(135)
        right_v.addWidget(self.diag_table, stretch=2)

        # Verification mode: perimeter walk + spot checks
        ver_row = QHBoxLayout()
        self.walk_btn = QPushButton("▶ Обход периметра")
        self.walk_btn.setCheckable(True)
        self.walk_btn.toggled.connect(self._toggle_perimeter_walk)
        ver_row.addWidget(self.walk_btn)
        for lbl, uv in (("Центр", (0.5, 0.5)), ("P1(0,0)", (0.0, 0.0)), ("M12", (0.5, 0.0)), ("M23", (1.0, 0.5))):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _=False, p=uv: self._aim_check_uv(*p))
            ver_row.addWidget(b)
        right_v.addLayout(ver_row)
        body.addWidget(right_box, stretch=5)
        root.addLayout(body, stretch=1)

        # Bottom action buttons
        bot_row = QHBoxLayout()
        self.rollback_btn = QPushButton("↩ Откат к предыдущей")
        self.rollback_btn.setEnabled(placement.previous_floor_cal is not None)
        self.rollback_btn.clicked.connect(self._on_rollback)
        accept_btn = QPushButton("Принять калибровку")
        accept_btn.setMinimumHeight(36)
        accept_btn.setStyleSheet("background: #2e7d32; color: white; font-weight: bold;")
        accept_btn.clicked.connect(self._on_accept)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setMinimumHeight(36)
        cancel_btn.clicked.connect(self.reject)
        bot_row.addWidget(self.rollback_btn)
        bot_row.addStretch(1)
        bot_row.addWidget(accept_btn)
        bot_row.addWidget(cancel_btn)
        root.addLayout(bot_row)

        self._on_step_changed()
        self._select_point(0)
        if self._candidate_model is not None:
            self._show_model_result(self._candidate_model)

    @property
    def accepted_model(self) -> FloorCalibrationModel | None:
        return self._accepted_model

    def _make_axis_controls(self, lo: int = 0, hi: int = U16_MAX) -> tuple[QSlider, QSpinBox, QHBoxLayout]:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setSingleStep(64)
        slider.valueChanged.connect(self._on_slider_moved)
        spin.valueChanged.connect(self._on_spin_moved)
        row = QHBoxLayout()
        row.addWidget(slider, stretch=1)
        row.addWidget(spin)
        return slider, spin, row

    def _set_sliders(self, pan: float, tilt: float) -> None:
        self._syncing = True
        self.pan_slider.setValue(round(pan))
        self.pan_spin.setValue(round(pan))
        self.tilt_slider.setValue(round(tilt))
        self.tilt_spin.setValue(round(tilt))
        self._syncing = False

    def _on_mode_changed(self) -> None:
        is_global = str(self.anchor_combo.currentData() or "global") == "global"
        if not is_global and self._required_count() > 9:
            self.pts_combo.setCurrentIndex(1)  # Free-rectangle supports 5 or 9 points
        self._refresh_point_buttons()

    def _on_step_changed(self) -> None:
        self._step_raw = int(self.step_combo.currentData() or 64)
        self.pan_spin.setSingleStep(self._step_raw)
        self.tilt_spin.setSingleStep(self._step_raw)

    def _nudge(self, dp: int, dt: int) -> None:
        np = max(self.pan_spin.minimum(), min(self.pan_spin.maximum(), self.pan_spin.value() + dp * self._step_raw))
        nt = max(self.tilt_spin.minimum(), min(self.tilt_spin.maximum(), self.tilt_spin.value() + dt * self._step_raw))
        self._set_sliders(np, nt)
        self.fixture.set_aim_u16(float(np), float(nt))

    def _on_slider_moved(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_spin.setValue(self.pan_slider.value())
        self.tilt_spin.setValue(self.tilt_slider.value())
        self._syncing = False
        self.fixture.set_aim_u16(float(self.pan_slider.value()), float(self.tilt_slider.value()))

    def _on_spin_moved(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_slider.setValue(self.pan_spin.value())
        self.tilt_slider.setValue(self.tilt_spin.value())
        self._syncing = False
        self.fixture.set_aim_u16(float(self.pan_spin.value()), float(self.tilt_spin.value()))

    def _required_count(self) -> int:
        cnt = int(self.pts_combo.currentData() or 5)
        if str(self.anchor_combo.currentData() or "global") != "global":
            return min(9, cnt)
        return cnt

    def _refresh_point_buttons(self) -> None:
        req = self._required_count()
        if self._active_idx >= req:
            self._active_idx = 0
        ctrl_pts = build_global_control_points(self._venue_w, self._venue_d)
        done_req = sum(1 for i in range(req) if i in self._recorded)
        cur_title = ctrl_pts[self._active_idx][1] if self._active_idx < len(ctrl_pts) else POINT_NAMES_RU[self._active_idx]
        self.progress_lbl.setText(f"Прогресс: {done_req}/{req}  |  Текущая: {cur_title}")
        for idx, btn in self._pt_btns.items():
            btn.setVisible(idx < req)
            is_sel = idx == self._active_idx
            is_done = idx in self._recorded
            base = WIZARD_POINTS_17[idx][2]
            btn.blockSignals(True)
            btn.setChecked(is_sel)
            btn.setText(f"✓ {base}" if is_done else base)
            if is_sel:
                btn.setStyleSheet("background: #0a84ff; color: white; font-weight: bold;")
            elif is_done:
                btn.setStyleSheet("background: #1f4d2e; color: #b7f5c8; font-weight: bold;")
            else:
                btn.setStyleSheet("background: #262b36; color: #e5e9f0;")
            btn.blockSignals(False)

    def _select_point(self, idx: int) -> None:
        self._stop_walk()
        self._active_idx = idx
        _, _, _, u, v, _, _ = WIZARD_POINTS_17[idx]
        if idx in self._recorded:
            pan, tilt = self._recorded[idx]
        else:
            pan, tilt = self.fixture.current_pan, self.fixture.current_tilt
        self._set_sliders(pan, tilt)
        self.fixture.set_aim_u16(pan, tilt)
        self._on_corner_preview(u, v)
        self._refresh_point_buttons()

    def _go_prev_point(self) -> None:
        self._select_point(max(0, self._active_idx - 1))

    def _record_active_point(self) -> None:
        self._recorded[self._active_idx] = (float(self.pan_spin.value()), float(self.tilt_spin.value()))
        req = self._required_count()
        next_idx = self._active_idx + 1 if self._active_idx + 1 < req else self._active_idx
        self._refresh_point_buttons()
        if all(i in self._recorded for i in range(req)):
            self._run_solver()
        elif next_idx != self._active_idx:
            self._select_point(next_idx)

    def _run_solver(self) -> None:
        self._stop_walk()
        req = self._required_count()
        missing = [POINT_NAMES_RU[i] for i in range(req) if i not in self._recorded]
        if missing:
            self.metrics_lbl.setText(f"Не хватает точек ({len(missing)}): {', '.join(missing)}.")
            return
        raws = [self._recorded[i] for i in range(req)]
        prof = self.fixture.profile
        try:
            model = calibrate_floor(
                raw_points=raws,
                anchor_mode=str(self.anchor_combo.currentData() or "global"),
                anchor_value=self.anchor_spin.value(),
                pan_range_deg=prof.pan_range_deg,
                tilt_range_deg=prof.tilt_range_deg,
                mount=self.placement.mount,
                first_corner_name=self.first_corner_edit.text().strip() or "P1 (0, 0)",
                pan_bits=prof.pan_bits,
                tilt_bits=prof.tilt_bits,
                pan_raw_min=float(self.placement.pan_min),
                pan_raw_max=float(self.placement.pan_max),
                tilt_raw_min=float(self.placement.tilt_min),
                tilt_raw_max=float(self.placement.tilt_max),
                floor_width_m=self._venue_w,
                floor_length_m=self._venue_d,
                max_pan_speed_deg_s=prof.max_pan_speed_deg_s,
                max_tilt_speed_deg_s=prof.max_tilt_speed_deg_s,
                hint_xy=(self.placement.x_m, self.placement.y_m),
            )
        except CalibrationError as exc:
            self._candidate_model = None
            self.preview.set_model(None)
            self.diag_table.setRowCount(0)
            self.metrics_lbl.setStyleSheet("color: #ff6961; font-weight: bold;")
            self.metrics_lbl.setText(f"[FAILED] Ошибка калибровки: {exc}")
            return

        self._candidate_model = model
        self._show_model_result(model)

    def _show_model_result(self, model: FloorCalibrationModel) -> None:
        self.preview.set_model(model)
        unit = "отн." if model.is_relative else "м"
        worst_name = (
            model.point_diagnostics[model.worst_point_idx].point_id
            if model.point_diagnostics and model.worst_point_idx < len(model.point_diagnostics)
            else (POINT_NAMES_RU[model.worst_point_idx] if model.worst_point_idx < len(POINT_NAMES_RU) else "?")
        )
        lines = [
            f"Статус: <b>[{model.status}]</b> | Пол: <b>{model.width_m:.2f}×{model.length_m:.2f} {unit}</b> | Пушка: ({model.gun_x:.2f}, {model.gun_y:.2f}, h={model.gun_h:.2f} {unit})",
            f"RMS: <b>{model.rms_cm:.1f} см</b> | MAE: {model.mae_cm:.1f} см | Max: <b>{model.max_error_cm:.1f} см</b> ({worst_name}) | cond={model.condition_number:.1f} | min α={model.min_grazing_deg:.1f}°",
        ]
        if model.observability_notes:
            lines.append("ℹ " + " ".join(model.observability_notes))
        if model.warnings:
            lines.append("⚠ " + " | ".join(model.warnings))

        status_colors = {"GOOD": "#34c759", "DEGRADED": "#ffcc00", "UNRELIABLE": "#ff9500", "FAILED": "#ff453a"}
        self.metrics_lbl.setStyleSheet(f"color: {status_colors.get(model.status, '#e5e9f0')};")
        self.metrics_lbl.setText("<br>".join(lines))

        # Populate per-point diagnostic table
        self.diag_table.setRowCount(len(model.point_diagnostics))
        for r, d in enumerate(model.point_diagnostics):
            cells = (
                d.point_id,
                f"({d.expected_x:.1f}, {d.expected_y:.1f})",
                f"({d.predicted_x:.2f}, {d.predicted_y:.2f})",
                f"{d.error_cm:.1f} см",
                f"{d.pan_deg:.1f}°/{d.tilt_deg:.1f}° [B{d.branch_id}]",
                f"{d.grazing_deg:.1f}° | {d.sensitivity_m_per_deg:.2f}м/° | {d.status}",
            )
            for c, txt in enumerate(cells):
                item = QTableWidgetItem(txt)
                if d.status == "UNRELIABLE":
                    item.setForeground(QColor("#ff6961"))
                elif d.status == "DEGRADED":
                    item.setForeground(QColor("#ffcc00"))
                self.diag_table.setItem(r, c, item)

    def _aim_check_uv(self, u: float, v: float) -> None:
        self._stop_walk()
        if self._candidate_model is None:
            return
        x, y = self._candidate_model.uv_to_floor_xy(u, v)
        cand, reason = self._candidate_model.solve_ik(x, y, self.fixture.current_pan, self.fixture.current_tilt)
        if cand is None:
            self.fixture.blanked = True
            QMessageBox.warning(self, "Точка недостижима", f"Координата ({x:.2f}, {y:.2f}) м недостижима: {reason}.")
            return
        self.fixture.blanked = False
        self.fixture.set_aim_u16(cand.pan_raw, cand.tilt_raw)
        self._set_sliders(cand.pan_raw, cand.tilt_raw)
        self.preview.set_probe((x, y))
        self._on_corner_preview(u, v)

    def _toggle_perimeter_walk(self, active: bool) -> None:
        if not active:
            self._stop_walk()
            return
        if self._candidate_model is None:
            self.walk_btn.setChecked(False)
            return
        m = self._candidate_model
        if m.use_global_frame:
            perim = [(0.0, 0.0), (m.width_m, 0.0), (m.width_m, m.length_m), (0.0, m.length_m)]
        else:
            hw, hl = m.width_m * 0.5, m.length_m * 0.5
            perim = [(-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl)]
        self._walk_traj = plan_floor_trajectory(
            m, perim, max_step_m=0.08, closed=True,
            start_pan_raw=self.fixture.current_pan, start_tilt_raw=self.fixture.current_tilt,
        )
        if not self._walk_traj:
            self.walk_btn.setChecked(False)
            return
        self._walk_idx = 0
        self._walk_timer.start(35)

    def _on_walk_tick(self) -> None:
        if not self._walk_traj:
            return
        smp = self._walk_traj[self._walk_idx % len(self._walk_traj)]
        self._walk_idx += 1
        if smp.blank:
            self.fixture.hold_blanking(max(0.05, smp.blank_hold_s))
        else:
            self.fixture.blanked = False
        self.fixture.set_aim_u16(smp.pan_raw, smp.tilt_raw)
        self.preview.set_probe((smp.x, smp.y))

    def _stop_walk(self) -> None:
        self._walk_timer.stop()
        self.fixture.blanked = False
        self.preview.set_probe(None)
        if hasattr(self, "walk_btn") and self.walk_btn.isChecked():
            self.walk_btn.blockSignals(True)
            self.walk_btn.setChecked(False)
            self.walk_btn.blockSignals(False)

    def _on_rollback(self) -> None:
        if self.placement.rollback_floor_calibration():
            self._candidate_model = self.placement.floor_cal
            if self._candidate_model is not None:
                self._show_model_result(self._candidate_model)

    def _on_accept(self) -> None:
        self._stop_walk()
        if self._candidate_model is None:
            QMessageBox.warning(self, "Нет расчёта", "Сначала зафиксируй точки и нажми «Рассчитать».")
            return
        self._accepted_model = self._candidate_model
        self.accept()

    def _restore_fixture(self) -> None:
        self._stop_walk()
        dim, sh, gobo, prism, blank, cal_mode = self._saved_fx_state
        self.fixture.dimmer = dim
        self.fixture.shutter = sh
        self.fixture.gobo = gobo
        self.fixture.prism = prism
        self.fixture.blanked = blank
        self.fixture.calibrated_raw_mode = cal_mode

    def accept(self) -> None:
        self._restore_fixture()
        super().accept()

    def reject(self) -> None:
        self._restore_fixture()
        super().reject()
