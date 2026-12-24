from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.calibration import (
    DEFAULT_TILT_VERTICAL_RAW,
    FLOOR_LENGTH_M,
    FLOOR_WIDTH_M,
    HALL_LANDMARKS,
    RAW_MAX,
    CalibrationError,
    FixtureCalibration,
    calibrate_single_point,
)
from models.fixture import U16_MAX, Fixture
from models.venue import FixturePlacement
from ui.dmx_theme import FlowLayout, card, fit_window_to_screen, set_variant, wrap_scroll


class CenteredHallPreview(QWidget):
    """Схема танцпола с центром (0, 0), ориентирами зала и вычисленной позицией пушки."""

    def __init__(self, width_m: float, length_m: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.width_m = width_m
        self.length_m = length_m
        self.model: FixtureCalibration | None = None
        self.check_xy: tuple[float, float] = (0.0, 0.0)
        self.setMinimumSize(240, 180)

    def set_model(self, model: FixtureCalibration | None, check_xy: tuple[float, float] = (0.0, 0.0)) -> None:
        self.model = model
        self.check_xy = check_xy
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#12151d"))

        hw = self.width_m * 0.5
        hl = self.length_m * 0.5
        xs = [-hw - 1.5, hw + 1.5]
        ys = [-hl - 1.5, hl + 1.5]
        if self.model is not None:
            xs.append(self.model.gun_x)
            ys.append(self.model.gun_y)
        min_x, max_x = min(xs) - 1.0, max(xs) + 1.0
        min_y, max_y = min(ys) - 1.0, max(ys) + 1.0

        pad = 28.0
        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)
        scale = min((self.width() - 2 * pad) / span_x, (self.height() - 2 * pad) / span_y)
        cx_w = self.width() * 0.5
        cy_h = self.height() * 0.5
        mid_x = 0.5 * (min_x + max_x)
        mid_y = 0.5 * (min_y + max_y)

        def to_px(x: float, y: float) -> QPointF:
            return QPointF(cx_w + (x - mid_x) * scale, cy_h + (y - mid_y) * scale)

        # Прямоугольник танцпола [-hw..hw] x [-hl..hl]
        tl = to_px(-hw, -hl)
        br = to_px(hw, hl)
        rect = QRectF(tl, br)
        p.setPen(QPen(QColor("#384359"), 1.6))
        p.setBrush(QBrush(QColor("#181d28")))
        p.drawRect(rect)

        # Оси через центр (0, 0)
        p.setPen(QPen(QColor("#2c3547"), 1.0, Qt.PenStyle.DashLine))
        p.drawLine(to_px(-hw, 0.0), to_px(hw, 0.0))
        p.drawLine(to_px(0.0, -hl), to_px(0.0, hl))

        # Ориентиры зала
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QColor("#868fa2"))
        p.drawText(QRectF(rect.left(), rect.top() - 18, rect.width(), 16), Qt.AlignmentFlag.AlignCenter, "Вход — Выход (−Y)")
        p.setPen(QColor("#7bb3ee"))
        p.drawText(QRectF(rect.left(), rect.bottom() + 2, rect.width(), 16), Qt.AlignmentFlag.AlignCenter, "Лазер (+Y)")
        p.setPen(QColor("#d2b07c"))
        p.drawText(QRectF(rect.right() + 4, rect.center().y() - 10, 90, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Молодожёны")
        p.setPen(QColor("#6faef2"))
        p.drawText(QRectF(rect.left() - 62, rect.center().y() - 10, 58, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "Пульт")

        # Центр (0, 0)
        c_pt = to_px(0.0, 0.0)
        p.setPen(QPen(QColor("#ffd60a"), 1.5))
        p.setBrush(QBrush(QColor("#ffd60a")))
        p.drawEllipse(c_pt, 4.0, 4.0)
        p.drawText(c_pt + QPointF(6, -5), "(0, 0)")

        if self.model is not None:
            gp = to_px(self.model.gun_x, self.model.gun_y)
            tp = to_px(self.check_xy[0], self.check_xy[1])
            p.setPen(QPen(QColor("#479ffa"), 1.8, Qt.PenStyle.DashLine))
            p.drawLine(gp, tp)

            p.setPen(QPen(QColor("#ffffff"), 1.5))
            p.setBrush(QBrush(QColor("#2fb675")))
            p.drawEllipse(gp, 6.0, 6.0)
            p.setPen(QColor("#e5e9f0"))
            p.drawText(gp + QPointF(8, 4), f"Пушка ({self.model.gun_x:+.1f}, {self.model.gun_y:+.1f}, h={self.model.gun_h:.1f})")

            p.setPen(QPen(QColor("#ff3b30"), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(tp, 6.5, 6.5)


class CalibrationDialog(QDialog):
    """Быстрая 1-точечная калибровка пушки: Pan=0 по ориентирам зала + наведение в центр (0, 0)."""

    def __init__(
        self,
        placement: FixturePlacement,
        fixture: Fixture,
        preview_cb: Callable[[float, float], None],
        parent: QWidget | None = None,
        venue_w: float = FLOOR_WIDTH_M,
        venue_d: float = FLOOR_LENGTH_M,
    ) -> None:
        super().__init__(parent)
        self.placement = placement
        self.fixture = fixture
        self._preview_cb = preview_cb
        self._venue_w = max(2.0, float(venue_w))
        self._venue_d = max(2.0, float(venue_d))
        self._orig_cal_mode = fixture.calibrated_raw_mode
        self._candidate_model: FixtureCalibration | None = placement.floor_cal
        self._accepted_model: FixtureCalibration | None = None
        self._center_pan_raw: float | None = (
            placement.floor_cal.center_pan_raw if placement.floor_cal is not None else None
        )
        self._center_tilt_raw: float | None = (
            placement.floor_cal.center_tilt_raw if placement.floor_cal is not None else None
        )
        self._active_check_xy: tuple[float, float] = (0.0, 0.0)
        self._syncing = False

        fixture.calibrated_raw_mode = True
        fixture.clear_raw_override()
        fixture.dimmer = 255
        fixture.set_shutter_open()
        fixture.set_gobo_preset(None)
        fixture.set_prism_mode(None)
        try:
            fixture.set_color_name("white")
        except KeyError:
            pass

        self.setWindowTitle(f"Калибровка (1 точка — центр 0,0) — {placement.name}")
        self.setMinimumSize(660, 480)
        fit_window_to_screen(self, 960, 620)

        self._build_ui()
        self._sync_jog_from_fixture()
        if self._candidate_model is not None:
            self._update_preview_and_info()

    @property
    def accepted_model(self) -> FixtureCalibration | None:
        return self._accepted_model

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(4)

        # --- Левая панель: Шаги 1 и 2 ---
        left_w = QWidget()
        lv = QVBoxLayout(left_w)
        lv.setContentsMargins(0, 0, 4, 0)
        lv.setSpacing(10)

        # Шаг 1: Pan=0 и параметры установки
        step1_card, s1 = card("Шаг 1: Pan = 0 и ориентир зала")
        zero_row = FlowLayout(spacing=6)
        zero_btn = QPushButton("Отправить Pan=0, Tilt=0")
        set_variant(zero_btn, "primary")
        zero_btn.clicked.connect(lambda: self._send_raw(0, 0))
        zero_hor_btn = QPushButton("Pan=0, Tilt=горизонт")
        zero_hor_btn.setToolTip("Удобно, если при Tilt=0 голова смотрит в пол и плохо видно сторону Pan=0")
        zero_hor_btn.clicked.connect(self._send_pan_zero_horizon)
        zero_row.addWidget(zero_btn)
        zero_row.addWidget(zero_hor_btn)
        s1.addLayout(zero_row)

        form = QFormLayout()
        form.setSpacing(6)

        self.landmark_combo = QComboBox()
        for lid, lbl, _deg in HALL_LANDMARKS:
            self.landmark_combo.addItem(lbl, lid)
        if self._candidate_model is not None:
            idx = self.landmark_combo.findData(self._candidate_model.landmark_id)
            if idx >= 0:
                self.landmark_combo.setCurrentIndex(idx)
        self.landmark_combo.currentIndexChanged.connect(self._recalc_if_ready)
        form.addRow("Куда смотрит при Pan=0:", self.landmark_combo)

        self.height_spin = QDoubleSpinBox()
        self.height_spin.setRange(0.2, 30.0)
        self.height_spin.setDecimals(2)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setSuffix(" м")
        self.height_spin.setValue(self.placement.effective_height_m())
        self.height_spin.valueChanged.connect(self._recalc_if_ready)
        form.addRow("Высота пушки h:", self.height_spin)

        self.mount_combo = QComboBox()
        self.mount_combo.addItem("⬆ Верх (леса / ферма)", "truss")
        self.mount_combo.addItem("⬇ Пол (земля / стойка)", "floor")
        cur_m = self._candidate_model.mount if self._candidate_model is not None else self.placement.mount
        self.mount_combo.setCurrentIndex(1 if cur_m == "floor" else 0)
        self.mount_combo.currentIndexChanged.connect(self._recalc_if_ready)
        form.addRow("Монтаж:", self.mount_combo)

        signs_row = QHBoxLayout()
        self.sign_pan_combo = QComboBox()
        self.sign_pan_combo.addItem("Pan: обычно (+1)", 1)
        self.sign_pan_combo.addItem("Pan: инверсия (−1)", -1)
        if self._candidate_model is not None and self._candidate_model.sign_pan < 0:
            self.sign_pan_combo.setCurrentIndex(1)
        self.sign_pan_combo.currentIndexChanged.connect(self._recalc_if_ready)

        self.sign_tilt_combo = QComboBox()
        self.sign_tilt_combo.addItem("Tilt: обычно (+1)", 1)
        self.sign_tilt_combo.addItem("Tilt: инверсия (−1)", -1)
        if self._candidate_model is not None and self._candidate_model.sign_tilt < 0:
            self.sign_tilt_combo.setCurrentIndex(1)
        self.sign_tilt_combo.currentIndexChanged.connect(self._recalc_if_ready)
        signs_row.addWidget(self.sign_pan_combo)
        signs_row.addWidget(self.sign_tilt_combo)
        form.addRow("Направление осей:", signs_row)

        self.tilt_vert_spin = QSpinBox()
        self.tilt_vert_spin.setRange(0, U16_MAX)
        self.tilt_vert_spin.setSingleStep(256)
        self.tilt_vert_spin.setValue(
            int(round(self._candidate_model.tilt_vertical_raw))
            if self._candidate_model is not None
            else int(DEFAULT_TILT_VERTICAL_RAW)
        )
        self.tilt_vert_spin.setToolTip("Значение Tilt (0..65535), при котором луч смотрит строго вертикально (обычно 32768 = 50%)")
        self.tilt_vert_spin.valueChanged.connect(self._recalc_if_ready)
        form.addRow("Вертикаль Tilt (raw):", self.tilt_vert_spin)

        self.tilt_range_spin = QDoubleSpinBox()
        self.tilt_range_spin.setRange(90.0, 360.0)
        self.tilt_range_spin.setDecimals(1)
        self.tilt_range_spin.setSingleStep(5.0)
        self.tilt_range_spin.setSuffix("°")
        self.tilt_range_spin.setValue(
            float(self._candidate_model.tilt_range_deg)
            if self._candidate_model is not None
            else float(self.fixture.profile.tilt_range_deg)
        )
        self.tilt_range_spin.setToolTip("Полный механический ход головы по Tilt (у 7R Beam обычно 230°–250°, реже 270°)")
        self.tilt_range_spin.valueChanged.connect(self._recalc_if_ready)
        form.addRow("Ход Tilt (°):", self.tilt_range_spin)

        s1.addLayout(form)
        lv.addWidget(step1_card)

        # Шаг 2: Наведение в центр (0, 0)
        step2_card, s2 = card("Шаг 2: Наведи луч в центр танцпола (0, 0)")

        self.pan_slider = QSlider(Qt.Orientation.Horizontal)
        self.pan_slider.setRange(0, U16_MAX)
        self.pan_spin = QSpinBox()
        self.pan_spin.setRange(0, U16_MAX)
        self.pan_spin.setSingleStep(256)
        self.pan_slider.valueChanged.connect(self._on_pan_slider)
        self.pan_spin.valueChanged.connect(self._on_pan_spin)
        pr = QHBoxLayout()
        pr.addWidget(QLabel("Pan:"))
        pr.addWidget(self.pan_slider, 1)
        pr.addWidget(self.pan_spin)
        s2.addLayout(pr)

        self.tilt_slider = QSlider(Qt.Orientation.Horizontal)
        self.tilt_slider.setRange(0, U16_MAX)
        self.tilt_slider.setValue(int(DEFAULT_TILT_VERTICAL_RAW))
        self.tilt_spin = QSpinBox()
        self.tilt_spin.setRange(0, U16_MAX)
        self.tilt_spin.setSingleStep(256)
        self.tilt_slider.valueChanged.connect(self._on_tilt_slider)
        self.tilt_spin.valueChanged.connect(self._on_tilt_spin)
        tr = QHBoxLayout()
        tr.addWidget(QLabel("Tilt:"))
        tr.addWidget(self.tilt_slider, 1)
        tr.addWidget(self.tilt_spin)
        s2.addLayout(tr)

        jog_row = FlowLayout(spacing=6)
        for lbl, dp, dt in (("← Pan", -1024, 0), ("Pan →", 1024, 0), ("↑ Tilt", 0, -1024), ("Tilt ↓", 0, 1024)):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _=False, x=dp, y=dt: self._nudge(x, y))
            jog_row.addWidget(b)
        s2.addLayout(jog_row)

        fix_btn = QPushButton("✓ Зафиксировать центр (0, 0) и рассчитать")
        set_variant(fix_btn, "action")
        fix_btn.setMinimumHeight(38)
        fix_btn.clicked.connect(self._capture_center)
        s2.addWidget(fix_btn)

        lv.addWidget(step2_card)
        lv.addStretch(1)
        self.splitter.addWidget(wrap_scroll(left_w))

        # --- Правая панель: Схема площадки и Шаг 3 (живая проверка) ---
        right_w = QWidget()
        rv = QVBoxLayout(right_w)
        rv.setContentsMargins(4, 0, 0, 0)
        rv.setSpacing(10)

        prev_card, pv = card("Шаг 3: Проверка и доворот базы", f"центр (0,0), зал {self._venue_w:g}×{self._venue_d:g} м")
        self.preview = CenteredHallPreview(self._venue_w, self._venue_d, self)
        pv.addWidget(self.preview, stretch=1)

        self.info_lbl = QLabel("1) Нажми «Pan=0» и выбери ориентир зала.\n2) Наведи луч в центр танцпола (0, 0) и нажми «Зафиксировать центр».")
        self.info_lbl.setWordWrap(True)
        pv.addWidget(self.info_lbl)

        # Ползунок тонкого доворота базы ±45°
        fine_row = QHBoxLayout()
        fine_row.addWidget(QLabel("Доворот базы:"))
        self.fine_slider = QSlider(Qt.Orientation.Horizontal)
        self.fine_slider.setRange(-450, 450)  # -45.0° .. +45.0° с шагом 0.1°
        self.fine_slider.setValue(
            int(round(self._candidate_model.pan_fine_deg * 10.0)) if self._candidate_model is not None else 0
        )
        self.fine_lbl = QLabel(f"{self.fine_slider.value() / 10.0:+.1f}°")
        self.fine_lbl.setMinimumWidth(46)
        self.fine_slider.valueChanged.connect(self._on_fine_changed)
        fine_row.addWidget(self.fine_slider, 1)
        fine_row.addWidget(self.fine_lbl)
        pv.addLayout(fine_row)

        # Кнопки живой проверки по ориентирам зала
        hw, hl = self._venue_w * 0.5, self._venue_d * 0.5
        chk_row = FlowLayout(spacing=6)
        for lbl, xy in (
            ("Центр (0, 0)", (0.0, 0.0)),
            ("Молодожёны", (hw, 0.0)),
            ("Вход — Выход", (0.0, -hl)),
            ("Лазер", (0.0, hl)),
            ("Пульт", (-hw, 0.0)),
        ):
            b = QPushButton(lbl)
            b.clicked.connect(lambda _=False, pt=xy: self._aim_check_xy(*pt))
            chk_row.addWidget(b)
        pv.addLayout(chk_row)

        rv.addWidget(prev_card, stretch=1)
        self.splitter.addWidget(wrap_scroll(right_w))
        self.splitter.setStretchFactor(0, 5)
        self.splitter.setStretchFactor(1, 5)
        root.addWidget(self.splitter, stretch=1)

        # Нижняя панель кнопок
        bot = QHBoxLayout()
        self.rollback_btn = QPushButton("↩ Откат")
        self.rollback_btn.setEnabled(self.placement.previous_floor_cal is not None)
        self.rollback_btn.clicked.connect(self._on_rollback)
        accept_btn = QPushButton("Принять калибровку")
        accept_btn.setMinimumHeight(36)
        set_variant(accept_btn, "primary")
        accept_btn.clicked.connect(self._on_accept)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setMinimumHeight(36)
        cancel_btn.clicked.connect(self.reject)
        bot.addWidget(self.rollback_btn)
        bot.addStretch(1)
        bot.addWidget(accept_btn)
        bot.addWidget(cancel_btn)
        root.addLayout(bot)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "splitter"):
            want = Qt.Orientation.Vertical if self.width() < 780 else Qt.Orientation.Horizontal
            if self.splitter.orientation() != want:
                self.splitter.setOrientation(want)

    def _sync_jog_from_fixture(self) -> None:
        self._syncing = True
        p = int(round(self.fixture.target_pan))
        t = int(round(self.fixture.target_tilt))
        self.pan_slider.setValue(p)
        self.pan_spin.setValue(p)
        self.tilt_slider.setValue(t)
        self.tilt_spin.setValue(t)
        self._syncing = False

    def _send_raw(self, pan_raw: float, tilt_raw: float) -> None:
        p = max(0, min(U16_MAX, int(round(pan_raw))))
        t = max(0, min(U16_MAX, int(round(tilt_raw))))
        self._syncing = True
        self.pan_slider.setValue(p)
        self.pan_spin.setValue(p)
        self.tilt_slider.setValue(t)
        self.tilt_spin.setValue(t)
        self._syncing = False
        self.fixture.set_aim_u16(float(p), float(t), snap=True)

    def _send_pan_zero_horizon(self) -> None:
        # 90° от вертикали по Tilt -> луч смотрит горизонтально в сторону Pan=0
        t_vert = float(self.tilt_vert_spin.value())
        sign_t = int(self.sign_tilt_combo.currentData() or 1)
        t_range = max(1.0, float(self.tilt_range_spin.value()))
        t_hor = t_vert + sign_t * (90.0 / t_range) * RAW_MAX
        self._send_raw(0.0, t_hor)

    def _on_pan_slider(self, v: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_spin.setValue(v)
        self._syncing = False
        self.fixture.set_aim_u16(float(v), float(self.tilt_spin.value()), snap=True)

    def _on_pan_spin(self, v: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_slider.setValue(v)
        self._syncing = False
        self.fixture.set_aim_u16(float(v), float(self.tilt_spin.value()), snap=True)

    def _on_tilt_slider(self, v: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.tilt_spin.setValue(v)
        self._syncing = False
        self.fixture.set_aim_u16(float(self.pan_spin.value()), float(v), snap=True)

    def _on_tilt_spin(self, v: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.tilt_slider.setValue(v)
        self._syncing = False
        self.fixture.set_aim_u16(float(self.pan_spin.value()), float(v), snap=True)

    def _nudge(self, dp: int, dt: int) -> None:
        self._send_raw(self.pan_spin.value() + dp, self.tilt_spin.value() + dt)

    def _capture_center(self) -> None:
        self._center_pan_raw = float(self.pan_spin.value())
        self._center_tilt_raw = float(self.tilt_spin.value())
        self._active_check_xy = (0.0, 0.0)
        self._recalc_model(show_error=True)

    def _on_fine_changed(self, val: int) -> None:
        self.fine_lbl.setText(f"{val / 10.0:+.1f}°")
        if self._recalc_model(show_error=False) and self._candidate_model is not None:
            self._aim_check_xy(*self._active_check_xy)

    def _recalc_if_ready(self) -> None:
        if self._center_pan_raw is not None and self._center_tilt_raw is not None:
            self._recalc_model(show_error=False)

    def _recalc_model(self, show_error: bool = False) -> bool:
        if self._center_pan_raw is None or self._center_tilt_raw is None:
            return False
        try:
            model = calibrate_single_point(
                known_height_m=self.height_spin.value(),
                center_pan_raw=self._center_pan_raw,
                center_tilt_raw=self._center_tilt_raw,
                landmark_id=str(self.landmark_combo.currentData() or "newlyweds"),
                pan_fine_deg=self.fine_slider.value() / 10.0,
                tilt_vertical_raw=float(self.tilt_vert_spin.value()),
                sign_pan=int(self.sign_pan_combo.currentData() or 1),
                sign_tilt=int(self.sign_tilt_combo.currentData() or 1),
                pan_range_deg=self.fixture.profile.pan_range_deg,
                tilt_range_deg=float(self.tilt_range_spin.value()),
                mount=str(self.mount_combo.currentData() or "truss"),
                floor_width_m=self._venue_w,
                floor_length_m=self._venue_d,
                pan_bits=self.fixture.profile.pan_bits,
                tilt_bits=self.fixture.profile.tilt_bits,
                pan_raw_min=float(self.placement.pan_min),
                pan_raw_max=float(self.placement.pan_max),
                tilt_raw_min=float(self.placement.tilt_min),
                tilt_raw_max=float(self.placement.tilt_max),
                max_pan_speed_deg_s=self.fixture.profile.max_pan_speed_deg_s,
                max_tilt_speed_deg_s=self.fixture.profile.max_tilt_speed_deg_s,
            )
        except CalibrationError as exc:
            self._candidate_model = None
            self.preview.set_model(None)
            self.info_lbl.setText(f"<span style='color:#e2525e;'>{exc}</span>")
            if show_error:
                QMessageBox.warning(self, "Калибровка", str(exc))
            return False

        self._candidate_model = model
        self._update_preview_and_info()
        return True

    def _update_preview_and_info(self) -> None:
        m = self._candidate_model
        self.preview.set_model(m, self._active_check_xy)
        if m is None:
            return
        self.info_lbl.setText(
            f"<b>Вычислено положение пушки:</b> X = <b>{m.gun_x:+.2f} м</b>, Y = <b>{m.gun_y:+.2f} м</b>, h = <b>{m.gun_h:.2f} м</b><br>"
            f"Pan=0 → <b>{self.landmark_combo.currentText()}</b> (итого <b>{m.pan_zero_deg:+.1f}°</b>) · Центр raw: ({m.center_pan_raw:.0f}, {m.center_tilt_raw:.0f})"
        )

    def _aim_check_xy(self, x: float, y: float) -> None:
        if self._candidate_model is None:
            return
        self._active_check_xy = (x, y)
        cand, reason = self._candidate_model.solve_ik(
            x,
            y,
            prev_pan_raw=self.fixture.current_pan,
            prev_tilt_raw=self.fixture.current_tilt,
        )
        if cand is None:
            self.info_lbl.setText(f"<span style='color:#e59a38;'>Точка ({x:+.1f}, {y:+.1f}) недостижима: {reason}</span>")
            return
        self._send_raw(cand.pan_raw, cand.tilt_raw)
        u = max(0.0, min(1.0, x / self._venue_w + 0.5))
        v = max(0.0, min(1.0, y / self._venue_d + 0.5))
        self._preview_cb(u, v)
        self._update_preview_and_info()

    def _on_rollback(self) -> None:
        if self.placement.rollback_floor_calibration():
            self._candidate_model = self.placement.floor_cal
            self._accepted_model = self.placement.floor_cal
            self.accept()

    def _on_accept(self) -> None:
        if self._candidate_model is None:
            QMessageBox.information(self, "Калибровка", "Сначала зафиксируй центр танцпола (0, 0).")
            return
        self._accepted_model = self._candidate_model
        self.accept()

    def done(self, result: int) -> None:
        self.fixture.calibrated_raw_mode = self._orig_cal_mode if self._accepted_model is None else True
        super().done(result)
