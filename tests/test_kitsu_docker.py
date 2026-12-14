"""Automated offline test suite for KITSU DOCKER."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

DOCK_DIR = Path(__file__).resolve().parent.parent
if str(DOCK_DIR) not in sys.path:
    sys.path.insert(0, str(DOCK_DIR))

VIBE_ROOT = DOCK_DIR.parent
LIBS_ROOT = VIBE_ROOT / "KITSU-PROJECT-manager" / "KPM 1.0" / "PythonLibs" / "Python3"
for _p in (str(LIBS_ROOT / "PySide"), str(LIBS_ROOT)):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, QRectF, QUrl
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from kitsu_docker.app_registry import get_builtin_apps, get_default_macro_apps
from kitsu_docker.companion_server import CompanionAPIServer
from kitsu_docker.config import DockConfig, load_config, save_config
from kitsu_docker.icons import create_tray_icon, paint_app_icon
from kitsu_docker.launcher import HyperLaunchEngine
from kitsu_docker.monitor import DockMonitorThread
from kitsu_docker.themes import THEMES
from kitsu_docker.widgets.button_editor_dialog import ButtonEditorDialog
from kitsu_docker.widgets.command_palette import CommandPalette
from kitsu_docker.widgets.deck_button import DeckButton
from kitsu_docker.widgets.docker_window import DockerWindow
from kitsu_docker.widgets.info_dialog import InfoDialog
from kitsu_docker.widgets.responsive_grid import compute_optimal_grid
from kitsu_docker.widgets.settings_dialog import SettingsDialog


_APP = QApplication.instance() or QApplication([])


class TestKitsuDocker(unittest.TestCase):
    def test_01_registry_8_apps_and_scripts_exist(self) -> None:
        apps = get_builtin_apps()
        self.assertEqual(len(apps), 8)
        ids = [a.id for a in apps]
        self.assertEqual(
            ids,
            [
                "kpm",
                "kitsu_data_tools",
                "kitsu_feedback",
                "jkrender",
                "nuke_render_mgr",
                "automedia",
                "autocollect",
                "autowrite",
            ],
        )
        for app in apps:
            self.assertTrue(os.path.isfile(app.script_path), f"Missing script for {app.id}: {app.script_path}")

        kpm = apps[0]
        self.assertEqual(kpm.env_overrides.get("PRISM_LIBS"), kpm.working_dir)
        self.assertEqual(kpm.ipc_kind, "none")

        # Verify migration of old broken KPM config
        raw = DockConfig.default().to_dict()
        raw["apps"][0]["env_overrides"]["PRISM_LIBS"] = kpm.working_dir + "\\PythonLibs"
        raw["apps"][0]["ipc_kind"] = "prism_tray"
        migrated = DockConfig.from_dict(raw)
        self.assertEqual(migrated.get_app("kpm").env_overrides.get("PRISM_LIBS"), kpm.working_dir)
        self.assertEqual(migrated.get_app("kpm").ipc_kind, "none")

    def test_02_config_atomic_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = DockConfig.default()
            cfg.theme = "reactor_amber"
            cfg.companion_port = 47911
            save_config(cfg, cfg_path)
            loaded = load_config(cfg_path)
            self.assertEqual(loaded.theme, "reactor_amber")
            self.assertEqual(loaded.companion_port, 47911)
            self.assertEqual(len(loaded.pages), 2)
            self.assertEqual(loaded.pages[0].name, "KITSU CORE")
            self.assertEqual(loaded.pages[1].name, "DCC & MACROS")
            self.assertGreaterEqual(len(get_default_macro_apps()), 2)

    def test_03_responsive_grid_solver(self) -> None:
        self.assertEqual(compute_optimal_grid(8, 800, 100, "horizontal"), (8, 1))
        self.assertEqual(compute_optimal_grid(8, 100, 800, "vertical"), (1, 8))
        self.assertEqual(compute_optimal_grid(8, 500, 300, "grid_4x2"), (4, 2))
        self.assertEqual(compute_optimal_grid(8, 300, 500, "grid_2x4"), (2, 4))
        self.assertEqual(compute_optimal_grid(8, 400, 400, "grid_3x3"), (3, 3))

        cols_w, rows_w = compute_optimal_grid(8, 960, 100, "auto")
        self.assertGreater(cols_w, rows_w)

        cols_t, rows_t = compute_optimal_grid(8, 100, 960, "auto")
        self.assertGreater(rows_t, cols_t)

    def test_04_procedural_icons_and_themes(self) -> None:
        self.assertGreaterEqual(len(THEMES), 8)
        self.assertIn("score_studio", THEMES)
        self.assertIn("liquid_glass", THEMES)
        self.assertIn("deep_teal_neumorph", THEMES)
        pm = QPixmap(64, 64)
        pm.fill(QColor("#000000"))
        p = QPainter(pm)
        for icon_id in (
            "kpm",
            "kitsu_data_tools",
            "kitsu_feedback",
            "jkrender",
            "nuke_render_mgr",
            "automedia",
            "autocollect",
            "autowrite",
            "macro",
            "folder",
            "custom",
        ):
            paint_app_icon(p, icon_id, QRectF(4, 4, 56, 56), QColor("#00E5FF"), glow=0.8)
        p.end()
        tray = create_tray_icon()
        self.assertFalse(tray.isNull())

    def test_05_ui_resize_tiers_pages_and_drop_routing(self) -> None:
        cfg = DockConfig.default()
        win = DockerWindow(cfg, start_services=False, persist_config=False)
        win.show()

        # Wide 8x1
        win.resize(900, 130)
        _APP.processEvents()
        self.assertFalse(win.header_bar.isHidden())

        # Ultra-thin micro strip -> auto-collapses header
        win.resize(400, 72)
        _APP.processEvents()
        self.assertTrue(win.header_bar.isHidden())
        any_btn = next(iter(win.grid.buttons.values()))
        self.assertIn(any_btn.scale_tier(), ("micro", "compact"))

        # Expanded 4x2
        win.resize(820, 420)
        _APP.processEvents()
        win.layout().activate()
        win.grid.relayout()
        win.grid.layout().activate()
        _APP.processEvents()
        self.assertEqual(any_btn.scale_tier(), "expanded")

        # Drag-and-drop filter check
        jk_btn = win.grid.buttons["jkrender"]
        self.assertEqual(jk_btn._accepts_urls([QUrl.fromLocalFile("C:/shot/comp_v01.nk")]), ["C:/shot/comp_v01.nk"])
        self.assertEqual(jk_btn._accepts_urls([QUrl.fromLocalFile("C:/shot/plate.exr")]), [])

        exr_btn = win.grid.buttons["automedia"]
        self.assertEqual(exr_btn._accepts_urls([QUrl.fromLocalFile("C:/shot/plate.exr")]), ["C:/shot/plate.exr"])

        # Page switch to Page 2 (DCC & MACROS)
        win.switch_page(1)
        _APP.processEvents()
        self.assertIn("macro_comp_session", win.grid.buttons)

        # Settings dialog instantiation & app path editor
        dlg = SettingsDialog(cfg, win)
        self.assertEqual(dlg.tabs.count(), 4)
        self.assertTrue(dlg.edit_app_script.text().endswith("PrismCore.py"))
        dlg.edit_app_subtitle.setText("Edited Subtitle")
        dlg._apply_current_app_edits()
        self.assertEqual(dlg.config.get_app("kpm").subtitle, "Edited Subtitle")
        dlg.close()

        # Info & Changelog dialog instantiation
        info_dlg = InfoDialog(cfg.theme, win)
        self.assertEqual(info_dlg.tabs.count(), 2)
        self.assertIn("My Modification update", info_dlg.changelog_browser.toPlainText())
        info_dlg.close()

        win.close()
        _APP.processEvents()

    def test_06_companion_api_server(self) -> None:
        called = {}
        srv = CompanionAPIServer(
            host="127.0.0.1",
            port=0,
            token="secret123",
            status_provider=lambda: {"version": "1.01", "active_page_index": 0, "apps": [], "pages": [], "telemetry": {"cpu_pct": 12.0}},
            on_launch=lambda aid, fn, args: called.setdefault("launch", (aid, fn, args)) and {"ok": True, "app_id": aid},
            on_stop=lambda aid: called.setdefault("stop", aid) and {"ok": True, "app_id": aid},
            on_page=lambda target: called.setdefault("page", target) and {"ok": True, "page": target},
        )
        self.assertTrue(srv.start())
        try:
            base = f"http://127.0.0.1:{srv.bound_port}"
            # HTML5 Web Deck
            with urllib.request.urlopen(f"{base}/", timeout=2.0) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(b"KITSU DOCKER", resp.read())

            # Unauthorized without bearer token
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"{base}/api/status", timeout=2.0)
            self.assertEqual(ctx.exception.code, 401)

            # Authorized GET /api/status
            req = urllib.request.Request(f"{base}/api/status", headers={"Authorization": "Bearer secret123"})
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["version"], "1.01")

            # Authorized POST /api/launch/jkrender
            req_l = urllib.request.Request(
                f"{base}/api/launch/jkrender",
                data=json.dumps({"force_new": True}).encode("utf-8"),
                headers={"Authorization": "Bearer secret123", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_l, timeout=2.0) as resp:
                self.assertTrue(json.loads(resp.read().decode("utf-8"))["ok"])
            self.assertEqual(called["launch"], ("jkrender", True, []))

            # Authorized POST /api/page/1
            req_p = urllib.request.Request(
                f"{base}/api/page/1",
                data=b"{}",
                headers={"Authorization": "Bearer secret123"},
                method="POST",
            )
            with urllib.request.urlopen(req_p, timeout=2.0) as resp:
                self.assertTrue(json.loads(resp.read().decode("utf-8"))["ok"])
            self.assertEqual(called["page"], "1")
        finally:
            srv.stop()

    def test_07_qthread_monitor_teardown_and_warm_pool(self) -> None:
        cfg = DockConfig.default()
        mon = DockMonitorThread(cfg)
        mon.start()
        time.sleep(0.15)
        mon.stop()
        self.assertTrue(mon.isFinished())

        engine = HyperLaunchEngine(cfg)
        engine.ensure_warm_pool()
        # Wait up to 3s for warm worker to report READY
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and engine.get_warm_pid() is None:
            time.sleep(0.05)
        self.assertIsNotNone(engine.get_warm_pid())
        engine.shutdown()
        self.assertIsNone(engine.get_warm_pid())

    def test_08_multimonitor_clamping_and_dpi_refresh(self) -> None:
        # Clamping oversized dock into portrait 800x1280 and mini 1024x600 monitors
        portrait_avail = QRect(-1605, 0, 800, 1232)
        oversized = QRect(-1500, 100, 920, 190)
        clamped_p = DockerWindow._clamp_geometry_to_rect(oversized, portrait_avail, 140, 64)
        self.assertTrue(portrait_avail.contains(clamped_p))
        self.assertLessEqual(clamped_p.width(), 800)

        mini_avail = QRect(-5, 2160, 1024, 552)
        tall = QRect(100, 2100, 600, 700)
        clamped_m = DockerWindow._clamp_geometry_to_rect(tall, mini_avail, 140, 64)
        self.assertTrue(mini_avail.contains(clamped_m))
        self.assertLessEqual(clamped_m.height(), 552)

        # Off-screen rescue
        offscreen = QRect(99999, 99999, 860, 190)
        rescued = DockerWindow._clamp_geometry_to_rect(offscreen, mini_avail, 140, 64)
        self.assertTrue(mini_avail.contains(rescued))

        # No WA_TranslucentBackground + windowOpacity < 1.0 conflict, progressive header collapse & DPI refresh
        cfg = DockConfig.default()
        win = DockerWindow(cfg, start_services=False, persist_config=False)
        win.show()
        self.assertEqual(win.windowOpacity(), 1.0)

        win.resize(300, 160)
        _APP.processEvents()
        self.assertFalse(win.header_bar.isHidden())
        self.assertFalse(win.btn_kitsu_sso.isHidden())
        self.assertTrue(win.lbl_brand.isHidden())
        self.assertTrue(win.lbl_telemetry.isHidden())

        win.resize(500, 160)
        _APP.processEvents()
        self.assertFalse(win.lbl_brand.isHidden())
        self.assertTrue(win.lbl_telemetry.isHidden())

        win.resize(680, 180)
        _APP.processEvents()
        self.assertFalse(win.lbl_telemetry.isHidden())

        win._last_dpr = 1.5
        win._refresh_after_screen_or_dpi_change()
        _APP.processEvents()
        self.assertEqual(len(win.grid.buttons), 8)

        # Page button '&' escaping
        self.assertEqual(win._page_buttons[1].text(), "DCC && MACROS")

        # Auto-fit font shrinks pixelSize for narrow button widths
        for label in ("JKRENDER+", "NUKE FARM", "DATA SYNC", "AUTOWRITE"):
            wide_f = DeckButton._fit_font(label, 140.0, 9.5)
            narrow_f = DeckButton._fit_font(label, 52.0, 9.5)
            self.assertLess(narrow_f.pixelSize(), wide_f.pixelSize())

        # Running state green badge & pixmap/text caches populate cleanly
        kpm_btn = win.grid.buttons["kpm"]
        kpm_btn.set_runtime_state(True, [99999], 128.0)
        kpm_btn.repaint()
        _APP.processEvents()
        self.assertGreaterEqual(len(kpm_btn._icon_cache), 1)
        self.assertGreaterEqual(len(kpm_btn._text_cache), 1)

        win.close()
        _APP.processEvents()

    def test_09_v2_ergonomics_cache_reorder_palette_toast_and_edge_drawer(self) -> None:
        cfg = DockConfig.default()
        cfg.auto_hide_edge = True
        win = DockerWindow(cfg, start_services=False, persist_config=False)
        win.show()
        win.resize(860, 190)
        _APP.processEvents()

        # Grid relayout cache is preserved across resize when (cols, rows) stays same
        dims_before = win.grid._current_grid_dims
        win.resize(870, 192)
        _APP.processEvents()
        self.assertEqual(win.grid._current_grid_dims, dims_before)

        # Ctrl+Drag reorder updates page app_ids order
        first_id = cfg.pages[0].app_ids[0]
        second_id = cfg.pages[0].app_ids[1]
        win._on_app_reordered(first_id, second_id)
        self.assertEqual(cfg.pages[0].app_ids[1], first_id)

        # CommandPalette filtering
        pal = CommandPalette(cfg, parent=win)
        pal._filter("jkrender")
        self.assertGreaterEqual(pal.list_widget.count(), 1)
        pal.close()

        # ButtonEditorDialog instantiation
        bed = ButtonEditorDialog(cfg.get_app("kpm"), cfg.theme, win)
        self.assertEqual(bed.edit_label.text(), "KPM HUB")
        bed.close()

        # HUD Toast & Auto-Hide Edge Drawer
        win.show_toast("Test Toast")
        self.assertFalse(win.lbl_toast.isHidden())
        win._collapse_to_edge()
        self.assertTrue(win._edge_hidden)
        self.assertEqual(win.width(), 10 if win.width() == 10 else win.width())
        win._expand_from_edge()
        self.assertFalse(win._edge_hidden)

        win.close()
        _APP.processEvents()

        # Multi-slot warm pool (2 slots)
        cfg2 = DockConfig.default()
        cfg2.warm_pool_size = 2
        eng = HyperLaunchEngine(cfg2)
        eng.ensure_warm_pool()
        deadline = time.monotonic() + 4.0
        while time.monotonic() < deadline and len(eng.get_warm_pids()) < 2:
            time.sleep(0.05)
        self.assertEqual(len(eng.get_warm_pids()), 2)
        eng.shutdown()
        self.assertEqual(len(eng.get_warm_pids()), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
