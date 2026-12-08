"""Every menu command and shortcut not exercised elsewhere, with real input: View zoom keys, hand / space pan,
status-bar coordinates, clipboard keys incl. paste into a locked layer, Object -> scale-strokes option, View -> white
artboard, F1 help, File -> document settings, File -> Export -> JSX, Ctrl+Shift+S / Ctrl+S, Alt+F menu mnemonic,
dropping a non-picture and a saved design while dirty, Ctrl+Q with unsaved changes (cancel, then discard)."""
import os
import time

from edtest import mm, W, shapes, near, REF_ART, WORK

TAG = "keys"
SETTINGS = {"continueOnError": True, "maxSeconds": 800}
SRC = {"x": 120, "y": 1380, "w": 420, "h": 260}
SRC_PT = {"px": [SRC["x"] + 210, SRC["y"] + 150]}
_RID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".keys_rid")


def _names(rid):
    g = globals()
    g["SVG"] = WORK + r"\k_" + rid + ".svg"
    g["SVG2"] = WORK + r"\k2_" + rid + ".svg"
    g["JSX"] = WORK + r"\k_" + rid + ".jsx"
    g["TXT"] = WORK + r"\k_" + rid + ".txt"


_names(open(_RID_FILE).read().strip() if os.path.exists(_RID_FILE) else "000000")


def st(n):
    return {"op": "state", "name": n}


def key(k, mods=None, after=300, repeat=1):
    o = {"op": "key", "key": k, "after": after, "repeat": repeat}
    if mods:
        o["mods"] = mods
    return o


def save_as(path, wait=1800):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, key("ENTER", after=wait)]


def ops():
    rid = time.strftime("%H%M%S")
    open(_RID_FILE, "w").write(rid)
    _names(rid)
    return [
        {"op": "start"}, st("s0"),
        # ---- a white ellipse (D sets the swatches before drawing)
        key("D"), key("L"), {"op": "drag", "from": mm(3, 2.5), "to": mm(5, 4.5)}, st("ell"),
        # ---- view zoom keys
        key("EQUALS", "ctrl", after=400), st("zin"),
        key("MINUS", "ctrl", after=400), st("zout"),
        key("1", "ctrl", after=400), st("z100"),
        key("0", "ctrl", after=400), st("zfit"),
        # ---- status bar coordinates while hovering
        key("V"), {"op": "hover", "at": mm(6.0, 3.0), "ms": 500}, st("pos"),
        # ---- hand tool drag and Space+drag pan
        key("EQUALS", "ctrl", after=400), key("EQUALS", "ctrl", after=400), st("pan0"),
        key("H"), {"op": "drag", "from": W("canvas", 0.5, 0.5), "to": W("canvas", 0.35, 0.4)}, st("pan1"),
        key("V"), {"op": "move", "at": W("canvas", 0.5, 0.5)},
        {"op": "keydown", "key": "SPACE"}, {"op": "drag", "from": W("canvas", 0.5, 0.5), "to": W("canvas", 0.6, 0.6)},
        {"op": "keyup", "key": "SPACE"}, st("pan2"),
        key("0", "ctrl", after=400),
        # ---- clipboard keys
        {"op": "click", "at": mm(4, 3.5), "after": 300}, st("sel"),
        key("C", "ctrl"), key("V", "ctrl"), st("paste"),
        key("V", "ctrl+shift"), st("paste_inplace"),
        key("X", "ctrl"), st("cut"),
        key("DELETE"), st("del"),
        # paste into a locked layer: an information box, nothing pasted
        {"op": "click", "at": W("tree:L0:c4", 0.5, 0.5), "after": 600}, st("locked"),
        key("V", "ctrl", after=800), st("paste_locked"),
        {"op": "click", "at": W("dlg:确定"), "after": 500},
        {"op": "click", "at": W("tree:L0:c4", 0.5, 0.5), "after": 600}, st("unlocked"),
        # ---- Object -> scale strokes option, then a corner scale
        key("A", "ctrl", after=400), st("ss_sel"),
        {"op": "click", "at": W("menu:object"), "after": 500}, st("objmenu"),
        {"op": "click", "at": W("popup:缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）"), "after": 400},
        st("ss_on"),
        {"op": "drag", "from": mm(5.2, 4.7), "to": mm(7, 6.5)}, st("ss_scaled"),
        key("Z", "ctrl"),
        {"op": "click", "at": W("menu:object"), "after": 500},
        {"op": "click", "at": W("popup:缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）"), "after": 400},
        {"op": "drag", "from": mm(5.2, 4.7), "to": mm(7, 6.5)}, st("ss_off_scaled"),
        key("Z", "ctrl"),
        # ---- View -> 画板白底 off / on
        {"op": "click", "at": W("menu:view"), "after": 500}, {"op": "click", "at": W("popup:画板白底"), "after": 400}, st("wb_off"),
        {"op": "shot", "name": "wb_off", "region": "canvas"},
        {"op": "click", "at": W("menu:view"), "after": 500}, {"op": "click", "at": W("popup:画板白底"), "after": 400}, st("wb_on"),
        # ---- Alt+F opens the File menu (mnemonic still works although lone Alt is disabled)
        {"op": "click", "at": W("canvas", 0.97, 0.97)},
        key("F", "alt", after=600), st("altf"), key("ESC", after=300), key("ESC", after=300),
        # ---- F1 help
        key("F1", after=800), st("help"), {"op": "shot", "name": "help"},
        {"op": "click", "at": W("dlg:确定"), "after": 500}, st("help_closed"),
        # ---- File -> 文档设置: 24 mm wide, scale content
        {"op": "click", "at": W("menu:file"), "after": 500}, {"op": "click", "at": W("popup:文档设置（画板尺寸）…"), "after": 800},
        st("docset"),
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:0", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "24"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:1", 0.3)}, key("A", "ctrl"), {"op": "type", "text": "14"},
        {"op": "click", "at": W("dlg:确定"), "after": 900}, st("docset_done"),
        key("Z", "ctrl", after=600), st("docset_undo"),
        # ---- File -> Export -> JSX
        {"op": "click", "at": W("menu:file"), "after": 500}, {"op": "hover", "at": W("popup:导出"), "ms": 700},
        {"op": "click", "at": W("popup:导出 Illustrator 脚本 .jsx…"), "after": 900}, st("jsxdlg"),
        {"op": "click", "at": W("dlg:确定"), "after": 300}, *save_as(JSX), st("jsx"),
        # ---- Ctrl+Shift+S (SVG) then Ctrl+S silently
        key("S", "ctrl+shift", after=300), *save_as(SVG), st("saveas"),
        key("A", "ctrl"), key("RIGHT", "shift"), st("dirty"),
        key("S", "ctrl", after=1200), st("save2"),
        # ---- drop a non-picture: ignored; drop the saved design while dirty: save question -> 取消
        {"op": "writefile", "path": TXT, "text": "not a picture"},
        {"op": "dropsource", "path": TXT, **SRC}, {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")}, {"op": "killdropsource"},
        {"op": "focus"}, st("drop_txt"),
        key("A", "ctrl"), key("RIGHT", "shift"), st("dirty2"),
        {"op": "dropsource", "path": SVG, **SRC}, {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")}, {"op": "killdropsource"},
        {"op": "focus"}, st("drop_svg_q"),
        {"op": "click", "at": W("dlg:取消"), "after": 600}, st("drop_svg_cancel"),
        # ---- Ctrl+Q with unsaved changes: 取消 keeps the window; then 丢弃 quits
        key("Q", "ctrl", after=800), st("quit_q"),
        {"op": "click", "at": W("dlg:取消"), "after": 600}, st("quit_cancel"),
        key("Q", "ctrl", after=800),
        {"op": "click", "at": W("dlg:丢弃"), "after": 2500},
        {"op": "alive"},
        {"op": "files", "paths": [JSX, SVG]},
        {"op": "kill"},
    ]


def check(r, ck):
    g = r.s

    def sh(st):
        return shapes(st)

    e = g("ell")
    ck(e and len(sh(e)) == 1 and sh(e)[0]["fill"] == {"type": "solid", "color": "#ffffff"}, "setup: white ellipse (D before drawing)",
       e and sh(e))
    z = {k: (g(k) or {}).get("zoom") for k in ("zin", "zout", "z100", "zfit")}
    ck(z["zin"] and z["zfit"] and z["zin"] > z["zfit"] * 1.15, "Ctrl+= zooms in", z)
    ck(z["zout"] and z["zin"] and abs(z["zout"] - z["zfit"]) < 0.01 * z["zfit"], "Ctrl+- zooms back out", z)
    ck(z["z100"] and abs(z["z100"] - 96 / 25.4) < 0.05, "Ctrl+1 actual size (3.78 px/mm)", z)
    p = g("pos")
    import re as _re
    mpos = _re.findall(r"X (-?[0-9.]+) mm\s+Y (-?[0-9.]+) mm", (p or {}).get("pos") or "")
    ck(mpos and abs(float(mpos[0][0]) - 6.0) < 0.05 and abs(float(mpos[0][1]) - 3.0) < 0.05, "status bar shows the mm coordinates under the mouse",
       p and p.get("pos"))
    m0, m1, m2 = ((g(k) or {}).get("view", {}).get("m") for k in ("pan0", "pan1", "pan2"))
    ck(m0 and m1 and (abs(m1[4] - m0[4]) > 20 or abs(m1[5] - m0[5]) > 20) and g("pan1")["undo"] == g("pan0")["undo"],
       "hand tool drag pans the view (document unchanged)", (m0 and m0[4:], m1 and m1[4:]))
    ck(m1 and m2 and (abs(m2[4] - m1[4]) > 20 or abs(m2[5] - m1[5]) > 20) and g("pan2")["tool"] == "select" and g("pan2")["undo"] == g("pan1")["undo"],
       "Space+drag pans in the select tool without moving anything", (m1 and m1[4:], m2 and m2[4:]))
    s_, pa, pi, cu, de = (g(k) for k in ("sel", "paste", "paste_inplace", "cut", "del"))
    if s_ and pa and pi and cu and de:
        e0 = sh(s_)[0]["ellipse"]
        ck(len(sh(pa)) == 2 and near(sh(pa)[1]["ellipse"][:2], (e0[0] + 0.2, e0[1] + 0.2), 1e-6) and pa["sel"] == [sh(pa)[1]["id"]],
           "Ctrl+C / Ctrl+V pastes a copy offset by 0.2 mm, selected", [x["ellipse"] for x in sh(pa)])
        ck(len(sh(pi)) == 3 and near(sh(pi)[2]["ellipse"], sh(s_)[0]["ellipse"], 1e-9), "Ctrl+Shift+V pastes in place (where it was copied)",
           [x["ellipse"] for x in sh(pi)])
        ck(len(sh(cu)) == 2 and cu["sel"] == [], "Ctrl+X cuts the selected shape", len(sh(cu)))
        ck(len(sh(de)) == 2 and de["undo"] == cu["undo"], "Delete with nothing selected does nothing", (len(sh(de)), de["undo"], cu["undo"]))
    lk, pl = g("locked"), g("paste_locked")
    ck(lk and lk["doc"]["layers"][0].get("locked") is True, "tree lock checkbox locks the layer", lk and lk["doc"]["layers"][0].get("locked"))
    ck(pl and (pl.get("modal") or {}).get("class") == "QMessageBox" and "锁定" in " ".join((pl.get("modal") or {}).get("texts", []))
       and len(sh(pl)) == len(sh(lk)), "Ctrl+V into a locked layer explains instead of pasting", pl and pl.get("modal"))
    ul = g("unlocked")
    ck(ul and not ul["doc"]["layers"][0].get("locked") and ul.get("modal") is None, "unlock again", ul and ul["doc"]["layers"][0].get("locked"))
    om = g("objmenu")
    ck(om and "缩放时线宽跟着缩放（默认不缩放，描摹线宽保持不变）" in ((om.get("popup") or {}).get("items") or []),
       "Object menu lists the scale-strokes option", om and om.get("popup"))
    a, b = g("ss_scaled"), g("ss_off_scaled")
    w0 = (sh(g("ss_sel"))[0].get("stroke") or {}).get("width") if g("ss_sel") else None
    wa = (sh(a)[0].get("stroke") or {}).get("width") if a else None
    wb = (sh(b)[0].get("stroke") or {}).get("width") if b else None
    ck(w0 and wa and wa > w0 * 1.3, "with the option on, a corner scale also scales the stroke width", (w0, wa))
    ck(w0 and wb and abs(wb - w0) < 1e-9, "with the option off (default) the stroke width is kept", (w0, wb))
    ck(g("wb_off") and g("wb_off")["white_board"] is False and g("wb_on")["white_board"] is True, "View -> 画板白底 toggles the white artboard",
       (g("wb_off") or {}).get("white_board"))
    af = g("altf")
    ck(af and "新建…" in ((af.get("popup") or {}).get("items") or []), "Alt+F opens the File menu", af and af.get("popup"))
    hp = g("help")
    ck(hp and (hp.get("modal") or {}).get("title") == "工具和快捷键" and "确定" in hp["modal"]["buttons"], "F1 opens the help box (确定 button)",
       hp and hp.get("modal"))
    ck(g("help_closed") and g("help_closed").get("modal") is None, "确定 closes the help box", (g("help_closed") or {}).get("modal"))
    ds, dd, du = g("docset"), g("docset_done"), g("docset_undo")
    ck(ds and (ds.get("modal") or {}).get("title") == "文档设置", "File -> 文档设置 opens the dialog", ds and ds.get("modal"))
    if dd and du and ds:
        ck(dd["doc"]["width"] == 24 and dd["doc"]["height"] == 14 and abs(sh(dd)[0]["ellipse"][2] - sh(ds)[0]["ellipse"][2] * 2) < 1e-6,
           "24 x 14 mm with scaling: shapes double", (dd["doc"]["width"], sh(dd)[0]["ellipse"]))
        ck(du["doc"] == ds["doc"], "one Ctrl+Z restores the 12 x 7 document", du["doc"]["width"])
    files = {}
    for e_ in r.log:
        if e_.get("op") == "files" and isinstance(e_.get("res"), list):
            for row in e_["res"]:
                k, v = row.rsplit(" ", 1)
                files[k.lower()] = None if v == "MISSING" else int(v)
    ck((files.get(JSX.lower()) or 0) > 500, "File -> Export -> JSX writes the script", files.get(JSX.lower()))
    sa, dt, s2 = g("saveas"), g("dirty"), g("save2")
    ck(sa and sa["path"] and sa["path"].lower().endswith(os.path.basename(SVG).lower()) and sa["dirty"] is False, "Ctrl+Shift+S saves as SVG",
       sa and (sa["path"], sa["dirty"]))
    ck(dt and dt["dirty"] is True and s2 and s2["dirty"] is False and s2.get("modal") is None and s2["path"] == sa["path"],
       "Ctrl+S saves silently to the same file", s2 and (s2["path"], s2["dirty"], s2.get("modal")))
    dx = g("drop_txt")
    ck(dx and not dx["doc"]["references"] and dx.get("modal") is None and dx["doc"] == s2["doc"], "dropping a .txt is ignored",
       dx and (dx["doc"]["references"], dx.get("modal")))
    dq = g("drop_svg_q")
    ck(dq and (dq.get("modal") or {}).get("class") == "QMessageBox" and sorted(dq["modal"]["buttons"]) == sorted(["保存", "丢弃", "取消"]),
       "dropping a saved design while dirty asks to save first (保存/丢弃/取消)", dq and dq.get("modal"))
    dc = g("drop_svg_cancel")
    ck(dc and dc.get("modal") is None and dc["dirty"] is True and dc["doc"] == g("dirty2")["doc"], "取消 keeps the current document",
       dc and (dc.get("modal"), dc["dirty"]))
    qq, qc = g("quit_q"), g("quit_cancel")
    ck(qq and (qq.get("modal") or {}).get("class") == "QMessageBox", "Ctrl+Q with unsaved changes asks", qq and qq.get("modal"))
    ck(qc and qc.get("modal") is None and qc["dirty"] is True, "取消 keeps the window open", qc and qc.get("modal"))
    alive = [e_ for e_ in r.log if e_.get("op") == "alive"]
    ck(alive and isinstance(alive[-1].get("res"), dict) and alive[-1]["res"].get("running") is False, "Ctrl+Q -> 丢弃 quits the app",
       alive and alive[-1].get("res"))
