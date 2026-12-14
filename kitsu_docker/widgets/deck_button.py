"""Chamfered Sci-Fi Stream Deck keycap button with 4 scale tiers, live animations, and drag-and-drop."""

from __future__ import annotations

import math
from pathlib import Path
from typing import List

from PySide6.QtCore import (
    QEasingCurve,
    QMimeData,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QToolTip, QWidget

from kitsu_docker.app_registry import AppEntry
from kitsu_docker.icons import paint_app_icon
from kitsu_docker.themes import SciFiTheme


class DeckButton(QWidget):
    """Responsive Stream Deck keycap widget."""

    clicked_app = Signal(str, bool)          # (app_id, force_new)
    files_dropped = Signal(str, list)        # (app_id, list[str])
    context_requested = Signal(str, QPoint)  # (app_id, global_pos)
    reorder_requested = Signal(str, str)     # (source_app_id, target_app_id)

    def __init__(self, app: AppEntry, theme: SciFiTheme, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self.theme = theme
        self.running = False
        self.booting = False
        self.hovered = False
        self.pressed = False
        self.drag_over = False
        self.pids: List[int] = []
        self.ram_mb: float = 0.0
        self.animation_style: str = "plasma_orbit"
        self.anim_phase: float = 0.0
        self._icon_cache: dict = {}
        self._text_cache: dict = {}
        self._cached_key_dims: tuple[int, int] = (0, 0)
        self._cached_key_path: Optional[QPainterPath] = None
        self._drag_start_pos: Optional[QPoint] = None
        self._press_depth: float = 0.0
        self._release_pending: bool = False
        self._press_anim = QVariantAnimation(self)
        self._press_anim.setStartValue(0.0)
        self._press_anim.setEndValue(1.0)
        self._press_anim.valueChanged.connect(self._on_press_anim_value)
        self._press_anim.finished.connect(self._on_press_anim_finished)

        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.setInterval(90)
        self._tip_timer.timeout.connect(self._show_instant_tooltip)

        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{app.label} — {app.subtitle}")

    def _show_instant_tooltip(self) -> None:
        if not self.hovered:
            return
        tip = f"{self.app.label} — {self.app.subtitle}" if self.app.subtitle else self.app.label
        QToolTip.showText(
            self.mapToGlobal(QPoint(self.width() // 2, self.height() + 4)),
            tip,
            self,
        )

    def set_theme(self, theme: SciFiTheme) -> None:
        self.theme = theme
        self.update()

    def set_runtime_state(self, running: bool, pids: List[int], ram_mb: float) -> None:
        changed = (self.running != running) or (len(self.pids) != len(pids)) or (abs(self.ram_mb - ram_mb) >= 1.0)
        self.running = running
        self.pids = list(pids)
        self.ram_mb = ram_mb
        if running and self.booting:
            self.booting = False
            changed = True
        if changed:
            self.update()

    def set_booting(self, booting: bool) -> None:
        if self.booting != booting:
            self.booting = booting
            self.update()

    def needs_animation(self) -> bool:
        if self.booting or self.hovered:
            return True
        if self.running and self.animation_style != "minimal":
            return True
        return False

    def advance_animation(self, phase: float) -> None:
        self.anim_phase = phase
        if self.needs_animation():
            self.update()

    def scale_tier(self) -> str:
        m = min(self.width(), self.height())
        if m < 48:
            return "micro"
        if m < 76:
            return "compact"
        if m < 130:
            return "deck"
        return "expanded"

    def _on_press_anim_value(self, value) -> None:
        self._press_depth = max(0.0, min(1.0, float(value)))
        self.update()

    def _on_press_anim_finished(self) -> None:
        if self._release_pending and not self.pressed:
            self._run_spring_back()

    def _start_press_in(self) -> None:
        self._release_pending = False
        self._press_anim.stop()
        self._press_anim.setDuration(75)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.setStartValue(self._press_depth)
        self._press_anim.setEndValue(1.0)
        self._press_anim.start()

    def _run_spring_back(self) -> None:
        self._release_pending = False
        self._press_anim.stop()
        self._press_anim.setDuration(135)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._press_anim.setStartValue(self._press_depth)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()

    def _start_press_out(self) -> None:
        if self._press_anim.state() == QVariantAnimation.State.Running and self._press_depth < 0.72:
            self._release_pending = True
        else:
            self._run_spring_back()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self.hovered = True
        self.update()
        self._tip_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self.hovered = False
        self._tip_timer.stop()
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            if event.modifiers() & Qt.KeyboardModifier.AltModifier:
                event.ignore()
                return
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self._drag_start_pos = event.position().toPoint()
                event.accept()
                return
            self.pressed = True
            self._start_press_in()
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.context_requested.emit(self.app.id, event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_start_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if (event.position().toPoint() - self._drag_start_pos).manhattanLength() >= 10:
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData("application/x-kitsu-appid", self.app.id.encode("utf-8"))
                drag.setMimeData(mime)
                drag.setPixmap(self.grab())
                self._drag_start_pos = None
                drag.exec(Qt.DropAction.MoveAction)
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._drag_start_pos = None
        if event.button() == Qt.MouseButton.LeftButton and self.pressed:
            self.pressed = False
            self._start_press_out()
            if self.rect().contains(event.position().toPoint()):
                force_new = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.clicked_app.emit(self.app.id, force_new)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _accepts_urls(self, urls) -> List[str]:
        paths: List[str] = []
        for u in urls:
            if u.isLocalFile():
                p = u.toLocalFile()
                if Path(p).is_dir() and self.app.accepts_folders:
                    paths.append(p)
                elif not self.app.drop_extensions:
                    if self.app.kind == "app":
                        paths.append(p)
                else:
                    ext = Path(p).suffix.lower()
                    if ext in [e.lower() for e in self.app.drop_extensions]:
                        paths.append(p)
        return paths

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasFormat("application/x-kitsu-appid"):
            src_id = bytes(event.mimeData().data("application/x-kitsu-appid")).decode("utf-8", errors="ignore")
            if src_id and src_id != self.app.id:
                self.drag_over = True
                self.update()
                event.acceptProposedAction()
                return
        if event.mimeData().hasUrls():
            valid = self._accepts_urls(event.mimeData().urls())
            if valid:
                self.drag_over = True
                self.update()
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:  # type: ignore[override]
        self.drag_over = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        self.drag_over = False
        self.update()
        if event.mimeData().hasFormat("application/x-kitsu-appid"):
            src_id = bytes(event.mimeData().data("application/x-kitsu-appid")).decode("utf-8", errors="ignore")
            if src_id and src_id != self.app.id:
                self.reorder_requested.emit(src_id, self.app.id)
                event.acceptProposedAction()
                return
        if event.mimeData().hasUrls():
            valid = self._accepts_urls(event.mimeData().urls())
            if valid:
                self.files_dropped.emit(self.app.id, valid)
                event.acceptProposedAction()
                return
        event.ignore()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        w, h = self.width(), self.height()
        if w < 8 or h < 8:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tier = self.scale_tier()
        mode = getattr(self.theme, "style_mode", "hud")
        is_studio = mode == "studio"
        is_modern = mode in ("studio", "liquid_glass", "deep_teal_neumorph")
        accent = QColor(self.app.accent_color)
        inset_pad = 4.0 if mode == "deep_teal_neumorph" else 2.0
        rect = QRectF(inset_pad, inset_pad, w - inset_pad * 2.0, h - inset_pad * 2.0)
        cache_key = (w, h, mode)
        if self._cached_key_path is None or self._cached_key_dims != cache_key:
            kp = QPainterPath()
            if is_modern:
                max_r = 15.0 if mode in ("liquid_glass", "deep_teal_neumorph") else 10.0
                radius = min(max_r, min(w, h) * 0.16)
                kp.addRoundedRect(rect, radius, radius)
            else:
                chamfer = min(10.0, min(w, h) * 0.14)
                x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
                kp.moveTo(x0 + chamfer, y0)
                kp.lineTo(x1 - chamfer * 0.4, y0)
                kp.lineTo(x1, y0 + chamfer * 0.4)
                kp.lineTo(x1, y1 - chamfer)
                kp.lineTo(x1 - chamfer, y1)
                kp.lineTo(x0 + chamfer * 0.4, y1)
                kp.lineTo(x0, y1 - chamfer * 0.4)
                kp.lineTo(x0, y0 + chamfer)
                kp.closeSubpath()
            self._cached_key_path = kp
            self._cached_key_dims = cache_key
        key_path = self._cached_key_path

        depth = self._press_depth if self._press_depth > 0.001 else (1.0 if self.pressed else 0.0)
        if depth > 0.001:
            # Layer 1: Recessed switch socket behind the depressed keycap
            p.fillPath(key_path, QColor(4, 6, 10, int(190 * depth)))
            p.setPen(QPen(QColor(0, 0, 0, int(220 * depth)), 1.6))
            p.drawPath(key_path)

            # Layer 2: Perspective shrink + physical Y-drop
            p.save()
            scale = 1.0 - 0.052 * depth
            p.translate(w * 0.5, h * 0.5 + 2.8 * depth)
            p.scale(scale, scale)
            p.translate(-w * 0.5, -h * 0.5)

        # Background fill
        if self.running:
            bg = QColor(self.theme.bg_button_active)
        elif self.hovered:
            bg = QColor(self.theme.bg_button_hover)
        else:
            bg = QColor(self.theme.bg_button_idle)

        if self.running and self.animation_style == "pulse_aura":
            pulse = 0.5 + 0.5 * math.sin(self.anim_phase * 2.0 * math.pi)
            bg = bg.lighter(int(100 + 14 * pulse))

        if mode == "liquid_glass":
            # Dark Smoked Glossy Crystal card
            glass_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            if self.running or self.hovered:
                glass_grad.setColorAt(0.0, QColor(52, 58, 74, 200))
                glass_grad.setColorAt(0.42, QColor(24, 28, 38, 222))
                glass_grad.setColorAt(1.0, QColor(11, 13, 19, 242))
            else:
                glass_grad.setColorAt(0.0, QColor(38, 43, 56, 185))
                glass_grad.setColorAt(0.45, QColor(17, 20, 28, 215))
                glass_grad.setColorAt(1.0, QColor(9, 11, 16, 238))
            p.fillPath(key_path, glass_grad)

            p.save()
            p.setClipPath(key_path)
            # Glossy top-half reflection (dimmed slightly when depressed)
            sheen_alpha = int((58 if self.hovered else 42) * (1.0 - 0.55 * depth))
            if tier in ("deck", "expanded") and sheen_alpha > 2:
                sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
                sheen.setColorAt(0.0, QColor(255, 255, 255, sheen_alpha))
                sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillPath(key_path, sheen)
            # App-colored caustic glow + diagonal prism refraction flare at bottom-right
            caustic = QRadialGradient(QPointF(rect.right() - rect.width() * 0.2, rect.bottom() - rect.height() * 0.14), max(w, h) * 0.58)
            c_ca = QColor(accent); c_ca.setAlpha(78 if (self.hovered or self.running) else 52)
            caustic.setColorAt(0.0, c_ca)
            caustic.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillPath(key_path, caustic)
            flare = QLinearGradient(QPointF(rect.center().x(), rect.bottom()), QPointF(rect.right(), rect.center().y()))
            flare.setColorAt(0.0, QColor(255, 255, 255, 0))
            flare.setColorAt(0.5, QColor(255, 255, 255, 18))
            flare.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillPath(key_path, flare)
            p.restore()

            if self.drag_over or self.booting:
                tint = QColor(accent); tint.setAlpha(44)
                p.fillPath(key_path, tint)

            # Inner dark glass bevel + outer specular crystal rim
            inner_rect = rect.adjusted(1.5, 1.5, -1.5, -1.5)
            p.setPen(QPen(QColor(0, 0, 0, 120), 1.0))
            p.drawRoundedRect(inner_rect, 13.5, 13.5)

            if self.drag_over or self.pressed:
                border_pen = QPen(accent, 1.9)
            else:
                rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
                rim.setColorAt(0.0, QColor(255, 255, 255, 225 if self.hovered else 190))
                rim.setColorAt(0.42, QColor(185, 198, 226, 95))
                c_rim = QColor(accent); c_rim.setAlpha(195 if (self.hovered or self.running) else 135)
                rim.setColorAt(1.0, c_rim)
                border_pen = QPen(rim, 1.5)
            p.setPen(border_pen)
            p.drawPath(key_path)
        elif mode == "deep_teal_neumorph":
            r_rad = min(15.0, min(w, h) * 0.16)
            is_inset = self.pressed or self.running
            if not is_inset:
                # Extruded raised layer: dark drop shadow + top-left light rim + Deep Teal Silk gradient
                shadow_path = QPainterPath()
                shadow_path.addRoundedRect(rect.translated(2.2, 2.8), r_rad, r_rad)
                p.fillPath(shadow_path, QColor(4, 18, 22, 145))
                light_path = QPainterPath()
                light_path.addRoundedRect(rect.translated(-1.2, -1.2), r_rad, r_rad)
                p.fillPath(light_path, QColor(92, 225, 230, 34 if not self.hovered else 52))

                silk = QLinearGradient(rect.topLeft(), rect.bottomRight())
                silk.setColorAt(0.0, QColor("#16586A") if self.hovered else QColor("#134E5E"))
                silk.setColorAt(1.0, QColor("#0D3942") if self.hovered else QColor("#0B3037"))
                p.fillPath(key_path, silk)

                spec = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                spec.setColorAt(0.0, QColor(255, 255, 255, 92 if self.hovered else 68))
                spec.setColorAt(0.5, QColor(255, 255, 255, 18))
                spec.setColorAt(1.0, QColor(4, 18, 22, 160))
                p.setPen(QPen(spec, 1.2))
                p.drawPath(key_path)
            else:
                # Inset / Pressed layer (debossed well)
                well = QLinearGradient(rect.topLeft(), rect.bottomRight())
                well.setColorAt(0.0, QColor("#072127"))
                well.setColorAt(1.0, QColor("#0D3841"))
                p.fillPath(key_path, well)
                inset_rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
                inset_rim.setColorAt(0.0, QColor(4, 16, 20, 220))
                inset_rim.setColorAt(1.0, QColor(92, 225, 230, 90 if self.pressed else 65))
                p.setPen(QPen(inset_rim, 1.3))
                p.drawPath(key_path)
            if self.drag_over:
                tint = QColor(self.theme.accent_primary)
                tint.setAlpha(42)
                p.fillPath(key_path, tint)
                p.setPen(QPen(QColor(self.theme.accent_primary), 1.6))
                p.drawPath(key_path)
        elif is_studio:
            p.fillPath(key_path, bg)
            if self.drag_over:
                tint = QColor(self.theme.accent_secondary)
                tint.setAlpha(28)
                p.fillPath(key_path, tint)
            elif self.booting:
                tint = QColor(self.theme.accent_primary)
                tint.setAlpha(18)
                p.fillPath(key_path, tint)
            if self.drag_over:
                border_color = QColor(self.theme.accent_secondary)
                border_w = 1.6
            elif self.pressed:
                border_color = QColor(self.theme.accent_primary)
                border_w = 1.5
            elif self.hovered:
                border_color = QColor("#3B404C")
                border_w = 1.2
            elif self.running:
                border_color = QColor("#39443C")
                border_w = 1.2
            else:
                border_color = QColor(self.theme.border_idle)
                border_w = 1.0
            p.setPen(QPen(border_color, border_w))
            p.drawPath(key_path)
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            grad.setColorAt(0.0, bg.lighter(115))
            grad.setColorAt(1.0, bg.darker(115))
            p.fillPath(key_path, grad)

            # Running / Booting subtle tint
            if self.running or self.booting or self.drag_over:
                tint = QColor(accent)
                tint.setAlpha(38 if self.drag_over else (28 if self.running else 20))
                p.fillPath(key_path, tint)

            # Glass sheen on Deck / Expanded
            if tier in ("deck", "expanded"):
                sheen = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
                sheen.setColorAt(0.0, QColor(255, 255, 255, 22))
                sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillPath(key_path, sheen)

            if self.drag_over or self.pressed:
                border_color = accent
                border_w = 2.2
            elif self.running:
                border_color = accent
                border_w = 1.6
            elif self.hovered:
                border_color = QColor(accent)
                border_color.setAlpha(200)
                border_w = 1.4
            else:
                border_color = QColor(self.theme.border_idle)
                border_w = 1.0
            p.setPen(QPen(border_color, border_w))
            p.drawPath(key_path)

        # Live animations
        if self.booting:
            # High-speed orbital scanner arc
            scan_r = min(w, h) * 0.36
            scan_rect = QRectF(rect.center().x() - scan_r, rect.center().y() - scan_r, scan_r * 2, scan_r * 2)
            p.setPen(QPen(accent, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            start_deg = int((self.anim_phase * 360.0) % 360)
            p.drawArc(scan_rect, -start_deg * 16, 110 * 16)
        elif self.running and self.animation_style == "plasma_orbit":
            p.save()
            p.setClipPath(key_path)
            ang = self.anim_phase * 2.0 * math.pi
            orbit_x = rect.center().x() + math.cos(ang) * (w * 0.48)
            orbit_y = rect.center().y() + math.sin(ang) * (h * 0.48)
            glow_c = QColor(accent)
            glow_c.setAlpha(220)
            p.setPen(QPen(glow_c, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPoint(QPointF(orbit_x, orbit_y))
            p.restore()
        elif self.running and self.animation_style == "scanline":
            p.save()
            p.setClipPath(key_path)
            y_scan = rect.top() + (self.anim_phase % 1.0) * rect.height()
            sc_c = QColor(accent)
            sc_c.setAlpha(95)
            p.setPen(QPen(sc_c, 1.8))
            p.drawLine(QPointF(rect.left(), y_scan), QPointF(rect.right(), y_scan))
            p.restore()

        # Icon placement by tier (cached HiDPI pixmap for 100x faster repaints)
        glow_amt = (0.88 if mode == "liquid_glass" else 0.0) if is_modern else (1.0 if self.running else (0.55 if self.hovered else 0.1))
        if tier == "micro":
            icon_rect = QRectF(rect.left() + 4, rect.top() + 4, rect.width() - 8, rect.height() - 8)
            self._draw_cached_icon(p, icon_rect, accent, glow_amt)
        elif tier == "compact":
            icon_h = rect.height() * 0.56
            icon_rect = QRectF(rect.left() + 6, rect.top() + 5, rect.width() - 12, icon_h)
            self._draw_cached_icon(p, icon_rect, accent, glow_amt)
            self._draw_label(p, QRectF(rect.left() + 3, rect.top() + icon_h + 4, rect.width() - 6, rect.height() - icon_h - 6), 8.5)
        elif tier in ("deck", "expanded"):
            icon_h = rect.height() * (0.55 if tier == "deck" else 0.48)
            pad_x = 10 if tier == "deck" else 14
            pad_y = 8 if tier == "deck" else 12
            icon_rect = QRectF(rect.left() + pad_x, rect.top() + pad_y, rect.width() - pad_x * 2, icon_h)
            if is_modern:
                box_s = min(icon_rect.width(), icon_rect.height()) * (0.92 if tier == "deck" else 0.90)
                box = QRectF(icon_rect.center().x() - box_s / 2, icon_rect.center().y() - box_s / 2, box_s, box_s)
                box_r = 14.0 if mode in ("liquid_glass", "deep_teal_neumorph") else (11.0 if tier == "deck" else 13.0)
                if mode == "liquid_glass":
                    # Hollow 3D Crystal Cube: outer bloom + dark transparent crystal core + double bevel wall + specular glint
                    aura = QRadialGradient(box.center(), box_s * 0.98)
                    c_au = QColor(accent); c_au.setAlpha(110)
                    aura.setColorAt(0.0, c_au)
                    aura.setColorAt(1.0, QColor(0, 0, 0, 0))
                    p.setBrush(aura); p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(box.center(), box_s * 0.88, box_s * 0.88)

                    # Transparent dark-crystal interior (hollow glass look)
                    cube_grad = QLinearGradient(box.topLeft(), box.bottomRight())
                    c_tl = QColor(accent); c_tl.setAlpha(68)
                    c_mid = QColor(14, 17, 24, 130)
                    c_br = QColor(accent); c_br.setAlpha(95)
                    cube_grad.setColorAt(0.0, c_tl)
                    cube_grad.setColorAt(0.5, c_mid)
                    cube_grad.setColorAt(1.0, c_br)
                    p.setBrush(cube_grad)
                    outer_rim = QLinearGradient(box.topLeft(), box.bottomRight())
                    outer_rim.setColorAt(0.0, QColor(255, 255, 255, 245))
                    outer_rim.setColorAt(0.45, QColor(accent).lighter(155))
                    outer_rim.setColorAt(1.0, QColor(255, 255, 255, 185))
                    p.setPen(QPen(outer_rim, 1.6))
                    p.drawRoundedRect(box, box_r, box_r)

                    # Thick inner glass bevel wall (3.5px optical refraction depth)
                    bevel_box = box.adjusted(2.8, 2.8, -2.8, -2.8)
                    bevel_rim = QLinearGradient(bevel_box.topLeft(), bevel_box.bottomRight())
                    bevel_rim.setColorAt(0.0, QColor(255, 255, 255, 115))
                    bevel_rim.setColorAt(0.5, QColor(accent).lighter(140))
                    bevel_rim.setColorAt(1.0, QColor(accent))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(bevel_rim, 2.2))
                    p.drawRoundedRect(bevel_box, max(6.0, box_r - 2.5), max(6.0, box_r - 2.5))

                    # Crystal specular glint at top-left
                    hi_rect = QRectF(box.left() + 4.5, box.top() + 3.5, box.width() - 9.0, box.height() * 0.34)
                    hi_grad = QLinearGradient(hi_rect.topLeft(), hi_rect.bottomLeft())
                    hi_grad.setColorAt(0.0, QColor(255, 255, 255, 165))
                    hi_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.setBrush(hi_grad); p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(hi_rect, box_r * 0.55, box_r * 0.55)
                    # Crisp specular corner glint dot
                    p.setBrush(QColor(255, 255, 255, 220))
                    p.drawEllipse(QPointF(box.left() + 8.5, box.top() + 7.5), 2.0, 1.3)
                elif mode == "deep_teal_neumorph":
                    c_t = QColor(7, 33, 39, 175)
                    c_r = QColor(92, 225, 230, 80)
                    p.setBrush(c_t); p.setPen(QPen(c_r, 1.0))
                    p.drawRoundedRect(box, box_r, box_r)
                else:
                    c_t = QColor(accent); c_t.setAlpha(22)
                    c_r = QColor(accent); c_r.setAlpha(55)
                    p.setBrush(c_t); p.setPen(QPen(c_r, 1.0))
                    p.drawRoundedRect(box, box_r, box_r)
                ins = 7 if tier == "deck" else 9
                icon_col = QColor(accent).lighter(155) if mode == "liquid_glass" else accent
                self._draw_cached_icon(p, box.adjusted(ins, ins, -ins, -ins), icon_col, glow_amt)
            else:
                self._draw_cached_icon(p, icon_rect, accent, glow_amt)

            if tier == "deck":
                self._draw_label(p, QRectF(rect.left() + 4, rect.top() + icon_h + 7, rect.width() - 8, 20), 9.5)
            else:
                lbl_y = rect.top() + icon_h + 12
                self._draw_label(p, QRectF(rect.left() + 6, lbl_y, rect.width() - 12, 20), 10.5)
                # Subtitle
                p.setPen(QColor(self.theme.text_secondary))
                sub_font, sub_text = self._get_cached_text(self.app.subtitle, rect.width() - 12, 8.0, min_pt=5.5, bold=False)
                p.setFont(sub_font)
                p.drawText(
                    QRectF(rect.left() + 6, lbl_y + 19, rect.width() - 12, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    sub_text,
                )
                # Live RAM & instance count
                if self.running:
                    meta = f"{int(round(self.ram_mb))} MB" if self.ram_mb > 0 else "ONLINE"
                    if len(self.pids) > 1:
                        meta = f"×{len(self.pids)} • {meta}"
                    p.setPen(accent)
                    p.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
                    p.drawText(
                        QRectF(rect.left() + 6, rect.bottom() - 20, rect.width() - 12, 16),
                        Qt.AlignmentFlag.AlignCenter,
                        meta,
                    )

        # Instance count badge (×2, ×3...) on top-left in Deck / Expanded tiers
        if self.running and len(self.pids) > 1 and tier in ("deck", "expanded"):
            p.setPen(accent)
            p.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
            p.drawText(QRectF(rect.left() + 6.0, rect.top() + 3.0, 28.0, 14.0), Qt.AlignmentFlag.AlignLeft, f"×{len(self.pids)}")

        # Green circular running badge at the bottom-right corner of the plugin icon
        if self.running:
            dot_r = max(3.5, min(6.0, min(icon_rect.width(), icon_rect.height()) * 0.14))
            dot_cx = min(rect.right() - dot_r - 2.0, icon_rect.right() - dot_r * 0.4)
            dot_cy = min(rect.bottom() - dot_r - 2.0, icon_rect.bottom() - dot_r * 0.4)
            dot_pos = QPointF(dot_cx, dot_cy)
            p.setPen(QPen(QColor(self.theme.bg_primary), 1.6))
            p.setBrush(QColor("#22C55E"))
            p.drawEllipse(dot_pos, dot_r, dot_r)
        elif self.booting:
            led_r = 3.2 if tier == "micro" else 4.0
            led_pos = QPointF(rect.right() - 9.0, rect.top() + 9.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.theme.warning))
            p.drawEllipse(led_pos, led_r, led_r)

        if depth > 0.001:
            # Layer 3 & 4: Concave inner shadow + actuation rim flash on bottom edge
            p.save()
            p.setClipPath(key_path)
            conc = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
            conc.setColorAt(0.0, QColor(0, 0, 0, int(135 * depth)))
            conc.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillPath(key_path, conc)
            p.restore()
            if depth >= 0.55:
                flash_c = QColor(accent)
                flash_c.setAlpha(int(175 * (depth - 0.5) * 2.0))
                p.setPen(QPen(flash_c, 1.8))
                p.drawLine(
                    QPointF(rect.left() + 14, rect.bottom() - 0.5),
                    QPointF(rect.right() - 14, rect.bottom() - 0.5),
                )
            p.restore()

        p.end()

    def _draw_cached_icon(self, p: QPainter, icon_rect: QRectF, accent: QColor, glow_amt: float) -> None:
        iw = max(8, int(round(icon_rect.width())))
        ih = max(8, int(round(icon_rect.height())))
        dpr = float(self.devicePixelRatioF() or 1.0)
        key = (self.app.icon_id, self.app.icon_path, iw, ih, round(dpr, 2), accent.name(), round(glow_amt, 2))
        pm = self._icon_cache.get(key)
        if pm is None:
            if len(self._icon_cache) > 12:
                self._icon_cache.clear()
            pw = max(8, int(round(iw * dpr)))
            ph = max(8, int(round(ih * dpr)))
            pm = QPixmap(pw, ph)
            pm.fill(Qt.GlobalColor.transparent)
            pm.setDevicePixelRatio(dpr)

            loaded_custom = False
            if self.app.icon_path and Path(self.app.icon_path).is_file():
                src_pm = QPixmap(self.app.icon_path)
                if not src_pm.isNull():
                    scaled = src_pm.scaled(
                        pw,
                        ph,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    scaled.setDevicePixelRatio(dpr)
                    ip = QPainter(pm)
                    dx = (iw - scaled.width() / dpr) / 2.0
                    dy = (ih - scaled.height() / dpr) / 2.0
                    ip.drawPixmap(QPointF(dx, dy), scaled)
                    ip.end()
                    loaded_custom = True

            if not loaded_custom:
                ip = QPainter(pm)
                ip.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                paint_app_icon(ip, self.app.icon_id, QRectF(0, 0, iw, ih), accent, glow=glow_amt)
                ip.end()
            self._icon_cache[key] = pm
        p.drawPixmap(icon_rect.topLeft(), pm)

    def _get_cached_text(
        self,
        text: str,
        max_width: float,
        start_pt: float,
        min_pt: float = 4.5,
        bold: bool = True,
        letter_spacing: float = 0.6,
    ) -> tuple[QFont, str]:
        avail_w = max(8.0, max_width)
        key = (text, int(round(avail_w)), start_pt, min_pt, bold)
        cached = self._text_cache.get(key)
        if cached is not None:
            return cached
        if len(self._text_cache) > 16:
            self._text_cache.clear()
        font = self._fit_font(text, avail_w, start_pt, min_pt=min_pt, bold=bold, letter_spacing=letter_spacing)
        elided = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, avail_w)
        res = (font, elided)
        self._text_cache[key] = res
        return res

    @staticmethod
    def _fit_font(
        text: str,
        max_width: float,
        start_pt: float,
        min_pt: float = 4.5,
        bold: bool = True,
        letter_spacing: float = 0.6,
    ) -> QFont:
        """Shrink font pixel size (and letter spacing if tight) so text fits inside max_width without clipping."""
        font = QFont("Segoe UI")
        font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        start_px = max(8, int(round(start_pt * 1.33)))
        min_px = max(7, int(round(min_pt * 1.33)))
        target_w = max(8.0, max_width)
        for px in range(start_px, min_px - 1, -1):
            font.setPixelSize(px)
            sp = letter_spacing if px >= 10 else max(0.0, letter_spacing * (px - min_px) / 4.0)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, sp)
            if QFontMetricsF(font).horizontalAdvance(text) <= target_w:
                return font
        font.setPixelSize(min_px)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.0)
        return font

    def _draw_label(self, p: QPainter, rect: QRectF, pt_size: float) -> None:
        p.setPen(QColor(self.theme.text_primary))
        font, text = self._get_cached_text(self.app.label, rect.width() - 4.0, pt_size, min_pt=4.5, bold=True, letter_spacing=0.6)
        p.setFont(font)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
