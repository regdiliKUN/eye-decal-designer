"""Tool icons and cursors drawn with QPainter (no image files needed)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QCursor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def _canvas(size=32):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    return pm, p


def _poly(pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _draw(name, p, fg, bg):
    pen = QPen(fg, 2.0)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QBrush(bg))
    if name == "select":
        p.setBrush(QBrush(fg))
        p.drawPolygon(_poly([(8, 4), (8, 26), (13, 21), (17, 29), (20, 28), (16, 20), (23, 20)]))
    elif name == "direct":
        p.setBrush(QBrush(bg))
        p.drawPolygon(_poly([(8, 4), (8, 26), (13, 21), (17, 29), (20, 28), (16, 20), (23, 20)]))
    elif name == "pen":
        path = QPainterPath()
        path.moveTo(16, 3)
        path.lineTo(24, 15)
        path.lineTo(19, 27)
        path.lineTo(13, 27)
        path.lineTo(8, 15)
        path.closeSubpath()
        p.setBrush(QBrush(fg))
        p.drawPath(path)
        p.setPen(QPen(bg, 1.6))
        p.drawLine(QPointF(16, 6), QPointF(16, 17))
        p.setBrush(QBrush(bg))
        p.drawEllipse(QPointF(16, 18), 2, 2)
        p.setPen(QPen(fg, 2))
        p.drawLine(QPointF(12, 29), QPointF(20, 29))
    elif name == "ellipse":
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(4, 8, 24, 16))
    elif name == "pick":
        p.setBrush(QBrush(fg))
        path = QPainterPath()
        path.moveTo(4, 28)
        path.lineTo(7, 21)
        path.lineTo(18, 10)
        path.lineTo(22, 14)
        path.lineTo(11, 25)
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(QRectF(19, 4, 9, 9), 3, 3)
    elif name == "bucket":
        p.setBrush(QBrush(bg))
        p.drawPolygon(_poly([(5, 14), (15, 4), (26, 15), (16, 25)]))
        p.setBrush(QBrush(fg))
        p.drawEllipse(QPointF(26, 24), 3, 4)
    elif name == "gradient":
        p.setPen(QPen(fg, 1.5))
        g = QPainterPath()
        p.setBrush(QBrush(QColor(255, 255, 255)))
        p.drawRect(QRectF(4, 7, 24, 18))
        for i in range(8):
            c = QColor(fg)
            c.setAlphaF(i / 7.0)
            p.fillRect(QRectF(5 + i * 23 / 8.0, 8, 23 / 8.0 + 0.5, 16), c)
    elif name == "hand":
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(QRectF(8, 12, 16, 16), 5, 5)
        for x in (9, 13, 17, 21):
            p.drawRoundedRect(QRectF(x, 5 + abs(15 - x) / 3.0, 3.5, 12), 1.7, 1.7)
    elif name == "zoom":
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(13, 13), 8, 8)
        p.setPen(QPen(fg, 3.5))
        p.drawLine(QPointF(19, 19), QPointF(28, 28))
    elif name == "rotate":
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.arcMoveTo(QRectF(6, 6, 20, 20), 200)
        path.arcTo(QRectF(6, 6, 20, 20), 200, -250)
        p.drawPath(path)
        p.setBrush(QBrush(fg))
        p.drawPolygon(_poly([(24, 3), (28, 12), (19, 10)]))


def icon(name):
    pm, p = _canvas()
    _draw(name, p, QColor(40, 40, 46), QColor(255, 255, 255))
    p.end()
    return QIcon(pm)


def _badge(p, badge, col, width):
    """Illustrator-style pen hint next to the cursor: * new path, o close, + add, - delete, / continue."""
    p.setPen(QPen(col, width, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    cx, cy = 22.5, 26.5
    if badge == "new":
        for dx, dy in ((0, -3.5), (3.0, -1.8), (3.0, 1.8)):
            p.drawLine(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
    elif badge == "close":
        p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
    elif badge == "add":
        p.drawLine(QPointF(cx - 3.5, cy), QPointF(cx + 3.5, cy))
        p.drawLine(QPointF(cx, cy - 3.5), QPointF(cx, cy + 3.5))
    elif badge == "delete":
        p.drawLine(QPointF(cx - 3.5, cy), QPointF(cx + 3.5, cy))
    elif badge == "continue":
        p.drawLine(QPointF(cx - 2.5, cy + 3.5), QPointF(cx + 2.5, cy - 3.5))


_cursor_cache = {}
PEN_TIP = (4, 27)          # pen cursor hotspot = nib tip


def cursor(name, badge=None):
    """Two-tone cursor (white outline + dark body) with the hotspot where the tool acts. Drawn at 2x and tagged
    with devicePixelRatio 2 so it stays sharp on 200% screens; Qt takes the hotspot in device-independent pixels."""
    key = (name, badge)
    if key in _cursor_cache:
        return _cursor_cache[key]
    k = 2
    pm = QPixmap(32 * k, 32 * k)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(k, k)
    slanted = name == "pen"
    if slanted:
        # Illustrator-style: nib tip at the lower left (the hotspot), body going up-right, about 2/3 of the icon size
        p.save()
        p.translate(*PEN_TIP)
        p.rotate(-135)
        p.scale(0.82, 0.82)
        p.translate(-16, -3)
    for dx, dy in ((1, 1), (-0.6, 0), (0, -0.6), (0.6, 0)):
        p.translate(dx, dy)
        _draw(name, p, QColor(255, 255, 255), QColor(255, 255, 255))
        p.translate(-dx, -dy)
    _draw(name, p, QColor(20, 20, 24), QColor(255, 255, 255))
    if slanted:
        p.restore()
    if badge:
        _badge(p, badge, QColor(255, 255, 255), 3.6)
        _badge(p, badge, QColor(20, 20, 24), 1.6)
    p.end()
    pm.setDevicePixelRatio(k)
    hot = {"pen": PEN_TIP, "pick": (4, 28), "bucket": (26, 28), "zoom": (13, 13), "rotate": (16, 16)}.get(name, (8, 4))
    c = QCursor(pm, *hot)
    _cursor_cache[key] = c
    return c
