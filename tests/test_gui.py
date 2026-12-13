"""Offscreen interaction tests: Qt test events inside this process only (never the real desktop)."""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):                     # real fonts: offscreen text widths match the real window
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
import tempfile as _tf
os.environ.setdefault("EYEDECAL_TESTHOOK", _tf.mkdtemp(prefix="eyedecal_prefs_"))   # keep real settings untouched
os.environ.setdefault("EYEDECAL_LANG", "zh")      # assertions below match the Chinese interface
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QEvent, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from eyedecal import core, gui

REF = r"I:\claude code\illustrator_pen\交接包\evidence\参考结果_API路线产出.png"
app = QApplication.instance() or QApplication(sys.argv)
NOMOD = Qt.KeyboardModifier.NoModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
ALT = Qt.KeyboardModifier.AltModifier
fails = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


w = gui.MainWindow()
w.resize(1400, 900)
w.show()
app.processEvents()
w.fit_view()
app.processEvents()
vp = w.view.viewport()


def at(x, y):
    return w.view.mapFromScene(QPointF(x, y))


def press(x, y, mods=NOMOD):
    QTest.mousePress(vp, Qt.LeftButton, mods, at(x, y))


def move(x, y, mods=NOMOD):
    p = at(x, y)
    w.view.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(p), QPointF(vp.mapToGlobal(p)), Qt.NoButton, Qt.LeftButton, mods))


def release(x, y, mods=NOMOD):
    QTest.mouseRelease(vp, Qt.LeftButton, mods, at(x, y))


def click(x, y, mods=NOMOD):
    press(x, y, mods)
    release(x, y, mods)
    app.processEvents()


def drag(x0, y0, x1, y1, mods=NOMOD):
    press(x0, y0, mods)
    for k in range(1, 6):
        t = k / 5
        move(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, mods)
    release(x1, y1, mods)
    app.processEvents()


def shapes():
    return [s for _, _, s in core.iter_shapes(w.doc)]


def shape(sid):
    return core.find_shape(w.doc, sid)[1]


def nodes(sid, pi=0):
    return shape(sid)["paths"][pi]["nodes"]


def near(a, b, tol=0.05):
    return all(abs(x - y) < tol for x, y in zip(a, b))


# ---------------------------------------------------------------- pen: basic
w.set_tool("pen")
click(2, 2)                                     # corner
drag(6, 1.5, 8, 1.5)                            # smooth point: out handle at (8,1.5)
click(5, 5)                                     # corner
click(2, 2)                                     # click start point -> close
s = shapes()[-1]
p = s["paths"][0]
first_id = s["id"]
check(w.pen_id is None and p["closed"] and len(p["nodes"]) == 3, "pen: closed 3-node path")
n = p["nodes"][1]
check(abs(n[4] - 8) < 0.05 and abs(n[2] - 4) < 0.05, "pen: drag makes symmetric handles (out %.2f, in %.2f)" % (n[4], n[2]))
check(len(w.undo_stack) == 1, "pen: a whole path is one undo step (%d)" % len(w.undo_stack))
check(s["fill"]["type"] == "none" and s["stroke"] and s["stroke"]["color"] == "#000000",
      "pen: default look is no fill + thin black stroke")

# Alt during the drag: only the out handle follows; Ctrl+Z while drawing removes only the last point
click(9, 2)
press(10, 5)
move(11, 5)                                     # symmetric so far: in = (9,5)
move(10, 6, ALT)                                # Alt: out -> (10,6), in stays (9,5)
release(10, 6, ALT)
click(11, 3)
pid = w.pen_id
check(pid is not None and len(nodes(pid)) == 3, "pen: third point added")
w.undo()
check(w.pen_id == pid and len(nodes(pid)) == 2, "pen: Ctrl+Z while drawing removes the last point only")
QTest.keyClick(vp, Qt.Key_Return)
app.processEvents()
open_id = pid
n2 = nodes(open_id)[1]
check(w.pen_id is None and not shape(open_id)["paths"][0]["closed"] and near(n2[4:6], (10, 6)) and near(n2[2:4], (9, 5)),
      "pen: Alt splits handles, Enter leaves an open path (%s)" % [round(v, 2) for v in n2])

# pen gestures on the selected path: add anchor on a segment, delete anchor, continue from an endpoint
check(w._edit_id == open_id, "pen: finished path stays selected for editing")
a, b = nodes(open_id)
mid = gui.cubic_point((a[0], a[1]), (a[4], a[5]), (b[2], b[3]), (b[0], b[1]), 0.5)
click(*mid)
check(w.pen_id is None and len(nodes(open_id)) == 3 and near(nodes(open_id)[1][:2], mid), "pen: click on a segment adds an anchor")
check(near(nodes(open_id)[0][:2], (9, 2)) and near(nodes(open_id)[2][:2], (10, 5)), "pen: adding an anchor keeps the curve ends")
click(*mid)
check(w.pen_id is None and len(nodes(open_id)) == 2, "pen: click on an anchor deletes it")
click(10, 5)                                    # open endpoint -> continue drawing
check(w.pen_id == open_id, "pen: click on an open endpoint continues the path")
click(12, 4)
QTest.keyClick(vp, Qt.Key_Return)
app.processEvents()
check(len(nodes(open_id)) == 3 and near(nodes(open_id)[2][:2], (12, 4)), "pen: continued path got the new point")
w.undo()
check(len(nodes(open_id)) == 2, "pen: undo removes the continuation in one step")

# a single click then Esc leaves nothing behind (no empty shape, no undo step)
w.deselect()
n_before, u_before = len(shapes()), len(w.undo_stack)
click(1, 6.5)
QTest.keyClick(vp, Qt.Key_Escape)
app.processEvents()
check(len(shapes()) == n_before and len(w.undo_stack) == u_before and w.pen_id is None,
      "pen: one point + Esc leaves no shape and no undo step")

# closing by dragging on the start point gives a smooth start point
w.deselect()
click(0.5, 4.6)
click(2, 6.6)
click(0.5, 6.6)
press(0.5, 4.6)
move(0.7, 4.4)
move(1.0, 4.1)
release(1.0, 4.1)
app.processEvents()
tri = shapes()[-1]
check(tri["paths"][0]["closed"] and w.is_smooth(tri["paths"][0]["nodes"][0]), "pen: close-drag makes a smooth start point")
tri_id = tri["id"]

# ---------------------------------------------------------------- ellipse
w.deselect()
w.style["fill"] = core.solid("#cccccc")
w.set_tool("ellipse")
drag(3, 4, 5, 5, SHIFT)
e = shapes()[-1]
check(e["type"] == "ellipse" and abs(e["ellipse"][2] - e["ellipse"][3]) < 1e-6 and abs(e["ellipse"][2] - 1) < 0.05,
      "ellipse: Shift gives a circle r=%.3f" % e["ellipse"][2])
eid = e["id"]

# ---------------------------------------------------------------- select / transform box
w.set_tool("select")
w.deselect()
click(4, 5)
check(w.sel == [eid], "select: click selects the circle")
box = w.selection_box()
drag(box.center().x(), box.center().y(), box.center().x() + 1, box.center().y())
check(abs(w.selection_box().center().x() - (box.center().x() + 1)) < 0.05, "select: drag inside moves")
box = w.selection_box()
br = box.bottomRight()
drag(br.x(), br.y(), br.x() + box.width(), br.y() + box.height() * 0.5)       # free corner scale
b2 = w.selection_box()
check(abs(b2.width() - 2 * box.width()) < 0.05 and abs(b2.height() - 1.5 * box.height()) < 0.05,
      "select: corner handle scales (w x%.2f, h x%.2f)" % (b2.width() / box.width(), b2.height() / box.height()))
box = w.selection_box()
br = box.bottomRight()
drag(br.x(), br.y(), br.x() + box.width(), br.y() + 0.1, SHIFT)     # proportional
b3 = w.selection_box()
check(abs(b3.width() / box.width() - b3.height() / box.height()) < 0.02, "select: Shift keeps proportions")
w.undo()
w.undo()
box = w.selection_box()
tl = box.topLeft()
off = w.view.px(12)
c = box.center()
drag(tl.x() - off, tl.y() - off, c.x() - (tl.y() - off - c.y()), c.y() + (tl.x() - off - c.x()))   # rotate ~90 degrees
check(shape(eid)["type"] == "path", "select: dragging outside a corner rotates (ellipse became a path)")
w.undo()
check(shape(eid)["type"] == "ellipse", "undo restores the ellipse")
w.redo()
w.undo()

# Shift+click adds, Esc deselects
click(*nodes(first_id)[0][:2], mods=SHIFT)
check(set(w.sel) == {eid, first_id}, "select: Shift+click adds to the selection")
QTest.keyClick(vp, Qt.Key_Escape)
check(w.sel == [], "select: Esc deselects")

# marquee
drag(-0.5, -0.5, 12.5, 7.5)
check(len(w.sel) == len(shapes()), "select: marquee selects everything (%d)" % len(w.sel))

# locked layer: nothing can be hit or selected
w.doc["layers"][0]["locked"] = True
w.refresh_all()
check(w.sel == [] and w.hit_shape(QPointF(5, 5)) is None, "lock: locked layer cannot be hit, selection pruned")
w.select_all()
check(w.sel == [], "lock: select all skips locked shapes")
w.doc["layers"][0]["locked"] = False
w.refresh_all()

# arrange keeps z-order logic per layer
w.set_sel([first_id])
w.arrange("top")
check(w.doc["layers"][0]["shapes"][-1]["id"] == first_id, "arrange: bring to front")
w.undo()
check(w.doc["layers"][0]["shapes"][0]["id"] == first_id, "arrange: undo restores order")

# live edits (opacity spinbox) become one undo step
w.set_sel([eid])
w.selection_changed()
u0 = len(w.undo_stack)
w.p_opacity.setValue(40)
w.p_opacity.setValue(35)
w.live_end()
check(abs(shape(eid)["opacity"] - 35) < 1e-6 and len(w.undo_stack) == u0 + 1, "live opacity edit = one undo step")
w.undo()
check(abs(shape(eid).get("opacity", 100) - 100) < 1e-6, "undo restores opacity")

# tree shows the vector / opacity columns
top = w.tree.topLevelItem(0)
check(top is not None and top.childCount() > 0 and top.child(0).text(1) in (gui.T("矢量路径"), gui.T("矢量椭圆"), gui.T("矢量线")) and top.child(0).text(2).endswith("%"),
      "layers panel shows type (vector) and opacity")

# ---------------------------------------------------------------- reference, white board, eyedropper, compare
r = w.add_reference(REF)
check(w.sel_ref == 0 and r is not None and w.sel == [], "reference: imported and selected")
m0 = list(w.doc["references"][0]["matrix"])
rb = w.selection_box()
gx, gy = rb.center().x() + rb.width() * 0.4, rb.center().y() - rb.height() * 0.4
drag(gx, gy, gx + 0.5, gy)
check(abs(w.doc["references"][0]["matrix"][4] - m0[4] - 0.5) < 0.02, "reference: moved with the transform box")
w.undo()
check(abs(w.doc["references"][0]["matrix"][4] - m0[4]) < 1e-9, "reference: move can be undone")
w.add_reference(REF)
check(w.cmp_combo.currentIndex() == 1 and not w.cmp_view.image.isNull(), "compare window shows a reference after two imports")
w.doc["references"][1]["visible"] = False
w.doc["references"][0]["opacity"] = 1.0
w.deselect()
w.refresh_all()

ref_img = QImage(REF)
expected = gui.image_color(ref_img, 408, 185)
check(expected is not None and expected.lightness() < 90, "reference pixel (408,185) is the dark pupil %s" % (expected.name() if expected else None))
m = core.qtransform(w.doc["references"][0]["matrix"])
pt = m.map(QPointF(408, 185))
vpt = at(pt.x(), pt.y())

# the white artboard must not cover the references
for L in w.doc["layers"]:
    L["visible"] = False
w.redraw()
app.processEvents()
w.view.no_overlay = True
grab = vp.grab(QRect(vpt.x() - 1, vpt.y() - 1, 3, 3)).toImage()
w.view.no_overlay = False
seen = gui.image_color(grab, 1, 1)
check(w.white_board and seen is not None and seen.lightness() < 90, "white artboard stays under the reference (%s)" % (seen.name() if seen else None))
for L in w.doc["layers"]:
    L["visible"] = True

# eyedropper reads the ORIGINAL reference pixels even when faded and covered by shapes
w.doc["references"][0]["opacity"] = 0.3
w.style["fill"] = core.solid("#ffffff")
w.set_tool("ellipse")
drag(pt.x() - 0.3, pt.y() - 0.3, pt.x() + 0.3, pt.y() + 0.3)        # white disc right over the pupil
cover = shapes()[-1]["id"]
w.set_sel([eid])
w.selection_changed()
w.set_tool("pick")
click(pt.x(), pt.y())
fill = w.style["fill"]
col = QColor(fill.get("color", "#ffffff"))
diff = max(abs(col.red() - expected.red()), abs(col.green() - expected.green()), abs(col.blue() - expected.blue()))
check(fill.get("type") == "solid" and diff < 30, "eyedropper: original colour %s into the fill swatch (expected %s) despite 30%% opacity + white shape on top"
      % (fill.get("color"), expected.name()))
check(shape(eid)["fill"] == core.solid("#cccccc"), "eyedropper never changes the selected shape (fill it with the bucket)")
w.pick_from_ref = False
c2, src = w.sample(pt, vpt)
check(c2 is not None and c2.lightness() > 150, "eyedropper screen mode sees the white shape (%s, %s)" % (c2.name() if c2 else None, src))
w.pick_from_ref = True
w.set_sel([cover])
w.delete()
check(shape(cover) is None, "delete removes the selected shape")

# Alt in the bucket tool samples too
w.set_sel([eid])
w.selection_changed()
w.set_tool("bucket")
w.view.alt = True
check(w.view.picking(pt, ALT), "Alt in the bucket tool turns into the eyedropper")
w.view.alt = False

# ---------------------------------------------------------------- bucket + gradient tool
w.style["fill"] = core.solid("#ff0000")
w.set_tool("bucket")
a0 = nodes(first_id)[0]
click(a0[0], a0[1])
check(shape(first_id)["fill"] == core.solid("#ff0000"), "bucket: fills the clicked (unfilled) shape via its outline")
click(a0[0], a0[1], SHIFT)
check(shape(first_id)["stroke"] == w.style["stroke"], "bucket: Shift+click applies the stroke")
w.set_sel([first_id])
w.selection_changed()
w.set_tool("gradient")
c0 = core.shape_qpath(shape(first_id)).boundingRect().center()
drag(c0.x(), c0.y() - 1, c0.x(), c0.y() + 1)
f = shape(first_id)["fill"]
check(f["type"] == "linear" and abs(f["vector"][1][1] - f["vector"][0][1] - 2) < 0.05, "gradient tool: drag sets the vector")
v_before = [list(x) for x in f["vector"]]
click(c0.x(), c0.y())
check(shape(first_id)["fill"]["vector"] == v_before, "gradient tool: a plain click keeps the vector")
w.p_fill_type.setCurrentIndex(3)
f = shape(first_id)["fill"]
check(f["type"] == "radial" and f["stops"][0][1] == "#ff0000", "fill type -> radial gradient keeps the stops")
drag(c0.x(), c0.y(), c0.x() + 1.5, c0.y())
f = shape(first_id)["fill"]
check(near(f["vector"][0], (c0.x(), c0.y())) and near(f["vector"][1], (c0.x() + 1.5, c0.y())), "gradient tool on radial: centre -> edge")
check("radialGradient" in core.svg_text(w.doc), "SVG contains the radial gradient")
check(not core.render_image(w.doc, 300).isNull(), "render with radial gradient")

# ---------------------------------------------------------------- direct selection
w.set_tool("direct")
w.set_sel([first_id])
w.set_edit(first_id)
ns = [list(x) for x in nodes(first_id)]
click(ns[0][0], ns[0][1])
click(ns[2][0], ns[2][1], SHIFT)
check(w.node_sel == {(0, 0), (0, 2)}, "direct: Shift+click selects a second anchor (%s)" % sorted(w.node_sel))
drag(ns[0][0], ns[0][1], ns[0][0] + 0.5, ns[0][1] + 0.25)
nn = nodes(first_id)
check(near(nn[0][:2], (ns[0][0] + 0.5, ns[0][1] + 0.25), 0.03) and near(nn[2][:2], (ns[2][0] + 0.5, ns[2][1] + 0.25), 0.03)
      and near(nn[1][:2], ns[1][:2], 1e-9), "direct: dragging moves all selected anchors (and only them)")
sm = list(nn[1])                                 # smooth node from the pen test
click(sm[0], sm[1])
drag(sm[4], sm[5], sm[4], sm[5] + 1.0)
check(w.is_smooth(nodes(first_id)[1]), "direct: dragging a smooth handle keeps the point smooth")
click(nodes(first_id)[1][0], nodes(first_id)[1][1])
w.delete()
check(len(nodes(first_id)) == 2, "direct: Delete removes the selected anchor")
w.undo()
check(len(nodes(first_id)) == 3, "direct: undo brings the anchor back")
w.nudge(0.1, 0)
w.undo()

# direct on an ellipse anchor converts it to a path in ONE undo step
u0 = len(w.undo_stack)
w.set_sel([eid])
w.set_edit(eid)
q = w.ellipse_node_points(shape(eid))[0]
drag(q.x(), q.y(), q.x() + 0.3, q.y())
check(shape(eid)["type"] == "path" and len(w.undo_stack) == u0 + 1, "direct: dragging an ellipse anchor = path, one undo step")
w.undo()
check(shape(eid)["type"] == "ellipse", "direct: undo gives the ellipse back")

# ---------------------------------------------------------------- layers / clip / opacity / move to layer
w.add_layer()
check(len(w.doc["layers"]) == 2 and w.cur_layer == 1, "layers: new layer on top")
w.set_tool("ellipse")
drag(6, 3.5, 8, 4.5, ALT)
top_shape = shapes()[-1]
check(core.layer_of(w.doc, top_shape["id"]) == 1, "layers: new shape goes into the current layer")
w.set_sel([top_shape["id"]])
w.move_to_layer(0)
check(core.layer_of(w.doc, top_shape["id"]) == 0, "layers: move to another layer")
w.undo()
w.doc["layers"][1]["clip"] = eid
w.doc["layers"][1]["opacity"] = 50
w.refresh_all()
check(not core.render_image(w.doc, 400).isNull(), "render with clip + layer opacity")

# ---------------------------------------------------------------- typing in fields never triggers tool keys
w.set_tool("select")
w.set_sel([eid])
w.selection_changed()
w.activateWindow()
app.processEvents()
w.view.setFocus()
app.processEvents()
QTest.keyClick(vp, Qt.Key_P)
shortcuts_work = w.tool == "pen"
w.set_tool("select")
w.p_name.setFocus()
app.processEvents()
if shortcuts_work and QApplication.focusWidget() is w.p_name:
    w.p_name.selectAll()
    QTest.keyClicks(w.p_name, "pv")
    check(w.tool == "select" and w.p_name.text() == "pv", "typing P/V in the name box does not switch tools (%s)" % w.tool)
    QTest.keyClick(w.p_name, Qt.Key_Return)
    check(shape(eid)["name"] == "pv", "name box renames the shape")
else:
    print("SKIP shortcut-vs-typing test (shortcuts %s, focus %s)" % (shortcuts_work, QApplication.focusWidget()))
w.view.setFocus()

# ---------------------------------------------------------------- save / open / export
out = tempfile.mkdtemp(prefix="eyedecal_gui_")
save_target = {}


class FakeFD(QFileDialog):
    @staticmethod
    def getSaveFileName(*a, **k):
        return save_target["path"], save_target["filter"]


class FakeMB(QMessageBox):
    information = staticmethod(lambda *a, **k: None)
    warning = staticmethod(lambda *a, **k: None)
    question = staticmethod(lambda *a, **k: QMessageBox.Yes)


real_fd, real_mb = gui.QFileDialog, gui.QMessageBox
gui.QFileDialog, gui.QMessageBox = FakeFD, FakeMB
try:
    png = os.path.join(out, "另存.png")
    save_target.update(path=png, filter="PNG 图片 (*.png)")
    w.path = None
    w.save_doc(True)
    check(os.path.exists(png) and os.path.getsize(png) > 1000 and w.path is None,
          "Save As PNG writes a picture and keeps the design unsaved")
    svg = os.path.join(out, "眼贴测试")
    save_target.update(path=svg, filter="眼贴设计 SVG (*.svg)")
    w.save_doc(True)
    check(w.path == svg + ".svg" and not w.dirty and os.path.exists(svg + ".svg"), "Save As SVG adds .svg and clears dirty")
    doc_saved = w.snapshot()
    check(w.open_path(svg + ".svg") and w.snapshot() == doc_saved, "save as SVG and reopen: identical document")
    check(len(w.doc["references"]) == 2 and w.ref_ok(0), "reopened document keeps its references")
    plain = os.path.join(out, "纯净.svg")
    core.export_svg(w.doc, plain)
    nref = len(w.doc["references"])
    w.open_path(plain)
    check(not core.has_metadata(plain) and len(w.doc["references"]) == nref + 1,
          "opening a plain SVG offers it as a reference (refs %d -> %d)" % (nref, len(w.doc["references"])))
finally:
    gui.QFileDialog, gui.QMessageBox = real_fd, real_mb

for k in ("png", "pdf", "svg", "jsx"):
    done = w.do_export(k, os.path.join(out, "e." + k), {"dpi": 600, "bleed": 0.3, "mirror": True, "under": True})
    check(all(os.path.getsize(x) > 200 for x in done), "export %s -> %d file(s)" % (k, len(done)))
check(b"/Separation /White" in open(os.path.join(out, "e_白底.pdf"), "rb").read(), "white PDF is a /White spot plate")

# ---------------------------------------------------------------- v2.6: prepress (export options, A4 sheet, preflight)
dlg = gui.ExportDialog(w, "pdf", w.doc, {"under": False, "choke": 0.05})
check(not dlg.choke.isEnabled() and abs(dlg.choke.value() - 0.05) < 1e-9, "export dialog: choke remembered, off without white")
dlg.under.setChecked(True)
v = dlg.values()
check(dlg.choke.isEnabled() and v["choke"] == 0.05 and v["skip_translucent"], "export dialog: choke on with white")
sd = gui.SheetDialog(w, {})
sd.scales.setText("90，100%, abc, 110")
check(sd.values()["scale_list"] == [90.0, 100.0, 110.0], "sheet dialog parses sizes: %s" % sd.values()["scale_list"])
real_fd, real_sd, real_pd = gui.QFileDialog, gui.SheetDialog, gui.PreflightDialog


class AutoSheet(gui.SheetDialog):
    def exec(self):
        return gui.QDialog.Accepted


shown = []


class AutoPF(gui.PreflightDialog):
    def exec(self):
        shown.append(self.items)
        return 0


gui.QFileDialog, gui.SheetDialog, gui.PreflightDialog = FakeFD, AutoSheet, AutoPF
try:
    sheet = os.path.join(out, "整版.pdf")
    save_target.update(path=sheet, filter="PDF (*.pdf)")
    w.export_sheet()
    check(os.path.exists(sheet) and os.path.exists(os.path.join(out, "整版_White专色.pdf")), "A4 sheet: colour + White PDFs")
    check("试贴整版" in w.st_tip.text(), "A4 sheet: status says done (%s)" % w.st_tip.text()[:40])
    from eyedecal import prepress as _pp
    if _pp.cmyk_profiles():
        ed = gui.ExportDialog(w, "cmyk", w.doc, {})
        prof = ed.values()["profile"]
        check(bool(prof) and "白墨内缩" in [ed.layout().labelForField(ed.choke).text()][0], "CMYK dialog: profile chosen + white options")
        check(ed.gamut.text() != "", "CMYK dialog: gamut note shown (%s)" % ed.gamut.text()[:30])
        done = w.do_export("cmyk", os.path.join(out, "c_CMYK.pdf"), dict(ed.values(), under=True))
        check(len(done) == 2 and b"GTS_PDFX" in open(done[0], "rb").read() and b"/Separation /White" in open(done[1], "rb").read(),
              "CMYK export: PDF/X + White plate")
        save_target.update(path=os.path.join(out, "整版C.pdf"), filter="PDF (*.pdf)")
        AutoSheet.values = lambda self: dict(real_sd.values(self), cmyk_profile=prof)
        w.export_sheet()
        check(b"GTS_PDFX" in open(os.path.join(out, "整版C.pdf"), "rb").read(), "A4 sheet in CMYK")
    w.show_preflight()
    check(shown and all(k in ("ok", "warn", "info", "error") for k, _ in shown[0]), "preflight dialog runs: %s" % shown[:1])
finally:
    gui.QFileDialog, gui.SheetDialog, gui.PreflightDialog = real_fd, real_sd, real_pd

# ---------------------------------------------------------------- fixes from the VM run (v2.2)
w.deselect()
w.set_tool("pen")
w.view.setFocus()
n_shapes = len(shapes())
click(1.0, 0.6)
click(3.0, 0.6)
pid = w.pen_id
tree_ids = [w.tree.topLevelItem(i).child(j).data(0, Qt.UserRole)[1] for i in range(w.tree.topLevelItemCount())
            for j in range(w.tree.topLevelItem(i).childCount())]
check(pid is not None and pid in tree_ids, "pen: the path being drawn is in the layers panel from the first click")
check(w.p_title.text() == shape(pid)["name"] and abs(w.p_geo[0].value() - 1.0) < 0.05 and abs(w.p_geo[2].value() - 2.0) < 0.05,
      "pen: properties show the path being drawn (%s, %s)" % (w.p_title.text(), [round(x.value(), 3) for x in w.p_geo]))
check(w.st_tip.text() == gui.TOOL_TIPS["pen"], "pen: status tip is the pen tip for a new path")
QTest.keyClick(vp, Qt.Key_Return)
app.processEvents()
a, b = nodes(pid)
click(2.0, 0.6)                                  # add an anchor on the straight segment
nn = nodes(pid)
check(len(nn) == 3 and gui.retracted(nn[1], "in") and gui.retracted(nn[1], "out") and gui.retracted(nn[0], "out"),
      "pen: adding an anchor on a straight segment gives a corner point without handles")
w.undo()
w.set_tool("select")
w.set_sel([pid])
w.selection_changed()
st0 = shape(pid)["stroke"]["width"]
box = w.selection_box()
drag(box.right(), box.bottom(), box.right() + box.width(), box.bottom())
check(abs(shape(pid)["stroke"]["width"] - st0) < 1e-9, "scaling keeps the stroke width by default")
w.undo()
w.act_scale_strokes.setChecked(True)
w.toggle_scale_strokes()
box = w.selection_box()
drag(box.right(), box.bottom(), box.right() + box.width(), box.bottom() + box.height())
check(shape(pid)["stroke"]["width"] > st0 * 1.3, "scale-strokes option scales the stroke width")
w.undo()
w.act_scale_strokes.setChecked(False)
w.toggle_scale_strokes()
w.deselect()
check(all(not sp.isEnabled() for sp in w.p_geo), "nothing selected: position/size boxes are disabled")
check(isinstance(w.props_scroll, gui.QScrollArea) and w.props_scroll.widgetResizable(), "properties panel scrolls")
check(len(shapes()) == n_shapes + 1, "only the one test path was added")
w.set_sel([pid])
w.delete()

# ---------------------------------------------------------------- fixes from the VM run, part 2
from PySide6.QtGui import QWheelEvent
from PySide6.QtCore import QPoint
w.fit_view()
app.processEvents()
for target, notch in (((9.0, 5.0), 120), ((3.0, 2.0), -120)):
    vpos = at(*target)
    before = w.view.mapToScene(vpos)
    ev = QWheelEvent(QPointF(vpos), QPointF(vp.mapToGlobal(vpos)), QPoint(0, 0), QPoint(0, notch), Qt.NoButton, NOMOD,
                     Qt.ScrollPhase.NoScrollPhase, False)
    w.view.wheelEvent(ev)
    app.processEvents()
    after = w.view.mapToScene(vpos)
    check(abs(after.x() - before.x()) < 0.05 and abs(after.y() - before.y()) < 0.05,
          "wheel zoom keeps the point under the cursor (%.2f,%.2f -> %.2f,%.2f)" % (before.x(), before.y(), after.x(), after.y()))
w.fit_view()
img = QImage(4, 4, QImage.Format_ARGB32)
img.fill(QColor(0, 0, 0, 0))
img.setPixelColor(3, 3, QColor(200, 10, 10, 255))
check(gui.image_color(img, 1, 1) is None, "transparent pixels give no colour")
c = gui.image_color(img, 3, 3)
check(c is not None and c.name() == "#c80a0a", "a pixel next to transparent ones keeps its own colour (%s)" % (c.name() if c else None))
w.cmp_combo.setCurrentIndex(1)
check(w.cmp_view.path is not None, "compare view shows a reference")
w.doc = core.new_doc()
w.reset_after_open(None)
check(w.cmp_view.path is None and w.cmp_view.image.isNull(), "after New the compare window is emptied")

# ---------------------------------------------------------------- v2.3: drop, Ctrl+click, zoom drag, tool names
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QDropEvent, QDragEnterEvent
w.doc = core.new_doc()
w.reset_after_open(None)
app.processEvents()
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(REF)])
dpos = QPointF(at(6, 3.5))
de = QDragEnterEvent(dpos.toPoint(), Qt.CopyAction, md, Qt.LeftButton, NOMOD)
w.view.dragEnterEvent(de)
check(de.isAccepted(), "dragging a picture over the canvas is accepted")
w.view.dropEvent(QDropEvent(dpos, Qt.CopyAction, md, Qt.LeftButton, NOMOD))
app.processEvents()
check(len(w.doc["references"]) == 1 and w.doc["references"][0]["opacity"] == 1.0,
      "dropping a picture adds it as an opaque reference (%s)" % [r.get("opacity") for r in w.doc["references"]])
w.set_tool("select")
click(6, 3.5, Qt.ControlModifier)
check(w.sel_ref is None and w.sel == [], "Ctrl+click on the selected reference deselects it")
click(6, 3.5, Qt.ControlModifier)
check(w.sel_ref == 0, "Ctrl+click on a reference selects it again")
click(13.5, 7.5, Qt.ControlModifier)
check(w.sel_ref is None, "Ctrl+click on empty space deselects")
w.set_tool("zoom")
z0 = w.view.scale_px()
drag(6, 3.5, 7.5, 3.5)
check(w.view.scale_px() > z0 * 1.5, "zoom tool: dragging right zooms in (%.1f -> %.1f)" % (z0, w.view.scale_px()))
z1 = w.view.scale_px()
QTest.mouseClick(vp, Qt.RightButton, NOMOD, at(6, 3.5))
check(w.view.scale_px() < z1, "zoom tool: right-click zooms out")
w.fit_view()
check(w.tool_actions["pen"].toolTip() == gui.T("%s工具（%s）") % (gui.T("钢笔"), "P") and w.tool_actions["pen"].statusTip(),
      "tool buttons show a short name; details go to the status bar")
w.set_tool("select")

# ---------------------------------------------------------------- v2.4: digit opacity, sample size, autosave/recovery, recent
import json as _json
from eyedecal import prefs as _prefs
w.doc = core.new_doc()
w.reset_after_open(None)
w.add_reference(REF)
w.view.setFocus()
QTest.keyClick(vp, Qt.Key_4)
check(abs(w.doc["references"][0]["opacity"] - 0.4) < 1e-9, "key 4 sets the selected reference to 40 %")
QTest.keyClick(vp, Qt.Key_0)
check(abs(w.doc["references"][0]["opacity"] - 1.0) < 1e-9, "key 0 sets it back to 100 %")
w.set_tool("ellipse")
drag(2, 2, 4, 4)
QTest.keyClick(vp, Qt.Key_7)
check(abs(shapes()[-1]["opacity"] - 70) < 1e-9, "key 7 sets the selected shape to 70 %")
w.set_sample_size(2)
check(w.sample_r == 2 and w.prefs.get("sample_r") in (2, "2"), "sample size 5x5 is remembered")
w.set_sample_size(1)
w.autosave_tick()
check(os.path.exists(w.autosave.svg) and core.has_metadata(w.autosave.svg), "autosave writes the dirty document")
# a leftover autosave of a dead process is offered for recovery
dead = os.path.join(w.autosave.dir, "autosave_99999.svg")
core.save(w.doc, dead)
with open(dead[:-4] + ".json", "w", encoding="utf-8") as f:
    _json.dump({"path": None, "time": "t", "pid": 99999}, f)
orph = w.autosave.orphans()
check(len(orph) == 1 and orph[0]["pid"] == 99999, "a dead instance's autosave is found (own one is not)")
class _Yes(gui.QMessageBox):
    question = staticmethod(lambda *a, **k: gui.QMessageBox.Yes)
_real = gui.QMessageBox
gui.QMessageBox = _Yes
try:
    restored = w.offer_recovery()
finally:
    gui.QMessageBox = _real
check(restored and w.dirty and len(shapes()) == 1 and not os.path.exists(dead), "recovery restores it (dirty) and removes the leftover")
w.prefs.add_recent(REF)
w.prefs.add_recent(REF)
check(w.prefs.recent()[:1] == [os.path.normpath(REF)] and w.prefs.recent().count(os.path.normpath(REF)) == 1, "recent list: newest first, no duplicates")
w.dirty = False
w.autosave.clear()

# ---------------------------------------------------------------- screenshot for a layout check
w.dirty = False
w.set_tool("select")
w.set_sel([eid])
w.selection_changed()
w.fit_view()
app.processEvents()
w.grab().save(os.path.join(os.path.dirname(__file__), "_gui_shot.png"))
print("output:", out)
print("FAILED:", fails if fails else "none")
sys.exit(1 if fails else 0)
