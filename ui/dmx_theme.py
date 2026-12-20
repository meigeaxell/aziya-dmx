"""
dmx_theme.py — спокойная студийная тёмная тема и виджеты для DMX-пульта (PySide6).

Использование:
    from ui.dmx_theme import apply_theme, ToggleSwitch, ColorChip, LabeledSlider, card, set_variant
"""
from __future__ import annotations

import sys
from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

# ---------------------------------------------------------------- студийная палитра (без кислотности)
BG       = "#111318"
PANEL    = "#161920"
CARD     = "#1b1f28"
CARD_HI  = "#232834"
BORDER   = "#2a303e"
TEXT     = "#dcdfe8"
TEXT_DIM = "#868fa2"
ACCENT   = "#479ffa"
ACCENT_2 = "#7b66ee"
SUCCESS  = "#2fb675"
DANGER   = "#e2525e"
WARN     = "#e59a38"

QSS = f"""
* {{
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 12.5px;
    color: {TEXT};
}}
QMainWindow, QWidget#root, QDialog {{
    background: {BG};
}}
QSplitter::handle {{
    background: {BORDER};
}}
QSplitter::handle:horizontal {{
    width: 3px;
}}
QSplitter::handle:vertical {{
    height: 3px;
}}
QSplitter::handle:hover {{
    background: {ACCENT};
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QLabel {{
    background: transparent;
}}
QLabel[dim="true"] {{
    color: {TEXT_DIM};
}}

/* ---------- тулбары ---------- */
QToolBar {{
    background: {PANEL};
    border: none;
    border-bottom: 1px solid {BORDER};
    spacing: 8px;
    padding: 5px 10px;
}}
QToolBar::separator {{
    background: {BORDER};
    width: 1px;
    margin: 4px 6px;
}}

/* ---------- вкладки ---------- */
QTabWidget::pane {{
    border: none;
    background: transparent;
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {TEXT_DIM};
    padding: 7px 16px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {TEXT};
}}
QTabBar::tab:selected {{
    color: {TEXT};
    border-bottom: 2px solid {ACCENT};
}}

/* ---------- карточки и группы ---------- */
QFrame#card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QLabel#cardTitle {{
    color: {TEXT_DIM};
    font-size: 11.5px;
    font-weight: 600;
}}
QGroupBox {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 10px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: {TEXT_DIM};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: {TEXT_DIM};
}}

/* ---------- кнопки (без дёрганья геометрии при клике) ---------- */
QPushButton {{
    background: {CARD_HI};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 500;
    color: {TEXT};
}}
QPushButton:hover {{
    background: #2a3040;
    border-color: #384157;
}}
QPushButton:pressed {{
    background: #181c25;
}}
QPushButton:disabled {{
    color: #525a6b;
    background: {PANEL};
    border-color: #202531;
}}
QPushButton:checked {{
    background: rgba(71, 159, 250, 0.20);
    border-color: {ACCENT};
    color: #f0f6ff;
    font-weight: 600;
}}

/* Семантические варианты — приглушённые студийные акценты */
QPushButton[variant="primary"] {{
    background: rgba(71, 159, 250, 0.18);
    border-color: rgba(71, 159, 250, 0.55);
    color: #9acbff;
}}
QPushButton[variant="primary"]:hover {{
    background: rgba(71, 159, 250, 0.28);
    border-color: {ACCENT};
}}
QPushButton[variant="primary"]:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: #081320;
}}

QPushButton[variant="success"] {{
    background: {CARD_HI};
    border-color: {BORDER};
    color: {TEXT_DIM};
}}
QPushButton[variant="success"]:hover {{
    background: #27303f;
    color: {TEXT};
}}
QPushButton[variant="success"]:checked {{
    background: rgba(47, 182, 117, 0.18);
    border-color: {SUCCESS};
    color: #7ce8b4;
}}

QPushButton[variant="action"] {{
    background: rgba(47, 182, 117, 0.18);
    border-color: rgba(47, 182, 117, 0.60);
    color: #82e9b8;
}}
QPushButton[variant="action"]:hover {{
    background: rgba(47, 182, 117, 0.30);
    border-color: {SUCCESS};
}}

QPushButton[variant="warn"] {{
    background: {CARD_HI};
    border-color: {BORDER};
    color: #d7b78a;
}}
QPushButton[variant="warn"]:hover {{
    background: #2c2a27;
    border-color: rgba(229, 154, 56, 0.55);
}}
QPushButton[variant="warn"]:checked {{
    background: rgba(229, 154, 56, 0.24);
    border-color: {WARN};
    color: #ffd089;
}}

QPushButton[variant="danger"] {{
    background: rgba(226, 82, 94, 0.10);
    border-color: rgba(226, 82, 94, 0.42);
    color: #ee8c95;
}}
QPushButton[variant="danger"]:hover {{
    background: rgba(226, 82, 94, 0.22);
    border-color: {DANGER};
    color: #ffd6da;
}}
QPushButton[variant="danger"]:checked {{
    background: {DANGER};
    border-color: {DANGER};
    color: #ffffff;
}}

QPushButton[variant="laser"] {{
    background: {CARD_HI};
    border-color: {BORDER};
    color: #8bc4f9;
}}
QPushButton[variant="laser"]:hover {{
    background: #242d3e;
    border-color: rgba(71, 159, 250, 0.55);
}}
QPushButton[variant="laser"]:checked {{
    background: rgba(71, 159, 250, 0.24);
    border-color: {ACCENT};
    color: #dff0ff;
}}

QPushButton[variant="ghost"] {{
    background: transparent;
    border-color: transparent;
    color: {TEXT_DIM};
}}
QPushButton[variant="ghost"]:hover {{
    background: {CARD_HI};
    color: {TEXT};
}}
QPushButton[variant="ghost"]:checked {{
    background: {CARD_HI};
    border-color: {BORDER};
    color: {TEXT};
}}

QPushButton[variant="icon"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 2px 0px;
    font-size: 14px;
    font-weight: 600;
    color: {TEXT_DIM};
}}
QPushButton[variant="icon"]:hover {{
    background: {CARD_HI};
    color: {TEXT};
}}

/* Сегментированный переключатель (3D Зал / 2D План, фильтры профилей) */
QPushButton[variant="segment"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 12px;
    color: {TEXT_DIM};
}}
QPushButton[variant="segment"]:hover {{
    color: {TEXT};
    background: {CARD_HI};
}}
QPushButton[variant="segment"]:checked {{
    background: rgba(71, 159, 250, 0.20);
    border-color: {ACCENT};
    color: #eef6ff;
}}

/* Pad-плитки сцен */
QPushButton#pad {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-left: 3px solid #333b4d;
    border-radius: 8px;
    padding: 10px 10px;
    font-weight: 500;
    text-align: left;
    color: {TEXT};
}}
QPushButton#pad[hasHotkey="true"] {{
    border-left: 3px solid rgba(71, 159, 250, 0.65);
}}
QPushButton#pad:hover {{
    background: {CARD_HI};
    border-color: #394359;
    border-left: 3px solid {ACCENT};
}}
QPushButton#pad:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(71, 159, 250, 0.24),
        stop:1 rgba(123, 102, 238, 0.12));
    border: 1px solid {ACCENT};
    border-left: 3px solid {ACCENT};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton#pad:pressed {{
    background: #141821;
}}

/* ---------- чекбоксы ---------- */
QCheckBox {{
    spacing: 7px;
    color: {TEXT};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #384156;
    background: {PANEL};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

/* ---------- ползунки ---------- */
QSlider::groove:horizontal {{
    height: 5px;
    background: #232836;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::add-page:horizontal {{
    background: #232836;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: #e9effa;
    width: 13px;
    height: 13px;
    margin: -5px 0;
    border-radius: 7px;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: #ffffff;
    border-color: #7cc0ff;
}}
QSlider::groove:vertical {{
    width: 5px;
    background: #232836;
    border-radius: 2px;
}}
QSlider::sub-page:vertical {{
    background: #232836;
    border-radius: 2px;
}}
QSlider::add-page:vertical {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:vertical {{
    background: #e9effa;
    width: 13px;
    height: 13px;
    margin: 0 -5px;
    border-radius: 7px;
    border: 2px solid {ACCENT};
}}

/* ---------- поля ввода ---------- */
QSpinBox, QDoubleSpinBox, QLineEdit, QComboBox {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 4px 8px;
    selection-background-color: {ACCENT};
    selection-color: #081320;
}}
QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover, QComboBox:hover {{
    border-color: #3a4358;
}}
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QComboBox:focus {{
    border-color: {ACCENT};
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0;
    border: none;
}}
QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    selection-background-color: rgba(71, 159, 250, 0.25);
    selection-color: #ffffff;
    outline: none;
    padding: 4px;
}}

/* ---------- списки / лог ---------- */
QListWidget, QPlainTextEdit, QTextEdit {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 5px 8px;
    border-radius: 5px;
}}
QListWidget::item:hover {{
    background: {CARD_HI};
}}
QListWidget::item:selected {{
    background: rgba(71, 159, 250, 0.22);
    color: #ffffff;
}}

/* ---------- скроллбары ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2b3244;
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #3b455e;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #2b3244;
    border-radius: 4px;
    min-width: 28px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

QToolTip {{
    background: {CARD_HI};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 4px 8px;
    border-radius: 6px;
}}
QStatusBar {{
    background: {PANEL};
    color: {TEXT_DIM};
    border-top: 1px solid {BORDER};
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)


def set_variant(btn: QPushButton, variant: str) -> None:
    btn.setProperty("variant", variant)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def card(title: str = "") -> tuple[QFrame, QVBoxLayout]:
    """Возвращает (frame, layout) — спокойную карточку-секцию без кричащего КАПСА."""
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setObjectName("cardTitle")
        lay.addWidget(t)
    return f, lay


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


# ---------------------------------------------------------------- тумблер
class ToggleSwitch(QPushButton):
    """Мягкий студийный переключатель с плавной анимацией 140 мс (наследует QPushButton)."""

    def __init__(self, text: str = "", on_color: str = ACCENT, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._on_color = QColor(on_color)
        self._offset = 0.0
        self._hover = False
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def setOnColor(self, color: str) -> None:
        self._on_color = QColor(color)
        self.update()

    def sizeHint(self) -> QSize:
        w = 42
        if self.text():
            w += 10 + self.fontMetrics().horizontalAdvance(self.text())
        return QSize(w, 24)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, v: float) -> None:
        self._offset = v
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool) -> None:
        super().setChecked(on)
        self._anim.stop()
        self._offset = 1.0 if on else 0.0
        self.update()

    def enterEvent(self, e) -> None:  # type: ignore[override]
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:  # type: ignore[override]
        self._hover = False
        self.update()

    def paintEvent(self, e) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = 20.0
        y = (self.height() - h) / 2.0
        track = QRectF(1.0, y, 38.0, h)
        col = _mix(QColor("#282e3d"), self._on_color, self._offset)
        if self._hover:
            col = col.lighter(110)
        if not self.isEnabled():
            col = col.darker(170)
        p.setPen(Qt.PenStyle.NoPen)
        if self._offset > 0.02:
            glow = QColor(self._on_color)
            glow.setAlpha(int(45 * self._offset))
            p.setBrush(glow)
            p.drawRoundedRect(track.adjusted(-2, -2, 2, 2), h / 2 + 2, h / 2 + 2)
        p.setBrush(col)
        p.drawRoundedRect(track, h / 2, h / 2)
        d = h - 6.0
        x = track.left() + 3.0 + (track.width() - d - 6.0) * self._offset
        p.setBrush(QColor("#f4f7fc") if self.isEnabled() else QColor("#7c8496"))
        p.drawEllipse(QRectF(x, y + 3.0, d, d))
        if self.text():
            p.setPen(QColor(TEXT if self.isEnabled() else TEXT_DIM))
            p.drawText(
                QRectF(48.0, 0.0, self.width() - 48.0, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )


# ---------------------------------------------------------------- спокойные цветные чипы
class ColorChip(QPushButton):
    """
    Матовая кнопка выбора цвета колеса пушки (наследует QPushButton для совместимости с Ctrl+клик хоткеями).
    В неактивном виде — тёмно-графитовая с аккуратным цветовым индикатором слева (не рябит в глазах),
    в активном — мягко подсвечивается выбранным оттенком.
    """

    def __init__(
        self,
        text: str,
        color: str,
        checkable: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._c = QColor(color)
        self._hover = False
        self.setMinimumHeight(32)

    def sizeHint(self) -> QSize:
        return QSize(82, 32)

    def enterEvent(self, e) -> None:  # type: ignore[override]
        self._hover = True
        self.update()

    def leaveEvent(self, e) -> None:  # type: ignore[override]
        self._hover = False
        self.update()

    def paintEvent(self, e) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2.0, 2.0, -2.0, -2.0)
        active = self.isChecked()

        if active:
            glow = QColor(self._c)
            glow.setAlpha(52)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8.5, 8.5)

        bg_base = QColor("#252b38" if self._hover else "#1e232e")
        if active:
            top = _mix(bg_base, self._c, 0.42)
            bot = _mix(QColor("#171b24"), self._c, 0.30)
            grad = QLinearGradient(r.topLeft(), r.bottomLeft())
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bot)
            p.setBrush(grad)
            border_col = _mix(self._c, QColor("#ffffff"), 0.25)
            p.setPen(QPen(border_col, 1.5))
        else:
            p.setBrush(bg_base)
            border_col = _mix(QColor(BORDER), self._c, 0.35 if self._hover else 0.14)
            p.setPen(QPen(border_col, 1.0))

        p.drawRoundedRect(r, 7.0, 7.0)

        # Цветовая точка-индикатор слева
        dot_r = 4.0
        dot_center = QPointF(r.left() + 9.5, r.center().y())
        p.setPen(QPen(QColor(255, 255, 255, 90 if active else 45), 0.8))
        p.setBrush(self._c)
        p.drawEllipse(dot_center, dot_r, dot_r)

        # Текст без кислотного контраста и без обрезки длинных названий (Magenta)
        p.setPen(QColor("#ffffff" if active else (TEXT if self._hover else "#c3cad9")))
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.DemiBold if active else QFont.Weight.Medium)
        p.setFont(f)
        text_rect = QRectF(r.left() + 17.5, r.top(), r.width() - 20.0, r.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

        if self.isDown():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawRoundedRect(r, 7.0, 7.0)


# ---------------------------------------------------------------- слайдер с подписью
class LabeledSlider(QWidget):
    """Слайдер + живое значение справа. .slider — обычный QSlider, .valueChanged проброшен."""

    def __init__(
        self,
        lo: int = 0,
        hi: int = 100,
        value: int = 0,
        suffix: str = "%",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.suffix = suffix
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setValue(value)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl = QLabel()
        self.lbl.setMinimumWidth(42)
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl.setProperty("dim", True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.lbl)
        self.valueChanged = self.slider.valueChanged
        self.slider.valueChanged.connect(self._upd)
        self._upd(value)

    def _upd(self, v: int) -> None:
        self.lbl.setText(f"{v}{self.suffix}")

    def value(self) -> int:
        return self.slider.value()

    def setValue(self, v: int) -> None:
        self.slider.setValue(v)


def wrap_scroll(widget: QWidget) -> QScrollArea:
    """Оборачивает панель в прозрачный вертикальный QScrollArea для адаптации под любую высоту окна."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


def fit_window_to_screen(
    win: QWidget,
    pref_w: int,
    pref_h: int,
    max_w_frac: float = 0.94,
    max_h_frac: float = 0.92,
) -> None:
    """Задаёт стартовый размер окна с учётом доступной геометрии экрана (не вылезает за панель задач)."""
    screen = QGuiApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        w = min(pref_w, max(640, int(avail.width() * max_w_frac)))
        h = min(pref_h, max(480, int(avail.height() * max_h_frac)))
        win.resize(w, h)
    else:
        win.resize(pref_w, pref_h)


# ---------------------------------------------------------------- демо
def run_theme_demo() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)  # type: ignore[arg-type]
    root = QWidget()
    root.setObjectName("root")
    root.setWindowTitle("Aziya DMX — Studio UI Preview")
    root.resize(920, 560)
    main = QHBoxLayout(root)
    main.setContentsMargins(16, 16, 16, 16)
    main.setSpacing(14)

    c, cl = card("Сцены зала")
    grid = QGridLayout()
    grid.setSpacing(8)
    names = [
        "wals + 1 + wals2",
        "hayal + 2",
        "Сцена 1 + 3",
        "Сцена 2 + 4",
        "Вальс 3D",
        "Концерт 3D",
        "disko1",
        "disko2",
    ]
    for i, n in enumerate(names):
        b = QPushButton(f"[{i + 1}]  {n}")
        b.setObjectName("pad")
        b.setProperty("hasHotkey", True)
        b.setCheckable(True)
        b.setAutoExclusive(True)
        if i == 4:
            b.setChecked(True)
        grid.addWidget(b, i // 2, i % 2)
    cl.addLayout(grid)
    cl.addStretch(1)
    row = QHBoxLayout()
    for t, v in (("+ Снимок", None), ("▶ Пуск", "action"), ("Удалить", "danger")):
        b = QPushButton(t)
        if v:
            set_variant(b, v)
        row.addWidget(b)
    cl.addLayout(row)
    main.addWidget(c, 3)

    right = QVBoxLayout()
    right.setSpacing(10)

    top = QHBoxLayout()
    for t, v, chk in (("INIT", "primary", False), ("⚡ FLASH", "warn", True), ("BLACKOUT", "danger", False)):
        b = QPushButton(t)
        b.setCheckable(True)
        b.setChecked(chk)
        set_variant(b, v)
        top.addWidget(b)
    right.addLayout(top)

    c, cl = card("Диммер")
    cl.addWidget(LabeledSlider(0, 100, 85))
    r = QHBoxLayout()
    for t in ("0%", "50%", "100%"):
        r.addWidget(QPushButton(t))
    cl.addLayout(r)
    right.addWidget(c)

    c, cl = card("Затвор и эффекты")
    sw = ToggleSwitch("Затвор открыт", SUCCESS)
    sw.setChecked(True)
    cl.addWidget(sw)
    cl.addWidget(ToggleSwitch("Призма с вращением"))
    cl.addWidget(LabeledSlider(0, 100, 0))
    right.addWidget(c)

    c, cl = card("Цветовое колесо")
    g = QGridLayout()
    g.setSpacing(6)
    cols = [
        ("White", "#f4f6fb"),
        ("Red", "#ff5a52"),
        ("Orange", "#ff9f43"),
        ("Yellow", "#ffd43b"),
        ("Green", "#3cd07d"),
        ("Blue", "#3b9eff"),
        ("Magenta", "#f0569c"),
        ("Cyan", "#63d8ff"),
    ]
    for i, (n, hexc) in enumerate(cols):
        ch = ColorChip(n, hexc, checkable=(i > 0))
        if i == 5:
            ch.setChecked(True)
        g.addWidget(ch, i // 4, i % 4)
    cl.addLayout(g)
    right.addWidget(c)
    right.addStretch(1)
    main.addLayout(right, 2)

    root.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_theme_demo())
