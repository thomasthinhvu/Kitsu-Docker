"""Quick Command Palette (Ctrl+K / /) for launching apps, macros, Kitsu projects, and actions."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from kitsu_docker.config import DockConfig
from kitsu_docker.themes import get_theme


class CommandPalette(QDialog):
    """Keyboard-first quick launcher & action palette."""

    action_triggered = Signal(str, str)  # (kind, payload): "app"|"project"|"action"

    def __init__(
        self,
        config: DockConfig,
        kitsu_projects: Optional[List[Dict[str, Any]]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.kitsu_projects = kitsu_projects or []
        self.theme = get_theme(config.theme)
        self._items: List[Dict[str, str]] = []

        self.setWindowTitle("KITSU DOCKER — Quick Launch")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup)
        self.resize(460, 340)
        self._apply_style()

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(6)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Search apps, macros, Kitsu projects, or actions... (Enter to run)")
        self.search_edit.setFont(QFont("Segoe UI", 10))
        self.search_edit.textChanged.connect(self._filter)
        self.search_edit.returnPressed.connect(self._activate_current)
        root.addWidget(self.search_edit)

        self.list_widget = QListWidget(self)
        self.list_widget.itemActivated.connect(lambda _item: self._activate_current())
        root.addWidget(self.list_widget, 1)

        self._build_entries()
        self._filter("")
        self.search_edit.installEventFilter(self)
        self.search_edit.setFocus()

    def _build_entries(self) -> None:
        self._items.clear()
        for app in self.config.apps:
            if not app.enabled:
                continue
            tag = "MACRO" if app.kind == "macro" else "APP"
            self._items.append(
                {
                    "kind": "app",
                    "payload": app.id,
                    "title": f"[{tag}] {app.label} — {app.subtitle}",
                    "search": f"{app.label} {app.subtitle} {app.id}".lower(),
                }
            )
        for proj in self.kitsu_projects:
            pid = str(proj.get("id") or "")
            pname = str(proj.get("name") or "")
            if pid and pname:
                self._items.append(
                    {
                        "kind": "project",
                        "payload": pid,
                        "title": f"[KITSU PROJECT] Switch to {pname}",
                        "search": f"project kitsu {pname}".lower(),
                    }
                )
        for act_id, label in (
            ("kitsu_login", "[ACTION] Kitsu SSO Login / Account..."),
            ("kitsu_sync", "[ACTION] Force Sync Kitsu Edge Cache"),
            ("open_plugins", "[ACTION] Open Plugins/ Folder"),
            ("rescan_plugins", "[ACTION] Rescan Plugins/ Folder"),
            ("settings", "[ACTION] Dock Settings..."),
            ("info", "[ACTION] Info & Changelog..."),
        ):
            self._items.append({"kind": "action", "payload": act_id, "title": label, "search": label.lower()})

    def _filter(self, query: str) -> None:
        q = query.strip().lower()
        terms = [t for t in q.split() if t]
        self.list_widget.clear()
        for entry in self._items:
            if all(t in entry["search"] for t in terms):
                item = QListWidgetItem(entry["title"])
                item.setData(Qt.ItemDataRole.UserRole, (entry["kind"], entry["payload"]))
                self.list_widget.addItem(item)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _activate_current(self) -> None:
        item = self.list_widget.currentItem()
        if not item:
            return
        kind, payload = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        self.action_triggered.emit(kind, payload)

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if obj is self.search_edit and event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                row = min(self.list_widget.count() - 1, self.list_widget.currentRow() + 1)
                self.list_widget.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Up:
                row = max(0, self.list_widget.currentRow() - 1)
                self.list_widget.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(obj, event)

    def _apply_style(self) -> None:
        t = self.theme
        self.setStyleSheet(
            f"""
            QDialog {{ background: {t.bg_primary}; border: 1.5px solid {t.accent_primary}; border-radius: 8px; }}
            QLineEdit {{ background: {t.bg_secondary}; color: {t.text_primary}; border: 1px solid {t.accent_primary}; border-radius: 5px; padding: 7px 10px; }}
            QListWidget {{ background: {t.bg_secondary}; color: {t.text_primary}; border: 1px solid {t.border_idle}; border-radius: 5px; outline: none; }}
            QListWidget::item {{ padding: 6px 8px; border-radius: 4px; }}
            QListWidget::item:selected {{ background: {t.bg_button_active}; color: {t.accent_primary}; }}
            """
        )
