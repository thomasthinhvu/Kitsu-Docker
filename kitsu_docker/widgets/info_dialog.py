"""Info & Changelog dialog styled after Kitsu Data Tools AboutDialog."""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from PySide6.QtCore import QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from kitsu_docker.config import CONFIG_DIR
from kitsu_docker.platform_bridge import open_path_in_os
from kitsu_docker.themes import get_theme


DOCK_DIR = Path(__file__).resolve().parent.parent.parent
DONATE_QR = DOCK_DIR / "assets" / "donate_qr.png"
VERSION_FILE = DOCK_DIR / "VERSION"
README_EN = DOCK_DIR / "README.md"

AUTHOR = "Thomas Thinh Vu"
ROLE = "VFX Compositor"
WALLET_BSC = "0x5517244f04a4b769224f1489cd41d3b70171161d"

CONTACTS: List[Tuple[str, str, str]] = [
    ("artstation", "https://thomasvfx.artstation.com/", "https://thomasvfx.artstation.com/"),
    (
        "linkedin",
        "https://www.linkedin.com/in/thinh-vu-376534106/",
        "https://www.linkedin.com/in/thinh-vu-376534106/",
    ),
    ("facebook", "https://www.facebook.com/thinhvuvfx/", "https://www.facebook.com/thinhvuvfx/"),
    ("gmail", "thomasvuvfx@gmail.com", "mailto:thomasvuvfx@gmail.com"),
]

BRAND_COLORS = {
    "artstation": "#13aff0",
    "linkedin": "#0a66c2",
    "facebook": "#1877f2",
    "gmail": "#ea4335",
}

BRAND_GLYPHS = {
    "artstation": "A",
    "linkedin": "in",
    "facebook": "f",
    "gmail": "M",
}


def read_app_version() -> str:
    try:
        if VERSION_FILE.is_file():
            return VERSION_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return "1.05"


def read_changelog_markdown() -> str:
    """Extract the '## My Modification update' section from README.md."""
    try:
        if README_EN.is_file():
            text = README_EN.read_text(encoding="utf-8")
            marker = "## My Modification update"
            idx = text.find(marker)
            if idx >= 0:
                section = text[idx:]
                next_h2 = section.find("\n## ", len(marker))
                if next_h2 >= 0:
                    section = section[:next_h2]
                return section.strip()
            return text
    except Exception:
        pass
    return "## My Modification update\n\nNo changelog entries found."


def _brand_icon(kind: str) -> QIcon:
    pm = QPixmap(36, 36)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(BRAND_COLORS.get(kind, "#00E5FF")))
    p.drawRoundedRect(QRectF(2, 2, 32, 32), 8, 8)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
    p.drawText(QRectF(2, 2, 32, 32), Qt.AlignmentFlag.AlignCenter, BRAND_GLYPHS.get(kind, "?"))
    p.end()
    return QIcon(pm)


class InfoDialog(QDialog):
    """Info & Changelog window with 'About me' and 'Change log' tabs."""

    def __init__(self, theme_key: str = "cyber_obsidian", parent=None) -> None:
        super().__init__(parent)
        self.theme = get_theme(theme_key)
        self.setWindowTitle("KITSU DOCKER — Info & Changelog")
        self.resize(540, 640)
        self._apply_style()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self.tabs = QTabWidget(self)
        outer.addWidget(self.tabs)

        # Tab 1: About me
        about_page = QWidget()
        layout = QVBoxLayout(about_page)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        name = QLabel(AUTHOR)
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {self.theme.accent_primary};")
        layout.addWidget(name)

        role = QLabel(ROLE)
        role.setAlignment(Qt.AlignmentFlag.AlignCenter)
        role.setStyleSheet(f"font-size: 13px; color: {self.theme.text_secondary};")
        layout.addWidget(role)

        for kind, text, url in CONTACTS:
            row = QHBoxLayout()
            btn = QToolButton()
            btn.setIcon(_brand_icon(kind))
            btn.setIconSize(QSize(32, 32))
            btn.setAutoRaise(True)
            btn.setToolTip(url)
            btn.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            link = QLabel(f'<a style="color:{self.theme.accent_primary};" href="{url}">{text}</a>')
            link.setOpenExternalLinks(True)
            row.addWidget(btn)
            row.addWidget(link, 1)
            layout.addLayout(row)

        layout.addSpacing(6)
        donate = QLabel("Donate: scan with the Binance app")
        donate.setAlignment(Qt.AlignmentFlag.AlignCenter)
        donate.setStyleSheet("font-size: 13px; font-weight: bold;")
        layout.addWidget(donate)

        qr = QLabel()
        qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pix = QPixmap(str(DONATE_QR))
        if pix.isNull():
            qr.setText(f"QR image not found:\n{DONATE_QR}")
        else:
            qr.setPixmap(
                pix.scaled(
                    QSize(240, 240),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        layout.addWidget(qr)

        wallet_title = QLabel("Wallet code (BSC network):")
        wallet_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wallet_title.setStyleSheet("font-size: 12px; font-weight: bold;")
        layout.addWidget(wallet_title)

        wallet_row = QHBoxLayout()
        wallet = QLineEdit(WALLET_BSC)
        wallet.setReadOnly(True)
        wallet.setCursorPosition(0)
        copy_btn = QPushButton("Copy")
        copy_btn.setFixedWidth(84)

        def _copy_wallet() -> None:
            QApplication.clipboard().setText(WALLET_BSC)
            copy_btn.setText("Copied")

        copy_btn.clicked.connect(_copy_wallet)
        wallet_row.addWidget(wallet, 1)
        wallet_row.addWidget(copy_btn)
        layout.addLayout(wallet_row)

        ver_lbl = QLabel(f"Current version: {read_app_version()}")
        ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ver_lbl.setStyleSheet(f"color: {self.theme.accent_secondary}; font-weight: bold; margin-top: 4px;")
        layout.addWidget(ver_lbl)
        layout.addStretch(1)
        self.tabs.addTab(about_page, "About me")

        # Tab 2: Change log
        self.changelog_browser = QTextBrowser()
        self.changelog_browser.setOpenExternalLinks(True)
        self.changelog_browser.setMarkdown(read_changelog_markdown())
        self.tabs.addTab(self.changelog_browser, "Change log")

        bottom = QHBoxLayout()
        btn_logs = QPushButton("Open config / log folder")
        btn_logs.clicked.connect(lambda: open_path_in_os(str(CONFIG_DIR)))
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        bottom.addWidget(btn_logs)
        bottom.addStretch(1)
        bottom.addWidget(btn_close)
        outer.addLayout(bottom)

    def _apply_style(self) -> None:
        t = self.theme
        self.setStyleSheet(
            f"""
            QDialog {{ background-color: {t.bg_primary}; color: {t.text_primary}; }}
            QTabWidget::pane {{ border: 1px solid {t.border_idle}; background: {t.bg_secondary}; border-radius: 6px; }}
            QTabBar::tab {{ background: {t.bg_button_idle}; color: {t.text_secondary}; padding: 8px 14px; border: 1px solid {t.border_idle}; border-bottom: none; border-top-left-radius: 5px; border-top-right-radius: 5px; }}
            QTabBar::tab:selected {{ background: {t.bg_button_active}; color: {t.accent_primary}; border-color: {t.accent_primary}; }}
            QLineEdit, QTextBrowser {{
                background: {t.bg_primary}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 6px;
            }}
            QPushButton {{
                background: {t.bg_button_idle}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 6px 12px;
            }}
            QPushButton:hover {{ border-color: {t.accent_primary}; color: {t.accent_primary}; }}
            QLabel {{ color: {t.text_primary}; }}
            """
        )
