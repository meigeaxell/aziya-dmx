from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.audio_reactor import (
    AudioFrame,
    AudioReactor,
    AudioSettings,
    NUM_BARS,
    list_input_devices,
    sounddevice_available,
)
from ui.dmx_theme import (
    ACCENT,
    BG,
    BORDER,
    CARD,
    DANGER,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    WARN,
    LabeledSlider,
    ToggleSwitch,
    apply_pointer_cursors,
    card,
    mono_font,
    set_variant,
    svg_icon,
    wrap_scroll,
)


class AudioSpectrumWidget(QWidget):
    """Player-style 28-bar spectrum visualizer with draggable Beat & Noise-Gate thresholds."""

    beatThresholdDragged = Signal(float)
    noiseGateDragged = Signal(float)

    def __init__(self, settings: AudioSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.frame = AudioFrame()
        self.active = False
        self._dragging: str | None = None
        self.setMinimumHeight(140)
        self.setMouseTracking(True)

    def set_frame(self, frame: AudioFrame, active: bool) -> None:
        self.frame = frame
        self.active = active
        self.update()

    def _plot_rect(self) -> QRectF:
        return QRectF(14, 38, max(80.0, self.width() - 28.0), max(80.0, self.height() - 62.0))

    def _y_for_val(self, val: float) -> float:
        r = self._plot_rect()
        v = max(0.0, min(1.0, float(val)))
        return r.bottom() - v * r.height()

    def _val_for_y(self, y: float) -> float:
        r = self._plot_rect()
        if r.height() <= 1.0:
            return 0.0
        return max(0.0, min(1.0, (r.bottom() - y) / r.height()))

    def _bass_bar_count(self) -> int:
        # Matches log-spaced 35..14000 Hz bands in AudioAnalyzer
        f_min, f_max = 35.0, 14000.0
        hi = max(80.0, min(300.0, float(self.settings.bass_high_hz)))
        ratio = math.log(hi / f_min) / math.log(f_max / f_min)
        return max(2, min(NUM_BARS - 4, int(round(ratio * NUM_BARS))))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        y = float(event.position().y())
        y_beat = self._y_for_val(self.settings.beat_threshold)
        y_gate = self._y_for_val(self.settings.noise_gate)
        d_beat = abs(y - y_beat)
        d_gate = abs(y - y_gate)
        if min(d_beat, d_gate) <= 14.0:
            self._dragging = "beat" if d_beat <= d_gate else "gate"
            self._apply_drag(y)
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        y = float(event.position().y())
        if self._dragging is not None:
            self._apply_drag(y)
            event.accept()
            return
        y_beat = self._y_for_val(self.settings.beat_threshold)
        y_gate = self._y_for_val(self.settings.noise_gate)
        if min(abs(y - y_beat), abs(y - y_gate)) <= 12.0:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging is not None:
            self._dragging = None
            event.accept()

    def _apply_drag(self, y: float) -> None:
        v = self._val_for_y(y)
        if self._dragging == "beat":
            v = max(0.10, min(0.95, v))
            self.settings.beat_threshold = v
            self.beatThresholdDragged.emit(v)
        elif self._dragging == "gate":
            v = max(0.0, min(0.45, v))
            self.settings.noise_gate = v
            self.noiseGateDragged.emit(v)
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(BG))
        p.setPen(QPen(QColor(BORDER), 1))
        p.drawRoundedRect(outer, 10, 10)

        plot = self._plot_rect()
        f = self.frame
        bass_n = self._bass_bar_count()

        # Subtle horizontal grid
        grid_pen = QPen(QColor("#1e2330"), 1)
        p.setPen(grid_pen)
        for frac in (0.25, 0.5, 0.75):
            gy = plot.bottom() - plot.height() * frac
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))

        # Highlighted bass detection zone
        step_w = plot.width() / max(1, NUM_BARS)
        bass_w = step_w * bass_n
        bass_rect = QRectF(plot.left(), plot.top(), bass_w, plot.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(78, 161, 243, 18 if self.active else 10))
        p.drawRoundedRect(bass_rect, 4, 4)

        # Spectrum bars + floating peak caps
        gap = max(2.0, step_w * 0.22)
        bar_w = max(3.0, step_w - gap)
        bars = f.bars if len(f.bars) == NUM_BARS else [0.0] * NUM_BARS
        peaks = f.peaks if len(f.peaks) == NUM_BARS else [0.0] * NUM_BARS

        for i in range(NUM_BARS):
            val = max(0.0, min(1.0, float(bars[i])))
            pk = max(val, min(1.0, float(peaks[i])))
            x = plot.left() + i * step_w + gap * 0.5
            bh = max(2.0, val * plot.height())
            bar_rect = QRectF(x, plot.bottom() - bh, bar_w, bh)

            grad = QLinearGradient(bar_rect.left(), plot.bottom(), bar_rect.left(), plot.top())
            if i < bass_n:
                grad.setColorAt(0.0, QColor("#2a6bb0"))
                grad.setColorAt(0.65, QColor(ACCENT))
                grad.setColorAt(1.0, QColor(WARN))
            else:
                grad.setColorAt(0.0, QColor("#2a3a52"))
                grad.setColorAt(0.65, QColor("#4d7ca8"))
                grad.setColorAt(1.0, QColor(SUCCESS))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad if self.active else QColor("#232938"))
            p.drawRoundedRect(bar_rect, 2.5, 2.5)

            if self.active and pk > 0.02:
                py = plot.bottom() - pk * plot.height()
                p.setBrush(QColor("#e8eef9") if i < bass_n else QColor("#98a9c4"))
                p.drawRoundedRect(QRectF(x, py - 2.0, bar_w, 2.5), 1.0, 1.0)

        # Noise gate line (dashed)
        y_gate = self._y_for_val(self.settings.noise_gate)
        gate_pen = QPen(QColor(TEXT_DIM), 1.3, Qt.PenStyle.DashLine)
        p.setPen(gate_pen)
        p.drawLine(QPointF(plot.left(), y_gate), QPointF(plot.right(), y_gate))
        self._draw_tag(p, plot.right() - 78, y_gate - 10, f"GATE {int(round(self.settings.noise_gate * 100))}%", "#252b38", TEXT_DIM)

        # Beat threshold line (solid amber)
        y_beat = self._y_for_val(self.settings.beat_threshold)
        beat_col = QColor(WARN) if f.beat_pulse < 0.35 else QColor("#ffd180")
        p.setPen(QPen(beat_col, 2.0))
        p.drawLine(QPointF(plot.left(), y_beat), QPointF(plot.right(), y_beat))
        self._draw_tag(p, plot.right() - 82, y_beat - 10, f"BEAT {int(round(self.settings.beat_threshold * 100))}%", "#382a16", WARN)

        # Top HUD bar: Beat LED + BPM + Silence status + Band levels
        led_r = 6.0 + 2.5 * f.beat_pulse
        led_c = QColor(WARN) if (self.active and f.beat_pulse > 0.15) else (QColor(SUCCESS) if self.active else QColor("#3a4152"))
        if self.active and f.beat_pulse > 0.1:
            glow = QColor(WARN)
            glow.setAlpha(int(90 * f.beat_pulse))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(24, 19), led_r + 4.5, led_r + 4.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(led_c)
        p.drawEllipse(QPointF(24, 19), led_r * 0.72, led_r * 0.72)

        hud_font = mono_font(10, bold=True)
        p.setFont(hud_font)
        p.setPen(QColor(TEXT))
        bpm_txt = f"{f.bpm:3.0f} BPM" if (self.active and f.bpm > 0) else "--- BPM"
        state_txt = "ТИШИНА" if (self.active and f.is_silent) else ("LIVE" if self.active else "ВЫКЛ")
        p.drawText(QRectF(38, 8, 220, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{state_txt}   ·   {bpm_txt}")

        sub_font = mono_font(9, bold=False)
        p.setFont(sub_font)
        p.setPen(QColor(TEXT_DIM))
        info = f"BASS {int(f.bass * 100):3d}%  MID {int(f.mid * 100):3d}%  HIGH {int(f.high * 100):3d}%  ·  Тяни линии мышкой"
        p.drawText(QRectF(plot.left() + 180, 8, plot.width() - 180, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, info)

        # Bottom frequency labels
        p.setPen(QColor(TEXT_DIM))
        p.drawText(QRectF(plot.left(), plot.bottom() + 4, bass_w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"Бочка 40–{int(self.settings.bass_high_hz)} Гц")
        p.drawText(QRectF(plot.left() + bass_w + 8, plot.bottom() + 4, 140, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Середина")
        p.drawText(QRectF(plot.right() - 100, plot.bottom() + 4, 100, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "Верх 14 кГц")

    @staticmethod
    def _draw_tag(p: QPainter, x: float, y: float, text: str, bg_hex: str, fg_hex: str) -> None:
        rect = QRectF(x, y, 78, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(bg_hex))
        p.drawRoundedRect(rect, 5, 5)
        f = QFont(p.font())
        f.setPointSize(8)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(fg_hex))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class AudioPanel(QWidget):
    """Full Audio Reactivity tab: visualizer + device selector + threshold & light-reaction controls."""

    activeChanged = Signal(bool)
    settingsChanged = Signal()

    def __init__(self, reactor: AudioReactor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.reactor = reactor
        self.settings = reactor.settings
        self._syncing = False
        self._build_ui()
        self.refresh_devices()
        self._sync_from_settings()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(10)

        # Top card: Spectrum Visualizer
        vis_card, vis_lay = card("Спектр и пороги", "перетаскивай линии BEAT / GATE")
        self.spectrum = AudioSpectrumWidget(self.settings, self)
        self.spectrum.beatThresholdDragged.connect(self._on_beat_dragged)
        self.spectrum.noiseGateDragged.connect(self._on_gate_dragged)
        vis_lay.addWidget(self.spectrum, stretch=1)
        root.addWidget(vis_card, stretch=2)

        # Bottom row: 3 studio cards in a responsive scrollable grid (3 / 2 / 1 columns)
        self._cards_host = QWidget()
        self._cards_grid = QGridLayout(self._cards_host)
        self._cards_grid.setContentsMargins(0, 0, 2, 0)
        self._cards_grid.setSpacing(10)
        self._cards_cols = 0

        # --- Card 1: Source ---
        src_card, src_lay = card("Источник звука")
        dev_row = QHBoxLayout()
        dev_row.setSpacing(6)
        self.device_combo = QComboBox()
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        refresh_btn = QPushButton("")
        refresh_btn.setFixedSize(32, 30)
        refresh_btn.setIcon(svg_icon("refresh", TEXT_DIM, 14))
        set_variant(refresh_btn, "icon")
        refresh_btn.setToolTip("Обновить список микрофонов / аудиовходов")
        refresh_btn.clicked.connect(self.refresh_devices)
        dev_row.addWidget(self.device_combo, stretch=1)
        dev_row.addWidget(refresh_btn)
        src_lay.addLayout(dev_row)

        self.enable_switch = ToggleSwitch("Слушать звук", SUCCESS)
        self.enable_switch.toggled.connect(self._on_enable_toggled)
        src_lay.addWidget(self.enable_switch)

        self.test_beat_switch = ToggleSwitch("Тест-бит 124 BPM", WARN)
        self.test_beat_switch.setToolTip("Встроенный генератор бита 124 BPM для настройки порогов без микрофона")
        self.test_beat_switch.toggled.connect(self._on_test_beat_toggled)
        src_lay.addWidget(self.test_beat_switch)

        self.status_lbl = QLabel("Выключено. Выбери WO Mic / Line-In или включи тест-бит.")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setProperty("dim", True)
        src_lay.addWidget(self.status_lbl)
        src_lay.addStretch(1)
        self._src_card = src_card

        # --- Card 2: Thresholds & Frequency ---
        thr_card, thr_lay = card("Пороги и частоты")
        self.agc_switch = ToggleSwitch("Автоуровень (AGC)", ACCENT)
        self.agc_switch.setToolTip("Автоматически выравнивает громкость входного сигнала")
        self.agc_switch.toggled.connect(self._on_control_changed)
        thr_lay.addWidget(self.agc_switch)

        self.gain_slider = self._add_slider_row(thr_lay, "Усиление (Gain)", 20, 400, 100, "%")
        self.beat_slider = self._add_slider_row(thr_lay, "Порог удара (Beat)", 10, 95, 42, "%")
        self.gate_slider = self._add_slider_row(thr_lay, "Порог тишины (Gate)", 0, 45, 8, "%")
        self.bass_hz_slider = self._add_slider_row(thr_lay, "Верх бочки", 80, 260, 150, " Гц")
        self.cooldown_slider = self._add_slider_row(thr_lay, "Пауза ударов", 100, 500, 210, " мс")
        thr_lay.addStretch(1)
        self._thr_card = thr_card

        # --- Card 3: Light reactions ---
        react_card, react_lay = card("Реакция света")

        self.react_speed_sw = ToggleSwitch("Скорость сцен под ритм", ACCENT)
        self.react_speed_sw.toggled.connect(self._on_control_changed)
        react_lay.addWidget(self.react_speed_sw)
        self.speed_max_slider = self._add_slider_row(react_lay, "Ускорение на басе", 100, 260, 185, "%")

        self.react_dimmer_sw = ToggleSwitch("Пульс яркости в бит", SUCCESS)
        self.react_dimmer_sw.toggled.connect(self._on_control_changed)
        react_lay.addWidget(self.react_dimmer_sw)
        self.dimmer_depth_slider = self._add_slider_row(react_lay, "Глубина пульса", 10, 80, 45, "%")

        color_row = QHBoxLayout()
        self.react_color_sw = ToggleSwitch("Смена цвета", ACCENT)
        self.react_color_sw.toggled.connect(self._on_control_changed)
        self.color_beats_combo = QComboBox()
        for n in (2, 4, 8, 16):
            self.color_beats_combo.addItem(f"раз в {n} уд.", n)
        self.color_beats_combo.currentIndexChanged.connect(self._on_control_changed)
        color_row.addWidget(self.react_color_sw, stretch=1)
        color_row.addWidget(self.color_beats_combo)
        react_lay.addLayout(color_row)

        self.react_flash_sw = ToggleSwitch("Flash на сильный удар", WARN)
        self.react_flash_sw.setToolTip("Короткий синхронный стробоскоп при сильном ударе баса")
        self.react_flash_sw.toggled.connect(self._on_control_changed)
        react_lay.addWidget(self.react_flash_sw)

        scene_row = QHBoxLayout()
        self.react_scene_sw = ToggleSwitch("Авто-смена сцены", DANGER)
        self.react_scene_sw.toggled.connect(self._on_control_changed)
        self.scene_beats_combo = QComboBox()
        for n in (16, 32, 64):
            self.scene_beats_combo.addItem(f"раз в {n} уд.", n)
        self.scene_beats_combo.currentIndexChanged.connect(self._on_control_changed)
        scene_row.addWidget(self.react_scene_sw, stretch=1)
        scene_row.addWidget(self.scene_beats_combo)
        react_lay.addLayout(scene_row)

        react_lay.addStretch(1)
        self._react_card = react_card
        self._cards = (self._src_card, self._thr_card, self._react_card)
        for c in self._cards:
            c.setMinimumWidth(0)
        self._relayout_cards(3)

        root.addWidget(wrap_scroll(self._cards_host), stretch=3)
        apply_pointer_cursors(self)

    def _relayout_cards(self, n_cols: int) -> None:
        if n_cols == self._cards_cols:
            return
        self._cards_cols = n_cols
        for c in self._cards:
            self._cards_grid.removeWidget(c)
        for col in range(3):
            self._cards_grid.setColumnStretch(col, 1 if col < n_cols else 0)
        for idx, c in enumerate(self._cards):
            self._cards_grid.addWidget(c, idx // n_cols, idx % n_cols)

    def _update_responsive_cols(self) -> None:
        w = self.width()
        n_cols = 3 if w >= 960 else 2 if w >= 620 else 1
        self._relayout_cards(n_cols)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._update_responsive_cols()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_responsive_cols()

    def _add_slider_row(
        self,
        parent_lay: QVBoxLayout,
        label: str,
        lo: int,
        hi: int,
        val: int,
        suffix: str,
    ) -> LabeledSlider:
        lbl = QLabel(label)
        lbl.setProperty("dim", True)
        sl = LabeledSlider(lo, hi, val, suffix)
        sl.valueChanged.connect(self._on_control_changed)
        parent_lay.addWidget(lbl)
        parent_lay.addWidget(sl)
        return sl

    def refresh_devices(self) -> None:
        prev = self.settings.device_name
        self._syncing = True
        self.device_combo.clear()
        devs = list_input_devices()
        if not devs:
            hint = "Нет аудиовходов (подключи WO Mic / микрофон)" if sounddevice_available() else "Установи sounddevice (или используй Тест-бит)"
            self.device_combo.addItem(hint, None)
        else:
            self.device_combo.addItem("Системный вход по умолчанию", None)
            sel_idx = 0
            for idx, name in devs:
                self.device_combo.addItem(name, idx)
                if prev and prev in name:
                    sel_idx = self.device_combo.count() - 1
            self.device_combo.setCurrentIndex(sel_idx)
        self._syncing = False

    def _sync_from_settings(self) -> None:
        s = self.settings
        self._syncing = True
        self.agc_switch.setChecked(s.agc_enabled)
        self.gain_slider.setValue(int(round(s.gain * 100)))
        self.beat_slider.setValue(int(round(s.beat_threshold * 100)))
        self.gate_slider.setValue(int(round(s.noise_gate * 100)))
        self.bass_hz_slider.setValue(int(round(s.bass_high_hz)))
        self.cooldown_slider.setValue(int(s.cooldown_ms))
        self.react_speed_sw.setChecked(s.react_speed)
        self.speed_max_slider.setValue(int(round(s.speed_max * 100)))
        self.react_dimmer_sw.setChecked(s.react_dimmer)
        self.dimmer_depth_slider.setValue(int(round(s.dimmer_depth * 100)))
        self.react_color_sw.setChecked(s.react_color)
        idx_c = self.color_beats_combo.findData(int(s.color_every_beats))
        if idx_c >= 0:
            self.color_beats_combo.setCurrentIndex(idx_c)
        self.react_flash_sw.setChecked(s.react_flash)
        self.react_scene_sw.setChecked(s.react_scene)
        idx_s = self.scene_beats_combo.findData(int(s.scene_every_beats))
        if idx_s >= 0:
            self.scene_beats_combo.setCurrentIndex(idx_s)
        self._syncing = False

    def _on_beat_dragged(self, val: float) -> None:
        self._syncing = True
        self.beat_slider.setValue(int(round(val * 100)))
        self._syncing = False
        self.settingsChanged.emit()

    def _on_gate_dragged(self, val: float) -> None:
        self._syncing = True
        self.gate_slider.setValue(int(round(val * 100)))
        self._syncing = False
        self.settingsChanged.emit()

    def _on_control_changed(self, *_args) -> None:
        if self._syncing:
            return
        s = self.settings
        s.agc_enabled = self.agc_switch.isChecked()
        s.gain = self.gain_slider.value() / 100.0
        s.beat_threshold = self.beat_slider.value() / 100.0
        s.noise_gate = self.gate_slider.value() / 100.0
        s.bass_high_hz = float(self.bass_hz_slider.value())
        s.cooldown_ms = int(self.cooldown_slider.value())
        s.react_speed = self.react_speed_sw.isChecked()
        s.speed_max = self.speed_max_slider.value() / 100.0
        s.react_dimmer = self.react_dimmer_sw.isChecked()
        s.dimmer_depth = self.dimmer_depth_slider.value() / 100.0
        s.react_color = self.react_color_sw.isChecked()
        s.color_every_beats = int(self.color_beats_combo.currentData() or 4)
        s.react_flash = self.react_flash_sw.isChecked()
        s.react_scene = self.react_scene_sw.isChecked()
        s.scene_every_beats = int(self.scene_beats_combo.currentData() or 32)
        self.spectrum.update()
        self.settingsChanged.emit()

    def _on_device_changed(self) -> None:
        if self._syncing:
            return
        self.settings.device_name = self.device_combo.currentText()
        self.settingsChanged.emit()
        if self.reactor.is_running and not self.reactor.is_test_mode:
            self.set_audio_active(True)

    def _on_enable_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self.set_audio_active(checked)

    def _on_test_beat_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        if checked:
            self.set_audio_active(True, force_test=True)
        elif self.reactor.is_test_mode:
            self.set_audio_active(False)

    def set_audio_active(self, active: bool, force_test: bool = False) -> bool:
        if not active:
            self.reactor.stop()
            self._syncing = True
            self.enable_switch.setChecked(False)
            self.test_beat_switch.setChecked(False)
            self._syncing = False
            self.status_lbl.setText("Аудиореакция выключена.")
            self.activeChanged.emit(False)
            return False

        use_test = force_test or self.test_beat_switch.isChecked()
        dev_idx = self.device_combo.currentData()
        ok = self.reactor.start(device_index=dev_idx, test_mode=use_test)
        if not ok:
            self._syncing = True
            self.enable_switch.setChecked(False)
            self._syncing = False
            self.status_lbl.setText(self.reactor.last_error or "Ошибка запуска аудиовхода.")
            self.activeChanged.emit(False)
            return False

        self._syncing = True
        self.enable_switch.setChecked(True)
        self.test_beat_switch.setChecked(use_test)
        self._syncing = False
        if use_test:
            self.status_lbl.setText("Активен встроенный тест-бит 124 BPM (удобно для настройки порогов).")
        else:
            self.status_lbl.setText(f"Слушаю: {self.device_combo.currentText()}")
        self.activeChanged.emit(True)
        return True

    def update_visual(self, frame: AudioFrame) -> None:
        self.spectrum.set_frame(frame, self.reactor.is_running)
