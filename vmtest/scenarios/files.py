"""Files: save / save-as / export / new / open / import a plain SVG / document settings / close prompts, all with real input.

Flow (one app session):
  draw 2 ellipses + 1 open pen path -> Ctrl+S (native Save dialog, type a name WITHOUT extension) -> t1_<RID>.svg
  -> nudge (title gets *) -> Ctrl+Shift+S with a .png name -> information box -> OK (document path unchanged)
  -> File > Export > PNG with the mouse (DPI 600, bleed 0.5, mirror, white underlay) -> e1_<RID>.png + e1_<RID>_白底.png
  -> Export PDF (options remembered) / SVG (mirror switched off) / JSX
  -> Ctrl+N while dirty: Cancel keeps the document; Ctrl+N again: Discard -> New dialog -> Lagoon template
  -> Ctrl+O t1 svg (document restored exactly) -> Ctrl+O the plain exported SVG -> "import as reference?" Yes
  -> File > 文档设置: width 24 / height 14 with scaling -> shapes and reference scale x2
  -> title-bar close button with unsaved changes -> question -> Cancel; Ctrl+Q -> question -> Cancel -> kill.
File names carry a run id (RID) so a re-run never meets an "already exists, replace?" prompt in C:\\eyedecal\\work.
"""
import copy
import json
import os
import re
import struct
import time

from edtest import mm, W, shapes, shape, near, WORK

TAG = "files"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

APP = "眼贴设计器"
RID = time.strftime("%H%M%S")

ITEM_EXPORT = "导出"
ITEM_PNG = "导出为 PNG 图片…"
ITEM_PDF = "导出为 PDF（矢量，真实尺寸）…"
ITEM_SVG = "导出为 SVG（纯净矢量）…"
ITEM_JSX = "导出 Illustrator 脚本 .jsx…"
ITEM_DOCSET = "文档设置（画板尺寸）…"
UNDER = "_白底"

# native dialog label -> expected window title (Qt passes the caption to the Windows dialog)
NATIVE = [("save_native", "保存"), ("saveas_native", "保存"), ("export_png_native", "导出"), ("export_pdf_native", "导出"),
          ("export_svg_native", "导出"), ("export_jsx_native", "导出"), ("open_native", "打开"), ("open_plain_native", "打开")]
OPTIONAL_STATES = ("save_native",)     # hook may not answer while a native dialog runs its own loop


def _names(rid):
    return {"t1": "t1_%s" % rid,                       # typed without extension
            "t1svg": "t1_%s.svg" % rid,
            "sa": "t1_%s_sa.png" % rid,
            "e1": "e1_%s.png" % rid, "e1u": "e1_%s%s.png" % (rid, UNDER),
            "p1": "p1_%s.pdf" % rid, "p1u": "p1_%s%s.pdf" % (rid, UNDER),
            "x1": "x1_%s.svg" % rid,
            "j1": "j1_%s.jsx" % rid}


def P(name):
    return WORK + "\\" + name


# ---------------------------------------------------------------------------------------------------- plan
def ops():
    n = _names(RID)
    o = []

    def add(*xs):
        o.extend(xs)

    def native(path, label, after=1500, extra=()):
        """A native Windows file dialog is open: log windows, select the whole file-name text, type a full path, Enter."""
        add({"op": "windows", "label": label}, *extra,
            {"op": "key", "key": "END"},
            {"op": "key", "key": "HOME", "mods": "shift"},
            {"op": "type", "text": path},
            {"op": "key", "key": "ENTER", "after": after})

    def export_menu(item):
        add({"op": "click", "at": W("menu:file"), "after": 500},
            {"op": "hover", "at": W("popup:" + ITEM_EXPORT), "ms": 700},
            {"op": "click", "at": W("popup:" + item), "after": 1200})

    def fls(label, *names):
        paths = [P(x) for x in names]
        add({"op": "files", "paths": paths, "label": label}, {"op": "copyout", "paths": paths})

    add({"op": "start"},
        {"op": "note", "text": "RID=" + RID},
        {"op": "state", "name": "s0"})

    # ---- build a small document: two unfilled ellipses + an open 3-node pen path
    add({"op": "click", "at": W("tool:ellipse")},
        {"op": "drag", "from": mm(2, 2), "to": mm(5, 5)},
        {"op": "drag", "from": mm(7, 1.5), "to": mm(11, 4.5)},
        {"op": "click", "at": W("tool:pen")},
        {"op": "click", "at": mm(6.5, 5.6)},
        {"op": "click", "at": mm(8.5, 6.3)},
        {"op": "click", "at": mm(10.5, 5.6)},
        {"op": "key", "key": "ENTER"},
        {"op": "click", "at": W("tool:select")},
        {"op": "state", "name": "drawn"},
        {"op": "shot", "name": "drawn", "region": "canvas"})

    # ---- Ctrl+S on an untitled document -> native Save dialog; name typed without extension
    add({"op": "key", "key": "S", "mods": "ctrl", "after": 3000})
    native(P(n["t1"]), "save_native", after=1500,
           extra=({"op": "shot", "name": "save_native"}, {"op": "state", "name": "save_native"}))
    add({"op": "state", "name": "saved1"},
        {"op": "shot", "name": "saved_title"})
    fls("f_t1", n["t1svg"])

    # ---- edit -> title gets *
    add({"op": "click", "at": mm(2, 3.5)},                  # left edge of ellipse 1 (outline hit)
        {"op": "key", "key": "RIGHT", "mods": "shift"},     # nudge 0.1 mm
        {"op": "state", "name": "edited"})

    # ---- Ctrl+Shift+S with a .png name -> exported picture + information box, document path unchanged
    add({"op": "key", "key": "S", "mods": "ctrl+shift", "after": 2000})
    native(P(n["sa"]), "saveas_native", after=2500)
    add({"op": "state", "name": "sa_box"},
        {"op": "shot", "name": "sa_box", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 500},
        {"op": "state", "name": "sa_after"})
    fls("f_sa", n["sa"])

    # ---- File > Export > PNG with the mouse; DPI 600, bleed 0.5, mirror on, white underlay on
    add({"op": "click", "at": W("menu:file"), "after": 500},
        {"op": "state", "name": "menu_file"},
        {"op": "hover", "at": W("popup:" + ITEM_EXPORT), "ms": 700},
        {"op": "shot", "name": "menu_export"},
        {"op": "click", "at": W("popup:" + ITEM_PNG), "after": 1200},
        {"op": "state", "name": "exp_png_dlg"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:0", fx=0.3)},
        {"op": "key", "key": "A", "mods": "ctrl"},
        {"op": "type", "text": "600"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:1", fx=0.3)},
        {"op": "key", "key": "A", "mods": "ctrl"},
        {"op": "type", "text": "0.5"},
        {"op": "click", "at": W("dlgw:QCheckBox:0", fx=0, dx=12)},     # mirror (indicator)
        {"op": "click", "at": W("dlgw:QCheckBox:1", fx=0, dx=12)},     # white underlay (indicator)
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:2", fx=0.3)},  # white choke -> 0 (outline-only test drawing)
        {"op": "key", "key": "A", "mods": "ctrl"}, {"op": "type", "text": "0"},
        {"op": "shot", "name": "exp_png_dlg", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 2000})
    native(P(n["e1"]), "export_png_native", after=3000)
    add({"op": "state", "name": "exp_png_done"})
    fls("f_e1", n["e1"], n["e1u"])

    # ---- Export PDF (bleed / mirror / underlay remembered)
    export_menu(ITEM_PDF)
    add({"op": "state", "name": "exp_pdf_dlg"},
        {"op": "shot", "name": "exp_pdf_dlg", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 2000})
    native(P(n["p1"]), "export_pdf_native", after=3000)
    add({"op": "state", "name": "exp_pdf_done"})
    fls("f_p1", n["p1"], n["p1u"])

    # ---- Export SVG with mirror switched OFF
    export_menu(ITEM_SVG)
    add({"op": "state", "name": "exp_svg_dlg"},
        {"op": "click", "at": W("dlgw:QCheckBox:0", fx=0, dx=12)},     # mirror -> off
        {"op": "shot", "name": "exp_svg_dlg", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 2000})
    native(P(n["x1"]), "export_svg_native", after=1500)
    add({"op": "state", "name": "exp_svg_done"})
    fls("f_x1", n["x1"])

    # ---- Export JSX (mirror stays off)
    export_menu(ITEM_JSX)
    add({"op": "state", "name": "exp_jsx_dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 2000})
    native(P(n["j1"]), "export_jsx_native", after=1500)
    add({"op": "state", "name": "exp_jsx_done"})
    fls("f_j1", n["j1"])

    # ---- Ctrl+N while dirty: Cancel keeps the document; again: Discard -> New dialog -> Lagoon template
    add({"op": "key", "key": "N", "mods": "ctrl", "after": 800},
        {"op": "state", "name": "new_q"},
        {"op": "shot", "name": "new_q", "region": "dlg"},
        {"op": "click", "at": W("dlg:取消"), "after": 500},
        {"op": "state", "name": "new_cancel"},
        {"op": "key", "key": "N", "mods": "ctrl", "after": 800},
        {"op": "state", "name": "new_q2"},
        {"op": "click", "at": W("dlg:丢弃"), "after": 1000},
        {"op": "state", "name": "new_dlg"},
        {"op": "click", "at": W("dlgw:QRadioButton:1", fx=0, dx=12)},  # 示例：Lagoon 眼睛
        {"op": "shot", "name": "new_dlg", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 1500},
        {"op": "state", "name": "lagoon"},
        {"op": "shot", "name": "lagoon", "region": "canvas"})

    # ---- Ctrl+O the saved SVG -> document restored exactly
    add({"op": "key", "key": "O", "mods": "ctrl", "after": 2000})
    native(P(n["t1svg"]), "open_native", after=1500)
    add({"op": "state", "name": "opened"},
        {"op": "shot", "name": "opened", "region": "canvas"})

    # ---- Ctrl+O the plain exported SVG -> "import as reference?" -> Yes
    add({"op": "key", "key": "O", "mods": "ctrl", "after": 2000})
    native(P(n["x1"]), "open_plain_native", after=1200)
    add({"op": "state", "name": "import_q"},
        {"op": "shot", "name": "import_q", "region": "dlg"},
        {"op": "click", "at": W("dlg:是"), "after": 1200},
        {"op": "state", "name": "import_yes"},
        {"op": "key", "key": "ESC"},        # closes a "读不了这张图" warning if one appeared; otherwise just deselects
        {"op": "shot", "name": "import_ref", "region": "canvas"})

    # ---- File > 文档设置: 24 x 14 mm with scaling (default checked)
    add({"op": "click", "at": W("menu:file"), "after": 500},
        {"op": "click", "at": W("popup:" + ITEM_DOCSET), "after": 1000},
        {"op": "state", "name": "docset_dlg"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:0", fx=0.3)},
        {"op": "key", "key": "A", "mods": "ctrl"},
        {"op": "type", "text": "24"},
        {"op": "click", "at": W("dlgw:QAbstractSpinBox:1", fx=0.3)},
        {"op": "key", "key": "A", "mods": "ctrl"},
        {"op": "type", "text": "14"},
        {"op": "shot", "name": "docset_dlg", "region": "dlg"},
        {"op": "click", "at": W("dlg:确定"), "after": 1000},
        {"op": "state", "name": "docset_done"},
        {"op": "shot", "name": "docset_done", "region": "canvas"})

    # ---- close with unsaved changes: title-bar X (maximized: right end of the caption) -> Cancel; Ctrl+Q -> Cancel
    add({"op": "click", "at": W("window", fx=1.0, fy=0.0, dx=-40, dy=-30), "after": 1000},
        {"op": "state", "name": "close_q"},
        {"op": "shot", "name": "close_q"},
        {"op": "click", "at": W("dlg:取消"), "after": 600},
        {"op": "state", "name": "close_cancel"},
        {"op": "key", "key": "Q", "mods": "ctrl", "after": 1000},
        {"op": "state", "name": "quit_q"},
        {"op": "shot", "name": "quit_q", "region": "dlg"},
        {"op": "click", "at": W("dlg:取消"), "after": 600},
        {"op": "state", "name": "quit_cancel"},
        {"op": "windows", "label": "final"},
        {"op": "kill"})
    return o


# ---------------------------------------------------------------------------------------------------- helpers
def _np(p):
    return os.path.normcase(os.path.normpath(p)) if isinstance(p, str) and p else p


def _g(st, key, default=None):
    return st.get(key, default) if isinstance(st, dict) else default


def _doc(st):
    d = _g(st, "doc")
    return d if isinstance(d, dict) else None


def _modal(st):
    m = _g(st, "modal")
    return m if isinstance(m, dict) else None


def _buttons(st):
    m = _modal(st)
    return list(m.get("buttons") or []) if m else []


def _texts(st):
    m = _modal(st)
    return "\n".join(str(t) for t in (m.get("texts") or [])) if m else ""


def _widgets(st):
    w = _g(st, "widgets")
    return w if isinstance(w, dict) else {}


def _same(a, b):
    if a is None or b is None:
        return False
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def _approx(a, b, tol=1e-6):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_approx(a[k], b[k], tol) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_approx(x, y, tol) for x, y in zip(a, b))
    return a == b


def _ell(st, sid):
    s = shape(st, sid) if _doc(st) else None
    return s.get("ellipse") if s and s.get("type") == "ellipse" else None


def _layout():
    """op label / state name -> 1-based op index (matches log entry 'i')."""
    idx = {}
    for k, op in enumerate(ops()):
        if op.get("label"):
            idx[op["label"]] = k + 1
        if op.get("op") == "state":
            idx["state:" + op["name"]] = k + 1
    return idx


def _log(r):
    lg = getattr(r, "log", None)
    return lg if isinstance(lg, list) else []


def _log_entry(r, i):
    for e in _log(r):
        if isinstance(e, dict) and e.get("i") == i and e.get("op") not in ("init",):
            return e
    return None


def _rows(e):
    res = e.get("res") if isinstance(e, dict) else None
    if res is None:
        return []
    return [str(x) for x in (res if isinstance(res, list) else [res])]


def _rid_from_log(r):
    for e in _log(r):
        if isinstance(e, dict) and e.get("op") == "note":
            m = re.match(r"RID=(\w+)", str(e.get("res") or ""))
            if m:
                return m.group(1)
    return None


def _sizes(r, idx, label):
    """{normcase path: size or None (missing)} from a labelled files op."""
    out = {}
    e = _log_entry(r, idx.get(label))
    for row in _rows(e):
        p, _, sz = row.rpartition(" ")
        out[_np(p)] = None if sz == "MISSING" or not sz.isdigit() else int(sz)
    return out


def _out(r, name):
    d = getattr(r, "dir", None)
    return os.path.join(d, name) if d else None


def _read(path, mode="rb", **kw):
    try:
        with open(path, mode, **kw) as f:
            return f.read()
    except (OSError, TypeError, ValueError):
        return None


def _png(path):
    b = _read(path)
    if not b:
        return None
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return {"bad": b[:8].hex()}
    w, h = struct.unpack(">II", b[16:24])
    phys, i = None, 8
    while i + 8 <= len(b):
        ln = struct.unpack(">I", b[i:i + 4])[0]
        typ = b[i + 4:i + 8]
        if typ == b"pHYs":
            phys = list(struct.unpack(">IIB", b[i + 8:i + 17]))
        if typ == b"IEND":
            break
        i += 12 + ln
    info = {"w": w, "h": h, "phys": phys}
    try:
        from PIL import Image
        im = Image.open(path).convert("RGBA")
        info["bbox"] = im.getchannel("A").getbbox()
        vis = [c for c in im.getdata() if c[3] > 0]
        info["n_vis"] = len(vis)
        info["mean_rgb"] = [round(sum(c[k] for c in vis) / len(vis), 1) for k in range(3)] if vis else None
    except Exception as e:  # Pillow missing / unreadable
        info["pil"] = repr(e)
    return info


def _content_box(doc):
    xs, ys = [], []
    for s in shapes({"doc": doc}):
        if not s.get("visible", True):
            continue
        hw = ((s.get("stroke") or {}).get("width") or 0) / 2.0
        if s.get("type") == "ellipse":
            cx, cy, rx, ry = s["ellipse"]
            xs += [cx - abs(rx) - hw, cx + abs(rx) + hw]
            ys += [cy - abs(ry) - hw, cy + abs(ry) + hw]
        else:
            for p in s.get("paths", []):
                for nd in p["nodes"]:
                    for k in (0, 2, 4):
                        xs += [nd[k] - hw, nd[k] + hw]
                        ys += [nd[k + 1] - hw, nd[k + 1] + hw]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _expected_bbox(doc, img_w, bleed, mirror):
    b = _content_box(doc) if doc else None
    if not b or not img_w:
        return None
    wd = doc["width"]
    k = img_w / (wd + 2 * bleed)
    x0, y0, x1, y1 = b
    if mirror:
        x0, x1 = wd - x1, wd - x0
    return [round((x0 + bleed) * k, 2), round((y0 + bleed) * k, 2), round((x1 + bleed) * k, 2), round((y1 + bleed) * k, 2)]


def _bbox_ok(info, exp, tol=3):
    bb = (info or {}).get("bbox")
    return bool(bb and exp and all(abs(a - e) <= tol for a, e in zip(bb, exp)))


def _pdf(path):
    b = _read(path)
    if not b:
        return None
    m = re.search(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", b)
    box = [float(x) for x in m.groups()] if m else None
    return {"head": b[:5].decode("latin-1"), "size": len(b), "mediabox": box}


def _scaled(doc, k, w, h):
    d = copy.deepcopy(doc)
    for s in shapes({"doc": d}):
        if s.get("type") == "ellipse":
            cx, cy, rx, ry = s["ellipse"]
            s["ellipse"] = [cx * k, cy * k, abs(rx * k), abs(ry * k)]
        else:
            for p in s.get("paths", []):
                p["nodes"] = [[v * k for v in nd] for nd in p["nodes"]]
        if s.get("stroke"):
            s["stroke"]["width"] = s["stroke"]["width"] * k
    for r in d.get("references", []):
        r["matrix"] = [v * k for v in r["matrix"]]
    d["width"], d["height"] = float(w), float(h)
    return d


def _title(name, dirty):
    return "%s%s - %s" % (name, " *" if dirty else "", APP)


# ---------------------------------------------------------------------------------------------------- checks
def check(r, ck):
    rid = _rid_from_log(r) or RID
    n = _names(rid)
    idx = _layout()
    S = r.s
    ex = {k: os.path.normcase(P(v)) for k, v in n.items()}

    # ---- start / build
    s0 = S("s0")
    ck(s0 is not None and len(shapes(s0)) == 0 and _g(s0, "dirty") is False and _g(s0, "path") is None
       and _g(s0, "title") == _title("未命名", False),
       "start: blank untitled document, clean title", s0 and (len(shapes(s0)), _g(s0, "dirty"), _g(s0, "title")))
    d0 = _doc(s0) or {}
    ck(d0.get("width") == 12 and d0.get("height") == 7, "start: 12 x 7 mm artboard", (d0.get("width"), d0.get("height")))

    dr = S("drawn")
    sh = shapes(dr)
    ck(len(sh) == 3 and [s.get("type") for s in sh] == ["ellipse", "ellipse", "path"],
       "build: 2 ellipses + 1 pen path", [(s.get("id"), s.get("type")) for s in sh])
    e1, e2 = _ell(dr, 1), _ell(dr, 2)
    ck(e1 is not None and near(e1, (3.5, 3.5, 1.5, 1.5)), "build: ellipse 1 = drag (2,2)-(5,5)", e1)
    ck(e2 is not None and near(e2, (9, 3, 2, 1.5)), "build: ellipse 2 = drag (7,1.5)-(11,4.5)", e2)
    p3 = shape(dr, 3)
    pn = (p3 or {}).get("paths") or [{}]
    nodes = pn[0].get("nodes") or []
    ck(p3 is not None and len(nodes) == 3 and pn[0].get("closed") is False
       and all(near(nd[:2], q) for nd, q in zip(nodes, [(6.5, 5.6), (8.5, 6.3), (10.5, 5.6)])),
       "build: open 3-node pen path where clicked", [nd[:2] for nd in nodes])
    ck(all(s.get("fill", {}).get("type") == "none" and (s.get("stroke") or {}).get("color") == "#000000"
           and near([(s.get("stroke") or {}).get("width", 0)], [0.03], 1e-9) for s in sh) and len(sh) == 3,
       "build: shapes use the default style (no fill, black 0.03 mm stroke)", [(s.get("fill"), s.get("stroke")) for s in sh])
    ck(_g(dr, "dirty") is True and _g(dr, "title") == _title("未命名", True) and _g(dr, "path") is None,
       "build: untitled document is dirty and the title has *", dr and (_g(dr, "dirty"), _g(dr, "title")))

    # ---- native dialogs (all of them)
    for label, title in NATIVE:
        e = _log_entry(r, idx.get(label))
        rows = _rows(e)
        fg = next((x for x in rows if x.startswith("FG:")), None)
        ck(fg is not None and "cls='#32770'" in fg and ("title='%s'" % title) in fg,
           "%s: a native Windows file dialog titled %s is in front" % (label, title), fg or (e and e.get("err")) or rows)

    sn = S("save_native")
    ck(True, "OBSERVE: read-only hook while the native Save dialog is open (state answered?)",
       {"answered": sn is not None, "modal": _modal(sn), "active_window": _g(sn, "active_window"),
        "err": (_log_entry(r, idx.get("state:save_native")) or {}).get("err")})

    # ---- Ctrl+S result
    sv = S("saved1")
    ck(_np(_g(sv, "path")) == ex["t1svg"], "Ctrl+S: name typed without extension -> document path is %s" % n["t1svg"],
       _g(sv, "path"))
    ck(_g(sv, "title") == _title(n["t1svg"], False), "Ctrl+S: title shows the file name without *", _g(sv, "title"))
    ck(_g(sv, "dirty") is False, "Ctrl+S: dirty flag cleared", _g(sv, "dirty"))
    ck(_same(_doc(sv), _doc(dr)) and _g(sv, "undo") == _g(dr, "undo"), "Ctrl+S: saving does not change the document or undo",
       sv and (_g(sv, "undo"), _g(dr, "undo")))
    ck(str(_g(sv, "tip", "")).startswith("已保存："), "Ctrl+S: status bar says 已保存", _g(sv, "tip"))
    sz = _sizes(r, idx, "f_t1")
    ck((sz.get(ex["t1svg"]) or 0) > 0, "Ctrl+S: %s written in the guest" % n["t1svg"], sz)
    txt = _read(_out(r, n["t1svg"]), "r", encoding="utf-8")
    meta = None
    if txt:
        m = re.search(r'<metadata id="eyedecal"><!\[CDATA\[(.*?)\]\]></metadata>', txt, re.S)
        if m:
            try:
                meta = json.loads(m.group(1).replace("]]]]><![CDATA[>", "]]>"))
            except ValueError:
                meta = None
    ck(txt is not None and 'width="12.0000mm"' in txt and "<ellipse" in txt and "<path" in txt,
       "saved SVG is a plain 12 mm wide SVG with the shapes", (txt or "")[:300])
    ck(_same(meta, _doc(dr)), "saved SVG metadata holds exactly the drawn document",
       None if meta is None else {"meta_shapes": len(shapes({"doc": meta})), "keys": sorted(meta)})

    # ---- edit -> *
    ed = S("edited")
    a, b = _ell(ed, 1), _ell(sv, 1)
    ck(a is not None and b is not None and abs(a[0] - (b[0] + 0.1)) < 1e-6 and _approx(a[1:], b[1:]),
       "edit: click ellipse 1 outline + Shift+Right moves it 0.1 mm", (a, b))
    ck(_g(ed, "sel") == [1], "edit: ellipse 1 is selected", _g(ed, "sel"))
    ck(_g(ed, "dirty") is True and _g(ed, "title") == _title(n["t1svg"], True), "edit: title gets * after a change",
       ed and (_g(ed, "dirty"), _g(ed, "title")))
    ck(_g(ed, "undo") is not None and _g(sv, "undo") is not None and _g(ed, "undo") == _g(sv, "undo") + 1,
       "edit: one undo step", ed and (_g(ed, "undo"), _g(sv, "undo")))

    # ---- Ctrl+Shift+S .png
    sb = S("sa_box")
    md = _modal(sb)
    ck(md is not None and md.get("class") == "QMessageBox" and "PNG" in _texts(sb) and n["sa"].lower() in _texts(sb).lower(),
       "Save As .png: an information box names the exported PNG", md)
    ck(_buttons(sb) == ["确定"], "Save As .png information box button is Chinese (确定, v2.2 Qt translator)",
       _buttons(sb))
    sa = S("sa_after")
    ck(sa is not None and _modal(sa) is None, "Save As .png: clicking the box button closes it", _modal(sa))
    ck(_np(_g(sa, "path")) == ex["t1svg"] and _g(sa, "title") == _title(n["t1svg"], True) and _g(sa, "dirty") is True,
       "Save As .png: document path, title and dirty flag unchanged", sa and (_g(sa, "path"), _g(sa, "title"), _g(sa, "dirty")))
    ck("已导出图片" in str(_g(sa, "tip", "")), "Save As .png: status bar says 已导出图片", _g(sa, "tip"))
    ck(_same(_doc(sa), _doc(ed)), "Save As .png: document unchanged", None)
    sz = _sizes(r, idx, "f_sa")
    ck((sz.get(ex["sa"]) or 0) > 0, "Save As .png: %s written" % n["sa"], sz)
    pi = _png(_out(r, n["sa"]))
    ck(pi is not None and pi.get("w") == 567 and pi.get("h") == 331, "Save As .png: 1200 DPI default -> 567 x 331 px", pi)
    ck(pi is not None and pi.get("phys") and pi["phys"][0] == 47244 and pi["phys"][2] == 1,
       "Save As .png: pHYs = 1200 DPI", pi and pi.get("phys"))
    exb = _expected_bbox(_doc(sa), 567, 0.0, False)
    ck(_bbox_ok(pi, exb), "Save As .png: not mirrored, no bleed (content bbox matches the document)",
       {"bbox": (pi or {}).get("bbox"), "expected": exb, "pil": (pi or {}).get("pil")})

    # ---- File menu + PNG export dialog
    mf = S("menu_file")
    items = (_g(mf, "popup") or {}).get("items") or []
    ck(all(x in items for x in ("保存", ITEM_EXPORT, ITEM_DOCSET)), "File menu opened with the mouse lists 保存 / 导出 / 文档设置", items)
    ck(bool(items), "OBSERVE: File menu items", items)
    pd = S("exp_png_dlg")
    md, wd = _modal(pd), _widgets(pd)
    ck(md is not None and md.get("title") == "导出 PNG" and "确定" in _buttons(pd) and "取消" in _buttons(pd),
       "Export > PNG via the submenu opens the Qt export dialog", md)
    ck(all(k in wd for k in ("dlgw:QAbstractSpinBox:0", "dlgw:QAbstractSpinBox:1", "dlgw:QCheckBox:0", "dlgw:QCheckBox:1")),
       "PNG export dialog has DPI + bleed spin boxes and mirror + underlay check boxes", sorted(k for k in wd if k.startswith("dlg")))
    ck("12.00 × 7.00 mm" in _texts(pd), "PNG export dialog states the finished size 12.00 × 7.00 mm", _texts(pd))
    ck(md is not None, "OBSERVE: PNG export dialog buttons / texts", md)
    pdn = S("exp_png_done")
    tip = str(_g(pdn, "tip", ""))
    ck(tip.startswith("已导出：") and n["e1"] in tip and ("e1_%s%s.png" % (rid, UNDER)) in tip,
       "PNG export: status bar lists the PNG and the _白底 PNG", tip)
    ck(_np(_g(pdn, "path")) == ex["t1svg"] and _g(pdn, "dirty") is True and _same(_doc(pdn), _doc(ed)),
       "PNG export: document, path and dirty flag unchanged", pdn and (_g(pdn, "path"), _g(pdn, "dirty")))
    sz = _sizes(r, idx, "f_e1")
    ck((sz.get(ex["e1"]) or 0) > 0 and (sz.get(ex["e1u"]) or 0) > 0, "PNG export: %s and its _白底 file exist" % n["e1"], sz)
    pi = _png(_out(r, n["e1"]))
    ck(pi is not None and pi.get("w") == 307 and pi.get("h") == 189,
       "PNG export: DPI 600 + bleed 0.5 mm -> 307 x 189 px", pi)
    ck(pi is not None and pi.get("phys") and pi["phys"][0] == 23622, "PNG export: pHYs = 600 DPI", pi and pi.get("phys"))
    exb = _expected_bbox(_doc(pdn), 307, 0.5, True)
    ck(_bbox_ok(pi, exb), "PNG export: content is mirrored (bbox matches the mirrored document + bleed)",
       {"bbox": (pi or {}).get("bbox"), "expected_mirrored": exb,
        "expected_unmirrored": _expected_bbox(_doc(pdn), 307, 0.5, False), "pil": (pi or {}).get("pil")})
    ck(pi is not None and pi.get("mean_rgb") is not None and max(pi["mean_rgb"]) < 80, "PNG export: artwork pixels are black strokes",
       pi and pi.get("mean_rgb"))
    pu = _png(_out(r, n["e1u"]))
    ck(pu is not None and pu.get("w") == 307 and pu.get("h") == 189 and _bbox_ok(pu, exb),
       "PNG export: _白底 file has the same size and the mirrored outline", pu)
    ck(pu is not None and pu.get("mean_rgb") is not None and min(pu["mean_rgb"]) > 200, "PNG export: _白底 pixels are white",
       pu and pu.get("mean_rgb"))

    # ---- PDF
    fd = S("exp_pdf_dlg")
    md, wd = _modal(fd), _widgets(fd)
    ck(md is not None and md.get("title") == "导出 PDF", "Export > PDF opens its dialog", md)
    ck("dlgw:QAbstractSpinBox:0" in wd and "dlgw:QAbstractSpinBox:2" not in wd and "dlgw:QCheckBox:1" in wd,
       "PDF dialog: bleed + white choke but no DPI field; mirror + underlay", sorted(k for k in wd if k.startswith("dlgw")))
    sz = _sizes(r, idx, "f_p1")
    ck((sz.get(ex["p1"]) or 0) > 0 and (sz.get(ex["p1u"]) or 0) > 0, "PDF export: PDF and remembered _白底 PDF written", sz)
    pf, pfu = _pdf(_out(r, n["p1"])), _pdf(_out(r, n["p1u"]))
    ck(pf is not None and pf["head"].startswith("%PDF") and pfu is not None and pfu["head"].startswith("%PDF"),
       "PDF export: both files are PDFs", (pf, pfu))
    mb = (pf or {}).get("mediabox")
    ck(mb is not None and abs((mb[2] - mb[0]) - 13 / 25.4 * 72) <= 1.0 and abs((mb[3] - mb[1]) - 8 / 25.4 * 72) <= 1.0,
       "PDF export: page = 13 x 8 mm (12 x 7 + remembered 0.5 mm bleed)", pf)
    pdd = S("exp_pdf_done")
    ck(n["p1"] in str(_g(pdd, "tip", "")) and _np(_g(pdd, "path")) == ex["t1svg"], "PDF export: status bar + path unchanged",
       pdd and (_g(pdd, "tip"), _g(pdd, "path")))

    # ---- SVG (mirror off)
    vd = S("exp_svg_dlg")
    md, wd = _modal(vd), _widgets(vd)
    ck(md is not None and md.get("title") == "导出 SVG" and "dlgw:QCheckBox:0" in wd and "dlgw:QCheckBox:1" not in wd
       and not any(k.startswith("dlgw:QAbstractSpinBox") for k in wd),
       "Export > SVG dialog: only the mirror check box", (md, sorted(k for k in wd if k.startswith("dlgw"))))
    sz = _sizes(r, idx, "f_x1")
    ck((sz.get(ex["x1"]) or 0) > 0, "SVG export: %s written" % n["x1"], sz)
    xt = _read(_out(r, n["x1"]), "r", encoding="utf-8")
    ck(xt is not None and '<metadata id="eyedecal">' not in xt, "SVG export: plain SVG without editable metadata", (xt or "")[:200])
    ck(xt is not None and "matrix(-1" not in xt and xt.count("<ellipse") == 2 and "<path" in xt,
       "SVG export: mirror switched off -> not mirrored, 2 ellipses + path", (xt or "")[:400])
    xd = S("exp_svg_done")
    ck(n["x1"] in str(_g(xd, "tip", "")), "SVG export: status bar lists the file", _g(xd, "tip"))

    # ---- JSX
    jd = S("exp_jsx_dlg")
    md, wd = _modal(jd), _widgets(jd)
    ck(md is not None and md.get("title") == "导出 JSX" and "dlgw:QCheckBox:0" in wd, "Export > JSX dialog opens", md)
    sz = _sizes(r, idx, "f_j1")
    ck((sz.get(ex["j1"]) or 0) > 0, "JSX export: %s written" % n["j1"], sz)
    jt = _read(_out(r, n["j1"]), "r", encoding="utf-8-sig")
    jdoc = None
    if jt and "var D = " in jt:
        try:
            jdoc, _ = json.JSONDecoder().raw_decode(jt, jt.index("var D = ") + len("var D = "))
        except ValueError:
            jdoc = None
    jdn = S("exp_jsx_done")
    ck(jt is not None and jt.startswith("#target illustrator"), "JSX export: Illustrator script", (jt or "")[:80])
    dj = _doc(jdn)
    ck(jdoc is not None and dj is not None and jdoc.get("width") == dj.get("width") and _same(jdoc.get("layers"), dj.get("layers")),
       "JSX export: script holds the document layers unmirrored (mirror stayed off)",
       None if jdoc is None else {"w": jdoc.get("width"), "e2": (_ell({"doc": dict(dj or {}, layers=jdoc.get("layers", []))}, 2)
                                                                   if dj else None)})
    ck(_same(_doc(jdn), _doc(ed)) and _g(jdn, "dirty") is True, "exports never change the document or the dirty flag",
       jdn and _g(jdn, "dirty"))

    # ---- Ctrl+N
    nq = S("new_q")
    ck(_modal(nq) is not None and "当前文件有改动，要先保存吗？" in _texts(nq) and len(_buttons(nq)) == 3,
       "Ctrl+N while dirty asks to save with 3 buttons", _modal(nq))
    ck(sorted(_buttons(nq)) == sorted(["保存", "丢弃", "取消"]), "save question buttons are Chinese (保存 / 丢弃 / 取消)", _buttons(nq))
    nc = S("new_cancel")
    ck(nc is not None and _modal(nc) is None and _same(_doc(nc), _doc(jdn)) and _g(nc, "dirty") is True
       and _np(_g(nc, "path")) == ex["t1svg"], "Ctrl+N -> Cancel keeps the document (still dirty, same path)",
       nc and (_modal(nc), _g(nc, "dirty"), _g(nc, "path")))
    ck(_modal(S("new_q2")) is not None, "Ctrl+N again asks again", _modal(S("new_q2")))
    nd = S("new_dlg")
    md, wd = _modal(nd), _widgets(nd)
    ck(md is not None and md.get("title") == "新建" and "dlgw:QRadioButton:1" in wd and "确定" in _buttons(nd),
       "Discard -> the New dialog opens (blank / Lagoon radios)", md)
    lg = S("lagoon")
    dl = _doc(lg) or {}
    layers = dl.get("layers") or []
    ck([L.get("name") for L in layers] == ["Sclera", "Iris", "Reflections", "Liner"]
       and [len(L.get("shapes", [])) for L in layers] == [1, 13, 4, 9],
       "New -> Lagoon template: 4 layers (1/13/4/9 shapes)", [(L.get("name"), len(L.get("shapes", []))) for L in layers])
    ck([L.get("clip") for L in layers] == [None, 1, 1, None] and dl.get("width") == 12 and dl.get("height") == 7,
       "Lagoon template: Iris/Reflections clipped to the sclera, 12 x 7 mm", ([L.get("clip") for L in layers], dl.get("width")))
    ck(_g(lg, "dirty") is False and _g(lg, "path") is None and _g(lg, "undo") == 0 and _g(lg, "title") == _title("未命名", False),
       "Lagoon template: untitled, not dirty, empty undo", lg and (_g(lg, "dirty"), _g(lg, "path"), _g(lg, "undo"), _g(lg, "title")))

    # ---- Ctrl+O saved file
    op_ = S("opened")
    ck(_same(_doc(op_), _doc(sv)), "Ctrl+O t1 svg: document restored exactly as saved",
       op_ and {"shapes": [(s.get("id"), s.get("type")) for s in shapes(op_)]})
    ck(_np(_g(op_, "path")) == ex["t1svg"] and _g(op_, "dirty") is False and _g(op_, "title") == _title(n["t1svg"], False)
       and _g(op_, "undo") == 0, "Ctrl+O: path / clean title / empty undo", op_ and (_g(op_, "path"), _g(op_, "title"), _g(op_, "undo")))

    # ---- Ctrl+O plain exported svg -> import as reference
    iq = S("import_q")
    ck(_modal(iq) is not None and "不是眼贴设计器保存的" in _texts(iq) and "是" in _buttons(iq),
       "opening a plain SVG asks to import it as a reference", _modal(iq))
    ck(len(_buttons(iq)) > 0, "OBSERVE: import question buttons (expected Yes / No)", _buttons(iq))
    iy = S("import_yes")
    refs = (_doc(iy) or {}).get("references") or []
    ref = refs[0] if refs else {}
    mtx = ref.get("matrix") or [0] * 6
    ck(_modal(iy) is None and len(refs) == 1 and _np(ref.get("path")) == ex["x1"] and ref.get("name") == "x1_%s" % rid,
       "Yes adds the SVG as reference 1 (no warning box)", {"modal": _modal(iy), "refs": refs})
    ck(len(refs) == 1 and near([ref.get("opacity", 0)], [1.0], 1e-9) and mtx[0] > 0 and abs(mtx[0] - mtx[3]) < 1e-9
       and mtx[1] == 0 and mtx[2] == 0 and min(mtx[4], mtx[5]) > -1e-6 and abs(min(mtx[4], mtx[5])) < 1e-6,
       "reference: opaque (v2.3), uniformly scaled and fitted/centred on the artboard", ref)
    ck(_g(iy, "refs_list") == ["x1_%s" % rid] and _g(iy, "sel_ref") == 0, "reference listed and selected",
       iy and (_g(iy, "refs_list"), _g(iy, "sel_ref")))
    ck(_same((_doc(iy) or {}).get("layers"), (_doc(op_) or {}).get("layers")) and _np(_g(iy, "path")) == ex["t1svg"]
       and _g(iy, "dirty") is True and _g(iy, "title") == _title(n["t1svg"], True),
       "import keeps the open document (layers, path) and marks it dirty", iy and (_g(iy, "path"), _g(iy, "title")))

    # ---- document settings
    dd = S("docset_dlg")
    md, wd = _modal(dd), _widgets(dd)
    ck(md is not None and md.get("title") == "文档设置" and "dlgw:QAbstractSpinBox:1" in wd and "dlgw:QCheckBox:0" in wd,
       "File > 文档设置 opens with width / height / scale check box", (md, sorted(k for k in wd if k.startswith("dlgw"))))
    dn = S("docset_done")
    dd_doc = _doc(dn)
    exp = _scaled(_doc(iy), 2.0, 24, 14) if _doc(iy) else None
    ck(dd_doc is not None and dd_doc.get("width") == 24 and dd_doc.get("height") == 14, "文档设置: artboard 24 x 14 mm",
       dd_doc and (dd_doc.get("width"), dd_doc.get("height")))
    ck(exp is not None and _approx(dd_doc, exp), "文档设置: shapes, stroke widths and reference scale x2 about the origin",
       {"got": [(s.get("id"), s.get("ellipse"), (s.get("stroke") or {}).get("width")) for s in shapes(dn)],
        "ref": [x.get("matrix") for x in (dd_doc or {}).get("references", [])]})
    ck(_g(dn, "undo") is not None and _g(iy, "undo") is not None and _g(dn, "undo") == _g(iy, "undo") + 1 and _g(dn, "dirty") is True,
       "文档设置: one undo step, dirty", dn and (_g(dn, "undo"), _g(iy, "undo"), _g(dn, "dirty")))

    # ---- close prompts
    cq = S("close_q")
    ck(_modal(cq) is not None and "当前文件有改动" in _texts(cq) and len(_buttons(cq)) == 3,
       "title-bar close with unsaved changes asks to save", _modal(cq))
    cc = S("close_cancel")
    ck(cc is not None and _modal(cc) is None and _same(_doc(cc), dd_doc) and _g(cc, "maximized") is True,
       "close -> Cancel keeps the window open with the document", cc and (_modal(cc), _g(cc, "maximized")))
    qq = S("quit_q")
    ck(_modal(qq) is not None and "当前文件有改动" in _texts(qq), "Ctrl+Q with unsaved changes asks too", _modal(qq))
    qc = S("quit_cancel")
    ck(qc is not None and _modal(qc) is None and _same(_doc(qc), dd_doc) and _g(qc, "dirty") is True,
       "Ctrl+Q -> Cancel keeps the window open", qc and (_modal(qc), _g(qc, "dirty")))
    fin = _rows(_log_entry(r, idx.get("final")))
    ck(any(("title='%s'" % _title(n["t1svg"], True)) in x for x in fin), "main window still exists after both cancels", fin)

    # ---- runner errors (the state during the native dialog is allowed to time out)
    allowed = {idx.get("state:" + k) for k in OPTIONAL_STATES}
    errs = [e for e in (getattr(r, "errors", None) or []) if isinstance(e, dict) and e.get("i") not in allowed]
    ck(not errs, "no runner errors (except the optional native-dialog state)", [(e.get("i"), e.get("op"), e.get("err")) for e in errs])
