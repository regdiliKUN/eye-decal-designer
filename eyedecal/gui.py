"""EyeDecal main window (v2.1): Illustrator/Photoshop-style tools, free-transform box, multiple references with
true-colour eyedropper, compare window, layers with opacity/clip, fill (solid/linear/radial) & stroke,
SVG save, exports."""
import copy
import json
import math
import os
import sys

from PySide6.QtCore import QEvent, QLibraryInfo, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QTranslator
from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor, QCursor, QIcon, QImage, QKeySequence,
                           QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap,
                           QPolygonF, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QColorDialog,
                               QComboBox, QDialog, QDialogButtonBox, QDockWidget, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGraphicsItem, QGridLayout, QProxyStyle, QScrollArea, QSizePolicy, QStyle, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QRadioButton,
                               QSlider, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import core, i18n, icons, prefs, prepress, set_ui
from .i18n import T

APP = T("眼贴设计器")
HANDLE_PX = 5
ROTATE_PX = 22
NODE_PX = 5
HIT_PX = 5

TOOLS = [("select", T("选择"), "V", T("移动/缩放/旋转：拖框内移动；拖边或角缩放（Shift 等比，Alt 以中心）；鼠标移到四角外侧旋转（Shift 每次 15°）。空白处拖动框选，Shift+点击加选，Ctrl+点击选参考图，Esc 取消选择。")),
         ("direct", T("直接选择"), "A", T("改锚点：点或框选锚点（Shift 加选），拖动一起移动；拖平滑点的手柄另一侧跟着转，按住 Alt 单独拖；双击锚点切换角点/平滑点；Delete 删锚点；方向键微移。")),
         ("pen", T("钢笔"), "P", T("单击加角点，拖动拉出曲线（拖动时按 Alt 只动出向手柄，Shift 约束 45°）；点回起点闭合，回车/Esc 结束；Ctrl+Z 或退格撤上一个点。选中路径后：点线段加锚点，点锚点删锚点，点开放端点接着画；按住 Ctrl 临时直接选择。")),
         ("ellipse", T("椭圆"), "L", T("拖出椭圆：Shift 正圆，Alt 从中心画。")),
         ("pick", T("吸管"), "I", T("点一下取色，颜色只放进当前色块（填色或描边），不改任何形状；用油漆桶（K）点形状上色。默认取参考图原色（不受透明度、上层图形影响）。其他工具里按住 Alt 点击也能临时吸色；对照窗里也能吸。")),
         ("bucket", T("油漆桶"), "K", T("点形状：填当前填色；Shift+点：上当前描边。")),
         ("gradient", T("渐变"), "G", T("在形状上拖出渐变：线性是起点→终点，径向是圆心→外圈（填色类型选“径向渐变”时）。Shift 约束 45°。")),
         ("hand", T("抓手"), "H", T("拖动画面；任何工具下按住空格也能临时拖动。")),
         ("zoom", T("缩放"), "Z", T("按住左右拖动连续缩放（右放大、左缩小）；单击放大，Alt+单击或右键单击缩小。任何工具下滚轮都能缩放，Shift+滚轮左右滚动，Ctrl+0 适合窗口。"))]
TOOL_TIPS = {k: t for k, _, _, t in TOOLS}


def snap45(origin, pt):
    dx, dy = pt.x() - origin.x(), pt.y() - origin.y()
    a = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    d = dx * math.cos(a) + dy * math.sin(a)
    return QPointF(origin.x() + d * math.cos(a), origin.y() + d * math.sin(a))


def split_cubic(p0, p1, p2, p3, t):
    def lerp(a, b):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    a, b, c = lerp(p0, p1), lerp(p1, p2), lerp(p2, p3)
    d, e = lerp(a, b), lerp(b, c)
    f = lerp(d, e)
    return a, d, f, e, c


def cubic_point(p0, p1, p2, p3, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def image_color(img, x, y, r=1):
    xi, yi = int(math.floor(x)), int(math.floor(y))
    if not (0 <= xi < img.width() and 0 <= yi < img.height()):
        return None
    rs = gs = bs = wsum = 0.0
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if 0 <= xi + dx < img.width() and 0 <= yi + dy < img.height():
                c = img.pixelColor(xi + dx, yi + dy)
                a = c.alphaF()                       # transparent pixels have no colour: weight by alpha
                rs, gs, bs, wsum = rs + c.red() * a, gs + c.green() * a, bs + c.blue() * a, wsum + a
    if wsum < 0.05:
        return None
    return QColor(round(rs / wsum), round(gs / wsum), round(bs / wsum))


def retracted(n, side):
    """True when the node's in- or out-handle sits on the anchor (no curve on that side)."""
    i = 2 if side == "in" else 4
    return abs(n[i] - n[0]) < 1e-9 and abs(n[i + 1] - n[1]) < 1e-9


def delete_anchor(path, ni):
    """Remove anchor ni and, like Illustrator, re-shape the neighbouring handles so the single new segment
    follows the two old segments as closely as possible (least-squares cubic fit, tangent directions kept)."""
    nodes = path["nodes"]
    k = len(nodes)
    closed = path["closed"]
    has_prev = closed or ni > 0
    has_next = closed or ni < k - 1
    if k < 3 or not (has_prev and has_next):
        del nodes[ni]
        return
    prev, gone, nxt = nodes[(ni - 1) % k], nodes[ni], nodes[(ni + 1) % k]
    if retracted(prev, "out") and retracted(gone, "in") and retracted(gone, "out") and retracted(nxt, "in"):
        del nodes[ni]                       # polygon corner: the result is a straight edge
        return
    pts = []
    for a, b in ((prev, gone), (gone, nxt)):
        P = [(a[0], a[1]), (a[4], a[5]), (b[2], b[3]), (b[0], b[1])]
        pts += [cubic_point(*P, j / 24.0) for j in range(24 if a is prev else 25)]
    d = [0.0]
    for j in range(1, len(pts)):
        d.append(d[-1] + math.hypot(pts[j][0] - pts[j - 1][0], pts[j][1] - pts[j - 1][1]))
    del nodes[ni]
    if d[-1] < 1e-12:
        return
    u = [x / d[-1] for x in d]
    p0, p3 = (prev[0], prev[1]), (nxt[0], nxt[1])

    def unit(vx, vy, fx, fy):
        L = math.hypot(vx, vy)
        if L < 1e-12:
            vx, vy = fx, fy
            L = math.hypot(vx, vy) or 1.0
        return vx / L, vy / L
    t1 = unit(prev[4] - prev[0], prev[5] - prev[1], gone[0] - prev[0], gone[1] - prev[1])
    t2 = unit(nxt[2] - nxt[0], nxt[3] - nxt[1], gone[0] - nxt[0], gone[1] - nxt[1])
    c00 = c01 = c11 = x0 = x1 = 0.0
    for (px, py), t in zip(pts, u):
        b0, b1, b2, b3 = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        a1 = (t1[0] * b1, t1[1] * b1)
        a2 = (t2[0] * b2, t2[1] * b2)
        rx = px - (p0[0] * (b0 + b1) + p3[0] * (b2 + b3))
        ry = py - (p0[1] * (b0 + b1) + p3[1] * (b2 + b3))
        c00 += a1[0] * a1[0] + a1[1] * a1[1]
        c01 += a1[0] * a2[0] + a1[1] * a2[1]
        c11 += a2[0] * a2[0] + a2[1] * a2[1]
        x0 += a1[0] * rx + a1[1] * ry
        x1 += a2[0] * rx + a2[1] * ry
    seg = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    det = c00 * c11 - c01 * c01
    al1 = al2 = seg / 3.0
    if abs(det) > 1e-18:
        f1, f2 = (x0 * c11 - x1 * c01) / det, (c00 * x1 - c01 * x0) / det
        if f1 > 1e-6 * seg and f2 > 1e-6 * seg:
            al1, al2 = f1, f2
    prev[4], prev[5] = p0[0] + t1[0] * al1, p0[1] + t1[1] * al1
    nxt[2], nxt[3] = p3[0] + t2[0] * al2, p3[1] + t2[1] * al2


# ======================================================================= canvas
class ArtItem(QGraphicsItem):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setZValue(10)
        self._rect = QRectF()
        self.sync()

    def sync(self):
        d = self.win.doc
        r = QRectF(-2 * d["width"] - 50, -2 * d["height"] - 50, 5 * d["width"] + 100, 5 * d["height"] + 100)
        if r != self._rect:
            self.prepareGeometryChange()
            self._rect = r
        return r

    def boundingRect(self):
        return self._rect

    def paint(self, painter, option, widget=None):
        w = self.win
        if w.outline_mode:
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(QPen(QColor(0, 0, 0), 0))
            painter.setBrush(Qt.NoBrush)
            for li, L, s in core.iter_shapes(w.doc):
                if L.get("visible", True) and s.get("visible", True):
                    painter.drawPath(core.shape_qpath(s))
            return
        if w.art_opacity < 1:
            painter.setOpacity(w.art_opacity)
        core.render(w.doc, painter)


class Canvas(QGraphicsView):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setBackgroundBrush(QColor(88, 88, 96))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.op = None
        self.space = False
        self.alt = False
        self.hover = None
        self.no_overlay = False

    def scale_px(self):
        return self.transform().m11() or 1.0

    def px(self, n):
        return n / self.scale_px()

    def scene_pt(self, e):
        return self.mapToScene(e.position().toPoint())

    def drawBackground(self, p, rect):
        super().drawBackground(p, rect)
        if self.win.white_board:
            d = self.win.doc
            p.fillRect(QRectF(0, 0, d["width"], d["height"]), QColor(255, 255, 255))

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if e.modifiers() & Qt.ShiftModifier or dy == 0:
            delta = dy or e.angleDelta().x()
            self.auto_fit = False
            sb = self.horizontalScrollBar()
            sb.setValue(sb.value() - delta)
            return
        self.zoom_by(1.2 ** (dy / 120.0), e.position().toPoint())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "auto_fit", False):
            QTimer.singleShot(0, self.win.fit_view)    # e.g. the window was maximised / docks moved after start-up

    def zoom_by(self, f, vpos=None):
        """Zoom by factor f keeping the scene point under viewport position vpos where it is (the view centre when
        vpos is None). Done by hand: our mouseMoveEvent doesn't call QGraphicsView's, so AnchorUnderMouse would use
        a stale mouse position."""
        s = self.scale_px() * f
        if not 0.5 < s < 20000:
            return
        self.auto_fit = False
        if vpos is None:
            vpos = self.viewport().rect().center()
        anchor = self.mapToScene(vpos)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.scale(f, f)
        p = self.viewportTransform().map(anchor)
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        h.setValue(h.value() + round(p.x() - vpos.x()))
        v.setValue(v.value() + round(p.y() - vpos.y()))
        self.win.update_status()

    # files dragged from Explorer are handled by the main window (images -> references, designs -> open)
    def dragEnterEvent(self, e):
        self.win.dragEnterEvent(e)

    def dragMoveEvent(self, e):
        self.win.dragMoveEvent(e)

    def dropEvent(self, e):
        self.win.dropEvent(e)

    # ---------- keys
    def keyPressEvent(self, e):
        k = e.key()
        w = self.win
        if k == Qt.Key_Space and not e.isAutoRepeat():
            self.space = True
            self.viewport().setCursor(Qt.OpenHandCursor)
            return
        if k == Qt.Key_Alt:
            self.alt = True
            self.update_cursor(self.hover)
        if k == Qt.Key_Control and not e.isAutoRepeat() and w.tool == "pen" and not self.op:
            w.temp_tool("direct")
            return
        if w.tool == "pen" and w.pen_id is not None:
            if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
                w.pen_finish()
                return
            if k == Qt.Key_Backspace:
                w.pen_backspace()
                return
        if k == Qt.Key_Escape:
            w.deselect()
            return
        if Qt.Key_0 <= k <= Qt.Key_9 and not (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier)):
            if w.set_opacity_key(k - Qt.Key_0):
                return
        if k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 0.1 if e.modifiers() & Qt.ShiftModifier else 0.01
            dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(k, 0)
            dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(k, 0)
            w.nudge(dx, dy)
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.space = False
            self.update_cursor(self.hover)
            return
        if e.key() == Qt.Key_Alt:
            self.alt = False
            if self.win.st_tip.text().startswith(T("吸管：")) and self.win.tool != "pick":   # hover preview only
                self.win.st_tip.setText(TOOL_TIPS.get(self.win.tool, ""))
            self.win.pick_preview = None
            self.update_cursor(self.hover)
            self.viewport().update()
        if e.key() == Qt.Key_Control and not e.isAutoRepeat() and self.win.temp_prev is not None:
            self.win.temp_tool(None)
            return
        super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        self.alt = False
        self.space = False
        if self.win.temp_prev is not None:
            self.win.temp_tool(None)
        super().focusOutEvent(e)

    def picking(self, pt=None, mods=None):
        """Eyedropper active: pick tool, or Alt held where Alt has no other meaning at this point."""
        w = self.win
        ctrl = bool((QApplication.keyboardModifiers() if mods is None else mods) & Qt.ControlModifier)
        if w.tool == "pick":
            return not ctrl                                   # Ctrl+click = temporary selection tool
        alt = self.alt if mods is None else bool(mods & Qt.AltModifier)
        if not alt or self.op:
            return False
        if w.tool in ("bucket", "gradient", "hand"):
            return True
        if w.tool == "pen":
            return w.pen_id is None and (pt is None or w.pen_gesture_at(pt) is None)
        if w.tool == "select" and pt is not None:
            box = w.selection_box()
            return box is None or (w.hit_handle(box, pt) is None and not w.in_rotate_zone(box, pt))
        if w.tool == "direct" and pt is not None:
            s = w.edit_target()
            return s is None or s["type"] != "path" or w.node_hit(s, pt) is None
        return False

    def update_cursor(self, pos=None):
        t = self.win.tool
        if self.space or (t == "hand" and not (self.alt and self.picking(pos))):
            c = QCursor(Qt.OpenHandCursor)
        elif self.picking(pos):
            c = icons.cursor("pick")
        elif t == "pen":
            c = icons.cursor("pen", self.win.pen_badge(pos))
        elif t == "bucket":
            c = icons.cursor("bucket")
        elif t == "zoom":
            c = icons.cursor("zoom")
        elif t in ("ellipse", "gradient"):
            c = QCursor(Qt.CrossCursor)
        elif t == "select" and pos is not None:
            c = self.select_hover_cursor(pos)
        else:
            c = QCursor(Qt.ArrowCursor)
        self.viewport().setCursor(c)

    # ---------- mouse
    def mousePressEvent(self, e):
        self.setFocus()
        pt = self.scene_pt(e)
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and (self.space or self.win.tool == "hand")
                                               and not (e.modifiers() & Qt.AltModifier)):
            self.op = ("pan", e.position().toPoint())
            self.viewport().setCursor(Qt.ClosedHandCursor)
            return
        if e.button() == Qt.RightButton and self.win.tool == "zoom":
            self.zoom_by(1 / 1.5, e.position().toPoint())      # right-click with the zoom tool = zoom out
            return
        if e.button() != Qt.LeftButton:
            return
        mods = e.modifiers()
        if self.picking(pt, mods):
            self.win.pick_at(pt, e.position().toPoint())
            return
        t = self.win.tool
        if mods & Qt.ControlModifier and t in ("ellipse", "bucket", "gradient", "pick", "zoom"):
            t = "select"                                     # Ctrl = temporary selection tool, as in Illustrator
        if t == "zoom":
            # Photoshop-style scrubby zoom: drag right = in, left = out, around the press point; a click = one step
            vp = e.position().toPoint()
            self.op = ("zoomdrag", vp, self.scale_px(), bool(mods & Qt.AltModifier), False)
            return
        handler = getattr(self.win, "press_" + t, None)
        if handler:
            self.op = handler(pt, mods)

    def mouseMoveEvent(self, e):
        pt = self.scene_pt(e)
        self.hover = pt
        w = self.win
        w.update_status(pt)
        if self.op and self.op[0] == "zoomdrag":
            _, vp, s0, alt, moved = self.op
            dx = e.position().x() - vp.x()
            if moved or abs(dx) > 3:
                target = s0 * (1.012 ** dx)
                self.zoom_by(target / self.scale_px(), vp)
                self.op = ("zoomdrag", vp, s0, alt, True)
            return
        if self.op and self.op[0] == "pan":
            p = e.position().toPoint()
            d = p - self.op[1]
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - d.y())
            self.op = ("pan", p)
            self.auto_fit = False
            return
        if self.op:
            w.drag(self.op, pt, e.modifiers())
            return
        self.update_cursor(pt)
        if self.picking(pt, e.modifiers()):
            col, src = w.sample(pt, e.position().toPoint())
            w.pick_preview = (pt, col)
            w.st_tip.setText(T("吸管：%s（%s）") % (col.name() if col else "—", src))
        else:
            if w.pick_preview is not None and w.st_tip.text().startswith(T("吸管：")):
                w.st_tip.setText(TOOL_TIPS.get(w.tool, ""))
            w.pick_preview = None
        if w.tool in ("pen", "pick") or w.pick_preview is not None or self.alt:
            self.viewport().update()

    def mouseReleaseEvent(self, e):
        if self.op:
            op = self.op
            self.op = None
            if op[0] == "zoomdrag":
                if not op[4]:                                   # a click, not a drag
                    self.zoom_by(1 / 1.5 if op[3] else 1.5, op[1])
            elif op[0] != "pan":
                self.win.release(op, self.scene_pt(e), e.modifiers())
            self.update_cursor(self.scene_pt(e))

    def mouseDoubleClickEvent(self, e):
        w = self.win
        if w.tool == "direct" and e.button() == Qt.LeftButton:
            w.toggle_smooth(self.scene_pt(e))
            return
        if w.tool == "select" and e.button() == Qt.LeftButton:
            hit = w.hit_shape(self.scene_pt(e))
            if hit is not None:
                w.set_tool("direct")
                w.set_sel([hit])
                w.set_edit(hit)
                w.selection_changed()
            return
        super().mouseDoubleClickEvent(e)

    def select_hover_cursor(self, pt):
        box = self.win.selection_box()
        if box is None:
            return QCursor(Qt.ArrowCursor)
        h = self.win.hit_handle(box, pt)
        if h is not None:
            return QCursor({0: Qt.SizeFDiagCursor, 4: Qt.SizeFDiagCursor, 2: Qt.SizeBDiagCursor, 6: Qt.SizeBDiagCursor,
                            1: Qt.SizeVerCursor, 5: Qt.SizeVerCursor, 3: Qt.SizeHorCursor, 7: Qt.SizeHorCursor}[h])
        if self.win.in_rotate_zone(box, pt):
            return icons.cursor("rotate")
        if box.contains(pt):
            return QCursor(Qt.SizeAllCursor)
        return QCursor(Qt.ArrowCursor)

    # ---------- overlays
    def drawForeground(self, p, rect):
        if self.no_overlay:
            return
        w = self.win
        d = w.doc
        s = 1.0 / self.scale_px()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(30, 30, 30, 160), 0, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0, 0, d["width"], d["height"]))
        blue = QColor(0, 140, 255)
        p.setPen(QPen(blue, 0))
        for sid in w.sel:
            _, sh = core.find_shape(d, sid)
            if sh is not None:
                p.drawPath(core.shape_qpath(sh))
        if w.ref_ok(w.sel_ref):
            p.drawPolygon(w.ref_polygon(w.sel_ref))
        if w.tool == "select":
            box = w.selection_box()
            if box is not None:
                p.setPen(QPen(blue, 0))
                p.drawRect(box)
                p.setBrush(QBrush(QColor(255, 255, 255)))
                for hp in w.handle_points(box):
                    p.drawRect(QRectF(hp.x() - HANDLE_PX * s, hp.y() - HANDLE_PX * s, 2 * HANDLE_PX * s, 2 * HANDLE_PX * s))
                p.setBrush(Qt.NoBrush)
        sh = w.edit_target()
        if w.tool in ("direct", "pen") and sh is not None:
            if sh["type"] == "path":
                for pi, path in enumerate(sh["paths"]):
                    for ni, n in enumerate(path["nodes"]):
                        a = QPointF(n[0], n[1])
                        for hx, hy in ((n[2], n[3]), (n[4], n[5])):
                            if abs(hx - n[0]) > 1e-9 or abs(hy - n[1]) > 1e-9:
                                p.setPen(QPen(QColor(255, 140, 0), 0))
                                p.drawLine(a, QPointF(hx, hy))
                                p.setBrush(QBrush(QColor(255, 140, 0)))
                                p.drawEllipse(QPointF(hx, hy), 3.5 * s, 3.5 * s)
                        chosen = (pi, ni) in w.node_sel
                        p.setPen(QPen(blue, 0))
                        p.setBrush(QBrush(blue if chosen else QColor(255, 255, 255)))
                        p.drawRect(QRectF(n[0] - NODE_PX * s, n[1] - NODE_PX * s, 2 * NODE_PX * s, 2 * NODE_PX * s))
            else:
                p.setPen(QPen(blue, 0))
                p.setBrush(QBrush(QColor(255, 255, 255)))
                for q in w.ellipse_node_points(sh):
                    p.drawRect(QRectF(q.x() - NODE_PX * s, q.y() - NODE_PX * s, 2 * NODE_PX * s, 2 * NODE_PX * s))
        if w.tool == "pen" and w.pen_id is not None and self.hover is not None and not self.op:
            ps = w.pen_shape()
            if ps and ps["paths"][w.pen_path]["nodes"]:
                n = ps["paths"][w.pen_path]["nodes"][-1]
                rb = QPainterPath(QPointF(n[0], n[1]))
                rb.cubicTo(QPointF(n[4], n[5]), self.hover, self.hover)
                p.setPen(QPen(blue, 0, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawPath(rb)
        if self.op and self.op[0] in ("ellipse", "marquee", "node_marquee") and w.preview_rect is not None:
            p.setPen(QPen(blue, 0, Qt.DashLine))
            if self.op[0] == "ellipse":
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(w.preview_rect)
            else:
                p.setBrush(QBrush(QColor(0, 140, 255, 30)))
                p.drawRect(w.preview_rect)
        if w.tool == "gradient":
            for sid in w.sel:
                _, g = core.find_shape(d, sid)
                if g is not None and core.is_gradient(g["fill"]):
                    v = g["fill"]["vector"]
                    p.setPen(QPen(QColor(20, 20, 20), 0))
                    if g["fill"]["type"] == "radial":
                        rr = math.hypot(v[1][0] - v[0][0], v[1][1] - v[0][1])
                        p.setBrush(Qt.NoBrush)
                        p.drawEllipse(QPointF(*v[0]), rr, rr)
                    p.drawLine(QPointF(*v[0]), QPointF(*v[1]))
                    p.setBrush(QBrush(QColor(255, 255, 255)))
                    p.drawEllipse(QPointF(*v[0]), 4 * s, 4 * s)
                    p.setBrush(QBrush(QColor(20, 20, 20)))
                    p.drawRect(QRectF(v[1][0] - 4 * s, v[1][1] - 4 * s, 8 * s, 8 * s))
        if w.pick_preview is not None and w.pick_preview[1] is not None:
            c, col = w.pick_preview
            r = 22 * s
            cen = QPointF(c.x() + 34 * s, c.y() - 34 * s)
            cur = w.current_swatch_color()
            box = QRectF(cen.x() - r, cen.y() - r, 2 * r, 2 * r)
            p.setPen(QPen(QColor(40, 40, 40), 0))
            p.setBrush(QBrush(col))
            p.drawPie(box, 0, 180 * 16)
            p.setBrush(QBrush(cur if cur else QColor(255, 255, 255)))
            p.drawPie(box, 180 * 16, 180 * 16)


class CompareView(QGraphicsView):
    """Independent picture (e.g. the character art while tracing the model photo); can be picked from."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.SmoothTransformation)
        self.scene().addItem(self.item)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(QColor(70, 70, 76))
        self.setMouseTracking(True)
        self.image = QImage()
        self.path = None
        self.flipped = False

    def show_image(self, path):
        self.path = path
        self.image = QImage(path) if path else QImage()
        self.item.setPixmap(QPixmap.fromImage(self.image) if not self.image.isNull() else QPixmap())
        self.scene().setSceneRect(QRectF(self.item.pixmap().rect()))
        self.flipped = False
        self.item.setTransform(QTransform())
        self.fit()

    def flip(self):
        h = self.horizontalScrollBar()
        frac = (h.value() - h.minimum()) / max(1, h.maximum() - h.minimum())
        self.flipped = not self.flipped
        w = self.item.pixmap().width()
        self.item.setTransform(QTransform(-1, 0, 0, 1, w, 0) if self.flipped else QTransform())
        h.setValue(round(h.maximum() - frac * (h.maximum() - h.minimum())))   # keep showing the mirrored part

    def fit(self):
        self.zoomed = False
        if not self.item.pixmap().isNull():
            self.fitInView(self.item.sceneBoundingRect(), Qt.KeepAspectRatio)   # whole picture (item shape = opaque pixels only)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not getattr(self, "zoomed", False):
            self.fit()                       # follow dock size changes until the user zooms in

    def wheelEvent(self, e):
        f = 1.2 ** (e.angleDelta().y() / 120.0) if e.angleDelta().y() else 1.0
        self.zoomed = True
        self.scale(f, f)

    # files dragged from Explorer are handled by the main window (images -> references, designs -> open)
    def dragEnterEvent(self, e):
        self.win.dragEnterEvent(e)

    def dragMoveEvent(self, e):
        self.win.dragMoveEvent(e)

    def dropEvent(self, e):
        self.win.dropEvent(e)

    def picking(self, mods):
        return self.win.tool == "pick" or bool(mods & Qt.AltModifier)

    def mouseMoveEvent(self, e):
        self.viewport().setCursor(icons.cursor("pick") if self.picking(e.modifiers()) else QCursor(Qt.OpenHandCursor))
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.picking(e.modifiers()) and not self.image.isNull():
            p = self.item.mapFromScene(self.mapToScene(e.position().toPoint()))
            col = image_color(self.image, p.x(), p.y(), self.win.sample_r)
            if col is not None:
                self.win.load_swatch(col.name())
                self.win.st_tip.setText(T("从对照窗吸到 %s（原图颜色）") % col.name())
            return
        super().mousePressEvent(e)


# ======================================================================= swatches
class Swatches(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setFixedSize(64, 64)
        self.setToolTip(T("填色/描边：单击切换当前（前面的是当前），双击选颜色。X 交换，D 默认，/ 设为无。"))

    def fill_rect(self):
        return QRectF(4, 4, 36, 36)

    def stroke_rect(self):
        return QRectF(22, 22, 36, 36)

    @staticmethod
    def paint_fill(p, r, f):
        if f is None or f.get("type") == "none":
            p.fillRect(r, QColor(255, 255, 255))
            p.setPen(QPen(QColor(220, 0, 0), 2))
            p.drawLine(r.bottomLeft(), r.topRight())
        elif f.get("type") == "solid":
            p.fillRect(r, QColor(f["color"]))
        else:
            g = QRadialGradient(r.center(), r.width() / 2) if f["type"] == "radial" else QLinearGradient(r.topLeft(), r.topRight())
            for pos, c in f["stops"]:
                g.setColorAt(pos / 100.0, QColor(c))
            p.fillRect(r, QBrush(g))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        st = self.win.style
        order = ["stroke", "fill"] if self.win.active_swatch == "fill" else ["fill", "stroke"]
        for which in order:
            if which == "fill":
                r = self.fill_rect()
                self.paint_fill(p, r, st["fill"])
                p.setPen(QPen(QColor(30, 30, 30), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
            else:
                r = self.stroke_rect()
                stroke = st["stroke"]
                p.fillRect(r, QColor(stroke["color"]) if stroke else QColor(255, 255, 255))
                if not stroke:
                    p.setPen(QPen(QColor(220, 0, 0), 2))
                    p.drawLine(r.bottomLeft(), r.topRight())
                inner = r.adjusted(9, 9, -9, -9)
                p.fillRect(inner, QColor(88, 88, 96))
                p.setPen(QPen(QColor(30, 30, 30), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
                p.drawRect(inner)

    def which_at(self, pos):
        pt = QPointF(pos)
        front = self.win.active_swatch
        rects = {"fill": self.fill_rect(), "stroke": self.stroke_rect()}
        if rects[front].contains(pt):
            return front
        for k, r in rects.items():
            if r.contains(pt):
                return k
        return None

    def mousePressEvent(self, e):
        w = self.which_at(e.position())
        if w:
            self.win.active_swatch = w
            self.update()

    def mouseDoubleClickEvent(self, e):
        w = self.which_at(e.position())
        if w:
            self.win.active_swatch = w
            self.win.choose_color(w, swatch_only=True)


class FitWidthScroll(QScrollArea):
    """Vertical-only scroll area that is never narrower than its content, so rows are not cut off at the right
    (English / Japanese labels are wider than Chinese ones)."""

    def minimumSizeHint(self):
        h = super().minimumSizeHint()
        w = self.widget()
        if w is None:
            return h
        return QSize(w.minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width() + 2, h.height())

    def eventFilter(self, o, e):
        if o is self.widget() and e.type() == QEvent.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(o, e)


class WrapLabel(QLabel):
    """Hint text that wraps onto extra lines at the width it actually has (a plain word-wrapped QLabel
    would ask for the height of its narrowest layout)."""

    def __init__(self, text="", width=800, lines=0):
        super().__init__(text)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._w = width
        self._lines = lines                      # >0: fixed height (status bar must not resize the canvas mid-drag)

    def _h(self):
        if self._lines:
            return self._lines * self.fontMetrics().lineSpacing() + 4
        return max(self.fontMetrics().height(), super().heightForWidth(self._w))

    def _sync_tip(self):
        if self._lines:                          # text that does not fit is still readable on hover
            self.setToolTip(self.text() if super().heightForWidth(self._w) > self._h() else "")

    def hasHeightForWidth(self):
        return False                             # layouts must use sizeHint() (the height at the real width)

    def heightForWidth(self, w):
        return -1

    def sizeHint(self):
        return QSize(0, self._h())

    def minimumSizeHint(self):
        return QSize(0, self._h())

    def setText(self, text):
        super().setText(text)
        self._sync_tip()
        self.updateGeometry()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != self._w:
            self._w = e.size().width()
            self._sync_tip()
            self.updateGeometry()


# ======================================================================= dialogs
class NewDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(T("新建"))
        f = QFormLayout(self)
        self.blank = QRadioButton(T("空白画板（导入参考图后用钢笔、椭圆自己画）"))
        self.tpl = QRadioButton(T("示例：Lagoon 眼睛（4 个图层，可改，主要用来试功能）"))
        self.blank.setChecked(True)
        f.addRow(self.blank)
        f.addRow(self.tpl)
        self.w = QDoubleSpinBox()
        self.w.setRange(1, 500)
        self.w.setDecimals(2)
        self.w.setValue(12)
        self.w.setSuffix(" mm")
        self.h = QDoubleSpinBox()
        self.h.setRange(1, 500)
        self.h.setDecimals(2)
        self.h.setValue(7)
        self.h.setSuffix(" mm")
        f.addRow(T("画板宽度"), self.w)
        f.addRow(T("画板高度"), self.h)
        self.tpl.toggled.connect(lambda on: (self.w.setEnabled(not on), self.h.setEnabled(not on)))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class HelpDialog(QDialog):
    """F1 help: scrolls instead of growing past the screen (English / Japanese text is much longer than Chinese)."""

    def __init__(self, parent, title, text):
        super().__init__(parent)
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setContentsMargins(4, 4, 4, 4)
        sc = QScrollArea()
        sc.setWidget(lab)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(sc)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        w = 640
        need = lab.heightForWidth(w) + bb.sizeHint().height() + 40
        scr = (parent.screen() if parent is not None else QApplication.primaryScreen()).availableGeometry()
        self.resize(w + sc.verticalScrollBar().sizeHint().width() + 30, min(need, int(scr.height() * 0.85)))


class ProfileBox(QWidget):
    """CMYK ICC profile chooser: installed profiles (Japan Color first) + 其他… to pick a file. RGB entry optional."""

    def __init__(self, parent, current, allow_rgb=False):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox()
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(24)
        if allow_rgb:
            self.combo.addItem(T("RGB（印厂自己转色）"), "")
        for desc, path in prepress.cmyk_profiles():
            self.combo.addItem("CMYK · " + desc, path)
        if current and self.combo.findData(current) < 0 and os.path.exists(current):
            try:
                self.combo.addItem("CMYK · " + prepress.load_profile(current).description(), current)
            except ValueError:
                pass
        i = self.combo.findData(current if current is not None else "")
        self.combo.setCurrentIndex(max(0, i))
        self.browse = QPushButton(T("其他…"))
        self.browse.setToolTip(T("选印厂给的 .icc / .icm 色彩配置文件"))
        self.browse.clicked.connect(self.pick)
        lay.addWidget(self.combo, 1)
        lay.addWidget(self.browse)

    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, T("选择 CMYK 色彩配置文件"), "", T("ICC 色彩配置 (*.icc *.icm)"))
        if not p:
            return
        try:
            desc = prepress.load_profile(p).description()
        except ValueError as e:
            QMessageBox.warning(self, APP, str(e))
            return
        i = self.combo.findData(p)
        if i < 0:
            self.combo.addItem("CMYK · " + desc, p)
            i = self.combo.count() - 1
        self.combo.setCurrentIndex(i)

    def path(self):
        return self.combo.currentData() or ""


def gamut_html(doc, profile_path):
    """Rich text: colours that visibly change in CMYK, screen swatch -> print swatch."""
    if not profile_path:
        return ""
    try:
        cs = prepress.load_profile(profile_path)
    except ValueError as e:
        return str(e)
    bad = prepress.gamut_check(doc, cs)
    if not bad:
        return T("所有颜色都在这个印刷色域里，转 CMYK 后基本不变。")
    rows = []
    for hx, back, de, cm, names in bad[:8]:
        rows.append('<font color="%s">&#9608;&#9608;</font>&#8594;<font color="%s">&#9608;&#9608;</font> %s · ΔE %.0f · '
                    'C%d M%d Y%d K%d · %s' % (hx, back, hx, de, cm[0], cm[1], cm[2], cm[3], T("、").join(sorted(set(names))[:3])))
    more = (T("（还有 %d 个）") % (len(bad) - 8)) if len(bad) > 8 else ""
    return T("这些颜色转 CMYK 后会变（左 = 屏幕，右 = 印出来大致的样子，ΔE 越大变得越多）：") + "<br>" + "<br>".join(rows) + more


class ExportDialog(QDialog):
    def __init__(self, parent, kind, doc, last):
        super().__init__(parent)
        self.setWindowTitle(T("导出 CMYK PDF") if kind == "cmyk" else T("导出 ") + kind.upper())
        f = QFormLayout(self)
        f.addRow(QLabel(T("成品尺寸：%.2f × %.2f mm（在 文件 → 文档设置 里改）") % (doc["width"], doc["height"])))
        self.dpi = QSpinBox()
        self.dpi.setRange(72, 4800)
        self.dpi.setValue(last.get("dpi", 1200))
        self.bleed = QDoubleSpinBox()
        self.bleed.setRange(0, 10)
        self.bleed.setDecimals(2)
        self.bleed.setSuffix(" mm")
        self.bleed.setValue(last.get("bleed", 0.0))
        self.mirror = QCheckBox(T("镜像（反贴 / 背印）"))
        self.mirror.setChecked(last.get("mirror", False))
        self.under = QCheckBox(T("另外输出白底层（文件名加 _白底）"))
        self.under.setChecked(last.get("under", False))
        self.choke = QDoubleSpinBox()
        self.choke.setRange(0, 0.3)
        self.choke.setDecimals(2)
        self.choke.setSingleStep(0.01)
        self.choke.setSuffix(" mm")
        self.choke.setValue(last.get("choke", 0.03))
        self.choke.setToolTip(T("白墨比彩色往里缩一点，套印有偏差时边上不露白（印厂常用 0.03–0.05 mm）"))
        self.skip_tr = QCheckBox(T("不透明度低于 50% 的形状下面不铺白墨"))
        self.skip_tr.setChecked(last.get("skip_translucent", True))
        self.under.toggled.connect(self.choke.setEnabled)
        self.under.toggled.connect(self.skip_tr.setEnabled)
        self.choke.setEnabled(self.under.isChecked())
        self.skip_tr.setEnabled(self.under.isChecked())
        if kind == "png":
            f.addRow(T("分辨率 DPI"), self.dpi)
        self.profile = None
        if kind == "cmyk":
            self.profile = ProfileBox(self, last.get("profile") or "")
            self.gamut = WrapLabel("")
            self.gamut.setTextFormat(Qt.RichText)
            f.addRow(T("印刷色彩配置"), self.profile)
            f.addRow(self.gamut)
            self.profile.combo.currentIndexChanged.connect(lambda *_: self.gamut.setText(gamut_html(doc, self.profile.path())))
            self.gamut.setText(gamut_html(doc, self.profile.path()) if self.profile.path() else
                               T("这台电脑上没找到 CMYK 色彩配置文件，请点“其他…”选印厂给的 .icc 文件。"))
        if kind in ("png", "pdf", "cmyk"):
            f.addRow(T("出血"), self.bleed)
        f.addRow(self.mirror)
        if kind in ("png", "pdf", "cmyk"):
            f.addRow(self.under)
            f.addRow(T("白墨内缩"), self.choke)
            f.addRow(self.skip_tr)
            if kind in ("pdf", "cmyk"):
                f.addRow(WrapLabel(T("白底 PDF 用 White 专色（印厂 RIP 直接认作白墨版）")))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        o = {"dpi": self.dpi.value(), "bleed": self.bleed.value(), "mirror": self.mirror.isChecked(),
             "under": self.under.isChecked(), "choke": self.choke.value(), "skip_translucent": self.skip_tr.isChecked()}
        if self.profile is not None:
            o["profile"] = self.profile.path()
        return o

    def accept(self):
        if self.profile is not None and not self.profile.path():
            QMessageBox.warning(self, APP, T("请先选一个 CMYK 色彩配置文件（问印厂要，或用 Japan Color 2001 Coated）。"))
            return
        super().accept()


class SheetDialog(QDialog):
    """A4 trial sheet: several sizes, both eyes, ruler; colour PDF + White spot PDF."""

    def __init__(self, parent, last):
        super().__init__(parent)
        self.setWindowTitle(T("导出试贴整版 A4"))
        f = QFormLayout(self)
        f.addRow(WrapLabel(T("一张 A4 上排几档大小（每档几对：这只眼 + 另一只眼），带 20 mm 标尺。同时输出彩色 PDF 和"
                             "位置完全一致的 White 专色 PDF。打印时选“实际大小 / 100%”。")))
        self.scales = QLineEdit(last.get("scales", "95, 100, 105"))
        self.pairs = QSpinBox()
        self.pairs.setRange(1, 10)
        self.pairs.setValue(last.get("pairs", 3))
        self.mirror = QCheckBox(T("另一只眼用水平镜像"))
        self.mirror.setChecked(last.get("other_mirrored", True))
        self.choke = QDoubleSpinBox()
        self.choke.setRange(0, 0.3)
        self.choke.setDecimals(2)
        self.choke.setSingleStep(0.01)
        self.choke.setSuffix(" mm")
        self.choke.setValue(last.get("choke", 0.03))
        self.skip_tr = QCheckBox(T("不透明度低于 50% 的形状下面不铺白墨"))
        self.skip_tr.setChecked(last.get("skip_translucent", True))
        self.profile = ProfileBox(self, last.get("cmyk_profile", ""), allow_rgb=True)
        f.addRow(T("大小档（%，逗号隔开）"), self.scales)
        f.addRow(T("每档几对"), self.pairs)
        f.addRow(T("彩色版"), self.profile)
        f.addRow(self.mirror)
        f.addRow(T("白墨内缩"), self.choke)
        f.addRow(self.skip_tr)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def values(self):
        sc = []
        for t in self.scales.text().replace("，", ",").replace("%", "").split(","):
            try:
                v = float(t)
            except ValueError:
                continue
            if 10 <= v <= 400:
                sc.append(v)
        return {"scales": ", ".join("%g" % v for v in sc) or "100", "scale_list": sc or [100.0], "pairs": self.pairs.value(),
                "other_mirrored": self.mirror.isChecked(), "choke": self.choke.value(),
                "skip_translucent": self.skip_tr.isChecked(), "cmyk_profile": self.profile.path()}


class PreflightDialog(QDialog):
    """Prepress check: list of findings and the artwork with the problem areas marked."""

    def __init__(self, parent, doc, choke_mm, skip_tr):
        super().__init__(parent)
        self.setWindowTitle(T("印前检查"))
        items, marks = prepress.preflight(doc, choke_mm, skip_tr)
        self.items = items
        lay = QVBoxLayout(self)
        icon = {"error": "⛔", "warn": "⚠", "info": "ℹ", "ok": "✔"}
        txt = "\n".join("%s %s" % (icon.get(k, ""), t) for k, t in items)
        lab = WrapLabel(txt)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(lab)
        lay.addWidget(WrapLabel(T("标准：彩色线条 ≥ 0.10 mm，白墨 ≥ 0.15 mm，独立小块 ≥ 0.02 mm²。"
                                  "红 = 彩色太细，蓝 = 白墨太细，黄 = 细缝，橙圈 = 小碎块。")))
        if marks:
            img = prepress.preview_image(doc, marks, 60.0)
            pic = QLabel()
            pic.setPixmap(QPixmap.fromImage(img))
            sc = QScrollArea()
            sc.setWidget(pic)
            sc.setMinimumSize(min(img.width() + 20, 900), min(img.height() + 20, 560))
            lay.addWidget(sc)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)


# ======================================================================= main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1600, 950)
        self.doc = core.new_doc()
        self.path = None
        self.dirty = False
        self.setc = None             # eye/brow set controller while a set is open (set_ui.SetController)
        self.sel = []
        self.sel_ref = None
        self._edit_id = None
        self.node_sel = set()
        self.pen_id = None
        self.pen_path = 0
        self.cur_layer = 0
        self.tool = "select"
        self.temp_prev = None
        self.style = {"fill": {"type": "none"}, "stroke": {"color": "#000000", "width": 0.03, "cap": "round", "join": "round"}}
        self.active_swatch = "fill"
        self.white_board = True
        self.outline_mode = False
        self.art_opacity = 1.0
        self.pick_from_ref = True
        self.scale_strokes = False
        self.pick_preview = None
        self.preview_rect = None
        self.undo_stack, self.redo_stack = [], []
        self._snap = None
        self._depth = 0
        self._live = False
        self._loaded = {}
        self.clipboard = []
        self.prefs = prefs.Prefs()
        self.export_opts = self.prefs.get_json("export_opts", {}) or {}
        self.sample_r = int(self.prefs.get("sample_r", 1))
        self._ref_items = []
        self._img_cache = {}
        self._building = False

        self.scene = QGraphicsScene(self)
        self.view = Canvas(self)
        self.view.setScene(self.scene)
        self.setCentralWidget(self.view)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_AlwaysShowToolTips, True)    # tool names show even when the window is not active
        self.art = ArtItem(self)
        self.scene.addItem(self.art)
        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.setInterval(1500)       # arrow clicks ~1/s on a spin box still make one undo step
        self.live_timer.timeout.connect(self.live_end)

        self._build_menus()
        self._build_toolbox()
        self._build_docks()
        self.st_tip = WrapLabel(lines=1 if i18n.lang() == "zh" else 2)                # long tool hints (English / Japanese) wrap instead of being cut off
        self.st_pos = QLabel("")
        self.statusBar().addWidget(self.st_tip, 1)
        self.statusBar().addPermanentWidget(self.st_pos)
        QApplication.instance().installEventFilter(self)
        # remembered options
        self.pick_from_ref = self.prefs.get_bool("pick_from_ref", True)
        self.act_pick_ref.setChecked(self.pick_from_ref)
        self.scale_strokes = self.prefs.get_bool("scale_strokes", False)
        self.act_scale_strokes.setChecked(self.scale_strokes)
        for r, a in self.sample_actions.items():
            a.setChecked(r == self.sample_r)
        geo, state = self.prefs.get("geometry"), self.prefs.get("window_state")
        if geo is not None:
            self.restoreGeometry(geo)
        if state is not None:
            self.restoreState(state)
        # crash-recovery autosave
        self.autosave = prefs.Autosave()
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(prefs.autosave_interval_ms())
        self.autosave_timer.timeout.connect(self.autosave_tick)
        self.autosave_timer.start()
        self.set_tool("select")
        self.refresh_all()
        QTimer.singleShot(0, self.fit_view)

    # ------------------------------------------------------------ autosave / recovery / recent files
    def autosave_tick(self):
        if self.setc is not None:
            self.setc.autosave_tick()
            return
        if not self.dirty or self.pen_id is not None or self._depth:
            return
        try:
            if self.autosave.write(core, self.doc, self.snapshot(), self.path):
                self.st_pos.setToolTip(T("自动保存于 %s") % __import__("time").strftime("%H:%M:%S"))
        except Exception:
            pass                                   # never interrupt the user over an autosave problem

    def offer_recovery(self):
        """At start-up: an autosave left by an instance that did not exit normally can be restored."""
        if set_ui.offer_recovery(self):
            return True
        orphans = self.autosave.orphans()
        if not orphans:
            return False
        m = orphans[0]
        src = m.get("path") or T("未保存的新文件")
        r = QMessageBox.question(self, APP, T("上次眼贴设计器没有正常退出。\n找到自动保存的设计（%s，%s）。\n要恢复吗？") % (src, m.get("time", "")),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        restored = False
        if r == QMessageBox.Yes:
            try:
                d = core.load(m["svg"])
                self.doc = d
                self.reset_after_open(m.get("path"))
                self.dirty = True
                self.update_title()
                self.st_tip.setText(T("已恢复自动保存的设计（%s）；记得保存") % m.get("time", ""))
                restored = True
            except Exception as e:
                QMessageBox.warning(self, APP, T("恢复失败：%s") % e)
        for o in orphans:
            prefs.Autosave.discard(o)
        return restored

    def fill_recent_menu(self):
        self.recent_menu.clear()
        lst = self.prefs.recent()
        if not lst:
            a = self.recent_menu.addAction(T("（没有）"))
            a.setEnabled(False)
            return
        for i, p in enumerate(lst):
            a = self.recent_menu.addAction("&%d  %s" % (i + 1, p))
            a.triggered.connect(lambda checked=False, q=p: self.open_recent(q))
        self.recent_menu.addSeparator()
        self.recent_menu.addAction(T("清空列表"), lambda: (self.prefs.set_json("recent", []),))

    def open_recent(self, p):
        if not os.path.exists(p):
            self.prefs.remove_recent(p)
            QMessageBox.information(self, APP, T("文件已经不在了，已从最近列表里去掉：\n") + p)
            return
        if self.maybe_save():
            self.open_path(p)

    def set_sample_size(self, r):
        self.sample_r = r
        self.prefs.set("sample_r", r)
        self.st_tip.setText(T("吸管取样：%s") % {0: T("单个像素"), 1: T("3×3 平均"), 2: T("5×5 平均")}[r])

    def set_opacity_key(self, d):
        """Photoshop habit: 1..9 = 10..90 %, 0 = 100 % for the selected reference or shapes."""
        v = 100 if d == 0 else d * 10
        if self.ref_ok(self.sel_ref) and not self.sel:
            r = self.doc["references"][self.sel_ref]
            self.change(lambda: r.__setitem__("opacity", v / 100.0))
            self.st_tip.setText(T("参考图不透明度 %d%%") % v)
            return True
        shapes = self.targets()
        if shapes:
            def do():
                for s in shapes:
                    s["opacity"] = float(v)
            self.change(do)
            self.st_tip.setText(T("形状不透明度 %d%%") % v)
            return True
        return False

    # ------------------------------------------------------------ build UI
    def _act(self, menu, text, fn, sc=None, checkable=False, checked=False):
        a = QAction(text, self)
        if sc:
            a.setShortcut(QKeySequence(sc))
        if checkable:
            a.setCheckable(True)
            a.setChecked(checked)
        a.triggered.connect(fn)
        if menu is not None:
            menu.addAction(a)
        self.addAction(a)
        return a

    def _build_menus(self):
        m = self.menuBar()
        f = m.addMenu(T("文件(&F)"))
        self._act(f, T("新建…"), self.new_doc, "Ctrl+N")
        self._act(f, T("打开…"), self.open_doc, "Ctrl+O")
        self.recent_menu = f.addMenu(T("最近打开"))
        self.recent_menu.aboutToShow.connect(self.fill_recent_menu)
        self._act(f, T("保存"), self.save_doc, "Ctrl+S")
        self._act(f, T("另存为…（SVG / PNG / PDF）"), lambda: self.save_doc(True), "Ctrl+Shift+S")
        f.addSeparator()
        self._act(f, T("导入参考图…（可多选：立绘、模型照片）"), self.import_reference, "Ctrl+I")
        sm = f.addMenu(T("眉眼套件"))
        self._act(sm, T("新建眉眼套件"), lambda: set_ui.new_set(self))
        self._act(sm, T("导入已展开的四片…"), lambda: set_ui.import_flat(self))
        self._act(sm, T("打开套件…"), self.open_set_dialog)
        self._act(sm, T("把当前单稿复制为套件中的一件…"), lambda: set_ui.copy_doc_into_set(self))
        sm.addSeparator()
        self._act(sm, T("套件印前检查…"), lambda: self.setc and set_ui.SetPreflightDialog(self.setc).exec())
        self._act(sm, T("导出整套试印（彩色 + White 专色）…"), lambda: self.setc and set_ui.export_dialog(self.setc))
        sm.addSeparator()
        self._act(sm, T("关闭套件"), lambda: set_ui.close_set(self))
        self.set_menu = sm
        ex = f.addMenu(T("导出"))
        self._act(ex, T("导出为 PNG 图片…"), lambda: self.export("png"), "Ctrl+Shift+E")
        self._act(ex, T("导出为 PDF（矢量，真实尺寸）…"), lambda: self.export("pdf"))
        self._act(ex, T("导出为 CMYK PDF（印刷四色，按 ICC 色彩配置转换）…"), lambda: self.export("cmyk"))
        self._act(ex, T("导出为 SVG（纯净矢量）…"), lambda: self.export("svg"))
        self._act(ex, T("导出为 Illustrator .ai（需本机装 Illustrator）…"), lambda: self.export("ai"))
        self._act(ex, T("导出 Illustrator 脚本 .jsx…"), lambda: self.export("jsx"))
        ex.addSeparator()
        self._act(ex, T("导出试贴整版 A4（彩色 + White 专色 PDF）…"), self.export_sheet)
        self._act(f, T("印前检查…（细线、碎块、白墨）"), self.show_preflight, "Ctrl+Shift+K")
        f.addSeparator()
        self._act(f, T("文档设置（画板尺寸）…"), self.doc_settings)
        f.addSeparator()
        self._act(f, T("退出"), self.close, "Ctrl+Q")
        e = m.addMenu(T("编辑(&E)"))
        self._act(e, T("撤销"), self.undo, "Ctrl+Z")
        self._act(e, T("重做"), self.redo, "Ctrl+Y")
        e.addSeparator()
        self._act(e, T("剪切"), self.cut, "Ctrl+X")
        self._act(e, T("复制"), self.copy, "Ctrl+C")
        self._act(e, T("粘贴"), lambda: self.paste(False), "Ctrl+V")
        self._act(e, T("原位粘贴"), lambda: self.paste(True), "Ctrl+Shift+V")
        self._act(e, T("删除"), self.delete, "Delete")
        e.addSeparator()
        self._act(e, T("全选"), self.select_all, "Ctrl+A")
        self._act(e, T("取消选择"), self.deselect, "Ctrl+Shift+A")
        e.addSeparator()
        self.act_pick_ref = self._act(e, T("吸管取参考图原色（关掉则取屏幕上看到的颜色）"), self.toggle_pick_source,
                                      checkable=True, checked=True)
        sm = e.addMenu(T("吸管取样大小"))
        grp = QActionGroup(self)
        self.sample_actions = {}
        for r, text in ((0, T("单个像素")), (1, T("3×3 平均（默认）")), (2, T("5×5 平均（照片有噪点时）"))):
            a = QAction(text, self)
            a.setCheckable(True)
            a.triggered.connect(lambda checked=False, k=r: self.set_sample_size(k))
            grp.addAction(a)
            sm.addAction(a)
            self.sample_actions[r] = a
        o = m.addMenu(T("对象(&O)"))
        self._act(o, T("水平翻转"), lambda: self.flip(True))
        self._act(o, T("垂直翻转"), lambda: self.flip(False))
        self.act_scale_strokes = self._act(o, T("缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）"), self.toggle_scale_strokes,
                                           checkable=True, checked=False)
        o.addSeparator()
        self._act(o, T("置于顶层"), lambda: self.arrange("top"), "Ctrl+Shift+]")
        self._act(o, T("前移一层"), lambda: self.arrange("up"), "Ctrl+]")
        self._act(o, T("后移一层"), lambda: self.arrange("down"), "Ctrl+[")
        self._act(o, T("置于底层"), lambda: self.arrange("bottom"), "Ctrl+Shift+[")
        self.move_menu = o.addMenu(T("移到图层"))
        self.move_menu.aboutToShow.connect(lambda: self.fill_move_menu(self.move_menu))
        v = m.addMenu(T("视图(&V)"))
        self._act(v, T("适合窗口"), self.fit_view, "Ctrl+0")
        self._act(v, T("实际大小"), self.actual_size, "Ctrl+1")
        self._act(v, T("放大"), lambda: self.view.zoom_by(1.25), "Ctrl+=")
        self._act(v, T("缩小"), lambda: self.view.zoom_by(0.8), "Ctrl+-")
        v.addSeparator()
        self.act_outline = self._act(v, T("轮廓模式（只看线条，描摹不挡参考图）"), self.toggle_outline, "Ctrl+Shift+Y", True, False)
        self.act_half = self._act(v, T("图稿半透明（描摹用，不影响导出）"), self.toggle_half, None, True, False)
        self._act(v, T("画板白底"), self.toggle_board, None, True, True)
        v.addSeparator()
        lm = v.addMenu(T("界面语言") + ("" if i18n.lang() == "en" else " (Language)"))
        lg = QActionGroup(self)
        self.lang_actions = {}
        for code, label in i18n.LANGS:
            a = lm.addAction(label)
            a.setCheckable(True)
            a.setChecked(code == i18n.lang())
            a.triggered.connect(lambda checked=False, c=code: self.switch_language(c))
            lg.addAction(a)
            self.lang_actions[code] = a
        h = m.addMenu(T("帮助(&H)"))
        self._act(h, T("工具和快捷键"), self.show_help, "F1")
        for key, name, sc, tip in TOOLS:
            self._act(None, name, lambda checked=False, k=key: self.set_tool(k), sc)
        self._act(None, T("交换填色描边"), self.swap_swatch, "X")
        self._act(None, T("默认颜色"), self.default_swatch, "D")
        self._act(None, T("设为无"), self.none_swatch, "/")

    def _build_toolbox(self):
        tb = QToolBar(T("工具"))
        tb.setObjectName("tools")
        tb.setOrientation(Qt.Vertical)
        tb.setMovable(False)
        tb.setIconSize(QSize(26, 26))
        self.addToolBar(Qt.LeftToolBarArea, tb)
        grp = QActionGroup(self)
        self.tool_actions = {}
        for key, name, sc, tip in TOOLS:
            a = QAction(icons.icon(key), "%s (%s)" % (name, sc), self)
            a.setCheckable(True)
            a.setToolTip(T("%s工具（%s）") % (name, sc))
            a.setStatusTip(tip)
            a.triggered.connect(lambda checked=False, k=key: self.set_tool(k))
            grp.addAction(a)
            tb.addAction(a)
            self.tool_actions[key] = a
        tb.addSeparator()
        self.swatches = Swatches(self)
        tb.addWidget(self.swatches)
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(1)
        for key, text, fn, tip in (("⇄", "⇄", self.swap_swatch, T("交换填色和描边（X）")),
                                    ("默", i18n.pick("默", "D", "D"), self.default_swatch, T("默认：白填色、黑描边（D）")),
                                    ("无", i18n.pick("无", "/", "/"), self.none_swatch, T("当前色块设为无（/）"))):
            b = QToolButton()
            b.setText(text)
            b.setProperty("swkey", key)          # language-independent id for the test hook
            b.setToolTip(tip)
            b.setFixedSize(21, 21)
            b.clicked.connect(fn)
            hl.addWidget(b)
        tb.addWidget(row)

    def _build_docks(self):
        d1 = QDockWidget(T("图层"), self)
        d1.setObjectName("layers")
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("名称"), T("类型"), T("不透明"), T("显"), T("锁")])
        hd = self.tree.header()
        hd.setStretchLastSection(False)
        hd.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2):
            hd.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        for i in (3, 4):
            hd.setSectionResizeMode(i, QHeaderView.Fixed)
            hd.resizeSection(i, max(26, hd.fontMetrics().horizontalAdvance(self.tree.headerItem().text(i)) + 12))
        self.tree.setIndentation(14)
        hi = self.tree.headerItem()
        hi.setToolTip(1, T("图形都是矢量（路径、开放路径、椭圆），导出 PDF / SVG / AI 时保持矢量"))
        hi.setToolTip(3, T("显示"))
        hi.setToolTip(4, T("锁定"))
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.itemSelectionChanged.connect(self.tree_selection)
        self.tree.itemChanged.connect(self.tree_changed)
        lay.addWidget(self.tree)
        row = QHBoxLayout()
        for text, fn, tip in ((T("新建图层"), self.add_layer, T("在当前图层上面新建图层")), (T("删除"), self.delete_tree_item, T("删除选中的形状或图层")),
                              (T("上移"), lambda: self.arrange("up"), T("选中形状上移一层；选中图层时整层上移")),
                              (T("下移"), lambda: self.arrange("down"), T("选中形状下移一层；选中图层时整层下移"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        hint = WrapLabel(T("右键形状可“移到图层”。双击名称可改名。"), 330)
        lay.addWidget(hint)
        d1.setWidget(w)
        self.addDockWidget(Qt.LeftDockWidgetArea, d1)

        d2 = QDockWidget(T("属性"), self)
        d2.setObjectName("props")
        pw = QWidget()
        pl = QVBoxLayout(pw)
        pl.setContentsMargins(4, 4, 4, 4)
        self.p_title = QLabel()
        self.p_title.setWordWrap(True)
        self.p_title.setStyleSheet("font-weight:bold")
        pl.addWidget(self.p_title)
        self.p_info = QLabel()
        self.p_info.setWordWrap(True)
        pl.addWidget(self.p_info)
        for lab in (self.p_title, self.p_info):
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.stack = QStackedWidget()
        pl.addWidget(self.stack)
        pl.addStretch(1)
        self.props_scroll = FitWidthScroll()          # small screens: scroll instead of cutting rows off
        self.props_scroll.setWidget(pw)
        self.props_scroll.setWidgetResizable(True)
        self.props_scroll.setFrameShape(QFrame.NoFrame)
        self.props_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        d2.setWidget(self.props_scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, d2)
        self.stack.addWidget(self._build_shape_page())
        self.stack.addWidget(self._build_layer_page())
        self.stack.addWidget(self._build_ref_page())

        d3 = QDockWidget(T("参考图"), self)
        d3.setObjectName("refs")
        rw = QWidget()
        rl = QVBoxLayout(rw)
        rl.setContentsMargins(4, 4, 4, 4)
        self.ref_list = QListWidget()
        self.ref_list.itemSelectionChanged.connect(self.ref_list_selected)
        self.ref_list.itemChanged.connect(self.ref_list_changed)
        rl.addWidget(self.ref_list)
        row = QHBoxLayout()
        for text, fn in ((T("导入…"), self.import_reference), (T("删除"), self.delete_reference), (T("适配画板"), self.fit_reference)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        rl.addLayout(row)
        lab = QLabel(T("勾选=显示。点列表里的参考图（或在画布上 Ctrl+点击）选中它，再用选择工具的外框移动、缩放、旋转；方向键微移。"))
        lab.setWordWrap(True)
        rl.addWidget(lab)
        d3.setWidget(rw)
        self.addDockWidget(Qt.LeftDockWidgetArea, d3)

        d4 = QDockWidget(T("对照窗"), self)
        d4.setObjectName("compare")
        cw = QWidget()
        cl = QVBoxLayout(cw)
        cl.setContentsMargins(4, 4, 4, 4)
        crow = QHBoxLayout()
        self.cmp_combo = QComboBox()
        self.cmp_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmp_combo.setMinimumContentsLength(10)
        self.cmp_combo.currentIndexChanged.connect(self.compare_changed)
        crow.addWidget(self.cmp_combo, 1)
        b = QPushButton(T("翻转"))
        b.setToolTip(T("左右翻转对照图（对照另一只眼）"))
        crow.addWidget(b)
        cl.addLayout(crow)
        self.cmp_view = CompareView(self)
        self.cmp_view.setMinimumHeight(120)
        b.clicked.connect(self.cmp_view.flip)
        cl.addWidget(self.cmp_view, 1)
        lab = WrapLabel(T("滚轮缩放、拖动平移；Alt+点击取原图颜色"), 330)
        lab.setToolTip(T("单独显示一张参考图（比如立绘），在画布上描模型照片时随时对照。滚轮缩放、拖动平移；吸管工具或按住 Alt 点这里取原图颜色。"))
        cl.addWidget(lab)
        d4.setWidget(cw)
        self.addDockWidget(Qt.RightDockWidgetArea, d4)
        self.dock_compare = d4
        self._docks = (d1, d2, d3, d4)
        self.size_docks()
        QTimer.singleShot(0, self.size_docks)

    def size_docks(self):
        d1, d2, d3, d4 = self._docks
        self.resizeDocks([d1, d2], [320, 340], Qt.Horizontal)
        self.resizeDocks([d1, d3], [520, 260], Qt.Vertical)
        self.resizeDocks([d2, d4], [560, 300], Qt.Vertical)

    def _color_row(self, which):
        row = QHBoxLayout()
        b = QPushButton()
        b.setFixedSize(46, 22)
        b.clicked.connect(lambda: self.choose_color(which))
        e = QLineEdit()
        e.setMaxLength(7)
        e.setPlaceholderText("#rrggbb")
        e.editingFinished.connect(lambda: self.hex_entered(which))
        row.addWidget(b)
        row.addWidget(e)
        return row, b, e

    def _spin(self, lo, hi, dec, step, suffix, on_change, on_done):
        s = QDoubleSpinBox() if dec else QSpinBox()
        s.setRange(lo, hi)
        if dec:
            s.setDecimals(dec)
        s.setSingleStep(step)
        if suffix:
            s.setSuffix(suffix)
        s.setKeyboardTracking(False)
        if on_change:
            s.valueChanged.connect(on_change)
        if on_done:
            s.editingFinished.connect(on_done)
        return s

    def _build_shape_page(self):
        w = QWidget()
        f = QFormLayout(w)
        self.p_name = QLineEdit()
        self.p_name.editingFinished.connect(self.name_entered)
        f.addRow(T("名称"), self.p_name)
        geo = QGridLayout()
        geo.setHorizontalSpacing(4)
        self.p_geo = []
        for i, lab in enumerate(("X", "Y", T("宽"), T("高"))):
            s = self._spin(-1000, 1000, 3, 0.05, None, None, self.geo_entered)
            s.setToolTip(lab + T("（毫米）"))
            s.setMinimumWidth(60)
            s.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            geo.addWidget(QLabel(lab), i // 2, (i % 2) * 2)
            geo.addWidget(s, i // 2, (i % 2) * 2 + 1)
            self.p_geo.append(s)
        geo.setColumnStretch(1, 1)
        geo.setColumnStretch(3, 1)
        f.addRow(T("位置尺寸 mm"), geo)
        gb = QGroupBox(T("填色"))
        gf = QFormLayout(gb)
        self.p_fill_type = QComboBox()
        self.p_fill_type.addItems([T("无"), T("纯色"), T("线性渐变"), T("径向渐变")])
        self.p_fill_type.currentIndexChanged.connect(self.fill_type_changed)
        gf.addRow(T("类型"), self.p_fill_type)
        row, self.p_fill_btn, self.p_fill_hex = self._color_row("fill")
        gf.addRow(T("颜色"), row)
        self.p_stops = QTableWidget(0, 2)
        self.p_stops.setHorizontalHeaderLabels([T("位置 %"), T("颜色")])
        self.p_stops.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.p_stops.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.p_stops.setSelectionMode(QAbstractItemView.SingleSelection)
        self.p_stops.setMinimumHeight(110)
        self.p_stops.cellChanged.connect(self.stop_edited)
        self.p_stops.cellDoubleClicked.connect(self.stop_dialog)
        gf.addRow(T("色标"), self.p_stops)
        srow = QHBoxLayout()
        for text, fn in ((T("加色标"), self.add_stop), (T("删色标"), self.del_stop), (T("反向"), self.reverse_grad)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            srow.addWidget(b)
        gf.addRow(srow)
        self.p_angle = self._spin(-180, 180, 1, 5, " °", None, self.angle_entered)
        gf.addRow(T("线性角度"), self.p_angle)
        f.addRow(gb)
        sb = QGroupBox(T("描边"))
        sf = QFormLayout(sb)
        self.p_stroke_on = QCheckBox(T("有描边"))
        self.p_stroke_on.toggled.connect(self.stroke_toggled)
        sf.addRow(self.p_stroke_on)
        row, self.p_stroke_btn, self.p_stroke_hex = self._color_row("stroke")
        sf.addRow(T("颜色"), row)
        self.p_stroke_w = self._spin(0.001, 10, 3, 0.01, " mm", self.stroke_width_live, self.live_end)
        sf.addRow(T("粗细"), self.p_stroke_w)
        self.p_cap = QComboBox()
        self.p_cap.addItems([T("平头"), T("圆头"), T("方头")])
        self.p_cap.currentIndexChanged.connect(self.stroke_style_changed)
        sf.addRow(T("端点"), self.p_cap)
        self.p_join = QComboBox()
        self.p_join.addItems([T("尖角"), T("圆角"), T("斜角")])
        self.p_join.currentIndexChanged.connect(self.stroke_style_changed)
        sf.addRow(T("拐角"), self.p_join)
        f.addRow(sb)
        orow = QHBoxLayout()
        self.p_opacity_sl = QSlider(Qt.Horizontal)
        self.p_opacity_sl.setRange(0, 100)
        self.p_opacity = self._spin(0, 100, 0, 1, " %", self.opacity_live, self.live_end)
        self.p_opacity_sl.valueChanged.connect(lambda v: self.p_opacity.setValue(v))
        self.p_opacity_sl.sliderReleased.connect(self.live_end)
        orow.addWidget(self.p_opacity_sl, 1)
        orow.addWidget(self.p_opacity)
        f.addRow(T("不透明度"), orow)
        return w

    def _build_layer_page(self):
        w = QWidget()
        f = QFormLayout(w)
        self.l_name = QLineEdit()
        self.l_name.editingFinished.connect(self.layer_name_entered)
        f.addRow(T("图层名"), self.l_name)
        self.l_opacity = self._spin(0, 100, 0, 1, " %", self.layer_opacity_live, self.live_end)
        f.addRow(T("图层不透明度"), self.l_opacity)
        self.l_clip = QComboBox()
        self.l_clip.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.l_clip.setMinimumContentsLength(12)
        self.l_clip.currentIndexChanged.connect(self.layer_clip_changed)
        f.addRow(T("剪切到"), self.l_clip)
        lab = QLabel(T("剪切：本图层只显示在所选形状里面（比如虹膜只露出眼白范围）。"))
        lab.setWordWrap(True)
        f.addRow(lab)
        return w

    def _build_ref_page(self):
        w = QWidget()
        f = QFormLayout(w)
        self.r_name = QLineEdit()
        self.r_name.editingFinished.connect(self.ref_name_entered)
        f.addRow(T("名称"), self.r_name)
        self.r_opacity = QSlider(Qt.Horizontal)
        self.r_opacity.setRange(0, 100)
        self.r_opacity.valueChanged.connect(self.ref_opacity_live)
        self.r_opacity.sliderReleased.connect(self.live_end)
        f.addRow(T("不透明度"), self.r_opacity)
        self.r_lock = QCheckBox(T("锁定（画布上不能再选中、拖动）"))
        self.r_lock.toggled.connect(self.ref_lock_toggled)
        f.addRow(self.r_lock)
        self.r_path = QLabel()
        self.r_path.setWordWrap(True)
        self.r_path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        f.addRow(T("文件"), self.r_path)
        b = QPushButton(T("在对照窗里显示"))
        b.clicked.connect(self.show_ref_in_compare)
        f.addRow(b)
        return w

    # ------------------------------------------------------------ keyboard routing
    def eventFilter(self, obj, ev):
        # typing in text fields / the stop table must not trigger single-key tool shortcuts (V, A, D, X, /, …)
        if ev.type() == QEvent.ShortcutOverride:
            fw = QApplication.focusWidget()
            if fw is not None and fw is not self.view and not (ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
                editing = isinstance(fw, (QLineEdit, QAbstractSpinBox)) or (
                    isinstance(fw, QAbstractItemView) and (fw.state() == QAbstractItemView.EditingState or fw is self.p_stops))
                if editing and (ev.text().strip() or ev.key() in (Qt.Key_Delete, Qt.Key_Backspace)):
                    ev.accept()
                    return False
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------ undo / state
    def snapshot(self):
        return json.dumps(self.doc, ensure_ascii=False)

    def begin(self):
        if self._depth == 0:
            self._snap = self.snapshot()
        self._depth += 1

    def commit(self):
        if self._depth == 0:
            return
        self._depth -= 1
        if self._depth == 0:
            if self.setc is not None and self.setc.view_readonly and self._snap is not None and self._snap != self.snapshot():
                self.doc = json.loads(self._snap)          # a printed PNG part is not vector art: put it back
                self._snap = None
                self.after_doc_replaced_quiet()
                self.setc.refuse_edit()
                return
            if self._snap is not None and self._snap != self.snapshot():
                self.undo_stack.append(self._snap)
                self.undo_stack = self.undo_stack[-300:]
                self.redo_stack.clear()
                self.mark_dirty()
                if self.setc is not None:
                    self.setc.after_doc_commit()
            self._snap = None

    def discard_edit(self):
        """Throw away the open edit and restore the document as it was at begin()."""
        if self._snap is not None:
            self.doc = json.loads(self._snap)
        self._snap = None
        self._depth = 0

    def change(self, fn):
        self.end_pen()
        self.live_end()
        self.begin()
        fn()
        self.commit()
        self.refresh_all()

    def live_begin(self):
        if not self._live:
            self.end_pen()
            self.begin()
            self._live = True
        self.live_timer.start()

    def live_end(self):
        if self._live:
            self._live = False
            self.live_timer.stop()
            self.commit()
            self.refresh_tree()
            self.refresh_info()
            self.update_title()

    def mark_dirty(self):
        if not self.dirty:
            self.dirty = True
            self.update_title()

    def end_pen(self):
        if self.pen_id is not None:
            self.pen_finish()

    def undo(self):
        if self.pen_id is not None:
            ps = self.pen_shape()
            if ps and len(ps["paths"][self.pen_path]["nodes"]) > 1:
                self.pen_backspace()
                return
            self.pen_cancel()
            return
        self.live_end()
        if self.setc is not None:
            self.setc.undo()
            return
        if self.undo_stack:
            self.redo_stack.append(self.snapshot())
            self.doc = json.loads(self.undo_stack.pop())
            self.after_doc_replaced()

    def redo(self):
        self.end_pen()
        self.live_end()
        if self.setc is not None:
            self.setc.redo()
            return
        if self.redo_stack:
            self.undo_stack.append(self.snapshot())
            self.doc = json.loads(self.redo_stack.pop())
            self.after_doc_replaced()

    def after_doc_replaced_quiet(self):
        self.pen_id = None
        self.set_sel([])
        self.set_edit(None)
        self.refresh_all()

    def after_doc_replaced(self):
        ids = {s["id"] for _, _, s in core.iter_shapes(self.doc)}
        self.sel = [i for i in self.sel if i in ids]
        if self._edit_id not in ids:
            self.set_edit(None)
        self.pen_id = None
        if self.sel_ref is not None and self.sel_ref >= len(self.doc["references"]):
            self.sel_ref = None
        self.cur_layer = max(0, min(self.cur_layer, len(self.doc["layers"]) - 1))
        self.mark_dirty()
        self.refresh_all()

    # ------------------------------------------------------------ selection helpers
    def set_sel(self, ids, ref=None):
        self.sel = list(ids)
        self.sel_ref = ref if not self.sel else None
        if self._edit_id is not None and self._edit_id not in self.sel and self.pen_id is None:
            self.set_edit(None)

    def set_edit(self, sid):
        if sid != self._edit_id:
            self.node_sel = set()
        self._edit_id = sid

    def ref_ok(self, i):
        return i is not None and 0 <= i < len(self.doc["references"]) and i < len(self._ref_items)

    def shape_editable(self, sid):
        li, s = core.find_shape(self.doc, sid)
        return s is not None and self.layer_editable(li) and s.get("visible", True) and not s.get("locked")

    def layer_editable(self, li):
        L = self.doc["layers"][li]
        return L.get("visible", True) and not L.get("locked")

    def prune_selection(self):
        self.sel = [i for i in self.sel if self.shape_editable(i) or i == self.pen_id]
        if self._edit_id is not None and not self.shape_editable(self._edit_id):
            self.set_edit(None)

    # ------------------------------------------------------------ refresh
    def update_title(self):
        if self.setc is not None:
            self.setWindowTitle(self.setc.title())
            return
        n = os.path.basename(self.path) if self.path else T("未命名")
        self.setWindowTitle("%s%s - %s" % (n, " *" if self.dirty else "", APP))

    def refresh_all(self):
        self.update_title()
        r = self.art.sync()
        self.scene.setSceneRect(r)
        self.sync_ref_items()
        self.prune_selection()
        self.refresh_tree()
        self.refresh_refs()
        self.refresh_props()
        self.swatches.update()
        self.redraw()

    def redraw(self):
        self.art.update()
        self.view.viewport().update()

    def ref_image(self, path):
        img = self._img_cache.get(path)
        if img is None:
            img = QImage(path)
            self._img_cache[path] = img
        return img

    def sync_ref_items(self):
        refs = self.doc["references"]
        while len(self._ref_items) < len(refs):
            it = QGraphicsPixmapItem()
            it.setTransformationMode(Qt.SmoothTransformation)
            self.scene.addItem(it)
            it._path = None
            self._ref_items.append(it)
        while len(self._ref_items) > len(refs):
            self.scene.removeItem(self._ref_items.pop())
        for i, (it, r) in enumerate(zip(self._ref_items, refs)):
            if it._path != r["path"]:
                img = self.ref_image(r["path"])
                it.setPixmap(QPixmap.fromImage(img) if not img.isNull() else QPixmap())
                it._path = r["path"]
            it.setTransform(core.qtransform(r["matrix"]))
            it.setOpacity(r.get("opacity", 1.0))
            it.setVisible(r.get("visible", True))
            it.setZValue(1 + i * 0.01)

    def refresh_tree(self):
        self._building = True
        sb = self.tree.verticalScrollBar().value()
        self.tree.clear()
        bold = self.tree.font()
        bold.setBold(True)
        keep = None
        for li in reversed(range(len(self.doc["layers"]))):
            L = self.doc["layers"][li]
            clip = ""
            if L.get("clip") is not None:
                _, cs = core.find_shape(self.doc, L["clip"])
                clip = T("（剪切到 %s）") % (cs["name"] if cs else "?")
            top = QTreeWidgetItem([L["name"] + clip, T("图层·%d") % len(L["shapes"]), "%d%%" % round(L.get("opacity", 100)), "", ""])
            top.setData(0, Qt.UserRole, ("layer", li))
            top.setFlags(top.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            top.setCheckState(3, Qt.Checked if L.get("visible", True) else Qt.Unchecked)
            top.setCheckState(4, Qt.Checked if L.get("locked") else Qt.Unchecked)
            if li == self.cur_layer:
                top.setFont(0, bold)
            self.tree.addTopLevelItem(top)
            for s in reversed(L["shapes"]):
                kind = T("矢量椭圆") if s["type"] == "ellipse" else (T("矢量路径") if all(p["closed"] for p in s["paths"]) else T("矢量线"))
                it = QTreeWidgetItem([s["name"], kind, "%d%%" % round(s.get("opacity", 100)), "", ""])
                it.setData(0, Qt.UserRole, ("shape", s["id"]))
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
                it.setCheckState(3, Qt.Checked if s.get("visible", True) else Qt.Unchecked)
                it.setCheckState(4, Qt.Checked if s.get("locked") else Qt.Unchecked)
                it.setIcon(0, self.fill_icon(s["fill"]))
                it.setToolTip(0, core.shape_info(s))
                top.addChild(it)
                if s["id"] in self.sel:
                    it.setSelected(True)
                    keep = it
            top.setExpanded(True)
        self.tree.verticalScrollBar().setValue(sb)
        if keep is not None:
            self.tree.scrollToItem(keep)
        self._building = False

    def fill_icon(self, f):
        pm = QPixmap(14, 14)
        pm.fill(Qt.white)
        p = QPainter(pm)
        Swatches.paint_fill(p, QRectF(0, 0, 14, 14), f)
        p.end()
        return QIcon(pm)

    def refresh_refs(self):
        self._building = True
        self.ref_list.clear()
        self.cmp_combo.blockSignals(True)
        cur = self.cmp_combo.currentIndex()
        self.cmp_combo.clear()
        self.cmp_combo.addItem(T("（不显示）"))
        for i, r in enumerate(self.doc["references"]):
            it = QListWidgetItem(r["name"] + (T("  [锁定]") if r.get("locked") else ""))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if r.get("visible", True) else Qt.Unchecked)
            self.ref_list.addItem(it)
            if i == self.sel_ref:
                it.setSelected(True)
            self.cmp_combo.addItem(r["name"])
        self.cmp_combo.setCurrentIndex(cur if 0 <= cur < self.cmp_combo.count() else 0)
        self.cmp_combo.blockSignals(False)
        idx = self.cmp_combo.currentIndex()            # keep the compare picture in step with the document
        refs = self.doc["references"]
        want = refs[idx - 1]["path"] if 0 < idx <= len(refs) else None
        if want != self.cmp_view.path:
            self.cmp_view.show_image(want)
        self._building = False

    def current_shape(self):
        if len(self.sel) == 1:
            return core.find_shape(self.doc, self.sel[0])[1]
        return None

    def refresh_info(self):
        """Update only the description line of the properties panel (after live edits)."""
        shapes = self.targets() if self.sel else []
        if len(shapes) == 1 and self.stack.currentIndex() == 0:
            self.p_info.setText(T("%s。%s") % (core.shape_info(shapes[0]), T("矢量对象：导出 PDF / SVG / AI 时保持矢量。")))
        elif self.stack.currentIndex() == 1:
            L = self.doc["layers"][self.cur_layer]
            self.p_info.setText(T("%d 个形状，不透明度 %d%%。新画的形状会放进这个图层。") % (len(L["shapes"]), round(L.get("opacity", 100))))

    def refresh_props(self):
        self._building = True
        info_vec = T("矢量对象：导出 PDF / SVG / AI 时保持矢量。")
        if self.ref_ok(self.sel_ref):
            r = self.doc["references"][self.sel_ref]
            self.stack.setCurrentIndex(2)
            self.p_title.setText(T("参考图：%s") % r["name"])
            img = self.ref_image(r["path"])
            self.p_info.setText((T("位图 %d×%d 像素，只用于对照描摹，不会被导出。") % (img.width(), img.height()))
                                if not img.isNull() else T("参考图文件找不到了。"))
            self.r_name.setText(r["name"])
            self.r_name.setModified(False)
            self.r_opacity.setValue(int(round(r.get("opacity", 1.0) * 100)))
            self.r_lock.setChecked(bool(r.get("locked")))
            zw = chr(0x200B)                      # zero-width space: lets long paths wrap
            self.r_path.setText(r["path"].replace("\\", "\\" + zw).replace("/", "/" + zw))
            self.r_path.setToolTip(r["path"])
        elif self.sel and self.targets():
            self.stack.setCurrentIndex(0)
            shapes = self.targets()
            s = shapes[0]
            if len(shapes) == 1:
                self.p_title.setText(s["name"])
                self.p_info.setText(T("%s。%s") % (core.shape_info(s), info_vec))
            else:
                self.p_title.setText(T("选中 %d 个形状") % len(shapes))
                self.p_info.setText(T("只有你改动的那一项会作用到全部选中的形状。") + info_vec)
            self.p_name.setEnabled(len(shapes) == 1)
            self.p_name.setText(s["name"] if len(shapes) == 1 else "")
            self.p_name.setModified(False)
            box = self.selection_box()
            for sp, v in zip(self.p_geo, (box.x(), box.y(), box.width(), box.height()) if box else (0, 0, 0, 0)):
                sp.setEnabled(box is not None)
                sp.setValue(v)
                self._loaded[sp] = sp.value()
            self.load_style_widgets(s["fill"], s.get("stroke"), s.get("opacity", 100.0), True)
        else:
            self.stack.setCurrentIndex(0)
            L = self.doc["layers"][self.cur_layer]
            self.p_title.setText(T("新形状的默认外观（当前图层：%s）") % L["name"])
            self.p_info.setText(T("没选中形状时，这里改的是之后用钢笔、椭圆画出来的颜色和描边。默认无填色 + 细黑描边，方便描摹；画完用油漆桶（K）上色。"))
            self.p_name.setEnabled(False)
            self.p_name.setText("")
            for sp in self.p_geo:                 # nothing selected: no stale numbers from an earlier shape
                sp.setValue(0)
                sp.setEnabled(False)
                self._loaded[sp] = sp.value()
            self.load_style_widgets(self.style["fill"], self.style["stroke"], 100.0, False)
        self._building = False

    def load_style_widgets(self, f, st, opacity, is_shape):
        t = {"none": 0, "solid": 1, "linear": 2, "radial": 3}[f.get("type", "solid")]
        self.p_fill_type.setCurrentIndex(t)
        self.set_btn(self.p_fill_btn, self.p_fill_hex, f["color"] if t == 1 else None)
        self.p_stops.setRowCount(0)
        if t >= 2:
            for pos, c in f["stops"]:
                r = self.p_stops.rowCount()
                self.p_stops.insertRow(r)
                self.p_stops.setItem(r, 0, QTableWidgetItem("%g" % pos))
                ci = QTableWidgetItem(c)
                ci.setBackground(QColor(c))
                ci.setForeground(QColor("#000") if QColor(c).lightness() > 128 else QColor("#fff"))
                self.p_stops.setItem(r, 1, ci)
        if t == 2 and f.get("vector"):
            self.p_angle.setValue(core.vector_angle(f["vector"]))
        self._loaded[self.p_angle] = self.p_angle.value()
        self.p_stops.setEnabled(t >= 2)
        self.p_angle.setEnabled(t == 2)
        self.p_fill_btn.setEnabled(t == 1)
        self.p_fill_hex.setEnabled(t == 1)
        on = bool(st) and st.get("width", 0) > 0
        self.p_stroke_on.setChecked(on)
        self.set_btn(self.p_stroke_btn, self.p_stroke_hex, st["color"] if on else None)
        self.p_stroke_w.setValue(st["width"] if on else 0.03)
        self.p_cap.setCurrentIndex({"flat": 0, "round": 1, "square": 2}.get((st or {}).get("cap", "round"), 1))
        self.p_join.setCurrentIndex({"miter": 0, "round": 1, "bevel": 2}.get((st or {}).get("join", "round"), 1))
        for wdg in (self.p_stroke_btn, self.p_stroke_hex, self.p_stroke_w, self.p_cap, self.p_join):
            wdg.setEnabled(on)
        self.p_opacity.setValue(int(round(opacity)))
        self.p_opacity_sl.setValue(int(round(opacity)))
        self.p_opacity.setEnabled(is_shape)
        self.p_opacity_sl.setEnabled(is_shape)

    def set_btn(self, btn, edit, col):
        btn.setStyleSheet("background:%s; border:1px solid #333" % (col or "#ffffff"))
        edit.setText(col or "")
        edit.setModified(False)

    def update_status(self, pt=None):
        z = self.view.scale_px()
        dpi = self.logicalDpiX() or 96
        txt = T("缩放 %.0f%%") % (z / (dpi / 25.4) * 100)
        if pt is not None:
            txt = "X %.3f mm  Y %.3f mm   " % (pt.x(), pt.y()) + txt
        self.st_pos.setText(txt)

    # ------------------------------------------------------------ tools
    def set_tool(self, k):
        if self.pen_id is not None and k != "pen":
            self.pen_finish()
        self.temp_prev = None
        self.tool = k
        a = self.tool_actions.get(k)
        if a:
            a.setChecked(True)
        if k == "direct" and self._edit_id is None and len(self.sel) == 1:
            self.set_edit(self.sel[0])
        self.st_tip.setText(TOOL_TIPS.get(k, ""))
        self.view.update_cursor(self.view.hover)
        self.view.viewport().update()

    def temp_tool(self, k):
        """Spring-loaded tool (Ctrl in the pen tool = direct selection while held)."""
        if k is not None:
            self.temp_prev = self.tool
            self.tool = k
            if self._edit_id is None and self.pen_id is not None:
                self.set_edit(self.pen_id)
        elif self.temp_prev is not None:
            self.tool = self.temp_prev
            self.temp_prev = None
        self.view.update_cursor(self.view.hover)
        self.view.viewport().update()

    def edit_target(self):
        sid = self.pen_id if self.pen_id is not None else self._edit_id
        if sid is None:
            return None
        return core.find_shape(self.doc, sid)[1]

    def pen_shape(self):
        return core.find_shape(self.doc, self.pen_id)[1] if self.pen_id is not None else None

    def hit_shape(self, pt):
        tol = self.view.px(HIT_PX)
        for li in reversed(range(len(self.doc["layers"]))):
            if not self.layer_editable(li):
                continue
            L = self.doc["layers"][li]
            cp = core.clip_path_of(self.doc, L)
            for s in reversed(L["shapes"]):
                if not s.get("visible", True) or s.get("locked"):
                    continue
                qp = core.shape_qpath(s)
                inside = (not self.outline_mode and s["fill"].get("type") != "none" and qp.contains(pt)
                          and (cp is None or cp.contains(pt)))
                if not inside:
                    ps = QPainterPathStroker()
                    sw = (s.get("stroke") or {}).get("width", 0) if s.get("stroke") else 0
                    ps.setWidth(max(2 * tol, sw))
                    inside = ps.createStroke(qp).contains(pt)
                if inside:
                    return s["id"]
        return None

    def hit_ref(self, pt):
        for i in reversed(range(len(self.doc["references"]))):
            r = self.doc["references"][i]
            if r.get("visible", True) and not r.get("locked") and self.ref_ok(i) and \
                    self.ref_polygon(i).containsPoint(pt, Qt.OddEvenFill):
                return i
        return None

    def ref_polygon(self, i):
        r = self.doc["references"][i]
        rect = QRectF(self._ref_items[i].pixmap().rect())
        return core.qtransform(r["matrix"]).map(QPolygonF(rect))

    def selection_box(self):
        if self.ref_ok(self.sel_ref):
            r = self.doc["references"][self.sel_ref]
            if r.get("locked") or self._ref_items[self.sel_ref].pixmap().isNull():
                return None
            return self.ref_polygon(self.sel_ref).boundingRect()
        box = None
        for sid in self.sel:
            if not self.shape_editable(sid):
                continue
            _, s = core.find_shape(self.doc, sid)
            r = core.shape_qpath(s).boundingRect()
            box = r if box is None else box.united(r)
        return box

    def handle_points(self, b):
        cx, cy = b.center().x(), b.center().y()
        return [QPointF(b.left(), b.top()), QPointF(cx, b.top()), QPointF(b.right(), b.top()), QPointF(b.right(), cy),
                QPointF(b.right(), b.bottom()), QPointF(cx, b.bottom()), QPointF(b.left(), b.bottom()), QPointF(b.left(), cy)]

    def hit_handle(self, box, pt):
        tol = self.view.px(HANDLE_PX + 3)
        for i, hp in enumerate(self.handle_points(box)):
            if abs(hp.x() - pt.x()) <= tol and abs(hp.y() - pt.y()) <= tol:
                return i
        return None

    def in_rotate_zone(self, box, pt):
        if box.contains(pt):
            return False
        r = self.view.px(ROTATE_PX)
        hps = self.handle_points(box)
        return any(math.hypot(hps[i].x() - pt.x(), hps[i].y() - pt.y()) <= r for i in (0, 2, 4, 6))

    # ---- select tool
    def press_select(self, pt, mods):
        box = self.selection_box()
        if box is not None:
            h = self.hit_handle(box, pt)
            if h is not None:
                return self.start_transform("scale", pt, box, handle=h)
            if self.in_rotate_zone(box, pt):
                return self.start_transform("rotate", pt, box)
        if mods & Qt.ControlModifier:
            ri = self.hit_ref(pt)
            hit0 = self.hit_shape(pt)
            if ri is not None and hit0 is None:
                if ri == self.sel_ref and not self.sel:      # Ctrl+click the selected reference again: deselect
                    self.deselect()
                    return None
                self.set_sel([], ri)
                self.selection_changed()
                return self.start_transform("move", pt, self.selection_box())
            if hit0 is None:                                  # Ctrl+click on empty space: deselect (Illustrator)
                self.deselect()
                return None
        hit = self.hit_shape(pt)
        if hit is not None:
            if mods & Qt.ShiftModifier:
                ids = [i for i in self.sel if i != hit] if hit in self.sel else self.sel + [hit]
                self.set_sel(ids)
                self.selection_changed()
                return None
            if hit not in self.sel:
                self.set_sel([hit])
                self.selection_changed()
            return self.start_transform("move", pt, self.selection_box())
        if box is not None and box.contains(pt):
            return self.start_transform("move", pt, box)
        if not (mods & Qt.ShiftModifier):
            self.set_sel([])
            self.selection_changed()
        self.preview_rect = QRectF(pt, pt)
        return ("marquee", pt, bool(mods & Qt.ShiftModifier))

    def start_transform(self, kind, pt, box, handle=None):
        self.end_pen()
        self.live_end()
        self.begin()
        orig = {sid: copy.deepcopy(core.find_shape(self.doc, sid)[1]) for sid in self.sel if self.shape_editable(sid)}
        ref_m = list(self.doc["references"][self.sel_ref]["matrix"]) if self.ref_ok(self.sel_ref) else None
        return (kind, pt, QRectF(box), handle, orig, ref_m)

    def compute_transform(self, op, pt, mods):
        kind, start, box, handle, _, ref_m = op
        c = box.center()
        if kind == "move":
            dx, dy = pt.x() - start.x(), pt.y() - start.y()
            if mods & Qt.ShiftModifier:
                if abs(dx) > abs(dy):
                    dy = 0
                else:
                    dx = 0
            return QTransform().translate(dx, dy)
        if kind == "rotate":
            a0 = math.atan2(start.y() - c.y(), start.x() - c.x())
            a1 = math.atan2(pt.y() - c.y(), pt.x() - c.x())
            ang = math.degrees(a1 - a0)
            if mods & Qt.ShiftModifier:
                ang = round(ang / 15.0) * 15.0
            return QTransform().translate(c.x(), c.y()).rotate(ang).translate(-c.x(), -c.y())
        hp = self.handle_points(box)
        anchor = c if mods & Qt.AltModifier else hp[(handle + 4) % 8]
        ax, ay = anchor.x(), anchor.y()
        h0 = hp[handle]
        use_x = handle not in (1, 5)
        use_y = handle not in (3, 7)
        sx = (pt.x() - ax) / (h0.x() - ax) if use_x and abs(h0.x() - ax) > 1e-9 else 1.0
        sy = (pt.y() - ay) / (h0.y() - ay) if use_y and abs(h0.y() - ay) > 1e-9 else 1.0
        proportional = bool(mods & Qt.ShiftModifier)
        if ref_m is not None and (abs(ref_m[1]) > 1e-9 or abs(ref_m[2]) > 1e-9):
            proportional = True          # a rotated photo would shear under non-uniform scaling
        if proportional:
            if use_x and use_y:
                m = sx if abs(sx) > abs(sy) else sy
                sx, sy = math.copysign(abs(m), sx), math.copysign(abs(m), sy)
            elif use_x:
                sy = abs(sx)
            else:
                sx = abs(sy)
        sx = sx if abs(sx) > 1e-4 else 1e-4
        sy = sy if abs(sy) > 1e-4 else 1e-4
        return QTransform().translate(ax, ay).scale(sx, sy).translate(-ax, -ay)

    def apply_transform_from(self, op, t):
        _, _, _, _, orig, ref_m = op
        for sid, s0 in orig.items():
            _, s = core.find_shape(self.doc, sid)
            if s is None:
                continue
            ns = core.transform_shape(copy.deepcopy(s0), t, self.scale_strokes)
            s.clear()
            s.update(ns)
        if ref_m is not None and self.ref_ok(self.sel_ref):
            self.doc["references"][self.sel_ref]["matrix"] = core.matrix_of(core.qtransform(ref_m) * t)
            self.sync_ref_items()

    # ---- generic drag / release
    def drag(self, op, pt, mods):
        kind = op[0]
        if kind in ("move", "scale", "rotate"):
            self.apply_transform_from(op, self.compute_transform(op, pt, mods))
            self.redraw()
        elif kind in ("marquee", "node_marquee"):
            self.preview_rect = QRectF(op[1], pt).normalized()
            self.view.viewport().update()
        elif kind == "ellipse":
            self.preview_rect = self.ellipse_rect(op[1], pt, mods)
            self.view.viewport().update()
        elif kind == "node":
            self.drag_node(op, pt, mods)
        elif kind in ("pen", "pen_resume"):
            self.drag_pen(op, pt, mods)
        elif kind == "pen_close":
            self.drag_pen_close(op, pt, mods)
        elif kind == "gradient":
            self.drag_gradient(op, pt, mods)

    def release(self, op, pt, mods):
        kind = op[0]
        if kind in ("move", "scale", "rotate", "node"):
            self.commit()
            self.refresh_all()
        elif kind == "gradient":
            self.release_gradient(op, pt)
        elif kind == "marquee":
            r = self.preview_rect.normalized() if self.preview_rect else QRectF()
            self.preview_rect = None
            if r.width() > 1e-6 or r.height() > 1e-6:
                found = [s["id"] for li, L, s in core.iter_shapes(self.doc)
                         if self.shape_editable(s["id"]) and core.shape_qpath(s).intersects(r)]
                self.set_sel(list(dict.fromkeys(self.sel + found)) if op[2] else found)
            self.selection_changed()
        elif kind == "node_marquee":
            r = self.preview_rect.normalized() if self.preview_rect else QRectF()
            self.preview_rect = None
            s = self.edit_target()
            if s is None and (r.width() > 1e-6 or r.height() > 1e-6):
                hit = [x for _, _, x in core.iter_shapes(self.doc) if self.shape_editable(x["id"]) and core.shape_qpath(x).intersects(r)]
                if hit:
                    s = hit[-1]
                    self.set_sel([s["id"]])
                    self.set_edit(s["id"])
            if s is not None and s["type"] == "path":
                found = {(pi, ni) for pi, p in enumerate(s["paths"]) for ni, n in enumerate(p["nodes"]) if r.contains(QPointF(n[0], n[1]))}
                self.node_sel = (self.node_sel | found) if op[2] else found
            self.selection_changed()
        elif kind == "ellipse":
            r = self.preview_rect
            self.preview_rect = None
            if r is not None and r.width() > self.view.px(2) and r.height() > self.view.px(2):
                self.add_ellipse(r)
            self.view.viewport().update()
        elif kind in ("pen", "pen_close", "pen_resume"):
            if kind == "pen_close":
                self.pen_finish()
            else:
                self.pen_sync()
            self.redraw()

    def pen_badge(self, pt):
        """What the next pen click at pt does, for the cursor hint (new / close / add / delete / continue)."""
        if pt is None:
            return None
        if self.pen_id is not None:
            s = self.pen_shape()
            if s is None:
                return None
            nodes = s["paths"][self.pen_path]["nodes"]
            if len(nodes) >= 2 and math.hypot(nodes[0][0] - pt.x(), nodes[0][1] - pt.y()) <= self.view.px(NODE_PX + 4):
                return "close"
            return None
        g = self.pen_gesture_at(pt)
        return g[0] if g is not None else "new"

    def pen_sync(self):
        """Keep the layers panel and properties on the path being drawn (it exists from the first click)."""
        self.refresh_tree()
        self.refresh_props()

    def selection_changed(self, rebuild_tree=True):
        if self.sel:
            li = core.layer_of(self.doc, self.sel[-1])
            if li is not None:
                self.cur_layer = li
            # the swatches keep what the user picked / set (they are not overwritten by the selected shape)
        if rebuild_tree:
            self.refresh_tree()
        else:
            self.mark_current_layer()
        self.refresh_refs()
        self.refresh_props()
        self.swatches.update()
        self.view.viewport().update()

    # ---- direct selection
    def node_hit(self, s, pt):
        tol = self.view.px(NODE_PX + 3)
        best = None
        for pi, path in enumerate(s["paths"]):
            for ni, n in enumerate(path["nodes"]):
                for part, (x, y) in (("l", (n[2], n[3])), ("r", (n[4], n[5])), ("a", (n[0], n[1]))):
                    if part != "a" and abs(x - n[0]) < 1e-9 and abs(y - n[1]) < 1e-9:
                        continue
                    d = math.hypot(x - pt.x(), y - pt.y())
                    if d <= tol and (best is None or d < best[0] - 1e-12 or (part == "a" and d <= best[0] + 1e-9)):
                        best = (d, pi, ni, part)
        return best

    def ellipse_node_points(self, s):
        cx, cy, rx, ry = s["ellipse"]
        return [QPointF(cx + rx, cy), QPointF(cx, cy + ry), QPointF(cx - rx, cy), QPointF(cx, cy - ry)]

    def press_direct(self, pt, mods):
        s = self.edit_target()
        if s is not None and (self.shape_editable(s["id"]) or s["id"] == self.pen_id):
            converted = False
            if s["type"] == "ellipse":
                tol = self.view.px(NODE_PX + 3)
                if any(math.hypot(q.x() - pt.x(), q.y() - pt.y()) <= tol for q in self.ellipse_node_points(s)):
                    self.end_pen()
                    self.begin()
                    core.ellipse_to_path(s)
                    converted = True
            if s["type"] == "path":
                h = self.node_hit(s, pt)
                if h is not None:
                    _, pi, ni, part = h
                    key = (pi, ni)
                    if mods & Qt.ShiftModifier and part == "a":
                        self.node_sel = self.node_sel ^ {key}
                        if converted:
                            self.commit()
                            self.refresh_all()
                        self.view.viewport().update()
                        return None
                    if key not in self.node_sel:
                        self.node_sel = {key}
                    if not converted:
                        self.live_end()
                        self.begin()
                    n = s["paths"][pi]["nodes"][ni]
                    orig = {k: list(s["paths"][k[0]]["nodes"][k[1]]) for k in self.node_sel
                            if k[0] < len(s["paths"]) and k[1] < len(s["paths"][k[0]]["nodes"])}
                    self.view.viewport().update()
                    return ("node", pt, s["id"], pi, ni, part, copy.deepcopy(n), self.is_smooth(n), orig)
            if converted:
                self.commit()
                self.refresh_all()
        hit = self.hit_shape(pt)
        if hit is not None:
            if self.pen_id is not None and hit != self.pen_id:
                self.end_pen()
            self.set_sel([hit])
            self.set_edit(hit)
            self.selection_changed()
            return None
        if not (mods & Qt.ShiftModifier):
            self.node_sel = set()
        self.preview_rect = QRectF(pt, pt)
        return ("node_marquee", pt, bool(mods & Qt.ShiftModifier))

    @staticmethod
    def is_smooth(n):
        lx, ly = n[2] - n[0], n[3] - n[1]
        rx, ry = n[4] - n[0], n[5] - n[1]
        ll, lr = math.hypot(lx, ly), math.hypot(rx, ry)
        if ll < 1e-9 or lr < 1e-9:
            return False
        return (lx * rx + ly * ry) / (ll * lr) < -0.9986

    def drag_node(self, op, pt, mods):
        _, start, sid, pi, ni, part, n0, smooth, orig = op
        _, s = core.find_shape(self.doc, sid)
        if s is None:
            return
        dx, dy = pt.x() - start.x(), pt.y() - start.y()
        if part == "a":
            for (a, b), o in orig.items():
                if a < len(s["paths"]) and b < len(s["paths"][a]["nodes"]):
                    s["paths"][a]["nodes"][b][:] = [o[0] + dx, o[1] + dy, o[2] + dx, o[3] + dy, o[4] + dx, o[5] + dy]
        else:
            n = s["paths"][pi]["nodes"][ni]
            i, j = (2, 4) if part == "l" else (4, 2)
            n[i], n[i + 1] = n0[i] + dx, n0[i + 1] + dy
            if smooth and not (mods & Qt.AltModifier):
                vx, vy = n[i] - n[0], n[i + 1] - n[1]
                L = math.hypot(vx, vy)
                Lo = math.hypot(n0[j] - n0[0], n0[j + 1] - n0[1])
                if L > 1e-9:
                    n[j], n[j + 1] = n[0] - vx / L * Lo, n[1] - vy / L * Lo
            else:
                n[j], n[j + 1] = n0[j], n0[j + 1]
        self.redraw()

    def toggle_smooth(self, pt):
        s = self.edit_target()
        if s is None or s["type"] != "path" or not self.shape_editable(s["id"]):
            return
        h = self.node_hit(s, pt)
        if h is None or h[3] != "a":
            return
        _, pi, ni, _ = h

        def do():
            path = s["paths"][pi]
            nodes = path["nodes"]
            k = len(nodes)
            if k < 2:
                return
            n = nodes[ni]
            has = any(abs(n[i] - n[i % 2]) > 1e-9 for i in (2, 3, 4, 5))
            if has:
                n[2:] = [n[0], n[1], n[0], n[1]]
                return
            closed = path["closed"]
            prev = nodes[(ni - 1) % k] if (closed or ni > 0) else None
            nxt = nodes[(ni + 1) % k] if (closed or ni < k - 1) else None
            if prev is None:
                tx, ty = nxt[0] - n[0], nxt[1] - n[1]
            elif nxt is None:
                tx, ty = n[0] - prev[0], n[1] - prev[1]
            else:
                tx, ty = nxt[0] - prev[0], nxt[1] - prev[1]
            L = math.hypot(tx, ty) or 1.0
            d1 = math.hypot(n[0] - prev[0], n[1] - prev[1]) / 3 if prev else 0
            d2 = math.hypot(nxt[0] - n[0], nxt[1] - n[1]) / 3 if nxt else 0
            n[2:] = [n[0] - tx / L * d1, n[1] - ty / L * d1, n[0] + tx / L * d2, n[1] + ty / L * d2]
        self.change(do)

    def delete_nodes(self):
        s = self.edit_target()
        if s is None or s["type"] != "path" or not self.node_sel or not self.shape_editable(s["id"]):
            return False
        chosen = sorted(self.node_sel, reverse=True)

        def do():
            for pi, ni in chosen:
                if pi < len(s["paths"]) and ni < len(s["paths"][pi]["nodes"]):
                    delete_anchor(s["paths"][pi], ni)
            s["paths"] = [p for p in s["paths"] if len(p["nodes"]) >= 2]
            if not s["paths"]:
                core.remove_shape(self.doc, s["id"])
                self.set_sel([])
                self.set_edit(None)
        self.node_sel = set()
        self.change(do)
        return True

    # ---- pen
    def core_edit_path(self):
        if self._edit_id is None or not self.shape_editable(self._edit_id):
            return None
        s = core.find_shape(self.doc, self._edit_id)[1]
        return s if s is not None and s["type"] == "path" else None

    def pen_gesture_at(self, pt):
        """What a pen click at pt does on the selected path when no path is being drawn."""
        s = self.core_edit_path()
        if s is None:
            return None
        tol = self.view.px(NODE_PX + 3)
        for pi, path in enumerate(s["paths"]):
            nodes = path["nodes"]
            for ni, n in enumerate(nodes):
                if math.hypot(n[0] - pt.x(), n[1] - pt.y()) <= tol:
                    if not path["closed"] and ni in (0, len(nodes) - 1):
                        return ("continue", pi, ni)
                    return ("delete", pi, ni)
        seg = self.nearest_segment(s, pt, tol)
        if seg is not None:
            return ("add",) + seg
        return None

    def nearest_segment(self, s, pt, tol):
        best = None
        for pi, path in enumerate(s["paths"]):
            nodes = path["nodes"]
            k = len(nodes)
            for i in range(k if path["closed"] else k - 1):
                a, b = nodes[i], nodes[(i + 1) % k]
                P = [(a[0], a[1]), (a[4], a[5]), (b[2], b[3]), (b[0], b[1])]
                for j in range(1, 60):
                    t = j / 60.0
                    x, y = cubic_point(*P, t)
                    d = math.hypot(x - pt.x(), y - pt.y())
                    if d <= tol and (best is None or d < best[0]):
                        best = (d, pi, i, t)
        if best is None:
            return None
        return best[1], best[2], best[3]

    def press_pen(self, pt, mods):
        if self.pen_id is not None and self.pen_shape() is None:
            self.pen_id = None
            self._snap, self._depth = None, 0
        if self.pen_id is None:
            g = self.pen_gesture_at(pt)
            if g is not None:
                s = self.core_edit_path()
                if g[0] == "delete":
                    pi, ni = g[1], g[2]

                    def do():
                        delete_anchor(s["paths"][pi], ni)
                        s["paths"] = [p for p in s["paths"] if len(p["nodes"]) >= 2]
                        if not s["paths"]:
                            core.remove_shape(self.doc, s["id"])
                            self.set_sel([])
                            self.set_edit(None)
                    self.change(do)
                    self.st_tip.setText(T("删除了一个锚点"))
                    return None
                if g[0] == "add":
                    _, pi, i, t = g

                    def do():
                        nodes = s["paths"][pi]["nodes"]
                        k = len(nodes)
                        a, b = nodes[i], nodes[(i + 1) % k]
                        if retracted(a, "out") and retracted(b, "in"):
                            # straight segment: the new point is a plain corner point (no handles), like Illustrator
                            mx, my = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                            nodes.insert(i + 1, [mx, my, mx, my, mx, my])
                            return
                        q1, q2, m, r1, r2 = split_cubic((a[0], a[1]), (a[4], a[5]), (b[2], b[3]), (b[0], b[1]), t)
                        a[4], a[5] = q1
                        b[2], b[3] = r2
                        nodes.insert(i + 1, [m[0], m[1], q2[0], q2[1], r1[0], r1[1]])
                    self.change(do)
                    self.st_tip.setText(T("加了一个锚点"))
                    return None
                if g[0] == "continue":
                    _, pi, ni = g
                    self.live_end()
                    self.begin()
                    path = s["paths"][pi]
                    if ni == 0:
                        path["nodes"] = [[n[0], n[1], n[4], n[5], n[2], n[3]] for n in reversed(path["nodes"])]
                    self.pen_id, self.pen_path = s["id"], pi
                    self.set_sel([s["id"]])
                    self.set_edit(s["id"])
                    self.st_tip.setText(T("接着画这条开放路径"))
                    return ("pen_resume", pt, None)
            li = self.cur_layer
            if not self.layer_editable(li):
                QMessageBox.information(self, APP, T("当前图层隐藏或锁定了，换一个图层再画。"))
                return None
            self.live_end()
            self.begin()
            s = core.new_shape(self.doc, "path", self.style["fill"], self.style["stroke"])
            s["paths"] = [{"closed": False, "nodes": []}]
            self.doc["layers"][li]["shapes"].append(s)
            self.pen_id, self.pen_path = s["id"], 0
            self.set_sel([s["id"]])
            self.set_edit(s["id"])
            self.st_tip.setText(TOOL_TIPS["pen"])
        else:
            s = self.pen_shape()
            path = s["paths"][self.pen_path]
            n0 = path["nodes"][0]
            if len(path["nodes"]) >= 2 and math.hypot(n0[0] - pt.x(), n0[1] - pt.y()) <= self.view.px(NODE_PX + 4):
                path["closed"] = True
                return ("pen_close", pt, list(n0))
        s = self.pen_shape()
        nodes = s["paths"][self.pen_path]["nodes"]
        if nodes and mods & Qt.ShiftModifier:
            pt = snap45(QPointF(nodes[-1][0], nodes[-1][1]), pt)
        nodes.append([pt.x(), pt.y(), pt.x(), pt.y(), pt.x(), pt.y()])
        self.node_sel = {(self.pen_path, len(nodes) - 1)}
        self.pen_sync()
        self.redraw()
        return ("pen", pt, None)

    def drag_pen(self, op, pt, mods):
        s = self.pen_shape()
        if s is None:
            return
        n = s["paths"][self.pen_path]["nodes"][-1]
        a = QPointF(n[0], n[1])
        if math.hypot(pt.x() - op[1].x(), pt.y() - op[1].y()) < self.view.px(2):
            return
        if mods & Qt.ShiftModifier:
            pt = snap45(a, pt)
        n[4], n[5] = pt.x(), pt.y()
        if not (mods & Qt.AltModifier) and op[0] == "pen":
            n[2], n[3] = 2 * n[0] - pt.x(), 2 * n[1] - pt.y()
        self.redraw()

    def drag_pen_close(self, op, pt, mods):
        s = self.pen_shape()
        if s is None:
            return
        n = s["paths"][self.pen_path]["nodes"][0]
        if math.hypot(pt.x() - op[1].x(), pt.y() - op[1].y()) < self.view.px(2):
            return
        # dragging on the start point shapes the closing segment like a normal pen drag (smooth point);
        # with Alt only the start point's in-handle changes and its out-handle stays as drawn
        n[2], n[3] = 2 * n[0] - pt.x(), 2 * n[1] - pt.y()
        if not (mods & Qt.AltModifier):
            n[4], n[5] = pt.x(), pt.y()
        else:
            n[4], n[5] = op[2][4], op[2][5]
        self.redraw()

    def pen_finish(self):
        sid = self.pen_id
        if sid is None:
            return
        self.pen_id = None
        s = core.find_shape(self.doc, sid)[1]
        if s is not None:
            s["paths"] = [p for p in s["paths"] if len(p["nodes"]) >= 2]
            if not s["paths"]:
                self.discard_edit()                 # nothing drawn: no undo step, document unchanged
                self.set_sel([])
                self.set_edit(None)
                self.refresh_all()
                return
            if core.is_gradient(s["fill"]):
                s["fill"]["vector"] = core.default_vector(s, kind=s["fill"]["type"])
            self.set_sel([sid])
            self.set_edit(sid)
        self.node_sel = set()
        self.commit()
        self.refresh_all()

    def pen_cancel(self):
        self.pen_id = None
        self.discard_edit()
        self.set_sel([])
        self.set_edit(None)
        self.refresh_all()

    def pen_backspace(self):
        s = self.pen_shape()
        if s is None:
            self.pen_id = None
            return
        nodes = s["paths"][self.pen_path]["nodes"]
        if nodes:
            nodes.pop()
        if not nodes:
            self.pen_finish()
        else:
            self.pen_sync()
        self.redraw()

    # ---- ellipse
    def press_ellipse(self, pt, mods):
        if not self.layer_editable(self.cur_layer):
            QMessageBox.information(self, APP, T("当前图层隐藏或锁定了，换一个图层再画。"))
            return None
        self.preview_rect = QRectF(pt, pt)
        return ("ellipse", pt)

    def ellipse_rect(self, a, b, mods):
        dx, dy = b.x() - a.x(), b.y() - a.y()
        if mods & Qt.ShiftModifier:
            m = max(abs(dx), abs(dy))
            dx, dy = math.copysign(m, dx), math.copysign(m, dy)
        if mods & Qt.AltModifier:
            return QRectF(a.x() - abs(dx), a.y() - abs(dy), 2 * abs(dx), 2 * abs(dy))
        return QRectF(a, QPointF(a.x() + dx, a.y() + dy)).normalized()

    def add_ellipse(self, r):
        new = []

        def do():
            s = core.new_shape(self.doc, "ellipse", self.style["fill"], self.style["stroke"])
            s["ellipse"] = [r.center().x(), r.center().y(), r.width() / 2, r.height() / 2]
            if core.is_gradient(s["fill"]):
                s["fill"]["vector"] = core.default_vector(s, kind=s["fill"]["type"])
            self.doc["layers"][self.cur_layer]["shapes"].append(s)
            new.append(s["id"])
        self.change(do)
        self.set_sel(new)
        self.selection_changed()

    # ---- bucket
    def press_bucket(self, pt, mods):
        hit = self.hit_shape(pt)
        if hit is None:
            return None
        s = core.find_shape(self.doc, hit)[1]

        def do():
            if mods & Qt.ShiftModifier:
                s["stroke"] = copy.deepcopy(self.style["stroke"])
            else:
                s["fill"] = copy.deepcopy(self.style["fill"])
                if core.is_gradient(s["fill"]):
                    s["fill"]["vector"] = core.default_vector(s, kind=s["fill"]["type"])
        self.change(do)
        return None

    # ---- gradient tool
    def press_gradient(self, pt, mods):
        targets = [i for i in self.sel if self.shape_editable(i)]
        if not targets:
            hit = self.hit_shape(pt)
            if hit is None:
                return None
            self.set_sel([hit])
            self.selection_changed()
            targets = [hit]
        self.end_pen()
        self.live_end()
        self.begin()
        orig = {}
        for sid in targets:
            s = core.find_shape(self.doc, sid)[1]
            orig[sid] = copy.deepcopy(s["fill"])
            if not core.is_gradient(s["fill"]):
                base = s["fill"]["color"] if s["fill"].get("type") == "solid" else "#000000"
                s["fill"] = {"type": "linear", "stops": [[0, base], [100, "#ffffff"]], "vector": core.default_vector(s)}
        return ("gradient", pt, targets, orig)

    def drag_gradient(self, op, pt, mods):
        if math.hypot(pt.x() - op[1].x(), pt.y() - op[1].y()) < self.view.px(2):
            return
        if mods & Qt.ShiftModifier:
            pt = snap45(op[1], pt)
        for sid in op[2]:
            s = core.find_shape(self.doc, sid)[1]
            s["fill"]["vector"] = [[op[1].x(), op[1].y()], [pt.x(), pt.y()]]
        self.redraw()

    def release_gradient(self, op, pt):
        if math.hypot(pt.x() - op[1].x(), pt.y() - op[1].y()) < self.view.px(2):
            for sid in op[2]:                       # a click, not a drag: keep a sensible vector
                s = core.find_shape(self.doc, sid)[1]
                if core.is_gradient(op[3][sid]):
                    s["fill"] = op[3][sid]
                else:
                    s["fill"]["vector"] = core.default_vector(s)
        self.commit()
        self.refresh_all()

    # ---- eyedropper
    def sample(self, pt, vpos):
        """(QColor, source text) under scene point pt."""
        if self.pick_from_ref:
            for i in reversed(range(len(self.doc["references"]))):
                r = self.doc["references"][i]
                if not r.get("visible", True):
                    continue
                img = self.ref_image(r["path"])
                if img.isNull():
                    continue
                inv, ok = core.qtransform(r["matrix"]).inverted()
                q = inv.map(pt)
                col = image_color(img, q.x(), q.y(), self.sample_r)
                if col is not None:
                    return col, T("参考图“%s”原色") % r["name"]
        self.view.no_overlay = True
        k = self.sample_r
        img = self.view.viewport().grab(QRect(vpos.x() - k, vpos.y() - k, 2 * k + 1, 2 * k + 1)).toImage()
        self.view.no_overlay = False
        if img.isNull():
            return None, T("画面")
        return image_color(img, k, k, k), T("屏幕上看到的颜色")

    def pick_at(self, pt, vpos):
        col, src = self.sample(pt, vpos)
        if col is None:
            return
        self.load_swatch(col.name())
        self.st_tip.setText(T("吸到 %s（%s），已放进%s色块；用油漆桶（K）点形状填上") % (
            col.name(), src, T("填色") if self.active_swatch == "fill" else T("描边")))

    def load_swatch(self, col):
        """Eyedropper result: only the current fill / stroke swatch changes, never a shape (fill with the bucket)."""
        if self.active_swatch == "fill":
            self.style["fill"] = core.solid(col)
        else:
            st = copy.deepcopy(self.style["stroke"]) or {"width": 0.03, "cap": "round", "join": "round"}
            st["color"] = col
            self.style["stroke"] = st
        self.swatches.update()
        if not self.targets():
            self.refresh_props()

    def current_swatch_color(self):
        if self.active_swatch == "stroke":
            st = self.style["stroke"]
            return QColor(st["color"]) if st else None
        f = self.style["fill"]
        if f.get("type") == "solid":
            return QColor(f["color"])
        if core.is_gradient(f):
            return QColor(f["stops"][0][1])
        return None

    def toggle_pick_source(self):
        self.pick_from_ref = self.act_pick_ref.isChecked()
        self.prefs.set("pick_from_ref", self.pick_from_ref)

    def toggle_scale_strokes(self):
        self.scale_strokes = self.act_scale_strokes.isChecked()
        self.prefs.set("scale_strokes", self.scale_strokes)

    # ------------------------------------------------------------ colours / style
    def targets(self):
        return [s for s in (core.find_shape(self.doc, i)[1] for i in self.sel if self.shape_editable(i)) if s]

    def apply_color(self, col, which):
        col = QColor(col).name()
        shapes = self.targets()
        rows = self.p_stops.selectionModel().selectedRows() if self.p_stops.isEnabled() else []
        if which == "fill" and len(shapes) == 1 and core.is_gradient(shapes[0]["fill"]) and rows:
            r = rows[0].row()

            def do():
                if r < len(shapes[0]["fill"]["stops"]):
                    shapes[0]["fill"]["stops"][r][1] = col
            self.change(do)
            self.p_stops.selectRow(r)
            return
        if which == "fill":
            self.style["fill"] = core.solid(col)
        else:
            st = copy.deepcopy(self.style["stroke"]) or {"width": 0.03, "cap": "round", "join": "round"}
            st["color"] = col
            self.style["stroke"] = st
        if shapes:
            def do():
                for s in shapes:
                    if which == "fill":
                        s["fill"] = core.solid(col)
                    else:
                        s["stroke"] = dict(s.get("stroke") or {"width": 0.03, "cap": "round", "join": "round"}, color=col)
            self.change(do)
        else:
            self.refresh_props()
            self.swatches.update()

    def choose_color(self, which, swatch_only=False):
        cur = self.current_swatch_color() if which == self.active_swatch else None
        c = QColorDialog.getColor(cur or QColor("#ffffff"), self, T("选择颜色"))
        if c.isValid():
            if swatch_only:
                self.active_swatch = which
                self.load_swatch(c.name())
            else:
                self.apply_color(c.name(), which)

    def hex_entered(self, which):
        e = self.p_fill_hex if which == "fill" else self.p_stroke_hex
        if self._building or not e.isModified():
            return
        e.setModified(False)
        t = e.text().strip()
        if t and not t.startswith("#"):
            t = "#" + t
        if QColor(t).isValid() and len(t) == 7:
            self.apply_color(t, which)

    def swap_swatch(self):
        f, st = self.style["fill"], self.style["stroke"]
        nf = core.solid(st["color"]) if st else {"type": "none"}
        col = f["color"] if f.get("type") == "solid" else (f["stops"][0][1] if core.is_gradient(f) else None)
        nst = {"color": col, "width": (st or {}).get("width", 0.03), "cap": "round", "join": "round"} if col else None
        self.style = {"fill": nf, "stroke": nst}
        self.swatches_changed()

    def default_swatch(self):
        self.style = {"fill": core.solid("#ffffff"), "stroke": {"color": "#000000", "width": 0.03, "cap": "round", "join": "round"}}
        self.swatches_changed()

    def none_swatch(self):
        if self.active_swatch == "fill":
            self.style["fill"] = {"type": "none"}
        else:
            self.style["stroke"] = None
        self.swatches_changed()

    def swatches_changed(self):
        """X / D / / and the swatch colour dialog only change the swatches (the colours for the bucket and new shapes);
        selected shapes keep their colours - change those with the bucket or in the properties panel."""
        self.swatches.update()
        if not self.targets():
            self.refresh_props()
        self.st_tip.setText(T("色块已改；用油漆桶（K）点形状上色，或直接画新形状"))

    def apply_style_to_selection(self, only=None):
        shapes = self.targets()
        if shapes:
            def do():
                for s in shapes:
                    if only in (None, "fill"):
                        s["fill"] = copy.deepcopy(self.style["fill"])
                        if core.is_gradient(s["fill"]):
                            s["fill"]["vector"] = core.default_vector(s, kind=s["fill"]["type"])
                    if only in (None, "stroke"):
                        s["stroke"] = copy.deepcopy(self.style["stroke"])
            self.change(do)
        else:
            self.refresh_props()
            self.swatches.update()

    def fill_type_changed(self, idx):
        if self._building:
            return
        kinds = ["none", "solid", "linear", "radial"]

        def conv(f, s):
            k = kinds[idx]
            if k == "none":
                return {"type": "none"}
            col = f.get("color") or (f["stops"][0][1] if core.is_gradient(f) else "#ffffff")
            if k == "solid":
                return core.solid(col)
            if core.is_gradient(f):
                g = copy.deepcopy(f)
                if g["type"] != k:
                    g["type"] = k
                    g["vector"] = core.default_vector(s, kind=k) if s else [[0, 0], [1, 0]]
                return g
            return {"type": k, "stops": [[0, col], [100, "#ffffff"]],
                    "vector": core.default_vector(s, kind=k) if s else [[0, 0], [1, 0]]}
        shapes = self.targets()
        if shapes:
            def do():
                for s in shapes:
                    s["fill"] = conv(s["fill"], s)
            self.change(do)
        else:
            self.style["fill"] = conv(self.style["fill"], None)
            self.refresh_props()
            self.swatches.update()

    def grad_shapes(self):
        return [s for s in self.targets() if core.is_gradient(s["fill"])]

    def stop_edited(self, row, col):
        if self._building:
            return
        shapes = self.grad_shapes()
        if len(shapes) != 1:
            return
        txt = self.p_stops.item(row, col).text().strip()

        def do():
            st = shapes[0]["fill"]["stops"]
            try:
                if col == 0:
                    st[row][0] = max(0.0, min(100.0, float(txt)))
                else:
                    t = txt if txt.startswith("#") else "#" + txt
                    if QColor(t).isValid():
                        st[row][1] = QColor(t).name()
            except ValueError:
                pass
            st.sort(key=lambda x: x[0])
        QTimer.singleShot(0, lambda: self.change(do))

    def stop_dialog(self, row, col):
        shapes = self.grad_shapes()
        if len(shapes) != 1 or col != 1:
            return
        st = shapes[0]["fill"]["stops"]
        c = QColorDialog.getColor(QColor(st[row][1]), self, T("色标颜色"))
        if c.isValid():
            def do():
                st[row][1] = c.name()
            self.change(do)

    def add_stop(self):
        shapes = self.grad_shapes()
        if len(shapes) != 1:
            return

        def do():
            st = shapes[0]["fill"]["stops"]
            i = max(range(len(st) - 1), key=lambda k: st[k + 1][0] - st[k][0])
            c1, c2 = QColor(st[i][1]), QColor(st[i + 1][1])
            mid = QColor((c1.red() + c2.red()) // 2, (c1.green() + c2.green()) // 2, (c1.blue() + c2.blue()) // 2)
            st.insert(i + 1, [round((st[i][0] + st[i + 1][0]) / 2, 2), mid.name()])
        self.change(do)

    def del_stop(self):
        shapes = self.grad_shapes()
        rows = self.p_stops.selectionModel().selectedRows()
        if len(shapes) != 1 or not rows or len(shapes[0]["fill"]["stops"]) <= 2:
            return

        def do():
            del shapes[0]["fill"]["stops"][rows[0].row()]
        self.change(do)

    def reverse_grad(self):
        shapes = self.grad_shapes()
        if not shapes:
            return

        def do():
            for s in shapes:
                f = s["fill"]
                f["stops"] = sorted([[100 - p, c] for p, c in f["stops"]], key=lambda x: x[0])
        self.change(do)

    def angle_entered(self):
        if self._building or abs(self.p_angle.value() - self._loaded.get(self.p_angle, 1e9)) < 1e-6:
            return
        shapes = [s for s in self.grad_shapes() if s["fill"]["type"] == "linear"]
        if not shapes:
            return
        ang = math.radians(self.p_angle.value())

        def do():
            for s in shapes:
                v = s["fill"]["vector"]
                cx, cy = (v[0][0] + v[1][0]) / 2, (v[0][1] + v[1][1]) / 2
                half = math.hypot(v[1][0] - v[0][0], v[1][1] - v[0][1]) / 2 or 1.0
                dx, dy = math.cos(ang), -math.sin(ang)
                s["fill"]["vector"] = [[cx - dx * half, cy - dy * half], [cx + dx * half, cy + dy * half]]
        self.change(do)

    def stroke_toggled(self, on):
        """Turning the stroke off and on again brings back the same stroke (colour, width, cap, join)."""
        if self._building:
            return
        mem = self.__dict__.setdefault("_stroke_memory", {})
        default = {"color": self.p_stroke_hex.text() or "#000000", "width": max(0.001, self.p_stroke_w.value()),
                   "cap": "round", "join": "round"}
        shapes = self.targets()
        if not on:
            for sh in shapes:
                if sh.get("stroke"):
                    mem[sh["id"]] = copy.deepcopy(sh["stroke"])
            if self.style["stroke"]:
                mem[None] = copy.deepcopy(self.style["stroke"])
            self.style["stroke"] = None
        else:
            self.style["stroke"] = copy.deepcopy(mem.get(None) or default)
        if not shapes:
            self.refresh_props()
            self.swatches.update()
            return

        def do():
            for sh in shapes:
                sh["stroke"] = copy.deepcopy(mem.get(sh["id"]) or mem.get(None) or default) if on else None
        self.change(do)

    def stroke_width_live(self, v):
        if self._building or not self.p_stroke_on.isChecked():
            return
        shapes = self.targets()
        self.style["stroke"] = dict(self.style["stroke"] or {"color": "#000000", "cap": "round", "join": "round"}, width=v)
        if shapes:
            self.live_begin()
            for s in shapes:
                if s.get("stroke"):
                    s["stroke"]["width"] = v
            self.redraw()

    def stroke_style_changed(self, *a):
        if self._building or not self.p_stroke_on.isChecked():
            return
        cap = ["flat", "round", "square"][self.p_cap.currentIndex()]
        join = ["miter", "round", "bevel"][self.p_join.currentIndex()]
        self.style["stroke"] = dict(self.style["stroke"] or {"color": "#000000", "width": 0.03}, cap=cap, join=join)
        shapes = [s for s in self.targets() if s.get("stroke")]
        if shapes:
            def do():
                for s in shapes:
                    s["stroke"] = dict(s["stroke"], cap=cap, join=join)
            self.change(do)

    def opacity_live(self, v):
        if self._building:
            return
        self.p_opacity_sl.blockSignals(True)
        self.p_opacity_sl.setValue(int(v))
        self.p_opacity_sl.blockSignals(False)
        shapes = self.targets()
        if shapes:
            self.live_begin()
            for s in shapes:
                s["opacity"] = float(v)
            self.redraw()

    def name_entered(self):
        s = self.current_shape()
        if s is None or self._building or not self.p_name.isModified():
            return
        self.p_name.setModified(False)
        t = self.p_name.text().strip()
        if t and t != s["name"]:
            self.change(lambda: s.__setitem__("name", t))

    def geo_entered(self):
        if self._building:
            return
        vals = [sp.value() for sp in self.p_geo]
        if all(abs(v - self._loaded.get(sp, 1e9)) < 1e-9 for v, sp in zip(vals, self.p_geo)):
            return
        box = self.selection_box()
        if box is None or box.width() <= 0 or box.height() <= 0:
            return
        x, y, w, h = vals
        if w <= 0 or h <= 0:
            return
        t = QTransform().translate(x, y).scale(w / box.width(), h / box.height()).translate(-box.x(), -box.y())
        op = self.start_transform("move", QPointF(), box)
        self.apply_transform_from(op, t)
        self.commit()
        self.refresh_all()

    # ------------------------------------------------------------ tree / layers
    def tree_selection(self):
        if self._building:
            return
        items = self.tree.selectedItems()
        sel = []
        layer_row = False
        for it in items:
            kind, v = it.data(0, Qt.UserRole)
            if kind == "shape":
                sel.append(v)
            else:
                self.cur_layer = v
                layer_row = True
        self.end_pen()
        self.set_sel(sel)
        self.sel_ref = None
        if self.tool == "direct":
            self.set_edit(sel[0] if len(sel) == 1 else None)
        if not sel and layer_row:
            self.show_layer_props()
            self.refresh_refs()
            self.mark_current_layer()
            self.view.viewport().update()
            return
        self.selection_changed(rebuild_tree=False)

    def mark_current_layer(self):
        """Bold the current layer row without rebuilding the tree (a rebuild in the middle of a double-click would
        swallow the rename editor)."""
        bold = self.tree.font()
        bold.setBold(True)
        self._building = True
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            it.setFont(0, bold if it.data(0, Qt.UserRole)[1] == self.cur_layer else self.tree.font())
        self._building = False

    def show_layer_props(self):
        self._building = True
        L = self.doc["layers"][self.cur_layer]
        self.stack.setCurrentIndex(1)
        self.p_title.setText(T("图层：%s") % L["name"])
        self.p_info.setText(T("%d 个形状，不透明度 %d%%。新画的形状会放进这个图层。") % (len(L["shapes"]), round(L.get("opacity", 100))))
        self.l_name.setText(L["name"])
        self.l_name.setModified(False)
        self.l_opacity.setValue(int(round(L.get("opacity", 100))))
        self.l_clip.clear()
        self.l_clip.addItem(T("（不剪切）"), None)
        for li, L2, s in core.iter_shapes(self.doc):
            if li != self.cur_layer:
                self.l_clip.addItem("%s / %s" % (L2["name"], s["name"]), s["id"])
        i = self.l_clip.findData(L.get("clip"))
        self.l_clip.setCurrentIndex(max(0, i))
        self._building = False

    def tree_changed(self, item, col):
        if self._building:
            return
        kind, v = item.data(0, Qt.UserRole)
        vis = item.checkState(3) == Qt.Checked
        lock = item.checkState(4) == Qt.Checked
        if kind == "layer":
            L = self.doc["layers"][v]
            name = item.text(0).split(T("（剪切到 %s）").split("%s")[0])[0].strip() or L["name"]      # the clip note is display only
            if vis != L.get("visible", True) or lock != bool(L.get("locked")) or name != L["name"]:
                QTimer.singleShot(0, lambda: self.change(lambda: L.update(visible=vis, locked=lock, name=name)))
        else:
            _, s = core.find_shape(self.doc, v)
            if s is None:
                return
            name = item.text(0).strip() or s["name"]
            if vis != s.get("visible", True) or lock != bool(s.get("locked")) or name != s["name"]:
                QTimer.singleShot(0, lambda: self.change(lambda: s.update(visible=vis, locked=lock, name=name)))

    def tree_menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None:
            return
        kind, v = it.data(0, Qt.UserRole)
        if kind == "shape" and v not in self.sel:
            self.set_sel([v])
            self.selection_changed()
        m = QMenu(self)
        if kind == "shape":
            sub = m.addMenu(T("移到图层"))
            self.fill_move_menu(sub)
            m.addAction(T("复制"), self.copy)
            m.addAction(T("删除"), self.delete)
        else:
            m.addAction(T("新建图层"), self.add_layer)
            m.addAction(T("删除图层"), self.delete_tree_item)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def fill_move_menu(self, menu):
        menu.clear()
        for li in reversed(range(len(self.doc["layers"]))):
            a = menu.addAction(self.doc["layers"][li]["name"])
            a.triggered.connect(lambda checked=False, k=li: self.move_to_layer(k))
        menu.setEnabled(bool(self.sel))

    def move_to_layer(self, li):
        ids = [i for i in self.sel if self.shape_editable(i)]
        if not ids:
            return

        def do():
            for sid in ids:
                s = core.remove_shape(self.doc, sid)
                if s is not None:
                    self.doc["layers"][li]["shapes"].append(s)
            self.cur_layer = li
        self.change(do)

    def add_layer(self):
        def do():
            n = len(self.doc["layers"]) + 1
            self.doc["layers"].insert(self.cur_layer + 1, core.new_layer(T("图层 %d") % n))
            self.cur_layer += 1
        self.set_sel([])
        self.change(do)

    def delete_tree_item(self):
        if self.sel:
            self.delete()
            return
        if len(self.doc["layers"]) <= 1:
            QMessageBox.information(self, APP, T("至少要保留一个图层。"))
            return
        L = self.doc["layers"][self.cur_layer]
        if L["shapes"] and QMessageBox.question(self, APP, T("删除图层“%s”和里面的 %d 个形状？") % (L["name"], len(L["shapes"]))) != QMessageBox.Yes:
            return

        def do():
            ids = {s["id"] for s in L["shapes"]}
            del self.doc["layers"][self.cur_layer]
            for L2 in self.doc["layers"]:
                if L2.get("clip") in ids:
                    L2["clip"] = None
            self.cur_layer = max(0, self.cur_layer - 1)
        self.change(do)

    def layer_name_entered(self):
        if self._building or not self.l_name.isModified():
            return
        self.l_name.setModified(False)
        L = self.doc["layers"][self.cur_layer]
        t = self.l_name.text().strip()
        if t and t != L["name"]:
            self.change(lambda: L.__setitem__("name", t))
            self.show_layer_props()

    def layer_opacity_live(self, v):
        if self._building:
            return
        self.live_begin()
        self.doc["layers"][self.cur_layer]["opacity"] = float(v)
        self.redraw()

    def layer_clip_changed(self, i):
        if self._building:
            return
        L = self.doc["layers"][self.cur_layer]
        cid = self.l_clip.itemData(i)
        self.change(lambda: L.__setitem__("clip", cid))
        self.show_layer_props()

    def arrange(self, how):
        ids = [i for i in self.sel if self.shape_editable(i)]
        if not ids:
            if self.sel:
                return
            li = self.cur_layer
            j = li + (1 if how in ("up", "top") else -1)
            if 0 <= j < len(self.doc["layers"]):
                def do():
                    Ls = self.doc["layers"]
                    Ls[li], Ls[j] = Ls[j], Ls[li]
                    self.cur_layer = j
                self.change(do)
            return

        def do():
            by_layer = {}
            for sid in ids:
                by_layer.setdefault(core.layer_of(self.doc, sid), set()).add(sid)
            for li, chosen in by_layer.items():
                shapes = self.doc["layers"][li]["shapes"]
                if how == "top":
                    shapes[:] = [s for s in shapes if s["id"] not in chosen] + [s for s in shapes if s["id"] in chosen]
                elif how == "bottom":
                    shapes[:] = [s for s in shapes if s["id"] in chosen] + [s for s in shapes if s["id"] not in chosen]
                elif how == "up":
                    for k in range(len(shapes) - 2, -1, -1):
                        if shapes[k]["id"] in chosen and shapes[k + 1]["id"] not in chosen:
                            shapes[k], shapes[k + 1] = shapes[k + 1], shapes[k]
                else:
                    for k in range(1, len(shapes)):
                        if shapes[k]["id"] in chosen and shapes[k - 1]["id"] not in chosen:
                            shapes[k], shapes[k - 1] = shapes[k - 1], shapes[k]
        self.change(do)

    # ------------------------------------------------------------ edit commands
    def delete(self):
        if self.pen_id is not None:
            self.pen_backspace()
            return
        if self.tool == "direct" and self.node_sel and self.delete_nodes():
            return
        if self.stack.currentIndex() == 1 and not self.sel:
            self.delete_tree_item()
            return
        if self.sel_ref is not None and not self.sel:
            self.delete_reference()
            return
        ids = [i for i in self.sel if self.shape_editable(i)]
        if not ids:
            return

        def do():
            for i in ids:
                core.remove_shape(self.doc, i)
        self.set_sel([])
        self.set_edit(None)
        self.change(do)

    def copy(self):
        self.clipboard = [copy.deepcopy(s) for s in self.targets()]

    def cut(self):
        self.copy()
        self.delete()

    def paste(self, in_place):
        if not self.clipboard:
            return
        if not self.layer_editable(self.cur_layer):
            QMessageBox.information(self, APP, T("当前图层隐藏或锁定了，换一个图层再粘贴。"))
            return
        new_ids = []

        def do():
            for s0 in self.clipboard:
                s = copy.deepcopy(s0)
                s["id"] = core.new_id(self.doc)
                if not in_place:
                    core.transform_shape(s, QTransform().translate(0.2, 0.2))
                self.doc["layers"][self.cur_layer]["shapes"].append(s)
                new_ids.append(s["id"])
        self.change(do)
        self.set_sel(new_ids)
        self.selection_changed()

    def select_all(self):
        self.set_sel([s["id"] for li, L, s in core.iter_shapes(self.doc) if self.shape_editable(s["id"])])
        self.selection_changed()

    def deselect(self):
        self.set_sel([])
        self.sel_ref = None
        self.set_edit(None)
        self.selection_changed()

    def nudge(self, dx, dy):
        if self.tool == "direct" and self.node_sel:
            s = self.edit_target()
            if s is None or s["type"] != "path" or not self.shape_editable(s["id"]):
                return
            chosen = list(self.node_sel)

            def do():
                for pi, ni in chosen:
                    if pi < len(s["paths"]) and ni < len(s["paths"][pi]["nodes"]):
                        n = s["paths"][pi]["nodes"][ni]
                        n[:] = [n[0] + dx, n[1] + dy, n[2] + dx, n[3] + dy, n[4] + dx, n[5] + dy]
            self.change(do)
            return
        box = self.selection_box()
        if box is None:
            return
        op = self.start_transform("move", QPointF(), box)
        self.apply_transform_from(op, QTransform().translate(dx, dy))
        self.commit()
        self.refresh_all()

    def flip(self, horizontal):
        box = self.selection_box()
        if box is None:
            return
        c = box.center()
        t = QTransform().translate(c.x(), c.y()).scale(-1 if horizontal else 1, 1 if horizontal else -1).translate(-c.x(), -c.y())
        op = self.start_transform("move", QPointF(), box)
        self.apply_transform_from(op, t)
        self.commit()
        self.refresh_all()

    # ------------------------------------------------------------ references
    IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".gif")

    def dropped_files(self, e):
        md = e.mimeData()
        if not md.hasUrls():
            return []
        out = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
        return [p for p in out if os.path.splitext(p)[1].lower() in self.IMAGE_EXT + (".svg", ".json", ".eyeset")]

    def dragEnterEvent(self, e):
        if self.dropped_files(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        paths = self.dropped_files(e)
        if not paths:
            e.ignore()
            return
        e.acceptProposedAction()
        # finish the drop first (Explorer waits for it), then import / ask questions
        QTimer.singleShot(0, lambda: self.handle_dropped(paths))

    def handle_dropped(self, paths):
        self.activateWindow()
        self.raise_()
        sets = [p for p in paths if p.lower().endswith(".eyeset")]
        if sets:
            if self.maybe_save():
                self.open_path(sets[0])
            return
        # an EyeDecal design (SVG with our data, or an old .json) opens; pictures and plain SVGs become references
        designs = [p for p in paths if p.lower().endswith(".json") or (p.lower().endswith(".svg") and core.has_metadata(p))]
        refs = [p for p in paths if p not in designs]
        if designs and not refs:
            if self.maybe_save():
                self.open_path(designs[0])
            return
        added = [r for r in (self.add_reference(p) for p in refs) if r]
        if added:
            self.st_tip.setText(T("拖入了 %d 张参考图") % len(added))

    def import_reference(self):
        paths, _ = QFileDialog.getOpenFileNames(self, T("导入参考图（可多选：立绘、模型照片…）"), self.prefs.get("ref_dir", self.prefs.last_dir()),
                                                T("图片 (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.svg)"))
        if paths:
            self.prefs.set("ref_dir", os.path.dirname(paths[0]))
        for p in paths:
            self.add_reference(p)

    def add_reference(self, p):
        img = self.ref_image(p)
        if img.isNull():
            self._img_cache.pop(p, None)
            QMessageBox.warning(self, APP, T("读不了这张图：") + p)
            return None
        d = self.doc
        s = min(d["width"] / img.width(), d["height"] / img.height())
        m = [s, 0, 0, s, (d["width"] - img.width() * s) / 2, (d["height"] - img.height() * s) / 2]
        r = {"name": os.path.splitext(os.path.basename(p))[0], "path": p, "matrix": m, "opacity": 1.0,
             "visible": True, "locked": False}
        self.change(lambda: d["references"].append(r))
        self.set_sel([], len(d["references"]) - 1)
        if len(d["references"]) >= 2:
            self.cmp_combo.setCurrentIndex(1)
            self.dock_compare.raise_()
        self.set_tool("select")
        self.selection_changed()
        return r

    def delete_reference(self):
        i = self.sel_ref
        if i is None:
            rows = self.ref_list.selectedIndexes()
            i = rows[0].row() if rows else None
        if i is None or not (0 <= i < len(self.doc["references"])):
            return
        self.sel_ref = None
        self.change(lambda: self.doc["references"].pop(i))

    def fit_reference(self):
        i = self.sel_ref
        if not self.ref_ok(i):
            return
        pm = self._ref_items[i].pixmap()
        w, h = pm.width(), pm.height()
        if w <= 0 or h <= 0:
            QMessageBox.information(self, APP, T("参考图文件找不到，无法适配。"))
            return
        d = self.doc
        s = min(d["width"] / w, d["height"] / h)
        m = [s, 0, 0, s, (d["width"] - w * s) / 2, (d["height"] - h * s) / 2]
        self.change(lambda: self.doc["references"][i].__setitem__("matrix", m))

    def ref_list_selected(self):
        if self._building:
            return
        rows = self.ref_list.selectedIndexes()
        if not rows:
            return
        self.end_pen()
        self.set_sel([], rows[0].row())
        if self.tool not in ("select", "pick"):
            self.set_tool("select")
        self.selection_changed()

    def ref_list_changed(self, item):
        if self._building:
            return
        i = self.ref_list.row(item)
        vis = item.checkState() == Qt.Checked
        r = self.doc["references"][i]
        if vis != r.get("visible", True):
            QTimer.singleShot(0, lambda: self.change(lambda: r.__setitem__("visible", vis)))

    def ref_name_entered(self):
        if self._building or self.sel_ref is None or not self.r_name.isModified():
            return
        self.r_name.setModified(False)
        r = self.doc["references"][self.sel_ref]
        t = self.r_name.text().strip()
        if t and t != r["name"]:
            self.change(lambda: r.__setitem__("name", t))

    def ref_opacity_live(self, v):
        if self._building or not self.ref_ok(self.sel_ref):
            return
        self.live_begin()
        self.doc["references"][self.sel_ref]["opacity"] = v / 100.0
        self.sync_ref_items()

    def ref_lock_toggled(self, on):
        if self._building or not self.ref_ok(self.sel_ref):
            return
        i = self.sel_ref
        self.change(lambda: self.doc["references"][i].__setitem__("locked", on))

    def show_ref_in_compare(self):
        if self.ref_ok(self.sel_ref):
            self.cmp_combo.setCurrentIndex(self.sel_ref + 1)
            self.dock_compare.raise_()

    def compare_changed(self, idx):
        if idx <= 0 or idx - 1 >= len(self.doc["references"]):
            self.cmp_view.show_image(None)
        else:
            self.cmp_view.show_image(self.doc["references"][idx - 1]["path"])

    # ------------------------------------------------------------ files
    def maybe_save(self):
        if self.setc is not None:
            return self.setc.maybe_close()
        self.end_pen()
        self.live_end()
        if not self.dirty:
            return True
        r = QMessageBox.question(self, APP, T("当前文件有改动，要先保存吗？"),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save_doc()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        if self.maybe_save():
            if self.setc is not None:
                self.setc.drop()
            self.prefs.set("geometry", self.saveGeometry())
            self.prefs.set("window_state", self.saveState())
            self.autosave.clear()
            e.accept()
        else:
            e.ignore()

    def new_doc(self):
        if not self.maybe_save():
            return
        dlg = NewDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        self.doc = core.load_template() if dlg.tpl.isChecked() else core.new_doc(dlg.w.value(), dlg.h.value())
        self.reset_after_open(None)

    def reset_after_open(self, path):
        if self.setc is not None:          # a single design replaces the open set
            self.setc.drop()
        self.path = path
        self.dirty = False
        self.pen_id = None
        self._snap, self._depth, self._live = None, 0, False
        self.set_sel([])
        self.sel_ref = None
        self.set_edit(None)
        self.cur_layer = len(self.doc["layers"]) - 1
        self.undo_stack, self.redo_stack = [], []
        self.autosave.clear()
        missing = [r["path"] for r in self.doc["references"] if not os.path.exists(r["path"])]
        self.refresh_all()
        QTimer.singleShot(0, self.fit_view)
        if missing:
            QMessageBox.warning(self, APP, T("这些参考图找不到了（被移动或删除）：\n") + "\n".join(missing))

    def open_doc(self):
        if not self.maybe_save():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("打开"), self.prefs.last_dir(), T("眼贴设计 SVG (*.svg);;眉眼套件 (*.eyeset);;旧版设计文件 (*.json);;所有文件 (*.*)"))
        if p:
            self.prefs.remember_dir(p)
            self.open_path(p)

    def open_set_dialog(self):
        if not self.maybe_save():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("打开眉眼套件"), self.prefs.last_dir(), T("眉眼套件 (*.eyeset)"))
        if p:
            self.prefs.remember_dir(p)
            self.open_path(p)

    def open_path(self, p):
        if p.lower().endswith(".eyeset"):
            return set_ui.open_set(self, p)
        if p.lower().endswith(".svg") and not core.has_metadata(p):
            if QMessageBox.question(self, APP, T("这个 SVG 不是眼贴设计器保存的，没有可编辑数据。\n要把它作为参考图导入到当前文件吗？")) == QMessageBox.Yes:
                self.add_reference(p)
            return False
        try:
            d = core.load(p)
        except Exception as e:
            QMessageBox.warning(self, APP, T("打开失败：%s") % e)
            return False
        self.doc = d
        self.reset_after_open(p if p.lower().endswith(".svg") else None)
        if p.lower().endswith(".svg"):
            self.prefs.add_recent(p)
        return True

    def save_doc(self, ask=False):
        if self.setc is not None:
            return self.setc.save(ask)
        self.end_pen()
        self.live_end()
        p = self.path
        if ask or not p:
            start = p or os.path.join(self.prefs.last_dir(), T("眼贴.svg"))
            filters = [T("眼贴设计 SVG：普通矢量图，能直接看图，也能用本软件再打开编辑 (*.svg)"),
                       T("PNG 图片（只导出图片，不能再编辑）(*.png)"), T("PDF（矢量，真实尺寸）(*.pdf)")]
            p, chosen = QFileDialog.getSaveFileName(self, T("保存"), start, ";;".join(filters))
            if not p:
                return False
            self.prefs.remember_dir(p)
            ext = os.path.splitext(p)[1].lower()
            by_filter = "png" if "*.png" in (chosen or "") else ("pdf" if "*.pdf" in (chosen or "") else "svg")
            if ext in (".png", ".pdf") or (ext != ".svg" and by_filter != "svg"):
                kind = ext[1:] if ext in (".png", ".pdf") else by_filter
                if ext != "." + kind:
                    p += "." + kind
                self.do_export(kind, p, dict({"dpi": 1200, "bleed": 0.0, "mirror": False, "under": False}, **self.export_opts))
                self.st_tip.setText(T("已导出图片：%s。要能再编辑，请另存为 SVG。") % p)
                QMessageBox.information(self, APP, T("已导出为 %s：\n%s\n\n这种文件不能再编辑；要保留可编辑的设计，请再“另存为 SVG”。") % (kind.upper(), p))
                return True
            if not p.lower().endswith(".svg"):
                p += ".svg"
        try:
            core.save(self.doc, p)
        except Exception as e:
            QMessageBox.warning(self, APP, T("保存失败：%s") % e)
            return False
        self.path = p
        self.dirty = False
        self.autosave.clear()
        self.prefs.add_recent(p)
        self.update_title()
        self.st_tip.setText(T("已保存：%s（SVG 矢量图，Illustrator、浏览器都能打开）") % p)
        return True

    def doc_settings(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(T("文档设置"))
        f = QFormLayout(dlg)
        w = QDoubleSpinBox()
        w.setRange(1, 500)
        w.setDecimals(3)
        w.setSuffix(" mm")
        w.setValue(self.doc["width"])
        h = QDoubleSpinBox()
        h.setRange(1, 500)
        h.setDecimals(3)
        h.setSuffix(" mm")
        h.setValue(self.doc["height"])
        sc = QCheckBox(T("图形和参考图按宽度比例一起缩放"))
        sc.setChecked(True)
        f.addRow(T("画板宽度"), w)
        f.addRow(T("画板高度"), h)
        f.addRow(sc)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        k = w.value() / self.doc["width"]

        def do():
            if sc.isChecked() and abs(k - 1) > 1e-9:
                t = QTransform().scale(k, k)
                for _, _, s in core.iter_shapes(self.doc):
                    core.transform_shape(s, t)
                for r in self.doc["references"]:
                    r["matrix"] = core.matrix_of(core.qtransform(r["matrix"]) * t)
            self.doc["width"], self.doc["height"] = w.value(), h.value()
        self.change(do)
        QTimer.singleShot(0, self.fit_view)

    def export(self, kind):
        self.end_pen()
        self.live_end()
        last = dict(self.export_opts, profile=self.prefs.get("cmyk_profile", "") or "")
        dlg = ExportDialog(self, kind, self.doc, last)
        if dlg.exec() != QDialog.Accepted:
            return
        o = dlg.values()
        if "profile" in o:
            self.prefs.set("cmyk_profile", o["profile"])
        self.export_opts = {k: v for k, v in o.items() if k != "profile"}
        self.prefs.set_json("export_opts", self.export_opts)
        base = os.path.splitext(self.path)[0] if self.path else os.path.join(self.prefs.last_dir(), T("眼贴"))
        filt = {"png": T("PNG 图片 (*.png)"), "pdf": "PDF (*.pdf)", "svg": "SVG (*.svg)", "ai": "Illustrator (*.ai)",
                "jsx": T("Illustrator 脚本 (*.jsx)"), "cmyk": "PDF (*.pdf)"}[kind]
        suffix = {"svg": T("_导出"), "cmyk": "_CMYK"}.get(kind, "")
        ext = "pdf" if kind == "cmyk" else kind
        p, _ = QFileDialog.getSaveFileName(self, T("导出"), base + suffix + "." + ext, filt)
        if not p:
            return
        self.prefs.remember_dir(p)
        try:
            done = self.do_export(kind, p, o)
        except Exception as e:
            QMessageBox.warning(self, APP, T("导出失败：%s") % e)
            return
        self.st_tip.setText(T("已导出：") + T("；").join(done) + self.preflight_note(o))

    def preflight_note(self, o):
        try:
            items, _ = prepress.preflight(self.doc, o.get("choke", 0.03), o.get("skip_translucent", True))
        except Exception:
            return ""
        n = sum(1 for k, _ in items if k in ("warn", "error"))
        return (T("　印前检查：%d 条警告（文件 → 印前检查 看位置）") % n) if n else ""

    def show_preflight(self):
        if self.setc is not None:
            return set_ui.SetPreflightDialog(self.setc).exec()
        self.end_pen()
        self.live_end()
        o = self.export_opts
        PreflightDialog(self, self.doc, o.get("choke", 0.03), o.get("skip_translucent", True)).exec()

    def export_sheet(self):
        if self.setc is not None:
            return set_ui.export_dialog(self.setc)
        self.end_pen()
        self.live_end()
        last = self.prefs.get_json("sheet_opts", {}) or {}
        dlg = SheetDialog(self, last)
        if dlg.exec() != QDialog.Accepted:
            return
        o = dlg.values()
        self.prefs.set_json("sheet_opts", {k: v for k, v in o.items() if k != "scale_list"})
        base = os.path.splitext(self.path)[0] if self.path else os.path.join(self.prefs.last_dir(), T("眼贴"))
        p, _ = QFileDialog.getSaveFileName(self, T("导出"), base + T("_试贴整版") + ".pdf", "PDF (*.pdf)")
        if not p:
            return
        self.prefs.remember_dir(p)
        stem = os.path.splitext(p)[0]
        wp = stem + T("_White专色") + ".pdf"
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            title = os.path.splitext(os.path.basename(self.path))[0] if self.path else ""
            n = prepress.export_sheet(self.doc, p, wp, o["scale_list"], o["pairs"], o["other_mirrored"], o["choke"],
                                      o["skip_translucent"], title, o.get("cmyk_profile") or None)
        except Exception as e:
            QMessageBox.warning(self, APP, T("导出失败：%s") % e)
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.st_tip.setText(T("已导出试贴整版（%d 个眼贴）：") % n + p + T("；") + wp)

    def do_export(self, kind, p, o):
        stem = os.path.splitext(p)[0]
        done = [p]
        if kind == "png":
            core.export_png(self.doc, p, dpi=o["dpi"], mirror=o["mirror"], bleed=o["bleed"])
            if o["under"]:
                prepress.export_white_png(self.doc, stem + T("_白底.png"), dpi=o["dpi"], mirror=o["mirror"], bleed=o["bleed"],
                                          choke_mm=o.get("choke", 0.03), skip_translucent=o.get("skip_translucent", True))
                done.append(stem + T("_白底.png"))
        elif kind == "pdf":
            prepress.export_color_pdf(self.doc, p, mirror=o["mirror"], bleed=o["bleed"])
            if o["under"]:
                prepress.export_white_pdf(self.doc, stem + T("_白底.pdf"), mirror=o["mirror"], bleed=o["bleed"],
                                          choke_mm=o.get("choke", 0.03), skip_translucent=o.get("skip_translucent", True))
                done.append(stem + T("_白底.pdf"))
        elif kind == "cmyk":
            prepress.export_cmyk_pdf(self.doc, p, o["profile"], mirror=o["mirror"], bleed=o["bleed"])
            if o["under"]:
                prepress.export_white_pdf(self.doc, stem + T("_白底.pdf"), mirror=o["mirror"], bleed=o["bleed"],
                                          choke_mm=o.get("choke", 0.03), skip_translucent=o.get("skip_translucent", True))
                done.append(stem + T("_白底.pdf"))
        elif kind == "svg":
            core.export_svg(self.doc, p, mirror=o["mirror"])
        elif kind == "jsx":
            core.export_jsx(self.doc, p, mirror=o["mirror"])
        elif kind == "ai":
            core.export_ai(self.doc, p, mirror=o["mirror"])
        return done

    # ------------------------------------------------------------ view
    def fit_view(self):
        d = self.doc
        self.scene.setSceneRect(self.art.sync())
        self.view.fitInView(QRectF(-0.06 * d["width"], -0.08 * d["height"], 1.12 * d["width"], 1.16 * d["height"]), Qt.KeepAspectRatio)
        self.view.auto_fit = True                 # keep fitting on window / dock resizes until the user zooms or pans
        self.update_status()

    def actual_size(self):
        dpi = self.logicalDpiX() or 96
        cur = self.view.scale_px()
        self.view.scale((dpi / 25.4) / cur, (dpi / 25.4) / cur)
        self.view.auto_fit = False
        self.update_status()

    def toggle_board(self):
        self.white_board = not self.white_board
        self.view.resetCachedContent()
        self.view.viewport().update()

    def toggle_outline(self):
        self.outline_mode = self.act_outline.isChecked()
        self.redraw()

    def toggle_half(self):
        self.art_opacity = 0.5 if self.act_half.isChecked() else 1.0
        self.redraw()

    def switch_language(self, code):
        """Remember the choice; module-level texts are built at start-up, so the window reopens in a new process."""
        self.lang_actions[code].setChecked(True)
        if code == i18n.lang():
            return
        self.prefs.set("lang", code)
        key = "界面语言已切换，需要重新打开窗口才生效。现在重新打开吗？\n（当前文件会先提示保存）"
        msg = "\n\n".join(i18n.T_in(c, key) for c in dict.fromkeys((code, i18n.lang())))   # new language first
        if QMessageBox.question(self, APP, msg, QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        if not self.maybe_save():
            return
        self.dirty = False
        from PySide6.QtCore import QProcess
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv[:]
        args = [a for a in args if not os.path.exists(a) or a.endswith(".py")]
        cur = self.setc.prj.path if self.setc is not None else self.path
        if cur and os.path.exists(cur):
            args.append(cur)
        if QProcess.startDetached(sys.executable, args):
            self.close()

    def show_help(self):
        lines = [T("%s（%s）：%s") % (n, k, t) for _, n, k, t in TOOLS]
        lines += ["", T("X 交换填色描边；D 默认颜色；/ 当前色块设为无"),
                  T("Ctrl+Z 撤销（钢笔画到一半时撤上一个点），Ctrl+Y 重做；Ctrl+C/V 复制粘贴，Ctrl+Shift+V 原位粘贴；Delete 删除"),
                  T("方向键微移 0.01 mm，Shift+方向键 0.1 mm；Ctrl+] / Ctrl+[ 前移/后移一层；Esc 取消选择"),
                  T("Ctrl+0 适合窗口；Ctrl+1 实际大小；滚轮缩放，Shift+滚轮左右滚动；空格或中键拖动画面"),
                  T("视图 → 轮廓模式（Ctrl+Shift+Y）/ 图稿半透明：描摹时不挡参考图"),
                  T("Ctrl+S 保存为 SVG（普通矢量图，可再编辑）；另存为可直接选 PNG / PDF；文件 → 导出 还有 SVG / AI"),
                  T("Ctrl+Shift+K 印前检查（细线、碎块、细缝）；文件 → 导出 → 试贴整版 A4（彩色 + White 专色 PDF，95/100/105%）"),
                  T("文件 → 眉眼套件：四件（画面左眼 L、右眼 R、左眉 BL、右眉 BR）存成一个 .eyeset 工程；导入已展开的四片、单件替换、统一比例、整套试印")]
        HelpDialog(self, T("工具和快捷键"), "\n".join(lines)).exec()


class AppStyle(QProxyStyle):
    """Tapping Alt alone must not move keyboard focus to the menu bar: in this app Alt is the eyedropper /
    handle modifier (as in Photoshop and Illustrator). Alt+letter menu mnemonics still work."""

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_MenuBar_AltKeyNavigation:
            return 0
        return super().styleHint(hint, option, widget, returnData)


def setup_app(app):
    app.setStyle(AppStyle())
    # Japanese text drawn with a Chinese UI font (or the other way round) gets the wrong glyph shapes for shared kanji,
    # so prefer a native font for the interface language when the system font is for another script.
    from PySide6.QtGui import QFontDatabase
    want = {"ja": ("Yu Gothic UI", "Meiryo UI", "Meiryo", "MS UI Gothic"),
            "zh": ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei")}.get(i18n.lang(), ())
    have = set(QFontDatabase.families())
    fam = next((f for f in want if f in have), None)
    if fam and app.font().family() not in want:
        f = app.font()
        f.setFamilies([fam, app.font().family()])
        app.setFont(f)
    tr_dirs = [QLibraryInfo.path(QLibraryInfo.TranslationsPath)]
    try:
        import PySide6
        tr_dirs.append(os.path.join(os.path.dirname(PySide6.__file__), "translations"))
    except Exception:
        pass
    app._translators = []
    names = {"zh": ("qtbase_zh_CN", "qt_zh_CN"), "ja": ("qtbase_ja", "qt_ja")}.get(i18n.lang(), ())
    for name in names:          # Qt's own dialog buttons (Yes/No/Save/Cancel...) in the interface language
        for d in tr_dirs:
            t = QTranslator(app)
            if t.load(name, d):
                app.installTranslator(t)
                app._translators.append(t)
                break


def main():
    if "--export" in sys.argv:
        # 眼贴设计器.exe --export <in.svg|template> <out.png|pdf|svg|jsx|ai> [--mirror]   (no window)
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication(sys.argv)
        i = sys.argv.index("--export")
        src, out = sys.argv[i + 1], sys.argv[i + 2]
        doc = core.load_template() if src == "template" else core.load(src)
        kind = os.path.splitext(out)[1].lower().lstrip(".")
        mirror = "--mirror" in sys.argv
        {"png": lambda: core.export_png(doc, out, mirror=mirror), "pdf": lambda: core.export_pdf(doc, out, mirror=mirror),
         "svg": lambda: core.export_svg(doc, out, mirror=mirror), "jsx": lambda: core.export_jsx(doc, out, mirror=mirror),
         "ai": lambda: core.export_ai(doc, out, mirror=mirror)}[kind]()
        print("exported", out, os.path.getsize(out) if os.path.exists(out) else "MISSING")
        sys.exit(0 if os.path.exists(out) else 1)
    if "--job" in sys.argv:
        # background 3D job (unrolling / baking) started by the set window: 眼贴设计器.exe --job <job folder>
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication(sys.argv)
        from . import set_jobs
        res = set_jobs.run(sys.argv[sys.argv.index("--job") + 1])
        sys.exit(0 if res.get("status") == "ok" else 1)
    if "--selftest-set" in sys.argv:
        # 眼贴设计器.exe --selftest-set <folder with four PNGs> <output folder>   (no window)
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication(sys.argv)
        i = sys.argv.index("--selftest-set")
        ok = set_ui.selftest_set(sys.argv[i + 1], sys.argv[i + 2])
        sys.exit(0 if ok else 1)
    if "--selftest" in sys.argv:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication(sys.argv)
        out = sys.argv[sys.argv.index("--selftest") + 1]
        w = MainWindow()
        w.doc = core.load_template()
        done = w.do_export("png", out, {"dpi": 1200, "bleed": 0, "mirror": False, "under": False})
        stem = os.path.splitext(out)[0]
        core.save(w.doc, stem + ".svg")
        items, _ = prepress.preflight(w.doc)
        prepress.export_white_pdf(w.doc, stem + "_white.pdf")
        n = prepress.export_sheet(w.doc, stem + "_sheet.pdf", stem + "_sheet_white.pdf")
        print("selftest ok", done, "preflight", [k for k, _ in items], "sheet", n)
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    setup_app(app)
    w = MainWindow()
    w.show()
    hook = os.environ.get("EYEDECAL_TESTHOOK")
    if hook:
        from . import testhook
        testhook.install(w, hook)
    def start_up():
        restored = w.offer_recovery()
        if not restored and len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
            w.open_path(sys.argv[1])
    QTimer.singleShot(300, start_up)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
