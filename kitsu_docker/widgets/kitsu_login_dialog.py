"""Sci-Fi Kitsu SSO Login & Account Dialog for KITSU DOCKER."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from kitsu_docker.kitsu_auth import KitsuAuthManager
from kitsu_docker.themes import get_theme


class _LoginWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        auth: KitsuAuthManager,
        mode: str,
        url: str,
        email: str,
        password: str,
        totp: str,
        token: str,
        verify_ssl: bool,
        remember: bool,
    ) -> None:
        super().__init__()
        self.auth = auth
        self.mode = mode
        self.url = url
        self.email = email
        self.password = password
        self.totp = totp
        self.token = token
        self.verify_ssl = verify_ssl
        self.remember = remember

    def run(self) -> None:
        try:
            if self.mode == "token":
                snap = self.auth.login_with_token(self.url, self.token, verify_ssl=self.verify_ssl)
            else:
                snap = self.auth.login(
                    self.url,
                    self.email,
                    self.password,
                    totp=self.totp,
                    verify_ssl=self.verify_ssl,
                    remember_password=self.remember,
                )
            self.succeeded.emit(snap)
        except Exception as exc:
            self.failed.emit(str(exc))


class KitsuLoginDialog(QDialog):
    """Centralized Kitsu SSO Login / Logout dialog."""

    def __init__(self, auth: KitsuAuthManager, theme_key: str = "cyber_obsidian", parent=None) -> None:
        super().__init__(parent)
        self.auth = auth
        self.theme = get_theme(theme_key)
        self._worker: Optional[_LoginWorker] = None
        self.logged_out = False

        self.setWindowTitle("KITSU DOCKER — Kitsu SSO Login")
        self.resize(460, 340)
        self._apply_style()

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel("KITSU CENTRAL SSO & EDGE CACHE")
        title.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {self.theme.accent_primary};")
        root.addWidget(title)

        form = QFormLayout()
        self.edit_url = QLineEdit(self.auth.url)
        self.edit_url.setPlaceholderText("https://kitsu.studio.com")
        self.chk_ssl = QCheckBox("Verify SSL Certificate")
        self.chk_ssl.setChecked(self.auth.verify_ssl)

        mode_row = QHBoxLayout()
        self.rb_pass = QRadioButton("Email + Password")
        self.rb_token = QRadioButton("API Token")
        if self.auth.auth_mode == "token":
            self.rb_token.setChecked(True)
        else:
            self.rb_pass.setChecked(True)
        self.rb_pass.toggled.connect(self._toggle_mode)
        mode_row.addWidget(self.rb_pass)
        mode_row.addWidget(self.rb_token)
        mode_row.addStretch(1)

        self.edit_email = QLineEdit(self.auth.email)
        self.edit_email.setPlaceholderText("artist@studio.com")
        self.edit_password = QLineEdit()
        self.edit_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_password.setPlaceholderText("Saved encrypted if checked below" if self.auth.is_authenticated else "")
        self.edit_totp = QLineEdit()
        self.edit_totp.setPlaceholderText("Optional 2FA code")
        self.edit_token = QLineEdit()
        self.edit_token.setEchoMode(QLineEdit.EchoMode.Password)

        self.chk_remember = QCheckBox("Save login permanently on this PC (DPAPI encrypted)")
        self.chk_remember.setChecked(True)

        form.addRow("Kitsu URL:", self.edit_url)
        form.addRow("", self.chk_ssl)
        form.addRow("Auth Mode:", mode_row)
        form.addRow("Email:", self.edit_email)
        form.addRow("Password:", self.edit_password)
        form.addRow("2FA TOTP:", self.edit_totp)
        form.addRow("API Token:", self.edit_token)
        form.addRow("", self.chk_remember)
        root.addLayout(form)

        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        if self.auth.is_authenticated:
            uname = self.auth.user.get("full_name") or self.auth.email or "Connected"
            self.lbl_status.setText(f"Connected as {uname}")
            self.lbl_status.setStyleSheet(f"color: {self.theme.success}; font-weight: bold;")
        else:
            self.lbl_status.setText("Not logged in to Kitsu.")
            self.lbl_status.setStyleSheet(f"color: {self.theme.text_secondary};")
        root.addWidget(self.lbl_status)

        btns = QHBoxLayout()
        self.btn_logout = QPushButton("Logout")
        self.btn_logout.setEnabled(self.auth.is_authenticated)
        self.btn_logout.clicked.connect(self._on_logout)
        self.btn_login = QPushButton("Connect && Pre-Warm")
        self.btn_login.clicked.connect(self._on_login)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.reject)

        btns.addWidget(self.btn_logout)
        btns.addStretch(1)
        btns.addWidget(self.btn_login)
        btns.addWidget(self.btn_close)
        root.addLayout(btns)

        self._toggle_mode()

    def _toggle_mode(self) -> None:
        is_tok = self.rb_token.isChecked()
        self.edit_email.setEnabled(not is_tok)
        self.edit_password.setEnabled(not is_tok)
        self.edit_totp.setEnabled(not is_tok)
        self.edit_token.setEnabled(is_tok)

    def _on_login(self) -> None:
        url = self.edit_url.text().strip()
        if not url:
            self.lbl_status.setText("Please enter Kitsu server URL.")
            self.lbl_status.setStyleSheet(f"color: {self.theme.danger};")
            return
        mode = "token" if self.rb_token.isChecked() else "password"
        self.btn_login.setEnabled(False)
        self.lbl_status.setText("Authenticating with Kitsu...")
        self.lbl_status.setStyleSheet(f"color: {self.theme.accent_primary};")

        self._worker = _LoginWorker(
            self.auth,
            mode=mode,
            url=url,
            email=self.edit_email.text().strip(),
            password=self.edit_password.text(),
            totp=self.edit_totp.text().strip(),
            token=self.edit_token.text().strip(),
            verify_ssl=self.chk_ssl.isChecked(),
            remember=self.chk_remember.isChecked(),
        )
        self._worker.succeeded.connect(self._on_login_ok)
        self._worker.failed.connect(self._on_login_fail)
        self._worker.start()

    def _on_login_ok(self, _snap: dict) -> None:
        self.btn_login.setEnabled(True)
        self.btn_logout.setEnabled(True)
        self.logged_out = False
        self.accept()

    def _on_login_fail(self, err: str) -> None:
        self.btn_login.setEnabled(True)
        self.lbl_status.setText(err)
        self.lbl_status.setStyleSheet(f"color: {self.theme.danger};")

    def _on_logout(self) -> None:
        self.auth.logout()
        self.logged_out = True
        self.edit_password.clear()
        self.edit_token.clear()
        self.btn_logout.setEnabled(False)
        self.lbl_status.setText("Logged out. Saved credentials cleared.")
        self.lbl_status.setStyleSheet(f"color: {self.theme.warning};")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._worker and self._worker.isRunning():
            self._worker.wait(1500)
        super().closeEvent(event)

    def _apply_style(self) -> None:
        t = self.theme
        self.setStyleSheet(
            f"""
            QDialog {{ background-color: {t.bg_primary}; color: {t.text_primary}; }}
            QLineEdit {{ background: {t.bg_secondary}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 5px 8px; }}
            QPushButton {{ background: {t.bg_button_idle}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 4px; padding: 6px 12px; }}
            QPushButton:hover {{ border-color: {t.accent_primary}; color: {t.accent_primary}; }}
            QCheckBox, QRadioButton, QLabel {{ color: {t.text_primary}; }}
            """
        )
