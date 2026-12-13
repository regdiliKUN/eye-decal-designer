"""M6 acceptance (EYEDECAL_CASE_DIR, read-only): the PSD writer reproduces 第八版's ZBrush texture orientation, the
whole-face bake lands in the head's own UV like Sturm_Eyes.png, and the bundle is self-contained, keeps preview /
print / ZBrush files apart, survives being moved, and states that ZBrush import and the physical trial are not done."""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
import numpy as np  # noqa: E402

from eyedecal import head_fit as HF, review as RV, zb_delivery as ZB  # noqa: E402
from eyedecal import set_print as P, set_project as SP  # noqa: E402
from test_head_fit import v8_setup  # noqa: E402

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
    work = tempfile.mkdtemp(prefix="eyeset_m6_")
    v8 = os.path.join(case, "work", "v8")
    objdir = os.path.join(case, "outputs", "第八版_PS修订", "头模_OBJ")
    # 1. PSD orientation = 第八版 (ztexture.cjs flips Sturm_Eyes.png once)
    face_ref = RV.load_rgba_np(os.path.join(objdir, "Sturm_Eyes.png"))[..., :3]
    mine = os.path.join(work, "zb.psd")
    ZB.write_psd_rgb(face_ref[::-1], mine)
    arch = RV.read_psd(os.path.join(case, "work", "zb08", "Archive_ZB08_Eyes.psd"))["composite"][..., :3]
    check(np.array_equal(RV.read_psd(mine)["composite"][..., :3], arch),
          "our ZBrush PSD of Sturm_Eyes.png is pixel-identical to the archived Archive_ZB08_Eyes.psd")

    # 2. bake the design into the head's own UV and compare with Sturm_Eyes.png in the eye area
    up = HF.read_obj(os.path.join(objdir, "Upright.obj"))
    org = HF.read_obj(os.path.join(objdir, "Original.obj"))
    cam, pls, plan = v8_setup(case)
    tris, _, _ = HF.triangulate(org)
    vis = HF.visible_faces(org["v"], tris, cam)
    layers = []
    for k in ("BL", "BR", "L", "R"):
        d = HF.design_coords(pls[k[-1]], HF.camera_plane(cam, org["v"]))
        layers.append({"img": RV.load_rgba_np(os.path.join(v8, "design%s.png" % k)), "vertexUV": d * 4.0 + [0, 1240], "faces": vis})
    face, rep = ZB.face_texture(org, layers, 4096)
    a = face.astype(int)
    b = face_ref.astype(int)
    eye = (np.abs(b - [245, 208, 191]).sum(2) > 60)            # texels the reference paints (not skin)
    mae = np.abs(a - b)[eye].mean()
    check(eye.sum() > 10000 and mae < 25, "baked whole-face texture matches Sturm_Eyes.png on %d painted texels "
          "(mean |d| %.1f / 255; the reference was drawn from the SVG source, so small differences are expected)" % (eye.sum(), mae))
    ref_on = eye.sum()
    ours_on = (np.abs(a - [245, 208, 191]).sum(2) > 60)
    overlap = (eye & ours_on).sum() / max(1, ref_on)
    check(overlap > 0.9, "painted areas overlap %.1f%% (same UV orientation, no flip)" % (overlap * 100))

    # 3. the bundle
    prj = SP.SetProject(stage_dir=os.path.join(work, "stage"))
    shipped = os.path.join(case, "outputs", "第八版_PS修订", "水贴")
    slots = SP.match_files(SP.pngs_in(shipped))[0]
    for pid, p in slots.items():
        prj.set_png_part(pid, p)
    out = os.path.join(work, "交付 包", "08-测试")
    os.makedirs(os.path.dirname(out))
    man = ZB.export_bundle(out, {"Upright": up, "Original": org}, face, slots,
                           compare={"报告": {"note": "test"}},
                           set_export=lambda d: P.export_set(prj, d, 1.0, opts={"setsPerScale": 1}),
                           info={"head": {"upright": HF.fingerprints(up), "original": HF.fingerprints(org)}})
    check(man["checks"]["psdIsFlippedOnce"] and man["checks"]["printsOnlyIn水贴"], "bundle self-checks: %s" % man["checks"])
    check("未" in man["results"]["zbrushImport"] and "未" in man["results"]["physical"],
          "manifest keeps ZBrush import / physical trial as not verified")
    moved = os.path.join(work, "搬走后")
    shutil.move(out, moved)
    m2, bad = ZB.verify_bundle(moved)
    check(not bad and len(m2["files"]) >= 10, "moved bundle: all %d files present with the listed hashes" % len(m2["files"]))
    cp = HF.read_obj(os.path.join(moved, "头模预览", "Original.obj"))
    same = (np.array_equal(cp["fv"], org["fv"]) and np.array_equal(cp["fvt"], org["fvt"]) and np.abs(cp["v"] - org["v"]).max() < 1e-6)
    check(same, "bundle OBJ keeps vertex / face / corner / UV order")
    check(os.path.exists(os.path.join(moved, "水贴", "试印", "套件_White专色.pdf")), "set PDFs inside 水贴/试印")
    print("bundle:", moved)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
