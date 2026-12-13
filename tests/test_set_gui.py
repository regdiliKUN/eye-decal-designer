"""Set mode in the real main window (offscreen): import four PNGs, switch parts, PNG part refuses vector edits,
replace one part, cross-part undo/redo including an editable part, save / reopen via open_path, language-switch path,
leaving set mode restores the single-design editor. Message boxes and file dialogs are answered by the test."""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
if not os.environ.get("EYEDECAL_TESTHOOK"):
    os.environ["EYEDECAL_TESTHOOK"] = tempfile.mkdtemp(prefix="eyeset_hook_")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from eyedecal import core, gui, set_ui  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402
from test_set_project import make_example, write_png  # noqa: E402

FAILED = []
MSGS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


ANSWER = {"question": QMessageBox.Discard}
QMessageBox.question = staticmethod(lambda *a, **k: (MSGS.append(a[2] if len(a) > 2 else ""), ANSWER["question"])[1])
QMessageBox.information = staticmethod(lambda *a, **k: MSGS.append(a[2] if len(a) > 2 else ""))
QMessageBox.warning = staticmethod(lambda *a, **k: MSGS.append(a[2] if len(a) > 2 else ""))
SAVE_TO = {"path": None}
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (SAVE_TO["path"], ""))


def main():
    work = tempfile.mkdtemp(prefix="eyeset_gui_")
    src = os.environ.get("EYEDECAL_V8_DIR")
    folder = src if src and os.path.isdir(src) else make_example(os.path.join(work, "ex"))
    w = gui.MainWindow()
    w.show()
    app.processEvents()
    single_snapshot = w.snapshot()

    slots, _, _ = SP.match_files(SP.pngs_in(folder))
    ctl = set_ui.import_assign(w, slots)
    app.processEvents()
    check(ctl is not None and w.setc is ctl and ctl.prj.complete(), "import four PNGs opens set mode, four parts")
    check(ctl.dock.isVisible() and ctl.panel.list.count() == 4, "眉眼套件 dock with four rows")
    check("未绑定头模" in ctl.panel.list.item(0).text(), "flat parts say 可印，未绑定头模")
    check(len(ctl.hist.undo_list) == 1, "the whole import is one undo step")

    # switching parts shows each one at true size, not an edit
    for pid in SP.PART_IDS:
        ctl.panel.list.setCurrentRow(SP.PART_IDS.index(pid))
        app.processEvents()
        p = ctl.prj.data["parts"][pid]
        check(ctl.cur == pid and abs(w.doc["width"] - p["mm"][0]) < 1e-9 and w.doc["references"][0]["path"] == ctl.prj.part_file(pid),
              "canvas shows %s at %.2f x %.2f mm" % (pid, w.doc["width"], w.doc["height"]))
    check(len(ctl.hist.undo_list) == 1 and ctl.dirty, "switching parts adds no undo step")

    # a PNG part refuses vector edits
    ctl.show_part("L")
    before = w.snapshot()
    w.change(lambda: core.new_shape(w.doc, "ellipse") and w.doc["layers"][0]["shapes"].append(core.new_shape(w.doc, "ellipse")))
    check(w.snapshot() == before and len(ctl.hist.undo_list) == 1, "drawing on a printed PNG part is put back (no history entry)")

    # replace only R
    newR = os.path.join(work, "新 右眼.png")
    write_png(newR, 160, 128, lambda x, y: (0, 120, 200, 255) if 30 < x < 130 and 20 < y < 110 else (0, 0, 0, 0), dpm=20000)
    old = {k: ctl.prj.data["parts"][k]["sha256"] for k in SP.PART_IDS}
    ctl.put_png("R", newR)
    now = {k: ctl.prj.data["parts"][k]["sha256"] for k in SP.PART_IDS}
    check(now["R"] == SP.sha256_file(newR) and all(now[k] == old[k] for k in ("L", "BL", "BR")), "replace R only")

    # editable part: copy the template eye into BL as a design part, edit it on the canvas
    tpl = core.load_template()
    ctl.set_change("BL", "copy", lambda: ctl.prj.set_doc_part("BL", tpl, "design"))
    ctl.show_part("BL")
    check(not ctl.view_readonly and w.doc["width"] == tpl["width"], "editable part is edited on the canvas")
    n0 = sum(len(L["shapes"]) for L in w.doc["layers"])

    def add():
        s = core.new_shape(w.doc, "ellipse")
        s["ellipse"] = [1, 1, .5, .5]
        w.doc["layers"][-1]["shapes"].append(s)
    w.change(add)
    check(sum(len(L["shapes"]) for L in w.doc["layers"]) == n0 + 1 and ctl.hist.undo_list[-1]["kind"] == "doc", "edit recorded for BL")
    ctl.show_part("L")                     # go elsewhere, then undo goes back to BL
    w.undo()
    check(ctl.cur == "BL" and sum(len(L["shapes"]) for L in w.doc["layers"]) == n0, "Ctrl+Z jumps back to BL and undoes its edit")
    w.undo()                               # undo the copy-into-BL
    check(ctl.prj.data["parts"]["BL"]["type"] == "png" and ctl.prj.data["parts"]["BL"]["sha256"] == old["BL"],
          "next undo restores the original BL PNG")
    w.undo()                               # undo the R replacement
    check(ctl.prj.data["parts"]["R"]["sha256"] == old["R"], "next undo restores R")
    w.redo()
    w.redo()
    w.redo()
    check(ctl.prj.data["parts"]["R"]["sha256"] == SP.sha256_file(newR) and ctl.prj.data["parts"]["BL"]["type"] == "eye-svg"
          and sum(len(L["shapes"]) for L in ctl.docs["BL"]["layers"]) == n0 + 1, "three redos bring R, BL copy and the BL edit back")

    # save (Ctrl+S) to a Chinese path with spaces, close, reopen through open_path
    SAVE_TO["path"] = os.path.join(work, "工程 目录", "测试 套件.eyeset")
    os.makedirs(os.path.dirname(SAVE_TO["path"]))
    check(w.save_doc() and not ctl.dirty and os.path.exists(SAVE_TO["path"]), "Ctrl+S saves the set")
    check(w.windowTitle().startswith("测试 套件.eyeset"), "title shows the set: " + w.windowTitle())
    saved = {k: ctl.prj.data["parts"][k]["sha256"] for k in SP.PART_IDS}
    check(set_ui.close_set(w) and w.setc is None and not w.findChildren(type(ctl.dock), "eyeset"), "close set: dock gone, single mode back")
    check(json.loads(w.snapshot())["layers"][0]["shapes"] == [] and w.path is None, "single-design editor is a fresh document again")
    w.open_path(SAVE_TO["path"])
    app.processEvents()
    c2 = w.setc
    check(c2 is not None and {k: c2.prj.data["parts"][k]["sha256"] for k in SP.PART_IDS} == saved, "reopen via open_path: same parts")
    c2.show_part("BL")
    check(sum(len(L["shapes"]) for L in w.doc["layers"]) == n0 + 1, "edited BL design part reopens with the edit")
    # language switch keeps the set path in the restart arguments
    check((w.setc.prj.path if w.setc else None) == os.path.abspath(SAVE_TO["path"]), "restart argument would be the set file")

    # a second window on the same set (another process holds the lock) opens read-only
    lock = SAVE_TO["path"] + ".lock"
    check(os.path.exists(lock), "lock file while open")
    c2.prj.release_lock()
    open(lock, "w").write(str(os.getppid()))
    p2 = SP.SetProject.open(SAVE_TO["path"], stage_dir=tempfile.mkdtemp(dir=work))
    check(p2.readonly, "second process sees the set read-only")
    os.remove(lock)

    # opening a single SVG leaves set mode
    svg = os.path.join(work, "单稿.svg")
    core.save(core.load_template(), svg)
    ANSWER["question"] = QMessageBox.Discard
    w.open_path(svg)
    check(w.setc is None and w.path == svg, "opening a single SVG leaves set mode")
    check(len(w.doc["layers"]) > 0 and w.dock_compare is not None, "old editor intact")
    w.close()
    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
