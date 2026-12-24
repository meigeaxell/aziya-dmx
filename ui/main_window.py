from __future__ import annotations

import json
import re
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.audio_reactor import AudioReactor, AudioSettings
from core.dmx_engine import DMXEngine
from core.drivers.artnet_driver import ArtNetDriver
from core.drivers.dashard_win32 import DasHardDriver
from core.drivers.lshard_driver import LsHardDriver
from core.drivers.mock_driver import MockDriver
from core.calibration import append_calibration_log
from core.path_player import PointUV, evaluate_path_targets, fan_offsets
from core.script_exporter import export_standalone_script
from models.fixture import U16_MAX
from models.scene import (
    CuePlayer,
    FixtureCueState,
    SceneCue,
    ShowBook,
    apply_trajectory_or_ik,
    build_dp_plans_for_points,
)
from models.venue import COLOR_HEX, FixturePlacement, VenueConfig, atomic_write_text
from ui.audio_panel import AudioPanel
from ui.calibration_dialog import CalibrationDialog
from ui.canvas_3d import Stage3DWidget
from ui.canvas_widget import MiniStage2DWidget, StageCanvasWidget
from ui.dmx_theme import (
    ACCENT,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    ColorChip,
    FlowLayout,
    ToggleSwitch,
    apply_pointer_cursors,
    apply_theme,
    card,
    fit_window_to_screen,
    set_variant,
    svg_icon,
    wrap_scroll,
)

GROUPS = ("all", "selected", "left", "right", "back", "front")
HEX_TO_COLOR = {v: k for k, v in COLOR_HEX.items()}


class MainWindow(QMainWindow):
    def __init__(
        self,
        engine: DMXEngine,
        venue: VenueConfig,
        venue_path: Path,
        profiles_dir: Path,
        show_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.engine = engine
        self.venue = venue
        self.venue_path = venue_path.resolve()
        self.profiles_dir = profiles_dir.resolve()
        self.show_path = (show_path or (self.venue_path.parent / "show.json")).resolve()
        self.hotkeys_path = self.venue_path.parent / "hotkeys.json"
        self.audio_path = self.venue_path.parent / "audio.json"
        self.show_book = ShowBook.load(self.show_path)
        self.cue_player = CuePlayer()
        self.audio_reactor = AudioReactor(AudioSettings.load(self.audio_path))
        self._user_master_dimmer = 1.0
        self._audio_last_beat_count = 0
        self._audio_last_strong_beat_count = 0
        self._audio_color_idx = 0
        self._audio_flash_until = 0.0
        self._audio_flash_active = False

        app = QApplication.instance()
        if isinstance(app, QApplication) and not app.styleSheet():
            apply_theme(app)

        self._syncing_inspector = False
        self._live_path: list[PointUV] = []
        self._motion_tracks: list[dict[str, object]] = []
        self._path_t0 = time.monotonic()
        self._last_spot_uv: PointUV = (0.5, 0.5)
        self._lamp_pulse_until = 0.0
        self._lamp_pulse_label = ""
        self._active_color: tuple[str, str] | None = None
        self._active_cue_idx: int | None = None
        self._cue_filter_mode: str = "all"
        self._cue_shortcut_actions: list[QAction] = []
        self._hotkey_buttons: dict[str, tuple[QPushButton, str]] = {}
        self._button_hotkeys: dict[str, str] = self._load_button_hotkeys()

        self.setWindowTitle(f"Aziya DMX Console — {venue.name}")
        self.setMinimumSize(760, 520)
        fit_window_to_screen(self, 1420, 880)

        self.canvas = StageCanvasWidget(self.venue, self.venue_path.parent, self)
        self.canvas_3d = Stage3DWidget(self.venue, self.canvas.stage_scene, self)
        self._build_toolbar()
        self._build_central()
        self._build_status_bar()
        self._bind_shortcuts()
        self._sync_engine_fixtures()
        self._refresh_cue_list()
        self._update_target_badge()
        self._refresh_status_pills()
        apply_pointer_cursors(self)

        if isinstance(app, QApplication):
            app.focusChanged.connect(self._on_focus_changed)

        self.canvas.selectionChangedIds.connect(self._on_canvas_selection)
        self.canvas.fixtureMoved.connect(self._on_fixture_moved)
        self.canvas.aimChanged.connect(self._on_aim_changed)
        self.canvas.pathDrawn.connect(self._on_path_drawn)

        self.canvas_3d.aimChanged.connect(self._on_aim_changed)
        self.canvas_3d.pathDrawn.connect(self._on_path_drawn)
        self.canvas_3d.fixtureClicked.connect(self._on_3d_fixture_clicked)

        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._on_frame_tick)
        self._ui_timer.start(25)
        self._update_status("Готово. Расставь и откалибруй пушки (Setup) или рисуй лучами (Follow Spot / Кисть).")

    def _available_profiles(self) -> list[str]:
        files = sorted(p.name for p in self.profiles_dir.glob("*.json"))
        return files or ["generic_beam_16ch.json"]

    def _build_toolbar(self) -> None:
        # Компактная верхняя полоса без глобальных Blackout/Home — мастер-яркость, индикатор цели и аудио
        tb = QToolBar("Live", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        m_lbl = QLabel(" Яркость зала:")
        m_lbl.setProperty("dim", True)
        tb.addWidget(m_lbl)
        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, 100)
        self.master_slider.setValue(100)
        self.master_slider.setMinimumWidth(90)
        self.master_slider.setMaximumWidth(160)
        self.master_val_lbl = QLabel("100%")
        self.master_val_lbl.setMinimumWidth(42)
        self.master_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.master_val_lbl.setProperty("dim", True)
        self.master_val_lbl.setProperty("mono", True)
        self.master_slider.valueChanged.connect(self._on_master_changed)
        tb.addWidget(self.master_slider)
        tb.addWidget(self.master_val_lbl)

        tb.addSeparator()

        self.target_pill_btn = QPushButton("Цель: Все")
        self.target_pill_btn.setObjectName("targetPill")
        self.target_pill_btn.setIcon(svg_icon("target", "#a8d4ff", 14))
        self.target_pill_btn.setToolTip("Какие приборы получат следующую команду (клик — сбросить выделение и фильтр)")
        self.target_pill_btn.clicked.connect(self._clear_target_scope)
        tb.addWidget(self.target_pill_btn)

        stretch = QWidget()
        stretch.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(stretch)

        self.audio_btn = QPushButton("Аудио")
        self.audio_btn.setCheckable(True)
        self.audio_btn.setMinimumWidth(122)
        self.audio_btn.setProperty("mono", True)
        self.audio_btn.setIcon(svg_icon("audio", TEXT_DIM, 15))
        set_variant(self.audio_btn, "ghost")
        self.audio_btn.setToolTip("Включить / выключить аудиореакцию (настройка во вкладке «Аудио»)")
        self.audio_btn.toggled.connect(self._on_toolbar_audio_toggled)
        tb.addWidget(self.audio_btn)

    def _build_status_bar(self) -> None:
        sb = self.statusBar()
        self._sb_lamp_pill = QLabel("")
        self._sb_lamp_pill.setObjectName("statusPill")
        self._sb_lamp_pill.setProperty("tone", "warn")
        self._sb_lamp_pill.setVisible(False)
        sb.addPermanentWidget(self._sb_lamp_pill)

        self._sb_scene_pill = QLabel("Сцена: —")
        self._sb_scene_pill.setObjectName("statusPill")
        sb.addPermanentWidget(self._sb_scene_pill)

        self._sb_dmx_pill = QLabel("")
        self._sb_dmx_pill.setObjectName("statusPill")
        self._sb_dmx_pill.setProperty("tone", "success")
        sb.addPermanentWidget(self._sb_dmx_pill)

    def _refresh_status_pills(self) -> None:
        if hasattr(self, "_sb_dmx_pill"):
            drv = self.engine.driver.__class__.__name__.replace("Driver", "")
            self._sb_dmx_pill.setText(f"DMX: {drv} · {self.engine.fps:.0f} Hz")
            is_mock = drv == "Mock"
            self._sb_dmx_pill.setProperty("tone", "warn" if is_mock else "success")
            self._sb_dmx_pill.style().unpolish(self._sb_dmx_pill)
            self._sb_dmx_pill.style().polish(self._sb_dmx_pill)
        if hasattr(self, "_sb_scene_pill"):
            if self._active_cue_idx is not None and 0 <= self._active_cue_idx < len(self.show_book.cues):
                raw_name = self.show_book.cues[self._active_cue_idx].name.removeprefix("SL: ")
                clean = re.sub(r"^[^\wА-Яа-яЁё\[+-]+\s*", "", raw_name)[:28]
                self._sb_scene_pill.setText(f"Сцена: {clean}")
                self._sb_scene_pill.setProperty("tone", "accent")
            else:
                self._sb_scene_pill.setText("Сцена: —")
                self._sb_scene_pill.setProperty("tone", "")
            self._sb_scene_pill.style().unpolish(self._sb_scene_pill)
            self._sb_scene_pill.style().polish(self._sb_scene_pill)

    def _clear_target_scope(self) -> None:
        self.canvas.select_fixture_id(None)
        if hasattr(self, "profile_filter_combo") and self.profile_filter_combo.currentIndex() != 0:
            self.profile_filter_combo.setCurrentIndex(0)
        if hasattr(self, "group_combo") and self.group_combo.currentText() != "all":
            self.group_combo.setCurrentText("all")
        self._update_target_badge()
        self._update_status("Фильтр и выделение сброшены — управление всеми приборами.")

    def _update_target_badge(self) -> None:
        if not hasattr(self, "target_pill_btn"):
            return
        targets = self._target_placements()
        total = len(self.venue.fixtures)
        sel = set(self.canvas.selected_ids())
        pf = self.canvas.stage_scene.profile_filter
        visible_count = sum(1 for p in self.venue.fixtures if (pf is None or p.profile_file == pf))
        scoped = False
        if sel:
            scoped = True
            if len(targets) == 1:
                txt = f"Выбрано: {targets[0].name}"
            else:
                txt = f"Выбрано: {len(targets)} из {total}"
        elif pf is not None:
            scoped = True
            prof_lbl = self.profile_filter_combo.currentText().split("(")[0].strip()[:18]
            txt = f"Профиль: {prof_lbl} ({visible_count})"
        elif hasattr(self, "main_tabs") and self.main_tabs.currentIndex() == 1 and not self.canvas.setup_mode:
            grp = self.group_combo.currentText()
            if grp != "all":
                scoped = True
                txt = f"Группа {grp}: {len(targets)}"
            else:
                txt = f"Цель: Все ({len(targets)})"
        elif hasattr(self, "main_tabs") and self.main_tabs.currentIndex() == 1 and self.canvas.setup_mode:
            if targets:
                scoped = True
                txt = f"Setup: {targets[0].name}"
            else:
                txt = "Setup: нет выбора"
        else:
            txt = f"Цель: Все ({visible_count})"
        self.target_pill_btn.setText(txt)
        self.target_pill_btn.setProperty("scoped", scoped)
        self.target_pill_btn.setIcon(svg_icon("target", "#ffd089" if scoped else "#a8d4ff", 14))
        self.target_pill_btn.style().unpolish(self.target_pill_btn)
        self.target_pill_btn.style().polish(self.target_pill_btn)

    @staticmethod
    def _is_text_input_widget(w: QWidget | None) -> bool:
        return isinstance(w, (QLineEdit, QAbstractSpinBox, QPlainTextEdit, QTextEdit))

    def _on_focus_changed(self, _old: QWidget | None, new: QWidget | None) -> None:
        typing = self._is_text_input_widget(new)
        for act in self._cue_shortcut_actions:
            act.setEnabled(not typing)

    def _bind_shortcuts(self) -> None:
        esc_act = QAction(self)
        esc_act.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        esc_act.triggered.connect(lambda: self.canvas.select_fixture_id(None))
        self.addAction(esc_act)

    def _load_button_hotkeys(self) -> dict[str, str]:
        if not self.hotkeys_path.is_file():
            return {}
        try:
            raw = json.loads(self.hotkeys_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): str(v).strip().lower()[:1] for k, v in raw.items() if str(v).strip()}
        except Exception:
            pass
        return {}

    def _save_button_hotkeys(self) -> None:
        atomic_write_text(
            self.hotkeys_path,
            json.dumps(self._button_hotkeys, ensure_ascii=False, indent=2) + "\n",
        )

    def _register_hotkey_button(self, btn: QPushButton, btn_id: str, base_label: str) -> None:
        btn.setProperty("hotkey_id", btn_id)
        btn.installEventFilter(self)
        self._hotkey_buttons[btn_id] = (btn, base_label)

    def _update_hotkey_button_label(self, btn_id: str) -> None:
        entry = self._hotkey_buttons.get(btn_id)
        if entry is None:
            return
        btn, base_label = entry
        if btn_id == "shutter":
            base_label = "Затвор: ОТКРЫТ" if btn.isChecked() else "Затвор: ЗАКРЫТ"
        hk = self._button_hotkeys.get(btn_id, "")
        btn.setText(f"[{hk.upper()}] {base_label}" if hk else base_label)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # type: ignore[override]
        if (
            isinstance(obj, QPushButton)
            and event.type() == QEvent.Type.MouseButtonPress
            and getattr(event, "button", lambda: None)() == Qt.MouseButton.LeftButton
            and bool(getattr(event, "modifiers", lambda: Qt.KeyboardModifier.NoModifier)() & Qt.KeyboardModifier.ControlModifier)
        ):
            cue_idx = obj.property("cue_idx")
            if cue_idx is not None:
                self._assign_cue_hotkey(int(cue_idx))
                return True
            btn_id = obj.property("hotkey_id")
            if btn_id:
                self._assign_button_hotkey(str(btn_id))
                return True
        return super().eventFilter(obj, event)

    def _assign_button_hotkey(self, btn_id: str, forced_key: str | None = None) -> None:
        entry = self._hotkey_buttons.get(btn_id)
        if entry is None:
            return
        _btn, base_label = entry
        cur = self._button_hotkeys.get(btn_id, "")
        if forced_key is None:
            text, ok = QInputDialog.getText(
                self,
                "Горячая клавиша (Ctrl+клик)",
                f"Клавиша для «{base_label}» (1..9, A..Z; пусто — убрать):",
                text=cur.upper(),
            )
            if not ok:
                return
            key = text.strip().lower()[:1]
        else:
            key = forced_key.strip().lower()[:1]

        if key:
            for cue in self.show_book.cues:
                if cue.hotkey.lower() == key:
                    cue.hotkey = ""
            for oid in list(self._button_hotkeys):
                if oid != btn_id and self._button_hotkeys[oid] == key:
                    del self._button_hotkeys[oid]
            self._button_hotkeys[btn_id] = key
        else:
            self._button_hotkeys.pop(btn_id, None)
        self.show_book.save(self.show_path)
        self._save_button_hotkeys()
        self._refresh_cue_list()
        msg = f"Клавиша [{key.upper()}] назначена на «{base_label}»." if key else f"Клавиша снята с «{base_label}»."
        self._update_status(msg)

    def _rebuild_cue_shortcuts(self) -> None:
        for act in self._cue_shortcut_actions:
            self.removeAction(act)
        self._cue_shortcut_actions.clear()

        claimed: set[str] = set()
        for idx, cue in enumerate(self.show_book.cues):
            hk = cue.hotkey.strip().lower()
            if not hk or len(hk) != 1 or hk in claimed:
                continue
            claimed.add(hk)
            act = QAction(self)
            act.setShortcut(QKeySequence(hk.upper()))
            act.triggered.connect(lambda _=False, i=idx: self._trigger_cue_index(i))
            self.addAction(act)
            self._cue_shortcut_actions.append(act)

        for btn_id, (btn, _lbl) in self._hotkey_buttons.items():
            self._update_hotkey_button_label(btn_id)
            hk = self._button_hotkeys.get(btn_id, "").strip().lower()
            if not hk or len(hk) != 1 or hk in claimed:
                continue
            claimed.add(hk)
            act = QAction(self)
            act.setShortcut(QKeySequence(hk.upper()))
            act.triggered.connect(lambda _=False, b=btn: b.click())
            self.addAction(act)
            self._cue_shortcut_actions.append(act)

        for digit in range(1, 10):
            key = str(digit)
            if key in claimed:
                continue
            act = QAction(self)
            act.setShortcut(QKeySequence(key))
            act.triggered.connect(lambda _=False, i=digit - 1: self._trigger_cue_index(i))
            self.addAction(act)
            self._cue_shortcut_actions.append(act)

        typing = self._is_text_input_widget(QApplication.focusWidget())
        if typing:
            for act in self._cue_shortcut_actions:
                act.setEnabled(False)

    def _build_central(self) -> None:
        self.main_tabs = QTabWidget(self)

        # === MAIN TAB 1: КАНВАС (3D Зал от оператора + 2D План) ===
        canvas_tab = QWidget()
        canvas_tab_vbox = QVBoxLayout(canvas_tab)
        canvas_tab_vbox.setContentsMargins(10, 8, 10, 10)
        canvas_tab_vbox.setSpacing(8)

        # Верхняя строка управления видом и инструментами (FlowLayout — без наложений на любых экранах)
        ct_bar = FlowLayout(spacing=6)

        self.view_3d_btn = QPushButton("3D Зал")
        self.view_3d_btn.setCheckable(True)
        self.view_3d_btn.setChecked(True)
        set_variant(self.view_3d_btn, "segment")
        self.view_3d_btn.clicked.connect(lambda: self._set_canvas_view_mode(True))

        self.view_2d_btn = QPushButton("2D План")
        self.view_2d_btn.setCheckable(True)
        set_variant(self.view_2d_btn, "segment")
        self.view_2d_btn.clicked.connect(lambda: self._set_canvas_view_mode(False))

        ct_bar.addWidget(self.view_3d_btn)
        ct_bar.addWidget(self.view_2d_btn)

        t_lbl = QLabel("Режим:")
        t_lbl.setProperty("dim", True)
        ct_bar.addWidget(t_lbl)
        self.tool_combo = QComboBox()
        self.tool_combo.addItem("Расстановка (Setup)", "setup")
        self.tool_combo.addItem("Указка (Follow Spot)", "spot")
        self.tool_combo.addItem("Кисть траектории (Path)", "draw")
        self.tool_combo.currentIndexChanged.connect(self._on_tool_changed)
        ct_bar.addWidget(self.tool_combo)

        self.mode_btn = QPushButton("Live")
        self.mode_btn.setCheckable(True)
        self.mode_btn.toggled.connect(lambda live: self.tool_combo.setCurrentIndex(1 if live else 0))
        ct_bar.addWidget(self.mode_btn)

        g_lbl = QLabel("Группа:")
        g_lbl.setProperty("dim", True)
        ct_bar.addWidget(g_lbl)
        self.group_combo = QComboBox()
        self.group_combo.addItems(list(GROUPS))
        self.group_combo.currentIndexChanged.connect(lambda _idx: self._update_target_badge())
        ct_bar.addWidget(self.group_combo)

        p_lbl = QLabel("Профиль:")
        p_lbl.setProperty("dim", True)
        ct_bar.addWidget(p_lbl)
        self.profile_filter_combo = QComboBox()
        self.profile_filter_combo.setMinimumWidth(110)
        self.profile_filter_combo.setMaximumWidth(220)
        self.profile_filter_combo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.profile_filter_combo.currentIndexChanged.connect(self._on_profile_filter_changed)
        ct_bar.addWidget(self.profile_filter_combo)

        zoom_out_btn = QPushButton("")
        zoom_out_btn.setFixedSize(32, 30)
        zoom_out_btn.setIcon(svg_icon("minus", TEXT_DIM, 15))
        set_variant(zoom_out_btn, "icon")
        zoom_out_btn.setToolTip("Отдалить (колёсико мыши)")
        zoom_out_btn.clicked.connect(lambda: self._zoom_active_canvas(1.0 / 1.22))

        zoom_in_btn = QPushButton("")
        zoom_in_btn.setFixedSize(32, 30)
        zoom_in_btn.setIcon(svg_icon("plus", TEXT_DIM, 15))
        set_variant(zoom_in_btn, "icon")
        zoom_in_btn.setToolTip("Приблизить (колёсико мыши)")
        zoom_in_btn.clicked.connect(lambda: self._zoom_active_canvas(1.22))

        self.reset_view_btn = QPushButton("Вид оператора")
        set_variant(self.reset_view_btn, "ghost")
        self.reset_view_btn.setToolTip("Вернуть камеру в точку оператора «Я тут» (или вписать 2D-план)")
        self.reset_view_btn.clicked.connect(self._reset_active_canvas_view)

        self.toggle_side_btn = QPushButton("Панель")
        self.toggle_side_btn.setIcon(svg_icon("panel", TEXT_DIM, 15))
        self.toggle_side_btn.setCheckable(True)
        self.toggle_side_btn.setChecked(True)
        set_variant(self.toggle_side_btn, "ghost")
        self.toggle_side_btn.setToolTip("Показать / скрыть правую панель управления для полноэкранного канваса")
        self.toggle_side_btn.toggled.connect(self._toggle_side_panel)

        ct_bar.addWidget(zoom_out_btn)
        ct_bar.addWidget(zoom_in_btn)
        ct_bar.addWidget(self.reset_view_btn)
        ct_bar.addWidget(self.toggle_side_btn)
        canvas_tab_vbox.addLayout(ct_bar)

        self.canvas_stack = QStackedWidget(canvas_tab)
        self.canvas_stack.addWidget(self.canvas_3d)  # index 0: 3D Зал
        self.canvas_stack.addWidget(self.canvas)     # index 1: 2D План

        self.canvas_splitter = QSplitter(Qt.Orientation.Horizontal, canvas_tab)
        self.canvas_splitter.setChildrenCollapsible(True)
        self.canvas_splitter.setHandleWidth(4)
        self.canvas_splitter.addWidget(self.canvas_stack)
        canvas_tab_vbox.addWidget(self.canvas_splitter, stretch=1)

        self.side_tabs = QTabWidget(canvas_tab)
        self.side_tabs.setMinimumWidth(250)
        self.side_tabs.setMaximumWidth(560)

        tab_light = QWidget()
        light_tab_layout = QVBoxLayout(tab_light)
        light_tab_layout.setContentsMargins(4, 8, 4, 4)
        light_tab_layout.setSpacing(10)

        tab_fixtures = QWidget()
        fixtures_tab_layout = QVBoxLayout(tab_fixtures)
        fixtures_tab_layout.setContentsMargins(4, 8, 4, 4)
        fixtures_tab_layout.setSpacing(10)

        # --- Боковая вкладка 2: Приборы и калибровка ---
        list_box, list_vbox = card("Приборы в зале")
        self.fixture_list = QListWidget()
        self.fixture_list.setMaximumHeight(190)
        self.fixture_list.currentRowChanged.connect(self._on_list_row_changed)
        list_vbox.addWidget(self.fixture_list)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        add_btn = QPushButton("+ Пушка")
        add_btn.clicked.connect(self._add_fixture)
        del_btn = QPushButton("Удалить")
        set_variant(del_btn, "danger")
        del_btn.clicked.connect(self._remove_fixture)
        cal_btn = QPushButton("Калибровка 3D...")
        set_variant(cal_btn, "primary")
        cal_btn.clicked.connect(self._open_calibration)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(del_btn)
        btn_row.addWidget(cal_btn)
        list_vbox.addLayout(btn_row)

        fixtures_tab_layout.addWidget(list_box)

        cfg_box, cfg_vbox = card("Параметры и ограничения")
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(7)
        form.setHorizontalSpacing(10)
        self.name_edit = QLineEdit()
        self.name_edit.editingFinished.connect(self._apply_inspector)
        form.addRow("Имя:", self.name_edit)

        prof_row = QHBoxLayout()
        prof_row.setSpacing(4)
        self.profile_combo = QComboBox()
        self.profile_combo.currentTextChanged.connect(self._apply_inspector)
        add_prof_btn = QPushButton("")
        add_prof_btn.setFixedSize(32, 30)
        add_prof_btn.setIcon(svg_icon("plus", TEXT_DIM, 15))
        set_variant(add_prof_btn, "icon")
        add_prof_btn.setToolTip("Создать новый профиль (копия текущего)")
        add_prof_btn.clicked.connect(self._add_profile)
        ren_prof_btn = QPushButton("")
        ren_prof_btn.setFixedSize(32, 30)
        ren_prof_btn.setIcon(svg_icon("edit", TEXT_DIM, 14))
        set_variant(ren_prof_btn, "icon")
        ren_prof_btn.setToolTip("Переименовать выбранный профиль")
        ren_prof_btn.clicked.connect(self._rename_profile)
        prof_row.addWidget(self.profile_combo, stretch=1)
        prof_row.addWidget(add_prof_btn)
        prof_row.addWidget(ren_prof_btn)
        form.addRow("Профиль:", prof_row)
        self._refresh_profile_combos()

        addr_grp_row = QHBoxLayout()
        addr_grp_row.setSpacing(6)
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(1, 512)
        self.addr_spin.valueChanged.connect(self._apply_inspector)
        self.fx_group_combo = QComboBox()
        self.fx_group_combo.addItems(["left", "right", "back", "front"])
        self.fx_group_combo.currentTextChanged.connect(self._apply_inspector)
        addr_grp_row.addWidget(self.addr_spin)
        addr_grp_row.addWidget(self.fx_group_combo)
        form.addRow("DMX / Группа:", addr_grp_row)

        mount_row = QHBoxLayout()
        mount_row.setSpacing(6)
        self.mount_combo = QComboBox()
        self.mount_combo.addItem(svg_icon("arrow-up", TEXT_DIM, 13), "Верх (леса)", "truss")
        self.mount_combo.addItem(svg_icon("arrow-down", TEXT_DIM, 13), "Пол (земля)", "floor")
        self.mount_combo.currentIndexChanged.connect(self._on_mount_changed)
        self.height_spin = QDoubleSpinBox()
        self.height_spin.setRange(0.2, 25.0)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setDecimals(2)
        self.height_spin.setSuffix(" м")
        self.height_spin.setToolTip("Высота подвеса / установки пушки (сразу обновляется на 3D-канвасе)")
        self.height_spin.valueChanged.connect(self._apply_inspector)
        mount_row.addWidget(self.mount_combo, 1)
        mount_row.addWidget(self.height_spin, 1)
        form.addRow("Монтаж / Высота:", mount_row)

        inv_row = QHBoxLayout()
        self.inv_pan_cb = ToggleSwitch("Pan инв.")
        self.inv_tilt_cb = ToggleSwitch("Tilt инв.")
        self.inv_pan_cb.toggled.connect(self._apply_inspector)
        self.inv_tilt_cb.toggled.connect(self._apply_inspector)
        inv_row.addWidget(self.inv_pan_cb)
        inv_row.addWidget(self.inv_tilt_cb)
        form.addRow("Оси:", inv_row)

        self.pan_min_spin = self._u16_spin(0)
        self.pan_max_spin = self._u16_spin(U16_MAX)
        self.tilt_min_spin = self._u16_spin(0)
        self.tilt_max_spin = self._u16_spin(U16_MAX)
        pan_lim = QHBoxLayout()
        pan_lim.setSpacing(6)
        pan_lim.addWidget(self.pan_min_spin)
        pan_lim.addWidget(self.pan_max_spin)
        form.addRow("Pan мин/макс:", pan_lim)

        tilt_lim = QHBoxLayout()
        tilt_lim.setSpacing(6)
        tilt_lim.addWidget(self.tilt_min_spin)
        tilt_lim.addWidget(self.tilt_max_spin)
        form.addRow("Tilt мин/макс:", tilt_lim)
        cfg_vbox.addLayout(form)
        fixtures_tab_layout.addWidget(cfg_box)
        fixtures_tab_layout.addStretch(1)

        # --- Боковая вкладка 1: Свет, цвет и траектория ---
        beam_card, beam_vbox = card("Луч и оптика")
        m_form = QFormLayout()
        m_form.setContentsMargins(0, 0, 0, 0)
        m_form.setVerticalSpacing(8)
        m_form.setHorizontalSpacing(10)

        dim_row_w = QHBoxLayout()
        self.dimmer_slider = QSlider(Qt.Orientation.Horizontal)
        self.dimmer_slider.setRange(0, 255)
        self.dimmer_slider.setValue(255)
        self.dimmer_val_lbl = QLabel("100%")
        self.dimmer_val_lbl.setMinimumWidth(42)
        self.dimmer_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.dimmer_val_lbl.setProperty("dim", True)
        self.dimmer_val_lbl.setProperty("mono", True)
        self.dimmer_slider.valueChanged.connect(self._on_dimmer_changed)
        dim_row_w.addWidget(self.dimmer_slider, 1)
        dim_row_w.addWidget(self.dimmer_val_lbl)
        m_form.addRow("Диммер:", dim_row_w)

        self.light_shutter_btn = QPushButton("Затвор: ОТКРЫТ")
        self.light_shutter_btn.setCheckable(True)
        self.light_shutter_btn.setChecked(True)
        set_variant(self.light_shutter_btn, "success")
        self.light_shutter_btn.setToolTip("Переключатель затвора: Открыт / Закрыт")
        self.light_shutter_btn.toggled.connect(self._on_shutter_toggled)
        m_form.addRow("Затвор:", self.light_shutter_btn)

        str_row_w = QHBoxLayout()
        self.strobe_slider = QSlider(Qt.Orientation.Horizontal)
        self.strobe_slider.setRange(0, 100)
        self.strobe_slider.setValue(0)
        self.strobe_slider.setToolTip("0% = ровный свет, 1..100% = скорость стробоскопа")
        self.strobe_val_lbl = QLabel("0%")
        self.strobe_val_lbl.setMinimumWidth(42)
        self.strobe_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.strobe_val_lbl.setProperty("dim", True)
        self.strobe_val_lbl.setProperty("mono", True)
        self.strobe_slider.valueChanged.connect(self._on_strobe_changed)
        str_row_w.addWidget(self.strobe_slider, 1)
        str_row_w.addWidget(self.strobe_val_lbl)
        m_form.addRow("Строб:", str_row_w)

        optics_row = QHBoxLayout()
        optics_row.setSpacing(6)
        self.gobo_spin = QSpinBox()
        self.gobo_spin.setRange(-1, 255)
        self.gobo_spin.setSpecialValueText("Авто")
        self.gobo_spin.setValue(-1)
        self.gobo_spin.setToolTip("Канал Гобо (-1 = Открытый)")
        self.gobo_spin.valueChanged.connect(lambda v: self._on_optic_changed("gobo", v))

        self.prism_spin = QSpinBox()
        self.prism_spin.setRange(-1, 255)
        self.prism_spin.setSpecialValueText("Авто")
        self.prism_spin.setValue(-1)
        self.prism_spin.setToolTip("Канал Призмы (-1 = Выкл)")
        self.prism_spin.valueChanged.connect(lambda v: self._on_optic_changed("prism", v))

        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(-1, 255)
        self.focus_spin.setSpecialValueText("Авто")
        self.focus_spin.setValue(-1)
        self.focus_spin.setToolTip("Канал Фокуса (-1 = Авто)")
        self.focus_spin.valueChanged.connect(lambda v: self._on_optic_changed("focus", v))

        optics_row.addWidget(self.gobo_spin)
        optics_row.addWidget(self.prism_spin)
        optics_row.addWidget(self.focus_spin)
        m_form.addRow("Гобо / Пр / Фок:", optics_row)

        self.xy_speed_spin = QSpinBox()
        self.xy_speed_spin.setRange(0, 255)
        self.xy_speed_spin.setValue(0)
        self.xy_speed_spin.setToolTip("Аппаратная скорость моторов (0 = максимальная)")
        self.xy_speed_spin.valueChanged.connect(self._on_xy_speed_changed)
        m_form.addRow("Скор. моторов:", self.xy_speed_spin)
        beam_vbox.addLayout(m_form)

        pal_grid = QGridLayout()
        pal_grid.setSpacing(5)
        for col in range(2):
            pal_grid.setColumnStretch(col, 1)
        self._color_toggle_btns: list[tuple[str, QPushButton]] = []
        for idx, (cname, hex_code) in enumerate(COLOR_HEX.items()):
            label = cname.capitalize()
            btn = ColorChip(label, hex_code, checkable=(cname != "white"))
            if cname != "white":
                btn.clicked.connect(lambda checked, c=cname, h=hex_code: self._on_color_toggle(c, h, checked))
                self._color_toggle_btns.append((cname, btn))
            else:
                btn.clicked.connect(lambda _=False, c=cname, h=hex_code: self._on_color_clicked(c, h))
            pal_grid.addWidget(btn, idx // 2, idx % 2)
        beam_vbox.addLayout(pal_grid)
        light_tab_layout.addWidget(beam_card)

        traj_card, traj_vbox = card("Веер, волна и лампы")
        t_form = QFormLayout()
        t_form.setContentsMargins(0, 0, 0, 0)
        t_form.setVerticalSpacing(7)
        t_form.setHorizontalSpacing(10)

        self.fan_spin = QDoubleSpinBox()
        self.fan_spin.setRange(-0.8, 0.8)
        self.fan_spin.setSingleStep(0.05)
        self.fan_spin.setValue(0.0)
        self.fan_spin.valueChanged.connect(self._reapply_spot_fan)
        t_form.addRow("Веер (Fan):", self.fan_spin)

        self.bpm_spin = QDoubleSpinBox()
        self.bpm_spin.setRange(5.0, 240.0)
        self.bpm_spin.setSingleStep(5.0)
        self.bpm_spin.setValue(60.0)
        t_form.addRow("Темп (BPM):", self.bpm_spin)

        size_phase_row = QHBoxLayout()
        size_phase_row.setSpacing(6)
        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(0.1, 2.0)
        self.size_spin.setSingleStep(0.1)
        self.size_spin.setValue(1.0)
        self.phase_spin = QDoubleSpinBox()
        self.phase_spin.setRange(0.0, 1.0)
        self.phase_spin.setSingleStep(0.05)
        self.phase_spin.setValue(0.25)
        size_phase_row.addWidget(self.size_spin)
        size_phase_row.addWidget(self.phase_spin)
        t_form.addRow("Размер / Фаза:", size_phase_row)
        traj_vbox.addLayout(t_form)

        path_ctrl_row = QHBoxLayout()
        self.closed_cb = ToggleSwitch("Замкнуть кривую")
        self.closed_cb.setChecked(True)
        self.closed_cb.toggled.connect(self._on_closed_toggled)
        stop_path_btn = QPushButton("Стоп кривой")
        stop_path_btn.clicked.connect(self._stop_motion)
        path_ctrl_row.addWidget(self.closed_cb, 1)
        path_ctrl_row.addWidget(stop_path_btn)
        traj_vbox.addLayout(path_ctrl_row)

        lamp_row = QHBoxLayout()
        lamp_row.setSpacing(6)
        lamp_on_btn = QPushButton("Лампы ON")
        lamp_on_btn.clicked.connect(lambda: self.pulse_lamps("on", confirm=True))
        lamp_off_btn = QPushButton("Лампы OFF")
        lamp_off_btn.clicked.connect(lambda: self.pulse_lamps("off", confirm=True))
        lamp_rst_btn = QPushButton("Сброс")
        lamp_rst_btn.clicked.connect(lambda: self.pulse_lamps("reset", confirm=True))
        lamp_row.addWidget(lamp_on_btn)
        lamp_row.addWidget(lamp_off_btn)
        lamp_row.addWidget(lamp_rst_btn)
        traj_vbox.addLayout(lamp_row)

        light_tab_layout.addWidget(traj_card)
        light_tab_layout.addStretch(1)

        self.side_tabs.addTab(wrap_scroll(tab_light), "Свет")
        self.side_tabs.addTab(wrap_scroll(tab_fixtures), "Приборы")
        self.canvas_splitter.addWidget(self.side_tabs)
        self.canvas_splitter.setStretchFactor(0, 3)
        self.canvas_splitter.setStretchFactor(1, 1)
        self.canvas_splitter.setSizes([960, 360])

        # === MAIN TAB 2: СЦЕНЫ (Живой пульт оператора) ===
        scenes_tab = QWidget()
        sc_root = QVBoxLayout(scenes_tab)
        sc_root.setContentsMargins(12, 10, 12, 12)
        sc_root.setSpacing(10)

        # Полоса фильтра профилей с автопереносом (FlowLayout — кнопки никогда не налезают друг на друга)
        self.sunlite_profile_bar = FlowLayout(spacing=6)
        self.sunlite_profile_buttons: list[tuple[str | None, QPushButton]] = []
        sc_root.addLayout(self.sunlite_profile_bar)

        self.scenes_splitter = QSplitter(Qt.Orientation.Horizontal, scenes_tab)
        self.scenes_splitter.setChildrenCollapsible(False)
        self.scenes_splitter.setHandleWidth(4)

        # Левая колонка: вертикальный сплиттер (сверху — плитки сцен, снизу — живой 2D мини-канвас)
        self.scenes_left_splitter = QSplitter(Qt.Orientation.Vertical, scenes_tab)
        self.scenes_left_splitter.setChildrenCollapsible(True)
        self.scenes_left_splitter.setHandleWidth(4)

        cue_box, cue_vbox = card("Сцены шоу", "Ctrl+клик — клавиша")

        cue_filter_row = FlowLayout(spacing=5)
        self.cue_search_edit = QLineEdit()
        self.cue_search_edit.setPlaceholderText("Поиск сцены...")
        self.cue_search_edit.setMinimumWidth(140)
        self.cue_search_edit.setMaximumWidth(260)
        self.cue_search_edit.setClearButtonEnabled(True)
        self.cue_search_edit.textChanged.connect(lambda _t: self._rebuild_cue_pads())
        cue_filter_row.addWidget(self.cue_search_edit)

        self._cue_filter_btns: dict[str, QPushButton] = {}
        for mode_id, lbl in (("all", "Все"), ("static", "Сцены"), ("chase", "Чейзы"), ("hotkey", "Клавиши")):
            fb = QPushButton(lbl)
            fb.setCheckable(True)
            fb.setChecked(mode_id == "all")
            set_variant(fb, "segment")
            fb.clicked.connect(lambda _=False, m=mode_id: self._set_cue_filter_mode(m))
            cue_filter_row.addWidget(fb)
            self._cue_filter_btns[mode_id] = fb

        self.cue_count_lbl = QLabel("0")
        self.cue_count_lbl.setProperty("dim", True)
        self.cue_count_lbl.setProperty("mono", True)
        self.cue_count_lbl.setMinimumWidth(26)
        self.cue_count_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        cue_filter_row.addWidget(self.cue_count_lbl)

        self.toggle_mini_2d_btn = QPushButton("2D превью")
        self.toggle_mini_2d_btn.setCheckable(True)
        self.toggle_mini_2d_btn.setChecked(True)
        set_variant(self.toggle_mini_2d_btn, "segment")
        self.toggle_mini_2d_btn.setToolTip("Показать / скрыть живой 2D мини-канвас под сценами")
        self.toggle_mini_2d_btn.toggled.connect(self._toggle_mini_2d_preview)
        cue_filter_row.addWidget(self.toggle_mini_2d_btn)
        cue_vbox.addLayout(cue_filter_row)

        self._cue_grid_cols = 3
        self.cue_grid_widget = QWidget()
        self.cue_grid = QGridLayout(self.cue_grid_widget)
        self.cue_grid.setContentsMargins(0, 2, 0, 2)
        self.cue_grid.setSpacing(8)
        for col in range(self._cue_grid_cols):
            self.cue_grid.setColumnStretch(col, 1)
        cue_vbox.addWidget(self.cue_grid_widget)
        cue_vbox.addStretch(1)
        self.scenes_left_splitter.addWidget(wrap_scroll(cue_box))

        # Живой 2D мини-канвас прямо на вкладке «Сцены»
        self.mini_2d_card, mini_2d_vbox = card("2D превью зала (Live)", "реакция пушек в реальном времени")
        self.mini_canvas_2d = MiniStage2DWidget(self.venue, self.canvas.stage_scene, self.mini_2d_card)
        mini_2d_vbox.addWidget(self.mini_canvas_2d, stretch=1)
        self.scenes_left_splitter.addWidget(self.mini_2d_card)
        self.scenes_left_splitter.setStretchFactor(0, 3)
        self.scenes_left_splitter.setStretchFactor(1, 2)
        self.scenes_left_splitter.setSizes([380, 220])
        self.scenes_splitter.addWidget(self.scenes_left_splitter)

        # Правая колонка: живой пульт эффектов (карточки без визуального шума)
        pad_widget = QWidget()
        pad_col = QVBoxLayout(pad_widget)
        pad_col.setContentsMargins(2, 0, 2, 0)
        pad_col.setSpacing(10)

        master_card, master_vbox = card("Быстрый пульт", "Ctrl+клик — клавиша")
        core_row = QHBoxLayout()
        core_row.setSpacing(8)
        self.init_btn = QPushButton("INIT")
        self.init_btn.setMinimumHeight(44)
        self.init_btn.setCheckable(True)
        set_variant(self.init_btn, "danger")
        self.init_btn.setToolTip("INIT: ВКЛ — центр и диммер 0%, ВЫКЛ — вернуть диммер 100% (Ctrl+клик — клавиша)")
        self.init_btn.toggled.connect(self._on_init_toggled)
        self._register_hotkey_button(self.init_btn, "init", "INIT")

        self.shutter_toggle_btn = QPushButton("Затвор: ОТКРЫТ")
        self.shutter_toggle_btn.setMinimumHeight(44)
        self.shutter_toggle_btn.setCheckable(True)
        self.shutter_toggle_btn.setChecked(True)
        set_variant(self.shutter_toggle_btn, "success")
        self.shutter_toggle_btn.setToolTip("Затвор открыт / закрыт без сброса строба и цвета (Ctrl+клик — клавиша)")
        self.shutter_toggle_btn.toggled.connect(self._on_shutter_toggled)
        self._register_hotkey_button(self.shutter_toggle_btn, "shutter", "Затвор: ОТКРЫТ")

        self.flash_btn = QPushButton("FLASH")
        self.flash_btn.setMinimumHeight(44)
        self.flash_btn.setCheckable(True)
        set_variant(self.flash_btn, "warn")
        self.flash_btn.setToolTip("Синхронный стробоскоп на всех пушках (Ctrl+клик — клавиша)")
        self.flash_btn.toggled.connect(self._on_flash_toggled)
        self._register_hotkey_button(self.flash_btn, "flash", "FLASH")

        core_row.addWidget(self.init_btn)
        core_row.addWidget(self.shutter_toggle_btn)
        core_row.addWidget(self.flash_btn)
        master_vbox.addLayout(core_row)

        self.laser_circle_btn = QPushButton("Лазер: Синий круг (центр)")
        self.laser_circle_btn.setMinimumHeight(42)
        self.laser_circle_btn.setCheckable(True)
        set_variant(self.laser_circle_btn, "laser")
        self.laser_circle_btn.setToolTip("Вкл/Выкл синий круг лазера с высоты 10 м в центр танцпола (Ctrl+клик — клавиша)")
        self.laser_circle_btn.toggled.connect(self._on_laser_circle_toggled)
        self._register_hotkey_button(self.laser_circle_btn, "laser_circle", "Лазер: Синий круг (центр)")
        master_vbox.addWidget(self.laser_circle_btn)
        pad_col.addWidget(master_card)

        # Карточка диммера
        dim_card, dim_vbox = card("Диммер пушек")
        dim_slider_row = QHBoxLayout()
        self.sc_dimmer_slider = QSlider(Qt.Orientation.Horizontal)
        self.sc_dimmer_slider.setRange(0, 255)
        self.sc_dimmer_slider.setValue(255)
        self.sc_dimmer_val_lbl = QLabel("100%")
        self.sc_dimmer_val_lbl.setMinimumWidth(42)
        self.sc_dimmer_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.sc_dimmer_val_lbl.setProperty("dim", True)
        self.sc_dimmer_val_lbl.setProperty("mono", True)
        self.sc_dimmer_slider.valueChanged.connect(self._on_dimmer_changed)
        dim_slider_row.addWidget(self.sc_dimmer_slider, 1)
        dim_slider_row.addWidget(self.sc_dimmer_val_lbl)
        dim_vbox.addLayout(dim_slider_row)

        dim_presets_row = QHBoxLayout()
        dim_presets_row.setSpacing(6)
        for lbl, val in (("0%", 0), ("50%", 128), ("100%", 255)):
            b = QPushButton(lbl)
            b.setMinimumHeight(34)
            b.clicked.connect(lambda _=False, v=val: self._set_dimmer_all(v))
            self._register_hotkey_button(b, f"dim:{val}", lbl)
            dim_presets_row.addWidget(b)
        dim_vbox.addLayout(dim_presets_row)
        pad_col.addWidget(dim_card)

        # Карточка цветов (матовые ColorChip без радужной пестроты)
        col_card, col_vbox = card("Цвета", "повторный клик — белый")
        col_grid = QGridLayout()
        col_grid.setSpacing(6)
        for idx, (cname, hex_code) in enumerate(COLOR_HEX.items()):
            label = cname.capitalize()
            b = ColorChip(label, hex_code, checkable=(cname != "white"))
            if cname != "white":
                b.clicked.connect(lambda checked, c=cname, h=hex_code: self._on_color_toggle(c, h, checked))
                self._color_toggle_btns.append((cname, b))
            else:
                b.clicked.connect(lambda _=False, c=cname, h=hex_code: self._on_color_clicked(c, h))
            self._register_hotkey_button(b, f"color:{cname}", label)
            col_grid.addWidget(b, idx // 4, idx % 4)
        col_vbox.addLayout(col_grid)
        pad_col.addWidget(col_card)

        # Карточка оптики: гобо, призма, фокус
        lens_card, lens_v = card("Гобо, призма и фокус")
        gobo_row = QHBoxLayout()
        gobo_row.setSpacing(6)
        self._gobo_toggle_btns: list[tuple[int, QPushButton]] = []
        for lbl, val in (("Узор 1", 10), ("Узор 2", 24), ("Узор 3", 38), ("Узор 4", 52), ("Вращ.", 191)):
            b = QPushButton(lbl)
            b.setCheckable(True)
            b.setMinimumHeight(32)
            b.clicked.connect(lambda checked, v=val, btn=b: self._on_gobo_toggle(v, checked, btn))
            self._register_hotkey_button(b, f"gobo:{val}", lbl)
            gobo_row.addWidget(b)
            self._gobo_toggle_btns.append((val, b))
        lens_v.addLayout(gobo_row)

        prism_row = QHBoxLayout()
        prism_row.setSpacing(6)
        self._prism_toggle_btns: list[tuple[int, QPushButton]] = []
        for lbl, val in (("Призма", 143), ("Призма + вращение", 200)):
            b = QPushButton(lbl)
            b.setCheckable(True)
            b.setMinimumHeight(32)
            b.clicked.connect(lambda checked, v=val, btn=b: self._on_prism_toggle(v, checked, btn))
            self._register_hotkey_button(b, f"prism:{val}", lbl)
            prism_row.addWidget(b)
            self._prism_toggle_btns.append((val, b))
        lens_v.addLayout(prism_row)

        foc_row = QHBoxLayout()
        foc_lbl = QLabel("Фокус:")
        foc_lbl.setProperty("dim", True)
        foc_row.addWidget(foc_lbl)
        self.sc_focus_slider = QSlider(Qt.Orientation.Horizontal)
        self.sc_focus_slider.setRange(0, 255)
        self.sc_focus_slider.setValue(127)
        self.sc_focus_val_lbl = QLabel("50%")
        self.sc_focus_val_lbl.setMinimumWidth(42)
        self.sc_focus_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.sc_focus_val_lbl.setProperty("dim", True)
        self.sc_focus_val_lbl.setProperty("mono", True)
        self.sc_focus_slider.valueChanged.connect(self._on_sc_focus_changed)
        foc_row.addWidget(self.sc_focus_slider, 1)
        foc_row.addWidget(self.sc_focus_val_lbl)
        lens_v.addLayout(foc_row)
        pad_col.addWidget(lens_card)

        # Строка управления газоразрядными лампами
        lamp_card, lamp_card_v = card("Питание ламп", "импульс 5 с")
        sc_lamp_row = QHBoxLayout()
        sc_lamp_row.setSpacing(6)
        for lbl, act in (("Лампы ON", "on"), ("Лампы OFF", "off"), ("Сброс голов", "reset")):
            b = QPushButton(lbl)
            b.setMinimumHeight(34)
            b.clicked.connect(lambda _=False, a=act: self.pulse_lamps(a, confirm=True))
            sc_lamp_row.addWidget(b)
        lamp_card_v.addLayout(sc_lamp_row)
        pad_col.addWidget(lamp_card)
        pad_col.addStretch(1)

        self.scenes_splitter.addWidget(wrap_scroll(pad_widget))
        self.scenes_splitter.setStretchFactor(0, 3)
        self.scenes_splitter.setStretchFactor(1, 2)
        sc_root.addWidget(self.scenes_splitter, stretch=1)

        self.audio_panel = AudioPanel(self.audio_reactor, self)
        self.audio_panel.activeChanged.connect(self._on_audio_active_changed)
        self.audio_panel.settingsChanged.connect(self._save_audio_settings)

        # === MAIN TAB 4: НАСТРОЙКИ (Зал, DMX-выход и управление списком сцен) ===
        settings_tab = self._build_settings_tab()

        # Вкладка «Сцены» — первая и главная
        self.main_tabs.addTab(scenes_tab, "Сцены")
        self.main_tabs.addTab(canvas_tab, "Канвас")
        self.main_tabs.addTab(self.audio_panel, "Аудио")
        self.main_tabs.addTab(settings_tab, "Настройки")
        self.main_tabs.currentChanged.connect(lambda _idx: self._update_target_badge())
        self.setCentralWidget(self.main_tabs)
        self._refresh_profile_combos()
        self._refresh_fixture_list()

    def _build_settings_tab(self) -> QWidget:
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(12)

        # Карточка 1: Зал и файлы
        venue_card, venue_v = card("Зал и конфигурация")
        size_row = QHBoxLayout()
        size_row.setSpacing(8)
        size_row.addWidget(QLabel("Размеры зала (м):"))
        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(2.0, 100.0)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setValue(self.venue.width_m)
        self.width_spin.valueChanged.connect(self._on_stage_size_changed)
        size_row.addWidget(self.width_spin)
        size_row.addWidget(QLabel("×"))
        self.depth_spin = QDoubleSpinBox()
        self.depth_spin.setRange(2.0, 100.0)
        self.depth_spin.setSingleStep(0.5)
        self.depth_spin.setValue(self.venue.depth_m)
        self.depth_spin.valueChanged.connect(self._on_stage_size_changed)
        size_row.addWidget(self.depth_spin)
        size_row.addStretch(1)
        venue_v.addLayout(size_row)

        files_row = QHBoxLayout()
        files_row.setSpacing(8)
        bg_btn = QPushButton("Фон зала...")
        bg_btn.clicked.connect(self._choose_background)
        save_btn = QPushButton("Сохранить зал")
        set_variant(save_btn, "primary")
        save_btn.clicked.connect(self._save_venue)
        load_btn = QPushButton("Открыть зал...")
        load_btn.clicked.connect(self._load_venue_dialog)
        cfg_dir_btn = QPushButton("Папка настроек")
        cfg_dir_btn.setToolTip(f"Открыть папку с venue.json, show.json, hotkeys.json ({self.venue_path.parent})")
        cfg_dir_btn.clicked.connect(self._open_config_dir)
        laser_test_btn = QPushButton("Лазер: тест CH 1–17...")
        laser_test_btn.setToolTip("Прямые ползунки 17 каналов лазера для проверки ширины, узоров и масштаба")
        laser_test_btn.clicked.connect(self._open_laser_channel_test)
        files_row.addWidget(bg_btn)
        files_row.addWidget(save_btn)
        files_row.addWidget(load_btn)
        files_row.addWidget(cfg_dir_btn)
        files_row.addWidget(laser_test_btn)
        files_row.addStretch(1)
        venue_v.addLayout(files_row)
        root.addWidget(venue_card)

        # Карточка 2: DMX-выход
        dmx_card, dmx_v = card("DMX-выход и интерфейс")
        drv_row = QHBoxLayout()
        drv_row.setSpacing(8)
        drv_row.addWidget(QLabel("Драйвер:"))
        self.driver_combo = QComboBox()
        self.driver_combo.addItems(["LsHard", "ArtNet", "DasHard", "Mock"])
        cur_drv = self.engine.driver.__class__.__name__.replace("Driver", "")
        if cur_drv in ("LsHard", "ArtNet", "DasHard", "Mock"):
            self.driver_combo.setCurrentText(cur_drv)
        self.driver_combo.currentTextChanged.connect(self._on_driver_selected)
        drv_row.addWidget(self.driver_combo)

        drv_row.addWidget(QLabel("Art-Net IP:"))
        self.artnet_ip_edit = QLineEdit(getattr(self.engine.driver, "host", "127.0.0.1"))
        self.artnet_ip_edit.setMaximumWidth(180)
        self.artnet_ip_edit.setToolTip("IP приёмника Art-Net (127.0.0.1 для QLC+ или IP сетевой ноды)")
        self.artnet_ip_edit.editingFinished.connect(self._on_driver_selected)
        drv_row.addWidget(self.artnet_ip_edit)
        drv_row.addStretch(1)
        dmx_v.addLayout(drv_row)
        root.addWidget(dmx_card)

        # Карточка 3: Управление списком сцен (перенесено из вкладки «Сцены»)
        cues_card, cues_v = card("Список сцен шоу", "добавление, импорт, экспорт, удаление")
        self.cue_list = QListWidget()
        self.cue_list.setMinimumHeight(140)
        self.cue_list.setMaximumHeight(260)
        self.cue_list.itemClicked.connect(self._on_cue_item_clicked)
        self.cue_list.itemActivated.connect(lambda _: self._trigger_cue_index(self.cue_list.currentRow()))
        cues_v.addWidget(self.cue_list)

        fade_row = QHBoxLayout()
        fade_row.setSpacing(8)
        f_lbl = QLabel("Плавность (с):")
        f_lbl.setProperty("dim", True)
        fade_row.addWidget(f_lbl)
        self.fade_spin = QDoubleSpinBox()
        self.fade_spin.setRange(0.0, 10.0)
        self.fade_spin.setSingleStep(0.1)
        self.fade_spin.setValue(0.35)
        fade_row.addWidget(self.fade_spin)
        h_lbl = QLabel("Длит. (с):")
        h_lbl.setProperty("dim", True)
        fade_row.addWidget(h_lbl)
        self.hold_spin = QDoubleSpinBox()
        self.hold_spin.setRange(0.5, 300.0)
        self.hold_spin.setSingleStep(1.0)
        self.hold_spin.setValue(6.0)
        fade_row.addWidget(self.hold_spin)
        fade_row.addStretch(1)
        cues_v.addLayout(fade_row)

        cue_btns1 = FlowLayout(spacing=6)
        save_static_btn = QPushButton("+ Снимок")
        save_static_btn.clicked.connect(self._save_static_cue)
        save_chase_btn = QPushButton("+ Чейз")
        save_chase_btn.clicked.connect(self._save_chase_cue)
        play_cue_btn = QPushButton("Пуск")
        play_cue_btn.setIcon(svg_icon("play", "#82e9b8", 14))
        set_variant(play_cue_btn, "action")
        play_cue_btn.clicked.connect(lambda: self._trigger_cue_index(self.cue_list.currentRow()))
        hotkey_btn = QPushButton("Клавиша...")
        hotkey_btn.clicked.connect(lambda: self._assign_cue_hotkey(self.cue_list.currentRow()))
        cue_btns1.addWidget(save_static_btn)
        cue_btns1.addWidget(save_chase_btn)
        cue_btns1.addWidget(play_cue_btn)
        cue_btns1.addWidget(hotkey_btn)
        cues_v.addLayout(cue_btns1)

        cue_btns2 = FlowLayout(spacing=6)
        del_cue_btn = QPushButton("Удалить")
        set_variant(del_cue_btn, "danger")
        del_cue_btn.clicked.connect(self._delete_cue)
        import_sl_btn = QPushButton("Импорт Sunlite...")
        import_sl_btn.clicked.connect(self._import_sunlite_dialog)
        export_btn = QPushButton("Экспорт .py...")
        export_btn.clicked.connect(self._export_script_dialog)
        cue_btns2.addWidget(del_cue_btn)
        cue_btns2.addWidget(import_sl_btn)
        cue_btns2.addWidget(export_btn)
        cues_v.addLayout(cue_btns2)
        root.addWidget(cues_card)

        root.addStretch(1)
        return wrap_scroll(content)

    def _u16_spin(self, val: int) -> QSpinBox:
        sp = QSpinBox()
        sp.setRange(0, U16_MAX)
        sp.setSingleStep(512)
        sp.setValue(val)
        sp.valueChanged.connect(self._apply_inspector)
        return sp

    def _sync_engine_fixtures(self) -> None:
        for fx in list(self.engine.fixtures()):
            self.engine.remove_fixture(fx.id)
        fx_map = {}
        for pl in self.venue.fixtures:
            fx = pl.create_fixture(
                self.profiles_dir,
                front_edge=self.venue.front_edge,
                venue_w=self.venue.width_m,
                venue_d=self.venue.depth_m,
            )
            self.engine.add_fixture(fx)
            fx_map[pl.id] = fx
        self.canvas.stage_scene.fixtures_map = fx_map
        if "rgbw_1" in fx_map and not (hasattr(self, "laser_circle_btn") and self.laser_circle_btn.isChecked()):
            self._on_laser_circle_toggled(False)
        self.canvas.stage_scene.update()

    def _refresh_fixture_list(self) -> None:
        self.fixture_list.blockSignals(True)
        self.fixture_list.clear()
        for pl in self.venue.fixtures:
            ico = svg_icon("arrow-down" if pl.mount == "floor" else "arrow-up", TEXT_DIM, 13)
            item = QListWidgetItem(ico, f"{pl.name}  [DMX {pl.start_address} · {pl.group}]")
            item.setData(Qt.ItemDataRole.UserRole, pl.id)
            self.fixture_list.addItem(item)
        if self.venue.fixtures and self.fixture_list.currentRow() < 0:
            self.fixture_list.setCurrentRow(0)
            self._load_inspector(self.venue.fixtures[0])
        self.fixture_list.blockSignals(False)
        self._update_target_badge()

    def _set_canvas_view_mode(self, is_3d: bool) -> None:
        self.canvas_stack.setCurrentIndex(0 if is_3d else 1)
        self.view_3d_btn.blockSignals(True)
        self.view_2d_btn.blockSignals(True)
        self.view_3d_btn.setChecked(is_3d)
        self.view_2d_btn.setChecked(not is_3d)
        self.view_3d_btn.blockSignals(False)
        self.view_2d_btn.blockSignals(False)
        self.reset_view_btn.setText("Вид оператора" if is_3d else "Вписать план")
        if is_3d:
            self.canvas_3d.update()
        else:
            self.canvas.fit_stage()

    def _zoom_active_canvas(self, factor: float) -> None:
        if self.canvas_stack.currentIndex() == 0:
            self.canvas_3d.zoom_by(factor)
        else:
            self.canvas.zoom_by(factor)

    def _reset_active_canvas_view(self) -> None:
        if self.canvas_stack.currentIndex() == 0:
            self.canvas_3d.reset_operator_view()
        else:
            self.canvas._user_zoomed = False
            self.canvas.fit_stage()

    def _on_3d_fixture_clicked(self, fid: object) -> None:
        target_id = fid if isinstance(fid, str) else None
        self.canvas.select_fixture_id(target_id)
        self._on_canvas_selection(self.canvas.selected_ids())
        self.canvas_3d.update()

    def _on_sc_focus_changed(self, val: int) -> None:
        if hasattr(self, "sc_focus_val_lbl"):
            self.sc_focus_val_lbl.setText(f"{round(val * 100 / 255)}%")
        self.focus_spin.setValue(val)

    def _sync_active_cue_pads(self) -> None:
        if not hasattr(self, "cue_grid"):
            return
        for i in range(self.cue_grid.count()):
            item = self.cue_grid.itemAt(i)
            w = item.widget() if item is not None else None
            if isinstance(w, QPushButton):
                c_idx = w.property("cue_idx")
                w.blockSignals(True)
                w.setChecked(self._active_cue_idx is not None and c_idx == self._active_cue_idx)
                w.blockSignals(False)

    def _set_cue_filter_mode(self, mode: str) -> None:
        self._cue_filter_mode = mode
        for mid, btn in getattr(self, "_cue_filter_btns", {}).items():
            btn.blockSignals(True)
            btn.setChecked(mid == mode)
            btn.blockSignals(False)
        self._rebuild_cue_pads()

    def _rebuild_cue_pads(self) -> None:
        if not hasattr(self, "cue_grid"):
            return
        while self.cue_grid.count():
            item = self.cue_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        query = self.cue_search_edit.text().strip().lower() if hasattr(self, "cue_search_edit") else ""
        mode = getattr(self, "_cue_filter_mode", "all")
        cols = max(1, int(getattr(self, "_cue_grid_cols", 3)))
        for c in range(4):
            self.cue_grid.setColumnStretch(c, 1 if c < cols else 0)
        shown = 0
        for idx, cue in enumerate(self.show_book.cues):
            if mode == "static" and cue.kind == "chase":
                continue
            if mode == "chase" and cue.kind != "chase":
                continue
            if mode == "hotkey" and not cue.hotkey:
                continue
            short = re.sub(r"^[^\wА-Яа-яЁё\[+-]+\s*", "", cue.name.removeprefix("SL: "))
            if query and query not in short.lower() and query not in cue.hotkey.lower():
                continue
            hk = f"[{cue.hotkey.upper()}]  " if cue.hotkey else ""
            btn = QPushButton(f"{hk}{short}")
            btn.setObjectName("pad")
            btn.setCheckable(True)
            btn.setChecked(self._active_cue_idx == idx)
            btn.setProperty("hasHotkey", bool(cue.hotkey))
            btn.setProperty("cueKind", cue.kind)
            btn.setMinimumSize(0, 46)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            kind_ru = "Чейз" if cue.kind == "chase" else f"Сцена ({len(cue.states)} пр.)"
            hk_tip = f" · клавиша [{cue.hotkey.upper()}]" if cue.hotkey else " · Ctrl+клик — назначить клавишу"
            btn.setToolTip(f"{short} — {kind_ru}, fade {cue.fade_time:.1f} с{hk_tip}")
            btn.setProperty("cue_idx", idx)
            btn.installEventFilter(self)
            btn.clicked.connect(lambda _=False, i=idx: self._trigger_cue_index(i))
            self.cue_grid.addWidget(btn, shown // cols, shown % cols)
            shown += 1

        if shown == 0:
            empty = QLabel("Сцены по фильтру не найдены")
            empty.setProperty("dim", True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(64)
            self.cue_grid.addWidget(empty, 0, 0, 1, cols)

        if hasattr(self, "cue_count_lbl"):
            total = len(self.show_book.cues)
            self.cue_count_lbl.setText(f"{shown}/{total}" if shown != total else str(total))

    def _refresh_cue_list(self) -> None:
        self.cue_list.clear()
        for cue in self.show_book.cues:
            tag = "Chase" if cue.kind == "chase" else f"{len(cue.states)}пр"
            hk = f"[{cue.hotkey.upper()}] " if cue.hotkey else ""
            clean_name = re.sub(r"^[^\wА-Яа-яЁё\[+-]+\s*", "", cue.name)
            self.cue_list.addItem(f"{hk}{clean_name} ({tag})")

        self._rebuild_cue_pads()
        self._rebuild_cue_shortcuts()
        self._refresh_status_pills()

    def _on_cue_grid_clicked(self, idx: int) -> None:
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            self._assign_cue_hotkey(idx)
        else:
            self._trigger_cue_index(idx)

    def _on_cue_item_clicked(self, item: QListWidgetItem) -> None:
        row = self.cue_list.row(item)
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            self._assign_cue_hotkey(row)

    def _assign_cue_hotkey(self, row: int) -> None:
        if not (0 <= row < len(self.show_book.cues)):
            return
        cue = self.show_book.cues[row]
        text, ok = QInputDialog.getText(
            self,
            "Горячая клавиша (как в Sunlite)",
            f"Клавиша для «{cue.name}» (1..9, A..Z; пусто — убрать):",
            text=cue.hotkey.upper(),
        )
        if not ok:
            return
        key = text.strip().lower()[:1]
        if key:
            for other in self.show_book.cues:
                if other is not cue and other.hotkey.lower() == key:
                    other.hotkey = ""
            for bid in list(self._button_hotkeys):
                if self._button_hotkeys[bid] == key:
                    del self._button_hotkeys[bid]
            self._save_button_hotkeys()
        cue.hotkey = key
        self.show_book.save(self.show_path)
        self._refresh_cue_list()
        self.cue_list.setCurrentRow(row)
        msg = f"Клавиша [{key.upper()}] назначена на «{cue.name}»." if key else f"Клавиша снята с «{cue.name}»."
        self._update_status(msg)

    def _current_placement(self) -> FixturePlacement | None:
        row = self.fixture_list.currentRow()
        if 0 <= row < len(self.venue.fixtures):
            return self.venue.fixtures[row]
        return None

    def _target_placements(self) -> list[FixturePlacement]:
        sel = set(self.canvas.selected_ids())
        if sel:
            return [p for p in self.venue.fixtures if p.id in sel]
        pf = self.canvas.stage_scene.profile_filter
        visible = [p for p in self.venue.fixtures if (pf is None or p.profile_file == pf)]
        on_scenes_tab = hasattr(self, "main_tabs") and self.main_tabs.currentIndex() == 0
        if on_scenes_tab:
            return visible
        if self.canvas.setup_mode:
            cur = self._current_placement()
            return [cur] if (cur and (pf is None or cur.profile_file == pf)) else []
        grp = self.group_combo.currentText()
        if grp == "all":
            return visible
        if grp == "selected":
            cur = self._current_placement()
            return [cur] if cur else []
        return [p for p in visible if p.group == grp]

    def _refresh_profile_combos(self) -> None:
        profs = self._available_profiles()
        cur_prof = self.profile_combo.currentText() if hasattr(self, "profile_combo") else ""
        cur_filter = self.profile_filter_combo.currentData() if hasattr(self, "profile_filter_combo") else None

        if hasattr(self, "profile_combo"):
            self.profile_combo.blockSignals(True)
            self.profile_combo.clear()
            self.profile_combo.addItems(profs)
            if cur_prof in profs:
                self.profile_combo.setCurrentText(cur_prof)
            self.profile_combo.blockSignals(False)

        labels: list[tuple[str | None, str]] = [(None, "ALL (Все пушки)")]
        active_profs = [
            f
            for f in profs
            if f != "rgbw_moving_head_17ch.json"
            and (not self.venue.fixtures or any(pl.profile_file == f for pl in self.venue.fixtures))
        ]
        for fname in active_profs:
            label = fname.removesuffix(".json")
            try:
                raw = json.loads((self.profiles_dir / fname).read_text(encoding="utf-8"))
                label = str(raw.get("name") or label)
            except Exception:
                pass
            labels.append((fname, label))

        if hasattr(self, "profile_filter_combo"):
            self.profile_filter_combo.blockSignals(True)
            self.profile_filter_combo.clear()
            for fname, label in labels:
                self.profile_filter_combo.addItem(label, fname)
            idx = self.profile_filter_combo.findData(cur_filter)
            self.profile_filter_combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.profile_filter_combo.blockSignals(False)

        if hasattr(self, "sunlite_profile_bar"):
            while self.sunlite_profile_bar.count():
                item = self.sunlite_profile_bar.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            self.sunlite_profile_buttons = []
            for fname, label in labels:
                short = "Все пушки" if fname is None else label.split("(")[0].strip()[:20]
                btn = QPushButton(short)
                btn.setCheckable(True)
                btn.setChecked(fname == cur_filter)
                btn.setMinimumHeight(30)
                set_variant(btn, "segment")
                btn.clicked.connect(lambda _=False, f=fname: self._select_profile_page(f))
                self.sunlite_profile_bar.addWidget(btn)
                self.sunlite_profile_buttons.append((fname, btn))

    def _select_profile_page(self, pf: str | None) -> None:
        idx = self.profile_filter_combo.findData(pf)
        self.profile_filter_combo.setCurrentIndex(idx if idx >= 0 else 0)

    def _sync_sunlite_profile_buttons(self, pf: str | None) -> None:
        for fname, btn in getattr(self, "sunlite_profile_buttons", []):
            btn.blockSignals(True)
            btn.setChecked(fname == pf)
            btn.blockSignals(False)

    def _on_profile_filter_changed(self) -> None:
        pf = self.profile_filter_combo.currentData()
        self.canvas.set_profile_filter(pf)
        self.canvas_3d.update()
        self._sync_sunlite_profile_buttons(pf)
        self._update_target_badge()
        if pf:
            self._update_status(f"Профиль: {self.profile_filter_combo.currentText()}")
        else:
            self._update_status("Профиль: Все пушки.")

    def _slugify_profile(self, name: str) -> str:
        slug = re.sub(r"[^0-9a-zA-Zа-яА-ЯёЁ_-]+", "_", name.strip()).strip("_").lower()
        return f"{slug or 'profile'}.json"

    def _add_profile(self) -> None:
        base_file = self.profile_combo.currentText() or "generic_beam_16ch.json"
        text, ok = QInputDialog.getText(
            self,
            "Новый профиль пушки",
            f"Название нового профиля (на основе {base_file}):",
            text="New Beam 16ch",
        )
        if not ok or not text.strip():
            return
        new_name = text.strip()
        new_fname = self._slugify_profile(new_name)
        dst = self.profiles_dir / new_fname
        if dst.exists():
            QMessageBox.warning(self, "Профиль уже есть", f"Файл {new_fname} уже существует.")
            return
        src = self.profiles_dir / base_file
        raw = json.loads(src.read_text(encoding="utf-8")) if src.is_file() else {
            "name": new_name,
            "channel_count": 16,
            "channels": {"pan": 1, "tilt": 2, "dimmer": 8, "shutter": 7},
            "shutter_open": 255,
            "shutter_closed": 0,
            "strobe_min": 16,
            "strobe_max": 240,
            "colors": {"white": 0},
        }
        raw["name"] = new_name
        atomic_write_text(dst, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
        self._refresh_profile_combos()
        self.profile_combo.setCurrentText(new_fname)
        self._update_status(f"Создан профиль «{new_name}» ({new_fname}).")

    def _rename_profile(self) -> None:
        old_fname = self.profile_combo.currentText()
        old_path = self.profiles_dir / old_fname
        if not old_fname or not old_path.is_file():
            return
        raw = json.loads(old_path.read_text(encoding="utf-8"))
        text, ok = QInputDialog.getText(
            self,
            "Переименовать профиль",
            "Новое название профиля:",
            text=str(raw.get("name", old_fname.removesuffix(".json"))),
        )
        if not ok or not text.strip():
            return
        new_name = text.strip()
        new_fname = self._slugify_profile(new_name)
        new_path = self.profiles_dir / new_fname
        if new_fname != old_fname and new_path.exists():
            QMessageBox.warning(self, "Имя занято", f"Профиль {new_fname} уже существует.")
            return
        raw["name"] = new_name
        atomic_write_text(new_path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
        if new_fname != old_fname:
            old_path.unlink(missing_ok=True)
            for pl in self.venue.fixtures:
                if pl.profile_file == old_fname:
                    pl.profile_file = new_fname
            if self.canvas.stage_scene.profile_filter == old_fname:
                self.canvas.stage_scene.profile_filter = new_fname
        self._refresh_profile_combos()
        self.profile_combo.blockSignals(True)
        self.profile_combo.setCurrentText(new_fname)
        self.profile_combo.blockSignals(False)
        self._sync_engine_fixtures()
        self._refresh_fixture_list()
        self._update_status(f"Профиль переименован в «{new_name}» ({new_fname}).")

    def _load_inspector(self, pl: FixturePlacement) -> None:
        self._syncing_inspector = True
        self.name_edit.setText(pl.name)
        self.profile_combo.setCurrentText(pl.profile_file)
        self.addr_spin.setValue(pl.start_address)
        self.fx_group_combo.setCurrentText(pl.group)
        m_idx = self.mount_combo.findData(pl.mount)
        self.mount_combo.setCurrentIndex(m_idx if m_idx >= 0 else 0)
        self.height_spin.setValue(pl.effective_height_m())
        self.inv_pan_cb.setChecked(pl.invert_pan)
        self.inv_tilt_cb.setChecked(pl.invert_tilt)
        self.pan_min_spin.setValue(pl.pan_min)
        self.pan_max_spin.setValue(pl.pan_max)
        self.tilt_min_spin.setValue(pl.tilt_min)
        self.tilt_max_spin.setValue(pl.tilt_max)
        fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
        if fx is not None:
            self.dimmer_slider.setValue(fx.dimmer)
        self._syncing_inspector = False

    def _on_mount_changed(self) -> None:
        if self._syncing_inspector:
            return
        new_mount = str(self.mount_combo.currentData() or "truss")
        cur_h = self.height_spin.value()
        # Если высота стоит на дефолте другого типа монтажа — переключим на дефолт нового
        if new_mount == "floor" and abs(cur_h - 8.5) < 0.05:
            self._syncing_inspector = True
            self.height_spin.setValue(1.5)
            self._syncing_inspector = False
        elif new_mount == "truss" and abs(cur_h - 1.5) < 0.05:
            self._syncing_inspector = True
            self.height_spin.setValue(8.5)
            self._syncing_inspector = False
        self._apply_inspector()

    def _apply_inspector(self) -> None:
        if self._syncing_inspector:
            return
        pl = self._current_placement()
        if pl is None:
            return
        old_addr = pl.start_address
        pl.name = self.name_edit.text().strip() or pl.name
        pl.profile_file = self.profile_combo.currentText()
        pl.start_address = self.addr_spin.value()
        pl.group = self.fx_group_combo.currentText()
        pl.mount = str(self.mount_combo.currentData() or "truss")
        pl.z_m = round(float(self.height_spin.value()), 3)
        if pl.floor_cal is not None:
            pl.floor_cal.gun_h = pl.z_m
            pl.floor_cal.mount = pl.mount
        pl.invert_pan = self.inv_pan_cb.isChecked()
        pl.invert_tilt = self.inv_tilt_cb.isChecked()
        pl.pan_min = min(self.pan_min_spin.value(), self.pan_max_spin.value())
        pl.pan_max = max(self.pan_min_spin.value(), self.pan_max_spin.value())
        pl.tilt_min = min(self.tilt_min_spin.value(), self.tilt_max_spin.value())
        pl.tilt_max = max(self.tilt_min_spin.value(), self.tilt_max_spin.value())

        try:
            self._sync_engine_fixtures()
        except ValueError as exc:
            pl.start_address = old_addr
            self._syncing_inspector = True
            self.addr_spin.setValue(old_addr)
            self._syncing_inspector = False
            QMessageBox.warning(self, "Ошибка адреса DMX", str(exc))
            return

        row = self.fixture_list.currentRow()
        self._refresh_fixture_list()
        self.fixture_list.setCurrentRow(row)
        self.canvas.refresh_items()
        if hasattr(self, "canvas_3d"):
            self.canvas_3d.update()

    def _open_calibration(self) -> None:
        pl = self._current_placement()
        if pl is None:
            return
        fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
        if fx is None:
            return
        self._stop_motion()

        def preview_corner(u: float, v: float) -> None:
            self.canvas.stage_scene.calibration_marker = (u, v)
            pl.target_u, pl.target_v = u, v
            self.canvas.stage_scene.update()

        dlg = CalibrationDialog(
            pl,
            fx,
            preview_corner,
            self,
            venue_w=self.venue.width_m,
            venue_d=self.venue.depth_m,
        )
        if dlg.exec() and dlg.accepted_model is not None:
            m = dlg.accepted_model
            pl.apply_floor_calibration(m)
            pl.x_m = max(0.0, min(self.venue.width_m, round(m.stage_gun_x, 3)))
            pl.y_m = max(0.0, min(self.venue.depth_m, round(m.stage_gun_y, 3)))
            pl.sync_fixture_calibration_flags(fx)
            append_calibration_log(self.venue_path.parent / "calibration.log", pl.name, m)
            self.canvas.refresh_items()
        if hasattr(self, "canvas_3d"):
            self.canvas_3d.update()
        self.canvas.stage_scene.calibration_marker = None
        fx.clear_raw_override()
        apply_trajectory_or_ik(pl, fx, pl.target_u, pl.target_v, self.venue, time.monotonic())
        self.venue.save(self.venue_path)
        self.canvas.stage_scene.update()
        self.canvas_3d.update()
        st = pl.floor_cal.status if pl.floor_cal is not None else "UNRATED"
        self._update_status(f"Калибровка {pl.name} сохранена в {self.venue_path.name} (статус: {st}).")

    def _on_list_row_changed(self, row: int) -> None:
        if 0 <= row < len(self.venue.fixtures):
            pl = self.venue.fixtures[row]
            self._load_inspector(pl)
            self.canvas.select_fixture_id(pl.id)
            self.canvas_3d.update()

    def _on_canvas_selection(self, ids: list[str]) -> None:
        if not ids:
            self._update_target_badge()
            self._update_status("Выделение снято — команды идут на всю выбранную группу.")
            return
        for idx, pl in enumerate(self.venue.fixtures):
            if pl.id == ids[0]:
                self.fixture_list.blockSignals(True)
                self.fixture_list.setCurrentRow(idx)
                self.fixture_list.blockSignals(False)
                self._load_inspector(pl)
                break
        self._update_target_badge()
        self._update_status(f"Выделено приборов: {len(ids)} — команды действуют только на них (Esc/пустое место — снять).")

    def _on_fixture_moved(self, fid: str, xm: float, ym: float) -> None:
        self._update_status(f"{fid}: позиция ({xm:.2f} м, {ym:.2f} м)")

    def _on_tool_changed(self, idx: int) -> None:
        mode = str(self.tool_combo.itemData(idx))
        self.canvas.set_tool_mode(mode)
        self.canvas_3d.set_tool_mode(mode)
        self.mode_btn.blockSignals(True)
        self.mode_btn.setChecked(mode != "setup")
        self.mode_btn.blockSignals(False)
        self._update_target_badge()
        hints = {
            "setup": "Режим Setup: выбор пушек (в «2D План» — перетаскивание по схеме).",
            "spot": "Режим Follow Spot: зажми ЛКМ по танцполу (в 3D или 2D) — пушки сводят лучи в точку.",
            "draw": "Режим Кисть траектории: нарисуй линию на танцполе (в 3D или 2D) — пушки поведут лучи волной.",
        }
        self._update_status(hints.get(mode, ""))

    def _on_stage_size_changed(self) -> None:
        self.venue.width_m = self.width_spin.value()
        self.venue.depth_m = self.depth_spin.value()
        for pl in self.venue.fixtures:
            pl.x_m = min(pl.x_m, self.venue.width_m)
            pl.y_m = min(pl.y_m, self.venue.depth_m)
        self.canvas.rebuild_venue()

    def _choose_background(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выбрать схему зала", str(self.venue_path.parent), "Images (*.png *.jpg *.jpeg *.bmp)"
        )
        if file_path:
            self.venue.background_image = file_path
            self.canvas.rebuild_venue()

    def _save_venue(self) -> None:
        self.venue.save(self.venue_path)
        self._update_status(f"Зал сохранён: {self.venue_path}")

    def _load_venue_dialog(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Открыть venue.json", str(self.venue_path.parent), "JSON (*.json)"
        )
        if not file_path:
            return
        self.venue_path = Path(file_path)
        loaded = VenueConfig.load(self.venue_path)
        self.venue.name = loaded.name
        self.venue.width_m = loaded.width_m
        self.venue.depth_m = loaded.depth_m
        self.venue.background_image = loaded.background_image
        self.venue.fixtures = loaded.fixtures

        self.width_spin.blockSignals(True)
        self.depth_spin.blockSignals(True)
        self.width_spin.setValue(self.venue.width_m)
        self.depth_spin.setValue(self.venue.depth_m)
        self.width_spin.blockSignals(False)
        self.depth_spin.blockSignals(False)

        self._sync_engine_fixtures()
        self.canvas.rebuild_venue()
        self._refresh_fixture_list()
        self._update_status(f"Загружен зал: {self.venue_path}")

    def _add_fixture(self) -> None:
        used_end = max((p.start_address + 15 for p in self.venue.fixtures), default=0)
        next_addr = min(497, used_end + 1)
        idx = len(self.venue.fixtures) + 1
        pl = FixturePlacement(
            id=f"head_{idx}",
            name=f"Beam {idx}",
            profile_file=self._available_profiles()[0],
            start_address=next_addr,
            x_m=round(self.venue.width_m * 0.5, 2),
            y_m=0.5,
            group="left" if idx % 2 == 1 else "right",
        )
        self.venue.fixtures.append(pl)
        self._sync_engine_fixtures()
        self.canvas.rebuild_venue()
        self._refresh_fixture_list()
        self.fixture_list.setCurrentRow(len(self.venue.fixtures) - 1)

    def _remove_fixture(self) -> None:
        row = self.fixture_list.currentRow()
        if 0 <= row < len(self.venue.fixtures):
            removed = self.venue.fixtures.pop(row)
            self.engine.remove_fixture(removed.id)
            self._sync_engine_fixtures()
            self.canvas.rebuild_venue()
            self._refresh_fixture_list()

    def _on_aim_changed(self, u: float, v: float) -> None:
        self._stop_motion()
        self._last_spot_uv = (u, v)
        unreach = self._apply_spot_uv(u, v)
        msg = f"Follow Spot: u={u:.2f}, v={v:.2f} ({u * self.venue.width_m:.1f} м, {v * self.venue.depth_m:.1f} м)"
        if unreach:
            msg += f"  |  ⚠ Недостижимо ({len(unreach)}): {', '.join(unreach[:3])}"
        self._update_status(msg)

    def _reapply_spot_fan(self) -> None:
        if not self._live_path and self.cue_player.active_cue is None and not self.canvas.setup_mode:
            self._apply_spot_uv(*self._last_spot_uv)

    def _apply_spot_uv(self, u: float, v: float) -> list[str]:
        targets = [p for p in self._target_placements() if p.profile_file != "rgbw_moving_head_17ch.json"]
        offs = fan_offsets(len(targets), self.fan_spin.value())
        unreach: list[str] = []
        for pl, f_off in zip(targets, offs):
            fu = max(0.0, min(1.0, u + f_off))
            pl.target_u = fu
            pl.target_v = v
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.clear_raw_override()
                sol, reason, hold_s = pl.aim_uv_ik(
                    fu, v, self.venue.front_edge, self.venue.width_m, self.venue.depth_m,
                    fx.current_pan, fx.current_tilt,
                )
                if sol is None:
                    fx.blanked = True
                    unreach.append(f"{pl.name} [{reason}]")
                else:
                    if hold_s > 0.0:
                        fx.hold_blanking(hold_s)
                    else:
                        fx.blanked = False
                    fx.set_aim_u16(sol[0], sol[1])
        return unreach

    def _sync_active_paths_overlay(self) -> None:
        self.canvas.stage_scene.active_paths = [
            (list(t["points"]), bool(t["closed"]))  # type: ignore[arg-type]
            for t in self._motion_tracks
        ]
        self.canvas.stage_scene.update()

    def _on_path_drawn(self, points: list[PointUV]) -> None:
        targets = [p for p in self._target_placements() if p.profile_file != "rgbw_moving_head_17ch.json"]
        if not targets:
            return
        t_ids = [pl.id for pl in targets]
        t_set = set(t_ids)
        # Remove these fixtures from any previous track while keeping other groups' tracks running!
        kept: list[dict[str, object]] = []
        for tr in self._motion_tracks:
            rem = [fid for fid in tr["ids"] if fid not in t_set]  # type: ignore[union-attr]
            if rem:
                tr["ids"] = rem
                kept.append(tr)
        closed = self.closed_cb.isChecked()
        for pl in targets:
            fx_t = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx_t is not None:
                fx_t.clear_raw_override()
        dp_plans = build_dp_plans_for_points(
            targets,
            self.canvas.stage_scene.fixtures_map,
            points,
            closed=closed,
            bpm=self.bpm_spin.value(),
            size=self.size_spin.value(),
            fan=self.fan_spin.value(),
        )
        kept.append({
            "ids": t_ids,
            "points": list(points),
            "closed": closed,
            "bpm": self.bpm_spin.value(),
            "size": self.size_spin.value(),
            "phase_spread": self.phase_spin.value(),
            "fan": self.fan_spin.value(),
            "t0": time.monotonic(),
            "dp_plans": dp_plans,
        })
        self._motion_tracks = kept
        self._live_path = list(points)
        self._path_t0 = time.monotonic()
        self.canvas.stage_scene.drawn_points = list(points)
        self.canvas.stage_scene.path_closed = self.closed_cb.isChecked()
        self._sync_active_paths_overlay()
        self._update_status(
            f"Траектория для {len(t_ids)} пр. ({len(points)} т., BPM={self.bpm_spin.value():.0f}; всего путей: {len(self._motion_tracks)})"
        )

    def _on_closed_toggled(self, closed: bool) -> None:
        self.canvas.stage_scene.path_closed = closed
        if self._motion_tracks:
            self._motion_tracks[-1]["closed"] = closed
            self._sync_active_paths_overlay()
        else:
            self.canvas.stage_scene.update()

    def _stop_motion(self) -> None:
        sel = set(self.canvas.selected_ids())
        if sel and self._motion_tracks:
            kept: list[dict[str, object]] = []
            for tr in self._motion_tracks:
                rem = [fid for fid in tr["ids"] if fid not in sel]  # type: ignore[union-attr]
                if rem:
                    tr["ids"] = rem
                    kept.append(tr)
            self._motion_tracks = kept
            if not self._motion_tracks:
                self._live_path = []
                self.canvas.stage_scene.drawn_points = []
            self._sync_active_paths_overlay()
            return
        self._motion_tracks = []
        self._live_path = []
        self.cue_player.stop()
        self.canvas.stage_scene.drawn_points = []
        self._sync_active_paths_overlay()

    def _on_frame_tick(self) -> None:
        now = time.monotonic()
        speed_scale = self._process_audio_frame(now)
        if self.cue_player.active_cue is not None:
            self.cue_player.update(self.venue, self.canvas.stage_scene.fixtures_map, now, speed_scale=speed_scale)
        if self._motion_tracks:
            pl_by_id = {pl.id: pl for pl in self.venue.fixtures}
            for tr in self._motion_tracks:
                t_pls = [pl_by_id[fid] for fid in tr["ids"] if fid in pl_by_id]  # type: ignore[union-attr]
                if not t_pls:
                    continue
                elapsed_tr = now - float(tr["t0"])  # type: ignore[arg-type]
                bpm_tr = float(tr["bpm"])  # type: ignore[arg-type]
                phase_sp = float(tr["phase_spread"])  # type: ignore[arg-type]
                dp_plans = tr.get("dp_plans") or {}
                uvs = evaluate_path_targets(
                    tr["points"],  # type: ignore[arg-type]
                    len(t_pls),
                    elapsed_tr,
                    bpm=bpm_tr,
                    closed=bool(tr["closed"]),
                    size=float(tr["size"]),  # type: ignore[arg-type]
                    phase_spread=phase_sp,
                    fan=float(tr["fan"]),  # type: ignore[arg-type]
                )
                period_tr = max(0.2, 240.0 / max(5.0, bpm_tr))
                n_t = max(1, len(t_pls))
                for idx_pl, (pl, (u, v)) in enumerate(zip(t_pls, uvs)):
                    fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
                    if fx is None:
                        continue
                    plan = dp_plans.get(pl.id) if isinstance(dp_plans, dict) else None
                    frac = ((elapsed_tr / period_tr) - (idx_pl * phase_sp / n_t)) % 1.0
                    apply_trajectory_or_ik(pl, fx, u, v, self.venue, now, dp_plan=plan, dp_frac=frac)
        if self._lamp_pulse_until > now:
            rem = self._lamp_pulse_until - now
            if hasattr(self, "_sb_lamp_pill"):
                self._sb_lamp_pill.setText(f"Лампы: {rem:.1f} с")
                self._sb_lamp_pill.setVisible(True)
        elif self._lamp_pulse_until > 0.0:
            self._lamp_pulse_until = 0.0
            if hasattr(self, "_sb_lamp_pill"):
                self._sb_lamp_pill.setVisible(False)
            self._update_status(f"Импульс ламп ({self._lamp_pulse_label}) завершён — канал возвращён в Idle.")
        self.canvas.stage_scene.update()
        if self.canvas_3d.isVisible():
            self.canvas_3d.update()

    def _capture_fixture_states(self) -> dict[str, FixtureCueState]:
        # Pre-sample any active independent tracks into per-fixture motion keyframes (32 steps/cycle).
        sampled_motion: dict[str, tuple[list[list[float]], float]] = {}
        for tr in self._motion_tracks:
            ids: list[str] = list(tr["ids"])  # type: ignore[arg-type]
            pts: list[PointUV] = list(tr["points"])  # type: ignore[arg-type]
            if not ids or len(pts) < 2:
                continue
            bpm = max(5.0, float(tr["bpm"]))  # type: ignore[arg-type]
            period = 240.0 / bpm  # 4 beats = 1 full cycle in evaluate_path_targets
            n_steps = 32
            per_fx: dict[str, list[list[float]]] = {fid: [] for fid in ids}
            for s in range(n_steps):
                t_s = (s / n_steps) * period
                uvs = evaluate_path_targets(
                    pts,
                    len(ids),
                    t_s,
                    bpm=bpm,
                    closed=bool(tr["closed"]),
                    size=float(tr["size"]),  # type: ignore[arg-type]
                    phase_spread=float(tr["phase_spread"]),  # type: ignore[arg-type]
                    fan=float(tr["fan"]),  # type: ignore[arg-type]
                )
                for fid, (u, v) in zip(ids, uvs):
                    fx = self.canvas.stage_scene.fixtures_map.get(fid)
                    dim = float(fx.dimmer if fx is not None else 255)
                    per_fx[fid].append([u, v, dim])
            for fid, kf in per_fx.items():
                sampled_motion[fid] = (kf, period)

        states: dict[str, FixtureCueState] = {}
        for pl in self.venue.fixtures:
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            dim = fx.dimmer if fx is not None else 255
            shutter = fx.shutter if fx is not None else None
            cname = HEX_TO_COLOR.get(pl.beam_hex, "cyan")
            mot, per = sampled_motion.get(pl.id, ([], 4.0))
            states[pl.id] = FixtureCueState(
                u=pl.target_u,
                v=pl.target_v,
                dimmer=dim,
                color_name=cname,
                beam_hex=pl.beam_hex,
                shutter=shutter,
                gobo=fx.gobo if fx is not None else None,
                prism=fx.prism if fx is not None else None,
                prism_rot=fx.prism_rot if fx is not None else None,
                focus=fx.focus if fx is not None else None,
                speed=fx.speed if fx is not None else 0,
                motion=mot,
                motion_period=per,
            )
        return states

    def _save_static_cue(self, name: str | None = None) -> SceneCue | None:
        if name is None:
            default_name = f"Scene {len(self.show_book.cues) + 1}"
            text, ok = QInputDialog.getText(self, "Сохранить снимок сцены", "Название сцены:", text=default_name)
            if not ok or not text.strip():
                return None
            name = text.strip()
        cue = SceneCue(
            name=name,
            kind="static",
            fade_time=self.fade_spin.value(),
            hold_time=self.hold_spin.value(),
            group="all",
            states=self._capture_fixture_states(),
        )
        self.show_book.cues.append(cue)
        self.show_book.save(self.show_path)
        self._refresh_cue_list()
        self._update_status(f"Сохранён снимок «{cue.name}» в {self.show_path.name}")
        return cue

    def _save_chase_cue(self, name: str | None = None) -> SceneCue | None:
        pts = list(self._live_path or self.canvas.stage_scene.drawn_points)
        if len(pts) < 2:
            QMessageBox.information(self, "Нет траектории", "Сначала нарисуй кривую инструментом «Кисть траектории».")
            return None
        if name is None:
            default_name = f"Chase {len(self.show_book.cues) + 1}"
            text, ok = QInputDialog.getText(self, "Сохранить чейз", "Название анимации:", text=default_name)
            if not ok or not text.strip():
                return None
            name = text.strip()
        grp = self.group_combo.currentText()
        cue = SceneCue(
            name=name,
            kind="chase",
            fade_time=self.fade_spin.value(),
            hold_time=self.hold_spin.value(),
            group="all" if grp == "selected" else grp,
            states=self._capture_fixture_states(),
            points=pts,
            closed=self.closed_cb.isChecked(),
            bpm=self.bpm_spin.value(),
            size=self.size_spin.value(),
            phase_spread=self.phase_spin.value(),
            fan=self.fan_spin.value(),
        )
        self.show_book.cues.append(cue)
        self.show_book.save(self.show_path)
        self._refresh_cue_list()
        self._update_status(f"Сохранён чейз «{cue.name}» ({len(pts)} точек)")
        return cue

    def _trigger_cue_index(self, idx: int) -> None:
        if not (0 <= idx < len(self.show_book.cues)):
            return
        self._live_path = []
        cue = self.show_book.cues[idx]
        self.cue_list.setCurrentRow(idx)
        self.canvas.stage_scene.drawn_points = list(cue.points) if cue.kind == "chase" else []
        self.canvas.stage_scene.path_closed = cue.closed
        only_ids = set(self.canvas.selected_ids()) or None
        pf = self.canvas.stage_scene.profile_filter
        if only_ids is None and pf is not None:
            only_ids = {pl.id for pl in self.venue.fixtures if pl.profile_file == pf}
        if only_ids is None:
            self._motion_tracks = []
        else:
            kept: list[dict[str, object]] = []
            for tr in self._motion_tracks:
                rem = [fid for fid in tr["ids"] if fid not in only_ids]  # type: ignore[union-attr]
                if rem:
                    tr["ids"] = rem
                    kept.append(tr)
            self._motion_tracks = kept
        self._sync_active_paths_overlay()
        if hasattr(self, "init_btn") and self.init_btn.isChecked():
            self.init_btn.blockSignals(True)
            self.init_btn.setChecked(False)
            self.init_btn.blockSignals(False)
        self._active_cue_idx = idx
        self._sync_active_cue_pads()
        self._refresh_status_pills()
        self.cue_player.trigger(cue, self.venue, self.canvas.stage_scene.fixtures_map, time.monotonic(), only_ids=only_ids)
        self._reapply_live_pad_overrides(only_ids)
        self.canvas_3d.update()
        scope = f" ({len(only_ids)} выд.)" if only_ids else ""
        self._update_status(f"Запущена сцена «{cue.name}»{scope} (fade={cue.fade_time:.1f}s)")

    def _reapply_live_pad_overrides(self, only_ids: set[str] | None = None) -> None:
        """Keep operator-toggled Flash/Shutter, Gobo, Prism, and Laser active across scene switches."""
        targets = [
            pl for pl in self.venue.fixtures if only_ids is None or pl.id in only_ids
        ]
        fxs = [
            self.canvas.stage_scene.fixtures_map[pl.id]
            for pl in targets
            if pl.id in self.canvas.stage_scene.fixtures_map
        ]
        if hasattr(self, "shutter_toggle_btn") and not self.shutter_toggle_btn.isChecked():
            for fx in fxs:
                if fx.id != "rgbw_1":
                    fx.set_shutter_closed()
        elif hasattr(self, "flash_btn") and self.flash_btn.isChecked():
            pct = self.strobe_slider.value() if (hasattr(self, "strobe_slider") and self.strobe_slider.value() > 0) else 100
            for fx in fxs:
                if fx.id != "rgbw_1":
                    fx.set_strobe_percent(pct)
        elif hasattr(self, "strobe_slider") and self.strobe_slider.value() > 0:
            pct = self.strobe_slider.value()
            for fx in fxs:
                if fx.id != "rgbw_1":
                    fx.set_strobe_percent(pct)

        gobo_preset_map = {10: "gobo1", 24: "gobo2", 38: "gobo3", 52: "gobo4", 191: "rotate"}
        active_gobo = next((v for v, b in getattr(self, "_gobo_toggle_btns", []) if b.isChecked()), None)
        if active_gobo is not None:
            preset = gobo_preset_map.get(active_gobo, "gobo1")
            for fx in fxs:
                fx.set_gobo_preset(preset)
        elif hasattr(self, "gobo_spin") and self.gobo_spin.value() >= 0:
            gv = self.gobo_spin.value()
            for fx in fxs:
                fx._drop_extra_roles("gobo")
                fx.gobo = gv

        active_prism = next((v for v, b in getattr(self, "_prism_toggle_btns", []) if b.isChecked()), None)
        if active_prism is not None:
            mode = "spin" if active_prism >= 190 else "on"
            for fx in fxs:
                fx.set_prism_mode(mode)
        elif hasattr(self, "prism_spin") and self.prism_spin.value() >= 0:
            pv = self.prism_spin.value()
            for fx in fxs:
                fx._drop_extra_roles("prism")
                fx.prism = pv

        if hasattr(self, "laser_circle_btn") and self.laser_circle_btn.isChecked():
            self._on_laser_circle_toggled(True)
        if self._active_color is not None:
            cname, hex_code = self._active_color
            for pl in targets:
                if pl.id == "rgbw_1":
                    continue
                pl.beam_hex = hex_code
                fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
                if fx is not None:
                    try:
                        fx.set_color_name(cname)
                    except KeyError:
                        pass

    def _delete_cue(self) -> None:
        row = self.cue_list.currentRow()
        if 0 <= row < len(self.show_book.cues):
            removed = self.show_book.cues.pop(row)
            if self.cue_player.active_cue is removed:
                self.cue_player.stop()
                self._active_cue_idx = None
            elif self._active_cue_idx is not None and row < self._active_cue_idx:
                self._active_cue_idx -= 1
            self.show_book.save(self.show_path)
            self._refresh_cue_list()

    def _export_script_dialog(self) -> None:
        if not self.show_book.cues:
            QMessageBox.information(self, "Шоу пусто", "Добавь хотя бы одну сцену (+ Снимок или + Чейз кривой).")
            return
        out_file, _ = QFileDialog.getSaveFileName(
            self, "Экспортировать шоу как отдельный Python-скрипт", str(self.venue_path.parent / "my_light_show.py"),
            "Python Script (*.py)"
        )
        if not out_file:
            return
        saved = export_standalone_script(
            out_file,
            venue=self.venue,
            cues=self.show_book,
            profiles_dir=self.profiles_dir,
            smoothing=self.engine.smoothing,
        )
        self._update_status(f"Шоу экспортировано в автономный скрипт: {saved}")

    def _set_dimmer_all(self, val: int) -> None:
        self.dimmer_slider.setValue(val)
        if hasattr(self, "sc_dimmer_slider"):
            self.sc_dimmer_slider.blockSignals(True)
            self.sc_dimmer_slider.setValue(val)
            self.sc_dimmer_slider.blockSignals(False)
        self._on_dimmer_changed(val)

    def _on_dimmer_changed(self, val: int) -> None:
        if val > 0 and hasattr(self, "init_btn") and self.init_btn.isChecked():
            self.init_btn.blockSignals(True)
            self.init_btn.setChecked(False)
            self.init_btn.blockSignals(False)
        pct_txt = f"{round(val * 100 / 255)}%"
        for lbl in (getattr(self, "dimmer_val_lbl", None), getattr(self, "sc_dimmer_val_lbl", None)):
            if lbl is not None:
                lbl.setText(pct_txt)
        for sl in (self.dimmer_slider, getattr(self, "sc_dimmer_slider", None)):
            if sl is not None and sl.value() != val:
                sl.blockSignals(True)
                sl.setValue(val)
                sl.blockSignals(False)
        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                continue
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.dimmer = val
        self.canvas.stage_scene.update()
        self.canvas_3d.update()

    def _on_shutter_toggled(self, is_open: bool) -> None:
        for b in (getattr(self, "shutter_toggle_btn", None), getattr(self, "light_shutter_btn", None)):
            if b is not None:
                b.blockSignals(True)
                b.setChecked(is_open)
                b.setText("Затвор: ОТКРЫТ" if is_open else "Затвор: ЗАКРЫТ")
                b.blockSignals(False)
        self._update_hotkey_button_label("shutter")
        if is_open:
            self._on_shutter_open()
        else:
            self._on_shutter_closed()

    def _on_gobo_toggle(self, val: int, checked: bool, active_btn: QPushButton) -> None:
        for _v, b in self._gobo_toggle_btns:
            if b is not active_btn and b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
        self.gobo_spin.blockSignals(True)
        self.gobo_spin.setValue(val if checked else -1)
        self.gobo_spin.blockSignals(False)
        preset_map = {10: "gobo1", 24: "gobo2", 38: "gobo3", 52: "gobo4", 191: "rotate"}
        preset = preset_map.get(val, "gobo1") if checked else None
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.set_gobo_preset(preset)

    def _on_prism_toggle(self, val: int, checked: bool, active_btn: QPushButton) -> None:
        for _v, b in self._prism_toggle_btns:
            if b is not active_btn and b.isChecked():
                b.blockSignals(True)
                b.setChecked(False)
                b.blockSignals(False)
        self.prism_spin.blockSignals(True)
        self.prism_spin.setValue(val if checked else -1)
        self.prism_spin.blockSignals(False)
        mode = ("spin" if val >= 190 else "on") if checked else None
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.set_prism_mode(mode)

    def _on_init_toggled(self, active: bool) -> None:
        if active:
            self._on_sunlite_init()
        else:
            for sl in (getattr(self, "dimmer_slider", None), getattr(self, "sc_dimmer_slider", None)):
                if sl is not None:
                    sl.blockSignals(True)
                    sl.setValue(255)
                    sl.blockSignals(False)
            for lbl in (getattr(self, "dimmer_val_lbl", None), getattr(self, "sc_dimmer_val_lbl", None)):
                if lbl is not None:
                    lbl.setText("100%")
            for pl in self._target_placements():
                if pl.id == "rgbw_1":
                    continue
                fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
                if fx is not None:
                    fx.dimmer = 255
            self._reapply_live_pad_overrides()
            self.canvas.stage_scene.update()
            self._update_status("INIT снят — диммер 100% восстановлен.")

    def _on_sunlite_init(self) -> None:
        self._stop_motion()
        self._active_cue_idx = None
        self._sync_active_cue_pads()
        self._refresh_status_pills()
        if hasattr(self, "init_btn"):
            self.init_btn.blockSignals(True)
            self.init_btn.setChecked(True)
            self.init_btn.blockSignals(False)
        if hasattr(self, "flash_btn"):
            self.flash_btn.blockSignals(True)
            self.flash_btn.setChecked(False)
            self.flash_btn.blockSignals(False)
        self.strobe_slider.blockSignals(True)
        self.strobe_slider.setValue(0)
        self.strobe_slider.blockSignals(False)
        for _c, b in getattr(self, "_color_toggle_btns", []):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        for _v, b in getattr(self, "_gobo_toggle_btns", []):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        for _v, b in getattr(self, "_prism_toggle_btns", []):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        for b in (getattr(self, "shutter_toggle_btn", None), getattr(self, "light_shutter_btn", None)):
            if b is not None:
                b.blockSignals(True)
                b.setChecked(True)
                b.setText("Затвор: ОТКРЫТ")
                b.blockSignals(False)
        self._update_hotkey_button_label("shutter")
        for sl in (getattr(self, "dimmer_slider", None), getattr(self, "sc_dimmer_slider", None)):
            if sl is not None:
                sl.blockSignals(True)
                sl.setValue(0)
                sl.blockSignals(False)
        for lbl in (getattr(self, "dimmer_val_lbl", None), getattr(self, "sc_dimmer_val_lbl", None)):
            if lbl is not None:
                lbl.setText("0%")
        if hasattr(self, "strobe_val_lbl"):
            self.strobe_val_lbl.setText("0%")
        self._active_color = None
        if hasattr(self, "laser_circle_btn"):
            self.laser_circle_btn.blockSignals(True)
            self.laser_circle_btn.setChecked(False)
            self.laser_circle_btn.blockSignals(False)
        for sp in (getattr(self, "gobo_spin", None), getattr(self, "prism_spin", None)):
            if sp is not None:
                sp.blockSignals(True)
                sp.setValue(-1)
                sp.blockSignals(False)
        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                self._on_laser_circle_toggled(False)
                continue
            pl.target_u = 0.5
            pl.target_v = 0.5
            pl.beam_hex = COLOR_HEX["white"]
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.clear_raw_override()
                pan, tilt = pl.aim_uv_to_u16(
                    0.5, 0.5, self.venue.front_edge, self.venue.width_m, self.venue.depth_m,
                    round(fx.current_pan), round(fx.current_tilt),
                )
                fx.set_aim_u16(pan, tilt)
                fx.dimmer = 0
                fx.set_shutter_open()
                fx.set_gobo_preset(None)
                fx.set_prism_mode(None)
                fx.focus = None
                try:
                    fx.set_color_name("white")
                except KeyError:
                    pass
        self._update_status("INIT выполнен (центр, диммер 0%, затвор открыт, белый, без гобо/призмы).")

    def _on_flash_toggled(self, active: bool) -> None:
        pct = 100 if active else 0
        self.strobe_slider.setValue(pct)
        self._update_status("FLASH (мигание) ВКЛ." if active else "FLASH (мигание) ВЫКЛ.")

    def _on_laser_circle_toggled(self, active: bool) -> None:
        fx = self.canvas.stage_scene.fixtures_map.get("rgbw_1")
        if fx is None:
            return
        if active:
            fx.raw_wire_mode = True
            fx.blanked = False
            fx.dimmer = 255
            fx.shutter = None
            fx.rgbw = (255, 255, 255, 0)
            fx.extra_channels = {5: 0, 6: 0, 7: 43, 8: 85, 9: 127, 10: 20, 11: 0, 12: 0, 13: 0, 14: 0, 15: 0, 16: 0, 17: 0}
            fx.set_aim_u16(0.945327 * U16_MAX, 0.187655 * U16_MAX, snap=True)
            self._update_status("Лазер: Синий круг (центр) ВКЛ.")
        else:
            fx.clear_raw_override()
            fx.dimmer = 0
            fx.shutter = fx.profile.shutter_closed
            fx.rgbw = (0, 0, 0, 0)
            fx.set_aim_u16(0.0, 0.0, snap=True)
            self._update_status("Лазер: Синий круг ВЫКЛ.")

    def _open_laser_channel_test(self) -> None:
        fx = self.canvas.stage_scene.fixtures_map.get("rgbw_1")
        if fx is None:
            QMessageBox.information(self, "Лазер", "Прибор «Лазер» (rgbw_1) не найден в текущем зале.")
            return
        from PySide6.QtWidgets import QDialog

        blue_circle = {
            1: 242, 2: 48, 3: 0, 4: 10, 5: 0, 6: 0,
            7: 43, 8: 85, 9: 127, 10: 20, 11: 0, 12: 0,
            13: 0, 14: 0, 15: 0, 16: 0, 17: 0,
        }
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Лазер: тест каналов (DMX {fx.start_address}..{fx.start_address + 16})")
        dlg.resize(460, 620)
        root = QVBoxLayout(dlg)
        hint = QLabel("Сдвигай каналы 1–17 по одному, чтобы найти ширину, зум, X/Y и узоры. Стартовые значения — синий круг.")
        hint.setWordWrap(True)
        hint.setProperty("dim", True)
        root.addWidget(hint)

        sliders: dict[int, QSlider] = {}
        spins: dict[int, QSpinBox] = {}
        syncing = [False]

        def push_all() -> None:
            vals = {ch: int(spins[ch].value()) for ch in range(1, 18)}
            fx.raw_wire_mode = True
            fx.blanked = False
            fx.dimmer = 255
            fx.shutter = None
            fx.set_aim_u16(((vals[1] << 8) | vals[3]), ((vals[2] << 8) | vals[4]), snap=True)
            fx.extra_channels = vals

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        for ch in range(1, 18):
            lbl = QLabel(f"CH {ch:2d} (DMX {fx.start_address + ch - 1}):")
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 255)
            sp = QSpinBox()
            sp.setRange(0, 255)
            sp.setFixedWidth(56)
            init_v = blue_circle[ch]
            sl.setValue(init_v)
            sp.setValue(init_v)

            def _make_sync(c: int):
                def _on_sl(v: int) -> None:
                    if syncing[0]:
                        return
                    syncing[0] = True
                    spins[c].setValue(v)
                    syncing[0] = False
                    push_all()

                def _on_sp(v: int) -> None:
                    if syncing[0]:
                        return
                    syncing[0] = True
                    sliders[c].setValue(v)
                    syncing[0] = False
                    push_all()

                return _on_sl, _on_sp

            on_sl, on_sp = _make_sync(ch)
            sl.valueChanged.connect(on_sl)
            sp.valueChanged.connect(on_sp)
            sliders[ch] = sl
            spins[ch] = sp
            grid.addWidget(lbl, ch - 1, 0)
            grid.addWidget(sl, ch - 1, 1)
            grid.addWidget(sp, ch - 1, 2)
        root.addLayout(grid)

        def set_preset(preset: dict[int, int]) -> None:
            syncing[0] = True
            for ch in range(1, 18):
                v = int(preset.get(ch, 0))
                sliders[ch].setValue(v)
                spins[ch].setValue(v)
            syncing[0] = False
            push_all()

        def copy_values() -> None:
            nz = {ch: int(spins[ch].value()) for ch in range(1, 18) if spins[ch].value() > 0}
            QApplication.clipboard().setText(str(nz))
            self._update_status(f"Значения каналов лазера скопированы: {nz}")

        row = QHBoxLayout()
        preset_btn = QPushButton("Синий круг")
        set_variant(preset_btn, "primary")
        preset_btn.clicked.connect(lambda: set_preset(blue_circle))
        zero_btn = QPushButton("Всё в 0")
        set_variant(zero_btn, "danger")
        zero_btn.clicked.connect(lambda: set_preset({}))
        copy_btn = QPushButton("Копировать")
        copy_btn.clicked.connect(copy_values)
        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(dlg.accept)
        row.addWidget(preset_btn)
        row.addWidget(zero_btn)
        row.addWidget(copy_btn)
        row.addWidget(close_btn)
        root.addLayout(row)

        push_all()
        dlg.exec()

    def _on_shutter_open(self) -> None:
        pct = 0
        if hasattr(self, "flash_btn") and self.flash_btn.isChecked():
            pct = self.strobe_slider.value() if self.strobe_slider.value() > 0 else 100
            self.strobe_slider.blockSignals(True)
            self.strobe_slider.setValue(pct)
            self.strobe_slider.blockSignals(False)
        elif self.strobe_slider.value() > 0:
            pct = self.strobe_slider.value()

        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                continue
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                if pct > 0:
                    fx.set_strobe_percent(pct)
                else:
                    fx.set_shutter_open()
        self._update_status(f"Затвор открыт (строб {pct}%)." if pct > 0 else "Затвор открыт (ровный луч).")

    def _on_shutter_closed(self) -> None:
        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                continue
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.set_shutter_closed()
        self._update_status("Затвор закрыт (настройки строба и цвета сохранены).")

    def _on_strobe_changed(self, pct: int) -> None:
        if hasattr(self, "strobe_val_lbl"):
            self.strobe_val_lbl.setText(f"{pct}%")
        if hasattr(self, "shutter_toggle_btn") and not self.shutter_toggle_btn.isChecked():
            return
        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                continue
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.set_strobe_percent(pct)
        self.canvas_3d.update()

    def _import_sunlite_dialog(self) -> None:
        from tools.import_sunlite_scenes import import_sunlite_light_data

        folder = QFileDialog.getExistingDirectory(self, "Выбери папку Light_data от Sunlite Suite 2")
        if not folder:
            return
        try:
            cues = import_sunlite_light_data(folder, self.venue, self.profiles_dir)
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка импорта Sunlite", str(exc))
            return
        existing = {c.name for c in self.show_book.cues}
        added = 0
        for cue in cues:
            if cue.name not in existing:
                self.show_book.cues.append(cue)
                added += 1
        self.show_book.save(self.show_path)
        self._refresh_cue_list()
        self._update_status(f"Импортировано сцен из Sunlite: {added} (всего {len(self.show_book.cues)}).")

    def _on_optic_changed(self, attr: str, val: int) -> None:
        opt = None if val < 0 else val
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx._drop_extra_roles(attr)
                setattr(fx, attr, opt)
                if attr == "prism" and opt is None:
                    fx._drop_extra_roles("prism_rot")
                    fx.prism_rot = None

    def _on_xy_speed_changed(self, val: int) -> None:
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.speed = val

    def pulse_lamps(self, action: str, confirm: bool = True) -> int:
        targets = self._target_placements()
        ids = {pl.id for pl in targets} if targets else None
        titles = {"on": "РОЗЖИГ ЛАМП (ON)", "off": "ГАШЕНИЕ ЛАМП (OFF)", "reset": "СБРОС (RESET)"}
        label = titles.get(action, action)
        if confirm:
            scope = f"выбранных приборов ({len(ids)} шт.)" if ids else "всех приборов"
            ans = QMessageBox.question(
                self,
                label,
                f"Отправить 5-секундную команду «{label}» для {scope}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return 0
        now = time.monotonic()
        count = self.engine.trigger_lamp(action, fixture_ids=ids, now=now)
        if count > 0:
            self._lamp_pulse_label = f"{label}: {count} пушек"
            self._lamp_pulse_until = now + 5.0
            self._update_status(f"Запущен 5-секундный импульс {self._lamp_pulse_label}...")
        else:
            self._update_status("Среди выбранных приборов нет газоразрядных ламп.")
        return count

    def _on_driver_selected(self) -> None:
        choice = self.driver_combo.currentText()
        host = self.artnet_ip_edit.text().strip() or "127.0.0.1"
        try:
            if choice == "Mock":
                drv = MockDriver()
            elif choice == "LsHard":
                drv = LsHardDriver()
            elif choice == "DasHard":
                drv = DasHardDriver()
            else:
                drv = ArtNetDriver(host=host)
            self.engine.swap_driver(drv)
            self._refresh_status_pills()
            self._update_status(f"DMX-выход переключён на {drv.__class__.__name__}")
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка драйвера DMX", str(exc))
            cur_drv = self.engine.driver.__class__.__name__.replace("Driver", "")
            self.driver_combo.blockSignals(True)
            self.driver_combo.setCurrentText(cur_drv)
            self.driver_combo.blockSignals(False)

    def _sync_color_toggle_buttons(self, active_color: str | None) -> None:
        for c, b in getattr(self, "_color_toggle_btns", []):
            b.blockSignals(True)
            b.setChecked(active_color is not None and c == active_color)
            b.blockSignals(False)

    def _on_color_toggle(self, color_name: str, hex_code: str, checked: bool) -> None:
        if checked:
            self._on_color_clicked(color_name, hex_code)
        else:
            self._on_color_clicked("white", COLOR_HEX["white"])

    def _on_color_clicked(self, color_name: str, hex_code: str) -> None:
        if color_name == "white":
            self._active_color = None
            self._sync_color_toggle_buttons(None)
        else:
            self._active_color = (color_name, hex_code)
            self._sync_color_toggle_buttons(color_name)
        for pl in self._target_placements():
            if pl.id == "rgbw_1":
                continue
            pl.beam_hex = hex_code
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                try:
                    fx.set_color_name(color_name)
                except KeyError:
                    pass
        self.canvas.refresh_items()
        if hasattr(self, "canvas_3d"):
            self.canvas_3d.update()
        self.canvas_3d.update()

    def _on_master_changed(self, pct: int) -> None:
        if hasattr(self, "master_val_lbl"):
            self.master_val_lbl.setText(f"{pct}%")
        self._user_master_dimmer = pct / 100.0
        self.engine.master_dimmer = self._user_master_dimmer
        self.canvas.stage_scene.master_dimmer = self.engine.master_dimmer
        self.canvas.stage_scene.update()
        self.canvas_3d.update()

    def _open_config_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.venue_path.parent)))

    def _save_audio_settings(self) -> None:
        try:
            self.audio_reactor.settings.save(self.audio_path)
        except Exception:
            pass

    def _on_toolbar_audio_toggled(self, checked: bool) -> None:
        if hasattr(self, "audio_panel"):
            self.audio_panel.set_audio_active(checked)

    def _on_audio_active_changed(self, active: bool) -> None:
        self.audio_btn.blockSignals(True)
        self.audio_btn.setChecked(active)
        self.audio_btn.blockSignals(False)
        self._audio_last_beat_count = 0
        self._audio_last_strong_beat_count = 0
        if not active:
            self._release_audio_flash()
            self.engine.master_dimmer = self._user_master_dimmer
            self.canvas.stage_scene.master_dimmer = self._user_master_dimmer
            self.audio_btn.setText("Аудио")
            self.audio_btn.setIcon(svg_icon("audio", TEXT_DIM, 15))
            self._update_status("Аудиореакция выключена")
        else:
            self.audio_btn.setIcon(svg_icon("audio", ACCENT, 15))
            mode = "тест-бит 124 BPM" if self.audio_reactor.is_test_mode else "микрофон/вход"
            self._update_status(f"Аудиореакция включена ({mode})")

    def _release_audio_flash(self) -> None:
        if not self._audio_flash_active:
            return
        self._audio_flash_active = False
        self._audio_flash_until = 0.0
        if not (hasattr(self, "flash_btn") and self.flash_btn.isChecked()):
            for fx in self.canvas.stage_scene.fixtures_map.values():
                fx.strobe = 0

    def _process_audio_frame(self, now: float) -> float:
        if not self.audio_reactor.is_running:
            if hasattr(self, "audio_panel") and self.audio_panel.isVisible():
                self.audio_panel.update_visual(self.audio_reactor.snapshot())
            return 1.0

        frame = self.audio_reactor.snapshot()
        if hasattr(self, "audio_panel") and self.audio_panel.isVisible():
            self.audio_panel.update_visual(frame)

        bpm_txt = f"{frame.bpm:3.0f}" if frame.bpm > 0 else "---"
        dot = "●" if frame.beat_pulse > 0.35 else "○"
        self.audio_btn.setText(f"{dot} {bpm_txt} BPM")

        cfg = self.audio_reactor.settings
        speed_scale = 1.0
        if cfg.react_speed:
            if frame.is_silent:
                speed_scale = max(0.15, cfg.speed_min * 0.7)
            else:
                drive = min(1.0, 0.55 * frame.bass + 0.45 * frame.beat_pulse)
                speed_scale = cfg.speed_min + (cfg.speed_max - cfg.speed_min) * drive

        if cfg.react_dimmer and not self.engine.blackout:
            if frame.is_silent:
                eff = self._user_master_dimmer
            else:
                depth = max(0.0, min(0.9, cfg.dimmer_depth))
                punch = max(frame.beat_pulse, frame.bass)
                eff = self._user_master_dimmer * ((1.0 - depth) + depth * punch)
            self.engine.master_dimmer = eff
            self.canvas.stage_scene.master_dimmer = eff

        if frame.beat_count > self._audio_last_beat_count:
            self._audio_last_beat_count = frame.beat_count
            if cfg.react_color and (frame.beat_count % max(1, cfg.color_every_beats) == 0):
                palette = ("cyan", "blue", "magenta", "orange", "yellow", "green", "red", "white")
                cname = palette[self._audio_color_idx % len(palette)]
                self._audio_color_idx += 1
                self._apply_color(cname, COLOR_HEX[cname])
            if cfg.react_scene and len(self.show_book.cues) >= 2 and (frame.beat_count % max(1, cfg.scene_every_beats) == 0):
                nxt = ((self._active_cue_idx or 0) + 1) % len(self.show_book.cues)
                self._trigger_cue_index(nxt)

        if cfg.react_flash and not (hasattr(self, "flash_btn") and self.flash_btn.isChecked()):
            if frame.strong_beat_count > self._audio_last_strong_beat_count:
                self._audio_last_strong_beat_count = frame.strong_beat_count
                self._audio_flash_active = True
                self._audio_flash_until = now + 0.18
                for fx in self.canvas.stage_scene.fixtures_map.values():
                    fx.strobe = 220
            elif self._audio_flash_active and now >= self._audio_flash_until:
                self._release_audio_flash()
        elif self._audio_flash_active:
            self._release_audio_flash()

        return speed_scale

    def closeEvent(self, event) -> None:  # type: ignore[override]
        app = QApplication.instance()
        if isinstance(app, QApplication):
            try:
                app.focusChanged.disconnect(self._on_focus_changed)
            except (RuntimeError, TypeError):
                pass
        self.audio_reactor.stop()
        super().closeEvent(event)

    def _on_blackout_toggled(self, active: bool) -> None:
        self.engine.set_blackout(active)
        self.canvas.stage_scene.blackout = active
        self.canvas.stage_scene.update()
        self.canvas_3d.update()
        self._update_status("Blackout активен" if active else "Blackout снят")

    def _on_home(self) -> None:
        self._stop_motion()
        self._active_cue_idx = None
        self._sync_active_cue_pads()
        for pl in self.venue.fixtures:
            pl.target_u = 0.5
            pl.target_v = 0.5
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.clear_raw_override()
                pan, tilt = pl.aim_uv_to_u16(
                    0.5, 0.5, self.venue.front_edge, self.venue.width_m, self.venue.depth_m,
                    round(fx.current_pan), round(fx.current_tilt),
                )
                fx.set_aim_u16(pan, tilt)
        self.canvas.stage_scene.update()
        self.canvas_3d.update()
        self._update_status("Головы возвращены в центр зала")

    def _toggle_side_panel(self, visible: bool) -> None:
        self.side_tabs.setVisible(visible)

    def _toggle_mini_2d_preview(self, visible: bool) -> None:
        if hasattr(self, "mini_2d_card"):
            self.mini_2d_card.setVisible(visible)
            if visible and hasattr(self, "mini_canvas_2d"):
                QTimer.singleShot(0, self.mini_canvas_2d.fit_stage)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        w = self.width()
        if hasattr(self, "scenes_splitter"):
            want_sc = Qt.Orientation.Vertical if w < 940 else Qt.Orientation.Horizontal
            if self.scenes_splitter.orientation() != want_sc:
                self.scenes_splitter.setOrientation(want_sc)
        if hasattr(self, "cue_grid"):
            want_cols = 4 if w >= 1520 else 3 if w >= 1020 else 2
            if want_cols != getattr(self, "_cue_grid_cols", 3):
                self._cue_grid_cols = want_cols
                self._rebuild_cue_pads()
        if hasattr(self, "canvas_splitter"):
            want_cv = Qt.Orientation.Vertical if w < 860 else Qt.Orientation.Horizontal
            if self.canvas_splitter.orientation() != want_cv:
                self.canvas_splitter.setOrientation(want_cv)
                if want_cv == Qt.Orientation.Vertical:
                    self.side_tabs.setMaximumWidth(16777215)
                else:
                    self.side_tabs.setMaximumWidth(560)

    def _update_status(self, msg: str) -> None:
        self._refresh_status_pills()
        self.statusBar().showMessage(msg)
