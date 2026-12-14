"""Main Frameless Sci-Fi HUD Window with 8-direction resize, page bar, telemetry, tray, and API."""

from __future__ import annotations

import sys
import threading
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEvent, QFileSystemWatcher, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from kitsu_docker.app_registry import PLUGINS_DIR
from kitsu_docker.companion_server import CompanionAPIServer
from kitsu_docker.config import DockConfig, save_config
from kitsu_docker.icons import create_tray_icon
from kitsu_docker.kitsu_auth import KitsuAuthManager
from kitsu_docker.kitsu_gateway import KitsuEdgeGateway
from kitsu_docker.kitsu_sync import KitsuSyncEngine
from kitsu_docker.launcher import HyperLaunchEngine
from kitsu_docker.monitor import DockMonitorThread
from kitsu_docker.platform_bridge import GlobalHotkeyListener, open_path_in_os, set_windows_autostart
from kitsu_docker.plugin_loader import ensure_plugins_dir, sync_plugins_into_config
from kitsu_docker.theme_sync import resolve_tokens, save_shared_theme
from kitsu_docker.themes import THEMES, SciFiTheme, get_theme, resolve_dock_theme
from kitsu_docker.widgets.button_editor_dialog import ButtonEditorDialog
from kitsu_docker.widgets.command_palette import CommandPalette
from kitsu_docker.widgets.info_dialog import InfoDialog
from kitsu_docker.widgets.kitsu_login_dialog import KitsuLoginDialog
from kitsu_docker.widgets.responsive_grid import ResponsiveDeckGrid
from kitsu_docker.widgets.settings_dialog import SettingsDialog


RESIZE_MARGIN = 7


class DockerWindow(QWidget):
    """Frameless translucent Sci-Fi Stream Deck HUD window."""

    # Thread-safe signals from background hotkey & HTTP companion API
    _sig_summon = Signal()
    _sig_api_launch = Signal(str, bool, list)
    _sig_api_stop = Signal(str)
    _sig_api_page = Signal(str)
    _sig_kitsu_synced = Signal(dict)
    _sig_toast = Signal(str, str)

    def __init__(
        self,
        config: DockConfig,
        start_services: bool = True,
        persist_config: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.theme: SciFiTheme = resolve_dock_theme(
            self.config.theme,
            self.config.theme_style_override or None,
            self.config.theme_overrides,
            self.config.custom_themes,
        )
        self._sync_shared_theme()
        self._start_services = start_services
        self._persist_config = persist_config

        self._runtime_status: Dict[str, Dict[str, Any]] = {}
        self._telemetry: Dict[str, Any] = {"cpu_pct": 0.0, "ram_pct": 0.0, "gpu_pct": None}
        self._anim_phase = 0.0
        self._resize_edges = 0
        self._drag_offset: Optional[QPoint] = None
        self._press_geom: Optional[QRect] = None
        self._press_pos: Optional[QPoint] = None
        self._last_dpr: float = 1.0
        self._screen_signal_connected: bool = False
        self._is_snapping: bool = False
        self._cached_bg_size: tuple[int, int] = (0, 0)
        self._cached_bg_path: Optional[QPainterPath] = None

        self._apply_window_flags()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(140, 64)
        self.setGeometry(config.window_x, config.window_y, config.window_width, config.window_height)
        self._validate_startup_geometry()
        self.setWindowTitle("KITSU DOCKER")
        self.setWindowIcon(create_tray_icon())

        # Root layout
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(6, 5, 6, 5)
        self._root.setSpacing(2)

        # Top HUD Bar (auto-collapses when ultra-thin)
        self.header_bar = QWidget(self)
        self.header_bar.setFixedHeight(26)
        h_lay = QHBoxLayout(self.header_bar)
        h_lay.setContentsMargins(6, 0, 6, 0)
        h_lay.setSpacing(6)

        self.lbl_brand = QLabel("KITSU DOCKER", self.header_bar)
        self.lbl_brand.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        h_lay.addWidget(self.lbl_brand)

        self.page_bar_layout = QHBoxLayout()
        self.page_bar_layout.setSpacing(4)
        h_lay.addLayout(self.page_bar_layout)

        # Kitsu SSO & Active Project controls
        self.btn_kitsu_sso = QPushButton("Login Kitsu", self.header_bar)
        self.btn_kitsu_sso.setFixedHeight(20)
        self.btn_kitsu_sso.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_kitsu_sso.setToolTip("Kitsu SSO Login / Account")
        self.btn_kitsu_sso.clicked.connect(self.open_kitsu_login)
        h_lay.addWidget(self.btn_kitsu_sso)

        self.cmb_kitsu_project = QComboBox(self.header_bar)
        self.cmb_kitsu_project.setFixedHeight(20)
        self.cmb_kitsu_project.setMaximumWidth(145)
        self.cmb_kitsu_project.setToolTip("Active Kitsu Project (Pre-Warmed)")
        self.cmb_kitsu_project.currentIndexChanged.connect(self._on_kitsu_project_changed)
        h_lay.addWidget(self.cmb_kitsu_project)

        self.btn_kitsu_sync = QPushButton("↻", self.header_bar)
        self.btn_kitsu_sync.setFixedSize(22, 20)
        self.btn_kitsu_sync.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_kitsu_sync.setToolTip("Force Sync Kitsu Edge Cache")
        self.btn_kitsu_sync.clicked.connect(lambda: self._trigger_kitsu_warm(force=True))
        h_lay.addWidget(self.btn_kitsu_sync)

        h_lay.addStretch(1)

        self.lbl_telemetry = QLabel("CPU --% • RAM --%", self.header_bar)
        self.lbl_telemetry.setFont(QFont("Consolas", 8))
        h_lay.addWidget(self.lbl_telemetry)

        self.btn_palette = QPushButton("🎨", self.header_bar)
        self.btn_palette.setFixedSize(22, 20)
        self.btn_palette.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_palette.setToolTip("Theme & Color Studio (Sync All Apps)")
        self.btn_palette.clicked.connect(self.open_theme_studio)
        h_lay.addWidget(self.btn_palette)

        self.btn_info = QPushButton("i", self.header_bar)
        self.btn_info.setFixedSize(22, 20)
        self.btn_info.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.btn_info.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_info.setToolTip("Info & Changelog")
        self.btn_info.clicked.connect(self.open_info)
        h_lay.addWidget(self.btn_info)

        self.btn_settings = QPushButton("⚙", self.header_bar)
        self.btn_settings.setFixedSize(22, 20)
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.setToolTip("Settings")
        self.btn_settings.clicked.connect(self.open_settings)
        h_lay.addWidget(self.btn_settings)

        self.btn_min = QPushButton("—", self.header_bar)
        self.btn_min.setFixedSize(22, 20)
        self.btn_min.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_min.setToolTip("Minimize to Tray")
        self.btn_min.clicked.connect(self.hide)
        h_lay.addWidget(self.btn_min)

        self._root.addWidget(self.header_bar)

        # Responsive Grid
        self.grid = ResponsiveDeckGrid(self.theme, self)
        self.grid.set_layout_mode(config.layout_mode)
        self.grid.set_animation_style(config.running_animation)
        self.grid.app_clicked.connect(self._on_app_clicked)
        self.grid.files_dropped.connect(self._on_files_dropped)
        self.grid.context_requested.connect(self._on_button_context)
        self.grid.app_reordered.connect(self._on_app_reordered)
        self._root.addWidget(self.grid, 1)

        # Floating HUD Status Toast
        self.lbl_toast = QLabel("", self)
        self.lbl_toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.lbl_toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_toast.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.lbl_toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(2200)
        self._toast_timer.timeout.connect(self.lbl_toast.hide)

        # Auto-Hide Edge Drawer state
        self._edge_hidden = False
        self._edge_expanded_geom: Optional[QRect] = None
        self._edge_hide_timer = QTimer(self)
        self._edge_hide_timer.setSingleShot(True)
        self._edge_hide_timer.setInterval(450)
        self._edge_hide_timer.timeout.connect(self._collapse_to_edge)

        # Shared 0%-Idle-CPU Animation Clock
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)
        self._anim_timer.timeout.connect(self._tick_animation)

        # Debounced multi-monitor DPI refresh & post-move edge snap timers
        self._dpi_refresh_timer = QTimer(self)
        self._dpi_refresh_timer.setSingleShot(True)
        self._dpi_refresh_timer.setInterval(45)
        self._dpi_refresh_timer.timeout.connect(self._refresh_after_screen_or_dpi_change)

        self._snap_timer = QTimer(self)
        self._snap_timer.setSingleShot(True)
        self._snap_timer.setInterval(80)
        self._snap_timer.timeout.connect(self._snap_if_single_screen)

        self._save_geom_timer = QTimer(self)
        self._save_geom_timer.setSingleShot(True)
        self._save_geom_timer.setInterval(400)
        self._save_geom_timer.timeout.connect(self._persist_geometry_now)

        # Kitsu SSO, Edge Gateway & Pre-Warmer
        self.kitsu_auth = KitsuAuthManager()
        self.kitsu_gateway = KitsuEdgeGateway(self.kitsu_auth)
        self.kitsu_sync = KitsuSyncEngine(self.kitsu_auth, self.kitsu_gateway)

        self._last_warm_summary: Dict[str, Any] = {}

        # Engine, Monitor, Hotkey, Companion API, Tray
        self.launcher = HyperLaunchEngine(self.config, kitsu_auth=self.kitsu_auth)
        self.monitor: Optional[DockMonitorThread] = None
        self.hotkey_listener: Optional[GlobalHotkeyListener] = None
        self.companion_server: Optional[CompanionAPIServer] = None
        self.tray_icon: Optional[QSystemTrayIcon] = None

        self._sig_summon.connect(self.summon_dock)
        self._sig_api_launch.connect(lambda aid, fn, args: self._launch_by_id(aid, force_new=fn, extra_args=args))
        self._sig_api_stop.connect(self._stop_by_id)
        self._sig_api_page.connect(self._switch_page_by_key)
        self._sig_kitsu_synced.connect(self._on_kitsu_synced)
        self._sig_toast.connect(self.show_toast)

        sync_plugins_into_config(self.config)
        self._plugins_rescan_timer = QTimer(self)
        self._plugins_rescan_timer.setSingleShot(True)
        self._plugins_rescan_timer.setInterval(400)
        self._plugins_rescan_timer.timeout.connect(self.rescan_plugins)
        self._plugins_watcher: Optional[QFileSystemWatcher] = None

        self._rebuild_page_buttons()
        self._load_active_page()
        self._update_kitsu_ui_state()
        self._apply_theme_styles()
        self._update_header_visibility()

        if self._start_services:
            self._init_tray()
            self._start_background_services()
            self._init_plugins_watcher()

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
        if self.config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _init_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(create_tray_icon(), self)
        self.tray_icon.setToolTip("KITSU DOCKER — Sci-Fi Pipeline Launcher")
        menu = QMenu()
        act_show = menu.addAction("Show / Summon Dock")
        act_show.triggered.connect(self.summon_dock)
        act_fit = menu.addAction("Fit / Center on Current Screen")
        act_fit.triggered.connect(self.fit_to_current_screen)
        act_kitsu = menu.addAction("Kitsu SSO Login / Account...")
        act_kitsu.triggered.connect(self.open_kitsu_login)
        act_info = menu.addAction("Info && Changelog...")
        act_info.triggered.connect(self.open_info)
        act_settings = menu.addAction("Settings...")
        act_settings.triggered.connect(self.open_settings)
        menu.addSeparator()
        act_quit = menu.addAction("Quit KITSU DOCKER")
        act_quit.triggered.connect(QApplication.quit)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.summon_dock()

    def _start_background_services(self) -> None:
        self.launcher.ensure_warm_pool()

        self.monitor = DockMonitorThread(self.config, warm_pid_provider=self.launcher.get_warm_pid, parent=self)
        self.monitor.status_updated.connect(self._on_status_updated)
        self.monitor.telemetry_updated.connect(self._on_telemetry_updated)
        self.monitor.start()

        if self.config.hotkey_enabled:
            self.hotkey_listener = GlobalHotkeyListener(self.config.hotkey_combo, lambda: self._sig_summon.emit())
            self.hotkey_listener.start()

        if self.config.companion_enabled:
            self.companion_server = CompanionAPIServer(
                host=self.config.companion_host,
                port=self.config.companion_port,
                token=self.config.companion_token,
                status_provider=self._build_api_status,
                on_launch=self._api_launch_handler,
                on_stop=self._api_stop_handler,
                on_page=self._api_page_handler,
                kitsu_auth=self.kitsu_auth,
                kitsu_gateway=self.kitsu_gateway,
                kitsu_sync=self.kitsu_sync,
            )
            self.companion_server.start()

        if self.kitsu_auth.url:
            self._trigger_kitsu_warm(force=False)

    def _apply_theme_styles(self) -> None:
        t = self.theme
        mode = getattr(t, "style_mode", "hud")
        if mode == "liquid_glass":
            self.header_bar.setStyleSheet(
                "QWidget#dock_header { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, "
                "stop:0 rgba(36, 40, 52, 210), stop:1 rgba(16, 18, 25, 225)); "
                "border-top-left-radius: 15px; border-top-right-radius: 15px; "
                "border-bottom: 1px solid rgba(255, 255, 255, 48); }"
            )
            self.lbl_brand.setStyleSheet(f"color: {t.text_primary}; letter-spacing: 0.9px; font-weight: 700; background: transparent;")
            self.lbl_telemetry.setStyleSheet(f"color: {t.text_secondary}; font-family: 'Consolas', monospace; background: transparent;")
            btn_css = (
                f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(54,60,76,185), stop:1 rgba(22,25,34,210)); "
                f"color: {t.text_primary}; border: 1px solid rgba(255, 255, 255, 95); border-radius: 10px; }}"
                f"QPushButton:hover {{ color: #FFFFFF; border-color: rgba(255, 255, 255, 180); "
                f"background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(74,82,102,210), stop:1 rgba(32,36,48,225)); }}"
                f"QPushButton:pressed {{ padding-top: 2px; background: rgba(10, 12, 18, 235); border-color: {t.accent_primary}; }}"
            )
            cmb_css = (
                f"QComboBox {{ background: rgba(14, 17, 24, 215); color: {t.text_primary}; "
                f"border: 1px solid rgba(255, 255, 255, 72); border-radius: 10px; padding: 0 10px; font-size: 10px; }}"
                f"QComboBox::drop-down {{ border: none; width: 14px; }}"
            )
        elif mode == "deep_teal_neumorph":
            self.header_bar.setStyleSheet(
                f"QWidget#dock_header {{ background: {t.bg_secondary}; "
                f"border-top-left-radius: 15px; border-top-right-radius: 15px; "
                f"border-bottom: 1px solid {t.border_idle}; }}"
            )
            self.lbl_brand.setStyleSheet(f"color: {t.text_primary}; letter-spacing: 0.9px; font-weight: 700; background: transparent;")
            self.lbl_telemetry.setStyleSheet(f"color: {t.accent_primary}; font-family: 'Consolas', monospace; background: transparent;")
            btn_css = (
                f"QPushButton {{ background: {t.bg_button_idle}; color: {t.text_secondary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 9px; }}"
                f"QPushButton:hover {{ color: {t.accent_primary}; border-color: {t.accent_primary}; background: {t.bg_button_hover}; }}"
                f"QPushButton:pressed {{ padding-top: 2px; background: {t.bg_input}; border-color: {t.accent_primary}; }}"
            )
            cmb_css = (
                f"QComboBox {{ background: {t.bg_input}; color: {t.text_primary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 9px; padding: 0 8px; font-size: 10px; }}"
                f"QComboBox::drop-down {{ border: none; width: 14px; }}"
            )
        elif mode == "studio":
            self.header_bar.setStyleSheet(
                f"QWidget#dock_header {{ background: {t.bg_secondary}; border-top-left-radius: 11px; border-top-right-radius: 11px; border-bottom: 1px solid {t.border_idle}; }}"
            )
            self.lbl_brand.setStyleSheet(f"color: {t.text_primary}; letter-spacing: 0.8px; font-weight: 700;")
            self.lbl_telemetry.setStyleSheet(f"color: {t.text_secondary}; font-family: 'Consolas', monospace;")
            btn_css = (
                f"QPushButton {{ background: {t.bg_button_idle}; color: {t.text_secondary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 6px; }}"
                f"QPushButton:hover {{ color: {t.text_primary}; border-color: {t.accent_primary}; background: {t.bg_button_hover}; }}"
                f"QPushButton:pressed {{ padding-top: 2px; background: {t.bg_input}; border-color: {t.accent_primary}; }}"
            )
            cmb_css = (
                f"QComboBox {{ background: {t.bg_button_idle}; color: {t.text_primary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 6px; padding: 0 8px; font-size: 10px; }}"
                f"QComboBox::drop-down {{ border: none; width: 14px; }}"
            )
        else:
            self.header_bar.setStyleSheet("")
            self.lbl_brand.setStyleSheet(f"color: {t.accent_primary}; letter-spacing: 1.5px;")
            self.lbl_telemetry.setStyleSheet(f"color: {t.accent_secondary};")
            btn_css = (
                f"QPushButton {{ background: {t.bg_button_idle}; color: {t.text_secondary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 4px; }}"
                f"QPushButton:hover {{ color: {t.accent_primary}; border-color: {t.accent_primary}; }}"
            )
            cmb_css = (
                f"QComboBox {{ background: {t.bg_button_idle}; color: {t.text_primary}; "
                f"border: 1px solid {t.border_idle}; border-radius: 4px; padding: 0 6px; font-size: 10px; }}"
                f"QComboBox::drop-down {{ border: none; width: 14px; }}"
            )
        self.btn_palette.setStyleSheet(btn_css)
        self.btn_info.setStyleSheet(btn_css)
        self.btn_settings.setStyleSheet(btn_css)
        self.btn_min.setStyleSheet(btn_css)
        self.btn_kitsu_sync.setStyleSheet(btn_css)
        self.cmb_kitsu_project.setStyleSheet(cmb_css)
        self._update_kitsu_ui_state()
        self._style_page_buttons()

    def _rebuild_page_buttons(self) -> None:
        while self.page_bar_layout.count():
            item = self.page_bar_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._page_buttons: List[QPushButton] = []
        for idx, page in enumerate(self.config.pages):
            btn = QPushButton(page.name.replace("&", "&&"), self.header_bar)
            btn.setFixedHeight(20)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self.switch_page(i))
            self.page_bar_layout.addWidget(btn)
            self._page_buttons.append(btn)
        self._style_page_buttons()

    def _style_page_buttons(self) -> None:
        t = self.theme
        mode = getattr(t, "style_mode", "hud")
        is_modern = mode in ("studio", "liquid_glass", "deep_teal_neumorph")
        for idx, btn in enumerate(getattr(self, "_page_buttons", [])):
            active = idx == self.config.active_page_index
            if is_modern:
                if active:
                    if mode == "liquid_glass":
                        btn.setStyleSheet(
                            f"QPushButton {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #977BFF, stop:0.5 {t.accent_primary}, stop:1 #5236C9); "
                            f"color: #FFFFFF; border: 1px solid rgba(255, 255, 255, 145); border-radius: 10px; padding: 0 12px; font-weight: 700; font-size: 10px; }}"
                        )
                    else:
                        btn.setStyleSheet(
                            f"QPushButton {{ background: {t.accent_primary}; color: {getattr(t, 'accent_fg', '#18191D')}; "
                            f"border: none; border-radius: 10px; padding: 0 11px; font-weight: 700; font-size: 10px; }}"
                        )
                else:
                    idle_bg = "qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(48,54,70,175), stop:1 rgba(20,23,32,205))" if mode == "liquid_glass" else t.bg_button_idle
                    hover_bg = "qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(68,75,96,205), stop:1 rgba(30,34,46,225))" if mode == "liquid_glass" else t.bg_button_hover
                    idle_bd = "rgba(255, 255, 255, 68)" if mode == "liquid_glass" else t.border_idle
                    btn.setStyleSheet(
                        f"QPushButton {{ background: {idle_bg}; color: {t.text_secondary}; "
                        f"border: 1px solid {idle_bd}; border-radius: 10px; padding: 0 11px; font-weight: 600; font-size: 10px; }}"
                        f"QPushButton:hover {{ color: {t.text_primary}; border-color: {t.accent_primary}; background: {hover_bg}; }}"
                        f"QPushButton:pressed {{ padding-top: 2px; background: {t.bg_input}; border-color: {t.accent_primary}; }}"
                    )
            elif active:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {t.bg_button_active}; color: {t.accent_primary}; "
                    f"border: 1px solid {t.accent_primary}; border-radius: 4px; padding: 0 8px; font-weight: bold; font-size: 10px; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {t.text_muted}; "
                    f"border: 1px solid {t.border_idle}; border-radius: 4px; padding: 0 8px; font-size: 10px; }}"
                    f"QPushButton:hover {{ color: {t.text_primary}; border-color: {t.accent_primary}; }}"
                )

    def _load_active_page(self) -> None:
        apps = self.config.get_page_apps()
        self.grid.set_apps(apps)
        self._sync_animation_clock()

    def switch_page(self, index: int) -> None:
        if 0 <= index < len(self.config.pages):
            self.config.active_page_index = index
            self._style_page_buttons()
            self._load_active_page()

    def _switch_page_by_key(self, target: str) -> None:
        if target.isdigit():
            self.switch_page(int(target))
            return
        for idx, p in enumerate(self.config.pages):
            if p.id == target or p.name.lower() == target.lower():
                self.switch_page(idx)
                return

    def _update_header_visibility(self) -> None:
        collapse = self.height() < 95 or self.width() < 220
        show_hdr = not collapse
        if self.header_bar.isVisible() != show_hdr:
            self.header_bar.setVisible(show_hdr)
        show_brand = self.width() >= 480
        if self.lbl_brand.isVisible() != show_brand:
            self.lbl_brand.setVisible(show_brand)
        if self.btn_kitsu_sso.isVisible() != show_hdr:
            self.btn_kitsu_sso.setVisible(show_hdr)
        show_proj = self.kitsu_auth.is_authenticated and self.width() >= 470
        if self.cmb_kitsu_project.isVisible() != show_proj:
            self.cmb_kitsu_project.setVisible(show_proj)
        if self.btn_kitsu_sync.isVisible() != show_proj:
            self.btn_kitsu_sync.setVisible(show_proj)
        show_tel = self.config.show_telemetry and self.width() >= 640
        if self.lbl_telemetry.isVisible() != show_tel:
            self.lbl_telemetry.setVisible(show_tel)

    def _sync_animation_clock(self) -> None:
        needs = any(btn.needs_animation() for btn in self.grid.buttons.values())
        if needs and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not needs and self._anim_timer.isActive():
            self._anim_timer.stop()

    def _tick_animation(self) -> None:
        self._anim_phase = (self._anim_phase + 0.025) % 1.0
        any_needed = False
        for btn in self.grid.buttons.values():
            if btn.needs_animation():
                any_needed = True
                btn.advance_animation(self._anim_phase)
        if not any_needed:
            self._anim_timer.stop()

    def _on_status_updated(self, status: Dict[str, Dict[str, Any]]) -> None:
        self._runtime_status = status
        for aid, btn in self.grid.buttons.items():
            info = status.get(aid, {})
            btn.set_runtime_state(
                running=bool(info.get("running", False)),
                pids=list(info.get("pids", [])),
                ram_mb=float(info.get("ram_mb", 0.0)),
            )
        self._sync_animation_clock()

    def _on_telemetry_updated(self, tel: Dict[str, Any]) -> None:
        self._telemetry = tel
        cpu = tel.get("cpu_pct", 0.0)
        ram = tel.get("ram_pct", 0.0)
        gpu = tel.get("gpu_pct")
        text = f"CPU {cpu:.0f}% • RAM {ram:.0f}%"
        if gpu is not None:
            text += f" • GPU {gpu:.0f}%"
        self.lbl_telemetry.setText(text)

    def _on_app_clicked(self, app_id: str, force_new: bool) -> None:
        self._launch_by_id(app_id, force_new=force_new)

    def _launch_by_id(self, app_id: str, force_new: bool = False, extra_args: Optional[List[str]] = None) -> None:
        app = self.config.get_app(app_id)
        if not app:
            return
        btn = self.grid.buttons.get(app_id)
        pids = list(self._runtime_status.get(app_id, {}).get("pids", []))
        if btn and (not pids or force_new) and app.kind == "app":
            btn.set_booting(True)
            self._sync_animation_clock()
            QTimer.singleShot(3500, lambda b=btn: b.set_booting(False))

        if app.kind == "macro":
            acc_delay = 0
            for step in app.macro_steps:
                acc_delay += int(step.get("delay_ms", 0))
                tid = str(step.get("app_id", ""))
                if tid:
                    QTimer.singleShot(acc_delay, lambda t=tid: self._launch_by_id(t))
            return

        def _worker() -> None:
            res = self.launcher.launch_app(
                app,
                running_pids=pids,
                force_new=force_new,
                extra_args=extra_args,
            )
            if res.message:
                color = self.theme.accent_secondary if res.ok else self.theme.danger
                prefix = "⚡ " if res.tier == "warm" else ("✓ " if res.ok else "✕ ")
                self._sig_toast.emit(f"{prefix}{res.message}", color)
            if res.ok and self.config.summon_auto_hide and res.tier != "macro":
                QTimer.singleShot(0, self.hide)

        threading.Thread(target=_worker, daemon=True, name=f"Launch-{app_id}").start()

    def _on_files_dropped(self, app_id: str, paths: List[str]) -> None:
        app = self.config.get_app(app_id)
        if not app:
            return
        pids = list(self._runtime_status.get(app_id, {}).get("pids", []))
        btn = self.grid.buttons.get(app_id)
        if btn:
            btn.set_booting(True)
            self._sync_animation_clock()
            QTimer.singleShot(3000, lambda b=btn: b.set_booting(False))
        threading.Thread(
            target=lambda: self.launcher.handle_drop(app, paths, running_pids=pids),
            daemon=True,
            name=f"Drop-{app_id}",
        ).start()

    def _stop_by_id(self, app_id: str) -> None:
        pids = list(self._runtime_status.get(app_id, {}).get("pids", []))
        if pids:
            self.launcher.stop_app(pids)

    def _on_button_context(self, app_id: str, global_pos: QPoint) -> None:
        app = self.config.get_app(app_id)
        if not app:
            return
        pids = list(self._runtime_status.get(app_id, {}).get("pids", []))
        menu = QMenu(self)
        act_launch = menu.addAction("Bring to Front" if pids else f"Launch {app.label}")
        act_launch.triggered.connect(lambda: self._launch_by_id(app_id, force_new=False))

        if app.kind == "app":
            act_new = menu.addAction("Launch New Instance")
            act_new.triggered.connect(lambda: self._launch_by_id(app_id, force_new=True))

        for sec in app.secondary_actions:
            act_sec = menu.addAction(str(sec.get("label", "Action")))
            act_sec.triggered.connect(lambda _c=False, s=sec: self.launcher.run_secondary_action(s))

        if pids:
            menu.addSeparator()
            act_restart = menu.addAction("Restart App")
            act_restart.triggered.connect(lambda: (self._stop_by_id(app_id), QTimer.singleShot(350, lambda: self._launch_by_id(app_id, force_new=True))))
            act_stop = menu.addAction("Stop / Kill Process")
            act_stop.triggered.connect(lambda: self._stop_by_id(app_id))

        if app.working_dir:
            menu.addSeparator()
            act_folder = menu.addAction("Open Folder")
            act_folder.triggered.connect(lambda: open_path_in_os(app.working_dir))

        menu.addSeparator()
        act_edit_btn = menu.addAction("Edit Button...")
        act_edit_btn.triggered.connect(lambda: self._edit_button(app_id))
        act_dock = menu.addAction("Dock Settings...")
        act_dock.triggered.connect(self.open_settings)
        menu.exec(global_pos)

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        menu = QMenu(self)
        act_top = menu.addAction("Always on Top")
        act_top.setCheckable(True)
        act_top.setChecked(self.config.always_on_top)
        act_top.triggered.connect(self._toggle_always_on_top)

        act_lock = menu.addAction("Lock Position && Size")
        act_lock.setCheckable(True)
        act_lock.setChecked(self.config.lock_geometry)
        act_lock.triggered.connect(self._toggle_lock)

        act_edge = menu.addAction("Auto-Hide Edge Drawer")
        act_edge.setCheckable(True)
        act_edge.setChecked(self.config.auto_hide_edge)
        act_edge.triggered.connect(self._toggle_auto_hide_edge)

        act_palette = menu.addAction("Quick Launch (Ctrl+K)...")
        act_palette.triggered.connect(self.open_command_palette)

        layout_menu = menu.addMenu("Layout Mode")
        for label, val in [("Auto", "auto"), ("Horizontal (8×1)", "horizontal"), ("Vertical (1×8)", "vertical"), ("Grid 4×2", "grid_4x2"), ("Grid 2×4", "grid_2x4"), ("Grid 3×3", "grid_3x3")]:
            a = layout_menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.config.layout_mode == val)
            a.triggered.connect(lambda _c=False, v=val: self._set_layout_mode(v))

        theme_menu = menu.addMenu("Theme Preset")
        act_studio = theme_menu.addAction("🎨 Theme & Color Studio...")
        act_studio.triggered.connect(self.open_theme_studio)
        theme_menu.addSeparator()
        for key, th in THEMES.items():
            a = theme_menu.addAction(th.name)
            a.setCheckable(True)
            a.setChecked(self.config.theme == key)
            a.triggered.connect(lambda _c=False, k=key: self._set_theme(k))

        menu.addSeparator()
        act_kitsu = menu.addAction("Kitsu SSO Login / Account...")
        act_kitsu.triggered.connect(self.open_kitsu_login)
        if self.kitsu_auth.is_authenticated:
            act_sync = menu.addAction("Force Sync Kitsu Cache")
            act_sync.triggered.connect(lambda: self._trigger_kitsu_warm(force=True))
            act_logout = menu.addAction("Logout Kitsu")
            act_logout.triggered.connect(self._logout_kitsu)
        menu.addSeparator()
        act_open_plugins = menu.addAction("Open Plugins Folder")
        act_open_plugins.triggered.connect(lambda: open_path_in_os(str(ensure_plugins_dir())))
        act_rescan_plugins = menu.addAction("Rescan Plugins")
        act_rescan_plugins.triggered.connect(self.rescan_plugins)
        menu.addSeparator()
        act_fit = menu.addAction("Fit / Center on Current Screen")
        act_fit.triggered.connect(self.fit_to_current_screen)
        act_info = menu.addAction("Info && Changelog...")
        act_info.triggered.connect(self.open_info)
        act_settings = menu.addAction("Settings...")
        act_settings.triggered.connect(self.open_settings)
        act_hide = menu.addAction("Minimize to Tray")
        act_hide.triggered.connect(self.hide)
        act_quit = menu.addAction("Quit")
        act_quit.triggered.connect(QApplication.quit)
        menu.exec(event.globalPos())

    def _toggle_always_on_top(self, checked: bool) -> None:
        self.config.always_on_top = checked
        self._apply_window_flags()
        self.show()

    def _toggle_lock(self, checked: bool) -> None:
        self.config.lock_geometry = checked

    def _toggle_auto_hide_edge(self, checked: bool) -> None:
        self.config.auto_hide_edge = checked
        if not checked and self._edge_hidden:
            self._expand_from_edge()

    def show_toast(self, message: str, color: str = "") -> None:
        if not message or self._edge_hidden:
            return
        c = color or self.theme.accent_primary
        self.lbl_toast.setText(message)
        self.lbl_toast.setStyleSheet(
            f"background: rgba(11, 15, 23, 225); color: {c}; "
            f"border: 1px solid {c}; border-radius: 10px; padding: 3px 12px;"
        )
        self.lbl_toast.adjustSize()
        tw = min(self.width() - 24, max(140, self.lbl_toast.width() + 8))
        th = self.lbl_toast.height()
        self.lbl_toast.setGeometry((self.width() - tw) // 2, self.height() - th - 10, tw, th)
        self.lbl_toast.show()
        self.lbl_toast.raise_()
        self._toast_timer.start()

    def _on_app_reordered(self, src_id: str, dst_id: str) -> None:
        page = self.config.get_active_page()
        if src_id in page.app_ids and dst_id in page.app_ids and src_id != dst_id:
            s_idx = page.app_ids.index(src_id)
            d_idx = page.app_ids.index(dst_id)
            page.app_ids.insert(d_idx, page.app_ids.pop(s_idx))
            self._load_active_page()
            if self._persist_config:
                try:
                    save_config(self.config)
                except Exception:
                    pass
            self.show_toast("Reordered dock buttons", self.theme.accent_primary)

    def _edit_button(self, app_id: str) -> None:
        app = self.config.get_app(app_id)
        if not app:
            return
        dlg = ButtonEditorDialog(app, self.config.theme, self)
        if dlg.exec() == ButtonEditorDialog.DialogCode.Accepted:
            self._load_active_page()
            if self._persist_config:
                try:
                    save_config(self.config)
                except Exception:
                    pass
            self.show_toast(f"Updated {app.label}", self.theme.accent_secondary)

    def open_command_palette(self) -> None:
        dlg = CommandPalette(self.config, kitsu_projects=self.kitsu_sync.projects, parent=self)
        dlg.action_triggered.connect(self._on_palette_action)
        pos = self.mapToGlobal(QPoint(max(0, (self.width() - dlg.width()) // 2), 32))
        dlg.move(pos)
        dlg.exec()

    def _on_palette_action(self, kind: str, payload: str) -> None:
        if kind == "app":
            self._launch_by_id(payload)
        elif kind == "project":
            idx = self.cmb_kitsu_project.findData(payload)
            if idx >= 0:
                self.cmb_kitsu_project.setCurrentIndex(idx)
        elif kind == "action":
            if payload == "kitsu_login":
                self.open_kitsu_login()
            elif payload == "kitsu_sync":
                self._trigger_kitsu_warm(force=True)
            elif payload == "open_plugins":
                open_path_in_os(str(ensure_plugins_dir()))
            elif payload == "rescan_plugins":
                self.rescan_plugins()
            elif payload == "settings":
                self.open_settings()
            elif payload == "info":
                self.open_info()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._edge_hide_timer.stop()
        if self._edge_hidden:
            self._expand_from_edge()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        if self.config.auto_hide_edge and not self._edge_hidden and not self.config.lock_geometry:
            self._edge_hide_timer.start()
        super().leaveEvent(event)

    def _collapse_to_edge(self) -> None:
        if not self.config.auto_hide_edge or self._edge_hidden:
            return
        screen = self._resolve_target_screen()
        if not screen:
            return
        avail = screen.availableGeometry()
        cur = self.geometry()
        self._edge_expanded_geom = QRect(cur)
        d_left = abs(cur.left() - avail.left())
        d_right = abs(avail.right() - cur.right())
        d_top = abs(cur.top() - avail.top())
        d_min = min(d_left, d_right, d_top)
        self._edge_hidden = True
        self.header_bar.setVisible(False)
        self.grid.setVisible(False)
        if d_min == d_top:
            self.setGeometry(cur.x(), avail.top(), cur.width(), 10)
        elif d_min == d_right:
            self.setGeometry(avail.right() - 9, cur.y(), 10, cur.height())
        else:
            self.setGeometry(avail.left(), cur.y(), 10, cur.height())

    def _expand_from_edge(self) -> None:
        if not self._edge_hidden:
            return
        self._edge_hidden = False
        self.grid.setVisible(True)
        if self._edge_expanded_geom is not None:
            self.setGeometry(self._edge_expanded_geom)
        self._update_header_visibility()

    def _set_layout_mode(self, mode: str) -> None:
        self.config.layout_mode = mode
        self.grid.set_layout_mode(mode)

    def _sync_shared_theme(self) -> None:
        try:
            preset = self.config.theme
            if preset in self.config.custom_themes:
                tokens = resolve_tokens("score_studio", {**self.config.custom_themes[preset], **self.config.theme_overrides})
            else:
                tokens = resolve_tokens(preset, self.config.theme_overrides)
            save_shared_theme(preset, getattr(self.theme, "style_mode", "studio"), tokens)
        except Exception:
            pass

    def _set_theme(self, key: str) -> None:
        self.config.theme = key
        self.config.theme_overrides = {}
        self.config.theme_style_override = ""
        self.theme = resolve_dock_theme(key, None, None, self.config.custom_themes)
        self.grid.set_theme(self.theme)
        self._apply_theme_styles()
        self.update()
        self._sync_shared_theme()
        save_config(self.config)

    def open_theme_studio(self) -> None:
        from kitsu_docker.widgets.theme_studio_dialog import ThemeStudioDialog

        dlg = ThemeStudioDialog(self.config, self._apply_custom_theme, self)
        dlg.exec()

    def _apply_custom_theme(self, preset_key: str, style_mode: str, tokens: Dict[str, str]) -> None:
        self.config.theme = preset_key
        self.config.theme_style_override = style_mode
        self.config.theme_overrides = dict(tokens)
        self.theme = resolve_dock_theme(preset_key, style_mode, tokens, self.config.custom_themes)
        self.grid.set_theme(self.theme)
        self._apply_theme_styles()
        self.update()
        try:
            save_shared_theme(preset_key, style_mode, tokens)
            save_config(self.config)
        except Exception:
            pass

    def summon_dock(self) -> None:
        """Raise and focus KITSU DOCKER (optionally centered near cursor)."""
        if self.config.summon_near_cursor and not self.config.lock_geometry:
            pos = QCursor.pos()
            screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
            if screen:
                avail = screen.availableGeometry()
                nx = max(avail.left(), min(pos.x() - self.width() // 2, avail.right() - self.width()))
                ny = max(avail.top(), min(pos.y() - self.height() // 2, avail.bottom() - self.height()))
                self.move(nx, ny)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _init_plugins_watcher(self) -> None:
        pdir = str(ensure_plugins_dir())
        self._plugins_watcher = QFileSystemWatcher([pdir], self)
        self._plugins_watcher.directoryChanged.connect(lambda _path: self._plugins_rescan_timer.start())

    def rescan_plugins(self) -> None:
        if sync_plugins_into_config(self.config):
            self._rebuild_page_buttons()
            self._load_active_page()
            if self._persist_config:
                try:
                    save_config(self.config)
                except Exception:
                    pass

    def open_kitsu_login(self) -> None:
        dlg = KitsuLoginDialog(self.kitsu_auth, self.config.theme, self)
        dlg.exec()
        if dlg.logged_out:
            self.kitsu_gateway.clear_all_cache()
            self.kitsu_sync.projects = []
        self._update_kitsu_ui_state()
        self._update_header_visibility()
        if self.kitsu_auth.is_authenticated:
            self._trigger_kitsu_warm(force=False)

    def _trigger_kitsu_warm(self, force: bool = False) -> None:
        if not self.kitsu_auth.url:
            return
        self.btn_kitsu_sync.setEnabled(False)
        self.kitsu_sync.warm_async(
            project_id=self.kitsu_auth.active_project_id,
            force=force,
            on_done=lambda summary: self._sig_kitsu_synced.emit(summary),
        )

    def _on_kitsu_synced(self, summary: dict) -> None:
        self._last_warm_summary = summary if isinstance(summary, dict) else {}
        self.btn_kitsu_sync.setEnabled(True)
        self._update_kitsu_ui_state()
        self._update_header_visibility()
        if self._last_warm_summary.get("ok"):
            sh = self._last_warm_summary.get("shots", 0)
            th = self._last_warm_summary.get("thumbs", 0)
            self.show_toast(f"🟢 Kitsu synced: {sh} shots, {th} thumbs", "#22C55E")

    def _on_kitsu_project_changed(self, idx: int) -> None:
        if idx < 0:
            return
        pid = str(self.cmb_kitsu_project.itemData(idx) or "")
        pname = self.cmb_kitsu_project.itemText(idx)
        if pid and pid != self.kitsu_auth.active_project_id:
            self.kitsu_auth.set_active_project(pid, pname)
            self.kitsu_gateway._bump_epoch("project_changed", pid)
            self._trigger_kitsu_warm(force=False)

    def _update_kitsu_ui_state(self) -> None:
        t = self.theme
        if self.kitsu_auth.is_authenticated:
            uname = self.kitsu_auth.user.get("full_name") or self.kitsu_auth.email or "Connected"
            short = uname.split()[0][:12]
            self.btn_kitsu_sso.setText(f"● {short}")
            stats = self.kitsu_gateway.get_cache_stats()
            proj_name = self.kitsu_auth.active_project_name or self.kitsu_auth.active_project_id or "(None)"
            shots_w = self._last_warm_summary.get("shots", "-")
            thumbs_w = self._last_warm_summary.get("thumbs", "-")
            self.btn_kitsu_sso.setToolTip(
                f"Kitsu SSO: {uname}\n"
                f"Server: {self.kitsu_auth.url}\n"
                f"Active Project: {proj_name}\n"
                f"Edge Cache: {stats['hit_rate_pct']}% hit ({stats['l1_entries']} L1)\n"
                f"Pre-Warmed: {shots_w} shots, {thumbs_w} thumbs"
            )
            self.btn_kitsu_sso.setStyleSheet(
                f"QPushButton {{ background: {t.bg_button_idle}; color: #22C55E; "
                f"border: 1px solid #22C55E; border-radius: 4px; padding: 0 7px; font-size: 10px; font-weight: bold; }}"
            )
            self.cmb_kitsu_project.blockSignals(True)
            self.cmb_kitsu_project.clear()
            projects = self.kitsu_sync.projects
            sel = -1
            for i, p in enumerate(projects):
                pid = str(p.get("id") or "")
                pname = str(p.get("name") or pid)
                self.cmb_kitsu_project.addItem(pname, pid)
                if pid == self.kitsu_auth.active_project_id:
                    sel = i
            if sel >= 0:
                self.cmb_kitsu_project.setCurrentIndex(sel)
            elif self.kitsu_auth.active_project_name and self.cmb_kitsu_project.count() == 0:
                self.cmb_kitsu_project.addItem(self.kitsu_auth.active_project_name, self.kitsu_auth.active_project_id)
            self.cmb_kitsu_project.blockSignals(False)
        else:
            self.btn_kitsu_sso.setText("Login Kitsu")
            self.btn_kitsu_sso.setToolTip("Click to sign in to Kitsu SSO & enable Edge Cache")
            self.btn_kitsu_sso.setStyleSheet(
                f"QPushButton {{ background: {t.bg_button_idle}; color: {t.accent_primary}; "
                f"border: 1px solid {t.accent_primary}; border-radius: 4px; padding: 0 7px; font-size: 10px; font-weight: bold; }}"
                f"QPushButton:hover {{ background: {t.bg_button_hover}; }}"
            )
            self.cmb_kitsu_project.blockSignals(True)
            self.cmb_kitsu_project.clear()
            self.cmb_kitsu_project.blockSignals(False)

    def _logout_kitsu(self) -> None:
        self.kitsu_auth.logout()
        self.kitsu_gateway.clear_all_cache()
        self.kitsu_sync.projects = []
        self._update_kitsu_ui_state()
        self._update_header_visibility()

    def open_info(self) -> None:
        dlg = InfoDialog(self.config.theme, self)
        dlg.exec()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self.config = dlg.config
            self.launcher.config = self.config
            if self.monitor:
                self.monitor.config = self.config
            self.theme = resolve_dock_theme(
                self.config.theme,
                self.config.theme_style_override or None,
                self.config.theme_overrides,
                self.config.custom_themes,
            )
            self._sync_shared_theme()
            self._apply_window_flags()
            self.show()
            self.grid.set_theme(self.theme)
            self.grid.set_layout_mode(self.config.layout_mode)
            self.grid.set_animation_style(self.config.running_animation)
            self._rebuild_page_buttons()
            self._load_active_page()
            self._apply_theme_styles()
            self._update_header_visibility()
            self.update()
            if self.hotkey_listener:
                if self.config.hotkey_enabled:
                    self.hotkey_listener.update_combo(self.config.hotkey_combo)
                else:
                    self.hotkey_listener.stop()
            save_config(self.config)

    # Companion API handlers (called on HTTP server thread)
    def _build_api_status(self) -> Dict[str, Any]:
        apps_out = []
        for a in self.config.apps:
            st = self._runtime_status.get(a.id, {})
            apps_out.append(
                {
                    "id": a.id,
                    "label": a.label,
                    "subtitle": a.subtitle,
                    "accent_color": a.accent_color,
                    "kind": a.kind,
                    "running": bool(st.get("running", False)),
                    "pids": list(st.get("pids", [])),
                    "ram_mb": float(st.get("ram_mb", 0.0)),
                }
            )
        return {
            "version": self.config.version,
            "active_page_index": self.config.active_page_index,
            "pages": [p.to_dict() for p in self.config.pages],
            "apps": apps_out,
            "telemetry": dict(self._telemetry),
        }

    def _api_launch_handler(self, app_id: str, force_new: bool, args: list) -> Dict[str, Any]:
        if not self.config.get_app(app_id):
            return {"ok": False, "error": f"Unknown app_id: {app_id}"}
        self._sig_api_launch.emit(app_id, force_new, args)
        return {"ok": True, "app_id": app_id}

    def _api_stop_handler(self, app_id: str) -> Dict[str, Any]:
        self._sig_api_stop.emit(app_id)
        return {"ok": True, "app_id": app_id}

    def _api_page_handler(self, target: str) -> Dict[str, Any]:
        self._sig_api_page.emit(target)
        return {"ok": True, "page": target}

    # Keyboard & Wheel shortcuts
    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        key = event.key()
        if (key == Qt.Key.Key_K and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)) or key == Qt.Key.Key_Slash:
            self.open_command_palette()
            return
        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            idx = key - Qt.Key.Key_1
            if idx < len(self.config.pages):
                self.switch_page(idx)
                return
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:  # type: ignore[override]
        if self.header_bar.geometry().contains(event.position().toPoint()) and len(self.config.pages) > 1:
            delta = -1 if event.angleDelta().y() > 0 else 1
            nxt = (self.config.active_page_index + delta) % len(self.config.pages)
            self.switch_page(nxt)
            return
        super().wheelEvent(event)

    # Multi-monitor geometry clamping & DPI refresh
    @staticmethod
    def _clamp_geometry_to_rect(geom: QRect, avail: QRect, min_w: int, min_h: int) -> QRect:
        """Clamp window geometry so it fits cleanly inside target screen's availableGeometry."""
        w = max(min(min_w, avail.width()), min(geom.width(), avail.width()))
        h = max(min(min_h, avail.height()), min(geom.height(), avail.height()))
        x = max(avail.left(), min(geom.x(), avail.right() - w + 1))
        y = max(avail.top(), min(geom.y(), avail.bottom() - h + 1))
        return QRect(x, y, w, h)

    def _resolve_target_screen(self) -> Optional[QScreen]:
        center = self.frameGeometry().center()
        return self.screen() or QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()

    def _validate_startup_geometry(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            return
        cur = self.geometry()
        # Pick screen with largest intersection or nearest/primary
        best_screen: Optional[QScreen] = None
        best_area = 0
        for s in screens:
            inter = cur.intersected(s.availableGeometry())
            area = inter.width() * inter.height() if inter.isValid() else 0
            if area > best_area:
                best_area = area
                best_screen = s
        if best_screen is None:
            best_screen = QGuiApplication.screenAt(cur.center()) or QGuiApplication.primaryScreen()
        if best_screen is not None:
            clamped = self._clamp_geometry_to_rect(
                cur, best_screen.availableGeometry(), self.minimumWidth(), self.minimumHeight()
            )
            if clamped != cur:
                self.setGeometry(clamped)

    def fit_to_current_screen(self) -> None:
        """Clamp and center the dock inside the current screen's available area."""
        screen = self._resolve_target_screen()
        if not screen:
            return
        avail = screen.availableGeometry()
        cur = self.geometry()
        w = min(cur.width(), avail.width())
        h = min(cur.height(), avail.height())
        nx = avail.left() + (avail.width() - w) // 2
        ny = avail.top() + (avail.height() - h) // 2
        self.setGeometry(nx, ny, w, h)
        self._schedule_dpi_refresh()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        wh = self.windowHandle()
        if wh is not None and not self._screen_signal_connected:
            wh.screenChanged.connect(self._on_screen_changed)
            self._screen_signal_connected = True
        self._last_dpr = float(self.devicePixelRatioF() or 1.0)
        self._schedule_dpi_refresh()

    def event(self, ev: QEvent) -> bool:  # type: ignore[override]
        if ev.type() in (QEvent.Type.DevicePixelRatioChange, QEvent.Type.ScreenChangeInternal):
            self._schedule_dpi_refresh()
        return super().event(ev)

    def _on_screen_changed(self, _screen: Optional[QScreen]) -> None:
        self._schedule_dpi_refresh()

    def _schedule_dpi_refresh(self) -> None:
        self._dpi_refresh_timer.start()

    def _refresh_after_screen_or_dpi_change(self) -> None:
        screen = self._resolve_target_screen()
        if screen is not None:
            avail = screen.availableGeometry()
            cur = self.geometry()
            clamped = self._clamp_geometry_to_rect(cur, avail, self.minimumWidth(), self.minimumHeight())
            if clamped != cur:
                self.setGeometry(clamped)

        new_dpr = float(self.devicePixelRatioF() or 1.0)
        if abs(new_dpr - self._last_dpr) > 1e-3:
            self._last_dpr = new_dpr
            # Force clean QBackingStore / WS_EX_LAYERED reallocation after DPI change on Windows
            if sys.platform.startswith("win") and self.isVisible():
                w, h = self.width(), self.height()
                self.resize(w + 1, h)
                self.resize(w, h)

        self._root.invalidate()
        self._root.activate()
        self.grid.relayout()
        self._update_header_visibility()
        self.update()
        for btn in self.grid.buttons.values():
            btn.update()

    # 8-direction resize & drag-move (native OS move/resize first, manual fallback for offscreen)
    def _hit_test_edges(self, pos: QPoint) -> int:
        if self.config.lock_geometry:
            return 0
        edges = 0
        if pos.x() <= RESIZE_MARGIN:
            edges |= 1  # Left
        elif pos.x() >= self.width() - RESIZE_MARGIN:
            edges |= 2  # Right
        if pos.y() <= RESIZE_MARGIN:
            edges |= 4  # Top
        elif pos.y() >= self.height() - RESIZE_MARGIN:
            edges |= 8  # Bottom
        return edges

    @staticmethod
    def _edges_to_qt_edges(edges: int) -> Qt.Edge:
        qt_edges = Qt.Edge(0)
        if edges & 1:
            qt_edges |= Qt.Edge.LeftEdge
        if edges & 2:
            qt_edges |= Qt.Edge.RightEdge
        if edges & 4:
            qt_edges |= Qt.Edge.TopEdge
        if edges & 8:
            qt_edges |= Qt.Edge.BottomEdge
        return qt_edges

    def _update_cursor_for_edges(self, edges: int) -> None:
        if edges in (1 | 4, 2 | 8):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (2 | 4, 1 | 8):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges in (1, 2):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges in (4, 8):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edges = self._hit_test_edges(pos)
            wh = self.windowHandle()
            if edges:
                if wh is not None and wh.startSystemResize(self._edges_to_qt_edges(edges)):
                    event.accept()
                    return
                self._resize_edges = edges
                self._press_geom = self.geometry()
                self._press_pos = event.globalPosition().toPoint()
                event.accept()
                return
            if not self.config.lock_geometry:
                if wh is not None and wh.startSystemMove():
                    event.accept()
                    return
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        gpos = event.globalPosition().toPoint()
        if self._resize_edges and self._press_geom and self._press_pos:
            delta = gpos - self._press_pos
            g = QRect(self._press_geom)
            if self._resize_edges & 1:
                g.setLeft(min(g.right() - self.minimumWidth(), g.left() + delta.x()))
            if self._resize_edges & 2:
                g.setRight(max(g.left() + self.minimumWidth(), g.right() + delta.x()))
            if self._resize_edges & 4:
                g.setTop(min(g.bottom() - self.minimumHeight(), g.top() + delta.y()))
            if self._resize_edges & 8:
                g.setBottom(max(g.top() + self.minimumHeight(), g.bottom() + delta.y()))
            self.setGeometry(g)
            event.accept()
            return
        if self._drag_offset is not None:
            new_pos = gpos - self._drag_offset
            if self.config.snap_to_edges:
                new_pos = self._snap_position(new_pos)
            self.move(new_pos)
            event.accept()
            return
        self._update_cursor_for_edges(self._hit_test_edges(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._resize_edges = 0
        self._drag_offset = None
        self._press_geom = None
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def moveEvent(self, event) -> None:  # type: ignore[override]
        super().moveEvent(event)
        if self.config.snap_to_edges and not self.config.lock_geometry and not self._is_snapping:
            self._snap_timer.start()
        if self._persist_config and self.isVisible():
            self._save_geom_timer.start()

    def _snap_if_single_screen(self) -> None:
        if not self.config.snap_to_edges or self.config.lock_geometry:
            return
        frame = self.frameGeometry()
        screen = self._resolve_target_screen()
        if not screen:
            return
        avail = screen.availableGeometry()
        # Never snap while straddling across two monitors
        if not avail.contains(frame):
            return
        snapped = self._snap_position(self.pos(), avail=avail)
        if snapped != self.pos():
            self._is_snapping = True
            try:
                self.move(snapped)
            finally:
                self._is_snapping = False

    def _snap_position(self, pos: QPoint, avail: Optional[QRect] = None) -> QPoint:
        if avail is None:
            screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
            if not screen:
                return pos
            avail = screen.availableGeometry()
        th = self.config.snap_threshold_px
        x, y = pos.x(), pos.y()
        if abs(x - avail.left()) <= th:
            x = avail.left()
        elif abs((x + self.width()) - avail.right()) <= th:
            x = avail.right() - self.width()
        if abs(y - avail.top()) <= th:
            y = avail.top()
        elif abs((y + self.height()) - avail.bottom()) <= th:
            y = avail.bottom() - self.height()
        return QPoint(x, y)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_header_visibility()
        if self._persist_config and self.isVisible():
            self._save_geom_timer.start()

    def _persist_geometry_now(self) -> None:
        if not self._persist_config:
            return
        self.config.window_x = self.x()
        self.config.window_y = self.y()
        self.config.window_width = self.width()
        self.config.window_height = self.height()
        try:
            save_config(self.config)
        except Exception:
            pass

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        mode = getattr(self.theme, "style_mode", "hud")
        is_modern = mode in ("studio", "liquid_glass", "deep_teal_neumorph")
        chamfer = 12.0
        radius = 16.0 if mode in ("liquid_glass", "deep_teal_neumorph") else 12.0
        x0, y0, x1, y1 = 1.0, 1.0, w - 1.0, h - 1.0
        cache_key = (w, h, mode)
        if self._cached_bg_path is None or self._cached_bg_size != cache_key:
            path = QPainterPath()
            if is_modern:
                path.addRoundedRect(QRectF(x0, y0, w - 2.0, h - 2.0), radius, radius)
            else:
                path.moveTo(x0 + chamfer, y0)
                path.lineTo(x1 - chamfer, y0)
                path.lineTo(x1, y0 + chamfer)
                path.lineTo(x1, y1 - chamfer)
                path.lineTo(x1 - chamfer, y1)
                path.lineTo(x0 + chamfer, y1)
                path.lineTo(x0, y1 - chamfer)
                path.lineTo(x0, y0 + chamfer)
                path.closeSubpath()
            self._cached_bg_path = path
            self._cached_bg_size = cache_key
        path = self._cached_bg_path

        if mode == "liquid_glass":
            from PySide6.QtGui import QLinearGradient, QRadialGradient
            shell_grad = QLinearGradient(QPointF(0, 0), QPointF(0, h))
            a_top = max(120, min(248, int(round(232 * self.config.opacity))))
            a_bot = max(130, min(252, int(round(244 * self.config.opacity))))
            shell_grad.setColorAt(0.0, QColor(20, 23, 32, a_top))
            shell_grad.setColorAt(1.0, QColor(9, 11, 16, a_bot))
            p.fillPath(path, shell_grad)
            p.save()
            p.setClipPath(path)
            # Subtle ambient glass caustics on dark smoked glass
            g1 = QRadialGradient(QPointF(w * 0.16, h * 0.12), max(w, h) * 0.45)
            g1.setColorAt(0.0, QColor(124, 92, 252, 34))
            g1.setColorAt(1.0, QColor(124, 92, 252, 0))
            p.fillPath(path, g1)
            g2 = QRadialGradient(QPointF(w * 0.86, h * 0.86), max(w, h) * 0.5)
            g2.setColorAt(0.0, QColor(73, 197, 182, 24))
            g2.setColorAt(1.0, QColor(73, 197, 182, 0))
            p.fillPath(path, g2)
            p.restore()
            rim = QLinearGradient(QPointF(0, 0), QPointF(w, h))
            rim.setColorAt(0.0, QColor(255, 255, 255, 165))
            rim.setColorAt(0.35, QColor(180, 194, 222, 85))
            rim.setColorAt(1.0, QColor(90, 102, 130, 95))
            p.setPen(QPen(rim, 1.4))
            p.drawPath(path)
        elif mode == "deep_teal_neumorph":
            from PySide6.QtGui import QLinearGradient
            bg = QColor(self.theme.bg_primary)
            bg.setAlpha(max(120, min(255, int(round(252 * self.config.opacity)))))
            p.fillPath(path, bg)
            rim = QLinearGradient(QPointF(0, 0), QPointF(0, h))
            rim.setColorAt(0.0, QColor(255, 255, 255, 58))
            rim.setColorAt(0.5, QColor(27, 93, 111, 160))
            rim.setColorAt(1.0, QColor(5, 22, 26, 200))
            p.setPen(QPen(rim, 1.2))
            p.drawPath(path)
        else:
            bg = QColor(self.theme.bg_primary)
            alpha = max(90, min(255, int(round((250 if is_modern else 242) * self.config.opacity))))
            bg.setAlpha(alpha)
            p.fillPath(path, bg)
            p.setPen(QPen(QColor(self.theme.border_hud), 1.0 if is_modern else 1.4))
            p.drawPath(path)

            if not is_modern:
                # Corner HUD accent ticks
                p.setPen(QPen(QColor(self.theme.accent_primary), 2.0))
                p.drawLine(QPointF(x0 + 4, y0 + chamfer + 4), QPointF(x0 + 4, y0 + chamfer + 14))
                p.drawLine(QPointF(x1 - 4, y1 - chamfer - 4), QPointF(x1 - 4, y1 - chamfer - 14))
        p.end()

    def shutdown_services(self) -> None:
        """Stop all background threads and persist window geometry."""
        self._anim_timer.stop()
        self._dpi_refresh_timer.stop()
        self._snap_timer.stop()
        self._save_geom_timer.stop()
        self._plugins_rescan_timer.stop()
        self._toast_timer.stop()
        self._edge_hide_timer.stop()
        if self.monitor:
            self.monitor.stop()
            self.monitor = None
        if self.hotkey_listener:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        if self.companion_server:
            self.companion_server.stop()
            self.companion_server = None
        self.launcher.shutdown()
        self.kitsu_gateway.close()
        if self.tray_icon:
            self.tray_icon.hide()

        self.config.window_x = self.x()
        self.config.window_y = self.y()
        self.config.window_width = self.width()
        self.config.window_height = self.height()
        if self._persist_config:
            try:
                save_config(self.config)
            except Exception:
                pass

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self.shutdown_services()
        super().closeEvent(event)
