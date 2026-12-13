"""End-to-end through the project layer (what the dialog calls), on the 第八版 sample in a temp project:
attach head pair -> camera -> design layers + old placement table -> four views -> generate four pieces as
background jobs (stale result refused) -> save / reopen -> round trip report -> ZBrush bundle -> head swap invalidates.
Also: bind the legacy mapping to the shipped PNGs and re-apply them."""
import json
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
import numpy as np  # noqa: E402

from eyedecal import head_fit as HF, head_project as HP, review as RV, set_jobs as SJ, set_print as P  # noqa: E402
from eyedecal import set_project as SP, zb_delivery as ZB  # noqa: E402
from test_head_fit import BOX  # noqa: E402

FAILED = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


def main():
    case = os.environ.get("EYEDECAL_CASE_DIR")
    if not case or not os.path.isdir(case):
        print("SKIP: EYEDECAL_CASE_DIR not set")
        return 0
    v8 = os.path.join(case, "work", "v8")
    objdir = os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ")
    shipped = os.path.join(case, "outputs", "第八版_PS修订", "水贴")
    work = tempfile.mkdtemp(prefix="eyeset_e2e_")
    ev = os.environ.get("EYEDECAL_EVIDENCE")
    prj = SP.SetProject(stage_dir=os.path.join(work, "stage"))
    t0 = time.time()
    rep = HP.attach_head(prj, os.path.join(objdir, "Upright.obj"), os.path.join(objdir, "Original.obj"))
    check(rep["ok"] and prj.data["head"]["verified"], "head pair attached and verified (%.1f s)" % (time.time() - t0))
    cam = HF.camera("original", (0, 0, -1), (0, 1, 0), (9.99036964, 102.53559413, 0), (760 / 47.3) / 1520, (1520, 1040))
    prj.data["head"]["camera"] = cam
    pls = HP.import_uvplan(prj, os.path.join(v8, "uvplan.json"))
    canvas = {"L": [8.0, 6.4], "R": [8.0, 6.4], "BL": [9.0, 3.0], "BR": [9.0, 3.0]}
    for pid in ("L", "R", "BL", "BR"):
        brow = pid.startswith("B")
        HP.set_design(prj, pid, os.path.join(v8, "design%s.png" % pid), pid[-1], 4.0, (0.0, 1240.0),
                      placement=pls[pid[-1]], center=[380.0, -175.0 if brow else 270.0],
                      axis_half=[145.0 if brow else 160.0, 0.0], box=BOX[pid], canvas_mm=canvas[pid])
    vw = HP.views(prj, (760, 520))
    check(set(vw) == {"original", "upright", "left32", "right32"} and all((im != 128).any() for im in vw.values()),
          "four quick views rendered from one drawing")

    # generate the four pieces as background jobs
    jobs_dir = os.path.join(work, "jobs")
    os.makedirs(jobs_dir)
    hist = SP.SetHistory()
    t0 = time.time()
    for pid in ("L", "R", "BL", "BR"):
        ih = HP.input_hash(prj, pid)
        d, req = SJ.new_job(jobs_dir, prj.data["id"], 0, "unfold", pid, ih, HP.job_payload(prj, pid))
        code = SJ.run_sync(d)
        ok, res = SJ.read_result(d, {"project": prj.data["id"], "part": pid, "inputHash": HP.input_hash(prj, pid), "task": req["task"]})
        check(code == 0 and ok, "%s generated in a separate process (%s)" % (pid, "ok" if ok else res))
        if ok:
            SP.apply_set_change(prj, hist, pid, "generate", lambda: HP.accept_generated(prj, pid, d, res))
    print("    generation %.0f s" % (time.time() - t0))
    for pid in ("L", "R", "BL", "BR"):
        new = RV.load_rgba_np(prj.part_file(pid))
        old = RV.load_rgba_np(os.path.join(shipped, [n for n, k in SP.FILE_NAMES.items() if k == pid][0]))
        check(new.shape == old.shape and np.abs(new.astype(int) - old.astype(int)).mean() < 0.05,
              "%s generated piece = shipped 第八版 piece (mean |d| %.4f)" % (pid, np.abs(new.astype(int) - old.astype(int)).mean()))
    # a stale job: the placement changes after submission
    ih_old = HP.input_hash(prj, "L")
    d2, req2 = SJ.new_job(jobs_dir, prj.data["id"], 0, "unfold", "L", ih_old, HP.job_payload(prj, "L"))
    prj.data["head"]["designs"]["L"]["placement"] = dict(pls["L"], angle=pls["L"]["angle"] + 2)
    SJ.run_sync(d2)
    ok, why = SJ.read_result(d2, {"project": prj.data["id"], "part": "L", "inputHash": HP.input_hash(prj, "L")})
    check(not ok, "result computed for the old placement is refused after the placement changed (%s)" % why)
    prj.data["head"]["designs"]["L"]["placement"] = pls["L"]

    # save / reopen with head, designs, charts
    path = os.path.join(work, "工程", "第八版 头模.eyeset")
    os.makedirs(os.path.dirname(path))
    prj.save(path)
    prj.release_lock()
    p2 = SP.SetProject.open(path, stage_dir=tempfile.mkdtemp(dir=work))
    check(not p2.missing_assets and p2.data["head"]["camera"] == cam and all(p2.data["parts"][k]["chart"] for k in SP.PART_IDS),
          "reopen: head OBJs, designs and charts all inside the project")
    rt = HP.roundtrip(p2)
    for pid, r in rt["parts"].items():
        check(r["pass"], "round trip %s: zero MAE %.3f, best offset %s" % (pid, r["zero"], r["bestOffset"]))
    if ev:
        d = os.path.join(ev, "M5M6_工程流程")
        os.makedirs(d, exist_ok=True)
        for k in ("direct", "reapply", "diff"):
            RV.save_rgba_np(np.dstack([rt[k], np.full(rt[k].shape[:2], 255, np.uint8)]), os.path.join(d, "回贴_%s.png" % k))
        for k, im in vw.items():
            RV.save_rgba_np(np.dstack([im, np.full(im.shape[:2], 255, np.uint8)]), os.path.join(d, "视图_%s.png" % k))

    # ZBrush bundle from the project
    out = os.path.join(work, "交付", "08-ZBrush")
    os.makedirs(os.path.dirname(out))
    man = HP.zb_export(p2, out, set_export=lambda dd: P.export_set(p2, dd, 1.0))
    m2, bad = ZB.verify_bundle(out)
    rtj = json.load(open(os.path.join(out, "对照", "回贴检查.json"), encoding="utf-8"))
    check(not bad and man["checks"]["psdIsFlippedOnce"] and all(r["pass"] for r in rtj.values()),
          "ZBrush bundle written and verified (%d files)" % len(m2["files"]))
    if ev:
        dst = os.path.join(ev, "M6_交付包样例")
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(out, dst, ignore=shutil.ignore_patterns("*.obj"))      # OBJ copies are 22 MB each: listed only
        with open(os.path.join(dst, "说明_OBJ未复制.txt"), "w", encoding="utf-8") as f:
            f.write("证据副本里省略了两个 22 MB 的 OBJ（manifest.json 里有它们的哈希）。完整包在测试临时目录。\n")

    # head swap: placements / mappings lose their verified state
    old5 = os.path.join(case, "outputs", "第五版_头模试贴", "头模_OBJ")
    o5 = sorted(f for f in os.listdir(old5) if f.lower().endswith(".obj")) if os.path.isdir(old5) else []
    if len(o5) >= 2:
        rep5 = HP.attach_head(p2, os.path.join(old5, o5[0]), os.path.join(old5, o5[1]))
        check(p2.data["head"]["invalid"] and all(p2.data["parts"][k]["chart"].get("stale") for k in SP.PART_IDS)
              and not any(d["verified"] for d in p2.data["head"]["designs"].values()),
              "changing the head keeps the drawings, marks placements and mappings for re-verification")

    # legacy mapping bound to the shipped PNGs
    p3 = SP.SetProject(stage_dir=os.path.join(work, "stage3"))
    for pid, f in SP.match_files(SP.pngs_in(shipped))[0].items():
        p3.set_png_part(pid, f)
    HP.attach_head(p3, os.path.join(objdir, "Upright.obj"), os.path.join(objdir, "Original.obj"))
    p3.data["head"]["camera"] = cam
    for pid in ("L", "R", "BL", "BR"):
        HP.set_design(p3, pid, os.path.join(v8, "design%s.png" % pid), pid[-1], 4.0, (0.0, 1240.0), placement=pls[pid[-1]],
                      box=BOX[pid])
    done = HP.bind_legacy(p3, os.path.join(v8, "patch8.npz"), os.path.join(v8, "flat_reattach.npz"))
    check(done == {"L": 5255, "R": 5253, "BL": 1675, "BR": 2224}, "legacy mapping bound to the shipped pieces: %s" % done)
    rt3 = HP.roundtrip(p3)
    check(all(r["pass"] for r in rt3["parts"].values()), "shipped pieces re-applied through the legacy mapping pass: %s"
          % {k: round(v["zero"], 3) for k, v in rt3["parts"].items()})
    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
