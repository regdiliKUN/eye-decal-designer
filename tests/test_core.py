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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
