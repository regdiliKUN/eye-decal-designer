"""M2 acceptance (offline): placement table, colour + /White plates, registration, choke, preflight on real pixels.

Needs numpy + scipy (app) and PyMuPDF (test only, to rasterise the PDFs back).
Sample: env EYEDECAL_V8_DIR = folder with the four 第八版 PNGs; without it the generated example set is used and
the 第八版-specific numbers are skipped. EYEDECAL_EVIDENCE = folder to keep the export for the record."""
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

from eyedecal import prepress, core  # noqa: E402
from eyedecal import set_print as P  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402
from test_set_project import make_example, write_png  # noqa: E402

FAILED = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


def load_set(folder, work):
    prj = SP.SetProject(stage_dir=tempfile.mkdtemp(dir=work))
    slots, _, _ = SP.match_files(SP.pngs_in(folder))
    for pid, p in slots.items():
        prj.set_png_part(pid, p)
    return prj


def render_clip(path, page, rect_mm, dpi, alpha=False):
    import pymupdf
    doc = pymupdf.open(path)
    pg = doc[page]
    k = 72 / 25.4
    clip = pymupdf.Rect(rect_mm[0] * k, rect_mm[1] * k, (rect_mm[0] + rect_mm[2]) * k, (rect_mm[1] + rect_mm[3]) * k)
    pix = pg.get_pixmap(dpi=dpi, clip=clip, alpha=alpha)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    doc.close()
    return a


def main():
    work = tempfile.mkdtemp(prefix="eyeset_m2_")
    src = os.environ.get("EYEDECAL_V8_DIR")
    real = bool(src and os.path.isdir(src))
    folder = src if real else make_example(os.path.join(work, "example"))
    prj = load_set(folder, work)
    opts = dict(prj.data["print"])
    sizes = P.sizes_of(prj)

    # ---- placement table
    plan = P.plan_sheet(sizes, 1.0, opts)
    check(plan["error"] is None and len(plan["items"]) == 36, "default: 3 scales x 3 sets x 4 parts = 36 pieces (%d)" % len(plan["items"]))
    ids = [(i["scalePct"], i["setIndex"]) for i in plan["items"]]
    check(all(sorted(i["partId"] for i in plan["items"] if (i["scalePct"], i["setIndex"]) == key) == sorted(SP.PART_IDS)
              for key in set(ids)), "every set has the four different parts (no mirrored copies)")
    plan1 = P.plan_sheet(sizes, 1.0, dict(opts, setsPerScale=1))
    check(len(plan1["items"]) == 12, "1 set per scale -> 12 pieces")
    for it in plan["items"]:
        if it["partId"] in ("BL", "L"):
            mate = [j for j in plan["items"] if j["page"] == it["page"] and j["scalePct"] == it["scalePct"]
                    and j["setIndex"] == it["setIndex"] and j["partId"] == {"BL": "BR", "L": "R"}[it["partId"]]][0]
            assert mate["xMm"] > it["xMm"]
    check(True, "viewer-left parts are left of viewer-right parts in every set")
    brow = [i for i in plan["items"] if i["partId"] == "BL"][0]
    eye = [i for i in plan["items"] if i["partId"] == "L" and i["setIndex"] == brow["setIndex"] and i["scalePct"] == brow["scalePct"]][0]
    check(brow["yMm"] + brow["heightMm"] <= eye["yMm"], "brows above eyes in a set")
    inside = all(0 <= i["xMm"] and i["xMm"] + i["widthMm"] <= 210 and 0 <= i["yMm"] and i["yMm"] + i["heightMm"] <= 297
                 for i in plan["items"])
    check(inside, "all pieces inside A4")
    if real:
        k20 = SP.scale_factor({"mode": "head", "modelWidthUnits": 18.357, "mmPerUnit": 1, "actualWidthMm": 20})
        p20 = P.plan_sheet(sizes, k20, opts)
        e = [i for i in p20["items"] if i["partId"] == "L" and i["scalePct"] == 100][0]
        b = [i for i in p20["items"] if i["partId"] == "BL" and i["scalePct"] == 100][0]
        check(abs(e["widthMm"] - 8.716) < 0.002 and abs(e["heightMm"] - 6.973) < 0.002,
              "20 mm head: eye canvas %.3f x %.3f mm at 100%%" % (e["widthMm"], e["heightMm"]))
        check(abs(b["widthMm"] - 9.806) < 0.002 and abs(b["heightMm"] - 3.269) < 0.002,
              "20 mm head: brow canvas %.3f x %.3f mm at 100%%" % (b["widthMm"], b["heightMm"]))
        sp = P.plan_sample(sizes)
        pos = {i["partId"]: (round(i["xMm"], 6), round(i["yMm"], 6)) for i in sp["items"]}
        check(pos == {"BL": (2.5, 0.8), "BR": (14.5, 0.8), "L": (3.0, 4.3), "R": (15.0, 4.3)},
              "26x15 small sample positions match 第八版 SVG: %s" % pos)
    huge = dict(sizes, L=(150.0, 20.0, "x"), R=(150.0, 20.0, "y"))
    ph = P.plan_sheet(huge, 1.0, opts)
    check(ph["error"] is not None and not ph["items"], "too wide set is refused (no silent shrink / drop): " + str(ph["error"]))
    many = P.plan_sheet(sizes, 1.0, dict(opts, setsPerScale=60))
    check(many["error"] is None and many["pages"] >= 2 and len(many["items"]) == 720,
          "60 sets per scale flow onto %d pages, none dropped" % many["pages"])
    old_places, _, _ = prepress.sheet_layout(core.load_template())
    check(len(old_places) == 18, "old single-design sheet still lays out 18 eyes")

    # ---- export
    out = os.path.join(work, "导出 1")
    summary = P.export_set(prj, out, 1.0)
    cpdf, wpdf = os.path.join(out, "套件_彩色.pdf"), os.path.join(out, "套件_White专色.pdf")
    check(os.path.exists(cpdf) and os.path.exists(wpdf), "colour and White PDFs written")
    check(P.pdf_pages(cpdf) == P.pdf_pages(wpdf) and len(P.pdf_pages(cpdf)) == 1,
          "same page count and MediaBox: %s" % P.pdf_pages(cpdf))
    import pymupdf
    d = pymupdf.open(cpdf)
    imgs = d[0].get_images(full=True)
    dims = sorted((i[2], i[3]) for i in imgs if i[1] != 0)
    want = sorted(tuple(map(int, prj.data["parts"][p]["px"])) for p in SP.PART_IDS)
    check(dims == want, "colour PDF embeds the original pixel grids %s" % dims)
    filters = {d.xref_get_key(i[0], "Filter")[1] for i in imgs}
    check(filters == {"/FlateDecode"}, "images are lossless Flate (%s)" % filters)
    check(all(i[1] != 0 for i in imgs) or not any(prj.data["parts"][p]["px"] for p in SP.PART_IDS),
          "images carry their transparency (SMask)")
    rawpix = d.extract_image(imgs[0][0])
    d.close()
    wd = open(wpdf, "rb").read()
    check(b"/Separation /White" in wd and b"/CSW cs 1 scn" in wd and b"/ImageMask true" in wd,
          "White plate paints a /Separation /White stencil")
    check(len(json.load(open(os.path.join(out, "放置表.json"), encoding="utf-8"))["items"]) == 36, "placement list saved")

    # ---- registration: rasterise both plates the same way, compare per part
    dpi = 1600
    pxmm = dpi / 25.4
    worst = 0.0
    for it in [i for i in summary and P.plan_sheet(sizes, 1.0, opts)["items"] if i["setIndex"] == 0]:
        r = (it["xMm"], it["yMm"], it["widthMm"], it["heightMm"])
        col = render_clip(cpdf, 0, r, dpi, alpha=True)
        wht = render_clip(wpdf, 0, r, dpi)
        ink = col[..., 3] >= 128
        wm = wht[..., 0] < 128                          # /White shows as black on screen
        arr, mm, sha = P.part_pixels(prj, it["partId"])
        exp = P.white_mask(arr, mm, it["s"], 0.03, 128, True, key=(sha, mm))
        if not wm.any() or not exp.any():
            continue
        ys, xs = np.nonzero(exp)
        ex = ((xs.mean() + .5) / exp.shape[1] * it["widthMm"], (ys.mean() + .5) / exp.shape[0] * it["heightMm"])
        ys, xs = np.nonzero(wm)
        got = ((xs.mean() + .5) / pxmm, (ys.mean() + .5) / pxmm)
        err = max(abs(ex[0] - got[0]), abs(ex[1] - got[1])) * pxmm
        worst = max(worst, err)
        outside = (wm & ~ink).sum() / max(1, wm.sum())
        check(err <= 1.0 and outside < 0.01, "%s %g%%: white centroid off by %.2f detection px (%.4f mm), white outside colour %.2f%%"
              % (it["partId"], it["scalePct"], err, err / pxmm, outside * 100))
    print("registration checked at %d dpi (%.4f mm per detection pixel), worst %.2f px" % (dpi, 1 / pxmm, worst))

    # ---- choke: 0.03 mm in final millimetres = 6 px at 100 %, rescaled per scale
    ring = os.path.join(work, "ring.png")
    write_png(ring, 400, 400, lambda x, y: (250, 250, 250, 255) if 60 ** 2 < (x - 200) ** 2 + (y - 200) ** 2 < 150 ** 2
              else ((20, 20, 20, 80) if x < 20 and y < 20 else (0, 0, 0, 0)), dpm=200000)
    arr = np.frombuffer(SP.load_rgba(ring)[0], np.uint8).reshape(400, 400, 4)
    m100 = P.white_mask(arr, (2.0, 2.0), 1.0, 0.03)
    row = m100[200]
    check(not m100[200, 200] and m100[200, 200 - 60 - 7] and not m100[200, 200 - 60 - 6] and not m100[200, 200 - 150 + 6]
          and m100[200, 200 - 150 + 7], "hole kept, choke = 6 px on both edges at 100 %")
    m50 = P.white_mask(arr, (2.0, 2.0), 0.5, 0.03)
    check(not m50[200, 200 - 150 + 12] and m50[200, 200 - 150 + 13], "at 50 % the same 0.03 mm is 12 px")
    check(not m100[:20, :20].any(), "low-alpha shadow gets no white")
    check(m100[200, 120], "pure white RGB pixels are ink (white is never treated as background)")
    f_ring = P.preflight_part(arr, (2.0, 2.0), 1.0, opts, "L", "ring", 100)
    check(any(f["kind"] == "translucent" for f in f_ring), "low-alpha area reported as excluded by the rule")
    thin = os.path.join(work, "thin.png")
    write_png(thin, 400, 200, lambda x, y: (10, 10, 10, 255) if 100 <= y < 108 else (0, 0, 0, 0), dpm=200000)
    tarr = np.frombuffer(SP.load_rgba(thin)[0], np.uint8).reshape(200, 400, 4)
    ft = P.preflight_part(tarr, (2.0, 1.0), 1.0, opts, "R", "thin", 100)
    kinds = {f["kind"] for f in ft}
    check("white_empty" in kinds and "thin_ink" in kinds, "8 px (0.04 mm) line: thin colour + white gone after choke (%s)" % kinds)
    check(not P.white_mask(np.zeros((10, 10, 4), np.uint8), (1, 1), 1.0).any(), "empty mask stays empty")

    # ---- the small dot of 第八版 L, and "keep this stroke"
    fs = P.preflight_set(prj, 1.0, opts)
    if real:
        dots = [f for f in fs if f["partId"] == "L" and f["kind"] == "crumb" and f["scalePct"] == 100
                and f["box"][0] <= 522 <= f["box"][2] and f["box"][1] <= 921 <= f["box"][3]]
        check(len(dots) == 1, "L small dot found at %s" % (dots[0]["box"] if dots else None))
        if dots:
            check(abs(dots[0]["areaMm2"] - 0.0090) < 0.0006, "dot area %.4f mm2 (plan: about 0.0090)" % dots[0]["areaMm2"])
            print("   ", dots[0]["text"])
            P.ack(prj, dots[0], "眼尾小点保留")
            fs2 = P.preflight_set(prj, 1.0, opts)
            check([f for f in fs2 if f["key"] == dots[0]["key"]][0]["acked"], "acknowledged dot is marked as kept")
            other = dict(opts, chokeMm=0.05)
            fs3 = P.preflight_set(prj, 1.0, other)
            check(not any(f.get("acked") for f in fs3 if f["kind"] == "crumb" and f["partId"] == "L" and f["scalePct"] == 100
                          and f["box"] == dots[0]["box"]), "changing the choke re-asks (acknowledgement tied to settings)")
    print("preflight on the set: %d findings (%s)" % (len(fs), ", ".join(sorted({f["kind"] for f in fs}))))

    # ---- all-or-nothing export
    try:
        P.export_set(prj, out, 1.0)
        check(False, "export into an existing folder refused")
    except SP.SetError:
        check(True, "export into an existing folder refused (no mixing with an older batch)")
    out2 = os.path.join(work, "导出 失败")
    orig = P.write_pdfs

    def boom(*a, **k):
        orig(*a, **k)
        raise OSError("disk full (simulated)")
    P.write_pdfs = boom
    try:
        P.export_set(prj, out2, 1.0)
    except OSError:
        pass
    P.write_pdfs = orig
    left = [f for f in os.listdir(work) if f.startswith("导出 失败")]
    check(not left, "failed export leaves nothing behind (%s)" % left)
    part = SP.SetProject(stage_dir=tempfile.mkdtemp(dir=work))
    part.set_png_part("L", os.path.join(folder, [n for n, k in SP.FILE_NAMES.items() if k == "L"][0]))
    try:
        P.export_set(part, os.path.join(work, "缺件"), 1.0)
        check(False, "incomplete set refused")
    except SP.SetError as e:
        check(not os.path.exists(os.path.join(work, "缺件")), "incomplete set refused: %s" % str(e).splitlines()[0])

    ev = os.environ.get("EYEDECAL_EVIDENCE")
    if ev:
        dst = os.path.join(ev, "M2_导出样例")
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(out, dst)
        print("evidence copied to", dst)
    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
