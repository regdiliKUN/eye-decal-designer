"""End-to-end: make a real eye decal the way a user would, with real input only.
New 14 x 8 mm document -> drag in art + photo -> fade the art -> rename / add layers -> pen-trace the sclera ->
eyedropper + bucket colours -> iris circle with a radial gradient -> pupil + highlight -> clip the iris layer to the
sclera -> undo/redo round trip -> save SVG -> export PNG (600 dpi, bleed, mirror, white underlay) / PDF / .ai (local
Illustrator inside the VM) -> New -> reopen the SVG and compare."""
from edtest import mm, W, shapes, near, REF_ART, REF_PHOTO, WORK

TAG = "workflow"
SETTINGS = {"continueOnError": True, "maxSeconds": 900}
SRC = {"x": 120, "y": 1380, "w": 420, "h": 260}
SRC_PT = {"px": [SRC["x"] + 210, SRC["y"] + 150]}
S = 8.0 / 480                       # reference fit scale on a 14 x 8 board (816 x 480 picture)
OX = (14 - 816 * S) / 2


def R(px, py):
    """mm position of a pixel of the art reference after it is fitted to the 14 x 8 board."""
    return OX + px * S, py * S


PUPIL_PX, IRIS_PX, SCLERA_PX = (408, 185), (352, 300), (230, 285)
import os as _os
import time as _t
_RID_FILE = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".workflow_rid")


def _names(rid):
    g = globals()
    g["RID"] = rid
    g["SVG"] = WORK + r"\wf_t1_" + rid + ".svg"        # fresh file names every run (no overwrite prompts)
    g["PNG"] = WORK + r"\wf_e1_" + rid + ".png"
    g["PNG_UL"] = WORK + r"\wf_e1_" + rid + "_白底.png"
    g["PDF"] = WORK + r"\wf_p1_" + rid + ".pdf"
    g["PDF_UL"] = WORK + r"\wf_p1_" + rid + "_白底.pdf"
    g["AI"] = WORK + r"\wf_a1_" + rid + ".ai"


_names(open(_RID_FILE).read().strip() if _os.path.exists(_RID_FILE) else "000000")
A, B, C, D = (1.6, 4.3), (7.0, 1.5), (12.4, 4.1), (7.0, 6.6)
IRIS_C, IRIS_R = (7.0, 3.3), 1.9
PUP_C, PUP_R = (7.0, 3.3), 0.8
HL_C = (6.3, 2.6)


def typed(target, text, enter=False):
    o = [{"op": "click", "at": target, "after": 200}, {"op": "key", "key": "A", "mods": "ctrl"},
         {"op": "type", "text": text, "after": 200}]
    if enter:
        o.append({"op": "key", "key": "ENTER", "after": 400})
    return o


def native_save(path, wait=1500):
    return [{"op": "wait", "ms": 1200}, {"op": "type", "text": path, "after": 300}, {"op": "key", "key": "ENTER", "after": wait}]


def st(n):
    return {"op": "state", "name": n}


def ops():
    rid = _t.strftime("%H%M%S")
    open(_RID_FILE, "w").write(rid)
    _names(rid)
    o = [{"op": "start"}, st("s0"),
         # ---- 1. new 14 x 8 document
         {"op": "key", "key": "N", "mods": "ctrl", "after": 800}, st("newdlg"),
         *typed(W("dlgw:QAbstractSpinBox:0", 0.3), "14"),
         *typed(W("dlgw:QAbstractSpinBox:1", 0.3), "8"),
         {"op": "click", "at": W("dlg:确定"), "after": 800}, st("new"),
         # ---- 2. drag in the art and the photo
         {"op": "dropsource", "path": REF_ART, **SRC},
         {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")},
         {"op": "killdropsource"},
         {"op": "dropsource", "path": REF_PHOTO, **SRC},
         {"op": "dragfrom", "from": SRC_PT, "to": W("canvas", 0.3, 0.3)},
         {"op": "killdropsource"},
         {"op": "focus"}, st("refs2"),
         {"op": "shot", "name": "01_refs", "region": "window"},
         # hide the photo on the canvas (it stays in the compare window), fade the art to 50 %
         {"op": "click", "at": W("ref:1:check"), "after": 500},
         {"op": "click", "at": W("ref:0")},
         {"op": "click", "at": W("r_opacity", 0.985), "after": 300},
         {"op": "key", "key": "PGDN", "repeat": 5, "after": 1900},
         {"op": "key", "key": "A", "mods": "ctrl+shift"}, st("faded"),
         # ---- 3. layers: rename 图层 1 -> Sclera, add Iris above it
         {"op": "click", "at": W("tree:L0:c0", 0.5), "double": True, "after": 600},
         {"op": "key", "key": "A", "mods": "ctrl"}, {"op": "type", "text": "Sclera"}, {"op": "key", "key": "ENTER", "after": 500},
         st("ren1"),
         {"op": "click", "at": W("btn:layers:新建图层"), "after": 500},
         {"op": "click", "at": W("tree:L1:c0", 0.5), "double": True, "after": 600},
         {"op": "key", "key": "A", "mods": "ctrl"}, {"op": "type", "text": "Iris"}, {"op": "key", "key": "ENTER", "after": 500},
         st("layers"),
         # ---- 4. pen-trace the sclera on the Sclera layer
         {"op": "click", "at": W("tree:L0:c0", 0.5), "after": 400},
         {"op": "key", "key": "P"},
         {"op": "click", "at": mm(*A)},
         {"op": "drag", "from": mm(*B), "to": mm(9.6, 1.5)},
         {"op": "click", "at": mm(*C)},
         {"op": "drag", "from": mm(*D), "to": mm(4.4, 6.6)},
         {"op": "click", "at": mm(*A), "after": 400}, st("sclera"),
         # eyedropper on the sclera area of the art, bucket on the outline
         {"op": "key", "key": "I"}, {"op": "click", "at": mm(*R(*SCLERA_PX)), "after": 400}, st("pick_sc"),
         {"op": "key", "key": "K"}, {"op": "click", "at": mm(*A), "after": 400}, st("fill_sc"),
         # ---- 5. iris circle (Alt+Shift from the centre) on the Iris layer
         {"op": "click", "at": W("tree:L1:c0", 0.5), "after": 400},
         {"op": "key", "key": "L"},
         {"op": "drag", "from": mm(*IRIS_C), "to": mm(IRIS_C[0] + IRIS_R, IRIS_C[1] + IRIS_R), "mods": "alt+shift"}, st("iris"),
         {"op": "key", "key": "I"}, {"op": "click", "at": mm(*R(*IRIS_PX)), "after": 400},
         {"op": "key", "key": "K"}, {"op": "click", "at": mm(IRIS_C[0] + IRIS_R, IRIS_C[1]), "after": 400}, st("fill_iris"),
         # radial gradient: fill type combo, then drag centre -> edge with the gradient tool
         {"op": "key", "key": "V"}, {"op": "click", "at": mm(IRIS_C[0], IRIS_C[1] + 1.2), "after": 300},
         {"op": "click", "at": W("p_fill_type"), "after": 600}, {"op": "click", "at": W("popup:径向渐变"), "after": 500},
         {"op": "key", "key": "G"},
         {"op": "drag", "from": mm(IRIS_C[0], IRIS_C[1] - 0.4), "to": mm(IRIS_C[0], IRIS_C[1] + IRIS_R)}, st("grad"),
         # ---- 6. pupil + white highlight without stroke
         {"op": "key", "key": "L"},
         {"op": "drag", "from": mm(*PUP_C), "to": mm(PUP_C[0] + PUP_R, PUP_C[1] + PUP_R), "mods": "alt+shift"},
         {"op": "key", "key": "I"}, {"op": "click", "at": mm(*R(*PUPIL_PX)), "after": 400},
         {"op": "key", "key": "K"}, {"op": "click", "at": mm(PUP_C[0] + PUP_R, PUP_C[1]), "after": 400}, st("pupil"),
         {"op": "key", "key": "D"}, st("pupil_d"),               # swatches only: the selected pupil keeps its colour
         {"op": "click", "at": W("swatch:stroke"), "after": 300}, {"op": "key", "key": "SLASH", "after": 300},
         {"op": "click", "at": W("swatch:fill"), "after": 300},
         {"op": "key", "key": "L"},
         {"op": "drag", "from": mm(*HL_C), "to": mm(HL_C[0] + 0.35, HL_C[1] + 0.3), "mods": "alt"}, st("highlight"),
         # ---- 7. clip the Iris layer to the sclera path, layer opacity 90
         {"op": "click", "at": W("tree:L1:c0", 0.5), "after": 500},
         {"op": "click", "at": W("l_clip"), "after": 600}, {"op": "click", "at": W("popup:Sclera / 路径 1"), "after": 500},
         *typed(W("l_opacity", 0.3), "90", enter=True), st("clip"),
         {"op": "key", "key": "A", "mods": "ctrl+shift"},
         {"op": "shot", "name": "02_drawn", "region": "window"},
         {"op": "shot", "name": "03_canvas", "region": "canvas"},
         # ---- 8. undo / redo round trip (10 steps)
         {"op": "click", "at": W("canvas", 0.97, 0.97)},
         {"op": "key", "key": "Z", "mods": "ctrl", "repeat": 10, "after": 600}, st("undo10"),
         {"op": "key", "key": "Y", "mods": "ctrl", "repeat": 10, "after": 600}, st("redo10"),
         # ---- 9. save as SVG
         {"op": "key", "key": "S", "mods": "ctrl", "after": 300}, *native_save(SVG), st("saved"),
         # ---- 10. export PNG via the shortcut: 600 dpi, 0.3 mm bleed, mirror, white underlay
         {"op": "key", "key": "E", "mods": "ctrl+shift", "after": 900}, st("pngdlg"),
         *typed(W("dlgw:QAbstractSpinBox:0", 0.3), "600"),
         *typed(W("dlgw:QAbstractSpinBox:1", 0.3), "0.3"),
         {"op": "click", "at": W("dlgw:QCheckBox:0", 0.0, 0.5, dx=16)},
         {"op": "click", "at": W("dlgw:QCheckBox:1", 0.0, 0.5, dx=16)},
         {"op": "click", "at": W("dlg:确定"), "after": 300}, *native_save(PNG, 4000), st("png"),
         # ---- 11. export PDF and .ai via the File menu
         {"op": "click", "at": W("menu:file"), "after": 500}, {"op": "hover", "at": W("popup:导出"), "ms": 700},
         {"op": "click", "at": W("popup:导出为 PDF（矢量，真实尺寸）…"), "after": 900}, st("pdfdlg"),
         {"op": "click", "at": W("dlgw:QCheckBox:0", 0.0, 0.5, dx=16)},     # mirror off again (remembered from PNG)
         {"op": "click", "at": W("dlg:确定"), "after": 300}, *native_save(PDF, 3000), st("pdf"),
         {"op": "click", "at": W("menu:file"), "after": 500}, {"op": "hover", "at": W("popup:导出"), "ms": 700},
         {"op": "click", "at": W("popup:导出为 Illustrator .ai（需本机装 Illustrator）…"), "after": 900}, st("aidlg"),
         {"op": "click", "at": W("dlg:确定"), "after": 300}, *native_save(AI, 1000),
         {"op": "wait", "ms": 90000},
         {"op": "focus"}, st("ai"),
         {"op": "files", "paths": [SVG, PNG, PNG_UL, PDF, PDF_UL, AI]},
         {"op": "copyout", "paths": [SVG, PNG, PNG_UL, PDF]},
         # ---- 12. New, then reopen the saved SVG
         {"op": "key", "key": "N", "mods": "ctrl", "after": 900}, st("new2dlg"),
         {"op": "click", "at": W("dlg:确定"), "after": 800}, st("new2"),
         {"op": "key", "key": "O", "mods": "ctrl", "after": 300}, *native_save(SVG, 2500), st("reopen"),
         {"op": "shot", "name": "04_reopened", "region": "window"},
         {"op": "kill"}]
    return o


def check(r, ck):
    g = r.s

    def lay(st):
        return (st or {}).get("doc", {}).get("layers", [])

    def ell(st, k):
        es = [s for L in lay(st) for s in L["shapes"] if s["type"] == "ellipse"]
        return es[k] if len(es) > k else None

    def shp(st, name):
        for L in lay(st):
            for s in L["shapes"]:
                if s["name"] == name:
                    return s
        return None

    n = g("new")
    ck(n and n["doc"]["width"] == 14 and n["doc"]["height"] == 8 and not n["doc"]["references"] and n["undo"] == 0,
       "Ctrl+N -> 14 x 8 mm blank document", n and (n["doc"]["width"], n["doc"]["height"]))
    r2 = g("refs2")
    refs = (r2 or {}).get("doc", {}).get("references", [])
    ck(len(refs) == 2 and [x["name"] for x in refs] == ["art", "photo"] and all(x["opacity"] == 1.0 for x in refs),
       "two pictures dragged in become two opaque references", [(x["name"], x["opacity"]) for x in refs])
    ck(r2 and r2.get("cmp_index") == 1 and r2.get("cmp_loaded"), "the compare window shows a reference after the second drop",
       r2 and (r2.get("cmp_index"), r2.get("cmp_loaded")))
    fd = g("faded")
    fr = (fd or {}).get("doc", {}).get("references", [])
    ck(len(fr) == 2 and abs(fr[0]["opacity"] - 0.5) < 1e-6 and fr[1]["visible"] is False and fd["sel_ref"] is None,
       "art faded to 50 % (slider + PageDown), photo hidden, deselected", [(x["opacity"], x["visible"]) for x in fr])
    ly = g("layers")
    ck([L["name"] for L in lay(ly)] == ["Sclera", "Iris"], "layers renamed by double-click: Sclera, Iris", [L["name"] for L in lay(ly)])
    sc = shp(g("sclera"), "路径 1")
    ck(sc is not None and sc["paths"][0]["closed"] and len(sc["paths"][0]["nodes"]) == 4 and lay(g("sclera"))[0]["shapes"][0] is not None,
       "pen: closed 4-node sclera on the Sclera layer", sc and len(sc["paths"][0]["nodes"]))
    if sc:
        nd = sc["paths"][0]["nodes"]
        ck(near(nd[1][4:6], (9.6, 1.5), 0.06) and near(nd[1][2:4], (4.4, 1.5), 0.06), "pen: smooth top point has symmetric handles", nd[1])
    ps, fs = g("pick_sc"), g("fill_sc")
    ck(ps and fs and ps["undo"] == g("sclera")["undo"] and shp(fs, "路径 1")["fill"] == ps["style"]["fill"]
       and fs["undo"] == ps["undo"] + 1, "eyedropper -> swatch only; bucket fills the sclera (one undo step)",
       fs and shp(fs, "路径 1")["fill"])
    ir = g("iris")
    e = ell(ir, 0)
    ck(e is not None and abs(e["ellipse"][2] - IRIS_R) < 0.05 and abs(e["ellipse"][2] - e["ellipse"][3]) < 1e-6 and near(e["ellipse"][:2], IRIS_C, 0.05)
       and any(s["type"] == "ellipse" for s in lay(ir)[1]["shapes"]), "Alt+Shift ellipse: iris circle from the centre on the Iris layer",
       e and e["ellipse"])
    gr = ell(g("grad"), 0)
    ck(gr is not None and gr["fill"]["type"] == "radial" and near(gr["fill"]["vector"][0], (IRIS_C[0], IRIS_C[1] - 0.4), 0.06)
       and near(gr["fill"]["vector"][1], (IRIS_C[0], IRIS_C[1] + IRIS_R), 0.06),
       "fill type -> 径向渐变 + gradient tool drag sets centre and edge", gr and gr["fill"])
    pu = ell(g("pupil"), 1)
    pd = ell(g("pupil_d"), 1)
    ck(pd is not None and pu is not None and pd["fill"] == pu["fill"] and g("pupil_d")["style"]["fill"] == {"type": "solid", "color": "#ffffff"},
       "D with the pupil selected changes only the swatches (pupil keeps its colour)", pd and pd["fill"])
    ck(pu is not None and pu["fill"]["type"] == "solid" and all(abs(int(pu["fill"]["color"][i:i + 2], 16) - int("252942"[i - 1:i + 1], 16)) <= 12 for i in (1, 3, 5)),
       "pupil filled with the picked pupil colour (~#252942)",
       pu and pu["fill"])
    hl = ell(g("highlight"), 2)
    ck(hl is not None and hl["fill"] == {"type": "solid", "color": "#ffffff"} and not hl.get("stroke"),
       "highlight drawn with white fill (D) and no stroke (stroke swatch + / before drawing)", hl and (hl["fill"], hl.get("stroke")))
    cl = g("clip")
    L1 = lay(cl)[1] if len(lay(cl)) > 1 else {}
    ck(L1.get("clip") == (sc or {}).get("id") and abs(L1.get("opacity", 0) - 90) < 1e-6, "Iris layer clipped to the sclera, opacity 90 %",
       (L1.get("clip"), L1.get("opacity")))
    u10, r10 = g("undo10"), g("redo10")
    ck(u10 and r10 and cl and r10["doc"] == cl["doc"] and u10["doc"] != cl["doc"] and r10["redo"] == 0,
       "10 x Ctrl+Z then 10 x Ctrl+Y returns to exactly the same document", u10 and r10 and (u10["undo"], r10["undo"], r10["redo"]))
    sv = g("saved")
    ck(sv and sv["path"] and sv["path"].lower().endswith(SVG.split("\\")[-1].lower()) and sv["dirty"] is False, "Ctrl+S saves wf_t1.svg (title clean)",
       sv and (sv["path"], sv["dirty"], sv["title"]))
    pdg = g("pngdlg")
    ck(pdg and (pdg.get("modal") or {}).get("title") == "导出 PNG" and "确定" in (pdg["modal"] or {}).get("buttons", []),
       "Ctrl+Shift+E opens the PNG export dialog (Chinese buttons)", pdg and pdg.get("modal"))
    files = {}
    for e_ in r.log:
        if e_.get("op") == "files" and isinstance(e_.get("res"), list):
            for row in e_["res"]:
                parts = row.rsplit(" ", 1)
                files[parts[0].lower()] = None if parts[1] == "MISSING" else int(parts[1])
    want = [(SVG, 1000), (PNG, 1000), (PNG_UL, 500), (PDF, 1000), (AI, 10000)]
    for p, mn in want:
        sz = files.get(p.lower())
        ck(sz is not None and sz > mn, "file written: %s (%s bytes)" % (p.split("\\")[-1], sz), sz)
    ck(files.get((PDF_UL).lower()) is not None, "PDF export remembered the white underlay option", files)
    try:
        from PIL import Image
        import os
        im = Image.open(os.path.join(r.dir, PNG.split("\\")[-1]))
        W_, H_ = im.size
        exp_w, exp_h = round((14 + 0.6) * 600 / 25.4), round((8 + 0.6) * 600 / 25.4)
        ck(abs(W_ - exp_w) <= 2 and abs(H_ - exp_h) <= 2, "PNG is 600 dpi with 0.3 mm bleed (%dx%d, expected ~%dx%d)" % (W_, H_, exp_w, exp_h))
        rgba = im.convert("RGBA")
        px = lambda x_mm, y_mm: rgba.getpixel((int((0.3 + x_mm) * 600 / 25.4), int((0.3 + y_mm) * 600 / 25.4)))
        hl_m = px(14 - HL_C[0] - 0.17, HL_C[1] + 0.15)       # mirrored highlight
        pu_m = px(14 - PUP_C[0], PUP_C[1] + 0.3)
        ck(hl_m[3] > 200 and min(hl_m[:3]) > 230, "PNG mirrored: the white highlight sits on the mirrored side", hl_m)
        ck(pu_m[3] > 200 and max(pu_m[:3]) < 90, "PNG: pupil is dark", pu_m)
        out = px(13.6, 0.3)
        ck(out[3] < 30, "PNG: outside the sclera is transparent", out)
        ul = Image.open(os.path.join(r.dir, PNG_UL.split("\\")[-1])).convert("RGBA")
        c = ul.getpixel((int((0.3 + 7.0) * 600 / 25.4), int((0.3 + 4.0) * 600 / 25.4)))
        ck(ul.size == im.size and c[3] > 200 and min(c[:3]) > 240, "white underlay PNG: same size, white silhouette", (ul.size, c))
    except Exception as ex:  # noqa: BLE001
        ck(False, "PNG pixel checks could run", repr(ex))
    ai = g("ai")
    ck(ai is not None and ai.get("modal") is None and ai["doc"] == (sv or {}).get("doc"), "after the .ai export no dialog is left and the document is unchanged",
       ai and (ai.get("modal"), ai.get("tip")))
    ck(ai is not None and ".ai" in (ai.get("tip") or "") or ai is not None and "已导出" in (ai.get("tip") or ""), "status bar confirms the .ai export",
       ai and ai.get("tip"))
    n2 = g("new2")
    ck(n2 and not lay(n2)[0]["shapes"] and n2["path"] is None and not n2["doc"]["references"], "Ctrl+N on a saved document -> blank, untitled",
       n2 and (n2["path"], len(lay(n2)[0]["shapes"])))
    ro = g("reopen")
    ck(ro and sv and ro["doc"] == sv["doc"] and ro["dirty"] is False and ro["undo"] == 0,
       "Ctrl+O reopens wf_t1.svg exactly as saved (layers, clip, gradient, references)", ro and (ro["path"], ro["dirty"]))
