"""Procedural QPainterPath Sci-Fi vector icons for all 8 VIBE_CODE apps + dock/tray icons."""

from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient


def paint_app_icon(
    painter: QPainter,
    icon_id: str,
    rect: QRectF,
    accent: QColor,
    glow: float = 0.0,
) -> None:
    """Render an infinitely scalable bespoke Sci-Fi vector icon inside rect."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    cx = rect.center().x()
    cy = rect.center().y()
    r = min(rect.width(), rect.height()) * 0.42

    if glow > 0.05:
        grad = QRadialGradient(QPointF(cx, cy), r * 1.45)
        c_glow = QColor(accent)
        c_glow.setAlphaF(min(0.45, 0.18 + 0.25 * glow))
        grad.setColorAt(0.0, c_glow)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), r * 1.4, r * 1.4)

    stroke_w = max(1.4, r * 0.11)
    pen = QPen(accent, stroke_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if icon_id == "kpm":
        _draw_kpm(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "kitsu_data_tools":
        _draw_data_sync(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "kitsu_feedback":
        _draw_feedback(painter, cx, cy, r, accent, stroke_w)
    elif icon_id in ("jkrender", "render_plus"):
        _draw_jkrender(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "nuke_render_mgr":
        _draw_nuke_farm(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "automedia":
        _draw_automedia(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "autocollect":
        _draw_autocollect(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "autowrite":
        _draw_autowrite(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "macro":
        _draw_macro(painter, cx, cy, r, accent, stroke_w)
    elif icon_id == "folder":
        _draw_folder(painter, cx, cy, r, accent, stroke_w)
    else:
        _draw_custom(painter, cx, cy, r, accent, stroke_w)

    painter.restore()


def _hexagon(cx: float, cy: float, radius: float, rot_deg: float = -90.0) -> QPainterPath:
    path = QPainterPath()
    for i in range(6):
        ang = math.radians(rot_deg + i * 60.0)
        pt = QPointF(cx + radius * math.cos(ang), cy + radius * math.sin(ang))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _draw_kpm(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Hexagonal Holographic Core: nested hexagons + orbital pipeline nodes."""
    p.drawPath(_hexagon(cx, cy, r * 0.95))
    fill = QColor(accent)
    fill.setAlpha(45)
    p.setBrush(fill)
    p.drawPath(_hexagon(cx, cy, r * 0.52))
    p.setBrush(accent)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(3):
        ang = math.radians(-90 + i * 120)
        p.drawEllipse(QPointF(cx + r * 0.95 * math.cos(ang), cy + r * 0.95 * math.sin(ang)), sw * 1.15, sw * 1.15)
    p.drawEllipse(QPointF(cx, cy), sw * 1.3, sw * 1.3)


def _draw_data_sync(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Quantum Transfer Rings: twin cyber arcs + data blocks."""
    arc_rect = QRectF(cx - r * 0.85, cy - r * 0.85, r * 1.7, r * 1.7)
    p.drawArc(arc_rect, 25 * 16, 130 * 16)
    p.drawArc(arc_rect, 205 * 16, 130 * 16)
    # Arrow tips
    p.drawLine(QPointF(cx + r * 0.72, cy - r * 0.42), QPointF(cx + r * 0.92, cy - r * 0.18))
    p.drawLine(QPointF(cx - r * 0.72, cy + r * 0.42), QPointF(cx - r * 0.92, cy + r * 0.18))
    # Central data blocks
    fill = QColor(accent)
    fill.setAlpha(70)
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(cx - r * 0.36, cy - r * 0.28, r * 0.72, r * 0.22), 2, 2)
    p.drawRoundedRect(QRectF(cx - r * 0.36, cy + r * 0.06, r * 0.72, r * 0.22), 2, 2)


def _draw_feedback(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """HUD Reticle + Laser Stylus."""
    b = r * 0.82
    c = r * 0.34
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        px, py = cx + sx * b, cy + sy * b
        p.drawLine(QPointF(px, py), QPointF(px - sx * c, py))
        p.drawLine(QPointF(px, py), QPointF(px, py - sy * c))
    # Diagonal stylus
    stylus = QPainterPath()
    stylus.moveTo(cx - r * 0.38, cy + r * 0.38)
    stylus.lineTo(cx + r * 0.28, cy - r * 0.28)
    stylus.lineTo(cx + r * 0.44, cy - r * 0.44)
    p.drawPath(stylus)
    p.setBrush(accent)
    p.drawEllipse(QPointF(cx - r * 0.38, cy + r * 0.38), sw * 0.8, sw * 0.8)


def _draw_jkrender(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """RENDER+: Render film-frame with play core and 3 chunked render bars."""
    frame = QRectF(cx - r * 0.86, cy - r * 0.80, r * 1.72, r * 1.18)
    p.drawRoundedRect(frame, 3.5, 3.5)

    # Play / Render triangle centered inside frame
    tri = QPainterPath()
    tri.moveTo(cx - r * 0.18, cy - r * 0.44)
    tri.lineTo(cx + r * 0.34, cy - r * 0.21)
    tri.lineTo(cx - r * 0.18, cy + r * 0.02)
    tri.closeSubpath()
    fill = QColor(accent)
    fill.setAlpha(185)
    p.setBrush(fill)
    p.drawPath(tri)

    # 3 chunk progress bars below the frame
    p.setBrush(fill)
    bar_y = cy + r * 0.56
    bar_h = max(2.2, r * 0.20)
    widths = (r * 0.46, r * 0.56, r * 0.46)
    gap = r * 0.12
    total_w = sum(widths) + gap * 2
    bx = cx - total_w * 0.5
    for bw in widths:
        p.drawRoundedRect(QRectF(bx, bar_y, bw, bar_h), 1.4, 1.4)
        bx += bw + gap


def _draw_nuke_farm(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Nuclear Node Matrix: trefoil core + multi-worker bars."""
    p.drawEllipse(QPointF(cx, cy - r * 0.1), r * 0.22, r * 0.22)
    ring = QRectF(cx - r * 0.65, cy - r * 0.75, r * 1.3, r * 1.3)
    for start in (60, 180, 300):
        p.drawArc(ring, start * 16, 55 * 16)
    # 3 worker bars at bottom
    bar_w = r * 0.32
    for i, dx in enumerate((-r * 0.56, -r * 0.16, r * 0.24)):
        h = r * (0.28 + 0.08 * (i % 2))
        p.drawRoundedRect(QRectF(cx + dx, cy + r * 0.58 - h * 0.3, bar_w, h), 1.5, 1.5)


def _draw_automedia(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Spectral Prism Converter: layered EXR planes + play chevron."""
    p.drawRoundedRect(QRectF(cx - r * 0.82, cy - r * 0.66, r * 1.25, r * 1.05), 3, 3)
    p.drawRoundedRect(QRectF(cx - r * 0.45, cy - r * 0.35, r * 1.25, r * 1.05), 3, 3)
    tri = QPainterPath()
    tri.moveTo(cx + r * 0.02, cy - r * 0.08)
    tri.lineTo(cx + r * 0.42, cy + r * 0.18)
    tri.lineTo(cx + r * 0.02, cy + r * 0.44)
    tri.closeSubpath()
    fill = QColor(accent)
    fill.setAlpha(150)
    p.setBrush(fill)
    p.drawPath(tri)


def _draw_autocollect(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Cryo-Archive Vault Cube: isometric cube + inward arrows."""
    cube = _hexagon(cx, cy, r * 0.78, -90.0)
    fill = QColor(accent)
    fill.setAlpha(35)
    p.setBrush(fill)
    p.drawPath(cube)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for ang_deg in (-90, 30, 150):
        ang = math.radians(ang_deg)
        p.drawLine(QPointF(cx, cy), QPointF(cx + r * 0.78 * math.cos(ang), cy + r * 0.78 * math.sin(ang)))
    # Top inward arrow
    p.drawLine(QPointF(cx, cy - r * 0.98), QPointF(cx, cy - r * 0.55))


def _draw_autowrite(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    """Pipeline Write Node + Quill: beveled Nuke node box + output beam."""
    box = QRectF(cx - r * 0.72, cy - r * 0.52, r * 1.44, r * 0.96)
    fill = QColor(accent)
    fill.setAlpha(40)
    p.setBrush(fill)
    p.drawRoundedRect(box, 4, 4)
    # W chevron inside
    w_path = QPainterPath()
    w_path.moveTo(cx - r * 0.42, cy - r * 0.22)
    w_path.lineTo(cx - r * 0.2, cy + r * 0.22)
    w_path.lineTo(cx, cy - r * 0.08)
    w_path.lineTo(cx + r * 0.2, cy + r * 0.22)
    w_path.lineTo(cx + r * 0.42, cy - r * 0.22)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(w_path)
    # Output beam
    p.drawLine(QPointF(cx, cy + r * 0.44), QPointF(cx, cy + r * 0.88))


def _draw_macro(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    p.drawPath(_hexagon(cx, cy, r * 0.88, 0.0))
    bolt = QPainterPath()
    bolt.moveTo(cx + r * 0.14, cy - r * 0.52)
    bolt.lineTo(cx - r * 0.25, cy + r * 0.05)
    bolt.lineTo(cx + r * 0.05, cy + r * 0.05)
    bolt.lineTo(cx - r * 0.14, cy + r * 0.52)
    bolt.lineTo(cx + r * 0.26, cy - r * 0.05)
    bolt.lineTo(cx - r * 0.04, cy - r * 0.05)
    bolt.closeSubpath()
    fill = QColor(accent)
    fill.setAlpha(180)
    p.setBrush(fill)
    p.drawPath(bolt)


def _draw_folder(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    path = QPainterPath()
    path.moveTo(cx - r * 0.82, cy - r * 0.45)
    path.lineTo(cx - r * 0.25, cy - r * 0.45)
    path.lineTo(cx - r * 0.08, cy - r * 0.25)
    path.lineTo(cx + r * 0.82, cy - r * 0.25)
    path.lineTo(cx + r * 0.82, cy + r * 0.55)
    path.lineTo(cx - r * 0.82, cy + r * 0.55)
    path.closeSubpath()
    fill = QColor(accent)
    fill.setAlpha(55)
    p.setBrush(fill)
    p.drawPath(path)


def _draw_custom(p: QPainter, cx: float, cy: float, r: float, accent: QColor, sw: float) -> None:
    diamond = QPainterPath()
    diamond.moveTo(cx, cy - r * 0.85)
    diamond.lineTo(cx + r * 0.85, cy)
    diamond.lineTo(cx, cy + r * 0.85)
    diamond.lineTo(cx - r * 0.85, cy)
    diamond.closeSubpath()
    fill = QColor(accent)
    fill.setAlpha(60)
    p.setBrush(fill)
    p.drawPath(diamond)
    p.setBrush(accent)
    p.drawEllipse(QPointF(cx, cy), sw * 1.2, sw * 1.2)


def create_app_pixmap(size: int = 64) -> QPixmap:
    """Create the KITSU DOCKER brand icon pixmap."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#0B0F17"))
    p.setPen(QPen(QColor("#00E5FF"), max(2.0, size * 0.05)))
    p.drawRoundedRect(QRectF(2, 2, size - 4, size - 4), size * 0.22, size * 0.22)
    paint_app_icon(p, "kpm", QRectF(size * 0.14, size * 0.14, size * 0.72, size * 0.72), QColor("#00E5FF"), glow=0.8)
    p.end()
    return pm


def create_tray_icon() -> QIcon:
    """Return a crisp multi-size QIcon for the window and system tray."""
    icon = QIcon()
    for s in (16, 24, 32, 48, 64):
        icon.addPixmap(create_app_pixmap(s))
    return icon
