"""Smoke test of the head dialog in a real (offscreen) window: quick preview, background generation through QProcess,
round-trip check; screenshots as evidence. Args: <case dir> <evidence dir>."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("EYEDECAL_LANG", "zh")
os.environ.setdefault("EYEDECAL_TESTHOOK", tempfile.mkdtemp(prefix="eyeset_hshot_"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from eyedecal import gui, head_fit as HF, head_project as HP, head_ui, set_ui  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402
from test_head_fit import BOX  # noqa: E402

case, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
v8 = os.path.join(case, "work", "v8")
objdir = os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ")
gui.setup_app(app)
w = gui.MainWindow()
w.show()
ctl = set_ui.new_set(w)
prj = ctl.prj
HP.attach_head(prj, os.path.join(objdir, "Upright.obj"), os.path.join(objdir, "Original.obj"))
prj.data["head"]["camera"] = HF.camera("original", (0, 0, -1), (0, 1, 0), (9.99036964, 102.53559413, 0), (760 / 47.3) / 1520, (1520, 1040))
pls = HP.import_uvplan(prj, os.path.join(v8, "uvplan.json"))
for pid in ("L", "R", "BL", "BR"):
    brow = pid.startswith("B")
    HP.set_design(prj, pid, os.path.join(v8, "design%s.png" % pid), pid[-1], 4.0, (0.0, 1240.0), placement=pls[pid[-1]],
                  center=[380.0, -175.0 if brow else 270.0], axis_half=[145.0 if brow else 160.0, 0.0], box=BOX[pid],
                  canvas_mm=[9.0, 3.0] if brow else [8.0, 6.4])
dlg = head_ui.HeadDialog(ctl)
dlg.show()
dlg.preview((760, 520))
app.processEvents()
dlg.grab().save(os.path.join(out, "头模对话框_四视图.png"))
before = len(ctl.hist.undo_list)
dlg.generate()
t0 = time.time()
while dlg.procs and time.time() - t0 < 300:
    app.processEvents()
    time.sleep(0.05)
for _ in range(10):
    app.processEvents()
ok = prj.complete() and all(prj.data["parts"][k].get("chart") for k in SP.PART_IDS)
print("generated via QProcess:", ok, "undo steps added:", len(ctl.hist.undo_list) - before, "in %.0f s" % (time.time() - t0))
print(dlg.status.text())
print(dlg.quality.text())
dlg.grab().save(os.path.join(out, "头模对话框_回贴检查.png"))
w.grab().save(os.path.join(out, "主窗口_生成后套件面板.png"))
sys.exit(0 if ok and "不通过" not in dlg.quality.text() else 1)
