"""Screenshots for README.en.md / README.ja.md: the sample design in the English and Japanese interface, rendered by Qt
inside the VM (real Windows fonts, no desktop watermark). All input is real (menus, dialogs, clicks).
Run: python -X utf8 readme_shots.py   -> docs/screenshot.en.png, docs/screenshot.ja.png"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "scenarios"))
import edtest  # noqa: E402
from edtest import W, mm, REF_ART  # noqa: E402
import i18n as sc  # noqa: E402

DOCS = os.path.join(HERE, "..", "docs")


def sample(code):
    return [sc.key("N", "ctrl", after=900),
            {"op": "click", "at": W("dlgw:QRadioButton:1", 0.1), "after": 300},
            {"op": "click", "at": W("dlg:" + {"zh": "确定", "en": "OK", "ja": "OK"}[code]), "after": 1200},
            sc.key("I", "ctrl", after=300), *sc.native(REF_ART),
            {"op": "click", "at": W("tree:L0:c0"), "after": 400}, sc.key("V"),
            {"op": "click", "at": mm(6.0, 3.6), "after": 600},
            {"op": "setup", "fit": True}, {"op": "wait", "ms": 600}]


def ops():
    o = [{"op": "start"}]
    o += sc.switch("zh", "en", save=None) + sample("en") + [sc.st("shot_en"), {"op": "grab", "name": "readme_en"}]
    o += [sc.key("Q", "ctrl", after=900), {"op": "click", "at": W("dlg:" + sc.DISCARD["en"]), "after": 2500},
          {"op": "start", "keep": True}]
    o += sc.switch("en", "ja", save=None) + sample("ja") + [sc.st("shot_ja"), {"op": "grab", "name": "readme_ja"}]
    o += [sc.key("Q", "ctrl", after=900), {"op": "click", "at": W("dlg:" + sc.DISCARD["ja"]), "after": 2500}]
    return o


if __name__ == "__main__":
    from PIL import Image
    r = edtest.run("readme", ops(), {"continueOnError": True, "maxSeconds": 400}, timeout=480)
    print(r.summary())
    for code in ("en", "ja"):
        s = r.s("shot_" + code) or {}
        print(code, s.get("title"), s.get("sel"), s.get("page"))
        src = os.path.join(r.dir, "readme_%s_qt.png" % code)
        if os.path.exists(src):
            im = Image.open(src)
            im.thumbnail((1400, 1400), Image.LANCZOS)
            im.save(os.path.join(DOCS, "screenshot.%s.png" % code), optimize=True)
            print("saved", code, im.size)
