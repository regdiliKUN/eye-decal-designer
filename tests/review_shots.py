"""M3 UI smoke + evidence: export for PS, import the real PSD through NotesDialog, compare window screenshot."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("EYEDECAL_LANG", "zh")
os.environ.setdefault("EYEDECAL_TESTHOOK", tempfile.mkdtemp(prefix="eyeset_rshot_"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from eyedecal import gui, review as RV, review_ui, set_ui  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402

case, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
w = gui.MainWindow()
w.show()
ctl = set_ui.import_assign(w, SP.match_files(SP.pngs_in(os.path.join(case, "outputs", "第八版_PS修订", "水贴")))[0])
v8 = os.path.join(case, "work", "v8")
work = tempfile.mkdtemp()
rec = RV.export_review(ctl.prj, os.path.join(v8, "psLayer1.png"), os.path.join(work, "ps"), "01",
                       [{"id": "head-original", "rect": [994.5, 89.5, 950, 650]}])
res = RV.import_notes(ctl.prj, rec, os.path.join(case, "outputs", "ps修改.psd"))
dlg = review_ui.NotesDialog(w, ctl.prj, rec, res)
dlg.show()
app.processEvents()
dlg.view.fit()
app.processEvents()
dlg.grab().save(os.path.join(out, "导入PS意见_原位.png"))
RV.accept_notes(ctl.prj, rec, res)
cd = review_ui.CompareDialog(ctl)
cd.show()
cd.op.setValue(100)
app.processEvents()
cd.view.fit()
app.processEvents()
cd.grab().save(os.path.join(out, "对照窗_底图加意见.png"))
print("items", [lab for lab, _, _ in cd.items], "risks", res["risks"])
