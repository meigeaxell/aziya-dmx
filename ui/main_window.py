from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.dmx_engine import DMXEngine
from core.drivers.artnet_driver import ArtNetDriver
from core.drivers.dashard_win32 import DasHardDriver
from core.drivers.mock_driver import MockDriver
from core.path_player import PointUV, evaluate_path_targets, fan_offsets
from core.script_exporter import export_standalone_script
from models.fixture import U16_MAX
from models.scene import CuePlayer, FixtureCueState, SceneCue, ShowBook
from models.venue import COLOR_HEX, FixturePlacement, VenueConfig
from ui.calibration_ui import CalibrationDialog
from ui.canvas_widget import StageCanvasWidget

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
        self.venue_path = venue_path
        self.profiles_dir = profiles_dir
        self.show_path = show_path or (venue_path.parent / "show.json")
        self.show_book = ShowBook.load(self.show_path)
        self.cue_player = CuePlayer()

        self._syncing_inspector = False
        self._live_path: list[PointUV] = []
        self._path_t0 = time.monotonic()
        self._last_spot_uv: PointUV = (0.5, 0.5)
        self._lamp_pulse_until = 0.0
        self._lamp_pulse_label = ""

        self.setWindowTitle(f"2D DMX Canvas Controller — {venue.name}")
        self.resize(1420, 880)

        self.canvas = StageCanvasWidget(self.venue, self.venue_path.parent, self)
        self._build_toolbar()
        self._build_central()
        self._bind_shortcuts()
        self._sync_engine_fixtures()
        self._refresh_cue_list()

        self.canvas.selectionChangedIds.connect(self._on_canvas_selection)
        self.canvas.fixtureMoved.connect(self._on_fixture_moved)
        self.canvas.aimChanged.connect(self._on_aim_changed)
        self.canvas.pathDrawn.connect(self._on_path_drawn)

        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._on_frame_tick)
        self._ui_timer.start(25)
        self._update_status("Готово. Расставь и откалибруй пушки (Setup) или рисуй лучами (Follow Spot / Кисть).")

    def _available_profiles(self) -> list[str]:
        files = sorted(p.name for p in self.profiles_dir.glob("*.json"))
        return files or ["generic_beam_16ch.json"]

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main", self)
        tb.setMovable(False)
        self.addToolBar(tb)

        tb.addWidget(QLabel(" Инструмент: "))
        self.tool_combo = QComboBox()
        self.tool_combo.addItem("Расстановка (Setup)", "setup")
        self.tool_combo.addItem("Указка (Follow Spot)", "spot")
        self.tool_combo.addItem("Кисть траектории (Path)", "draw")
        self.tool_combo.currentIndexChanged.connect(self._on_tool_changed)
        tb.addWidget(self.tool_combo)

        # Keep checkable alias for tests / quick toggle
        self.mode_btn = QPushButton("Live")
        self.mode_btn.setCheckable(True)
        self.mode_btn.toggled.connect(lambda live: self.tool_combo.setCurrentIndex(1 if live else 0))
        tb.addWidget(self.mode_btn)
        tb.addSeparator()

        tb.addWidget(QLabel(" Зал (м): "))
        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(2.0, 100.0)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setValue(self.venue.width_m)
        self.width_spin.valueChanged.connect(self._on_stage_size_changed)
        tb.addWidget(self.width_spin)

        tb.addWidget(QLabel("×"))
        self.depth_spin = QDoubleSpinBox()
        self.depth_spin.setRange(2.0, 100.0)
        self.depth_spin.setSingleStep(0.5)
        self.depth_spin.setValue(self.venue.depth_m)
        self.depth_spin.valueChanged.connect(self._on_stage_size_changed)
        tb.addWidget(self.depth_spin)

        bg_btn = QPushButton("Фон...")
        bg_btn.clicked.connect(self._choose_background)
        tb.addWidget(bg_btn)

        save_btn = QPushButton("Сохранить зал")
        save_btn.clicked.connect(self._save_venue)
        tb.addWidget(save_btn)

        load_btn = QPushButton("Открыть зал...")
        load_btn.clicked.connect(self._load_venue_dialog)
        tb.addWidget(load_btn)
        tb.addSeparator()

        tb.addWidget(QLabel(" Группа: "))
        self.group_combo = QComboBox()
        self.group_combo.addItems(list(GROUPS))
        tb.addWidget(self.group_combo)
        tb.addSeparator()

        tb.addWidget(QLabel(" Выход: "))
        self.driver_combo = QComboBox()
        self.driver_combo.addItems(["ArtNet", "DasHard", "Mock"])
        cur_drv = self.engine.driver.__class__.__name__.replace("Driver", "")
        if cur_drv in ("ArtNet", "DasHard", "Mock"):
            self.driver_combo.setCurrentText(cur_drv)
        self.driver_combo.currentTextChanged.connect(self._on_driver_selected)
        tb.addWidget(self.driver_combo)

        self.artnet_ip_edit = QLineEdit(getattr(self.engine.driver, "host", "127.0.0.1"))
        self.artnet_ip_edit.setFixedWidth(105)
        self.artnet_ip_edit.setToolTip("IP приёмника Art-Net (127.0.0.1 для QLC+ или IP сетевой ноды)")
        self.artnet_ip_edit.editingFinished.connect(self._on_driver_selected)
        tb.addWidget(self.artnet_ip_edit)
        tb.addSeparator()

        tb.addWidget(QLabel(" Master: "))
        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, 100)
        self.master_slider.setValue(100)
        self.master_slider.setFixedWidth(100)
        self.master_slider.valueChanged.connect(self._on_master_changed)
        tb.addWidget(self.master_slider)

        home_btn = QPushButton("Home [H]")
        home_btn.clicked.connect(self._on_home)
        tb.addWidget(home_btn)

        self.blackout_btn = QPushButton("BLACKOUT [B]")
        self.blackout_btn.setCheckable(True)
        self.blackout_btn.setStyleSheet("QPushButton:checked { background: #d70015; color: white; font-weight: bold; }")
        self.blackout_btn.toggled.connect(self._on_blackout_toggled)
        tb.addWidget(self.blackout_btn)

    def _bind_shortcuts(self) -> None:
        b_act = QAction(self)
        b_act.setShortcut(QKeySequence("B"))
        b_act.triggered.connect(self.blackout_btn.toggle)
        self.addAction(b_act)

        h_act = QAction(self)
        h_act.setShortcut(QKeySequence("H"))
        h_act.triggered.connect(self._on_home)
        self.addAction(h_act)

        for digit in range(1, 10):
            act = QAction(self)
            act.setShortcut(QKeySequence(str(digit)))
            act.triggered.connect(lambda _=False, idx=digit - 1: self._trigger_cue_index(idx))
            self.addAction(act)

    def _build_central(self) -> None:
        root = QWidget(self)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.canvas, stretch=1)

        scroll = QScrollArea(root)
        scroll.setFixedWidth(365)
        scroll.setWidgetResizable(True)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(4, 4, 4, 4)

        # 1. Fixture list & calibration
        list_box = QGroupBox("Приборы на сцене")
        list_vbox = QVBoxLayout(list_box)
        self.fixture_list = QListWidget()
        self.fixture_list.setMaximumHeight(130)
        self.fixture_list.currentRowChanged.connect(self._on_list_row_changed)
        list_vbox.addWidget(self.fixture_list)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("+ Пушка")
        add_btn.clicked.connect(self._add_fixture)
        del_btn = QPushButton("Удалить")
        del_btn.clicked.connect(self._remove_fixture)
        cal_btn = QPushButton("Калибровка 4 углов...")
        cal_btn.clicked.connect(self._open_calibration)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(del_btn)
        btn_row.addWidget(cal_btn)
        list_vbox.addLayout(btn_row)

        lamp_row = QHBoxLayout()
        lamp_on_btn = QPushButton("🔥 Лампы ON (5с)")
        lamp_on_btn.clicked.connect(lambda: self.pulse_lamps("on", confirm=True))
        lamp_off_btn = QPushButton("Лампы OFF")
        lamp_off_btn.clicked.connect(lambda: self.pulse_lamps("off", confirm=True))
        lamp_rst_btn = QPushButton("Reset")
        lamp_rst_btn.clicked.connect(lambda: self.pulse_lamps("reset", confirm=True))
        lamp_row.addWidget(lamp_on_btn)
        lamp_row.addWidget(lamp_off_btn)
        lamp_row.addWidget(lamp_rst_btn)
        list_vbox.addLayout(lamp_row)
        side_layout.addWidget(list_box)

        # 2. Fixture parameters & safety limits
        cfg_box = QGroupBox("Параметры прибора и Safety Limits")
        form = QFormLayout(cfg_box)
        self.name_edit = QLineEdit()
        self.name_edit.editingFinished.connect(self._apply_inspector)
        form.addRow("Имя:", self.name_edit)

        self.profile_combo = QComboBox()
        self.profile_combo.addItems(self._available_profiles())
        self.profile_combo.currentTextChanged.connect(self._apply_inspector)
        form.addRow("Профиль:", self.profile_combo)

        addr_grp_row = QHBoxLayout()
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(1, 512)
        self.addr_spin.valueChanged.connect(self._apply_inspector)
        self.fx_group_combo = QComboBox()
        self.fx_group_combo.addItems(["left", "right", "back", "front"])
        self.fx_group_combo.currentTextChanged.connect(self._apply_inspector)
        addr_grp_row.addWidget(self.addr_spin)
        addr_grp_row.addWidget(self.fx_group_combo)
        form.addRow("DMX / Группа:", addr_grp_row)

        inv_row = QHBoxLayout()
        self.inv_pan_cb = QCheckBox("Invert Pan")
        self.inv_tilt_cb = QCheckBox("Invert Tilt")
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
        pan_lim.addWidget(self.pan_min_spin)
        pan_lim.addWidget(self.pan_max_spin)
        form.addRow("Pan Min/Max:", pan_lim)

        tilt_lim = QHBoxLayout()
        tilt_lim.addWidget(self.tilt_min_spin)
        tilt_lim.addWidget(self.tilt_max_spin)
        form.addRow("Tilt Min/Max:", tilt_lim)
        side_layout.addWidget(cfg_box)

        # 3. Color, Dimmer, Strobe & Motion Brush
        motion_box = QGroupBox("Кисть: Свет, Веер и Траектория")
        m_form = QFormLayout(motion_box)

        self.dimmer_slider = QSlider(Qt.Orientation.Horizontal)
        self.dimmer_slider.setRange(0, 255)
        self.dimmer_slider.setValue(255)
        self.dimmer_slider.valueChanged.connect(self._on_dimmer_changed)
        m_form.addRow("Диммер:", self.dimmer_slider)

        self.strobe_spin = QSpinBox()
        self.strobe_spin.setRange(0, 255)
        self.strobe_spin.setValue(255)
        self.strobe_spin.valueChanged.connect(self._on_strobe_changed)
        m_form.addRow("Shutter/Строб:", self.strobe_spin)

        optics_row = QHBoxLayout()
        self.gobo_spin = QSpinBox()
        self.gobo_spin.setRange(-1, 255)
        self.gobo_spin.setSpecialValueText("Авто")
        self.gobo_spin.setValue(-1)
        self.gobo_spin.setToolTip("Канал Гобо (-1 = Открытый по умолчанию)")
        self.gobo_spin.valueChanged.connect(lambda v: self._on_optic_changed("gobo", v))

        self.prism_spin = QSpinBox()
        self.prism_spin.setRange(-1, 255)
        self.prism_spin.setSpecialValueText("Авто")
        self.prism_spin.setValue(-1)
        self.prism_spin.setToolTip("Канал Призмы (-1 = Без призмы)")
        self.prism_spin.valueChanged.connect(lambda v: self._on_optic_changed("prism", v))

        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(-1, 255)
        self.focus_spin.setSpecialValueText("Авто")
        self.focus_spin.setValue(-1)
        self.focus_spin.setToolTip("Канал Фокуса (-1 = 127 по умолчанию)")
        self.focus_spin.valueChanged.connect(lambda v: self._on_optic_changed("focus", v))

        optics_row.addWidget(self.gobo_spin)
        optics_row.addWidget(self.prism_spin)
        optics_row.addWidget(self.focus_spin)
        m_form.addRow("Гобо/Призм/Фок:", optics_row)

        self.xy_speed_spin = QSpinBox()
        self.xy_speed_spin.setRange(0, 255)
        self.xy_speed_spin.setValue(0)
        self.xy_speed_spin.setToolTip("Аппаратный канал скорости моторов пушки (0 = макс. скорость)")
        self.xy_speed_spin.valueChanged.connect(self._on_xy_speed_changed)
        m_form.addRow("Скорость моторов:", self.xy_speed_spin)

        pal_wrap = QVBoxLayout()
        row1, row2 = QHBoxLayout(), QHBoxLayout()
        for idx, (cname, hex_code) in enumerate(COLOR_HEX.items()):
            btn = QPushButton(cname)
            btn.setStyleSheet(f"background: {hex_code}; color: #111; font-weight: 600;")
            btn.clicked.connect(lambda _=False, c=cname, h=hex_code: self._on_color_clicked(c, h))
            (row1 if idx < 4 else row2).addWidget(btn)
        pal_wrap.addLayout(row1)
        pal_wrap.addLayout(row2)
        m_form.addRow("Цвет:", pal_wrap)

        self.fan_spin = QDoubleSpinBox()
        self.fan_spin.setRange(-0.8, 0.8)
        self.fan_spin.setSingleStep(0.05)
        self.fan_spin.setValue(0.0)
        self.fan_spin.valueChanged.connect(self._reapply_spot_fan)
        m_form.addRow("Веер (Fan):", self.fan_spin)

        self.bpm_spin = QDoubleSpinBox()
        self.bpm_spin.setRange(5.0, 240.0)
        self.bpm_spin.setSingleStep(5.0)
        self.bpm_spin.setValue(60.0)
        m_form.addRow("Скорость (BPM):", self.bpm_spin)

        size_phase_row = QHBoxLayout()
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
        m_form.addRow("Size / Волна:", size_phase_row)

        path_ctrl_row = QHBoxLayout()
        self.closed_cb = QCheckBox("Замкнуть")
        self.closed_cb.setChecked(True)
        self.closed_cb.toggled.connect(self._on_closed_toggled)
        stop_path_btn = QPushButton("Стоп кривой")
        stop_path_btn.clicked.connect(self._stop_motion)
        path_ctrl_row.addWidget(self.closed_cb)
        path_ctrl_row.addWidget(stop_path_btn)
        m_form.addRow("Кривая:", path_ctrl_row)
        side_layout.addWidget(motion_box)

        # 4. Presets, Chases & Standalone Script Export
        cue_box = QGroupBox("Сцены, Чейзы [1..9] и Экспорт скрипта")
        cue_vbox = QVBoxLayout(cue_box)
        self.cue_list = QListWidget()
        self.cue_list.setMaximumHeight(120)
        self.cue_list.itemActivated.connect(lambda _: self._trigger_cue_index(self.cue_list.currentRow()))
        cue_vbox.addWidget(self.cue_list)

        fade_row = QHBoxLayout()
        fade_row.addWidget(QLabel("Fade (с):"))
        self.fade_spin = QDoubleSpinBox()
        self.fade_spin.setRange(0.0, 10.0)
        self.fade_spin.setSingleStep(0.5)
        self.fade_spin.setValue(1.5)
        fade_row.addWidget(self.fade_spin)
        fade_row.addWidget(QLabel("Длит (с):"))
        self.hold_spin = QDoubleSpinBox()
        self.hold_spin.setRange(0.5, 300.0)
        self.hold_spin.setSingleStep(1.0)
        self.hold_spin.setValue(6.0)
        fade_row.addWidget(self.hold_spin)
        cue_vbox.addLayout(fade_row)

        cue_btns1 = QHBoxLayout()
        save_static_btn = QPushButton("+ Снимок")
        save_static_btn.clicked.connect(self._save_static_cue)
        save_chase_btn = QPushButton("+ Чейз кривой")
        save_chase_btn.clicked.connect(self._save_chase_cue)
        play_cue_btn = QPushButton("▶ Пуск")
        play_cue_btn.clicked.connect(lambda: self._trigger_cue_index(self.cue_list.currentRow()))
        cue_btns1.addWidget(save_static_btn)
        cue_btns1.addWidget(save_chase_btn)
        cue_btns1.addWidget(play_cue_btn)
        cue_vbox.addLayout(cue_btns1)

        cue_btns2 = QHBoxLayout()
        del_cue_btn = QPushButton("Удалить сцену")
        del_cue_btn.clicked.connect(self._delete_cue)
        export_btn = QPushButton("Экспорт шоу в .py скрипт...")
        export_btn.setStyleSheet("font-weight: bold;")
        export_btn.clicked.connect(self._export_script_dialog)
        cue_btns2.addWidget(del_cue_btn)
        cue_btns2.addWidget(export_btn)
        cue_vbox.addLayout(cue_btns2)
        side_layout.addWidget(cue_box)

        side_layout.addStretch(1)
        scroll.setWidget(side)
        layout.addWidget(scroll)
        self.setCentralWidget(root)
        self._refresh_fixture_list()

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
            fx = pl.create_fixture(self.profiles_dir)
            self.engine.add_fixture(fx)
            fx_map[pl.id] = fx
        self.canvas.stage_scene.fixtures_map = fx_map
        self.canvas.stage_scene.update()

    def _refresh_fixture_list(self) -> None:
        self.fixture_list.blockSignals(True)
        self.fixture_list.clear()
        for pl in self.venue.fixtures:
            item = QListWidgetItem(f"{pl.name}  [DMX {pl.start_address} | {pl.group}]")
            item.setData(Qt.ItemDataRole.UserRole, pl.id)
            self.fixture_list.addItem(item)
        self.fixture_list.blockSignals(False)
        if self.venue.fixtures and self.fixture_list.currentRow() < 0:
            self.fixture_list.setCurrentRow(0)
            self._load_inspector(self.venue.fixtures[0])

    def _refresh_cue_list(self) -> None:
        self.cue_list.clear()
        for idx, cue in enumerate(self.show_book.cues):
            tag = "Chase" if cue.kind == "chase" else "Static"
            hk = f"[{idx + 1}] " if idx < 9 else ""
            self.cue_list.addItem(f"{hk}{cue.name} ({tag}, fade {cue.fade_time:.1f}s)")

    def _current_placement(self) -> FixturePlacement | None:
        row = self.fixture_list.currentRow()
        if 0 <= row < len(self.venue.fixtures):
            return self.venue.fixtures[row]
        return None

    def _target_placements(self) -> list[FixturePlacement]:
        if self.canvas.setup_mode:
            cur = self._current_placement()
            return [cur] if cur else []
        grp = self.group_combo.currentText()
        if grp == "all":
            return list(self.venue.fixtures)
        if grp == "selected":
            sel = set(self.canvas.selected_ids())
            if sel:
                return [p for p in self.venue.fixtures if p.id in sel]
            cur = self._current_placement()
            return [cur] if cur else []
        return [p for p in self.venue.fixtures if p.group == grp]

    def _load_inspector(self, pl: FixturePlacement) -> None:
        self._syncing_inspector = True
        self.name_edit.setText(pl.name)
        self.profile_combo.setCurrentText(pl.profile_file)
        self.addr_spin.setValue(pl.start_address)
        self.fx_group_combo.setCurrentText(pl.group)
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

        dlg = CalibrationDialog(pl, fx, preview_corner, self)
        dlg.exec()
        self.canvas.stage_scene.calibration_marker = None
        pan, tilt = pl.aim_uv_to_u16(pl.target_u, pl.target_v)
        fx.set_aim_u16(pan, tilt)
        self.canvas.stage_scene.update()
        self._update_status(f"Калибровка {pl.name} обновлена ({pl.calibration.mode}) — не забудь «Сохранить зал».")

    def _on_list_row_changed(self, row: int) -> None:
        if 0 <= row < len(self.venue.fixtures):
            pl = self.venue.fixtures[row]
            self._load_inspector(pl)
            self.canvas.select_fixture_id(pl.id)

    def _on_canvas_selection(self, ids: list[str]) -> None:
        if not ids:
            return
        for idx, pl in enumerate(self.venue.fixtures):
            if pl.id == ids[0]:
                self.fixture_list.blockSignals(True)
                self.fixture_list.setCurrentRow(idx)
                self.fixture_list.blockSignals(False)
                self._load_inspector(pl)
                break

    def _on_fixture_moved(self, fid: str, xm: float, ym: float) -> None:
        self._update_status(f"{fid}: позиция ({xm:.2f} м, {ym:.2f} м)")

    def _on_tool_changed(self, idx: int) -> None:
        mode = str(self.tool_combo.itemData(idx))
        self.canvas.set_tool_mode(mode)
        self.mode_btn.blockSignals(True)
        self.mode_btn.setChecked(mode != "setup")
        self.mode_btn.blockSignals(False)
        hints = {
            "setup": "Режим Setup: перетаскивай пушки по схеме и калибруй 4 угла.",
            "spot": "Режим Follow Spot: зажми мышь на полотне — пушки сводят лучи в точку (с учётом Fan).",
            "draw": "Режим Кисть траектории: нарисуй кривую на сцене — пушки поведут лучи волной.",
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
        self._apply_spot_uv(u, v)
        self._update_status(
            f"Follow Spot: u={u:.2f}, v={v:.2f} ({u * self.venue.width_m:.1f} м, {v * self.venue.depth_m:.1f} м)"
        )

    def _reapply_spot_fan(self) -> None:
        if not self._live_path and self.cue_player.active_cue is None and not self.canvas.setup_mode:
            self._apply_spot_uv(*self._last_spot_uv)

    def _apply_spot_uv(self, u: float, v: float) -> None:
        targets = self._target_placements()
        offs = fan_offsets(len(targets), self.fan_spin.value())
        for pl, f_off in zip(targets, offs):
            fu = max(0.0, min(1.0, u + f_off))
            pl.target_u = fu
            pl.target_v = v
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                pan, tilt = pl.aim_uv_to_u16(fu, v)
                fx.set_aim_u16(pan, tilt)

    def _on_path_drawn(self, points: list[PointUV]) -> None:
        self.cue_player.stop()
        self._live_path = list(points)
        self._path_t0 = time.monotonic()
        self.canvas.stage_scene.drawn_points = list(points)
        self.canvas.stage_scene.path_closed = self.closed_cb.isChecked()
        self._update_status(f"Запущена траектория ({len(points)} точек, BPM={self.bpm_spin.value():.0f})")

    def _on_closed_toggled(self, closed: bool) -> None:
        self.canvas.stage_scene.path_closed = closed
        self.canvas.stage_scene.update()

    def _stop_motion(self) -> None:
        self._live_path = []
        self.cue_player.stop()
        self.canvas.stage_scene.drawn_points = []
        self.canvas.stage_scene.update()

    def _on_frame_tick(self) -> None:
        now = time.monotonic()
        if self.cue_player.active_cue is not None:
            self.cue_player.update(self.venue, self.canvas.stage_scene.fixtures_map, now)
        elif self._live_path:
            targets = self._target_placements()
            uvs = evaluate_path_targets(
                self._live_path,
                len(targets),
                now - self._path_t0,
                bpm=self.bpm_spin.value(),
                closed=self.closed_cb.isChecked(),
                size=self.size_spin.value(),
                phase_spread=self.phase_spin.value(),
                fan=self.fan_spin.value(),
            )
            for pl, (u, v) in zip(targets, uvs):
                pl.target_u, pl.target_v = u, v
                fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
                if fx is not None:
                    pan, tilt = pl.aim_uv_to_u16(u, v)
                    fx.set_aim_u16(pan, tilt)
        if self._lamp_pulse_until > now:
            rem = self._lamp_pulse_until - now
            self._update_status(f"Импульс ламп ({self._lamp_pulse_label}): осталось {rem:.1f} с...")
        elif self._lamp_pulse_until > 0.0:
            self._lamp_pulse_until = 0.0
            self._update_status(f"Импульс ламп ({self._lamp_pulse_label}) завершён — канал возвращён в Idle.")
        self.canvas.stage_scene.update()

    def _capture_fixture_states(self) -> dict[str, FixtureCueState]:
        states: dict[str, FixtureCueState] = {}
        for pl in self.venue.fixtures:
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            dim = fx.dimmer if fx is not None else 255
            shutter = fx.shutter if fx is not None else None
            cname = HEX_TO_COLOR.get(pl.beam_hex, "cyan")
            states[pl.id] = FixtureCueState(
                u=pl.target_u,
                v=pl.target_v,
                dimmer=dim,
                color_name=cname,
                beam_hex=pl.beam_hex,
                shutter=shutter,
                gobo=fx.gobo if fx is not None else None,
                prism=fx.prism if fx is not None else None,
                focus=fx.focus if fx is not None else None,
                speed=fx.speed if fx is not None else 0,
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
        self.cue_player.trigger(cue, self.venue, self.canvas.stage_scene.fixtures_map, time.monotonic())
        self._update_status(f"Запущена сцена «{cue.name}» (fade={cue.fade_time:.1f}s)")

    def _delete_cue(self) -> None:
        row = self.cue_list.currentRow()
        if 0 <= row < len(self.show_book.cues):
            removed = self.show_book.cues.pop(row)
            if self.cue_player.active_cue is removed:
                self.cue_player.stop()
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

    def _on_dimmer_changed(self, val: int) -> None:
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.dimmer = val
        self.canvas.stage_scene.update()

    def _on_strobe_changed(self, val: int) -> None:
        sh = None if val >= 255 else val
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                fx.shutter = sh

    def _on_optic_changed(self, attr: str, val: int) -> None:
        opt = None if val < 0 else val
        for pl in self._target_placements():
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                setattr(fx, attr, opt)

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
            elif choice == "DasHard":
                drv = DasHardDriver()
            else:
                drv = ArtNetDriver(host=host)
            self.engine.swap_driver(drv)
            self._update_status(f"DMX-выход переключён на {drv.__class__.__name__}")
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка драйвера DMX", str(exc))
            cur_drv = self.engine.driver.__class__.__name__.replace("Driver", "")
            self.driver_combo.blockSignals(True)
            self.driver_combo.setCurrentText(cur_drv)
            self.driver_combo.blockSignals(False)

    def _on_color_clicked(self, color_name: str, hex_code: str) -> None:
        for pl in self._target_placements():
            pl.beam_hex = hex_code
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                try:
                    fx.set_color_name(color_name)
                except KeyError:
                    pass
        self.canvas.refresh_items()

    def _on_master_changed(self, pct: int) -> None:
        self.engine.master_dimmer = pct / 100.0
        self.canvas.stage_scene.master_dimmer = self.engine.master_dimmer
        self.canvas.stage_scene.update()

    def _on_blackout_toggled(self, active: bool) -> None:
        self.engine.set_blackout(active)
        self.canvas.stage_scene.blackout = active
        self.canvas.stage_scene.update()
        self._update_status("BLACKOUT АКТИВЕН" if active else "Blackout снят")

    def _on_home(self) -> None:
        self._stop_motion()
        for pl in self.venue.fixtures:
            pl.target_u = 0.5
            pl.target_v = 0.5
            fx = self.canvas.stage_scene.fixtures_map.get(pl.id)
            if fx is not None:
                pan, tilt = pl.aim_uv_to_u16(0.5, 0.5)
                fx.set_aim_u16(pan, tilt)
        self.canvas.stage_scene.update()
        self._update_status("Головы возвращены в центр сцены (Home)")

    def _update_status(self, msg: str) -> None:
        drv = self.engine.driver.__class__.__name__
        self.statusBar().showMessage(f"[{drv} @ {self.engine.fps:.0f} Hz]  {msg}")
