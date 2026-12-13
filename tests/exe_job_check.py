"""Packaged-exe check of the background job path: prepare an unfold job for 第八版 L with the project layer, run it with
`<exe> --job <dir>`, accept the result only through the identity/hash check, compare with the shipped PNG.
Args: <exe> <case dir> <work dir>."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication(sys.argv)
import numpy as np  # noqa: E402

from eyedecal import head_fit as HF, head_project as HP, review as RV, set_jobs as SJ, set_project as SP  # noqa: E402
from test_head_fit import BOX  # noqa: E402

exe, case, work = sys.argv[1:4]
os.makedirs(work, exist_ok=True)
v8 = os.path.join(case, "work", "v8")
objdir = os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ")
prj = SP.SetProject(stage_dir=os.path.join(work, "stage"))
HP.attach_head(prj, os.path.join(objdir, "Upright.obj"), os.path.join(objdir, "Original.obj"))
prj.data["head"]["camera"] = HF.camera("original", (0, 0, -1), (0, 1, 0), (9.99036964, 102.53559413, 0), (760 / 47.3) / 1520, (1520, 1040))
pls = HP.import_uvplan(prj, os.path.join(v8, "uvplan.json"))
HP.set_design(prj, "L", os.path.join(v8, "designL.png"), "L", 4.0, (0.0, 1240.0), placement=pls["L"], center=[380.0, 270.0],
              axis_half=[160.0, 0.0], box=BOX["L"], canvas_mm=[8.0, 6.4])
d, req = SJ.new_job(os.path.join(work, "jobs"), prj.data["id"], 0, "unfold", "L", HP.input_hash(prj, "L"), HP.job_payload(prj, "L"))
code = subprocess.run([exe, "--job", d], timeout=600).returncode
ok, res = SJ.read_result(d, {"project": prj.data["id"], "part": "L", "inputHash": HP.input_hash(prj, "L"), "task": req["task"]})
new = RV.load_rgba_np(os.path.join(d, "piece.png"))
old = RV.load_rgba_np(os.path.join(case, "outputs", "第八版_PS修订", "水贴", "画面左_眼贴.png"))
mae = float(np.abs(new.astype(int) - old.astype(int)).mean())
print("exe --job exit", code, "accepted", ok, "edge p95 %.3f%%" % res["metrics"]["edgeP95Pct"] if ok else res, "mean |d| vs shipped %.4f" % mae)
sys.exit(0 if code == 0 and ok and mae < 0.05 else 1)
