"""M3 UI: export for Photoshop, import notes (proven placement or a confirmed manual one), comparison window with
synchronised zoom (all pictures in one scene), opacity slider, flick between two pictures, notes on / off."""
import os
import time

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QSlider, QVBoxLayout)

from . import review as RV
from . import set_project as SP
from .i18n import T

APP = T("眼贴设计器")


def _pix(arr):
    h, w = arr.shape[:2]
    return QPixmap.fromImage(QImage(np.ascontiguousarray(arr).tobytes(), w, h, w * 4, QImage.Format_RGBA8888).copy())


class ZoomView(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setRenderHint(QPainter.SmoothPixmapTransform, True)

    def fit(self):
        if self.scene():
            self.fitInView(self.scene().itemsBoundingRect(), Qt.KeepAspectRatio)

    def showEvent(self, e):
        super().showEvent(e)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.fit)

    def wheelEvent(self, e):
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        self.scale(f, f)


def export_for_ps(ctl):
    w = ctl.win
    base, _ = QFileDialog.getOpenFileName(w, T("选择要给 PS 批改的底图（渲染图、原画对照板等）"), w.prefs.last_dir(),
                                          T("图片 (*.png *.jpg *.jpeg)"))
    if not base:
        return None
    parent = QFileDialog.getExistingDirectory(w, T("导出到哪个文件夹（会新建一个批改文件夹）"), os.path.dirname(base))
    if not parent:
        return None
    out = os.path.join(parent, T("给PS批改_") + time.strftime("%Y%m%d-%H%M%S"))
    holder = {}
    ctl.set_change("", T("导出给 PS 批改"), lambda: holder.__setitem__("rec", RV.export_review(ctl.prj, base, out)))
    if "rec" in holder:
        QMessageBox.information(w, APP, T("已导出：%s\n\n在 PS 打开 base.png，新建透明图层画意见，不要裁切或缩放画布；"
                                          "画完隐藏底图，导出整画布 PNG（或直接保存 PSD），再回来“导入修改意见”。") % out)
    return holder.get("rec")


class NotesDialog(QDialog):
    """Shows notes over the base. When the placement is not proven the user moves / scales / rotates and confirms."""

    def __init__(self, parent, prj, rec, result):
        super().__init__(parent)
        self.setWindowTitle(T("导入修改意见"))
        self.prj, self.rec, self.res = prj, rec, result
        self.orig = result["notes"]
        lay = QVBoxLayout(self)
        if result["risks"]:
            lab = QLabel(T("有错位风险，确认位置后才会采用：\n") + "\n".join("· " + r for r in result["risks"]))
            lab.setStyleSheet("color:#a33")
        else:
            lab = QLabel(T("位置已核对（画布尺寸 / PSD 图层偏移与导出记录一致）。"))
        lab.setWordWrap(True)
        lay.addWidget(lab)
        self.view = ZoomView()
        self.scene = QGraphicsScene(self)
        self.view.setScene(self.scene)
        base = RV.load_rgba_np(prj.asset_path(rec["base"]["sha256"], rec["base"].get("ext", ".png")))
        self.shape = base.shape[:2]
        self.scene.addItem(QGraphicsPixmapItem(_pix(base)))
        self.notes_item = QGraphicsPixmapItem()
        self.scene.addItem(self.notes_item)
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.dx, self.dy, self.sc, self.rot = (QDoubleSpinBox() for _ in range(4))
        for sb, lo, hi, v, suf in ((self.dx, -5000, 5000, 0, " px"), (self.dy, -5000, 5000, 0, " px"),
                                   (self.sc, 0.05, 20, 1, " ×"), (self.rot, -180, 180, 0, " °")):
            sb.setRange(lo, hi)
            sb.setDecimals(2)
            sb.setValue(v)
            sb.setSuffix(suf)
            sb.valueChanged.connect(self.update_notes)
            sb.setEnabled(bool(result["risks"]))
        for text, sb in ((T("右移"), self.dx), (T("下移"), self.dy), (T("等比缩放"), self.sc), (T("旋转"), self.rot)):
            row.addWidget(QLabel(text))
            row.addWidget(sb)
        lay.addLayout(row)
        bb = QDialogButtonBox()
        self.ok = bb.addButton(T("确认放置并采用") if result["risks"] else T("采用"), QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(1100, 700)
        self.update_notes()

    def placed(self):
        if not self.res["risks"]:
            return self.orig
        return RV.place(self.orig, self.shape, self.dx.value(), self.dy.value(), self.sc.value(), self.rot.value())

    def update_notes(self):
        self.notes_item.setPixmap(_pix(self.placed()))

    def transform(self):
        return [self.dx.value(), self.dy.value(), self.sc.value(), self.rot.value()]


def import_notes(ctl):
    w = ctl.win
    reviews = ctl.prj.data.get("reviews", [])
    if not reviews:
        QMessageBox.information(w, APP, T("还没有导出过给 PS 批改的底图。先“导出给 PS 批改”。"))
        return None
    rec = reviews[-1]
    if len(reviews) > 1:
        from PySide6.QtWidgets import QInputDialog
        names = ["%s  %s" % (r["id"], r.get("time", "")) for r in reviews]
        s, ok = QInputDialog.getItem(w, APP, T("这份意见对应哪一次导出？"), names, len(names) - 1, False)
        if not ok:
            return None
        rec = reviews[names.index(s)]
    p, _ = QFileDialog.getOpenFileName(w, T("选择修改意见（整画布透明 PNG，或 8 位 RGB 的 PSD）"), w.prefs.last_dir(),
                                       T("修改意见 (*.png *.psd)"))
    if not p:
        return None
    try:
        res = RV.import_notes(ctl.prj, rec, p)
    except (RV.PsdError, SP.SetError) as e:
        QMessageBox.warning(w, APP, str(e))
        return None
    dlg = NotesDialog(w, ctl.prj, rec, res)
    if dlg.exec() != QDialog.Accepted:
        return None
    res = dict(res, notes=dlg.placed())
    idx = reviews.index(rec)
    ctl.set_change("", T("导入修改意见"), lambda: RV.accept_notes(ctl.prj, ctl.prj.data["reviews"][idx], res, dlg.transform()))
    w.st_tip.setText(T("已导入修改意见（%s）。打开“对照”查看；批注不会进入印刷图。") % os.path.basename(p))
    return res


def add_compare(ctl):
    w = ctl.win
    paths, _ = QFileDialog.getOpenFileNames(w, T("添加对照图（原画、上版、当前预览、成品回贴…）"), w.prefs.last_dir(),
                                            T("图片 (*.png *.jpg *.jpeg)"))
    if not paths:
        return

    def do():
        for p in paths:
            sha, ext = ctl.prj.add_asset_file(p)
            ctl.prj.data["extras"]["cmp:" + sha[:12]] = {"sha256": sha, "ext": ext, "kind": "compare",
                                                         "label": os.path.splitext(os.path.basename(p))[0]}
    ctl.set_change("", T("添加对照图"), do)


class CompareDialog(QDialog):
    """All pictures share one scene: zoom and pan are always in step. Pictures of a different size are shown side by
    side (marked as not aligned) instead of being stretched onto each other."""

    def __init__(self, ctl):
        super().__init__(ctl.win)
        self.setWindowTitle(T("对照（原画 / 上版 / PS 修改 / 当前预览 / 成品回贴）"))
        self.ctl = ctl
        prj = ctl.prj
        self.items = []                          # (label, array, is_notes)
        for r in prj.data.get("reviews", []):
            self.items.append((T("批改底图 %s") % r["id"], RV.load_rgba_np(prj.asset_path(r["base"]["sha256"], r["base"].get("ext", ".png"))), False))
            if r.get("notes"):
                self.items.append((T("PS 修改意见 %s") % r["id"], RV.load_rgba_np(prj.asset_path(r["notes"]["sha256"], r["notes"]["ext"])), True))
        for k, e in prj.data.get("extras", {}).items():
            if isinstance(e, dict) and e.get("kind") in ("compare", "render"):
                f = prj.asset_path(e["sha256"], e["ext"])
                if f:
                    self.items.append((e.get("label", k), RV.load_rgba_np(f), False))
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.a, self.b = QComboBox(), QComboBox()
        for c in (self.a, self.b):
            c.addItems([lab for lab, _, _ in self.items])
            c.currentIndexChanged.connect(self.rebuild)
        if len(self.items) > 1:
            self.b.setCurrentIndex(1)
        row.addWidget(QLabel(T("下层")))
        row.addWidget(self.a, 1)
        row.addWidget(QLabel(T("上层")))
        row.addWidget(self.b, 1)
        self.op = QSlider(Qt.Horizontal)
        self.op.setRange(0, 100)
        self.op.setValue(100)
        self.op.valueChanged.connect(self.set_opacity)
        row.addWidget(QLabel(T("上层透明度")))
        row.addWidget(self.op)
        fl = QPushButton(T("闪切"))
        fl.setToolTip(T("上层显示 / 隐藏来回切换"))
        fl.clicked.connect(lambda: self.top.setVisible(not self.top.isVisible()) if self.top else None)
        row.addWidget(fl)
        lay.addLayout(row)
        self.note = QLabel()
        self.note.setStyleSheet("color:#a33")
        lay.addWidget(self.note)
        self.view = ZoomView()
        self.scene = QGraphicsScene(self)
        self.view.setScene(self.scene)
        lay.addWidget(self.view, 1)
        self.top = None
        self.resize(1200, 760)
        self.rebuild()

    def rebuild(self):
        if not hasattr(self, "scene"):
            return                               # combo set up before the view exists
        self.scene.clear()
        self.top = None
        if not self.items:
            self.note.setText(T("还没有对照图：先导出给 PS 批改，或“添加对照图”。"))
            return
        _, A, _ = self.items[self.a.currentIndex()]
        _, B, _ = self.items[self.b.currentIndex()]
        self.scene.addItem(QGraphicsPixmapItem(_pix(A)))
        self.top = QGraphicsPixmapItem(_pix(B))
        if A.shape[:2] != B.shape[:2]:
            self.top.setPos(A.shape[1] + 20, 0)
            self.note.setText(T("两张图尺寸不同，没有共同机位记录：并排显示，不叠加（人工对照）。"))
        else:
            self.note.setText("")
        self.scene.addItem(self.top)
        self.set_opacity(self.op.value())

    def set_opacity(self, v):
        if self.top:
            self.top.setOpacity(v / 100.0)


def add_buttons(panel):
    ctl = panel.ctl
    row = QHBoxLayout()
    for text, fn, tip in ((T("导出给 PS 批改…"), lambda: export_for_ps(ctl), T("导出无文字底图 + 同尺寸透明 notes.png + 记录")),
                          (T("导入修改意见…"), lambda: import_notes(ctl), T("PS 导出的整画布透明 PNG，或 PSD（按图层原位置）")),
                          (T("对照…"), lambda: CompareDialog(ctl).exec(), T("原画、上版、PS 修改、预览、回贴：同步缩放、透明度、闪切"))):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.clicked.connect(fn)
        row.addWidget(b)
    panel.extra.addLayout(row)
    b = QPushButton(T("添加对照图…"))
    b.clicked.connect(lambda: add_compare(ctl))
    panel.extra.addWidget(b)
