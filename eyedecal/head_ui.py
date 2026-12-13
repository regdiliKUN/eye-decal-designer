"""M4-M6 dialog: head pair, camera, design layers and placements, quick previews (direct / re-applied), generating
the four pieces in background processes, round-trip report, legacy mapping, ZBrush delivery package.
Everything goes through head_project (testable without widgets); every project change is one undo step."""
import os
import time

import numpy as np
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout)

from . import head_fit as HF
from . import head_project as HP
from . import set_jobs as SJ
from . import set_project as SP
from .i18n import T

APP = T("眼贴设计器")
AXES = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}


def _pix(rgb, w=None):
    h, ww = rgb.shape[:2]
    img = QImage(np.ascontiguousarray(rgb).tobytes(), ww, h, ww * 3, QImage.Format_RGB888).copy()
    pm = QPixmap.fromImage(img)
    return pm.scaledToWidth(w, Qt.SmoothTransformation) if w else pm


class ClickLabel(QLabel):
    def __init__(self, cb=None):
        super().__init__()
        self.cb = cb

    def mousePressEvent(self, e):
        if self.cb and self.pixmap() and not self.pixmap().isNull():
            self.cb(e.position().x(), e.position().y(), self.pixmap().width(), self.pixmap().height())


class HeadDialog(QDialog):
    def __init__(self, ctl):
        super().__init__(ctl.win)
        self.ctl = ctl
        self.setWindowTitle(T("头模试贴与回贴"))
        self.procs = {}
        self.view_cam = None
        lay = QVBoxLayout(self)
        # ---- head
        row = QHBoxLayout()
        b = QPushButton(T("载入两个头模（摆正 / 装配原位）…"))
        b.clicked.connect(self.load_head)
        row.addWidget(b)
        self.head_lab = QLabel()
        self.head_lab.setWordWrap(True)
        row.addWidget(self.head_lab, 1)
        lay.addLayout(row)
        # ---- camera
        row = QHBoxLayout()
        self.fwd, self.up, self.pose = QComboBox(), QComboBox(), QComboBox()
        self.fwd.addItems(list(AXES))
        self.up.addItems(list(AXES))
        self.fwd.setCurrentText("-Z")
        self.up.setCurrentText("+Y")
        self.pose.addItem(T("在装配原位画（按原画视线）"), "original")
        self.pose.addItem(T("在摆正位置画"), "upright")
        for text, w in ((T("看的方向"), self.fwd), (T("上方"), self.up), (T("画稿机位"), self.pose)):
            row.addWidget(QLabel(text))
            row.addWidget(w)
        b = QPushButton(T("设定机位"))
        b.setToolTip(T("机位只设一次；之后改色、改瞳孔都不用重做。改机位会让已生成的四片需要重新生成。"))
        b.clicked.connect(self.set_camera)
        row.addWidget(b)
        lay.addLayout(row)
        # ---- designs and placements
        gb = QGroupBox(T("设计图和落点（先选部件，再在“装配原位”预览上点一下放中心）"))
        g = QGridLayout(gb)
        self.part = QComboBox()
        for pid in SP.PART_IDS:
            self.part.addItem("%s  %s" % (pid, SP.part_label(pid)), pid)
        self.part.currentIndexChanged.connect(self.load_part)
        g.addWidget(self.part, 0, 0)
        b = QPushButton(T("设计图…"))
        b.setToolTip(T("这一件的设计平面（透明 PNG，按原画视线画；不是已展开的成品）"))
        b.clicked.connect(self.pick_design)
        g.addWidget(b, 0, 1)
        self.design_lab = QLabel()
        g.addWidget(self.design_lab, 0, 2, 1, 4)
        self.cx, self.cy, self.ang, self.sc = (QDoubleSpinBox() for _ in range(4))
        for sb, lo, hi, dec, suf in ((self.cx, -1000, 1000, 4, " mm"), (self.cy, -1000, 1000, 4, " mm"),
                                     (self.ang, -180, 180, 3, " °"), (self.sc, 0, 10, 7, T(" mm/单位"))):
            sb.setRange(lo, hi)
            sb.setDecimals(dec)
        for i, (text, sb) in enumerate(((T("中心 X"), self.cx), (T("中心 Y"), self.cy), (T("角度"), self.ang), (T("比例"), self.sc))):
            g.addWidget(QLabel(text), 1, 2 * i)
            g.addWidget(sb, 1, 2 * i + 1)
        b = QPushButton(T("应用落点"))
        b.clicked.connect(self.apply_placement)
        g.addWidget(b, 2, 0)
        b = QPushButton(T("导入旧落点表（uvplan.json）…"))
        b.clicked.connect(self.import_plan)
        g.addWidget(b, 2, 1, 1, 2)
        b = QPushButton(T("给已展开的四片绑定旧映射…"))
        b.setToolTip(T("只用于明确属于这颗头和这四张图的映射（如第八版 patch8.npz + flat_reattach.npz）"))
        b.clicked.connect(self.bind_legacy)
        g.addWidget(b, 2, 3, 1, 3)
        lay.addWidget(gb)
        # ---- previews
        row = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem(T("直接贴图（设计稿投影）"), "direct")
        self.mode.addItem(T("成品回贴（四张 PNG 按映射贴回）"), "reapply")
        row.addWidget(self.mode)
        b = QPushButton(T("更新预览（快速）"))
        b.clicked.connect(lambda: self.preview((760, 520)))
        row.addWidget(b)
        b = QPushButton(T("高清预览"))
        b.clicked.connect(lambda: self.preview((1520, 1040)))
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        grid = QGridLayout()
        self.pics = {}
        self.caps = {}
        for i, (k, text) in enumerate((("original", T("装配原位")), ("upright", T("摆正")), ("left32", T("向左 32°")),
                                       ("right32", T("向右 32°")))):
            box = QVBoxLayout()
            cap = QLabel(text)
            box.addWidget(cap)
            self.caps[k] = (cap, text)
            pic = ClickLabel(self.clicked if k == "original" else None)
            pic.setMinimumSize(380, 260)
            pic.setStyleSheet("background:#808080")
            box.addWidget(pic)
            grid.addLayout(box, i // 2, i % 2)
            self.pics[k] = pic
        lay.addLayout(grid, 1)
        self.quality = QLabel()
        lay.addWidget(self.quality)
        # ---- generate / deliver
        row = QHBoxLayout()
        b = QPushButton(T("生成四片并回贴"))
        b.setToolTip(T("按落点把每件设计图局部展开成可印的透明 PNG（后台进程），然后贴回头模和直接贴图比对"))
        b.clicked.connect(self.generate)
        row.addWidget(b)
        b = QPushButton(T("回贴检查"))
        b.clicked.connect(self.check_roundtrip)
        row.addWidget(b)
        b = QPushButton(T("导出 ZBrush 交付包…"))
        b.clicked.connect(self.export_zb)
        row.addWidget(b)
        self.cancel_btn = QPushButton(T("取消生成"))
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.setEnabled(False)
        row.addWidget(self.cancel_btn)
        lay.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.resize(1000, 900)
        self.refresh()

    # ---------------------------------------------------------------- state
    @property
    def prj(self):
        return self.ctl.prj

    def head(self):
        return self.prj.data.get("head") or {}

    def refresh(self):
        h = self.head()
        if not h.get("upright"):
            self.head_lab.setText(T("还没有头模。没有头模时，套件照样能排版印刷（可印，未绑定头模）。"))
        else:
            pr = h.get("pair", {})
            if h.get("verified"):
                txt = T("两个姿势是同一颗头：%d 点 / %d 面，刚体偏差最大 %.2e（允许 %.1e）。") % (
                    h["upright"]["fp"]["vertices"], h["upright"]["fp"]["faces"], pr.get("maxResidual", 0), pr.get("tolerance", 0))
            else:
                txt = T("两个头模没有通过检查：%s　可以单独查看，但不能生成映射、不能标记回贴通过。") % "；".join(pr.get("problems", []))
            if h.get("invalid"):
                txt += "\n" + "\n".join(h["invalid"])
            self.head_lab.setText(txt)
        self.load_part()

    def pid(self):
        return self.part.currentData()

    def load_part(self):
        d = (self.head().get("designs") or {}).get(self.pid())
        if not d:
            self.design_lab.setText(T("（没有设计图）"))
            return
        self.design_lab.setText(T("设计图 %s…，%s") % (d["sha256"][:10], T("已验证") if d.get("verified") else T("未验证")))
        pl = d.get("placement") or (self.head().get("designs") or {}).get(d.get("group"), {}).get("placement")
        if pl:
            self.cx.setValue(pl["center"][0])
            self.cy.setValue(pl["center"][1])
            self.ang.setValue(pl["angle"])
            self.sc.setValue(pl["scale"][0])

    def change(self, label, fn):
        out = self.ctl.set_change(self.pid() or "", label, fn)
        self.refresh()
        return out

    # ---------------------------------------------------------------- actions
    def load_head(self):
        w = self.ctl.win
        a, _ = QFileDialog.getOpenFileName(self, T("摆正位置的头模 OBJ"), w.prefs.last_dir(), "OBJ (*.obj)")
        if not a:
            return
        b, _ = QFileDialog.getOpenFileName(self, T("装配原位的头模 OBJ（同一颗头）"), os.path.dirname(a), "OBJ (*.obj)")
        if not b:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rep = self.change(T("载入头模"), lambda: HP.attach_head(self.prj, a, b))
        except HF.HeadError as e:
            QMessageBox.warning(self, APP, str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        if rep and not rep["ok"]:
            QMessageBox.warning(self, APP, "\n".join(rep["problems"]))

    def set_camera(self):
        f, u = AXES[self.fwd.currentText()], AXES[self.up.currentText()]
        if abs(np.dot(f, u)) > 0.5:
            QMessageBox.warning(self, APP, T("看的方向和上方不能是同一根轴。"))
            return
        try:
            self.change(T("设定机位"), lambda: self.head().__setitem__("camera", HP.default_camera(self.prj, f, u, self.pose.currentData())))
        except HP.HeadProjectError as e:
            QMessageBox.warning(self, APP, str(e))

    def pick_design(self):
        p, _ = QFileDialog.getOpenFileName(self, T("%s 的设计图（透明 PNG）") % SP.part_label(self.pid()),
                                           self.ctl.win.prefs.last_dir(), "PNG (*.png)")
        if p:
            pid = self.pid()
            self.change(T("设计图 %s") % pid, lambda: HP.set_design(self.prj, pid, p, pid[-1]))

    def apply_placement(self):
        d = (self.head().get("designs") or {}).get(self.pid())
        if not d:
            QMessageBox.information(self, APP, T("先给这一件选设计图。"))
            return
        old = d.get("placement") or {}
        pl = HF.placement((self.cx.value(), self.cy.value()), self.ang.value(), self.sc.value() or 0.01,
                          old.get("origin", d["center"]))

        def do():
            d["placement"] = pl
            d["verified"] = False
        self.change(T("改落点 %s") % self.pid(), do)

    def clicked(self, x, y, w, h):
        if not self.view_cam:
            return
        cam = self.head().get("camera")
        c = self.view_cam
        k = c["mmPerPx"] * c["size"][0] / w
        sx, sy = (x - w / 2.0) * k, (y - h / 2.0) * k
        M = np.array(c["M"])
        off = (np.array(c["center"]) - np.array(cam["center"])) @ M[:2].T
        self.cx.setValue(sx + off[0])
        self.cy.setValue(sy + off[1])
        self.status.setText(T("中心设为 (%.3f, %.3f) mm，按“应用落点”生效。") % (self.cx.value(), self.cy.value()))

    def import_plan(self):
        p, _ = QFileDialog.getOpenFileName(self, T("旧落点表"), self.ctl.win.prefs.last_dir(), "uvplan.json (*.json)")
        if not p:
            return
        try:
            pls = HP.import_uvplan(self.prj, p)
        except Exception as e:
            QMessageBox.warning(self, APP, str(e))
            return

        def do():
            for pid, d in (self.head().get("designs") or {}).items():
                d["placement"] = pls[d.get("group", pid[-1])]
        self.change(T("导入旧落点表"), do)

    def bind_legacy(self):
        p, _ = QFileDialog.getOpenFileName(self, T("旧映射（patch8.npz）"), self.ctl.win.prefs.last_dir(), "NPZ (*.npz)")
        if not p:
            return
        f, _ = QFileDialog.getOpenFileName(self, T("对应的 flat_reattach.npz（可取消）"), os.path.dirname(p), "NPZ (*.npz)")
        try:
            done = self.change(T("绑定旧映射"), lambda: HP.bind_legacy(self.prj, p, f or None))
        except Exception as e:
            QMessageBox.warning(self, APP, str(e))
            return
        if done:
            self.status.setText(T("已绑定：%s") % done)

    def preview(self, size):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            t0 = time.time()
            imgs = HP.views(self.prj, size, mode=self.mode.currentData())
            a, b = HP.meshes(self.prj)
            cam = self.head()["camera"]
            lay = HP.layers_direct(self.prj, b, b["_tris"][0], HF.visible_faces(b["v"], b["_tris"][0], cam)) \
                if self.mode.currentData() == "direct" else HP.layers_reapply(self.prj, b["_tris"][0])
            focus = HP.focus_vertices(self.prj, b, b["_tris"][0], lay)
            self.view_cam = HF.framed(dict(cam, size=list(size)), b["v"][focus], 0.08)
        except Exception as e:
            QMessageBox.warning(self, APP, T("预览失败：%s") % e)
            return
        finally:
            QApplication.restoreOverrideCursor()
        for k, (cap, text) in self.caps.items():
            cap.setText(text)
        for k, img in imgs.items():
            self.pics[k].setPixmap(_pix(img, 460))
        self.quality.setText((T("快速预览") if size[0] < 1000 else T("高清预览")) + " · " +
                             (T("直接贴图") if self.mode.currentData() == "direct" else T("实际四片回贴")) + T("（%.1f 秒）") % (time.time() - t0))

    # ---------------------------------------------------------------- background generation
    def generate(self):
        designs = self.head().get("designs") or {}
        todo = [pid for pid in SP.PART_IDS if pid in designs]
        if not todo:
            QMessageBox.information(self, APP, T("还没有设计图。"))
            return
        base = os.path.join(self.prj.root or self.prj.stage, "cache", "jobs")
        os.makedirs(base, exist_ok=True)
        for pid in todo:
            try:
                payload = HP.job_payload(self.prj, pid)
            except HP.HeadProjectError as e:
                QMessageBox.warning(self, APP, str(e))
                return
            d, req = SJ.new_job(base, self.prj.data["id"], self.prj.data.get("revision", 0), "unfold", pid,
                                HP.input_hash(self.prj, pid), payload)
            p = QProcess(self)
            env = QProcessEnvironment.systemEnvironment()
            env.insert("PYTHONPATH", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            p.setProcessEnvironment(env)
            prog, args = SJ.command(d)
            p.finished.connect(lambda code, st, pid=pid, d=d, req=req: self.job_done(pid, d, req))
            self.procs[pid] = p
            p.start(prog, args)
        self.cancel_btn.setEnabled(True)
        self.status.setText(T("后台生成中：%s") % "、".join(todo))

    def job_done(self, pid, d, req):
        self.procs.pop(pid, None)
        expect = {"project": self.prj.data["id"], "part": pid, "inputHash": HP.input_hash(self.prj, pid), "task": req["task"]}
        ok, res = SJ.read_result(d, expect)
        if ok:
            self.change(T("生成 %s") % pid, lambda: HP.accept_generated(self.prj, pid, d, res))
            msg = T("%s 已生成（边长误差 95%% 分位 %.3f%%）") % (pid, res["metrics"].get("edgeP95Pct", 0))
        else:
            msg = T("%s 没有采用：%s（保留上一次的结果）") % (pid, res)
        self.status.setText(self.status.text() + "\n" + msg)
        if not self.procs:
            self.cancel_btn.setEnabled(False)
            self.check_roundtrip()

    def cancel(self):
        for p in list(self.procs.values()):
            p.kill()
        self.procs.clear()
        self.cancel_btn.setEnabled(False)
        self.status.setText(T("已取消；之前成功的结果保留不变。"))

    def check_roundtrip(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rt = HP.roundtrip(self.prj, (1520, 1040))
        except Exception as e:
            QMessageBox.warning(self, APP, T("回贴检查失败：%s") % e)
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.pics["original"].setPixmap(_pix(rt["direct"], 460))
        self.pics["upright"].setPixmap(_pix(rt["reapply"], 460))
        self.pics["left32"].setPixmap(_pix(rt["diff"], 460))
        self.pics["right32"].clear()
        for k, text in (("original", T("直接贴图")), ("upright", T("实际四片回贴")), ("left32", T("差异 ×8")), ("right32", "")):
            self.caps[k][0].setText(text)
        lines = [T("左上：直接贴图；右上：实际四片回贴；左下：差异 ×8（同一机位、同一网格、同一光照）")]
        for pid, r in rt["parts"].items():
            lines.append(T("%s：零位平均差 %.3f / 255，最佳偏移 %s → %s") % (
                pid, r["zero"], r["bestOffset"], T("通过") if r["pass"] else T("不通过")))
        lines.append(T("数字只说明展开前后一致；定稿要人看原位、摆正、两侧，实物另验。"))
        self.quality.setText("\n".join(lines))

    def export_zb(self):
        from . import set_print as P
        parent = QFileDialog.getExistingDirectory(self, T("导出到哪个文件夹（会新建一个交付包文件夹）"), self.ctl.win.prefs.last_dir())
        if not parent:
            return
        out = os.path.join(parent, "%03d-ZBrush-%s" % (self.prj.data.get("revision", 0), time.strftime("%Y%m%d-%H%M%S")))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            k = self.ctl.factor()
            man = HP.zb_export(self.prj, out, set_export=(lambda dd: P.export_set(self.prj, dd, k, docs=self.ctl.docs))
                               if self.prj.complete() else None)
        except Exception as e:
            QMessageBox.warning(self, APP, T("交付包没有导出（没有留下半成品）：%s") % e)
            return
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.information(self, APP, T("已导出：%s\n\n%d 个文件，清单 manifest.json 记着哈希和用途。\n"
                                             "ZBrush 实际导入、保存重开、实物试贴三栏仍是“未验证”，做完请自己填。") % (out, len(man["files"])))


def add_buttons(panel):
    b = QPushButton(T("头模试贴与回贴…"))
    b.setToolTip(T("两个姿势的头模、落点、四视图、生成四片并回贴、ZBrush 交付包"))
    b.clicked.connect(lambda: HeadDialog(panel.ctl).exec())
    panel.extra.addWidget(b)
