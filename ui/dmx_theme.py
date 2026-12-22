"""
dmx_theme.py — спокойная студийная тёмная тема и виджеты для DMX-пульта (PySide6).

Использование:
    from ui.dmx_theme import apply_theme, ToggleSwitch, ColorChip, LabeledSlider, card, set_variant
"""
from __future__ import annotations

import sys
from PySide6.QtCore import Property, QByteArray, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

# ---------------------------------------------------------------- студийная палитра (без кислотности)
BG           = "#111318"
PANEL        = "#161920"
CARD         = "#1b1f28"
CARD_HI      = "#232834"
BORDER       = "#313849"
TEXT         = "#dcdfe8"
TEXT_DIM     = "#8d96aa"
ACCENT       = "#479ffa"
ACCENT_2     = "#7b66ee"
SUCCESS      = "#2fb675"
DANGER       = "#e2525e"
DANGER_SOLID = "#c93b47"  # WCAG AA (>=5.1:1) для белого текста на активной danger-кнопке
WARN         = "#e59a38"

UI_FONT_FAMILY   = '"Inter", "Noto Sans", "Segoe UI", sans-serif'
MONO_FONT_FAMILY = '"Cascadia Mono", "Consolas", "Fira Code", monospace'

_ICON_CACHE: dict[tuple[str, str, int], QIcon] = {}

# Lucide-style stroke paths (24x24 viewBox)
_SVG_ICONS: dict[str, str] = {
    "camera": (
        '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/>'
        '<circle cx="12" cy="13" r="3"/>'
    ),
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "play": '<polygon points="6 4 20 12 6 20 6 4"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    "refresh": (
        '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
        '<path d="M21 3v5h-5"/>'
        '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/>'
        '<path d="M8 16H3v5"/>'
    ),
    "edit": '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "panel": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M15 3v18"/>',
    "audio": (
        '<path d="M2 10v3"/><path d="M6 6v11"/><path d="M10 3v18"/>'
        '<path d="M14 8v7"/><path d="M18 5v13"/><path d="M22 10v3"/>'
    ),
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="M12 3v3"/><path d="M12 18v3"/><path d="M3 12h3"/><path d="M18 12h3"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "arrow-up": '<path d="m18 15-6-6-6 6"/>',
    "arrow-down": '<path d="m6 9 6 6 6-6"/>',
    "sliders": (
        '<line x1="4" x2="4" y1="21" y2="14"/><line x1="4" x2="4" y1="10" y2="3"/>'
        '<line x1="12" x2="12" y1="21" y2="12"/><line x1="12" x2="12" y1="8" y2="3"/>'
        '<line x1="20" x2="20" y1="21" y2="16"/><line x1="20" x2="20" y1="12" y2="3"/>'
        '<line x1="2" x2="6" y1="14" y2="14"/><line x1="10" x2="14" y1="8" y2="8"/>'
        '<line x1="18" x2="22" y1="16" y2="16"/>'
    ),
    "bolt": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
}


def svg_icon(name: str, color: str = TEXT, size: int = 15) -> QIcon:
    """Рендерит встроенную векторную SVG-иконку (без внешних файлов и эмодзи)."""
    key = (name, color, size)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached
    body = _SVG_ICONS.get(name)
    if not body:
        return QIcon()
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(float(dpr))
    painter = QPainter(pm)
    renderer.render(painter, QRectF(0.0, 0.0, float(size), float(size)))
    painter.end()
    ico = QIcon(pm)
    _ICON_CACHE[key] = ico
    return ico


def mono_font(point_size: int = 10, bold: bool = False) -> QFont:
    f = QFont("Cascadia Mono")
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setPointSize(point_size)
    f.setBold(bold)
    return f


QSS = f"""
* {{
    font-family: {UI_FONT_FAMILY};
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
*[mono="true"] {{
    font-family: {MONO_FONT_FAMILY};
}}
QLabel#cardHint {{
    color: {TEXT_DIM};
    font-size: 11px;
    font-weight: 400;
}}
QLabel#statusPill {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 2px 8px;
    font-family: {MONO_FONT_FAMILY};
    font-size: 11px;
    color: {TEXT};
}}
QLabel#statusPill[tone="accent"] {{
    background: rgba(71, 159, 250, 0.14);
    border-color: rgba(71, 159, 250, 0.45);
    color: #a8d4ff;
}}
QLabel#statusPill[tone="success"] {{
    background: rgba(47, 182, 117, 0.14);
    border-color: rgba(47, 182, 117, 0.45);
    color: #82e9b8;
}}
QLabel#statusPill[tone="warn"] {{
    background: rgba(229, 154, 56, 0.16);
    border-color: rgba(229, 154, 56, 0.50);
    color: #ffd089;
}}
QPushButton#targetPill {{
    background: rgba(71, 159, 250, 0.12);
    border: 1px solid rgba(71, 159, 250, 0.38);
    border-radius: 6px;
    padding: 4px 10px;
    font-family: {MONO_FONT_FAMILY};
    font-size: 11.5px;
    font-weight: 600;
    color: #a8d4ff;
}}
QPushButton#targetPill:hover {{
    background: rgba(71, 159, 250, 0.22);
    border-color: {ACCENT};
}}
QPushButton#targetPill[scoped="true"] {{
    background: rgba(229, 154, 56, 0.18);
    border-color: rgba(229, 154, 56, 0.55);
    color: #ffd089;
}}

/* ---------- тулбары ---------- */
QToolBar {{
    background: {PANEL};
    border: none;
    border-bottom: 1px solid {BORDER};
    spacing: 8px;
    padding: 6px 12px;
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
    padding: 8px 18px;
    margin-right: 4px;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {TEXT};
    background: rgba(255, 255, 255, 0.03);
}}
QTabBar::tab:selected {{
    color: {TEXT};
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::tab:focus {{
    border: 1px solid {ACCENT};
    border-bottom: 2px solid {ACCENT};
}}

/* ---------- карточки и группы ---------- */
QFrame#card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QLabel#cardTitle {{
    color: {TEXT};
    font-size: 12px;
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
    background: #2b3142;
    border-color: #414b63;
}}
QPushButton:focus {{
    border: 2px solid {ACCENT};
    padding: 5px 11px;
}}
QPushButton:pressed {{
    background: #181c25;
}}
QPushButton:disabled {{
    color: #6c758a;
    background: {PANEL};
    border-color: #242a38;
}}
QPushButton:checked {{
    background: rgba(71, 159, 250, 0.22);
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
    background: rgba(47, 182, 117, 0.20);
    border-color: {SUCCESS};
    color: #82e9b8;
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
    color: #e0bf8e;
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
    background: rgba(226, 82, 94, 0.12);
    border-color: rgba(226, 82, 94, 0.45);
    color: #f2949c;
}}
QPushButton[variant="danger"]:hover {{
    background: rgba(226, 82, 94, 0.24);
    border-color: {DANGER};
    color: #ffd6da;
}}
QPushButton[variant="danger"]:checked {{
    background: {DANGER_SOLID};
    border-color: #f06a76;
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
    background: rgba(71, 159, 250, 0.16);
    border-color: rgba(71, 159, 250, 0.45);
    color: #e8f3ff;
}}

QPushButton[variant="icon"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px;
    font-size: 14px;
    font-weight: 600;
    color: {TEXT_DIM};
}}
QPushButton[variant="icon"]:hover {{
    background: {CARD_HI};
    border-color: #414b63;
    color: {TEXT};
}}
QPushButton[variant="icon"]:focus {{
    border: 2px solid {ACCENT};
    padding: 3px;
}}

/* Сегментированный переключатель (3D Зал / 2D План, фильтры профилей) */
QPushButton[variant="segment"] {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 12px;
    color: {TEXT_DIM};
}}
QPushButton[variant="segment"]:hover {{
    color: {TEXT};
    background: {CARD_HI};
}}
QPushButton[variant="segment"]:checked {{
    background: rgba(71, 159, 250, 0.22);
    border-color: {ACCENT};
    color: #eef6ff;
}}

/* Pad-плитки сцен */
QPushButton#pad {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-left: 3px solid #3a4358;
    border-radius: 8px;
    padding: 10px 12px;
    font-weight: 500;
    text-align: left;
    color: {TEXT};
}}
QPushButton#pad[hasHotkey="true"] {{
    border-left: 3px solid rgba(71, 159, 250, 0.72);
}}
QPushButton#pad[cueKind="chase"] {{
    border-left: 3px solid rgba(123, 102, 238, 0.80);
}}
QPushButton#pad:hover {{
    background: {CARD_HI};
    border-color: #414b63;
    border-left: 3px solid {ACCENT};
}}
QPushButton#pad:focus {{
    border: 2px solid {ACCENT};
    border-left: 3px solid {ACCENT};
    padding: 9px 11px;
}}
QPushButton#pad:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(71, 159, 250, 0.26),
        stop:1 rgba(123, 102, 238, 0.14));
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
    border: 1px solid #3e485f;
    background: {PANEL};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:focus {{
    border: 2px solid {ACCENT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

/* ---------- ползунки ---------- */
QSlider {{
    background: transparent;
    border: none;
    min-height: 20px;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: #232836;
    border: none;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border: none;
    border-radius: 2px;
}}
QSlider::add-page:horizontal {{
    background: #232836;
    border: none;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: #e9effa;
    width: 13px;
    height: 13px;
    margin: -4px 0;
    border-radius: 7px;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: #ffffff;
    border-color: #7cc0ff;
}}
QSlider::handle:horizontal:focus {{
    background: #ffffff;
    border: 2px solid #9acbff;
}}
QSlider::groove:vertical {{
    width: 5px;
    background: #232836;
    border: none;
    border-radius: 2px;
}}
QSlider::sub-page:vertical {{
    background: #232836;
    border: none;
    border-radius: 2px;
}}
QSlider::add-page:vertical {{
    background: {ACCENT};
    border: none;
    border-radius: 2px;
}}
QSlider::handle:vertical {{
    background: #e9effa;
    width: 13px;
    height: 13px;
    margin: 0 -4px;
    border-radius: 7px;
    border: 2px solid {ACCENT};
}}

/* ---------- поля ввода ---------- */
QSpinBox, QDoubleSpinBox {{
    font-family: {MONO_FONT_FAMILY};
}}
QSpinBox, QDoubleSpinBox, QLineEdit, QComboBox {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 5px 8px;
    selection-background-color: {ACCENT};
    selection-color: #081320;
}}
QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover, QComboBox:hover {{
    border-color: #46516b;
}}
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QComboBox:focus {{
    border: 1.5px solid {ACCENT};
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0;
    border: none;
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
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

/* ---------- списки / таблицы / прогресс ---------- */
QListWidget, QPlainTextEdit, QTextEdit, QTableWidget {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 4px;
    outline: none;
    gridline-color: #232937;
}}
QListWidget:focus, QPlainTextEdit:focus, QTextEdit:focus, QTableWidget:focus {{
    border-color: {ACCENT};
}}
QListWidget::item {{
    padding: 6px 8px;
    border-radius: 5px;
}}
QListWidget::item:hover {{
    background: {CARD_HI};
}}
QListWidget::item:selected {{
    background: rgba(71, 159, 250, 0.22);
    color: #ffffff;
}}
QHeaderView::section {{
    background: {CARD};
    color: {TEXT_DIM};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 5px 8px;
    font-size: 11.5px;
    font-weight: 600;
}}
QTableWidget::item {{
    padding: 4px 6px;
}}
QTableWidget::item:selected {{
    background: rgba(71, 159, 250, 0.22);
    color: #ffffff;
}}
QProgressBar {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    text-align: center;
    font-family: {MONO_FONT_FAMILY};
    font-size: 11px;
    color: {TEXT};
    min-height: 18px;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 5px;
}}

/* ---------- скроллбары ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #30384c;
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #434e69;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #30384c;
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
    padding: 5px 9px;
    border-radius: 6px;
}}
QStatusBar {{
    background: {PANEL};
    color: {TEXT_DIM};
    border-top: 1px solid {BORDER};
    padding: 2px 6px;
}}
QStatusBar::item {{
    border: none;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)


def set_variant(btn: QPushButton, variant: str) -> None:
    btn.setProperty("variant", variant)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def apply_pointer_cursors(root: QWidget) -> None:
    """Назначает PointingHandCursor всем кнопкам и слайдерам внутри контейнера."""
    for btn in root.findChildren(QPushButton):
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
    for sl in root.findChildren(QSlider):
        sl.setCursor(Qt.CursorShape.PointingHandCursor)


def card(title: str = "", hint: str = "") -> tuple[QFrame, QVBoxLayout]:
    """Возвращает (frame, layout) — спокойную карточку-секцию с опциональной подсказкой справа."""
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 12)
    lay.setSpacing(8)
    if title or hint:
        hdr_w = QWidget()
        hdr_w.setSizePolicy(hdr_w.sizePolicy().horizontalPolicy(), hdr_w.sizePolicy().Policy.Fixed)
        hdr = QHBoxLayout(hdr_w)
        hdr.setContentsMargins(0, 0, 0, 2)
        hdr.setSpacing(8)
        if title:
            t = QLabel(title)
            t.setObjectName("cardTitle")
            hdr.addWidget(t)
        hdr.addStretch(1)
        if hint:
            h = QLabel(hint)
            h.setObjectName("cardHint")
            hdr.addWidget(h)
        lay.addWidget(hdr_w, 0)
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
        w = 44
        if self.text():
            w += 10 + self.fontMetrics().horizontalAdvance(self.text())
        return QSize(w, 26)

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
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ACCENT), 1.8))
            p.drawRoundedRect(track.adjusted(-1.5, -1.5, 1.5, 1.5), h / 2 + 1.5, h / 2 + 1.5)
            p.setPen(Qt.PenStyle.NoPen)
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
        self.setMinimumSize(0, 34)

    def sizeHint(self) -> QSize:
        return QSize(72, 34)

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

        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ACCENT), 1.8))
            p.drawRoundedRect(r.adjusted(-1.0, -1.0, 1.0, 1.0), 8.0, 8.0)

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

        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ACCENT), 1.8))
            p.drawRoundedRect(r.adjusted(-1.0, -1.0, 1.0, 1.0), 8.0, 8.0)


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
        self.lbl.setMinimumWidth(48)
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl.setProperty("dim", True)
        self.lbl.setProperty("mono", True)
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


class FlowLayout(QLayout):
    """Адаптивный layout с автоматическим переносом кнопок на следующую строку при сужении окна."""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = spacing
        self._v_space = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0
        for item in self._items:
            w = item.widget()
            if w is not None and not w.isVisibleTo(self.parentWidget()):
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > eff.right() and line_h > 0:
                x = eff.x()
                y += line_h + self._v_space
                next_x = x + hint.width() + self._h_space
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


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
