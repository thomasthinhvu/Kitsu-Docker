"""Per-button quick editor dialog (Right-Click -> Edit Button...)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from kitsu_docker.app_registry import AppEntry
from kitsu_docker.themes import get_theme


class ButtonEditorDialog(QDialog):
    """Quick editor for a single DeckButton's label, color, icon, script, and runtime."""

    def __init__(self, app: AppEntry, theme_key: str = "cyber_obsidian", parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self.theme = get_theme(theme_key)
        self.setWindowTitle(f"Edit Button — {app.label}")
        self.resize(500, 320)
        self._apply_style()

        root = QVBoxLayout(self)
        form = QFormLayout()

        self.edit_label = QLineEdit(app.label)
        self.edit_subtitle = QLineEdit(app.subtitle)

        c_row = QHBoxLayout()
        self.edit_color = QLineEdit(app.accent_color)
        btn_pick = QPushButton("Color...")
        btn_pick.clicked.connect(self._pick_color)
        c_row.addWidget(self.edit_color)
        c_row.addWidget(btn_pick)

        s_row = QHBoxLayout()
        self.edit_script = QLineEdit(app.script_path)
        btn_script = QPushButton("Browse...")
        btn_script.clicked.connect(self._browse_script)
        s_row.addWidget(self.edit_script)
        s_row.addWidget(btn_script)

        w_row = QHBoxLayout()
        self.edit_cwd = QLineEdit(app.working_dir)
        btn_cwd = QPushButton("Browse...")
        btn_cwd.clicked.connect(self._browse_cwd)
        w_row.addWidget(self.edit_cwd)
        w_row.addWidget(btn_cwd)

        i_row = QHBoxLayout()
        self.edit_icon_path = QLineEdit(app.icon_path)
        self.edit_icon_path.setPlaceholderText("Optional .png / .ico custom icon")
        btn_icon = QPushButton("Browse...")
        btn_icon.clicked.connect(self._browse_icon)
        i_row.addWidget(self.edit_icon_path)
        i_row.addWidget(btn_icon)

        self.cmb_runtime = QComboBox()
        for rmode in ("warm_kpm", "kpm_python", "venv_python", "system_exe"):
            self.cmb_runtime.addItem(rmode, rmode)
        ridx = self.cmb_runtime.findData(app.runtime_mode)
        if ridx >= 0:
            self.cmb_runtime.setCurrentIndex(ridx)

        form.addRow("Label:", self.edit_label)
        form.addRow("Subtitle:", self.edit_subtitle)
        form.addRow("Accent Color:", c_row)
        form.addRow("Script / Target:", s_row)
        form.addRow("Working Dir:", w_row)
        form.addRow("Custom Icon:", i_row)
        form.addRow("Runtime Mode:", self.cmb_runtime)
        root.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _pick_color(self) -> None:
        c = QColorDialog.getColor()
        if c.isValid():
            self.edit_color.setText(c.name().upper())

    def _browse_script(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Select Script or Executable", self.edit_script.text().strip())
        if p:
            self.edit_script.setText(p)

    def _browse_cwd(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Working Directory", self.edit_cwd.text().strip())
        if d:
            self.edit_cwd.setText(d)

    def _browse_icon(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, "Select Custom Icon", self.edit_icon_path.text().strip(), "Images (*.png *.ico *.svg *.jpg)"
        )
        if p:
            self.edit_icon_path.setText(p)

    def _on_accept(self) -> None:
        if self.edit_label.text().strip():
            self.app.label = self.edit_label.text().strip()
        self.app.subtitle = self.edit_subtitle.text().strip()
        if self.edit_color.text().strip():
            self.app.accent_color = self.edit_color.text().strip()
        self.app.script_path = self.edit_script.text().strip()
        self.app.working_dir = self.edit_cwd.text().strip()
        self.app.icon_path = self.edit_icon_path.text().strip()
        self.app.runtime_mode = str(self.cmb_runtime.currentData() or self.app.runtime_mode)
        self.accept()

    def _apply_style(self) -> None:
        t = self.theme
        self.setStyleSheet(
            f"""
            QDialog {{ background-color: {t.bg_primary}; color: {t.text_primary}; }}
            QLineEdit, QComboBox {{ background: {t.bg_secondary}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 5px; }}
            QPushButton {{ background: {t.bg_button_idle}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 5px 10px; }}
            QPushButton:hover {{ border-color: {t.accent_primary}; color: {t.accent_primary}; }}
            QLabel {{ color: {t.text_secondary}; }}
            """
        )
