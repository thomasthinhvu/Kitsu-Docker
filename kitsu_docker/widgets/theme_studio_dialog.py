"""Interactive Theme & Color Studio dialog with live preview and global plugin sync."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from kitsu_docker.config import DockConfig
from kitsu_docker.theme_sync import (
    BUILTIN_PRESETS,
    DEFAULT_STUDIO_TOKENS,
    TOKEN_GROUPS,
    VALID_STYLE_MODES,
    auto_contrast_fg,
    build_preview_qss,
    derive_sunken_input,
    is_valid_hex,
    normalize_hex,
    resolve_tokens,
)


class _ColorTokenRow(QWidget):
    """Single color role editor: label + clickable swatch + hex input."""

    def __init__(self, key: str, label: str, hint: str, value: str, on_change: Callable[[str, str], None], parent=None):
        super().__init__(parent)
        self.key = key
        self._on_change = on_change
        self._value = normalize_hex(value)
        self._updating = False

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 3, 4, 3)
        lay.setSpacing(8)

        txt = QVBoxLayout()
        txt.setSpacing(0)
        lbl = QLabel(label)
        lbl.setStyleSheet("font-weight: 600; font-size: 11px; background: transparent;")
        sub = QLabel(hint)
        sub.setObjectName("mutedLbl")
        sub.setStyleSheet("font-size: 10px; background: transparent;")
        txt.addWidget(lbl)
        txt.addWidget(sub)
        lay.addLayout(txt, 1)

        self.btn_swatch = QPushButton("")
        self.btn_swatch.setFixedSize(28, 22)
        self.btn_swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_swatch.clicked.connect(self._pick_color)
        lay.addWidget(self.btn_swatch)

        self.edit_hex = QLineEdit(self._value)
        self.edit_hex.setFixedWidth(78)
        self.edit_hex.setMaxLength(7)
        self.edit_hex.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.edit_hex.textEdited.connect(self._on_hex_edited)
        lay.addWidget(self.edit_hex)

        self._refresh_swatch()

    def value(self) -> str:
        return self._value

    def set_value(self, hex_val: str) -> None:
        self._updating = True
        self._value = normalize_hex(hex_val, self._value)
        self.edit_hex.setText(self._value)
        self._refresh_swatch()
        self._updating = False

    def _refresh_swatch(self) -> None:
        self.btn_swatch.setStyleSheet(
            f"QPushButton {{ background-color: {self._value}; border: 1px solid #4B5160; border-radius: 5px; }}"
            f"QPushButton:hover {{ border: 1.5px solid #F0F1F4; }}"
        )

    def _pick_color(self) -> None:
        initial = QColor(self._value)
        col = QColorDialog.getColor(initial, self, f"Pick Color — {self.key}")
        if col.isValid():
            self.set_value(col.name().upper())
            self._on_change(self.key, self._value)

    def _on_hex_edited(self, text: str) -> None:
        if self._updating:
            return
        cand = text.strip()
        if not cand.startswith("#") and len(cand) == 6:
            cand = "#" + cand
        if is_valid_hex(cand):
            self._value = cand.upper()
            self._refresh_swatch()
            self._on_change(self.key, self._value)


class ThemeStudioDialog(QDialog):
    """Global Theme & Color Studio controlling KITSU DOCKER + all 8 plugins."""

    def __init__(
        self,
        config: DockConfig,
        on_apply: Callable[[str, str, Dict[str, str]], None],
        parent=None,
    ):
        super().__init__(parent)
        self.config = config
        self._on_apply = on_apply
        self._rows: Dict[str, _ColorTokenRow] = {}
        self._preset_key = config.theme or "score_studio"
        default_mode = BUILTIN_PRESETS.get(self._preset_key, {}).get("style_mode", "studio")
        self._style_mode = config.theme_style_override if config.theme_style_override in VALID_STYLE_MODES else default_mode

        # Resolve initial tokens from preset + config overrides
        if self._preset_key in config.custom_themes:
            self._tokens = resolve_tokens("score_studio", config.custom_themes[self._preset_key])
        else:
            self._tokens = resolve_tokens(self._preset_key, config.theme_overrides)

        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.setInterval(140)
        self._live_timer.timeout.connect(self._emit_apply)

        self.setWindowTitle("KITSU DOCKER // Theme & Color Studio")
        self.setMinimumSize(860, 600)
        self.resize(920, 640)
        self._build_ui()
        self._apply_dialog_chrome()
        self._refresh_preview()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Top toolbar
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(QLabel("Preset:"))
        self.cmb_preset = QComboBox()
        self.cmb_preset.setMinimumWidth(190)
        self._populate_presets()
        self.cmb_preset.currentIndexChanged.connect(self._on_preset_selected)
        top.addWidget(self.cmb_preset)

        top.addWidget(QLabel("Frame Style:"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Pro Studio (Rounded)", "studio")
        self.cmb_mode.addItem("Liquid Glass (Iridescent)", "liquid_glass")
        self.cmb_mode.addItem("Deep Teal Neumorph", "deep_teal_neumorph")
        self.cmb_mode.addItem("Sci-Fi HUD (Chamfer)", "hud")
        idx_m = self.cmb_mode.findData(self._style_mode)
        if idx_m >= 0:
            self.cmb_mode.setCurrentIndex(idx_m)
        self.cmb_mode.currentIndexChanged.connect(self._on_mode_changed)
        top.addWidget(self.cmb_mode)

        btn_save_preset = QPushButton("Save Preset...")
        btn_save_preset.clicked.connect(self._save_custom_preset)
        top.addWidget(btn_save_preset)

        btn_export = QPushButton("Export...")
        btn_export.clicked.connect(self._export_json)
        top.addWidget(btn_export)

        btn_import = QPushButton("Import...")
        btn_import.clicked.connect(self._import_json)
        top.addWidget(btn_import)

        btn_reset = QPushButton("Reset")
        btn_reset.clicked.connect(self._reset_defaults)
        top.addWidget(btn_reset)
        top.addStretch()
        root.addLayout(top)

        # Helpers row
        helpers = QHBoxLayout()
        helpers.setSpacing(12)
        self.chk_auto_contrast = QCheckBox("Auto-contrast text on Accent button")
        self.chk_auto_contrast.setChecked(True)
        helpers.addWidget(self.chk_auto_contrast)

        self.chk_auto_sunken = QCheckBox("Auto-darken sunken inputs when Canvas changes")
        self.chk_auto_sunken.setChecked(True)
        helpers.addWidget(self.chk_auto_sunken)

        self.chk_live_sync = QCheckBox("Live Sync (update all open apps immediately)")
        self.chk_live_sync.setChecked(True)
        helpers.addWidget(self.chk_live_sync)
        helpers.addStretch()
        root.addLayout(helpers)

        # Splitter: Left token list | Right live preview
        split = QSplitter(Qt.Orientation.Horizontal)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_inner = QWidget()
        scroll_lay = QVBoxLayout(scroll_inner)
        scroll_lay.setContentsMargins(6, 6, 6, 6)
        scroll_lay.setSpacing(10)

        for grp_title, fields in TOKEN_GROUPS:
            box = QGroupBox(grp_title)
            v = QVBoxLayout(box)
            v.setContentsMargins(8, 12, 8, 8)
            v.setSpacing(2)
            for key, lbl, hint in fields:
                row = _ColorTokenRow(key, lbl, hint, self._tokens[key], self._on_token_changed)
                self._rows[key] = row
                v.addWidget(row)
            scroll_lay.addWidget(box)

        scroll_lay.addStretch()
        scroll.setWidget(scroll_inner)
        split.addWidget(scroll)

        # Right live preview pane
        self.preview_root = QWidget()
        self.preview_root.setObjectName("previewRoot")
        pl = QVBoxLayout(self.preview_root)
        pl.setContentsMargins(14, 14, 14, 14)
        pl.setSpacing(10)

        hdr = QLabel("LIVE PREVIEW (All 9 Apps)")
        hdr.setStyleSheet("font-weight: 700; font-size: 12px; letter-spacing: 0.6px; background: transparent;")
        pl.addWidget(hdr)

        pbox = QGroupBox("1. Source & Destination (Sunken Inputs)")
        pg = QGridLayout(pbox)
        pg.setSpacing(8)
        pg.addWidget(QLabel("COPY FROM"), 0, 0)
        e1 = QLineEdit(r"E:\VFX_FROM\FILM")
        pg.addWidget(e1, 0, 1)
        pg.addWidget(QLabel("FILTER"), 1, 0)
        e2 = QLineEdit()
        e2.setPlaceholderText("Filter shots... (màu chìm)")
        pg.addWidget(e2, 1, 1)
        chk1 = QCheckBox("MAKE DAILIES FOLDER")
        chk1.setChecked(True)
        chk2 = QCheckBox("EXR Sequence")
        pg.addWidget(chk1, 2, 0, 1, 2)
        pg.addWidget(chk2, 3, 0, 1, 2)
        pl.addWidget(pbox)

        pills = QHBoxLayout()
        p_all = QPushButton("All (14)"); p_all.setObjectName("pillActive")
        p_ready = QPushButton("Ready (8)"); p_ready.setObjectName("pillIdle")
        p_done = QPushButton("Done (6)"); p_done.setObjectName("pillIdle")
        pills.addWidget(p_all); pills.addWidget(p_ready); pills.addWidget(p_done); pills.addStretch()
        pl.addLayout(pills)

        tree = QTreeWidget()
        tree.setHeaderLabels(["SHOT", "FRAMES", "STATUS"])
        tree.setMaximumHeight(120)
        r1 = QTreeWidgetItem(["SH010", "120", "Ready"])
        r2 = QTreeWidgetItem(["SH020", "240", "Approved"])
        r3 = QTreeWidgetItem(["SH030", "96", "Mismatch"])
        tree.addTopLevelItems([r1, r2, r3])
        tree.setCurrentItem(r1)
        pl.addWidget(tree)

        btns = QHBoxLayout()
        b_norm = QPushButton("Secondary Button")
        b_cta = QPushButton("Primary Action (Apply)")
        b_cta.setObjectName("primaryBtn")
        btns.addWidget(b_norm)
        btns.addWidget(b_cta)
        pl.addLayout(btns)
        pl.addStretch()

        split.addWidget(self.preview_root)
        split.setSizes([500, 380])
        root.addWidget(split, 1)

        # Bottom action bar
        bot = QHBoxLayout()
        self.lbl_info = QLabel("Changes sync live to KITSU DOCKER, Web Deck & all 8 plugins.")
        self.lbl_info.setObjectName("mutedLbl")
        bot.addWidget(self.lbl_info)
        bot.addStretch()

        btn_cancel = QPushButton("Close")
        btn_cancel.clicked.connect(self.reject)
        self.btn_apply = QPushButton("Apply to All Apps")
        self.btn_apply.setObjectName("primaryBtn")
        self.btn_apply.clicked.connect(self._on_apply_clicked)
        bot.addWidget(btn_cancel)
        bot.addWidget(self.btn_apply)
        root.addLayout(bot)

    def _populate_presets(self) -> None:
        self.cmb_preset.blockSignals(True)
        self.cmb_preset.clear()
        for key, data in BUILTIN_PRESETS.items():
            self.cmb_preset.addItem(data["name"], key)
        for key in sorted(self.config.custom_themes.keys()):
            self.cmb_preset.addItem(f"★ {key}", key)
        idx = self.cmb_preset.findData(self._preset_key)
        if idx >= 0:
            self.cmb_preset.setCurrentIndex(idx)
        self.cmb_preset.blockSignals(False)

    def _on_preset_selected(self) -> None:
        key = str(self.cmb_preset.currentData() or "score_studio")
        self._preset_key = key
        if key in self.config.custom_themes:
            self._tokens = resolve_tokens("score_studio", self.config.custom_themes[key])
        else:
            p = BUILTIN_PRESETS.get(key, BUILTIN_PRESETS["score_studio"])
            self._tokens = dict(p["tokens"])
            self._style_mode = p.get("style_mode", "studio")
            idx_m = self.cmb_mode.findData(self._style_mode)
            if idx_m >= 0:
                self.cmb_mode.blockSignals(True)
                self.cmb_mode.setCurrentIndex(idx_m)
                self.cmb_mode.blockSignals(False)
        self._sync_rows_from_tokens()
        self._refresh_preview()
        if self.chk_live_sync.isChecked():
            self._live_timer.start()

    def _on_mode_changed(self) -> None:
        self._style_mode = str(self.cmb_mode.currentData() or "studio")
        if self.chk_live_sync.isChecked():
            self._live_timer.start()

    def _on_token_changed(self, key: str, value: str) -> None:
        self._tokens[key] = value
        if key == "accent_primary" and self.chk_auto_contrast.isChecked():
            fg = auto_contrast_fg(value)
            self._tokens["accent_fg"] = fg
            if "accent_fg" in self._rows:
                self._rows["accent_fg"].set_value(fg)
        if key == "bg_canvas" and self.chk_auto_sunken.isChecked():
            sunken, focus_w = derive_sunken_input(value)
            self._tokens["bg_input"] = sunken
            self._tokens["bg_input_focus"] = focus_w
            if "bg_input" in self._rows:
                self._rows["bg_input"].set_value(sunken)
            if "bg_input_focus" in self._rows:
                self._rows["bg_input_focus"].set_value(focus_w)
        self._refresh_preview()
        if self.chk_live_sync.isChecked():
            self._live_timer.start()

    def _sync_rows_from_tokens(self) -> None:
        for k, row in self._rows.items():
            if k in self._tokens:
                row.set_value(self._tokens[k])

    def _refresh_preview(self) -> None:
        self.preview_root.setStyleSheet(build_preview_qss(self._tokens))
        self._apply_dialog_chrome()

    def _apply_dialog_chrome(self) -> None:
        t = self._tokens
        self.setStyleSheet(
            f"""
            QDialog {{ background-color: {t["bg_canvas"]}; color: {t["text_primary"]}; }}
            QLabel, QCheckBox {{ background: transparent; color: {t["text_primary"]}; }}
            QLabel#mutedLbl {{ color: {t["text_muted"]}; }}
            QGroupBox {{
                background-color: {t["bg_panel"]}; border: 1px solid {t["border"]};
                border-radius: 8px; margin-top: 10px; padding-top: 10px;
                font-weight: 600; color: {t["text_secondary"]};
            }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 5px; }}
            QLineEdit, QComboBox {{
                background-color: {t["bg_input"]}; color: {t["text_primary"]};
                border: 1px solid {t["border"]}; border-radius: 6px; padding: 4px 8px;
            }}
            QLineEdit:focus, QComboBox:focus {{ border-color: {t["accent_primary"]}; }}
            QPushButton {{
                background-color: {t["bg_button"]}; color: {t["text_primary"]};
                border: 1px solid {t["border"]}; border-radius: 6px; padding: 5px 12px;
            }}
            QPushButton:hover {{ background-color: {t["bg_button_hover"]}; border-color: {t["border_strong"]}; }}
            QPushButton#primaryBtn {{
                background-color: {t["accent_primary"]}; color: {t["accent_fg"]};
                border: none; font-weight: 700;
            }}
            QScrollArea {{ border: none; background: transparent; }}
            QScrollBar:vertical {{ background: {t["bg_canvas"]}; width: 6px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: #353942; min-height: 24px; border-radius: 3px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            """
        )

    def _save_custom_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Custom Theme", "Preset name:")
        if not ok or not name.strip():
            return
        clean = name.strip()
        self.config.custom_themes[clean] = dict(self._tokens)
        self._preset_key = clean
        self._populate_presets()
        self._emit_apply()

    def _export_json(self) -> None:
        fp, _ = QFileDialog.getSaveFileName(self, "Export Theme JSON", str(Path.home() / "kitsu_theme.json"), "JSON (*.json)")
        if not fp:
            return
        Path(fp).write_text(
            json.dumps({"preset": self._preset_key, "style_mode": self._style_mode, "tokens": self._tokens}, indent=2),
            encoding="utf-8",
        )

    def _import_json(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Import Theme JSON", str(Path.home()), "JSON (*.json)")
        if not fp:
            return
        try:
            raw = json.loads(Path(fp).read_text(encoding="utf-8"))
            tokens = raw.get("tokens", raw) if isinstance(raw, dict) else {}
            self._tokens = resolve_tokens("score_studio", tokens)
            if isinstance(raw, dict) and raw.get("style_mode") in VALID_STYLE_MODES:
                self._style_mode = raw["style_mode"]
            self._sync_rows_from_tokens()
            self._refresh_preview()
            if self.chk_live_sync.isChecked():
                self._live_timer.start()
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _reset_defaults(self) -> None:
        self._preset_key = "score_studio"
        self._style_mode = "studio"
        self._tokens = dict(DEFAULT_STUDIO_TOKENS)
        self._populate_presets()
        idx_m = self.cmb_mode.findData("studio")
        if idx_m >= 0:
            self.cmb_mode.setCurrentIndex(idx_m)
        self._sync_rows_from_tokens()
        self._refresh_preview()
        if self.chk_live_sync.isChecked():
            self._live_timer.start()

    def _emit_apply(self) -> None:
        self._on_apply(self._preset_key, self._style_mode, dict(self._tokens))

    def _on_apply_clicked(self) -> None:
        self._emit_apply()
        self.accept()
