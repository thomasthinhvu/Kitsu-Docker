"""4-Tab Sci-Fi Settings, Macro & App Manager Dialog for KITSU DOCKER."""

from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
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
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from kitsu_docker.app_registry import AppEntry
from kitsu_docker.config import DeckPage, DockConfig
from kitsu_docker.themes import THEMES, get_theme, resolve_dock_theme


class SettingsDialog(QDialog):
    """4-tab settings dialog: General, Appearance & Animation, Performance & API, Apps & Macros."""

    def __init__(self, config: DockConfig, parent=None) -> None:
        super().__init__(parent)
        self.config = DockConfig.from_dict(deepcopy(config.to_dict()))
        self.setWindowTitle("KITSU DOCKER — Settings")
        self.resize(720, 600)
        self._editing_app_id: Optional[str] = None
        self._apply_style()

        root = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs)

        self._build_general_tab()
        self._build_appearance_tab()
        self._build_performance_tab()
        self._build_apps_tab()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _apply_style(self) -> None:
        t = resolve_dock_theme(
            self.config.theme,
            self.config.theme_style_override or None,
            self.config.theme_overrides,
            self.config.custom_themes,
        )
        self.setStyleSheet(
            f"""
            QDialog {{ background-color: {t.bg_primary}; color: {t.text_primary}; }}
            QTabWidget::pane {{ border: 1px solid {t.border_idle}; background: {t.bg_secondary}; border-radius: 6px; }}
            QTabBar::tab {{ background: {t.bg_button_idle}; color: {t.text_secondary}; padding: 8px 14px; border: 1px solid {t.border_idle}; border-bottom: none; border-top-left-radius: 5px; border-top-right-radius: 5px; }}
            QTabBar::tab:selected {{ background: {t.bg_button_active}; color: {t.accent_primary}; border-color: {t.accent_primary}; }}
            QGroupBox {{ border: 1px solid {t.border_idle}; border-radius: 6px; margin-top: 10px; padding-top: 10px; font-weight: bold; color: {t.accent_primary}; }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
            QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QListWidget {{
                background: {getattr(t, 'bg_input', '#111216')}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 6px; padding: 4px 8px;
            }}
            QLabel, QCheckBox {{ background: transparent; color: {t.text_primary}; }}
            QPushButton {{
                background: {t.bg_button_idle}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 6px; padding: 6px 12px;
            }}
            QPushButton:hover {{ border-color: {t.accent_primary}; color: {t.accent_primary}; }}
            QCheckBox {{ color: {t.text_primary}; }}
            QLabel {{ color: {t.text_secondary}; }}
            QScrollBar:vertical {{ background: {t.bg_primary}; width: 6px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: #353942; min-height: 24px; border-radius: 3px; }}
            QScrollBar::handle:vertical:hover {{ background: #4B5160; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            """
        )

    def _build_general_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        win_grp = QGroupBox("HUD Window Behavior")
        form = QFormLayout(win_grp)
        self.chk_always_on_top = QCheckBox("Always on Top")
        self.chk_always_on_top.setChecked(self.config.always_on_top)
        self.chk_lock_geom = QCheckBox("Lock Position & Size")
        self.chk_lock_geom.setChecked(self.config.lock_geometry)
        self.chk_snap = QCheckBox("Magnetic Screen-Edge Snapping (12 px)")
        self.chk_snap.setChecked(self.config.snap_to_edges)
        self.chk_edge_drawer = QCheckBox("Auto-Hide Edge Drawer (collapse to 10 px neon strip)")
        self.chk_edge_drawer.setChecked(self.config.auto_hide_edge)
        self.chk_autostart = QCheckBox("Start KITSU DOCKER with Windows")
        self.chk_autostart.setChecked(self.config.start_with_windows)
        self.spin_opacity = QDoubleSpinBox()
        self.spin_opacity.setRange(0.4, 1.0)
        self.spin_opacity.setSingleStep(0.02)
        self.spin_opacity.setValue(self.config.opacity)
        form.addRow(self.chk_always_on_top)
        form.addRow(self.chk_lock_geom)
        form.addRow(self.chk_snap)
        form.addRow(self.chk_edge_drawer)
        form.addRow(self.chk_autostart)
        form.addRow("HUD Opacity:", self.spin_opacity)
        layout.addWidget(win_grp)

        hk_grp = QGroupBox("Global Quick-Summon Hotkey (Enhancement #2)")
        hk_form = QFormLayout(hk_grp)
        self.chk_hotkey = QCheckBox("Enable Global Hotkey")
        self.chk_hotkey.setChecked(self.config.hotkey_enabled)
        self.edit_hotkey = QLineEdit(self.config.hotkey_combo)
        self.chk_summon_cursor = QCheckBox("Summon Near Cursor")
        self.chk_summon_cursor.setChecked(self.config.summon_near_cursor)
        self.chk_summon_autohide = QCheckBox("Auto-Hide After Launching App")
        self.chk_summon_autohide.setChecked(self.config.summon_auto_hide)
        hk_form.addRow(self.chk_hotkey)
        hk_form.addRow("Hotkey Combo:", self.edit_hotkey)
        hk_form.addRow(self.chk_summon_cursor)
        hk_form.addRow(self.chk_summon_autohide)
        layout.addWidget(hk_grp)

        layout.addStretch(1)
        self.tabs.addTab(tab, "General")

    def _build_appearance_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QFormLayout()

        self.cmb_theme = QComboBox()
        for key, theme in THEMES.items():
            self.cmb_theme.addItem(theme.name, key)
        idx = self.cmb_theme.findData(self.config.theme)
        if idx >= 0:
            self.cmb_theme.setCurrentIndex(idx)

        self.cmb_layout = QComboBox()
        for label, val in [
            ("Auto (Responsive Optimal)", "auto"),
            ("Horizontal Strip (8×1)", "horizontal"),
            ("Vertical Rail (1×8)", "vertical"),
            ("Grid 4×2", "grid_4x2"),
            ("Grid 2×4", "grid_2x4"),
            ("Grid 3×3", "grid_3x3"),
        ]:
            self.cmb_layout.addItem(label, val)
        lidx = self.cmb_layout.findData(self.config.layout_mode)
        if lidx >= 0:
            self.cmb_layout.setCurrentIndex(lidx)

        self.cmb_anim = QComboBox()
        for label, val in [
            ("Plasma Orbit (Traveling Beam)", "plasma_orbit"),
            ("Pulse Aura (Breathing Halo)", "pulse_aura"),
            ("Scanline Sweep", "scanline"),
            ("Minimal (0% Idle Glow)", "minimal"),
        ]:
            self.cmb_anim.addItem(label, val)
        aidx = self.cmb_anim.findData(self.config.running_animation)
        if aidx >= 0:
            self.cmb_anim.setCurrentIndex(aidx)

        self.chk_telemetry = QCheckBox("Show Live Mini Telemetry HUD (CPU / RAM / GPU %)")
        self.chk_telemetry.setChecked(self.config.show_telemetry)

        form.addRow("Theme Preset:", self.cmb_theme)
        form.addRow("Layout Mode:", self.cmb_layout)
        form.addRow("Running Animation:", self.cmb_anim)
        form.addRow(self.chk_telemetry)
        layout.addLayout(form)
        layout.addStretch(1)
        self.tabs.addTab(tab, "Appearance && Animation")

    def _build_performance_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        perf_grp = QGroupBox("Hyper-Launch & Polling")
        form = QFormLayout(perf_grp)
        self.chk_warm = QCheckBox("Enable Hyper-Warm Standby Pool (~100ms Python+PySide6 launch)")
        self.chk_warm.setChecked(self.config.warm_pool_enabled)
        self.spin_warm_size = QSpinBox()
        self.spin_warm_size.setRange(1, 3)
        self.spin_warm_size.setValue(max(1, min(3, int(getattr(self.config, "warm_pool_size", 2)))))
        self.spin_poll = QSpinBox()
        self.spin_poll.setRange(400, 10000)
        self.spin_poll.setSingleStep(100)
        self.spin_poll.setValue(self.config.poll_interval_ms)
        self.spin_tel = QSpinBox()
        self.spin_tel.setRange(800, 15000)
        self.spin_tel.setSingleStep(200)
        self.spin_tel.setValue(self.config.telemetry_interval_ms)

        py_row = QHBoxLayout()
        self.edit_python = QLineEdit(self.config.custom_python_exe)
        self.edit_python.setPlaceholderText("Auto-detect KPM 1.0/Python313/pythonw.exe")
        btn_browse_py = QPushButton("Browse...")
        btn_browse_py.clicked.connect(self._browse_python)
        py_row.addWidget(self.edit_python)
        py_row.addWidget(btn_browse_py)

        form.addRow(self.chk_warm)
        form.addRow("Warm Standby Slots (1–3):", self.spin_warm_size)
        form.addRow("Process Poll Interval (ms):", self.spin_poll)
        form.addRow("Telemetry Interval (ms):", self.spin_tel)
        form.addRow("Custom Python Exe:", py_row)
        layout.addWidget(perf_grp)

        api_grp = QGroupBox("Companion HTTP / Web Deck API (Enhancement #5)")
        aform = QFormLayout(api_grp)
        self.chk_api = QCheckBox("Enable Local Companion HTTP API & HTML5 Web Deck")
        self.chk_api.setChecked(self.config.companion_enabled)
        self.edit_api_host = QLineEdit(self.config.companion_host)
        self.spin_api_port = QSpinBox()
        self.spin_api_port.setRange(1024, 65535)
        self.spin_api_port.setValue(self.config.companion_port)
        self.edit_api_token = QLineEdit(self.config.companion_token)
        self.edit_api_token.setPlaceholderText("Optional Bearer Token (blank = open on localhost)")
        aform.addRow(self.chk_api)
        aform.addRow("Bind Host:", self.edit_api_host)
        aform.addRow("Port:", self.spin_api_port)
        aform.addRow("Bearer Token:", self.edit_api_token)
        layout.addWidget(api_grp)

        layout.addStretch(1)
        self.tabs.addTab(tab, "Performance && API")

    def _build_apps_tab(self) -> None:
        tab = QWidget()
        layout = QHBoxLayout(tab)

        # Left: Pages
        left = QVBoxLayout()
        left.addWidget(QLabel("Stream Deck Pages:"))
        self.list_pages = QListWidget()
        for p in self.config.pages:
            item = QListWidgetItem(f"{p.name} ({len(p.app_ids)} items)")
            item.setData(Qt.ItemDataRole.UserRole, p.id)
            self.list_pages.addItem(item)
        left.addWidget(self.list_pages)

        p_btns = QHBoxLayout()
        btn_add_page = QPushButton("+ Page")
        btn_add_page.clicked.connect(self._add_page)
        btn_del_page = QPushButton("- Page")
        btn_del_page.clicked.connect(self._del_page)
        p_btns.addWidget(btn_add_page)
        p_btns.addWidget(btn_del_page)
        left.addLayout(p_btns)

        # Right: Apps & Macros + Path Editor
        right = QVBoxLayout()
        right.addWidget(QLabel("Registered Apps & Macros:"))
        self.list_apps = QListWidget()
        self.list_apps.currentItemChanged.connect(self._on_app_selected)
        right.addWidget(self.list_apps, 1)

        a_btns = QHBoxLayout()
        btn_add_app = QPushButton("+ Custom App")
        btn_add_app.clicked.connect(self._add_custom_app)
        btn_add_macro = QPushButton("+ Macro")
        btn_add_macro.clicked.connect(self._add_macro)
        btn_toggle_app = QPushButton("Enable/Disable")
        btn_toggle_app.clicked.connect(self._toggle_selected_app)
        btn_del_app = QPushButton("Delete")
        btn_del_app.clicked.connect(self._delete_selected_app)
        btn_health = QPushButton("Check Health")
        btn_health.clicked.connect(self._check_plugins_health)
        btn_rescan = QPushButton("Rescan Plugins/")
        btn_rescan.clicked.connect(self._rescan_plugins_folder)
        a_btns.addWidget(btn_add_app)
        a_btns.addWidget(btn_add_macro)
        a_btns.addWidget(btn_toggle_app)
        a_btns.addWidget(btn_del_app)
        a_btns.addWidget(btn_rescan)
        a_btns.addWidget(btn_health)
        right.addLayout(a_btns)

        # App Path & Details Editor
        ed_grp = QGroupBox("Selected App / Path Editor")
        ed_form = QFormLayout(ed_grp)
        self.edit_app_label = QLineEdit()
        self.edit_app_subtitle = QLineEdit()

        s_row = QHBoxLayout()
        self.edit_app_script = QLineEdit()
        self.edit_app_script.setPlaceholderText("Script / .bat / .exe / URL path")
        btn_browse_script = QPushButton("Browse...")
        btn_browse_script.clicked.connect(self._browse_app_script)
        s_row.addWidget(self.edit_app_script)
        s_row.addWidget(btn_browse_script)

        w_row = QHBoxLayout()
        self.edit_app_cwd = QLineEdit()
        self.edit_app_cwd.setPlaceholderText("Working directory (optional)")
        btn_browse_cwd = QPushButton("Browse...")
        btn_browse_cwd.clicked.connect(self._browse_app_cwd)
        w_row.addWidget(self.edit_app_cwd)
        w_row.addWidget(btn_browse_cwd)

        p_row = QHBoxLayout()
        self.edit_app_python = QLineEdit()
        self.edit_app_python.setPlaceholderText("Override Python exe (optional)")
        btn_browse_app_py = QPushButton("Browse...")
        btn_browse_app_py.clicked.connect(self._browse_app_python)
        p_row.addWidget(self.edit_app_python)
        p_row.addWidget(btn_browse_app_py)

        self.cmb_app_runtime = QComboBox()
        for rmode in ("warm_kpm", "kpm_python", "venv_python", "system_exe"):
            self.cmb_app_runtime.addItem(rmode, rmode)

        btn_apply_app = QPushButton("Apply App Edits")
        btn_apply_app.clicked.connect(self._apply_current_app_edits)

        ed_form.addRow("Label:", self.edit_app_label)
        ed_form.addRow("Subtitle:", self.edit_app_subtitle)
        ed_form.addRow("Script / Target:", s_row)
        ed_form.addRow("Working Dir:", w_row)
        ed_form.addRow("Python Exe:", p_row)
        ed_form.addRow("Runtime Mode:", self.cmb_app_runtime)
        ed_form.addRow("", btn_apply_app)
        right.addWidget(ed_grp)

        self._refresh_apps_list()
        if self.list_apps.count() > 0:
            self.list_apps.setCurrentRow(0)

        layout.addLayout(left, 1)
        layout.addLayout(right, 2)
        self.tabs.addTab(tab, "Apps && Macros")

    def _refresh_apps_list(self) -> None:
        current_id = self._editing_app_id
        self.list_apps.blockSignals(True)
        self.list_apps.clear()
        target_row = -1
        for idx, app in enumerate(self.config.apps):
            state = "ON" if app.enabled else "OFF"
            tag = "BUILTIN" if app.builtin else app.kind.upper()
            item = QListWidgetItem(f"[{state}] {app.label} ({tag}) — {app.subtitle}")
            item.setData(Qt.ItemDataRole.UserRole, app.id)
            self.list_apps.addItem(item)
            if app.id == current_id:
                target_row = idx
        self.list_apps.blockSignals(False)
        if target_row >= 0:
            self.list_apps.setCurrentRow(target_row)

    def _on_app_selected(self, current: Optional[QListWidgetItem], previous: Optional[QListWidgetItem]) -> None:
        if previous is not None:
            self._save_app_fields(previous.data(Qt.ItemDataRole.UserRole), refresh_list=False)
        if current is None:
            self._editing_app_id = None
            return
        aid = current.data(Qt.ItemDataRole.UserRole)
        self._editing_app_id = aid
        app = self.config.get_app(aid)
        if not app:
            return
        self.edit_app_label.setText(app.label)
        self.edit_app_subtitle.setText(app.subtitle)
        self.edit_app_script.setText(app.script_path)
        self.edit_app_cwd.setText(app.working_dir)
        self.edit_app_python.setText(app.python_exe)
        ridx = self.cmb_app_runtime.findData(app.runtime_mode)
        self.cmb_app_runtime.setCurrentIndex(ridx if ridx >= 0 else 0)

    def _save_app_fields(self, app_id: Optional[str], refresh_list: bool = True) -> None:
        if not app_id:
            return
        app = self.config.get_app(app_id)
        if not app:
            return
        lbl = self.edit_app_label.text().strip()
        if lbl:
            app.label = lbl
        app.subtitle = self.edit_app_subtitle.text().strip()
        app.script_path = self.edit_app_script.text().strip()
        app.working_dir = self.edit_app_cwd.text().strip()
        app.python_exe = self.edit_app_python.text().strip()
        app.runtime_mode = str(self.cmb_app_runtime.currentData() or app.runtime_mode)
        if refresh_list:
            self._refresh_apps_list()

    def _apply_current_app_edits(self) -> None:
        self._save_app_fields(self._editing_app_id, refresh_list=True)

    def _browse_app_script(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select App Script or Executable",
            self.edit_app_script.text().strip(),
            "Scripts & Executables (*.py *.bat *.cmd *.exe *.sh);;All Files (*)",
        )
        if path:
            self.edit_app_script.setText(path)

    def _browse_app_cwd(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Working Directory", self.edit_app_cwd.text().strip())
        if folder:
            self.edit_app_cwd.setText(folder)

    def _browse_app_python(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Python Executable", self.edit_app_python.text().strip(), "Executables (*.exe);;All Files (*)"
        )
        if path:
            self.edit_app_python.setText(path)

    def _browse_python(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Python Executable", "", "Executables (*.exe);;All Files (*)")
        if path:
            self.edit_python.setText(path)

    def _add_page(self) -> None:
        name, ok = QInputDialog.getText(self, "New Stream Deck Page", "Page Name:")
        if ok and name.strip():
            pid = f"page_{uuid.uuid4().hex[:6]}"
            self.config.pages.append(DeckPage(id=pid, name=name.strip(), app_ids=[]))
            item = QListWidgetItem(f"{name.strip()} (0 items)")
            item.setData(Qt.ItemDataRole.UserRole, pid)
            self.list_pages.addItem(item)

    def _del_page(self) -> None:
        row = self.list_pages.currentRow()
        if row < 0 or len(self.config.pages) <= 1:
            return
        self.config.pages.pop(row)
        self.list_pages.takeItem(row)

    def _add_custom_app(self) -> None:
        label, ok = QInputDialog.getText(self, "Add Custom App", "Button Label (e.g. NUKE):")
        if not ok or not label.strip():
            return
        script, _ = QFileDialog.getOpenFileName(self, "Select Script or Executable")
        if not script:
            return
        aid = f"custom_{uuid.uuid4().hex[:6]}"
        entry = AppEntry(
            id=aid,
            label=label.strip().upper()[:14],
            subtitle="Custom Tool",
            accent_color="#00E5FF",
            icon_id="custom",
            kind="app",
            script_path=script,
            runtime_mode="system_exe" if script.lower().endswith((".bat", ".cmd", ".exe")) else "warm_kpm",
            builtin=False,
        )
        self.config.apps.append(entry)
        self._add_to_current_or_last_page(aid)
        self._refresh_apps_list()

    def _add_macro(self) -> None:
        label, ok = QInputDialog.getText(self, "Add 1-Click Macro", "Macro Label (e.g. DAILY START):")
        if not ok or not label.strip():
            return
        ids_str, ok2 = QInputDialog.getText(
            self,
            "Macro App IDs",
            "Comma-separated App IDs (e.g. kpm,jkrender,kitsu_feedback):",
            text="kpm,jkrender",
        )
        if not ok2 or not ids_str.strip():
            return
        steps = []
        for idx, aid in enumerate([s.strip() for s in ids_str.split(",") if s.strip()]):
            steps.append({"app_id": aid, "delay_ms": 0 if idx == 0 else 150})
        aid = f"macro_{uuid.uuid4().hex[:6]}"
        entry = AppEntry(
            id=aid,
            label=label.strip().upper()[:14],
            subtitle="1-Click Macro",
            accent_color="#00FFA6",
            icon_id="macro",
            kind="macro",
            macro_steps=steps,
            builtin=False,
        )
        self.config.apps.append(entry)
        self._add_to_current_or_last_page(aid)
        self._refresh_apps_list()

    def _add_to_current_or_last_page(self, app_id: str) -> None:
        row = self.list_pages.currentRow()
        if 0 <= row < len(self.config.pages):
            self.config.pages[row].app_ids.append(app_id)
        elif self.config.pages:
            self.config.pages[-1].app_ids.append(app_id)

    def _toggle_selected_app(self) -> None:
        item = self.list_apps.currentItem()
        if not item:
            return
        aid = item.data(Qt.ItemDataRole.UserRole)
        app = self.config.get_app(aid)
        if app:
            app.enabled = not app.enabled
            self._refresh_apps_list()

    def _delete_selected_app(self) -> None:
        item = self.list_apps.currentItem()
        if not item:
            return
        aid = item.data(Qt.ItemDataRole.UserRole)
        app = self.config.get_app(aid)
        if not app:
            return
        if app.builtin:
            QMessageBox.information(self, "Built-in App", "Built-in VIBE_CODE tools cannot be deleted (you can disable them instead).")
            return
        self.config.apps = [a for a in self.config.apps if a.id != aid]
        for p in self.config.pages:
            p.app_ids = [x for x in p.app_ids if x != aid]
        self._refresh_apps_list()

    def _rescan_plugins_folder(self) -> None:
        from kitsu_docker.plugin_loader import sync_plugins_into_config

        sync_plugins_into_config(self.config)
        self._refresh_apps_list()

    def _check_plugins_health(self) -> None:
        import os
        from kitsu_docker.app_registry import get_kpm_python_dir

        lines = []
        kpm_py = get_kpm_python_dir() / "pythonw.exe"
        lines.append(f"KPM Python313: {'OK' if kpm_py.is_file() else 'MISSING'} ({kpm_py})")
        lines.append("")
        for app in self.config.apps:
            if app.kind != "app":
                continue
            ok_script = bool(app.script_path and os.path.exists(app.script_path))
            ok_cwd = bool(not app.working_dir or os.path.isdir(app.working_dir))
            status = "OK" if (ok_script and ok_cwd) else "BROKEN"
            lines.append(f"[{status}] {app.label} — {app.script_path}")
        QMessageBox.information(self, "KITSU DOCKER — Plugin Health Check", "\n".join(lines))

    def _on_accept(self) -> None:
        self._save_app_fields(self._editing_app_id, refresh_list=False)
        self.config.always_on_top = self.chk_always_on_top.isChecked()
        self.config.lock_geometry = self.chk_lock_geom.isChecked()
        self.config.snap_to_edges = self.chk_snap.isChecked()
        self.config.auto_hide_edge = self.chk_edge_drawer.isChecked()
        self.config.start_with_windows = self.chk_autostart.isChecked()
        self.config.opacity = float(self.spin_opacity.value())

        from kitsu_docker.app_registry import DOCK_DIR
        from kitsu_docker.platform_bridge import set_windows_autostart

        set_windows_autostart(self.config.start_with_windows, str(DOCK_DIR / "KITSU_DOCKER.vbs"))

        self.config.hotkey_enabled = self.chk_hotkey.isChecked()
        self.config.hotkey_combo = self.edit_hotkey.text().strip() or "Ctrl+Alt+K"
        self.config.summon_near_cursor = self.chk_summon_cursor.isChecked()
        self.config.summon_auto_hide = self.chk_summon_autohide.isChecked()

        self.config.theme = str(self.cmb_theme.currentData())
        self.config.layout_mode = str(self.cmb_layout.currentData())
        self.config.running_animation = str(self.cmb_anim.currentData())
        self.config.show_telemetry = self.chk_telemetry.isChecked()

        self.config.warm_pool_enabled = self.chk_warm.isChecked()
        self.config.warm_pool_size = int(self.spin_warm_size.value())
        self.config.poll_interval_ms = int(self.spin_poll.value())
        self.config.telemetry_interval_ms = int(self.spin_tel.value())
        self.config.custom_python_exe = self.edit_python.text().strip()

        self.config.companion_enabled = self.chk_api.isChecked()
        self.config.companion_host = self.edit_api_host.text().strip() or "127.0.0.1"
        self.config.companion_port = int(self.spin_api_port.value())
        self.config.companion_token = self.edit_api_token.text().strip()
        self.accept()
