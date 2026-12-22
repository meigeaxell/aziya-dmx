from __future__ import annotations

import threading
from typing import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.camera_calibration import (
    AutoCalFixtureResult,
    DiscoveredCamera,
    FloorHomography,
    LocalCameraClient,
    PhoneCameraClient,
    SpotDetection,
    discover_all_cameras,
    open_camera_client,
    run_batch_auto_calibration,
)
from core.floor_calibration import build_global_control_points
from models.fixture import Fixture
from models.venue import FixturePlacement
from ui.dmx_theme import (
    ACCENT,
    BG,
    DANGER,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    WARN,
    apply_pointer_cursors,
    fit_window_to_screen,
    set_variant,
    svg_icon,
    wrap_scroll,
)

CORNER_LABELS = ("P1 (0,0)", "P2 (W,0)", "P3 (W,L)", "P4 (0,L)")


def qimage_to_gray_scaled(img: QImage, max_w: int = 320) -> tuple[int, int, bytes, float, float]:
    """Преобразует QImage в 8-bit grayscale шириной <= max_w и возвращает (w, h, bytes, scale_x, scale_y)."""
    orig_w = max(1, img.width())
    orig_h = max(1, img.height())
    if orig_w > max_w:
        scaled = img.scaledToWidth(max_w, Qt.TransformationMode.FastTransformation)
    else:
        scaled = img
    gray = scaled.convertToFormat(QImage.Format.Format_Grayscale8)
    w, h = gray.width(), gray.height()
    bpl = gray.bytesPerLine()
    raw = gray.constBits()
    mv = memoryview(raw).tobytes()
    if bpl == w:
        buf = mv[: w * h]
    else:
        buf = b"".join(mv[y * bpl : y * bpl + w] for y in range(h))
    return w, h, buf, orig_w / max(1, w), orig_h / max(1, h)


class CameraFloorPreviewWidget(QWidget):
    """Живое превью камеры с кликабельной разметкой 4 углов танцпола, сеткой гомографии и точкой луча."""

    corners_changed = Signal()

    def __init__(self, venue_w: float, venue_d: float, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.venue_w = venue_w
        self.venue_d = venue_d
        self.num_points = 9
        self._image: QImage | None = None
        self._img_rect = QRectF()
        self.corners: list[tuple[float, float]] = []  # в координатах исходного кадра (px, py)
        self._drag_idx: int = -1
        self._homography: FloorHomography | None = None
        self._last_spot: SpotDetection | None = None
        self._last_spot_label: str = ""
        self.setMinimumSize(260, 200)
        self.setMouseTracking(True)

    def set_frame(self, img: QImage) -> None:
        self._image = img
        self.update()

    def set_num_points(self, n: int) -> None:
        self.num_points = 9 if n == 9 else 5
        self.update()

    def set_spot(self, spot: SpotDetection | None, label: str = "") -> None:
        self._last_spot = spot
        self._last_spot_label = label
        self.update()

    def reset_corners(self) -> None:
        self.corners.clear()
        self._homography = None
        self.corners_changed.emit()
        self.update()

    def homography(self) -> FloorHomography | None:
        return self._homography

    def _rebuild_homography(self) -> None:
        if len(self.corners) == 4:
            try:
                self._homography = FloorHomography(self.corners, self.venue_w, self.venue_d)
            except ValueError:
                self._homography = None
        else:
            self._homography = None

    def _widget_to_img(self, pt: QPointF) -> tuple[float, float] | None:
        if self._image is None or self._img_rect.width() <= 1.0 or self._img_rect.height() <= 1.0:
            return None
        rx = (pt.x() - self._img_rect.left()) / self._img_rect.width()
        ry = (pt.y() - self._img_rect.top()) / self._img_rect.height()
        if not (0.0 <= rx <= 1.0 and 0.0 <= ry <= 1.0):
            return None
        return (rx * self._image.width(), ry * self._image.height())

    def _img_to_widget(self, px: float, py: float) -> QPointF:
        if self._image is None or self._image.width() <= 0 or self._image.height() <= 0:
            return QPointF(0.0, 0.0)
        sx = self._img_rect.left() + (px / self._image.width()) * self._img_rect.width()
        sy = self._img_rect.top() + (py / self._image.height()) * self._img_rect.height()
        return QPointF(sx, sy)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        # Проверяем, не захватил ли пользователь существующий угол для перетаскивания
        for idx, (cx, cy) in enumerate(self.corners):
            wp = self._img_to_widget(cx, cy)
            if (wp - pos).manhattanLength() <= 18.0:
                self._drag_idx = idx
                return
        img_pt = self._widget_to_img(pos)
        if img_pt is None:
            return
        if len(self.corners) < 4:
            self.corners.append(img_pt)
            self._rebuild_homography()
            self.corners_changed.emit()
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_idx >= 0:
            img_pt = self._widget_to_img(event.position())
            if img_pt is not None:
                self.corners[self._drag_idx] = img_pt
                self._rebuild_homography()
                self.corners_changed.emit()
                self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_idx = -1

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(BG))

        if self._image is None or self._image.isNull():
            p.setPen(QColor(TEXT_DIM))
            f = QFont(self.font())
            f.setPointSize(10)
            p.setFont(f)
            p.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Нажми «Найти» для автопоиска Android-камеры\nили введи IP:порт (IP Webcam: 8080 / DroidCam: 4747)\nи нажми «Превью»",
            )
            return

        # Вписываем кадр с сохранением пропорций
        iw, ih = self._image.width(), self._image.height()
        ww, wh = self.width(), self.height()
        scale = min(ww / max(1, iw), wh / max(1, ih))
        dw, dh = iw * scale, ih * scale
        self._img_rect = QRectF((ww - dw) * 0.5, (wh - dh) * 0.5, dw, dh)
        p.drawImage(self._img_rect, self._image)

        # Рисуем сетку пола и 5/9 контрольных точек, если гомография готова
        if self._homography is not None:
            grid_col = QColor(SUCCESS)
            grid_col.setAlpha(140)
            p.setPen(QPen(grid_col, 1.2))
            for i in range(1, 4):
                x = self.venue_w * (i / 4.0)
                a = self._homography.floor_to_pixel(x, 0.0)
                b = self._homography.floor_to_pixel(x, self.venue_d)
                if a and b:
                    p.drawLine(self._img_to_widget(*a), self._img_to_widget(*b))
            for j in range(1, 3):
                y = self.venue_d * (j / 3.0)
                a = self._homography.floor_to_pixel(0.0, y)
                b = self._homography.floor_to_pixel(self.venue_w, y)
                if a and b:
                    p.drawLine(self._img_to_widget(*a), self._img_to_widget(*b))

            pts = build_global_control_points(self.venue_w, self.venue_d)[: self.num_points]
            pt_font = QFont(self.font())
            pt_font.setPointSize(8)
            pt_font.setBold(True)
            p.setFont(pt_font)
            warn_fill = QColor(WARN)
            warn_fill.setAlpha(85)
            for pid, _lbl, tx, ty in pts:
                px_pt = self._homography.floor_to_pixel(tx, ty)
                if px_pt is None:
                    continue
                wp = self._img_to_widget(*px_pt)
                p.setPen(QPen(QColor(WARN), 1.5))
                p.setBrush(warn_fill)
                p.drawEllipse(wp, 4.5, 4.5)
                p.drawText(wp + QPointF(6, -4), pid)

        # Контур и 4 угла
        if len(self.corners) >= 2:
            p.setPen(QPen(QColor(SUCCESS), 2.0))
            for i in range(len(self.corners) - 1):
                p.drawLine(self._img_to_widget(*self.corners[i]), self._img_to_widget(*self.corners[i + 1]))
            if len(self.corners) == 4:
                p.drawLine(self._img_to_widget(*self.corners[3]), self._img_to_widget(*self.corners[0]))

        c_font = QFont(self.font())
        c_font.setPointSize(9)
        c_font.setBold(True)
        p.setFont(c_font)
        for idx, (cx, cy) in enumerate(self.corners):
            wp = self._img_to_widget(cx, cy)
            p.setPen(QPen(QColor("#ffffff"), 2.0))
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(wp, 6.5, 6.5)
            p.setPen(QColor("#ffffff"))
            p.drawText(wp + QPointF(9, -6), CORNER_LABELS[idx])

        # Текущее найденное пятно луча
        if self._last_spot is not None:
            wp = self._img_to_widget(self._last_spot.px, self._last_spot.py)
            p.setPen(QPen(QColor(DANGER), 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(wp, 10.0, 10.0)
            p.drawLine(wp - QPointF(14, 0), wp + QPointF(14, 0))
            p.drawLine(wp - QPointF(0, 14), wp + QPointF(0, 14))
            p.drawText(
                wp + QPointF(12, 4),
                f"{self._last_spot_label} ({self._last_spot.floor_x:.1f}, {self._last_spot.floor_y:.1f} м)",
            )

        # Подсказка следующего клика
        if len(self.corners) < 4:
            p.fillRect(QRectF(10, 10, 340, 26), QColor(17, 19, 24, 210))
            p.setPen(QColor(WARN))
            p.setFont(c_font)
            p.drawText(18, 28, f"Кликни на угол танцпола: {CORNER_LABELS[len(self.corners)]} ({len(self.corners)}/4)")


class CameraAutoCalibrationDialog(QDialog):
    """Массовая автоматическая калибровка пушек по одной через камеру Android (5 или 9 точек)."""

    _sig_discovered = Signal(object)
    _sig_frame = Signal(object)
    _sig_preview_err = Signal(str)
    _sig_progress = Signal(str, float)
    _sig_spot = Signal(object, str)
    _sig_finished = Signal(object)

    def __init__(
        self,
        placements: Sequence[FixturePlacement],
        fixtures_map: dict[str, Fixture],
        venue_w: float,
        venue_d: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Автокалибровка пушек через камеру Android (5 / 9 точек)")
        self.setMinimumSize(640, 480)
        fit_window_to_screen(self, 1120, 700)

        self.placements = list(placements)
        self.fixtures_map = fixtures_map
        self.venue_w = venue_w
        self.venue_d = venue_d
        self.results: list[AutoCalFixtureResult] = []
        self.accepted_results: list[AutoCalFixtureResult] = []

        self._preview_stop = threading.Event()
        self._preview_thread: threading.Thread | None = None
        self._cal_stop = threading.Event()
        self._cal_thread: threading.Thread | None = None
        self._discover_stop = threading.Event()
        self._last_qimage: QImage | None = None
        self._img_lock = threading.Lock()
        self._camera_client: PhoneCameraClient | LocalCameraClient | None = None

        self._build_ui()

        self._sig_discovered.connect(self._on_discovered)
        self._sig_frame.connect(self._on_frame)
        self._sig_preview_err.connect(self._on_preview_err)
        self._sig_progress.connect(self._on_progress)
        self._sig_spot.connect(self._on_spot)
        self._sig_finished.connect(self._on_finished)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(8)

        # 1. Верхняя панель подключения камеры (Iriun / scrcpy V4L2 / USB / IP Webcam / DroidCam)
        cam_row = QHBoxLayout()
        cam_row.setSpacing(6)
        cam_row.addWidget(QLabel("Камера:"))
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("v4l2:///dev/video2  |  cam://0  |  http://192.168.43.1:8080/video")
        cam_row.addWidget(self.url_edit, 2)

        self.find_btn = QPushButton("Найти")
        self.find_btn.setIcon(svg_icon("search", "#9acbff", 14))
        set_variant(self.find_btn, "primary")
        self.find_btn.setToolTip("Автопоиск локальных камер (Iriun, scrcpy --v4l2-sink, USB) и Android IP Webcam / DroidCam")
        self.find_btn.clicked.connect(self._start_discovery)
        cam_row.addWidget(self.find_btn)

        self.found_combo = QComboBox()
        self.found_combo.setMinimumWidth(190)
        self.found_combo.setVisible(False)
        self.found_combo.currentIndexChanged.connect(self._on_found_selected)
        cam_row.addWidget(self.found_combo)

        self.preview_btn = QPushButton("Превью")
        self.preview_btn.setIcon(svg_icon("play", TEXT, 13))
        self.preview_btn.clicked.connect(self._toggle_preview)
        cam_row.addWidget(self.preview_btn)

        self.reset_corners_btn = QPushButton("Сбросить углы")
        self.reset_corners_btn.clicked.connect(self._reset_corners)
        cam_row.addWidget(self.reset_corners_btn)
        root.addLayout(cam_row)

        self.cam_status_lbl = QLabel(
            "Подключи ПК к хотспоту Android или общей Wi-Fi сети, запусти IP Webcam (порт 8080) или DroidCam (4747) и нажми «Найти»."
        )
        self.cam_status_lbl.setProperty("dim", True)
        root.addWidget(self.cam_status_lbl)

        # 2. Основная область: слева превью + разметка, справа список пушек и запуск
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(4)

        self.preview = CameraFloorPreviewWidget(self.venue_w, self.venue_d)
        self.preview.corners_changed.connect(self._update_controls_state)
        self.main_splitter.addWidget(self.preview)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(6, 0, 0, 0)
        rv.setSpacing(8)

        # Режим 5 / 9 точек и пауза
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Точек:"))
        self.points_combo = QComboBox()
        self.points_combo.addItem("9 точек (центр + углы + середины)", 9)
        self.points_combo.addItem("5 точек (центр + 4 угла, быстрее)", 5)
        self.points_combo.currentIndexChanged.connect(self._on_points_mode_changed)
        mode_row.addWidget(self.points_combo, 1)

        mode_row.addWidget(QLabel("Пауза:"))
        self.settle_spin = QDoubleSpinBox()
        self.settle_spin.setRange(0.15, 2.0)
        self.settle_spin.setSingleStep(0.05)
        self.settle_spin.setValue(0.35)
        self.settle_spin.setSuffix(" с")
        self.settle_spin.setToolTip("Время ожидания остановки головы перед съёмкой пятна")
        mode_row.addWidget(self.settle_spin)
        rv.addLayout(mode_row)

        # Список пушек с галочками
        fx_hdr = QHBoxLayout()
        fx_hdr.addWidget(QLabel("Пушки для автокалибровки (по одной):"))
        sel_all_btn = QPushButton("Все")
        sel_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        sel_none_btn = QPushButton("Снять")
        sel_none_btn.clicked.connect(lambda: self._set_all_checked(False))
        fx_hdr.addWidget(sel_all_btn)
        fx_hdr.addWidget(sel_none_btn)
        rv.addLayout(fx_hdr)

        self.fx_list = QListWidget()
        self.fx_list.setMaximumHeight(170)
        for pl in self.placements:
            st = pl.floor_cal.status if pl.floor_cal is not None else "НЕТ"
            item = QListWidgetItem(f"{pl.name}  (h={pl.effective_height_m():.2f} м, сейчас: {st})")
            item.setData(Qt.ItemDataRole.UserRole, pl.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.fx_list.addItem(item)
        rv.addWidget(self.fx_list)

        # Кнопки запуска/остановки
        run_row = QHBoxLayout()
        self.start_btn = QPushButton("Запустить автокалибровку")
        self.start_btn.setIcon(svg_icon("play", "#9acbff", 14))
        set_variant(self.start_btn, "primary")
        self.start_btn.setMinimumHeight(38)
        self.start_btn.clicked.connect(self._start_calibration)
        self.stop_btn = QPushButton("Стоп")
        self.stop_btn.setIcon(svg_icon("stop", "#f2949c", 13))
        set_variant(self.stop_btn, "danger")
        self.stop_btn.setMinimumHeight(38)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_calibration)
        run_row.addWidget(self.start_btn, 2)
        run_row.addWidget(self.stop_btn, 1)
        rv.addLayout(run_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        rv.addWidget(self.progress_bar)

        self.progress_lbl = QLabel("Ожидание: подключи камеру и отметь 4 угла танцпола.")
        self.progress_lbl.setWordWrap(True)
        rv.addWidget(self.progress_lbl)

        # Таблица результатов
        self.res_table = QTableWidget(0, 4)
        self.res_table.setHorizontalHeaderLabels(["Пушка", "Точек", "Статус / RMS", "Позиция (X, Y, h)"])
        self.res_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.res_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rv.addWidget(self.res_table, 1)

        self.main_splitter.addWidget(wrap_scroll(right))
        self.main_splitter.setStretchFactor(0, 6)
        self.main_splitter.setStretchFactor(1, 4)
        self.main_splitter.setSizes([640, 460])
        root.addWidget(self.main_splitter, stretch=1)

        # Нижние кнопки диалога
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.apply_btn = QPushButton("✓ Применить ко всем успешным")
        set_variant(self.apply_btn, "primary")
        self.apply_btn.setEnabled(False)
        self.apply_btn.setMinimumHeight(36)
        self.apply_btn.clicked.connect(self._apply_and_accept)
        close_btn = QPushButton("Закрыть")
        close_btn.setMinimumHeight(36)
        close_btn.clicked.connect(self.reject)
        bottom.addWidget(self.apply_btn)
        bottom.addWidget(close_btn)
        root.addLayout(bottom)

        self._update_controls_state()
        apply_pointer_cursors(self)

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.fx_list.count()):
            self.fx_list.item(i).setCheckState(state)

    def _on_points_mode_changed(self) -> None:
        n = int(self.points_combo.currentData() or 9)
        self.preview.set_num_points(n)

    def _reset_corners(self) -> None:
        self.preview.reset_corners()

    def _update_controls_state(self) -> None:
        running = self._cal_thread is not None and self._cal_thread.is_alive()
        has_homography = self.preview.homography() is not None
        has_url = bool(self.url_edit.text().strip())
        self.start_btn.setEnabled((not running) and has_homography and has_url)
        self.stop_btn.setEnabled(running)

    # ---------------------------------------------------------------- Автопоиск камеры
    def _start_discovery(self) -> None:
        self.find_btn.setEnabled(False)
        self.cam_status_lbl.setText("Ищу локальные камеры (Iriun / scrcpy / USB) и сетевые Android-камеры...")
        self._discover_stop.clear()

        def worker() -> None:
            cams = discover_all_cameras(timeout_s=0.32, max_workers=64, stop_event=self._discover_stop)
            self._sig_discovered.emit(cams)

        threading.Thread(target=worker, daemon=True, name="cam-discover").start()

    def _on_discovered(self, cams: list[DiscoveredCamera]) -> None:
        self.find_btn.setEnabled(True)
        if not cams:
            self.cam_status_lbl.setText(
                "Камеры не найдены. Запусти Iriun / scrcpy --v4l2-sink=/dev/videoN или IP Webcam (8080) / DroidCam (4747)."
            )
            return
        self.found_combo.blockSignals(True)
        self.found_combo.clear()
        for cam in cams:
            self.found_combo.addItem(cam.label, cam.stream_url)
        self.found_combo.setVisible(len(cams) >= 1)
        self.found_combo.blockSignals(False)

        best = cams[0]
        self.url_edit.setText(best.stream_url)
        self.cam_status_lbl.setText(f"Найдено камер: {len(cams)}. Выбрана: {best.label}")
        self._update_controls_state()
        apply_pointer_cursors(self)
        if self._preview_thread is None or not self._preview_thread.is_alive():
            self._start_preview()

    def _on_found_selected(self) -> None:
        url = self.found_combo.currentData()
        if url:
            self.url_edit.setText(str(url))
            self._update_controls_state()
            if self._preview_thread is not None and self._preview_thread.is_alive():
                self._stop_preview()
                self._start_preview()
        apply_pointer_cursors(self)

    # ---------------------------------------------------------------- Живое превью
    def _toggle_preview(self) -> None:
        if self._preview_thread is not None and self._preview_thread.is_alive():
            self._stop_preview()
        else:
            self._start_preview()

    def _start_preview(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "Камера", "Введи URL камеры или нажми «Найти».")
            return
        try:
            self._camera_client = open_camera_client(url)
        except ValueError as exc:
            QMessageBox.warning(self, "Камера", str(exc))
            return
        self._preview_stop.clear()
        self.preview_btn.setText("Стоп превью")
        self.preview_btn.setIcon(svg_icon("stop", "#f2949c", 13))
        self.cam_status_lbl.setText(f"Подключение к {self._camera_client.stream_url} ...")
        client = self._camera_client

        def loop() -> None:
            try:
                while not self._preview_stop.is_set():
                    try:
                        jpeg = client.grab_jpeg(timeout_s=3.5)
                        img = QImage.fromData(jpeg)
                        if not img.isNull():
                            with self._img_lock:
                                self._last_qimage = img
                            self._sig_frame.emit(img)
                    except Exception as exc:
                        self._sig_preview_err.emit(str(exc))
                        if self._preview_stop.wait(1.2):
                            break
                        continue
                    if self._preview_stop.wait(0.18):
                        break
            finally:
                client.close()

        self._preview_thread = threading.Thread(target=loop, daemon=True, name="cam-preview")
        self._preview_thread.start()
        self._update_controls_state()
        apply_pointer_cursors(self)

    def _stop_preview(self) -> None:
        self._preview_stop.set()
        self.preview_btn.setText("Превью")
        self.preview_btn.setIcon(svg_icon("play", TEXT, 13))

    def _on_frame(self, img: QImage) -> None:
        self.preview.set_frame(img)
        if len(self.preview.corners) == 4:
            self.cam_status_lbl.setText(
                f"Камера подключена ({img.width()}×{img.height()}). Гомография готова — можно запускать автокалибровку."
            )
        else:
            self.cam_status_lbl.setText(
                f"Камера подключена ({img.width()}×{img.height()}). Отметь 4 угла танцпола кликом по кадру ({len(self.preview.corners)}/4)."
            )
        self._update_controls_state()
        apply_pointer_cursors(self)

    def _on_preview_err(self, err: str) -> None:
        self.cam_status_lbl.setText(f"Ошибка потока камеры: {err}")

    # ---------------------------------------------------------------- Массовая автокалибровка
    def _selected_placements(self) -> list[FixturePlacement]:
        sel_ids = {
            self.fx_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.fx_list.count())
            if self.fx_list.item(i).checkState() == Qt.CheckState.Checked
        }
        return [pl for pl in self.placements if pl.id in sel_ids]

    def _start_calibration(self) -> None:
        hom = self.preview.homography()
        if hom is None:
            QMessageBox.warning(self, "Разметка пола", "Сначала отметь все 4 угла танцпола на кадре с камеры.")
            return
        targets = self._selected_placements()
        if not targets:
            QMessageBox.warning(self, "Пушки", "Выбери хотя бы одну пушку галочкой.")
            return
        url = self.url_edit.text().strip()
        # Останавливаем превью и ждём освобождения локальной камеры перед автокалибровкой
        self._stop_preview()
        if self._preview_thread is not None and self._preview_thread.is_alive():
            self._preview_thread.join(timeout=1.5)
        client = open_camera_client(url)
        num_pts = int(self.points_combo.currentData() or 9)
        settle_s = float(self.settle_spin.value())

        self._cal_stop.clear()
        self.results = []
        self.res_table.setRowCount(0)
        self.apply_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self._update_controls_state()
        apply_pointer_cursors(self)

        def capture_gray() -> tuple[int, int, bytes, float, float]:
            jpeg = client.grab_jpeg(timeout_s=4.0)
            img = QImage.fromData(jpeg)
            if img.isNull():
                raise RuntimeError("Получен повреждённый JPEG-кадр с камеры.")
            self._sig_frame.emit(img)
            return qimage_to_gray_scaled(img, max_w=320)

        def worker() -> None:
            try:
                res = run_batch_auto_calibration(
                    placements=targets,
                    fixtures_map=self.fixtures_map,
                    venue_w=self.venue_w,
                    venue_d=self.venue_d,
                    homography=hom,
                    capture_gray_fn=capture_gray,
                    num_points=num_pts,
                    settle_s=settle_s,
                    stop_event=self._cal_stop,
                    on_progress=lambda m, f: self._sig_progress.emit(m, f),
                    on_spot=lambda det, lbl: self._sig_spot.emit(det, lbl),
                )
            finally:
                client.close()
            self._sig_finished.emit(res)

        self._cal_thread = threading.Thread(target=worker, daemon=True, name="cam-autocal")
        self._cal_thread.start()
        self._update_controls_state()
        apply_pointer_cursors(self)

    def _stop_calibration(self) -> None:
        self._cal_stop.set()
        self.progress_lbl.setText("Остановка автокалибровки...")

    def _on_progress(self, msg: str, frac: float) -> None:
        self.progress_lbl.setText(msg)
        self.progress_bar.setValue(int(round(frac * 100)))

    def _on_spot(self, det: SpotDetection | None, label: str) -> None:
        self.preview.set_spot(det, label)

    def _on_finished(self, results: list[AutoCalFixtureResult]) -> None:
        self.results = results
        self.res_table.setRowCount(len(results))
        ok_cnt = 0
        for row, r in enumerate(results):
            self.res_table.setItem(row, 0, QTableWidgetItem(r.fixture_name))
            self.res_table.setItem(row, 1, QTableWidgetItem(str(r.points_captured)))
            if r.model is not None:
                ok_cnt += 1
                self.res_table.setItem(row, 2, QTableWidgetItem(f"{r.model.status} ({r.model.rms_cm:.1f} см)"))
                self.res_table.setItem(
                    row,
                    3,
                    QTableWidgetItem(f"({r.model.gun_x:.1f}, {r.model.gun_y:.1f}, h={r.model.gun_h:.2f})"),
                )
            else:
                self.res_table.setItem(row, 2, QTableWidgetItem("ОШИБКА"))
                self.res_table.setItem(row, 3, QTableWidgetItem(r.error))

        self.progress_bar.setValue(100)
        self.progress_lbl.setText(f"Готово: откалибровано {ok_cnt} из {len(results)} пушек.")
        self.apply_btn.setEnabled(ok_cnt > 0)
        self._update_controls_state()
        apply_pointer_cursors(self)

    def _apply_and_accept(self) -> None:
        self.accepted_results = [r for r in self.results if r.model is not None]
        self.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "main_splitter"):
            want = Qt.Orientation.Vertical if self.width() < 840 else Qt.Orientation.Horizontal
            if self.main_splitter.orientation() != want:
                self.main_splitter.setOrientation(want)

    def closeEvent(self, event) -> None:
        self._preview_stop.set()
        self._cal_stop.set()
        self._discover_stop.set()
        super().closeEvent(event)
