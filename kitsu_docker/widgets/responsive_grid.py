"""Responsive optimal grid solver and container widget for KITSU DOCKER."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QGridLayout, QWidget

from kitsu_docker.app_registry import AppEntry
from kitsu_docker.themes import SciFiTheme
from kitsu_docker.widgets.deck_button import DeckButton


def compute_optimal_grid(
    item_count: int,
    width: int,
    height: int,
    layout_mode: str = "auto",
) -> Tuple[int, int]:
    """Compute (cols, rows) for item_count inside (width, height) or forced layout_mode."""
    if item_count <= 0:
        return (1, 1)

    if layout_mode == "horizontal":
        return (item_count, 1)
    if layout_mode == "vertical":
        return (1, item_count)
    if layout_mode == "grid_4x2":
        return (4, max(2, math.ceil(item_count / 4)))
    if layout_mode == "grid_2x4":
        return (2, max(4, math.ceil(item_count / 2)))
    if layout_mode == "grid_3x3":
        return (3, max(3, math.ceil(item_count / 3)))

    # Auto mode: pick (cols, rows) minimizing wasted cells & aspect distortion
    w = max(1, width)
    h = max(1, height)
    container_aspect = w / float(h)

    best_score = float("inf")
    best_grid = (item_count, 1)

    for cols in range(1, item_count + 1):
        rows = math.ceil(item_count / cols)
        cell_w = w / float(cols)
        cell_h = h / float(rows)
        cell_aspect = cell_w / max(1.0, cell_h)
        # Prefer near-square cells (aspect ~ 1.0..1.25) and low empty slots
        aspect_penalty = abs(math.log(max(0.05, cell_aspect / 1.1)))
        empty_slots = (cols * rows) - item_count
        grid_aspect = cols / float(rows)
        container_match = abs(math.log(max(0.05, grid_aspect / container_aspect))) * 0.35
        score = aspect_penalty + empty_slots * 0.28 + container_match
        if score < best_score:
            best_score = score
            best_grid = (cols, rows)

    return best_grid


class ResponsiveDeckGrid(QWidget):
    """Dynamic grid container holding DeckButtons that reflows on resize."""

    app_clicked = Signal(str, bool)
    files_dropped = Signal(str, list)
    context_requested = Signal(str, QPoint)
    app_reordered = Signal(str, str)  # (source_app_id, target_app_id)

    def __init__(self, theme: SciFiTheme, parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.layout_mode = "auto"
        self.animation_style = "plasma_orbit"
        self.buttons: Dict[str, DeckButton] = {}
        self._ordered_ids: List[str] = []
        self._current_grid_dims: Tuple[int, int] = (0, 0)
        self._current_order: List[str] = []

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(6, 4, 6, 6)
        self._grid.setSpacing(6)

    def set_apps(self, apps: List[AppEntry]) -> None:
        # Clear existing
        for btn in self.buttons.values():
            self._grid.removeWidget(btn)
            btn.deleteLater()
        self.buttons.clear()
        self._ordered_ids.clear()

        for app in apps:
            btn = DeckButton(app, self.theme, self)
            btn.animation_style = self.animation_style
            btn.clicked_app.connect(self.app_clicked.emit)
            btn.files_dropped.connect(self.files_dropped.emit)
            btn.context_requested.connect(self.context_requested.emit)
            btn.reorder_requested.connect(self.app_reordered.emit)
            self.buttons[app.id] = btn
            self._ordered_ids.append(app.id)

        self._current_grid_dims = (0, 0)
        self.relayout()

    def set_theme(self, theme: SciFiTheme) -> None:
        self.theme = theme
        for btn in self.buttons.values():
            btn.set_theme(theme)

    def set_layout_mode(self, mode: str) -> None:
        if self.layout_mode != mode:
            self.layout_mode = mode
            self._current_grid_dims = (0, 0)
        self.relayout()

    def set_animation_style(self, style: str) -> None:
        self.animation_style = style
        for btn in self.buttons.values():
            btn.animation_style = style
            btn.update()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self.relayout()

    def relayout(self) -> None:
        count = len(self._ordered_ids)
        if count == 0:
            return
        cols, _rows = compute_optimal_grid(count, self.width(), self.height(), self.layout_mode)
        total_rows = math.ceil(count / cols)
        if (cols, total_rows) == self._current_grid_dims and self._ordered_ids == self._current_order:
            return

        self._current_grid_dims = (cols, total_rows)
        self._current_order = list(self._ordered_ids)

        while self._grid.count():
            self._grid.takeAt(0)

        for idx, aid in enumerate(self._ordered_ids):
            btn = self.buttons[aid]
            r = idx // cols
            c = idx % cols
            self._grid.addWidget(btn, r, c)

        for c in range(self._grid.columnCount()):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)
        for r in range(self._grid.rowCount()):
            self._grid.setRowStretch(r, 1 if r < total_rows else 0)
