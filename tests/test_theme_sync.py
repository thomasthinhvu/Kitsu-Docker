"""Unit tests for theme_sync, ThemeStudioDialog, and global plugin sync."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
KPM_LIBS = ROOT.parent / "KITSU-PROJECT-manager" / "KPM 1.0" / "PythonLibs" / "Python3"
for p in (str(KPM_LIBS / "PySide"), str(KPM_LIBS), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from PySide6.QtWidgets import QApplication

from kitsu_docker.config import DockConfig
from kitsu_docker.theme_sync import (
    DEFAULT_STUDIO_TOKENS,
    auto_contrast_fg,
    derive_sunken_input,
    load_shared_theme,
    resolve_tokens,
    save_shared_theme,
)
from kitsu_docker.widgets.theme_studio_dialog import ThemeStudioDialog


class ThemeSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_01_auto_contrast_and_sunken_derivation(self) -> None:
        self.assertEqual(auto_contrast_fg("#F3C669"), "#18191D")
        self.assertEqual(auto_contrast_fg("#0A84FF"), "#FFFFFF")
        sunken, focus = derive_sunken_input("#18191D")
        self.assertTrue(sunken.startswith("#") and len(sunken) == 7)
        self.assertTrue(focus.startswith("#") and len(focus) == 7)
        self.assertNotEqual(sunken, "#18191D")

    def test_02_save_and_load_shared_theme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "shared_theme.json"
            custom = resolve_tokens("score_studio", {"accent_primary": "#49C5B6", "bg_input": "#0E1014"})
            save_shared_theme("score_studio", "studio", custom, fp)
            loaded = load_shared_theme(fp)
            self.assertEqual(loaded["tokens"]["accent_primary"], "#49C5B6")
            self.assertEqual(loaded["tokens"]["bg_input"], "#0E1014")
            self.assertEqual(loaded["style_mode"], "studio")

    def test_03_theme_studio_dialog_edit_and_apply(self) -> None:
        cfg = DockConfig.default()
        captured = []
        dlg = ThemeStudioDialog(cfg, lambda p, m, t: captured.append((p, m, t)))
        dlg.chk_live_sync.setChecked(False)
        dlg._rows["accent_primary"].set_value("#FF5500")
        dlg._on_token_changed("accent_primary", "#FF5500")
        self.assertEqual(dlg._tokens["accent_fg"], auto_contrast_fg("#FF5500"))
        dlg._emit_apply()
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0][2]["accent_primary"], "#FF5500")
        dlg.close()

    def test_04_render_liquid_glass_and_deep_teal_neumorph(self) -> None:
        from kitsu_docker.themes import resolve_dock_theme
        from kitsu_docker.widgets.docker_window import DockerWindow

        for key in ("liquid_glass", "deep_teal_neumorph"):
            cfg = DockConfig.default()
            cfg.theme = key
            th = resolve_dock_theme(key)
            self.assertEqual(th.style_mode, key)
            win = DockerWindow(cfg, start_services=False, persist_config=False)
            win.resize(720, 480)
            win.show()
            self.app.processEvents()
            pm = win.grab()
            self.assertFalse(pm.isNull())
            win.close()

    def test_05_mechanical_switch_press_animation(self) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from kitsu_docker.themes import resolve_dock_theme
        from kitsu_docker.widgets.deck_button import DeckButton

        cfg = DockConfig.default()
        btn = DeckButton(cfg.get_app("kpm"), resolve_dock_theme("liquid_glass"))
        btn.resize(160, 160)
        btn.show()
        self.assertEqual(btn._press_depth, 0.0)
        ev_down = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(80, 80),
            QPointF(80, 80),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        btn.mousePressEvent(ev_down)
        self.assertTrue(btn.pressed)
        btn._on_press_anim_value(1.0)
        self.assertEqual(btn._press_depth, 1.0)
        self.app.processEvents()
        pm = btn.grab()
        self.assertFalse(pm.isNull())
        ev_up = QMouseEvent(
            QMouseEvent.Type.MouseButtonRelease,
            QPointF(80, 80),
            QPointF(80, 80),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        btn.mouseReleaseEvent(ev_up)
        self.assertFalse(btn.pressed)
        btn.close()


if __name__ == "__main__":
    unittest.main()
