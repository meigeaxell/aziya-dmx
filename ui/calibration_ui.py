from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from models.fixture import U16_MAX, Fixture
from models.venue import FixturePlacement

CORNER_META: tuple[tuple[str, str, float, float], ...] = (
    ("p00", "P00 — Верх-Лево (0, 0)", 0.0, 0.0),
    ("p10", "P10 — Верх-Право (1, 0)", 1.0, 0.0),
    ("p01", "P01 — Низ-Лево (0, 1)", 0.0, 1.0),
    ("p11", "P11 — Низ-Право (1, 1)", 1.0, 1.0),
)


class CalibrationDialog(QDialog):
    def __init__(
        self,
        placement: FixturePlacement,
        fixture: Fixture,
        on_corner_preview: Callable[[float, float], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.placement = placement
        self.fixture = fixture
        self._on_corner_preview = on_corner_preview
        self._syncing = False

        self.setWindowTitle(f"Калибровка 4 углов — {placement.name}")
        self.resize(460, 280)

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Выбери опорный угол зала, наведи луч пушки и нажми «Запомнить угол»:"))

        form = QFormLayout()
        self.corner_combo = QComboBox()
        for _, title, _, _ in CORNER_META:
            self.corner_combo.addItem(title)
        self.corner_combo.currentIndexChanged.connect(self._load_selected_corner)
        form.addRow("Опорный угол:", self.corner_combo)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["homography", "bilinear"])
        self.mode_combo.setCurrentText(self.placement.calibration.mode)
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        form.addRow("Математика:", self.mode_combo)

        self.pan_slider, self.pan_spin, pan_row = self._make_axis_controls()
        self.tilt_slider, self.tilt_spin, tilt_row = self._make_axis_controls()
        form.addRow("Pan (16-bit):", pan_row)
        form.addRow("Tilt (16-bit):", tilt_row)
        root.addLayout(form)

        btn_row = QHBoxLayout()
        save_corner_btn = QPushButton("Запомнить этот угол")
        save_corner_btn.clicked.connect(self._store_current_corner)
        close_btn = QPushButton("Готово")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(save_corner_btn)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

        self._load_selected_corner(0)

    def _make_axis_controls(self) -> tuple[QSlider, QSpinBox, QHBoxLayout]:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, U16_MAX)
        spin = QSpinBox()
        spin.setRange(0, U16_MAX)
        spin.setSingleStep(64)

        slider.valueChanged.connect(self._on_slider_moved)
        spin.valueChanged.connect(self._on_spin_moved)

        row = QHBoxLayout()
        row.addWidget(slider, stretch=1)
        row.addWidget(spin)
        return slider, spin, row

    def _load_selected_corner(self, idx: int) -> None:
        key, _, u, v = CORNER_META[idx]
        pan, tilt = getattr(self.placement.calibration, key)
        self._syncing = True
        self.pan_slider.setValue(pan)
        self.pan_spin.setValue(pan)
        self.tilt_slider.setValue(tilt)
        self.tilt_spin.setValue(tilt)
        self._syncing = False
        self.fixture.set_aim_u16(pan, tilt)
        self._on_corner_preview(u, v)

    def _on_slider_moved(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_spin.setValue(self.pan_slider.value())
        self.tilt_spin.setValue(self.tilt_slider.value())
        self._syncing = False
        self.fixture.set_aim_u16(self.pan_slider.value(), self.tilt_slider.value())

    def _on_spin_moved(self) -> None:
        if self._syncing:
            return
        self._syncing = True
        self.pan_slider.setValue(self.pan_spin.value())
        self.tilt_slider.setValue(self.tilt_spin.value())
        self._syncing = False
        self.fixture.set_aim_u16(self.pan_spin.value(), self.tilt_spin.value())

    def _store_current_corner(self) -> None:
        key, _, _, _ = CORNER_META[self.corner_combo.currentIndex()]
        setattr(self.placement.calibration, key, (self.pan_spin.value(), self.tilt_spin.value()))

    def _on_mode_changed(self, mode: str) -> None:
        self.placement.calibration.mode = mode
