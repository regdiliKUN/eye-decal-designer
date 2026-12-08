"""v2.4 with real input: settings survive a restart (sample size, scale-strokes option, export options, folder, window
layout), File -> 最近打开 reopens a design, digit keys set reference / shape opacity, and crash recovery (the app is
killed after an autosave; the next start offers the design back)."""
import os
import time

from edtest import mm, W, shapes, REF_ART, WORK

TAG = "v24"
SETTINGS = {"continueOnError": True, "maxSeconds": 700}
SRC = {"x": 120, "y": 1380, "w": 420, "h": 260}
SRC_PT = {"px": [SRC["x"] + 210, SRC["y"] + 150]}
_RID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".v24_rid")


def _names(rid):
    g = globals()
    g["SVG"] = WORK + r"\v24_" + rid + ".svg"
    g["PNG"] = WORK + r"\v24_" + rid + ".png"


_names(open(_RID_FILE).read().strip() if os.path.exists(_RID_FILE) else "000000")


def st(n):
    return {"op": "state", "name": n}


def key(k, mods=None, after=300, repeat=1):
    o = {"op": "key", "key": k, "after": after, "repeat": repeat}
    if mods:
        o["mods"] = mods
    return o


def native(path, wait=1800):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, key("ENTER", after=wait)]


def ops():
    rid = time.strftime("%H%M%S")
    open(_RID_FILE, "w").write(rid)
    _names(rid)
    return [
        {"op": "start"}, st("s0"),
        # ---- change settings with the mouse / keys
        {"op": "click", "at": W("menu:edit"), "after": 500}, {"op": "hover", "at": W("popup:吸管取样大小"), "ms": 700},
        {"op": "click", "at": W("popup:5×5 平均（照片有噪点时）"), "after": 400},
        {"op": "click", "at": W("menu:object"), "after": 500},
        {"op": "click", "at": W("popup:缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）"), "after": 400},
        key("D"), key("L"), {"op": "drag", "from": mm(3, 2.5), "to": mm(5, 4.5)},
        key("E", "ctrl+shift", after=900),
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:0", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "600"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:1", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "0.2"},
        {"op": "click", "at": W("dlg:确定"), "after": 300}, *native(PNG, 2500),
        key("S", "ctrl", after=300), *native(SVG), st("set1"),
        key("Q", "ctrl", after=2500), {"op": "alive"},
        # ---- restart with the same settings
        {"op": "start", "keep": True}, st("restart"),
        {"op": "click", "at": W("menu:file"), "after": 500}, {"op": "hover", "at": W("popup:最近打开"), "ms": 800}, st("recent_menu"),
        {"op": "shot", "name": "recent_menu"},
        {"op": "click", "at": W("popup:1  " + SVG), "after": 1500}, st("recent_open"),
        # ---- digit keys: reference and shape opacity
        {"op": "dropsource", "path": REF_ART, **SRC}, {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")}, {"op": "killdropsource"},
        {"op": "focus"}, {"op": "click", "at": W("canvas", 0.97, 0.97), "mods": "ctrl", "after": 300},
        {"op": "click", "at": mm(9, 5.5), "mods": "ctrl", "after": 300}, st("ref_sel"),
        key("3", after=500), st("ref30"),
        key("0", after=500), st("ref100"),
        key("V"), {"op": "click", "at": mm(4, 3.5), "after": 300}, key("5", after=500), st("shape50"),
        # ---- crash recovery: autosave every 3 s, then kill the app
        {"op": "start", "autosave_sec": 3}, st("as0"),
        key("D"), key("L"),
        {"op": "drag", "from": mm(2, 2), "to": mm(4, 4)}, {"op": "drag", "from": mm(7, 2), "to": mm(9, 4)},
        {"op": "wait", "ms": 5000}, st("as_written"),
        {"op": "kill"},
        {"op": "start", "keep": True, "autosave_sec": 3}, {"op": "wait", "ms": 1500}, st("rec_q"),
        {"op": "shot", "name": "recovery_question"},
        {"op": "click", "at": W("dlg:是"), "after": 1200}, st("recovered"),
        {"op": "shot", "name": "recovered", "region": "window"},
        {"op": "kill"},
    ]


def check(r, ck):
    g = r.s
    s1 = g("set1")
    ck(s1 and s1["prefs"]["sample_r"] == 2 and s1["prefs"]["scale_strokes"] is True, "Edit / Object menu options set (5x5, scale strokes)",
       s1 and s1["prefs"])
    rs = g("restart")
    ck(rs and rs["prefs"]["sample_r"] == 2 and rs["prefs"]["scale_strokes"] is True, "after Ctrl+Q and a restart: sample size and scale-strokes kept",
       rs and rs["prefs"])
    eo = (rs or {}).get("prefs", {}).get("export_opts") or {}
    ck(eo.get("dpi") == 600 and abs(eo.get("bleed", 0) - 0.2) < 1e-9, "export options (600 dpi, 0.2 mm bleed) kept", eo)
    ck(rs and (rs["prefs"].get("last_dir") or "").lower().replace("/", "\\") == WORK.lower(), "last folder kept", rs and rs["prefs"].get("last_dir"))
    ck(rs and rs["prefs"]["geometry_saved"], "window layout saved on quit", rs and rs["prefs"]["geometry_saved"])
    ck(rs and rs["prefs"]["recent"] and os.path.basename(rs["prefs"]["recent"][0]).lower() == os.path.basename(SVG).lower(),
       "recent files list starts with the saved design", rs and rs["prefs"]["recent"])
    rm = g("recent_menu")
    items = ((rm or {}).get("popup") or {}).get("items") or []
    ck(any(os.path.basename(SVG) in i for i in items), "File -> 最近打开 lists the design", items)
    ro = g("recent_open")
    ck(ro and ro["path"] and os.path.basename(ro["path"]).lower() == os.path.basename(SVG).lower() and len(shapes(ro)) == 1,
       "choosing it reopens the design", ro and ro["path"])
    rf = g("ref_sel")
    ck(rf and rf["sel_ref"] == 0, "the dropped reference is selected (Ctrl+click)", rf and rf["sel_ref"])
    for n, v, msg in (("ref30", 0.3, "key 3 -> reference 30 %"), ("ref100", 1.0, "key 0 -> reference 100 %")):
        s = g(n)
        ck(s and abs(s["doc"]["references"][0]["opacity"] - v) < 1e-9, msg, s and s["doc"]["references"][0]["opacity"])
    s5 = g("shape50")
    ck(s5 and shapes(s5) and abs(shapes(s5)[0].get("opacity", 100) - 50) < 1e-9 and s5["sel"], "key 5 -> selected shape 50 %",
       s5 and [x.get("opacity") for x in shapes(s5)])
    aw = g("as_written")
    ck(aw and aw["prefs"]["autosave_exists"] and aw["dirty"], "the dirty document was autosaved within a few seconds", aw and aw["prefs"])
    rq = g("rec_q")
    md = (rq or {}).get("modal") or {}
    ck(md.get("class") == "QMessageBox" and "没有正常退出" in " ".join(md.get("texts", [])) and "是" in md.get("buttons", []),
       "after the crash the next start offers recovery", md)
    rc = g("recovered")
    ck(rc and len(shapes(rc)) == 2 and rc["dirty"] and rc.get("modal") is None, "是 restores both shapes (marked unsaved)",
       rc and (len(shapes(rc)), rc["dirty"]))
