"""Eye/brow set mode in the main window: the "眉眼套件" dock, part switching on the shared canvas, one undo history
across parts, set save / open / recovery, import of four already-unrolled PNGs, set prepress and export.

The single-design editor is reused as is: an editable part (eye-svg) is edited on the canvas with its own document
snapshots; a printed PNG part is shown on the canvas as a locked picture at its true size and can be replaced but not
edited as vectors. Old single-design files, menus and exports are untouched when no set is open."""
import copy
import json
import os
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDockWidget, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QRadioButton, QScrollArea, QSpinBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import core, prefs
from . import set_project as SP
from .i18n import T

APP = T("眼贴设计器")


def _role_text(p):
    if not p:
        return ""
    return {"flat": T("已展开成品"), "design": T("设计稿")}.get(p.get("role"), p.get("role", ""))


def _thumb(path, size=72):
    img = QImage(path)
    pm = QPixmap(size, size)
    pm.fill(QColor("#8c8c8c"))
    if not img.isNull():
        p = QPainter(pm)
        s = img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawImage((size - s.width()) // 2, (size - s.height()) // 2, s)
        p.end()
    return QIcon(pm)


# ======================================================================= controller
class SetController:
    def __init__(self, win, prj):
        self.win = win
        self.prj = prj
        self.hist = SP.SetHistory()
        self.cur = None
        self.docs = {}                 # editable parts being edited: pid -> doc
        self.doc_base = {}             # pid -> json of the doc as stored in the manifest asset
        self.stacks = {}               # pid -> (undo list, redo list) of document snapshots
        self.doc_sha = {}              # pid -> manifest asset hash the live document belongs to
        self.parked = {}               # (pid, asset hash) -> (doc, stacks, base) while a slot holds something else
        self.dirty = False
        self.view_readonly = False
        self.autosave = SP.SetAutosave(prefs.autosave_dir())
        self.dock = None
        self.panel = None

    # ---------------------------------------------------------------- attach / detach
    def attach(self):
        w = self.win
        w.setc = self
        self.dock = QDockWidget(T("眉眼套件"), w)
        self.dock.setObjectName("eyeset")
        self.panel = SetPanel(self)
        sc = QScrollArea()
        sc.setWidget(self.panel)
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.dock.setWidget(sc)
        w.addDockWidget(Qt.LeftDockWidgetArea, self.dock)
        try:
            w.tabifyDockWidget(w._docks[0], self.dock)      # share the space of the Layers panel, set tab in front
        except Exception:
            pass
        self.dock.show()
        self.dock.raise_()
        first = next((k for k in SP.PART_IDS if self.prj.data["parts"].get(k)), "L")
        self.show_part(first)
        self.refresh()

    def drop(self):
        """Leave set mode without touching the canvas document (the caller sets a new one)."""
        w = self.win
        self.prj.release_lock()
        self.autosave.clear(self.prj)
        if self.dock is not None:
            w.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        self.panel = None
        if w.setc is self:
            w.setc = None

    def detach(self):
        w = self.win
        self.drop()
        w.doc = core.new_doc()
        w.reset_after_open(None)

    # ---------------------------------------------------------------- showing a part on the canvas
    def pseudo_doc(self, pid):
        p = self.prj.data["parts"].get(pid)
        if not p:
            d = core.new_doc(8.0, 6.4)
            d["layers"][0]["locked"] = True
            return d
        d = core.new_doc(p["mm"][0], p["mm"][1])
        d["layers"][0]["locked"] = True
        d["layers"][0]["name"] = T("成品 PNG（只读）")
        f = self.prj.part_file(pid)
        sx, sy = p["mm"][0] / p["px"][0], p["mm"][1] / p["px"][1]
        d["references"].append({"name": "%s %s" % (pid, p.get("name") or ""), "path": f, "matrix": [sx, 0, 0, sy, 0, 0],
                                "opacity": 1.0, "visible": True, "locked": True})
        return d

    def store_stacks(self):
        if self.cur in self.docs:
            w = self.win
            self.docs[self.cur] = w.doc
            self.stacks[self.cur] = (w.undo_stack, w.redo_stack)

    def show_part(self, pid):
        """Switch the canvas to a part. Ends the pen and live edits first; switching is not an edit."""
        w = self.win
        w.end_pen()
        w.live_end()
        self.store_stacks()
        self.cur = pid
        p = self.prj.data["parts"].get(pid)
        if p and p["type"] == "eye-svg":
            if pid not in self.docs:
                back = self.parked.pop((pid, p["sha256"]), None)
                if back:
                    self.docs[pid], self.stacks[pid], self.doc_base[pid] = back
                else:
                    d = self.prj.load_doc(pid)
                    self.docs[pid] = d
                    self.doc_base[pid] = json.dumps(d, sort_keys=True)
                self.doc_sha[pid] = p["sha256"]
            w.doc = self.docs[pid]
            w.undo_stack, w.redo_stack = self.stacks.get(pid, ([], []))
            self.view_readonly = False
        else:
            w.doc = self.pseudo_doc(pid)
            w.undo_stack, w.redo_stack = [], []
            self.view_readonly = True
        w._snap, w._depth, w._live = None, 0, False
        w.pen_id = None
        w.set_sel([])
        w.sel_ref = None
        w.set_edit(None)
        w.cur_layer = len(w.doc["layers"]) - 1
        w.refresh_all()
        QTimer.singleShot(0, w.fit_view)
        if self.panel:
            self.panel.select(pid)
        w.st_tip.setText(T("正在看：%s（%s）") % (SP.part_label(pid), _role_text(p) or T("缺件")) +
                         (T("　成品 PNG 只读，可在套件面板替换") if self.view_readonly and p else ""))

    def refuse_edit(self):
        self.win.st_tip.setText(T("这是已展开的成品 PNG，不能当矢量编辑。要改图请在套件面板“替换”，或在 PS 改完再导入。"))

    # ---------------------------------------------------------------- edits and history
    def sync_docs(self):
        """Store edited part documents as new immutable assets (no history entry: the doc snapshots are the history)."""
        self.store_stacks()
        for pid, d in self.docs.items():
            j = json.dumps(d, sort_keys=True)
            if j != self.doc_base.get(pid):
                sha = self.prj.store_doc(d)
                part = self.prj.data["parts"][pid]
                part["sha256"] = sha
                part["mm"] = [d["width"], d["height"]]
                self.doc_base[pid] = j
                self.doc_sha[pid] = sha

    def set_change(self, pid, label, fn):
        if self.prj.readonly and getattr(self.prj, "future", False):
            QMessageBox.information(self.win, APP, T("这个套件是新版本格式，这里只读。"))
            return None
        self.sync_docs()
        try:
            out = SP.apply_set_change(self.prj, self.hist, pid, label, fn)
        except SP.SetError as e:
            QMessageBox.warning(self.win, APP, str(e))
            return None
        self.after_manifest_change()
        self.mark_dirty()
        return out

    def after_manifest_change(self):
        # editable parts whose asset changed underneath (undo of a replacement) are reloaded from the manifest
        for pid in list(self.docs):
            p = self.prj.data["parts"].get(pid)
            if not p or p["type"] != "eye-svg" or p["sha256"] != self.doc_sha.get(pid):
                self.parked[(pid, self.doc_sha.get(pid))] = (self.docs.pop(pid), self.stacks.pop(pid, ([], [])),
                                                             self.doc_base.pop(pid, None))
                self.doc_sha.pop(pid, None)
        cur = self.cur
        self.cur = None                   # do not store the stale view back
        self.show_part(cur or "L")
        self.refresh()

    def after_doc_commit(self):
        self.hist.push({"kind": "doc", "pid": self.cur})
        for pid, (u, r) in self.stacks.items():
            if pid != self.cur:
                r.clear()
        self.mark_dirty()

    def undo(self):
        w = self.win
        w.live_end()
        if not self.hist.can_undo():
            return
        e = self.hist.pop_undo()
        if e["kind"] == "doc":
            if self.cur != e["pid"]:
                self.show_part(e["pid"])
            if w.undo_stack:
                w.redo_stack.append(w.snapshot())
                w.doc = json.loads(w.undo_stack.pop())
                self.docs[self.cur] = w.doc
                w.after_doc_replaced()
            w.st_tip.setText(T("已撤销：%s 的编辑") % SP.part_label(e["pid"]))
        else:
            self.sync_docs()
            self.prj.restore(e["before"])
            self.after_manifest_change()
            if self.cur != e["pid"] and e["pid"] in SP.PART_IDS:
                self.show_part(e["pid"])
            w.st_tip.setText(T("已撤销：%s") % e.get("label", ""))
        self.mark_dirty()

    def redo(self):
        w = self.win
        w.end_pen()
        w.live_end()
        if not self.hist.can_redo():
            return
        e = self.hist.pop_redo()
        if e["kind"] == "doc":
            if self.cur != e["pid"]:
                self.show_part(e["pid"])
            if w.redo_stack:
                w.undo_stack.append(w.snapshot())
                w.doc = json.loads(w.redo_stack.pop())
                self.docs[self.cur] = w.doc
                w.after_doc_replaced()
        else:
            self.sync_docs()
            self.prj.restore(e["after"])
            self.after_manifest_change()
            if self.cur != e["pid"] and e["pid"] in SP.PART_IDS:
                self.show_part(e["pid"])
        self.mark_dirty()

    def mark_dirty(self, on=True):
        self.dirty = on
        self.win.dirty = on
        self.win.update_title()
        if self.panel:
            self.panel.refresh_header()

    def title(self):
        n = os.path.basename(self.prj.path) if self.prj.path else T("未命名套件")
        ro = T("（只读）") if self.prj.readonly else ""
        return "%s%s%s - %s" % (n, ro, " *" if self.dirty else "", APP)

    # ---------------------------------------------------------------- save / close
    def save(self, ask=False):
        w = self.win
        w.end_pen()
        w.live_end()
        p = self.prj.path
        if ask or not p or self.prj.readonly:
            start = p or os.path.join(w.prefs.last_dir(), T("眉眼套件"), T("眉眼套件") + SP.EXT)
            p, _ = QFileDialog.getSaveFileName(w, T("保存眉眼套件"), start, T("眉眼套件 (*.eyeset)"))
            if not p:
                return False
            if not p.lower().endswith(SP.EXT):
                p += SP.EXT
            w.prefs.remember_dir(p)
        try:
            self.sync_docs()
            self.prj.save(p)
        except (SP.SetError, OSError) as e:
            QMessageBox.warning(w, APP, T("保存失败（上一次保存的文件没有动）：%s") % e)
            return False
        for pid, d in self.docs.items():
            self.doc_base[pid] = json.dumps(d, sort_keys=True)
        self.autosave.clear(self.prj)
        w.prefs.add_recent(self.prj.path)
        self.mark_dirty(False)
        w.st_tip.setText(T("套件已保存：%s（修订 %d）") % (self.prj.path, self.prj.data["revision"]))
        return True

    def maybe_close(self):
        w = self.win
        w.end_pen()
        w.live_end()
        if not self.dirty:
            return True
        r = QMessageBox.question(w, APP, T("眉眼套件有改动，要先保存吗？"),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def autosave_tick(self):
        w = self.win
        if not self.dirty or w.pen_id is not None or w._depth:
            return
        try:
            self.store_stacks()
            if self.autosave.write(self.prj, {k: v for k, v in self.docs.items()
                                             if json.dumps(v, sort_keys=True) != self.doc_base.get(k)}):
                w.st_pos.setToolTip(T("套件自动保存于 %s") % time.strftime("%H:%M:%S"))
        except Exception:
            pass

    # ---------------------------------------------------------------- part actions
    def replace_part(self, pid):
        w = self.win
        p, _ = QFileDialog.getOpenFileName(w, T("替换 %s（已展开的透明 PNG）") % SP.part_label(pid),
                                           w.prefs.get("set_dir", w.prefs.last_dir()), T("PNG 图片 (*.png)"))
        if not p:
            return
        w.prefs.set("set_dir", os.path.dirname(p))
        self.put_png(pid, p)

    def put_png(self, pid, path, manual=None):
        w = self.win
        try:
            part, probs = SP.inspect_png(path, manual)
        except SP.SetError as e:
            QMessageBox.warning(w, APP, str(e))
            return False
        if part["mm"] is None:
            mm = ask_size(w, path, part)
            if not mm:
                return False
            manual = mm
        probs = self.set_change(pid, T("替换 %s") % SP.part_label(pid),
                                lambda: self.prj.set_png_part(pid, path, "flat", manual))
        if probs is None:
            return False
        warn = [t for lv, t in probs if lv == "warn"]
        if warn:
            QMessageBox.information(w, APP, "\n".join(warn))
        self.show_part(pid)
        return True

    def toggle_lock(self, pid):
        p = self.prj.data["parts"].get(pid)
        if p:
            on = not p.get("locked")
            self.set_change(pid, T("锁定") if on else T("解锁"), lambda: p.__setitem__("locked", on))

    def clear_part(self, pid):
        p = self.prj.data["parts"].get(pid)
        if not p:
            return
        if p.get("locked"):
            QMessageBox.information(self.win, APP, T("%s 已锁定，先解锁。") % SP.part_label(pid))
            return
        self.set_change(pid, T("移出 %s") % SP.part_label(pid), lambda: self.prj.clear_part(pid))

    def set_size(self, pid):
        p = self.prj.data["parts"].get(pid)
        if not p or p["type"] != "png":
            return
        mm = ask_size(self.win, p.get("name", pid), p)
        if mm:
            def do():
                p["mm"] = list(mm)
                p["mmSource"] = "manual"
            self.set_change(pid, T("改尺寸 %s") % SP.part_label(pid), do)

    def refresh(self):
        if self.panel:
            self.panel.refresh()
        self.win.update_title()

    def factor(self):
        return SP.scale_factor(self.prj.data["calibration"])


# ======================================================================= dialogs
def ask_size(parent, path, part):
    """Manual canvas size: one length, the other follows the pixel aspect ratio (locked)."""
    dlg = QDialog(parent)
    dlg.setWindowTitle(T("手填画布尺寸"))
    f = QFormLayout(dlg)
    pxw, pxh = part["px"]
    f.addRow(QLabel(T("%s：%d × %d 像素，没有可信的真实尺寸。填一个长度，另一个按比例算（保留透明边，不裁切）。")
                    % (os.path.basename(path), pxw, pxh)))
    which = QComboBox()
    which.addItems([T("宽度"), T("高度")])
    v = QDoubleSpinBox()
    v.setRange(0.1, 500)
    v.setDecimals(3)
    v.setSuffix(" mm")
    v.setValue((part.get("mm") or [8.0, 0])[0] or 8.0)
    out = QLabel()

    def upd():
        if which.currentIndex() == 0:
            out.setText("%.3f × %.3f mm" % (v.value(), v.value() * pxh / pxw))
        else:
            out.setText("%.3f × %.3f mm" % (v.value() * pxw / pxh, v.value()))
    which.currentIndexChanged.connect(upd)
    v.valueChanged.connect(upd)
    upd()
    f.addRow(which, v)
    f.addRow(T("画布"), out)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    f.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    if which.currentIndex() == 0:
        return (v.value(), v.value() * pxh / pxw)
    return (v.value() * pxw / pxh, v.value())


class ImportDialog(QDialog):
    """Assign PNG files to the four fixed slots. Names pre-fill; anything else is chosen by hand."""

    def __init__(self, parent, paths):
        super().__init__(parent)
        self.setWindowTitle(T("导入已展开的四片"))
        self.paths = list(paths)
        slots, unmatched, conflicts = SP.match_files(self.paths)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(T("左右以正对手办时看到的画面为准。按文件名预填了位置，其他请手选。\n"
                               "这些图会按原样排版（不会再展开）；没有头模映射时显示“可印，未绑定头模”。")))
        g = QGridLayout()
        self.combos = {}
        self.infos = {}
        for r, pid in enumerate(SP.PART_IDS):
            g.addWidget(QLabel("%s  %s" % (pid, SP.part_label(pid))), r, 0)
            c = QComboBox()
            c.addItem(T("（空着，存为草稿）"), "")
            for p in self.paths:
                c.addItem(os.path.basename(p), p)
            if pid in slots:
                c.setCurrentIndex(self.paths.index(slots[pid]) + 1)
            c.currentIndexChanged.connect(self.update_info)
            c.setMinimumContentsLength(22)
            g.addWidget(c, r, 1)
            info = QLabel()
            info.setWordWrap(True)
            g.addWidget(info, r, 2)
            self.combos[pid], self.infos[pid] = c, info
        g.setColumnStretch(2, 1)
        lay.addLayout(g)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:#a33")
        lay.addWidget(self.note)
        if conflicts:
            self.note.setText(T("有重名冲突，请手选：") + "；".join("%s: %s" % (pid, ", ".join(os.path.basename(p) for p in lst))
                                                       for pid, lst in conflicts))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(820, 300)
        self.update_info()

    def chosen(self):
        return {pid: c.currentData() for pid, c in self.combos.items() if c.currentData()}

    def update_info(self):
        ch = self.chosen()
        seen = {}
        msgs = []
        for pid, info in self.infos.items():
            p = ch.get(pid)
            if not p:
                info.setText(T("缺件"))
                continue
            try:
                part, probs = SP.inspect_png(p)
                vm = SP.visible_mm(dict(part, mm=part["mm"] or [0, 0]))
                txt = "%d×%d px" % tuple(part["px"])
                if part["mm"]:
                    txt += T("，画布 %.2f × %.2f mm，图案约 %.2f × %.2f mm") % (part["mm"][0], part["mm"][1], vm[0], vm[1])
                info.setText(txt + ("\n" + "\n".join(t for _, t in probs) if probs else ""))
            except SP.SetError as e:
                info.setText(str(e))
            h = SP.sha256_file(p)
            if h in seen:
                msgs.append(T("%s 和 %s 是同一张图。") % (SP.part_label(seen[h]), SP.part_label(pid)))
            seen[h] = pid
        same_file = [p for p in ch.values() if list(ch.values()).count(p) > 1]
        if same_file:
            msgs.append(T("同一个文件选在了两个位置。"))
        self.note.setText("\n".join(msgs))


class SetPreflightDialog(QDialog):
    """Findings per part and scale; a crumb can be kept ("保留此笔触"), recorded with hash, scale and settings."""

    def __init__(self, ctl):
        super().__init__(ctl.win)
        from . import set_print as P
        self.ctl, self.P = ctl, P
        self.setWindowTitle(T("套件印前检查"))
        lay = QVBoxLayout(self)
        o = ctl.prj.data["print"]
        lay.addWidget(QLabel(T("按每档最终尺寸检查：彩色 ≥ %.2f mm，白墨 ≥ %.2f mm（内缩 %.3f mm 后），独立小块 ≥ %.2f mm²。"
                               "不会自动修图、补洞或删点。") % (P.THIN_INK, P.THIN_WHITE, o["chokeMm"], P.CRUMB)))
        row = QHBoxLayout()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("级别"), T("部件"), T("比例"), T("说明")])
        self.tree.setColumnWidth(0, 60)
        self.tree.setColumnWidth(1, 80)
        self.tree.setColumnWidth(2, 50)
        self.tree.itemSelectionChanged.connect(self.show_sel)
        row.addWidget(self.tree, 3)
        self.pic = QLabel()
        self.pic.setMinimumSize(360, 300)
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setStyleSheet("background:#9a9a9a")
        row.addWidget(self.pic, 2)
        lay.addLayout(row, 1)
        brow = QHBoxLayout()
        self.keep = QPushButton(T("保留此笔触"))
        self.keep.setToolTip(T("确认这块小图案要保留（记录到工程：部件、图片哈希、比例和印前设置；改动后会重新提醒）"))
        self.keep.clicked.connect(self.keep_sel)
        brow.addWidget(self.keep)
        brow.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        brow.addWidget(bb)
        lay.addLayout(brow)
        self.resize(1100, 600)
        self.run()

    def run(self):
        c = self.ctl
        try:
            self.items = self.P.preflight_set(c.prj, c.factor(), c.prj.data["print"], c.docs)
        except SP.SetError as e:
            self.items = [{"level": "error", "kind": "x", "partId": "", "scalePct": None, "text": str(e), "box": None,
                           "key": "x", "acked": False}]
        self.tree.clear()
        icon = {"error": "⛔", "warn": "⚠", "info": "ℹ"}
        for f in self.items:
            it = QTreeWidgetItem([icon.get(f["level"], "") + (" ✔" if f.get("acked") else ""), f["partId"],
                                  "" if f["scalePct"] is None else "%g%%" % f["scalePct"],
                                  f["text"] + (T("（已确认保留）") if f.get("acked") else "")])
            it.setData(0, Qt.UserRole, f)
            it.setToolTip(3, f["text"])
            self.tree.addTopLevelItem(it)
        if not self.items:
            self.tree.addTopLevelItem(QTreeWidgetItem(["✔", "", "", T("没有发现问题。")]))

    def show_sel(self):
        it = self.tree.currentItem()
        f = it.data(0, Qt.UserRole) if it else None
        self.keep.setEnabled(bool(f and f["kind"] in ("crumb", "white_lost") and not f.get("acked")))
        if not f or not f.get("partId") or not self.ctl.prj.data["parts"].get(f["partId"]):
            self.pic.clear()
            return
        arr, mm, sha = self.P.part_pixels(self.ctl.prj, f["partId"], self.ctl.docs)
        h, w = arr.shape[:2]
        img = QImage(arr.tobytes(), w, h, w * 4, QImage.Format_RGBA8888).copy()
        box = f.get("box")
        if box:
            pad = max(40, (box[2] - box[0]), (box[3] - box[1]))
            x0, y0 = max(0, box[0] - pad), max(0, box[1] - pad)
            x1, y1 = min(w, box[2] + pad), min(h, box[3] + pad)
            crop = QImage(x1 - x0, y1 - y0, QImage.Format_ARGB32_Premultiplied)
            crop.fill(QColor("#9a9a9a"))
            p = QPainter(crop)
            p.drawImage(-x0, -y0, img)
            p.setPen(QColor(255, 140, 0))
            p.drawRect(box[0] - x0 - 2, box[1] - y0 - 2, box[2] - box[0] + 3, box[3] - box[1] + 3)
            p.end()
            img = crop
        self.pic.setPixmap(QPixmap.fromImage(img).scaled(self.pic.size(), Qt.KeepAspectRatio, Qt.FastTransformation))

    def keep_sel(self):
        it = self.tree.currentItem()
        f = it.data(0, Qt.UserRole) if it else None
        if not f:
            return
        self.ctl.set_change(f["partId"], T("保留此笔触"), lambda: self.P.ack(self.ctl.prj, f, T("用户确认保留")))
        self.run()


# ======================================================================= dock panel
class SetPanel(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.head = QLabel()
        self.head.setWordWrap(True)
        self.head.setStyleSheet("font-weight:bold")
        lay.addWidget(self.head)
        self.list = QListWidget()
        self.list.setIconSize(QSize(64, 64))
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setMinimumHeight(4 * 72 + 8)
        self.list.currentRowChanged.connect(self.row_changed)
        lay.addWidget(self.list)
        row = QHBoxLayout()
        for text, fn, tip in ((T("替换…"), lambda: ctl.replace_part(self.pid()), T("用另一张已展开的透明 PNG 替换选中的这件（另外三件不变）")),
                              (T("尺寸…"), lambda: ctl.set_size(self.pid()), T("手填画布尺寸（PNG 没有真实尺寸记录时）")),
                              (T("锁定"), lambda: ctl.toggle_lock(self.pid()), T("锁定/解锁：锁定的部件不能替换或移出")),
                              (T("移出"), lambda: ctl.clear_part(self.pid()), T("把这件从套件移出（可撤销）"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        # ---- calibration (applied once, on the paper only)
        gb = QGroupBox(T("实物比例（只在最后的纸面上用一次）"))
        gl = QFormLayout(gb)
        self.mode_none = QRadioButton(T("不缩放（100%）"))
        self.mode_head = QRadioButton(T("按实物头宽"))
        self.mode_scale = QRadioButton(T("直接填统一比例"))
        grp = QButtonGroup(self)
        for b in (self.mode_none, self.mode_head, self.mode_scale):
            grp.addButton(b)
            gl.addRow(b)
        self.model_w = QDoubleSpinBox()
        self.model_w.setRange(0, 10000)
        self.model_w.setDecimals(3)
        self.model_w.setToolTip(T("摆正裸头的最大左右跨度（不含头发和角），模型单位"))
        self.mm_unit = QDoubleSpinBox()
        self.mm_unit.setRange(0, 1000)
        self.mm_unit.setDecimals(4)
        self.actual = QDoubleSpinBox()
        self.actual.setRange(0, 10000)
        self.actual.setDecimals(3)
        self.actual.setSuffix(" mm")
        self.pct = QDoubleSpinBox()
        self.pct.setRange(0, 1000)
        self.pct.setDecimals(2)
        self.pct.setSuffix(" %")
        gl.addRow(T("模型头宽（单位）"), self.model_w)
        gl.addRow(T("每单位毫米"), self.mm_unit)
        gl.addRow(T("实物头宽"), self.actual)
        gl.addRow(T("统一比例"), self.pct)
        self.k_label = QLabel()
        self.k_label.setWordWrap(True)
        gl.addRow(self.k_label)
        b = QPushButton(T("应用比例"))
        b.clicked.connect(self.apply_cal)
        gl.addRow(b)
        lay.addWidget(gb)

        # ---- trial sheet options
        gp = QGroupBox(T("试印整版"))
        pl = QFormLayout(gp)
        self.scales = QLineEdit()
        self.sets = QSpinBox()
        self.sets.setRange(1, 60)
        self.choke = QDoubleSpinBox()
        self.choke.setRange(0, 0.3)
        self.choke.setDecimals(3)
        self.choke.setSingleStep(0.01)
        self.choke.setSuffix(" mm")
        self.alpha = QSpinBox()
        self.alpha.setRange(1, 255)
        self.alpha.setToolTip(T("不透明度达到这个值（0–255）的像素才铺白墨"))
        pl.addRow(T("大小档（%）"), self.scales)
        pl.addRow(T("每档几套"), self.sets)
        pl.addRow(T("白墨内缩"), self.choke)
        pl.addRow(T("铺白墨的最低不透明度"), self.alpha)
        b = QPushButton(T("应用设置"))
        b.clicked.connect(self.apply_print)
        pl.addRow(b)
        lay.addWidget(gp)
        row = QHBoxLayout()
        b = QPushButton(T("印前检查…"))
        b.clicked.connect(lambda: SetPreflightDialog(ctl).exec())
        row.addWidget(b)
        b = QPushButton(T("检查并导出…"))
        b.clicked.connect(lambda: export_dialog(ctl))
        row.addWidget(b)
        lay.addLayout(row)
        self.extra = QVBoxLayout()            # later stages add their buttons here
        lay.addLayout(self.extra)
        from . import head_ui, review_ui
        review_ui.add_buttons(self)
        head_ui.add_buttons(self)
        lay.addStretch(1)
        self._loading = False

    def pid(self):
        r = self.list.currentRow()
        return SP.PART_IDS[r] if 0 <= r < 4 else "L"

    def select(self, pid):
        self.list.blockSignals(True)
        self.list.setCurrentRow(SP.PART_IDS.index(pid))
        self.list.blockSignals(False)

    def row_changed(self, r):
        if 0 <= r < 4 and SP.PART_IDS[r] != self.ctl.cur:
            self.ctl.show_part(SP.PART_IDS[r])

    def refresh_header(self):
        prj = self.ctl.prj
        name = os.path.basename(prj.path) if prj.path else T("未保存")
        self.head.setText(T("眉眼套件：%s　修订 %d%s%s") % (name, prj.data.get("revision", 0), T("　有改动") if self.ctl.dirty else "",
                                                        T("　只读") if prj.readonly else ""))

    def refresh(self):
        prj = self.ctl.prj
        self.refresh_header()
        self.list.blockSignals(True)
        cur = self.list.currentRow()
        self.list.clear()
        for pid in SP.PART_IDS:
            p = prj.data["parts"].get(pid)
            if not p:
                it = QListWidgetItem("%s  %s\n%s" % (pid, SP.part_label(pid), T("缺件")))
                it.setForeground(QColor("#b03030"))
            else:
                vm = SP.visible_mm(p)
                lines = ["%s  %s%s" % (pid, SP.part_label(pid), T("  [锁定]") if p.get("locked") else ""),
                         "%s · %s · %.2f × %.2f mm" % (_role_text(p), "PNG" if p["type"] == "png" else T("可编辑矢量"),
                                                     p["mm"][0], p["mm"][1])]
                if vm:
                    lines.append(T("图案约 %.2f × %.2f mm") % (vm[0], vm[1]))
                lines.append(T("可印，已绑定头模") if p.get("chart") else T("可印，未绑定头模"))
                it = QListWidgetItem("\n".join(lines))
                f = prj.part_file(pid)
                if f and p["type"] == "png":
                    it.setIcon(_thumb(f))
            self.list.addItem(it)
        self.list.setCurrentRow(cur if cur >= 0 else SP.PART_IDS.index(self.ctl.cur or "L"))
        self.list.blockSignals(False)
        miss = prj.missing()
        self.status.setText(T("缺：%s（缺件时不能导出完整套件）") % "、".join(SP.part_label(p) for p in miss) if miss
                            else T("四件齐全。"))
        self._loading = True
        cal = prj.data["calibration"]
        {"none": self.mode_none, "head": self.mode_head, "scale": self.mode_scale}.get(cal.get("mode"), self.mode_none).setChecked(True)
        self.model_w.setValue(cal.get("modelWidthUnits") or 0)
        self.mm_unit.setValue(cal.get("mmPerUnit") or 1.0)
        self.actual.setValue(cal.get("actualWidthMm") or 0)
        self.pct.setValue(cal.get("scalePct") or 100.0)
        o = prj.data["print"]
        self.scales.setText(", ".join("%g" % v for v in o["scalePct"]))
        self.sets.setValue(int(o["setsPerScale"]))
        self.choke.setValue(float(o["chokeMm"]))
        self.alpha.setValue(int(o["alphaMin"]))
        self._loading = False
        self.update_k()

    def update_k(self):
        try:
            k = self.ctl.factor()
        except SP.SetError as e:
            self.k_label.setText(str(e))
            return
        L = self.ctl.prj.data["parts"].get("L")
        txt = T("当前倍数 k = %.4f（%.2f%%）") % (k, k * 100)
        if L:
            txt += T("；100%% 档眼贴画布 %.2f × %.2f mm") % (L["mm"][0] * k, L["mm"][1] * k)
        self.k_label.setText(txt)

    def apply_cal(self):
        mode = "head" if self.mode_head.isChecked() else ("scale" if self.mode_scale.isChecked() else "none")
        new = {"mode": mode, "modelWidthUnits": self.model_w.value() or None, "mmPerUnit": self.mm_unit.value(),
               "actualWidthMm": self.actual.value() or None, "scalePct": self.pct.value()}
        try:
            SP.scale_factor(new)
        except SP.SetError as e:
            QMessageBox.warning(self, APP, str(e))
            return
        self.ctl.set_change("", T("改实物比例"), lambda: self.ctl.prj.data.__setitem__("calibration", new))

    def apply_print(self):
        sc = []
        for t in self.scales.text().replace("，", ",").replace("%", "").split(","):
            try:
                v = float(t)
            except ValueError:
                continue
            if 10 <= v <= 400:
                sc.append(v)
        if not sc:
            QMessageBox.warning(self, APP, T("大小档至少要一个（10–400%）。"))
            return
        o = dict(self.ctl.prj.data["print"], scalePct=sc, setsPerScale=self.sets.value(), chokeMm=self.choke.value(),
                 alphaMin=self.alpha.value())
        self.ctl.set_change("", T("改试印设置"), lambda: self.ctl.prj.data.__setitem__("print", o))


# ======================================================================= export
def export_dialog(ctl):
    from . import set_print as P
    w = ctl.win
    prj = ctl.prj
    if not prj.complete():
        QMessageBox.warning(w, APP, T("缺少：%s。缺件时不能导出完整套件（可以先保存草稿）。") % "、".join(SP.part_label(p) for p in prj.missing()))
        return None
    try:
        k = ctl.factor()
        sizes = P.sizes_of(prj, ctl.docs)
        plan = P.plan_sheet(sizes, k, prj.data["print"])
    except SP.SetError as e:
        QMessageBox.warning(w, APP, str(e))
        return None
    if plan["error"]:
        QMessageBox.warning(w, APP, plan["error"])
        return None
    findings = P.preflight_set(prj, k, prj.data["print"], ctl.docs)
    warn = [f for f in findings if f["level"] in ("warn", "error") and not f.get("acked")]
    if any(f["level"] == "error" for f in warn):
        QMessageBox.warning(w, APP, T("印前检查有错误，不能导出：\n") + "\n".join(f["text"] for f in warn if f["level"] == "error"))
        return None
    if warn:
        r = QMessageBox.question(w, APP, T("印前检查有 %d 条注意事项（文件 → 套件印前检查可逐条查看）。\n"
                                           "仍按“试印”导出吗？报告里会列出这些问题。") % len(warn),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return None
    base = os.path.join(prj.root, "exports") if prj.root else w.prefs.last_dir()
    parent = QFileDialog.getExistingDirectory(w, T("选择导出到哪个文件夹（会在里面新建一个批次文件夹）"), base)
    if not parent:
        return None
    name = "%03d-%s" % (prj.data.get("revision", 0), time.strftime("%Y%m%d-%H%M%S"))
    out = os.path.join(parent, name)
    from PySide6.QtWidgets import QApplication
    try:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        s = P.export_set(prj, out, k, docs=ctl.docs, preflight=findings)
    except (SP.SetError, OSError) as e:
        QMessageBox.warning(w, APP, T("导出失败，没有留下半成品：%s") % e)
        return None
    finally:
        QApplication.restoreOverrideCursor()
    w.st_tip.setText(T("已导出 %d 片（%d 页）到：%s") % (s["pieces"], s["pages"], out))
    QMessageBox.information(w, APP, T("已导出整套试印：%d 片，%d 页 A4。\n%s\n\n彩色和 White 专色两份 PDF 位置一致；"
                                      "打印选“实际大小”，先量标尺。") % (s["pieces"], s["pages"], out))
    return s


# ======================================================================= entry points
def new_set(win):
    if not win.maybe_save():
        return None
    ctl = SetController(win, SP.SetProject(stage_dir=_stage_dir()))
    _enter(win, ctl)
    return ctl


def _stage_dir():
    import tempfile
    d = os.path.join(prefs.autosave_dir(), "stage")
    os.makedirs(d, exist_ok=True)
    return tempfile.mkdtemp(prefix="set_", dir=d)


def _enter(win, ctl):
    if win.setc is not None:
        win.setc.detach()
    else:
        win.doc = core.new_doc()
        win.reset_after_open(None)
    ctl.attach()
    ctl.mark_dirty(ctl.dirty)


def import_flat(win, paths=None):
    """文件 → 导入已展开的四片: a folder or several PNG files into a set (a new one when no set is open)."""
    if paths is None:
        box = QMessageBox(win)
        box.setWindowTitle(APP)
        box.setText(T("导入已展开的四片：选一个文件夹，还是多选四张 PNG？"))
        bf = box.addButton(T("选文件夹…"), QMessageBox.AcceptRole)
        bm = box.addButton(T("多选文件…"), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is bf:
            d = QFileDialog.getExistingDirectory(win, T("选择放四张透明 PNG 的文件夹"), win.prefs.get("set_dir", win.prefs.last_dir()))
            if not d:
                return None
            win.prefs.set("set_dir", d)
            paths = SP.pngs_in(d)
        elif box.clickedButton() is bm:
            paths, _ = QFileDialog.getOpenFileNames(win, T("选择四张透明 PNG"), win.prefs.get("set_dir", win.prefs.last_dir()),
                                                    T("PNG 图片 (*.png)"))
            if not paths:
                return None
            win.prefs.set("set_dir", os.path.dirname(paths[0]))
        else:
            return None
    if not paths:
        QMessageBox.information(win, APP, T("这个文件夹里没有 PNG。"))
        return None
    dlg = ImportDialog(win, paths)
    if dlg.exec() != QDialog.Accepted:
        return None
    return import_assign(win, dlg.chosen())


def import_assign(win, chosen):
    """Apply a slot assignment as one undo step; any unusable file cancels the whole import."""
    ctl = win.setc
    if ctl is None:
        ctl = new_set(win)
        if ctl is None:
            return None
    files = list(chosen.values())
    if len(set(files)) != len(files):
        QMessageBox.warning(win, APP, T("同一个文件选在了两个位置，没有导入。"))
        return None
    manual = {}
    for pid, p in chosen.items():
        try:
            part, _ = SP.inspect_png(p)
        except SP.SetError as e:
            QMessageBox.warning(win, APP, T("没有导入（工程没有改动）：%s") % e)
            return None
        if part["mm"] is None:
            mm = ask_size(win, p, part)
            if not mm:
                return None
            manual[pid] = mm

    def do():
        probs = []
        for pid, p in chosen.items():
            probs += ctl.prj.set_png_part(pid, p, "flat", manual.get(pid))
        return probs
    probs = ctl.set_change("", T("导入已展开的四片"), do)
    if probs is None:
        return None
    warn = [t for lv, t in probs if lv == "warn"]
    if warn:
        QMessageBox.information(win, APP, "\n".join(warn))
    miss = ctl.prj.missing()
    win.st_tip.setText(T("已导入 %d 件") % len(chosen) + (T("；缺 %s，可先保存草稿") % "、".join(miss) if miss else ""))
    ctl.show_part(next(iter(chosen)) if chosen else "L")
    return ctl


def open_set(win, path):
    try:
        prj = SP.SetProject.open(path, stage_dir=_stage_dir())
    except SP.SetError as e:
        QMessageBox.warning(win, APP, str(e))
        return False
    ctl = SetController(win, prj)
    _enter(win, ctl)
    win.prefs.add_recent(path)
    msgs = []
    if getattr(prj, "future", False):
        msgs.append(T("这是新版本的套件格式，这里只读显示，不会按旧格式覆盖。"))
    elif prj.readonly:
        msgs.append(T("这个套件已在另一个窗口打开，这里只读；要修改请另存为。"))
    if prj.missing_assets:
        msgs.append(T("有 %d 个工程素材找不到（assets 文件夹被改动？）。") % len(prj.missing_assets))
    if msgs:
        QMessageBox.information(win, APP, "\n".join(msgs))
    return True


def offer_recovery(win):
    """At start-up: a set autosave left by an instance that did not exit normally can be restored."""
    auto = SP.SetAutosave(prefs.autosave_dir())
    orph = auto.orphans()
    if not orph:
        return False
    rec = orph[0]
    src = rec["meta"].get("path") or T("未保存的新套件")
    r = QMessageBox.question(win, APP, T("上次眼贴设计器没有正常退出。\n找到眉眼套件的自动保存（%s，%s）。\n要恢复吗？")
                             % (src, rec["meta"].get("time", "")), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
    if r != QMessageBox.Yes:
        return False          # kept on disk: a later start can still offer it
    try:
        prj, docs = SP.SetAutosave.restore(rec, _stage_dir())
    except Exception as e:
        QMessageBox.warning(win, APP, T("恢复失败（自动保存文件保留着）：%s") % e)
        return False
    ctl = SetController(win, prj)
    for pid, d in docs.items():
        ctl.docs[pid] = d
    _enter(win, ctl)
    ctl.mark_dirty(True)
    SP.SetAutosave.discard(rec)
    win.st_tip.setText(T("已恢复眉眼套件的自动保存（%s）；记得保存") % rec["meta"].get("time", ""))
    return True


def copy_doc_into_set(win):
    """Copy the current single design into a set slot, stating whether it is a drawing plane or already unrolled."""
    if win.setc is not None:
        QMessageBox.information(win, APP, T("先关闭当前套件，再从单稿复制。"))
        return None
    doc = copy.deepcopy(win.doc)
    dlg = QDialog(win)
    dlg.setWindowTitle(T("复制为套件中的一件"))
    f = QFormLayout(dlg)
    slot = QComboBox()
    for pid in SP.PART_IDS:
        slot.addItem("%s  %s" % (pid, SP.part_label(pid)), pid)
    role = QComboBox()
    role.addItem(T("设计稿（还没按脸部展开）"), "design")
    role.addItem(T("已展开的平面稿（直接印）"), "flat")
    f.addRow(T("放到"), slot)
    f.addRow(T("用途"), role)
    f.addRow(QLabel(T("单稿本身不变；套件里存一份副本。整套模式不使用镜像。")))
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    f.addRow(bb)
    if dlg.exec() != QDialog.Accepted:
        return None
    if not win.maybe_save():
        return None
    ctl = SetController(win, SP.SetProject(stage_dir=_stage_dir()))
    _enter(win, ctl)
    ctl.set_change(slot.currentData(), T("复制单稿"), lambda: ctl.prj.set_doc_part(slot.currentData(), doc, role.currentData()))
    ctl.show_part(slot.currentData())
    return ctl


def close_set(win):
    if win.setc is None:
        return True
    if not win.setc.maybe_close():
        return False
    win.setc.detach()
    return True


# ======================================================================= headless self-test of the packaged program
def selftest_set(sample_dir, out_dir):
    """--selftest-set <folder with four PNGs> <output folder>: import -> save -> reopen -> export, then read back."""
    from . import set_print as P
    import shutil
    os.makedirs(out_dir, exist_ok=True)
    log = []
    prj = SP.SetProject()
    slots, _, _ = SP.match_files(SP.pngs_in(sample_dir))
    for pid, p in slots.items():
        prj.set_png_part(pid, p)
    want = {pid: SP.sha256_file(p) for pid, p in slots.items()}
    path = os.path.join(out_dir, "selftest", "selftest.eyeset")
    shutil.rmtree(os.path.dirname(path), ignore_errors=True)
    prj.save(path)
    prj.release_lock()
    prj2 = SP.SetProject.open(path)
    got = {pid: prj2.data["parts"][pid]["sha256"] for pid in SP.PART_IDS if prj2.data["parts"][pid]}
    ok_hash = got == want and all(SP.sha256_file(prj2.part_file(pid)) == want[pid] for pid in want)
    log.append("reopen hashes %s" % ("ok" if ok_hash else "MISMATCH"))
    exp = os.path.join(out_dir, "selftest_export")
    shutil.rmtree(exp, ignore_errors=True)
    s = P.export_set(prj2, exp, 1.0)
    pc = P.pdf_pages(os.path.join(exp, "套件_彩色.pdf"))
    pw = P.pdf_pages(os.path.join(exp, "套件_White专色.pdf"))
    data = open(os.path.join(exp, "套件_White专色.pdf"), "rb").read()
    ok_pdf = pc == pw and len(pc) == s["pages"] and b"/Separation /White" in data
    log.append("export pieces %d pages %d pdf %s" % (s["pieces"], s["pages"], "ok" if ok_pdf else "BAD"))
    # pixels: the colour PDF holds the original images byte for byte (inflate and compare)
    import re
    import zlib
    raw = open(os.path.join(exp, "套件_彩色.pdf"), "rb").read()
    streams = []
    for m in re.finditer(rb"/Subtype /Image /Width (\d+) /Height (\d+) /ColorSpace /DeviceRGB .*? /Length (\d+) >>\nstream\n", raw):
        n = int(m.group(3))
        streams.append((int(m.group(1)), int(m.group(2)), zlib.decompress(raw[m.end():m.end() + n])))
    ok_px = True
    for pid in SP.PART_IDS:
        rgba, w, h = SP.load_rgba(prj2.part_file(pid))
        rgb = bytes(b for i, b in enumerate(rgba) if i % 4 != 3) if w * h < 50000 else None
        match = [st for st in streams if st[0] == w and st[1] == h]
        if not match:
            ok_px = False
            continue
        if rgb is None:
            import numpy as np
            a = np.frombuffer(rgba, np.uint8).reshape(-1, 4)[:, :3].tobytes()
            ok_px &= any(st[2] == a for st in match)
        else:
            ok_px &= any(st[2] == rgb for st in match)
    log.append("embedded pixels %s" % ("identical" if ok_px else "DIFFERENT"))
    prj2.release_lock()
    ok = ok_hash and ok_pdf and ok_px
    with open(os.path.join(out_dir, "selftest_set.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n" + ("OK" if ok else "FAILED") + "\n")
    print("selftest-set", "ok" if ok else "FAILED", "; ".join(log))
    return ok
