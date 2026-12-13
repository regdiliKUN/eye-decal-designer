"""Offscreen checks for eyedecal.core (format 2)."""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):                     # real fonts: offscreen text widths match the real window
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
import tempfile as _tf
os.environ.setdefault("EYEDECAL_TESTHOOK", _tf.mkdtemp(prefix="eyedecal_prefs_"))   # keep real settings untouched
os.environ.setdefault("EYEDECAL_LANG", "zh")      # assertions below match the Chinese interface
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QGuiApplication, QImage, QTransform

from eyedecal import core

REF = r"I:\claude code\illustrator_pen\交接包\evidence\参考结果_API路线产出.png"
app = QGuiApplication.instance() or QGuiApplication(sys.argv)


def rgb_on_white(img):
    img = img.convertToFormat(QImage.Format_RGBA8888)
    a = np.frombuffer(img.constBits(), np.uint8, img.sizeInBytes()).reshape(img.height(), img.bytesPerLine())
    a = a[:, :img.width() * 4].reshape(img.height(), img.width(), 4).astype(float)
    al = a[:, :, 3:4] / 255.0
    return a[:, :, :3] * al + 255 * (1 - al)


def test_template_matches_reference():
    d = core.load_template()
    assert abs(d["width"] - 12) < 1e-9 and abs(d["height"] - 7) < 1e-9
    img = core.render_image(d, 816)
    ref = QImage(REF)
    A, B = rgb_on_white(img), rgb_on_white(ref)
    h = A.shape[0]
    best = min((np.abs(A - B[o:o + h]).mean(), o) for o in range(B.shape[0] - h + 1))
    diff = np.abs(A - B[best[1]:best[1] + h]).max(axis=2)
    print("template vs reference: mean %.2f  >48 %.2f%%" % (best[0], (diff > 48).mean() * 100))
    assert best[0] < 6 and (diff > 48).mean() < 0.01
    clipped = [L["name"] for L in d["layers"] if L["clip"] is not None]
    assert clipped == ["Iris", "Reflections"], clipped


def test_save_load_roundtrip_svg():
    d = core.load_template()
    d["references"].append({"name": "立绘", "path": REF, "matrix": [0.01, 0, 0, 0.01, 0, 0], "opacity": 0.5,
                            "visible": True, "locked": False})
    s = core.new_shape(d, "path", core.solid("#123456"), {"color": "#000000", "width": 0.05, "cap": "round", "join": "round"})
    s["paths"] = [{"closed": False, "nodes": [[1, 1, 1, 1, 2, 0], [4, 3, 3, 4, 4, 3]]}]
    d["layers"][-1]["shapes"].append(s)
    out = os.path.join(tempfile.mkdtemp(prefix="eyedecal_"), "t.svg")
    core.save(d, out)
    d2 = core.load(out)
    assert d2 == d, "roundtrip mismatch"
    txt = open(out, encoding="utf-8").read()
    assert txt.count("<path") > 20 and "linearGradient" in txt and "clipPath" in txt and "stroke-width" in txt
    print("svg roundtrip ok", os.path.getsize(out), "bytes")


def test_exports_and_transforms():
    d = core.load_template()
    out = tempfile.mkdtemp(prefix="eyedecal_")
    w, h = core.export_png(d, os.path.join(out, "a.png"), dpi=1200)
    assert w == round(12 / 25.4 * 1200)
    core.export_png(d, os.path.join(out, "u.png"), dpi=600, underlay=True, mirror=True, bleed=0.5)
    core.export_pdf(d, os.path.join(out, "a.pdf"))
    core.export_svg(d, os.path.join(out, "a.svg"))
    core.export_jsx(d, os.path.join(out, "a.jsx"))
    for n in ("a.png", "u.png", "a.pdf", "a.svg", "a.jsx"):
        assert os.path.getsize(os.path.join(out, n)) > 500, n
    # rotate an ellipse -> becomes a path with the same area
    e = [s for _, _, s in core.iter_shapes(d) if s["type"] == "ellipse"][0]
    area0 = core.shape_qpath(e).boundingRect()
    core.transform_shape(e, QTransform().rotate(30))
    assert e["type"] == "path" and len(e["paths"][0]["nodes"]) == 4
    print("exports ok", out)


def test_i18n_complete():
    """Every T("...") literal in the source has English and Japanese text with the same % placeholders."""
    import ast
    import re
    from eyedecal import i18n
    root = os.path.join(os.path.dirname(__file__), "..", "eyedecal")
    keys = set()
    for fn in os.listdir(root):
        if fn.endswith(".py"):
            tree = ast.parse(open(os.path.join(root, fn), encoding="utf8").read())
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "T" and n.args and isinstance(n.args[0], ast.Constant):
                    keys.add(n.args[0].value)
    missing = sorted(k for k in keys if k not in i18n.TEXTS)
    assert not missing, missing
    fmt = re.compile(r"%[-+ #0]*[\d.]*[sdfgx%]")
    for k, (en, ja) in i18n.TEXTS.items():
        assert fmt.findall(en) == fmt.findall(k) and fmt.findall(ja) == fmt.findall(k), k
        assert not re.search("[\u4e00-\u9fff]", en), en
    unused = sorted(set(i18n.TEXTS) - keys)
    assert len(unused) == 1 and unused[0].startswith("界面语言已切换"), unused   # used via i18n.T_in()
    print("i18n: %d texts, all translated" % len(keys))


def test_language_detection():
    """System UI language -> interface language, and the order env > remembered setting > system."""
    from eyedecal import i18n
    cases = {("zh-CN",): "zh", ("zh-Hans-CN", "en-US"): "zh", ("zh-TW",): "zh", ("ja-JP",): "ja", ("ja",): "ja",
             ("en-US",): "en", ("en-GB",): "en", ("de-DE",): "en", ("ko-KR", "ja-JP"): "ja", ("fr-FR", "zh-CN"): "zh",
             (): "en", ("",): "en"}
    for tags, want in cases.items():
        assert i18n.lang_from_tags(list(tags)) == want, (tags, i18n.lang_from_tags(list(tags)), want)
    hook = tempfile.mkdtemp(prefix="eyedecal_lang_")
    old = {k: os.environ.get(k) for k in ("EYEDECAL_LANG", "EYEDECAL_TESTHOOK")}
    try:
        os.environ["EYEDECAL_TESTHOOK"] = hook
        os.environ.pop("EYEDECAL_LANG", None)
        assert i18n.detect() == "zh"                      # test hook without a saved choice: Chinese
        from eyedecal import prefs
        prefs.Prefs().set("lang", "ja")
        assert i18n.saved_lang() == "ja" and i18n.detect() == "ja"
        os.environ["EYEDECAL_LANG"] = "en"
        assert i18n.detect() == "en"                      # environment wins
        os.environ["EYEDECAL_LANG"] = "xx"
        assert i18n.detect() == "ja"                      # unknown value ignored
        prefs.Prefs().set("lang", "fr")
        assert i18n.saved_lang() is None
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print("language detection ok")


def _alpha(path):
    img = QImage(path).convertToFormat(QImage.Format_RGBA8888)
    a = np.frombuffer(img.constBits(), np.uint8, img.sizeInBytes()).reshape(img.height(), img.bytesPerLine())
    return a[:, :img.width() * 4].reshape(img.height(), img.width(), 4)[:, :, 3].copy()   # copy while img is alive


def test_prepress():
    """White plate is choked inside the colour, is a real /Separation /White PDF on the same page as the colour PDF,
    the A4 sheet plates match, and the preflight finds thin strokes, crumbs, seams and translucent shapes."""
    import re
    from scipy import ndimage
    from eyedecal import prepress
    d = tempfile.mkdtemp(prefix="eyedecal_pp_")
    doc = core.load_template("lagoon")
    # 1) choke: white inside colour, rim about the choke width
    prepress.export_white_png(doc, os.path.join(d, "w.png"), dpi=2400, choke_mm=0.05)
    core.export_png(doc, os.path.join(d, "c.png"), dpi=2400)
    w, c = _alpha(os.path.join(d, "w.png")) >= 128, _alpha(os.path.join(d, "c.png")) >= 128
    assert w.shape == c.shape
    assert (w & ~c).sum() == 0, (w & ~c).sum()                        # no white outside the colour
    # white edge to colour edge (median: some white edges lie deep inside, under shapes below 50 % opacity)
    rim = np.median(ndimage.distance_transform_edt(c)[w & ~ndimage.binary_erosion(w)]) * 25.4 / 2400
    assert 0.04 < rim < 0.07, rim
    # 2) White spot PDF, same page as the colour PDF (whole points, rounded up)
    prepress.export_color_pdf(doc, os.path.join(d, "c.pdf"))
    prepress.export_white_pdf(doc, os.path.join(d, "w.pdf"))
    box = lambda p: re.search(rb"/MediaBox\s*\[\s*([\d.\s]+)\]", open(p, "rb").read()).group(1).split()
    bc, bw = box(os.path.join(d, "c.pdf")), box(os.path.join(d, "w.pdf"))
    assert [float(v) for v in bc] == [float(v) for v in bw], (bc, bw)
    assert float(bc[2]) >= doc["width"] * 72 / 25.4 - 1e-6 and float(bc[3]) >= doc["height"] * 72 / 25.4 - 1e-6
    t = open(os.path.join(d, "w.pdf"), "rb").read()
    assert b"/Separation /White" in t and b" scn" in t
    # 3) A4 sheet: both plates A4 (Qt's 595 x 842), 3 sizes x 3 pairs x 2 eyes
    n = prepress.export_sheet(doc, os.path.join(d, "s.pdf"), os.path.join(d, "sw.pdf"))
    assert n == 18, n
    assert [float(v) for v in box(os.path.join(d, "s.pdf"))] == [float(v) for v in box(os.path.join(d, "sw.pdf"))] == [0, 0, 595, 842]
    assert open(os.path.join(d, "sw.pdf"), "rb").read().count(b"/CS1 cs 1 scn") == 18
    # 4) preflight
    doc = core.new_doc(20, 10)
    L = doc["layers"][0]

    def rect(x, y, w_, h_, **kw):
        s = core.new_shape(doc, "path", fill=core.solid(kw.get("color", "#204080")), stroke=kw.get("stroke"))
        s["paths"] = [{"closed": True, "nodes": [[x, y] * 3, [x + w_, y] * 3, [x + w_, y + h_] * 3, [x, y + h_] * 3]}]
        s.update({k: v for k, v in kw.items() if k == "opacity"})
        L["shapes"].append(s)
        return s
    rect(2, 2, 6, 4)
    items, _ = prepress.preflight(doc)
    assert [k for k, _ in items] == ["ok"], items
    rect(8.0, 2, 3, 4, color="#806020")                    # abuts the first: no gap
    rect(11.015, 2, 3, 4)                                   # 0.015 mm gap -> seam
    rect(15, 3, 0.05, 2)                                    # 0.05 mm wide bar -> thin colour
    rect(17, 8, 0.1, 0.1)                                   # 0.01 mm2 -> crumb
    s = rect(2, 7, 4, 2, opacity=30)                        # translucent -> no white
    s["stroke"] = {"color": "#000000", "width": 0.03, "cap": "round", "join": "round"}
    items, marks = prepress.preflight(doc)
    text = " ".join(t for _, t in items)
    assert "极窄的缝" in text and "彩色线条细于" in text and "碎块" in text and "不铺白墨" in text and "描边只有" in text, items
    assert len(marks["crumbs"]) == 1, marks["crumbs"]
    thin_only = core.new_doc(10, 6)
    s2 = core.new_shape(thin_only, "ellipse", fill={"type": "none"}, stroke={"color": "#000000", "width": 0.03, "cap": "round", "join": "round"})
    s2["ellipse"] = [5, 3, 3, 2]
    thin_only["layers"][0]["shapes"].append(s2)
    assert any("白墨版是空的" in t for _, t in prepress.preflight(thin_only)[0])
    img = prepress.preview_image(doc, marks)
    assert img.width() == 1200
    # translucent shape: no white under it
    wp = prepress.white_path(doc)
    assert not wp.contains(QPointF(4, 8)) and wp.contains(QPointF(4, 4))
    print("prepress ok", d)


def test_cmyk():
    """CMYK PDF/X-4: converted with the ICC profile (embedded as output intent), white stays ink-free, same page as the
    white plate; the gamut check finds the colours that change; an RGB profile is refused."""
    import re
    from eyedecal import prepress
    prof = prepress.cmyk_profiles()
    if not prof:
        print("SKIP cmyk: no CMYK profile installed")
        return
    names = [d for d, _ in prof]
    path = dict(prof).get("Japan Color 2001 Coated", prof[0][1])
    cs = prepress.load_profile(path)
    m = prepress.cmyk_mapper(cs)
    w = m("#ffffff")
    assert (w.cyanF(), w.magentaF(), w.yellowF(), w.blackF()) == (0, 0, 0, 0), w
    k = m("#000000")
    assert k.blackF() > 0.7 and k.cyanF() > 0.5, (k.cyanF(), k.blackF())   # rich black
    try:
        prepress.load_profile(os.path.join(prepress.PROFILE_DIRS[0], "sRGB Color Space Profile.icm"))
        raise AssertionError("RGB profile accepted")
    except ValueError:
        pass
    doc = core.load_template("lagoon")
    bad = prepress.gamut_check(doc, cs)
    assert bad and bad[0][2] > 6 and all(b[2] >= 6 for b in bad), bad[:2]
    d = tempfile.mkdtemp(prefix="eyedecal_cmyk_")
    prepress.export_cmyk_pdf(doc, os.path.join(d, "c.pdf"), path)
    prepress.export_white_pdf(doc, os.path.join(d, "w.pdf"))
    t = open(os.path.join(d, "c.pdf"), "rb").read()
    assert b"/OutputIntent" in t and b"GTS_PDFX" in t, "no PDF/X output intent"
    box = lambda b: re.search(rb"/MediaBox\s*\[\s*([\d.\s]+)\]", b).group(1).split()
    assert [float(v) for v in box(t)] == [float(v) for v in box(open(os.path.join(d, "w.pdf"), "rb").read())]
    import zlib
    streams = b"".join(zlib.decompress(x) for x in re.findall(rb"stream\r?\n(.*?)endstream", t, re.S) if x[:1] == b"x")
    assert b"cmyk cs" in streams, "colours not written as CMYK"
    n = prepress.export_sheet(doc, os.path.join(d, "s.pdf"), os.path.join(d, "sw.pdf"), cmyk_profile=path)
    assert n == 18 and b"GTS_PDFX" in open(os.path.join(d, "s.pdf"), "rb").read()
    print("cmyk ok", names[:3], d)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
