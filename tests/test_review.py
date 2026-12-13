"""M3 acceptance: PS notes come back at their own offset, never re-centred; risky notes are flagged; showing or hiding
notes leaves the four printed parts untouched.

Real sample (optional): EYEDECAL_CASE_DIR = <第八版样本目录> (ps修改.psd, work\\v8\\psLayer*.png, ...)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)
import numpy as np  # noqa: E402

from eyedecal import review as RV  # noqa: E402
from eyedecal import set_project as SP  # noqa: E402
from test_set_project import make_example, write_png  # noqa: E402

FAILED = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


def main():
    work = tempfile.mkdtemp(prefix="eyeset_m3_")
    prj = SP.SetProject(stage_dir=os.path.join(work, "stage"))
    ex = make_example(os.path.join(work, "ex"))
    for pid, p in SP.match_files(SP.pngs_in(ex))[0].items():
        prj.set_png_part(pid, p)
    parts_before = {k: v["sha256"] for k, v in prj.data["parts"].items()}
    case = os.environ.get("EYEDECAL_CASE_DIR")
    real = bool(case and os.path.isdir(case))

    if real:
        v8 = os.path.join(case, "work", "v8")
        base_png = os.path.join(v8, "psLayer1.png")
        frames = [{"id": "head-original", "rect": [994.5, 89.5, 950, 650], "camera": "01 原位置"},
                  {"id": "art", "rect": [0, 0, 994, 810], "camera": None}]
    else:
        base_png = os.path.join(work, "base_src.png")
        write_png(base_png, 1960, 810, lambda x, y: (240, 230, 220, 255))
        frames = [{"id": "head-original", "rect": [994.5, 89.5, 950, 650], "camera": "cam"}]
    rec = RV.export_review(prj, base_png, os.path.join(work, "给PS批改"), "01 原位置", frames)
    out = os.path.join(work, "给PS批改")
    b = RV.load_rgba_np(os.path.join(out, "base.png"))
    n = RV.load_rgba_np(os.path.join(out, "notes.png"))
    check(b.shape == n.shape and not n[..., 3].any(), "base.png + same-size fully transparent notes.png")
    rj = json.load(open(os.path.join(out, "review.json"), encoding="utf-8"))
    check(rj["base"]["px"] == [1960, 810] and rj["project"] == prj.data["id"] and rj["frames"][0]["rect"] == [994.5, 89.5, 950, 650],
          "review.json records project, base size, frames")

    if real:
        psd = RV.read_psd(os.path.join(case, "outputs", "ps修改.psd"))
        info = json.load(open(os.path.join(v8, "psInfo.json"), encoding="utf-8-sig"))
        got = [(L["left"], L["top"], L["w"], L["h"]) for L in psd["layers"]]
        want = [(i["l"], i["t"], i["w"], i["h"]) for i in info]
        check(got == want, "PSD layer rectangles %s" % got)
        for i, L in enumerate(psd["layers"]):
            ref = RV.load_rgba_np(os.path.join(v8, "psLayer%d.png" % i))
            if L["w"] * L["h"]:
                check(np.array_equal(L["rgba"], ref), "PSD layer %d pixels identical to psLayer%d.png" % (i, i))
        comp = RV.load_rgba_np(os.path.join(v8, "psComposite.png"))
        check(np.array_equal(psd["composite"][..., :3], comp[..., :3]), "PSD merged image identical to psComposite.png")
        res = RV.import_notes(prj, rec, os.path.join(case, "outputs", "ps修改.psd"))
        strokes = [L for L in res["layers"]]
        check(len(strokes) == 1 and (strokes[0]["left"], strokes[0]["top"], strokes[0]["w"], strokes[0]["h"]) == (1037, 153, 757, 380),
              "only the stroke layer is a note, kept at (1037,153) 757x380 (base layers skipped)")
        check(res["status"] == "aligned" and res["frame"] == "head-original", "placement proven; strokes inside the head frame (%s)" % res["bbox"])
        # cross-check: base + notes at the recorded offset == Photoshop's own merged image
        mix = RV.load_rgba_np(os.path.join(v8, "psLayer1.png"))
        RV.over(mix, res["notes"])
        d = np.abs(mix[..., :3].astype(int) - comp[..., :3].astype(int))
        check(d.max() <= 2, "base + notes reproduces PS composite (max diff %d / 255)" % d.max())
        ys, xs = np.nonzero(res["notes"][..., 3])
        check(xs.min() >= 1037 and ys.min() >= 153 and xs.max() < 1037 + 757 and ys.max() < 153 + 380, "no centring / scaling of the stroke layer")
        RV.accept_notes(prj, rec, res)
        # a cropped screenshot is not placed silently
        crop = os.path.join(work, "截图_裁切.png")
        RV.save_rgba_np(comp[100:700, 900:1900], crop)
        res2 = RV.import_notes(prj, rec, crop)
        check(res2["status"] == "needs-confirm" and len(res2["risks"]) >= 2,
              "cropped composite screenshot flagged: " + " / ".join(res2["risks"]))
        moved = RV.place(res2["notes"], (810, 1960), dx=900, dy=100)
        check(moved.shape == (810, 1960, 4) and moved[..., 3][:100].max() == 0, "manual move places it only when the user says so")
    else:
        notes = np.zeros((380, 757, 4), np.uint8)
        notes[50:60, 100:600] = (255, 0, 0, 255)
        full = np.zeros((810, 1960, 4), np.uint8)
        RV.over(full, notes, 1037, 153)
        fp = os.path.join(work, "notes.png")
        RV.save_rgba_np(full, fp)
        res = RV.import_notes(prj, rec, fp)
        check(res["status"] == "aligned" and res["bbox"][0] == 1137, "full-canvas notes keep their position")
        RV.accept_notes(prj, rec, res)
        small = os.path.join(work, "small.png")
        RV.save_rgba_np(notes, small)
        check(RV.import_notes(prj, rec, small)["status"] == "needs-confirm", "smaller notes picture is flagged, not centred")

    # a newer revision of a part makes old notes a risk
    other = os.path.join(work, "otherL.png")
    write_png(other, 160, 128, lambda x, y: (0, 0, 0, 255) if x < 80 else (0, 0, 0, 0), dpm=20000)
    prj.set_png_part("L", other)
    res3 = RV.import_notes(prj, rec, os.path.join(out, "notes.png"))
    check(any("旧版" in r for r in res3["risks"]), "notes on an older part version are flagged")
    prj.restore(prj.snapshot())
    prj.data["parts"]["L"]["sha256"] = parts_before["L"]

    # showing / hiding notes never changes the printed parts
    v1 = RV.composite_view(prj, rec, 1.0, True)
    v2 = RV.composite_view(prj, rec, 0.3, False)
    check(v1.shape == v2.shape, "comparison view with / without notes")
    check({k: v["sha256"] for k, v in prj.data["parts"].items()} == parts_before, "the four printed parts' hashes unchanged")
    check(all(rec["notes"]["sha256"] != v["sha256"] for v in prj.data["parts"].values()), "notes are not a printable part")
    # unsupported PSD explains what to do
    bad = os.path.join(work, "cmyk.psd")
    open(bad, "wb").write(b"8BPS" + b"\x00\x01" + b"\x00" * 6 + b"\x00\x04" + b"\x00\x00\x00\x10" * 2 + b"\x00\x08\x00\x04")
    try:
        RV.read_psd(bad)
        check(False, "CMYK PSD refused")
    except RV.PsdError as e:
        check("RGB" in str(e) and "PNG" in str(e), "CMYK PSD refused with export steps: " + str(e)[:40])
    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
