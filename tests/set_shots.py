"""Evidence screenshots of set mode (offscreen Qt grab, no real input): panel with the four parts, preflight dialog."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("EYEDECAL_LANG", "zh")
os.environ.setdefault("EYEDECAL_TESTHOOK", tempfile.mkdtemp(prefix="eyeset_shot_"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)
from eyedecal import gui, set_ui  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
gui.setup_app(app)
w = gui.MainWindow()
w.resize(1600, 1000)
w.show()
slots, _, _ = SP.match_files(SP.pngs_in(src))
ctl = set_ui.import_assign(w, slots)
ctl.prj.data["calibration"] = {"mode": "head", "modelWidthUnits": 18.357, "mmPerUnit": 1.0, "actualWidthMm": 20.0, "scalePct": 100}
ctl.refresh()
ctl.show_part("L")
for _ in range(5):
    app.processEvents()
w.grab().save(os.path.join(out, "套件面板_左眼.png"))
dlg = set_ui.SetPreflightDialog(ctl)
dlg.show()
for i in range(dlg.tree.topLevelItemCount()):
    f = dlg.tree.topLevelItem(i).data(0, 0x0100)
    if f and f.get("kind") == "crumb" and f.get("partId") == "L" and f.get("scalePct") == 100:
        dlg.tree.setCurrentItem(dlg.tree.topLevelItem(i))
        break
for _ in range(5):
    app.processEvents()
dlg.grab().save(os.path.join(out, "套件印前检查_小点.png"))
print("shots in", out)
