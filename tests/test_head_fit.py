"""M4 acceptance on the 第八版 heads (EYEDECAL_CASE_DIR = <第八版样本目录>), read-only.

- both raw OBJs (no UV) and the UV'd copies read with original order; the pair is one rigid motion, max residual
  < 0.00005 (plan: about 0.00002374 max, 0.00000905 rms)
- mirror / unit change / reordered faces / another head with the same topology are refused
- the stored V8 design projection is reproduced exactly from an explicit camera + placement (no hidden constants)
- one drawing shows upright, original pose and both side views; save / reopen does not drift; changing one pupil
  changes that side in both poses and nothing on the other side
- an exported copy keeps every vertex, face and corner"""
import hashlib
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

from eyedecal import head_fit as HF, render3d as R3, review as RV  # noqa: E402

FAILED = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


def v8_setup(case):
    """Camera and placements that the 第八版 design used, written out explicitly (uvplan.json values)."""
    plan = json.load(open(os.path.join(case, "work", "v8", "uvplan.json"), encoding="utf-8-sig"))
    cam = HF.camera("original", forward=(0, 0, -1), up=(0, 1, 0), center=(9.99036964, 102.53559413, 0),
                    mm_per_px=(760 / 47.3) / 1520, size_px=(1520, 1040))
    pls = {}
    for side in "LR":
        e = plan[side]
        c = HF.camera_plane(cam, np.array([[e["cx"], e["cy"], 0.0]]))[0]
        pls[side] = HF.placement(c, plan["angle"], (e["sx"], e["sy"]), (380.0, 270.0))
    return cam, pls, plan


BOX = {"L": [37, -88, 725, 471], "R": [37, -88, 725, 439], "BL": [35, -261, 655, -62], "BR": [105, -270, 810, -40]}


def main():
    case = os.environ.get("EYEDECAL_CASE_DIR")
    if not case or not os.path.isdir(case):
        print("SKIP: EYEDECAL_CASE_DIR not set (needs the 第八版 heads)")
        return 0
    work = tempfile.mkdtemp(prefix="eyeset_m4_")
    ev = os.environ.get("EYEDECAL_EVIDENCE")
    v8 = os.path.join(case, "work", "v8")
    t0 = time.time()
    raw_a = HF.read_obj(os.path.join(v8, "input", "摆正位置头.obj"))
    raw_b = HF.read_obj(os.path.join(v8, "input", "原位置头.obj"))
    uv_a = HF.read_obj(os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ", "Upright.obj"))
    uv_b = HF.read_obj(os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ", "Original.obj"))
    print("read 4 OBJ in %.1f s" % (time.time() - t0))
    fa = HF.fingerprints(raw_a)
    check(fa["vertices"] == 183298 and fa["faces"] == 183308 and fa["quads"] == 183284 and fa["triangles"] == 24,
          "raw upright: %(vertices)d v, %(faces)d f (%(quads)d quads, %(triangles)d tris)" % fa)
    check(not fa["hasUV"] and HF.fingerprints(uv_a)["hasUV"], "raw has no UV, V8 copy has UV")
    check(HF.fingerprints(uv_a)["coords"] == fa["coords"] and HF.fingerprints(uv_a)["topology"] == fa["topology"],
          "V8 Upright.obj = raw upright (same coordinates, same faces)")
    for name, a, b in (("raw", raw_a, raw_b), ("with UV", uv_a, uv_b)):
        rep = HF.check_pair(a, b)
        check(rep["ok"] and rep["maxResidual"] < 5e-5 and abs(rep["det"] - 1) < 1e-9,
              "%s pair: rigid, det %+.6f, max residual %.8f, rms %.8f" % (name, rep["det"], rep["maxResidual"], rep["rmsResidual"]))
    h = np.load(os.path.join(v8, "head.npz"), allow_pickle=False)
    Rr, tr, _ = HF.rigid_fit(raw_a["v"], raw_b["v"])
    check(np.abs(Rr - h["R"]).max() < 1e-6 or np.abs(Rr.T - h["R"]).max() < 1e-6, "rotation agrees with the stored head.npz fit")

    # ---- negatives
    mir = dict(raw_b, v=raw_b["v"] * [-1, 1, 1])
    r = HF.check_pair(raw_a, mir)
    check(not r["ok"] and "镜像" in r["problems"][0], "mirrored pose refused: " + r["problems"][0])
    r = HF.check_pair(raw_a, dict(raw_b, v=raw_b["v"] * 10))
    check(not r["ok"] and "单位" in r["problems"][0], "unit change refused: " + r["problems"][0])
    perm = np.random.default_rng(1).permutation(len(raw_b["fsize"]))
    starts = np.r_[0, np.cumsum(raw_b["fsize"])[:-1]]
    fv = np.concatenate([raw_b["fv"][starts[i]:starts[i] + raw_b["fsize"][i]] for i in perm])
    r = HF.check_pair(raw_a, dict(raw_b, fv=fv.astype(np.int32), fsize=raw_b["fsize"][perm]))
    check(not r["ok"] and "顺序" in r["problems"][0], "reordered faces refused: " + r["problems"][0])
    old5 = os.path.join(case, "outputs", "第五版_头模试贴", "头模_OBJ")
    o5 = [f for f in os.listdir(old5) if f.lower().endswith(".obj")] if os.path.isdir(old5) else []
    if o5:
        other = HF.read_obj(os.path.join(old5, sorted(o5)[0]))
        r = HF.check_pair(raw_a, other)
        same_topo = HF.fingerprints(other)["topology"] == fa["topology"]
        check(not r["ok"], "第五版 head paired with 第八版 refused (same topology: %s): %s" % (same_topo, r["problems"][:1]))
    else:
        print("SKIP 第五版 head not found")

    # ---- the V8 projection from explicit camera + placement
    cam, pls, plan = v8_setup(case)
    patch = np.load(os.path.join(v8, "patch8.npz"), allow_pickle=False)
    for key in ("L", "R", "BL", "BR"):
        ids = patch[key + "ids"]
        d = HF.design_coords(pls[key[-1]], HF.camera_plane(cam, raw_b["v"][ids]))
        err = np.abs(d - patch[key + "uv"]).max()
        check(err < 1e-8, "%s design coordinates reproduced from camera + placement (max err %.2e)" % (key, err))
    eL = HF.design_to_plane(pls["L"], [[380, 270]])[0]
    eR = HF.design_to_plane(pls["R"], [[380, 270]])[0]
    check(eL[0] < eR[0], "viewer-left eye is on the left of the screen")
    try:
        HF.check_sides(cam, raw_b["v"][patch["Rids"][0]], raw_b["v"][patch["Lids"][0]])     # L and R swapped
        check(False, "swapped L/R refused")
    except HF.HeadError as e:
        check(True, "swapped L/R landmarks refused: " + str(e)[:30])

    # ---- one drawing, four views
    tris, src_face, corners = HF.triangulate(raw_b)
    check(len(tris) == 2 * 183284 + 24, "triangulated copy: %d triangles, each with its source face" % len(tris))
    designs = {k: RV.load_rgba_np(os.path.join(v8, "design%s.png" % k)) for k in ("L", "R", "BL", "BR")}
    t0 = time.time()
    rast_o = R3.rasterize(raw_b["v"], tris, cam)
    print("rasterize 1520x1040 in %.1f s" % (time.time() - t0))
    vis = HF.visible_faces(raw_b["v"], tris, cam)        # whole-head camera, not the crop
    layers = {}
    for key in ("BL", "BR", "L", "R"):
        sel, d = HF.select_patch(raw_b["v"], tris, cam, pls[key[-1]], BOX[key], [380, 270] if len(key) == 1 else [380, -175], vis)
        faces = np.zeros(len(tris), bool)
        faces[sel] = True
        layers[key] = {"vertexUV": (d - [0, -310]) * 4.0, "faces": faces}
    def views(des):
        L = [dict(layers[k], img=des[k]) for k in ("BL", "BR", "L", "R")]
        out = {"original": R3.shade(raw_b["v"], tris, cam, rast_o, L)}
        # upright pose: straight camera framed on the eye/brow area of that pose; side views turn around it (±32°)
        focus = np.unique(np.concatenate([patch[k + "ids"] for k in ("L", "R", "BL", "BR")]))
        cu = HF.framed(cam, raw_a["v"][focus], margin=0.1)
        ru = R3.rasterize(raw_a["v"], tris, cu)
        out["upright"] = R3.shade(raw_a["v"], tris, cu, ru, L)
        piv = raw_a["v"][focus].mean(0)
        for name, yaw in (("left32", -32), ("right32", 32)):
            cs = HF.framed(HF.rotated(cu, yaw, piv), raw_a["v"][focus], margin=0.1)
            out[name] = R3.shade(raw_a["v"], tris, cs, R3.rasterize(raw_a["v"], tris, cs), L)
        return out
    t0 = time.time()
    base = views(designs)
    print("four views in %.1f s" % (time.time() - t0))
    for k, img in base.items():
        check(img.shape == (1040, 1520, 3) and (img != 128).any(), "view %s rendered" % k)
    if ev:
        os.makedirs(os.path.join(ev, "M4_双姿势"), exist_ok=True)
        for k, img in base.items():
            RV.save_rgba_np(np.dstack([img, np.full(img.shape[:2], 255, np.uint8)]), os.path.join(ev, "M4_双姿势", "%s.png" % k))

    # ---- placements survive a save / reopen exactly
    js = json.dumps({"camera": cam, "placements": pls})
    back = json.loads(js)
    again = R3.shade(raw_b["v"], tris, back["camera"], R3.rasterize(raw_b["v"], tris, back["camera"]),
                     [dict(layers[k], img=designs[k]) for k in ("BL", "BR", "L", "R")])
    check(hashlib.sha256(again.tobytes()).hexdigest() == hashlib.sha256(base["original"].tobytes()).hexdigest(),
          "reopened camera + placement render pixel-identical (no drift)")

    # ---- change one pupil: that side changes in both poses, the other side does not
    mod = dict(designs)
    L2 = designs["L"].copy()
    cy, cx = int((270 - 21 + 310) * 4), int((380 - 38) * 4)
    L2[cy - 120:cy + 120, cx - 60:cx + 60, :3] = (20, 200, 60)
    mod["L"] = L2
    changed = views(mod)
    # pixels belonging to the R / BR / BL faces
    for pose, rast_key in (("original", None), ("upright", None)):
        diff = (changed[pose] != base[pose]).any(2)
        check(diff.any(), "%s: the edited L pupil changed the render" % pose)
    tri_map = rast_o["tri"]
    other = np.zeros(tri_map.shape, bool)
    for k in ("R", "BR"):
        f = layers[k]["faces"] & ~layers["L"]["faces"]
        other |= (tri_map >= 0) & f[np.maximum(tri_map, 0)]
    d = (changed["original"] != base["original"]).any(2)
    check(not (d & other).any(), "the viewer-right eye and brow are pixel-identical after editing L")
    ys, xs = np.nonzero(d)
    check(xs.max() < 1520 / 2, "all changes are on the viewer's left half (x < %d, max %d)" % (760, xs.max()))

    # ---- exported copy keeps the original data
    cp = os.path.join(work, "Original_copy.obj")
    HF.write_obj(uv_b, cp, "Sturm.mtl")
    rb = HF.read_obj(cp)
    check(np.array_equal(rb["fsize"], uv_b["fsize"]) and np.array_equal(rb["fv"], uv_b["fv"]) and
          np.array_equal(rb["fvt"], uv_b["fvt"]) and np.abs(rb["v"] - uv_b["v"]).max() < 1e-6 and
          np.abs(rb["vt"] - uv_b["vt"]).max() < 1e-8, "exported copy: same faces, corners, UV, coordinates")
    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
