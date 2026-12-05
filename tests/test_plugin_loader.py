"""Automated tests for KITSU DOCKER/Plugins/ auto-discovery, manifest overrides, and hot-sync."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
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

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from kitsu_docker.config import DockConfig
from kitsu_docker.plugin_loader import discover_plugins, sync_plugins_into_config
from kitsu_docker.themes import get_theme
from kitsu_docker.widgets.deck_button import DeckButton


_APP = QApplication.instance() or QApplication([])


class TestPluginLoader(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.pdir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_01_autodetect_nuke_graph_and_davinci_to_ae_styles(self) -> None:
        # 1. Nuke Graph style (NkView.bat + run.py)
        ng = self.pdir / "Nuke Graph"
        ng.mkdir()
        (ng / "run.py").write_text("print('run')\n", encoding="utf-8")
        (ng / "NkView.bat").write_text("@echo off\n", encoding="utf-8")

        # 2. DavinciToAE style (dist/parser.exe + install_cep.ps1)
        dta = self.pdir / "DavinciToAE"
        (dta / "dist").mkdir(parents=True)
        (dta / "dist" / "parser.exe").write_bytes(b"MZ")

        # 3. Python .venv app with custom icon.png
        mytool = self.pdir / "MyVenvTool"
        (mytool / ".venv").mkdir(parents=True)
        (mytool / "main.py").write_text("print('hi')\n", encoding="utf-8")
        img = QImage(32, 32, QImage.Format.Format_RGBA8888)
        img.fill(QColor("#00E5FF"))
        img.save(str(mytool / "icon.png"))

        entries = discover_plugins(self.pdir)
        by_id = {e.id: e for e in entries}

        self.assertIn("plugin_nuke_graph", by_id)
        self.assertTrue(by_id["plugin_nuke_graph"].script_path.endswith("NkView.bat"))
        self.assertEqual(by_id["plugin_nuke_graph"].runtime_mode, "system_exe")
        self.assertIn(".nk", by_id["plugin_nuke_graph"].drop_extensions)

        self.assertIn("plugin_davincitoae", by_id)
        self.assertTrue(by_id["plugin_davincitoae"].script_path.endswith("parser.exe"))

        self.assertIn("plugin_myvenvtool", by_id)
        self.assertEqual(by_id["plugin_myvenvtool"].runtime_mode, "venv_python")
        self.assertTrue(by_id["plugin_myvenvtool"].icon_path.endswith("icon.png"))

        # Verify DeckButton renders custom icon.png cleanly
        btn = DeckButton(by_id["plugin_myvenvtool"], get_theme("cyber_obsidian"))
        btn.resize(96, 96)
        btn.show()
        btn.repaint()
        _APP.processEvents()
        self.assertGreaterEqual(len(btn._icon_cache), 1)
        btn.close()

    def test_02_manifest_override_and_sync_into_kitsu_core(self) -> None:
        custom = self.pdir / "CustomTool"
        custom.mkdir()
        (custom / "app_entry.py").write_text("print('ok')\n", encoding="utf-8")
        (custom / "plugin.json").write_text(
            json.dumps(
                {
                    "label": "CUSTOM X",
                    "subtitle": "Manifest Tool",
                    "entry": "app_entry.py",
                    "accent_color": "#FF2E93",
                }
            ),
            encoding="utf-8",
        )

        cfg = DockConfig.default()
        changed = sync_plugins_into_config(cfg, self.pdir)
        self.assertTrue(changed)

        core_ids = cfg.pages[0].app_ids
        self.assertIn("plugin_customtool", core_ids)
        self.assertEqual(cfg.get_app("plugin_customtool").label, "CUSTOM X")

        # Delete folder -> sync removes it cleanly
        shutil.rmtree(custom)
        changed2 = sync_plugins_into_config(cfg, self.pdir)
        self.assertTrue(changed2)
        self.assertNotIn("plugin_customtool", cfg.pages[0].app_ids)
        self.assertIsNone(cfg.get_app("plugin_customtool"))

    def test_03_builtin_override_no_duplicate(self) -> None:
        kf = self.pdir / "Kitsu-Feedback"
        kf.mkdir()
        (kf / "kitsu_feedback.py").write_text("print('kf')\n", encoding="utf-8")

        cfg = DockConfig.default()
        sync_plugins_into_config(cfg, self.pdir)

        kfs = [a for a in cfg.apps if a.id == "kitsu_feedback"]
        self.assertEqual(len(kfs), 1)
        self.assertEqual(Path(kfs[0].working_dir).resolve(), kf.resolve())
        self.assertEqual(kfs[0].plugin_source, "plugins_dir")


if __name__ == "__main__":
    unittest.main(verbosity=2)
