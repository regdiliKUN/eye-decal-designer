"""M5 acceptance (EYEDECAL_CASE_DIR = <第八版样本目录>, read-only; outputs only in a temp dir).

Report A "旧映射回放": legacy charts imported (unique face/corner match), the four 第八版 PNGs re-applied with the
built-in renderer and compared with the direct texture in the same camera.
Report B "新求解回贴": new ARAP charts from the design layers, new PNGs baked, re-applied the same way.
Detector self-test on the archived Blender pictures (section 7.3 numbers), and planted faults: mirrored chart,
lost dot, wrong head, stale job."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
import numpy as np  # noqa: E402

from eyedecal import head_fit as HF, render3d as R3, review as RV, unfold as UF  # noqa: E402
from test_head_fit import BOX, v8_setup  # noqa: E402

FAILED = []
REPORT = {"A": {}, "B": {}, "detector": {}, "faults": {}}


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


TABLE = [("posed_crop.png", "roundtrip.png", "左瞳区", (155, 337, 140, 405), 0.270),
         ("posed_crop.png", "roundtrip.png", "右瞳区", (973, 1153, 432, 663), 0.267),
         ("posed_brows.png", "round_brows.png", "左眉", (280, 680, 92, 308), 0.291),
         ("posed_brows.png", "round_brows.png", "右眉", (1055, 1505, 372, 588), 0.320),
         ("posed_brows.png", "round_brows.png", "左眼", (183, 617, 236, 600), 0.265),
         ("posed_brows.png", "round_brows.png", "右眼", (992, 1408, 494, 846), 0.290)]
FILES = {"L": "画面左_眼贴.png", "R": "画面右_眼贴.png", "BL": "画面左_眉毛.png", "BR": "画面右_眉毛.png"}
CANVAS = {"L": (8.0, 6.4), "R": (8.0, 6.4), "BL": (9.0, 3.0), "BR": (9.0, 3.0)}


def main():
    case = os.environ.get("EYEDECAL_CASE_DIR")
    if not case or not os.path.isdir(case):
        print("SKIP: EYEDECAL_CASE_DIR not set")
        return 0
    v8 = os.path.join(case, "work", "v8")
    shipped = os.path.join(case, "outputs", "第八版_PS修订", "水贴")
    work = tempfile.mkdtemp(prefix="eyeset_m5_")
    ev = os.environ.get("EYEDECAL_EVIDENCE")
    evd = os.path.join(ev, "M5_回贴") if ev else os.path.join(work, "evidence")
    os.makedirs(evd, exist_ok=True)

    # ---- detector self-test on the archived pictures
    imgs = {}
    for a, b, name, (x0, x1, y0, y1), want in TABLE:
        A = imgs.setdefault(a, RV.load_rgba_np(os.path.join(v8, a)))
        B = imgs.setdefault(b, RV.load_rgba_np(os.path.join(v8, b)))
        r = UF.offset_check(A, B, (x0, x1, y0, y1))
        REPORT["detector"][name] = r
        check(round(r["zero"], 3) == want and r["bestOffset"] == [0, 0],
              "7.3 %s: zero-offset MAE %.3f (table %.3f), best offset %s" % (name, r["zero"], want, r["bestOffset"]))
    B = imgs["roundtrip.png"]
    Bs = np.zeros_like(B)
    Bs[:, 2:] = B[:, :-2]
    r = UF.offset_check(imgs["posed_crop.png"], Bs, (155, 337, 140, 405))
    check(r["bestOffset"] == [2, 0], "copy shifted right 2 px is detected as (+2, 0)")
    flat = np.full((100, 100, 4), 200, np.uint8)
    check(not UF.offset_check(flat, flat, (20, 80, 20, 80))["decidable"], "flat colour area is reported as undecidable")

    # ---- head, camera, design
    mesh_b = HF.read_obj(os.path.join(v8, "input", "原位置头.obj"))
    mesh_a = HF.read_obj(os.path.join(v8, "input", "摆正位置头.obj"))
    cam, pls, plan = v8_setup(case)
    tris, src_face, src_corners = HF.triangulate(mesh_b)
    designs = {k: RV.load_rgba_np(os.path.join(v8, "design%s.png" % k)) for k in FILES}
    D2PX = (4.0, np.array([0.0, 310 * 4.0]))
    vis = HF.visible_faces(mesh_b["v"], tris, cam)
    dco = {s: HF.design_coords(pls[s], HF.camera_plane(cam, mesh_b["v"])) for s in "LR"}
    cams = {"crop": cam,
            "brows": HF.camera("original", (0, 0, -1), (0, 1, 0), (9.15, 103.2, 0), 18.6 / 1600, (1600, 1200))}

    def direct(camx, des=designs, V=mesh_b["v"]):
        L = [{"img": des[k], "vertexUV": dco[k[-1]] * D2PX[0] + D2PX[1], "faces": vis} for k in ("BL", "BR", "L", "R")]
        return R3.shade(V, tris, camx, R3.rasterize(V, tris, camx), L)

    def reapply(camx, charts, pngs, V=mesh_b["v"]):
        L = []
        for k in ("BL", "BR", "L", "R"):
            ch = charts[k]
            full = np.zeros((len(tris), 3, 2))
            faces = np.zeros(len(tris), bool)
            idx, uvpx = UF.on_mesh(ch, tris, pngs[k].shape[1::-1], lookup)
            full[idx] = uvpx
            faces[idx] = True
            L.append({"img": pngs[k], "cornerUV": full, "faces": faces})
        return R3.shade(V, tris, camx, R3.rasterize(V, tris, camx), L)

    lookup = {}
    for i, t in enumerate(tris):
        lookup.setdefault(tuple(sorted(t)), i)

    def tri_index(ch):
        return np.array([lookup[tuple(sorted(t))] for t in ch["vertexIds"]])

    REGIONS = {"crop": [r for r in TABLE if r[0] == "posed_crop.png"], "brows": [r for r in TABLE if r[0] == "posed_brows.png"]}

    def compare(tag, rep, charts, pngs, V=mesh_b["v"], des=designs, save=True):
        ok = True
        for cname, camx in cams.items():
            A = direct(camx, des, V)
            Bimg = reapply(camx, charts, pngs, V)
            if save:
                RV.save_rgba_np(np.dstack([A, np.full(A.shape[:2], 255, np.uint8)]), os.path.join(evd, "%s_直接贴图_%s.png" % (tag, cname)))
                RV.save_rgba_np(np.dstack([Bimg, np.full(A.shape[:2], 255, np.uint8)]), os.path.join(evd, "%s_四片回贴_%s.png" % (tag, cname)))
                d = np.clip(np.abs(A.astype(int) - Bimg.astype(int)) * 8, 0, 255).astype(np.uint8)
                RV.save_rgba_np(np.dstack([d, np.full(A.shape[:2], 255, np.uint8)]), os.path.join(evd, "%s_差异x8_%s.png" % (tag, cname)))
            for _, _, name, rect, _ in REGIONS[cname]:
                r = UF.offset_check(np.dstack([A, A[..., :1]]), np.dstack([Bimg, Bimg[..., :1]]), rect)
                rep[name] = r
                ok &= r["bestOffset"] == [0, 0] and r["zero"] <= 1.0
        return ok

    # ---- A: legacy mapping replay
    t0 = time.time()
    legacy = {}
    for k in FILES:
        ch = UF.import_legacy(os.path.join(v8, "patch8.npz"), os.path.join(v8, "flat_reattach.npz"), mesh_b, CANVAS[k], k)
        legacy[k] = ch
        REPORT["A"].setdefault("charts", {})[k] = {"triangles": len(ch["vertexIds"]), "maxDiffToArchive": ch["legacyMaxDiff"]}
    counts = [len(legacy[k]["vertexIds"]) for k in ("L", "R", "BL", "BR")]
    check(counts == [5255, 5253, 1675, 2224], "legacy charts matched uniquely to original faces/corners: %s" % counts)
    check(max(legacy[k]["legacyMaxDiff"] for k in FILES) < 1e-12, "corner UVs u=0.5+x/W, v=0.5-y/H equal the archived arrays")
    pngs = {k: RV.load_rgba_np(os.path.join(shipped, f)) for k, f in FILES.items()}
    okA = compare("A旧映射", REPORT["A"], legacy, pngs)
    for name, r in REPORT["A"].items():
        if name != "charts":
            print("    A %s: zero MAE %.3f, best %s" % (name, r["zero"], r["bestOffset"]))
    check(okA, "A: six regions best offset (0,0) and MAE <= 1.0 (legacy replay, %.0f s)" % (time.time() - t0))

    # ---- B: new solve from the design layers
    t0 = time.time()
    new_charts, new_pngs = {}, {}
    for k in ("L", "R", "BL", "BR"):
        brow = k.startswith("B")
        pl = pls[k[-1]]
        center = np.array([380.0, -175.0]) if brow else np.array([380.0, 270.0])
        sel, d = HF.select_patch(mesh_b["v"], tris, cam, pl, BOX[k], center, vis)
        ch, st = UF.solve_chart(mesh_a["v"], tris, src_face, src_corners, sel, d, center,
                                np.array([145.0 if brow else 160.0, 0.0]), CANVAS[k], pl["scale"], BOX[k])
        rgba, cov, brep = UF.bake(ch, designs[k], D2PX)
        probs = UF.coverage_check(ch, designs[k], D2PX, rgba)
        new_charts[k], new_pngs[k] = ch, rgba
        open(os.path.join(evd, "B新求解_%s.png" % FILES[k][:-4]), "wb").write(UF.png_bytes(rgba, 200))
        old = pngs[k]
        diff = np.abs(rgba.astype(int) - old.astype(int))
        st.update(coverageProblems=probs, maxDiffToShipped=int(diff.max()), meanDiffToShipped=float(diff.mean()))
        REPORT["B"].setdefault("charts", {})[k] = st
        check(not probs and st["flipped"] == 0, "B %s: %d triangles, edge p95 %.3f%%, no flips, every design piece present; "
              "vs shipped PNG mean |d| %.3f" % (k, st["triangles"], st["edgeP95Pct"], st["meanDiffToShipped"]))
    okB = compare("B新求解", REPORT["B"], new_charts, new_pngs)
    for name, r in REPORT["B"].items():
        if name != "charts":
            print("    B %s: zero MAE %.3f, best %s" % (name, r["zero"], r["bestOffset"]))
    check(okB, "B: six regions best offset (0,0) and MAE <= 1.0 (new solve, %.0f s)" % (time.time() - t0))

    # ---- planted faults
    mir = dict(legacy["L"])
    mir["flatXYmm"] = legacy["L"]["flatXYmm"] * [-1, 1]
    mir["cornerUV"] = UF.corner_uv(mir["flatXYmm"], 8.0, 6.4)
    rep = {}
    compare("故障_镜像", rep, dict(legacy, L=mir), pngs, save=False)
    r = rep["左瞳区"]
    check(r["zero"] > 1.0, "mirrored L chart caught: left pupil MAE %.2f, best %s" % (r["zero"], r["bestOffset"]))
    REPORT["faults"]["mirror"] = r
    lost = pngs["L"].copy()
    lost[905:940, 505:540] = 0                         # the small dot at x 511-533, y 912-931
    probs = UF.coverage_check(legacy["L"], designs["L"], D2PX, lost)
    check(any(p["problem"] == "missing" for p in probs), "lost dot caught by the coverage check: %s" % probs[:1])
    REPORT["faults"]["lostDot"] = probs
    old5 = os.path.join(case, "outputs", "第五版_头模试贴", "头模_OBJ")
    o5 = sorted(f for f in os.listdir(old5) if f.lower().endswith(".obj")) if os.path.isdir(old5) else []
    if o5:
        other = HF.read_obj(os.path.join(old5, o5[-1]))
        same = HF.fingerprints(other)["topology"] == HF.fingerprints(mesh_b)["topology"]
        pair = HF.check_pair(mesh_a, other)
        rep = {}
        compare("故障_换头", rep, legacy, pngs, V=other["v"], save=False)
        worst = max(v["zero"] for v in rep.values())
        check(not pair["ok"], "wrong head (第五版, same topology %s) refused by the pair check before any re-apply" % same)
        REPORT["faults"]["wrongHead"] = {"pairOk": pair["ok"], "worstMAE": worst}
        print("    (for the record: re-applying on that head anyway gives worst MAE %.2f)" % worst)
    from eyedecal import set_jobs as SJ
    jr = SJ.selftest_stale(work)
    check(jr["stale_rejected"] and jr["fresh_accepted"], "late result of an old job is rejected; the current one is accepted")
    REPORT["faults"]["staleJob"] = jr

    with open(os.path.join(evd, "M5_报告.json"), "w", encoding="utf-8") as f:
        json.dump(REPORT, f, ensure_ascii=False, indent=1, default=float)
    print("evidence:", evd)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
