"""Robustness and stress with real input: a 30-node pen path, 40 ellipses, nudging everything, 60 x undo / 60 x redo,
extreme zoom in and out, a corrupt SVG and a corrupt JSON, a design whose reference picture was deleted (warning,
eyedropper still works), and timing of the busy operations (the app must stay responsive)."""
import math
import os
import time

from edtest import mm, W, shapes, REF_ART, WORK

TAG = "robust"
SETTINGS = {"continueOnError": True, "maxSeconds": 860, "timing": {"steps": 4, "stepMs": 6, "settleMs": 35, "dwellMs": 60}}
SRC = {"x": 120, "y": 1380, "w": 420, "h": 260}
SRC_PT = {"px": [SRC["x"] + 210, SRC["y"] + 150]}
_RID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".robust_rid")


def _names(rid):
    g = globals()
    g["BAD_SVG"] = WORK + r"\bad_" + rid + ".svg"
    g["BAD_JSON"] = WORK + r"\bad_" + rid + ".json"
    g["TMP_REF"] = WORK + r"\tmpref_" + rid + ".png"
    g["MISS_SVG"] = WORK + r"\miss_" + rid + ".svg"


_names(open(_RID_FILE).read().strip() if os.path.exists(_RID_FILE) else "000000")


def st(n):
    return {"op": "state", "name": n}


def key(k, mods=None, after=250, repeat=1):
    o = {"op": "key", "key": k, "after": after, "repeat": repeat}
    if mods:
        o["mods"] = mods
    return o


def native(path, wait=1800):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, key("ENTER", after=wait)]


SPIRAL = [(6 + 0.45 * (1 + k / 6.0) * math.cos(k * 0.62), 3.5 + 0.45 * (1 + k / 6.0) * math.sin(k * 0.62) * 0.85) for k in range(30)]
GRID = [(0.8 + (k % 8) * 1.45, 0.7 + (k // 8) * 1.3) for k in range(40)]


def ops():
    rid = time.strftime("%H%M%S")
    open(_RID_FILE, "w").write(rid)
    _names(rid)
    o = [{"op": "start"}, st("s0")]
    # ---- 1. a 30-node pen path drawn fast (alternating clicks and short drags)
    o.append(key("P"))
    for k, (x, y) in enumerate(SPIRAL):
        if k % 3 == 1:
            o.append({"op": "drag", "from": mm(x, y), "to": mm(x + 0.25, y - 0.15), "after": 30})
        else:
            o.append({"op": "click", "at": mm(x, y), "after": 30})
    o += [key("ENTER", after=400), st("spiral"), {"op": "shot", "name": "spiral", "region": "canvas"}, key("ESC")]
    # ---- 2. 40 small ellipses
    o.append(key("L"))
    for (x, y) in GRID:
        o.append({"op": "drag", "from": mm(x - 0.25, y - 0.2), "to": mm(x + 0.25, y + 0.2), "after": 20})
    o += [st("grid"), {"op": "shot", "name": "grid", "region": "canvas"}]
    # ---- 3. select all, nudge 10 x Shift+Right, then 60 x undo / 60 x redo
    o += [key("V"), key("A", "ctrl", after=500), st("all"),
          key("RIGHT", "shift", repeat=10, after=600), st("nudged"),
          key("Z", "ctrl", repeat=60, after=1000), st("undo60"),
          key("Y", "ctrl", repeat=60, after=1000), st("redo60")]
    # ---- 4. extreme zoom in / out with the wheel, then fit
    o += [{"op": "wheel", "at": mm(6, 3.5), "delta": 120, "repeat": 45}, st("zmax"),
          {"op": "shot", "name": "zmax", "region": "canvas"},
          {"op": "wheel", "at": W("canvas", 0.5, 0.5), "delta": -120, "repeat": 70}, st("zmin"),
          key("0", "ctrl", after=400), st("zfit")]
    # ---- 5. corrupt files: open warns, the current document stays
    o += [{"op": "writefile", "path": BAD_SVG, "text": "<svg><this is not valid"},
          {"op": "writefile", "path": BAD_JSON, "text": "{\"layers\": [1, 2"},
          key("S", "ctrl", after=300), *native(WORK + r"\robust_" + rid + ".svg"), st("saved"),
          key("O", "ctrl", after=300), *native(BAD_SVG, 1500), st("bad_svg"), {"op": "shot", "name": "bad_svg"},
          {"op": "click", "at": W("dlg:否"), "after": 600}, st("bad_svg_closed"),
          key("O", "ctrl", after=300), *native(BAD_JSON, 1500), st("bad_json"),
          key("ENTER", after=600), st("bad_json_closed")]
    # ---- 6. a design whose reference file disappears
    o += [key("N", "ctrl", after=900), {"op": "click", "at": W("dlg:确定"), "after": 800},
          {"op": "copyfile", "from": REF_ART, "to": TMP_REF},
          {"op": "dropsource", "path": TMP_REF, **SRC}, {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")}, {"op": "killdropsource"},
          {"op": "focus"},
          key("S", "ctrl", after=300), *native(MISS_SVG), st("miss_saved"),
          {"op": "deletefile", "path": TMP_REF},
          key("N", "ctrl", after=900), {"op": "click", "at": W("dlg:确定"), "after": 800},
          key("O", "ctrl", after=300), *native(MISS_SVG, 2000), st("miss_warn"), {"op": "shot", "name": "miss_warn"},
          key("ENTER", after=800), st("miss_open"),
          {"op": "shot", "name": "miss_open", "region": "window"},
          key("I"), {"op": "click", "at": mm(6, 3.5), "after": 400}, st("miss_pick"),
          {"op": "alive"},
          {"op": "kill"}]
    return o


def check(r, ck):
    g = r.s
    sp = g("spiral")
    p = shapes(sp)[0] if sp and shapes(sp) else None
    ck(p is not None and len(p["paths"][0]["nodes"]) == 30 and not p["paths"][0]["closed"], "30-node pen path drawn quickly is complete",
       p and len(p["paths"][0]["nodes"]))
    gr = g("grid")
    ck(gr and len(shapes(gr)) == 41 and sum(1 for s in shapes(gr) if s["type"] == "ellipse") == 40, "40 ellipses drawn",
       gr and len(shapes(gr)))
    al, nu = g("all"), g("nudged")
    ck(al and len(al["sel"]) == 41, "Ctrl+A selects all 41 shapes", al and len(al["sel"]))
    if al and nu:
        dx = [b["ellipse"][0] - a["ellipse"][0] for a, b in zip(shapes(al), shapes(nu)) if a["type"] == "ellipse"]
        ck(dx and all(abs(d - 1.0) < 1e-6 for d in dx) and nu["undo"] == al["undo"] + 10, "10 x Shift+Right moves everything 1.0 mm (10 undo steps)",
           (dx[:3], nu["undo"] - al["undo"]))
    u, rd = g("undo60"), g("redo60")
    ck(u and u["undo"] == 0 and not shapes(u), "60 x Ctrl+Z goes all the way back to an empty document", u and (u["undo"], len(shapes(u))))
    ck(rd and nu and rd["doc"] == nu["doc"] and rd["redo"] == 0, "60 x Ctrl+Y restores exactly the same document", rd and (rd["undo"], rd["redo"]))
    zx, zn, zf = g("zmax"), g("zmin"), g("zfit")
    ck(zx and zx["zoom"] < 20000 and zx["zoom"] > 5000, "45 wheel notches in: deep zoom, capped below 20000 px/mm", zx and zx["zoom"])
    ck(zn and 0.5 < zn["zoom"] < 3, "70 notches out: zoomed far out, capped above 0.5 px/mm", zn and zn["zoom"])
    ck(zf and zx and abs(zf["zoom"] - g("s0")["zoom"]) < 0.5, "Ctrl+0 fits again", zf and zf["zoom"])
    bs = g("bad_svg")
    ck(bs and (bs.get("modal") or {}).get("class") == "QMessageBox" and "不是眼贴设计器保存的" in " ".join((bs.get("modal") or {}).get("texts", [])),
       "opening a corrupt / foreign SVG asks whether to import it as a reference (no crash)", bs and bs.get("modal"))
    bc = g("bad_svg_closed")
    sv = g("saved")
    ck(bc and sv and bc.get("modal") is None and bc["doc"] == sv["doc"] and bc["path"] == sv["path"], "after the message the current document is untouched",
       bc and (bc.get("modal"), bc["path"]))
    bj, bjc = g("bad_json"), g("bad_json_closed")
    ck(bj and (bj.get("modal") or {}).get("class") == "QMessageBox" and "打开失败" in " ".join((bj.get("modal") or {}).get("texts", [])),
       "opening a corrupt JSON says 打开失败", bj and bj.get("modal"))
    ck(bjc and sv and bjc["doc"] == sv["doc"], "document still untouched after the JSON error", bjc and bjc.get("modal"))
    mw = g("miss_warn")
    ck(mw and (mw.get("modal") or {}).get("class") == "QMessageBox" and "找不到" in " ".join((mw.get("modal") or {}).get("texts", [])),
       "opening a design whose reference file was deleted warns about the missing picture", mw and mw.get("modal"))
    mo = g("miss_open")
    ck(mo and len(mo["doc"]["references"]) == 1 and mo.get("modal") is None and mo["path"] and mo["path"].lower().endswith(os.path.basename(MISS_SVG).lower()),
       "the design still opens (reference kept in the list)", mo and (mo["doc"]["references"], mo["path"]))
    mp = g("miss_pick")
    ck(mp and mp.get("modal") is None and mp["style"]["fill"].get("type") == "solid", "eyedropper still works (screen colour) with the missing reference",
       mp and (mp["style"]["fill"], mp.get("tip")))
    alive = [e for e in r.log if e.get("op") == "alive"]
    ck(alive and alive[-1]["res"].get("running") and alive[-1]["res"].get("responding"), "the app is running and responding at the end",
       alive and alive[-1].get("res"))
    # timing: busy operations must stay responsive (runner timestamps between ops)
    t = {}
    for e in r.log:
        if e.get("op") == "state":
            t[e.get("res")] = e.get("t")
    spans = {"60 undo": (t.get("nudged"), t.get("undo60")), "60 redo": (t.get("undo60"), t.get("redo60")),
             "45 wheel notches": (t.get("redo60"), t.get("zmax"))}
    for k, (a, b) in spans.items():
        if a is not None and b is not None:
            ck(b - a < 40, "timing: %s took %.1f s (input + app) - responsive" % (k, b - a), b - a)
