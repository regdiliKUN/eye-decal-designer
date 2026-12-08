"""Coverage gaps left by pen / direct / refs / files / select / color / layers (real input only).

Covers, in one app session (blank 12 x 7 mm document):
  1  tool shortcuts never pressed elsewhere: K (bucket), G (gradient), H (hand).
  2  complaint 4 "pipette cursor like Photoshop Alt": the cursor hotspot logged by every cursor screenshot identifies the
     bitmap (pick (4,28), pen (16,3), bucket (26,28) in 32 px units).  The I-tool cursor, Alt in the select tool, Alt in the
     idle pen tool, the I tool over the compare view and Alt over the compare view must all be the SAME pipette, and the
     pen / bucket cursors must not be (cursor_shape 24 alone only says "some bitmap").
  3  complaint 1 "figure photo and character art at once": both references imported in ONE native dialog through the
     参考图 dock's 导入… button (folder typed + Enter, Alt+N, '"art.png" "photo.png"' + Enter; the menu text says 可多选);
     compare window: choose photo in its combo, I-tool click in the compare view picks without Alt, wheel + drag pans,
     （不显示） empties it, 在对照窗里显示 on the reference page shows the selected reference.
  4  eyedropper with two overlapping references: Alt+click in the SELECT tool picks the TOP visible reference's original
     colour into the selected shape; hiding the top reference (list checkbox) makes Alt+click in the idle PEN tool pick the
     lower one; APP? Alt+click over a transparent part of the reference should not give black.
  5  reference rename in the reference page (letters d / l must not trigger shortcuts); Ctrl+click on the canvas selects
     the reference, Shift+Right nudges it 0.1 mm (the dock label promises arrow keys).
  6  View -> 画板白底 off / on (state + pixels at a transparent corner of the references).
  7  complaint 2 on a MULTI-selection: Shift + corner handle scales two shapes together about the union box corner,
     Shift + drag outside the corner rotates both about the union centre (snapped to 30 deg), Ctrl+Z.
  8  complaint 5: shape opacity typed -> layers tree column, tree tooltip and props info show it.
  9  colour dialogs never opened elsewhere: double-click on the fill swatch, the fill colour button, the stroke colour
     button (QColorDialog 选择颜色, HTML field typed, Enter).
  10 Ctrl+Shift+E opens the PNG export dialog (Cancel = nothing happens).
  11 complaint 7: Ctrl+S (dialog) -> edit -> Ctrl+S again saves silently; Ctrl+N (clean: no question) -> blank;
     APP? compare view emptied; Ctrl+O the SVG -> both references (renamed / hidden / nudged) restored exactly.

Pixel facts used (host check of ref\\art.png / photo.png, both 816 x 480 RGBA, fitted with s = 7/480, x offset 0.05):
  P_TOP (9.0, 3.0) mm = image px (613, 205): art #d6cedc, photo #f5ecf3 (uniform +-8 px, alpha 255);
  image centre (408, 240) = pupil #252942 in both; P_CLEAR (11.5, 6.5) mm = image px (785, 445): alpha 0 in both.
"""
import json
import math
import ntpath
import os
import re
import time

from edtest import mm, W, shapes, shape, near, REF_ART, REF_PHOTO, WORK  # noqa: F401

TAG = "gaps"
SETTINGS = {"continueOnError": True, "maxSeconds": 690}

APP = "眼贴设计器"
RID = time.strftime("%H%M%S")
REF_DIR = ntpath.dirname(REF_ART)                                       # C:\eyedecal\ref
MULTI = '"%s" "%s"' % (ntpath.basename(REF_ART), ntpath.basename(REF_PHOTO))
S_FIT = 7.0 / 480.0
M0 = [S_FIT, 0.0, 0.0, S_FIT, 0.05, 0.0]

TOL = 0.05            # mm, one pointer position
EPS = 1e-6            # exact arithmetic done by the app
KAPPA = 0.5522847498

SA_A, SA_B = (1.0, 0.8), (2.6, 2.2)          # SA (id 1): ellipse centre (1.8, 1.5) r (0.8, 0.7)
SB_A, SB_B = (4.4, 4.6), (6.0, 6.0)          # SB (id 2): ellipse centre (5.2, 5.3) r (0.8, 0.7)
SA_E, SB_E = (1.8, 1.5, 0.8, 0.7), (5.2, 5.3, 0.8, 0.7)
SA_LEFT, SB_LEFT = (1.0, 1.5), (4.4, 5.3)    # outline points
FOCUS = (10.5, 6.3)                          # empty artboard spot (no shape)
HOV1, HOV2, HOV3 = (9.5, 5.8), (10.0, 5.4), (10.5, 1.0)
P_TOP = (9.0, 3.0)
P_CLEAR = (11.5, 6.5)
REF_COL = {"art": (214, 206, 220), "photo": (245, 236, 243)}
PUPIL = (37, 41, 66)
WHITE = (255, 255, 255)
CANVAS_BG = (88, 88, 96)

# multi-selection transform: union box (1.0, 0.8) 5.0 x 5.2; Shift + bottom-right handle -> k = max(5.5/5.0, 5.5/5.2) = 1.1
K_EXP = 1.1
SC_FROM, SC_TO = (6.0, 6.0), (6.5, 6.3)
C1 = (1.0 + 5.0 * K_EXP / 2, 0.8 + 5.2 * K_EXP / 2)                    # (3.75, 3.66) centre after scaling
ROT_START = (1.0 + 5.0 * K_EXP + 0.23, 0.8)                             # 0.23 mm right of the top-right corner


def _rot(c, p, deg, f=1.0):
    a = math.radians(deg)
    dx, dy = p[0] - c[0], p[1] - c[1]
    return (round(c[0] + f * (dx * math.cos(a) - dy * math.sin(a)), 4),
            round(c[1] + f * (dx * math.sin(a) + dy * math.cos(a)), 4))


ROT_TO = _rot(C1, ROT_START, 28.0, 0.8)                                  # ~ +28 deg; Shift snaps to 30
SA_C2 = (round(1.0 + 0.8 * K_EXP, 3), round(0.8 + 0.7 * K_EXP, 3))      # SA centre after the scale (1.88, 1.57)
COLS = ("#1e88e5", "#fdd835", "#43a047")
HTML = "dlgw:QLineEdit:6"                    # QColorDialog HTML field (6 visible spin-box editors come first)
HOT = {"pick": (4, 28), "pen": (4, 27), "bucket": (26, 28), "zoom": (13, 13), "rotate": (16, 16)}


def _save_base(rid):
    return WORK + "\\g_" + rid


# ---------------------------------------------------------------------------------------------------- plan
def ops():
    o = []

    def add(*xs):
        o.extend(xs)

    def st(n):
        return {"op": "state", "name": n}

    def key(k, mods=None, **kw):
        d = {"op": "key", "key": k}
        if mods:
            d["mods"] = mods
        d.update(kw)
        return d

    def click(at, mods=None, **kw):
        d = {"op": "click", "at": mm(*at) if isinstance(at, tuple) else at}
        if mods:
            d["mods"] = mods
        d.update(kw)
        return d

    def hover(at, ms=300):
        return {"op": "hover", "at": mm(*at) if isinstance(at, tuple) else at, "ms": ms}

    def move(at, after=300):
        return {"op": "move", "at": mm(*at) if isinstance(at, tuple) else at, "after": after}

    def shot(n, region="canvas", cursor=False):
        d = {"op": "shot", "name": n}
        if region:
            d["region"] = region
        if cursor:
            d["cursor"] = True
        return d

    def typed(target, text):
        return [click(target), key("A", "ctrl"), {"op": "type", "text": text, "after": 300}, key("ENTER", after=500)]

    def colour_dialog(opener, name, col):
        return [opener, st("dlg_" + name), shot("dlg_" + name, "dlg"),
                click(W(HTML)), key("A", "ctrl"), {"op": "type", "text": col, "after": 300},
                key("ENTER", after=900), st(name + "_done")]

    save = _save_base(RID)
    add({"op": "start"}, {"op": "note", "text": "RID=" + RID}, st("s0"))

    # ---- 1. two unfilled ellipses; K / G / H shortcuts
    add(click(FOCUS), key("L"),
        {"op": "drag", "from": mm(*SA_A), "to": mm(*SA_B)},
        {"op": "drag", "from": mm(*SB_A), "to": mm(*SB_B)},
        st("built"),
        key("K"), hover(HOV1), st("t_k"), shot("cur_bucket", cursor=True),
        key("G"), hover(HOV1), st("t_g"),
        key("H"), hover(HOV1), st("t_h"))

    # ---- 2. cursors: pen, Alt in the idle pen tool, Alt in the select tool, I tool
    add(key("P"), hover(HOV1), st("t_p"), shot("cur_pen", cursor=True),
        {"op": "keydown", "key": "ALT"}, move(HOV2), st("alt_pen"), shot("cur_alt_pen", cursor=True),
        {"op": "keyup", "key": "ALT"}, {"op": "wait", "ms": 200},
        key("V"), {"op": "keydown", "key": "ALT"}, move(HOV3), st("alt_sel"), shot("cur_alt_sel", cursor=True),
        {"op": "keyup", "key": "ALT"}, {"op": "wait", "ms": 200},
        key("I"), hover(HOV1), st("t_i"), shot("cur_pick", cursor=True),
        key("V"), st("v_back"))

    # ---- 3. both references in ONE import dialog (参考图 dock button), multi-select by typed names
    add(click(W("btn:refs:导入…"), after=3000),
        {"op": "windows", "label": "dlg_import"},
        shot("dlg_import", region=None),
        key("END"), key("HOME", "shift"), {"op": "type", "text": REF_DIR, "after": 300}, key("ENTER", after=1800),
        key("N", "alt", after=400),
        key("END"), key("HOME", "shift"), {"op": "type", "text": MULTI, "after": 300}, key("ENTER", after=2500),
        {"op": "windows", "label": "after_import"},
        st("imp"), shot("imp", "window"))

    # ---- 4. compare window: combo -> photo, I-tool pick without Alt, wheel + pan, Alt cursor, （不显示）, 在对照窗里显示
    add(click(W("cmp_combo"), after=800), st("cmp_open"),
        click(W("popup:photo"), after=700), st("cmp_photo"),
        click(FOCUS), key("I"),
        hover(W("cmp_view"), 400), st("cmp_hover"), shot("cur_cmp_pick", "dock:compare", cursor=True),
        click(W("cmp_view"), after=400), st("cmp_pick"),
        key("V"),
        {"op": "wheel", "at": W("cmp_view"), "delta": 120, "repeat": 3}, shot("cmp_z", "cmp_view"),
        {"op": "drag", "from": W("cmp_view"), "to": W("cmp_view", dx=-200, dy=-80)},
        shot("cmp_pan", "cmp_view"), st("cmp_panned"),
        {"op": "keydown", "key": "ALT"}, move(W("cmp_view", dx=60, dy=30)),
        shot("cur_cmp_alt", "dock:compare", cursor=True),
        {"op": "keyup", "key": "ALT"}, {"op": "wait", "ms": 200},
        click(W("cmp_combo"), after=800), click(W("popup:（不显示）"), after=700), st("cmp_none"),
        click(W("ref:1"), after=500), st("rl1"),
        click(W("btn:props:在对照窗里显示"), after=500), st("cmp_btn"))

    # ---- 5. overlapping references: Alt+click (select tool) = top; hide top; Alt+click (idle pen) = lower; transparent spot
    add(key("A", "ctrl+shift"), st("desel1"),
        click(SA_LEFT), st("e_sel"),
        click(P_TOP, "alt", after=400), st("pk_top"),
        key("K"), click(SA_LEFT, after=300), st("pk_topb"), key("V"),     # v2.3: the bucket fills
        click(W("ref:1:check"), after=700), st("hid_top"),
        click(SA_LEFT), st("e_sel2"),
        key("P"), click(P_TOP, "alt", after=400), st("pk_low"),
        key("K"), click(SA_LEFT, after=300), st("pk_lowb"), key("P"),
        click(P_CLEAR, "alt", after=400), st("pk_clear"),
        key("V"))

    # ---- 6. rename reference 0 in the reference page; Ctrl+click it on the canvas; Shift+Right nudges it
    add(click(W("ref:0"), after=500), st("rn0"),
        click(W("r_name")), key("END"), key("HOME", "shift"), {"op": "type", "text": "model", "after": 300}, st("rn_typed"),
        key("ENTER", after=500), st("rn_done"),
        click(FOCUS, "ctrl", after=300), st("ref_ctrl0"),            # v2.3: Ctrl+click the selected reference = deselect
        click(FOCUS, "ctrl", after=300), st("ref_ctrl"),
        key("RIGHT", "shift"), st("ref_nudge"))

    # ---- 7. View -> 画板白底 off / on
    add(shot("wb_a"), st("wb_a"),
        click(W("menu:view"), after=500), st("viewmenu"), click(W("popup:画板白底"), after=500), st("wb_off"), shot("wb_b"),
        click(W("menu:view"), after=500), click(W("popup:画板白底"), after=500), st("wb_on"))

    # ---- 8. multi-selection: Shift + corner scale, Shift + rotate, Ctrl+Z
    add(key("A", "ctrl+shift"),
        click(SA_LEFT), click(SB_LEFT, "shift"), st("ms0"),
        {"op": "drag", "from": mm(*SC_FROM), "to": mm(*SC_TO), "mods": "shift", "after": 300}, st("ms_sc"), shot("ms_sc"),
        hover(ROT_START, 400), st("ms_rh"),
        {"op": "drag", "from": mm(*ROT_START), "to": mm(*ROT_TO), "mods": "shift", "after": 300}, st("ms_rot"), shot("ms_rot"),
        key("Z", "ctrl"), st("ms_rot_u"))

    # ---- 9. shape opacity -> tree column / tooltip / props info
    add(key("A", "ctrl+shift"), click(SA_C2, after=300), st("op0"))
    add(*typed(W("p_opacity", 0.3), "50"))
    add(st("op50"))

    # ---- 10. colour dialogs: fill swatch double-click, fill button, stroke button
    add(*colour_dialog(click(W("swatch:fill"), double=True, after=1500), "sw", COLS[0]))
    add(*colour_dialog(click(W("p_fill_btn"), after=1500), "fb", COLS[1]))
    add(*colour_dialog(click(W("p_stroke_btn"), after=1500), "sb", COLS[2]))

    # ---- 11. Ctrl+Shift+E -> PNG export dialog -> Cancel
    add(click(SA_C2, after=300), st("pre_exp"),
        key("E", "ctrl+shift", after=2000), st("exp_dlg"),
        click(W("dlg:取消"), after=1500), st("exp_cancel"))

    # ---- 12. save (dialog), edit, save again (silent), new, open with both references
    add(key("S", "ctrl", after=3000),
        {"op": "windows", "label": "save_dlg"},
        key("END"), key("HOME", "shift"), {"op": "type", "text": save}, key("ENTER", after=2000),
        st("sv1"),
        click(SA_C2, after=300), key("RIGHT", "shift"), st("ed1"),
        key("S", "ctrl", after=1500), st("sv2"),
        {"op": "windows", "label": "after_s2"},
        {"op": "files", "paths": [save + ".svg"], "label": "f_g"},
        {"op": "copyout", "paths": [save + ".svg"]},
        key("N", "ctrl", after=1500), st("new_dlg"),
        key("ENTER", after=1500), st("blank"),
        key("O", "ctrl", after=3000),
        {"op": "windows", "label": "open_dlg"},
        key("END"), key("HOME", "shift"), {"op": "type", "text": save + ".svg"}, key("ENTER", after=2500),
        st("reopened"), shot("reopened", "window"),
        {"op": "kill"})
    return o


# ---------------------------------------------------------------------------------------------------- helpers
def _g(d, *path, default=None):
    cur = d
    for k in path:
        if cur is None:
            return default
        try:
            cur = cur[k]
        except (KeyError, IndexError, TypeError):
            return default
    return default if cur is None else cur


def _refs(st):
    v = _g(st, "doc", "references")
    return v if isinstance(v, list) else []


def _names(st):
    return [r.get("name") for r in _refs(st)]


def _E(st, sid):
    s = shape(st, sid) if st else None
    return s.get("ellipse") if s and s.get("type") == "ellipse" else None


def _nodes(st, sid):
    s = shape(st, sid) if st else None
    if not s or s.get("type") != "path" or not s.get("paths"):
        return None
    return s["paths"][0]["nodes"]


def _rgb(h):
    try:
        h = str(h).strip().lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else None
    except Exception:
        return None


def _close_rgb(a, b, tol):
    return a is not None and b is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def _fill_rgb(s):
    f = _g(s, "fill")
    return _rgb(f.get("color")) if isinstance(f, dict) and f.get("type") == "solid" else None


def _sw(s):
    return (_g(s, "stroke") or {}).get("width") if isinstance(_g(s, "stroke"), dict) else None


def _dump(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


def _ell_nodes(e):
    cx, cy, rx, ry = e
    kx, ky = rx * KAPPA, ry * KAPPA
    return [[cx + rx, cy, cx + rx, cy - ky, cx + rx, cy + ky], [cx, cy + ry, cx + kx, cy + ry, cx - kx, cy + ry],
            [cx - rx, cy, cx - rx, cy + ky, cx - rx, cy - ky], [cx, cy - ry, cx - kx, cy - ry, cx + kx, cy - ry]]


def _rot_nodes(ns, c, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)

    def f(x, y):
        dx, dy = x - c[0], y - c[1]
        return c[0] + dx * ca - dy * sa, c[1] + dx * sa + dy * ca
    out = []
    for n in ns:
        p, q, r = f(n[0], n[1]), f(n[2], n[3]), f(n[4], n[5])
        out.append([p[0], p[1], q[0], q[1], r[0], r[1]])
    return out


def _nclose(a, b, eps):
    return a is not None and b is not None and len(a) == len(b) and \
        all(len(x) == len(y) and all(abs(u - v) <= eps for u, v in zip(x, y)) for x, y in zip(a, b))


def _layout():
    idx = {}
    for k, op in enumerate(ops()):
        if op.get("label"):
            idx[op["label"]] = k + 1
    return idx


def _log(r):
    lg = getattr(r, "log", None)
    return lg if isinstance(lg, list) else []


def _log_entry(r, i):
    for e in _log(r):
        if isinstance(e, dict) and e.get("i") == i and e.get("op") != "init":
            return e
    return None


def _rows(e):
    res = e.get("res") if isinstance(e, dict) else None
    if res is None:
        return []
    return [str(x) for x in (res if isinstance(res, list) else [res])]


def _fg(r, idx, label):
    return next((x for x in _rows(_log_entry(r, idx.get(label))) if x.startswith("FG:")), None)


def _rid(r):
    for e in _log(r):
        if isinstance(e, dict) and e.get("op") == "note":
            m = re.match(r"RID=(\w+)", str(e.get("res") or ""))
            if m:
                return m.group(1)
    return RID


def _hot(r, name):
    """Cursor hotspot (x, y) logged by the cursor screenshot <name>.png, or None."""
    for e in _log(r):
        if isinstance(e, dict) and e.get("op") == "shot":
            res = str(e.get("res") or "")
            if re.search(r"[\\/]%s\.png " % re.escape(name), res):
                m = re.search(r"hot (\d+),(\d+)", res)
                return (int(m.group(1)), int(m.group(2))) if m else None
    return None


def _kind(h):
    if not h:
        return None
    for k, (bx, by) in HOT.items():
        for f in (1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3):
            if abs(h[0] - bx * f) <= 1.01 and abs(h[1] - by * f) <= 1.01:
                return k
    return None


def _img(r, name):
    d = getattr(r, "dir", None)
    p = os.path.join(d, name + ".png") if d else None
    if not p or not os.path.exists(p):
        return None
    try:
        from PIL import Image
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def _px(r, shot_name, st, x, y, rad=2):
    m = _g(st, "view", "m")
    im = _img(r, shot_name)
    if not m or len(m) != 6 or im is None:
        return None
    try:
        k = float(_g(st, "view", "dpr", default=2.0))
        px = int(round((m[0] * x + m[2] * y + m[4]) * k))
        py = int(round((m[1] * x + m[3] * y + m[5]) * k))
        vals = [im.getpixel((px + dx, py + dy)) for dx in range(-rad, rad + 1) for dy in range(-rad, rad + 1)
                if 0 <= px + dx < im.size[0] and 0 <= py + dy < im.size[1]]
        return tuple(sorted(c[i] for c in vals)[len(vals) // 2] for i in range(3)) if vals else None
    except Exception:
        return None


def _mean_diff(a, b):
    try:
        from PIL import ImageChops, ImageStat
        return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0
    except Exception:
        return None


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, TypeError, ValueError):
        return None


def _tree_row(st, sid):
    for t in _g(st, "tree") or []:
        if list(t.get("key") or []) == ["shape", sid]:
            return t
    return None


def _title(name, dirty):
    return "%s%s - %s" % (name, " *" if dirty else "", APP)


# ---------------------------------------------------------------------------------------------------- checks
def check(r, ck):
    cache = {}

    def S(n):
        if n not in cache:
            try:
                cache[n] = r.s(n)
            except Exception:
                cache[n] = None
        return cache[n]

    def T(msg, names, fn):
        sts = [S(n) for n in names]
        miss = [n for n, x in zip(names, sts) if x is None]
        if miss:
            ck(False, msg, "missing state %s" % miss)
            return
        try:
            ok, ev = fn(*sts)
        except Exception as e:  # a malformed state is reported, never crashes check()
            ck(False, msg, "check raised %r" % (e,))
            return
        ck(bool(ok), msg, ev)

    def O(msg, fn):
        try:
            ev = fn()
        except Exception as e:
            ev = "observe raised %r" % (e,)
        ck(True, "OBSERVE: " + msg, ev)

    def d_undo(a, b):
        return b["undo"] - a["undo"]

    rid = _rid(r)
    save = _save_base(rid) + ".svg"
    idx = _layout()

    # ================= start / build / K G H
    T("start: blank 12 x 7 doc, no references, select tool, white artboard", ["s0"], lambda s: (
        not shapes(s) and not _refs(s) and s["tool"] == "select" and s["white_board"] is True
        and s["doc"]["width"] == 12 and s["doc"]["height"] == 7, (len(shapes(s)), len(_refs(s)), s["tool"], s["white_board"])))
    T("build: two ellipses SA (1.8,1.5 r .8x.7) and SB (5.2,5.3 r .8x.7), two undo steps", ["s0", "built"], lambda a, b: (
        _E(b, 1) is not None and _E(b, 2) is not None and near(_E(b, 1), SA_E, TOL) and near(_E(b, 2), SB_E, TOL)
        and d_undo(a, b) == 2, (_E(b, 1), _E(b, 2), d_undo(a, b))))
    T("K selects the paint bucket (bitmap cursor, tool tip)", ["t_k"], lambda s: (
        s["tool"] == "bucket" and s["cursor_shape"] == 24 and str(s.get("tip", "")).startswith("点形状"),
        (s["tool"], s["cursor_shape"], s.get("tip"))))
    T("G selects the gradient tool (cross cursor, tool tip)", ["t_g"], lambda s: (
        s["tool"] == "gradient" and s["cursor_shape"] == 2 and str(s.get("tip", "")).startswith("在形状上拖出渐变"),
        (s["tool"], s["cursor_shape"], s.get("tip"))))
    T("H selects the hand tool (open-hand cursor 17)", ["t_h"], lambda s: (
        s["tool"] == "hand" and s["cursor_shape"] == 17, (s["tool"], s["cursor_shape"])))
    T("K / G / H / P / I / Alt hovering changed nothing in the document", ["built", "v_back"], lambda a, b: (
        _dump(a["doc"]) == _dump(b["doc"]) and a["undo"] == b["undo"], (a["undo"], b["undo"])))

    # ================= cursors (complaint 4)
    hots = {n: _hot(r, n) for n in ("cur_bucket", "cur_pen", "cur_alt_pen", "cur_alt_sel", "cur_pick", "cur_cmp_pick",
                                    "cur_cmp_alt")}
    kinds = {n: _kind(h) for n, h in hots.items()}
    O("cursor hotspots logged by the cursor screenshots", lambda: {"hot": hots, "kind": kinds})
    ck(kinds["cur_pick"] == "pick", "I tool: the canvas cursor is the pipette (hotspot at its tip, 4,28 in 32 px units)",
       (hots["cur_pick"], kinds["cur_pick"]))
    ck(kinds["cur_pen"] == "pen", "pen tool: the canvas cursor is the slanted pen nib (hotspot at the nib tip), not the pipette",
       (hots["cur_pen"], kinds["cur_pen"]))
    ck(kinds["cur_bucket"] == "bucket", "bucket tool: own paint-bucket cursor (hotspot 26,28)", (hots["cur_bucket"], kinds["cur_bucket"]))
    for n, label in (("cur_alt_pen", "Alt held in the idle pen tool"), ("cur_alt_sel", "Alt held in the select tool"),
                     ("cur_cmp_pick", "I tool over the compare view"), ("cur_cmp_alt", "Alt held over the compare view")):
        ck(kinds[n] == "pick" and hots[n] == hots["cur_pick"],
           "%s shows the SAME pipette cursor as the I tool (like Photoshop Alt)" % label, (hots[n], kinds[n], hots["cur_pick"]))
    T("Alt in the idle pen tool: bitmap cursor, colour preview and 吸管 status text (pen not drawing)", ["alt_pen"], lambda s: (
        s["tool"] == "pen" and s["pen_id"] is None and s["cursor_shape"] == 24 and s.get("pick_preview") is not None
        and str(s.get("tip", "")).startswith("吸管："), (s["tool"], s["pen_id"], s["cursor_shape"], s.get("pick_preview"), s.get("tip"))))
    T("Alt in the select tool (shape selected, pointer away from its box): pipette preview", ["alt_sel"], lambda s: (
        s["tool"] == "select" and s["cursor_shape"] == 24 and s.get("pick_preview") is not None,
        (s["tool"], s["cursor_shape"], s.get("pick_preview"), s["sel"])))
    T("I selects the eyedropper", ["t_i"], lambda s: (s["tool"] == "pick" and s["cursor_shape"] == 24, (s["tool"], s["cursor_shape"])))

    # ================= multi-select import (complaint 1)
    fg = _fg(r, idx, "dlg_import")
    ck(fg is not None and "cls='#32770'" in fg and "title='导入参考图" in fg,
       "参考图 dock 导入… opens the native import dialog", fg or _rows(_log_entry(r, idx.get("dlg_import"))))
    T("ONE import dialog with '\"art.png\" \"photo.png\"' adds BOTH references (fitted, opaque, visible), one undo step each",
      ["built", "imp"], lambda a, b: (
          sorted(_names(b)) == ["art", "photo"] and all(near(x.get("matrix", []), M0, 1e-3) and len(x.get("matrix", [])) == 6
                                                        and abs(x.get("opacity", 0) - 1.0) < 1e-9 and x.get("visible") is True
                                                        for x in _refs(b)) and d_undo(a, b) == 2,
          {"refs": [(x.get("name"), x.get("path")) for x in _refs(b)], "undo": d_undo(a, b), "modal": b.get("modal")}))
    T("both references listed; compare window switched on (2 references) and shows the first one", ["imp"], lambda s: (
        s["refs_list"] == _names(s) and s["cmp_items"] == ["（不显示）"] + _names(s) and s["cmp_index"] == 1
        and s["cmp_loaded"] is True and s["sel_ref"] == 1 and s["page"] == 2,
        (s["refs_list"], s["cmp_items"], s["cmp_index"], s["cmp_loaded"], s["sel_ref"])))
    O("windows after the multi import (expected: no file dialog / warning left)", lambda: _rows(_log_entry(r, idx.get("after_import"))))

    # ================= compare window
    T("compare combo opens with （不显示） / art / photo", ["cmp_open"], lambda s: (
        all(("popup:" + t) in (s.get("widgets") or {}) for t in ("（不显示）", "art", "photo")),
        sorted(k for k in (s.get("widgets") or {}) if k.startswith("popup:"))))
    T("choosing photo in the compare combo shows photo (document untouched)", ["imp", "cmp_photo"], lambda a, b: (
        b["cmp_items"][b["cmp_index"]] == "photo" and b["cmp_loaded"] is True and d_undo(a, b) == 0,
        (b["cmp_index"], b["cmp_items"], b["cmp_loaded"], d_undo(a, b))))
    T("I tool + click in the compare view (no Alt) picks the original pupil #252942 into the fill swatch", ["cmp_photo", "cmp_pick"],
      lambda a, b: (_close_rgb(_rgb(_g(b, "style", "fill", "color")), PUPIL, 6) and _g(b, "style", "fill", "type") == "solid"
                    and str(b.get("tip", "")).startswith("从对照窗吸到") and "原图颜色" in str(b.get("tip", ""))
                    and d_undo(a, b) == 0 and b["tool"] == "pick",
                    (_g(b, "style", "fill"), b.get("tip"), d_undo(a, b), b["tool"])))
    za, zb = _img(r, "cmp_z"), _img(r, "cmp_pan")
    if za is not None and zb is not None and za.size == zb.size:
        dd = _mean_diff(za, zb)
        ck(dd is not None and dd > 3, "dragging inside the zoomed compare view pans it (screenshot changes)", dd)
    else:
        O("compare pan screenshot comparison skipped (missing / size mismatch / no PIL)", lambda: (za and za.size, zb and zb.size))
    T("wheel + drag in the compare view keep the shown reference and do not touch the document", ["cmp_pick", "cmp_panned"],
      lambda a, b: (b["cmp_items"][b["cmp_index"]] == "photo" and b["cmp_flipped"] is False and d_undo(a, b) == 0,
                    (b["cmp_index"], b["cmp_flipped"], d_undo(a, b))))
    T("compare combo （不显示） empties the compare view", ["cmp_none"], lambda s: (
        s["cmp_index"] == 0 and s["cmp_loaded"] is False, (s["cmp_index"], s["cmp_loaded"])))
    T("reference list row 1 shows the reference page", ["rl1"], lambda s: (s["sel_ref"] == 1 and s["page"] == 2, (s["sel_ref"], s["page"])))
    T("在对照窗里显示 shows the selected reference in the compare window", ["rl1", "cmp_btn"], lambda a, b: (
        b["cmp_index"] == 2 and b["cmp_loaded"] is True and b["cmp_items"][2] == _names(b)[1] and d_undo(a, b) == 0,
        (b["cmp_index"], b["cmp_items"], b["cmp_loaded"])))

    # ================= overlapping references: which one does the eyedropper read?
    T("Ctrl+Shift+A, click on SA's outline selects SA", ["e_sel"], lambda s: (s["sel"] == [1] and s["sel_ref"] is None, (s["sel"], s["sel_ref"])))

    def pick_ok(a, b, c, which, tool):
        """v2.3: Alt+click loads the swatch only (b, SA unchanged); the bucket then fills SA (c)."""
        nm = _names(b)[which]
        other = _names(b)[1 - which]
        sw = b["style"]["fill"].get("color") if b["style"]["fill"].get("type") == "solid" else None
        got = tuple(int(sw[i:i + 2], 16) for i in (1, 3, 5)) if sw else None
        filled = _fill_rgb(shape(c, 1))
        ok = (_close_rgb(got, REF_COL.get(nm), 8) and not _close_rgb(got, REF_COL.get(other), 15)
              and ("“%s”原色" % nm) in str(b.get("tip", "")) and d_undo(a, b) == 0 and b["tool"] == tool
              and len(shapes(b)) == 2 and b["pen_id"] is None and filled == got and d_undo(b, c) == 1)
        return ok, {"got": got, "want %s" % nm: REF_COL.get(nm), "filled": filled, "tip": b.get("tip"), "undo": (d_undo(a, b), d_undo(b, c)),
                    "tool": b["tool"], "shapes": len(shapes(b)), "visible": [x.get("visible") for x in _refs(b)]}
    T("select tool + Alt+click: the TOP visible reference's original colour goes into the swatch; bucket fills SA", ["e_sel", "pk_top", "pk_topb"],
      lambda a, b, c: pick_ok(a, b, c, 1, "select"))
    T("unticking the top reference in the list hides it (one undo step)", ["pk_topb", "hid_top"], lambda a, b: (
        [x.get("visible") for x in _refs(b)] == [True, False] and d_undo(a, b) == 1,
        ([x.get("visible") for x in _refs(b)], d_undo(a, b), b["sel_ref"], b["sel"])))
    T("canvas click re-selects SA after the list click", ["e_sel2"], lambda s: (s["sel"] == [1], (s["sel"], s["sel_ref"])))
    T("idle pen tool + Alt+click: picks the now-top LOWER reference into the swatch, no path started; bucket fills SA",
      ["e_sel2", "pk_low", "pk_lowb"], lambda a, b, c: pick_ok(a, b, c, 0, "pen"))
    T("Alt+click over a TRANSPARENT part of the reference does not pick black (alpha 0 has no colour)", ["pk_clear"],
      lambda s: (s["style"]["fill"].get("color") not in ("#000000", None), (s["style"]["fill"], s.get("tip"))))

    # ================= reference rename + nudge
    T("list click selects reference 0 (reference page)", ["rn0"], lambda s: (s["sel_ref"] == 0 and s["page"] == 2, (s["sel_ref"], s["page"])))
    T("typing 'model' in the reference name box: d / l do not trigger D / L (tool, style, document unchanged)", ["rn0", "rn_typed"],
      lambda a, b: (b["tool"] == a["tool"] and _dump(b["style"]) == _dump(a["style"]) and d_undo(a, b) == 0 and b.get("focus") == "r_name",
                    (b["tool"], b["style"], d_undo(a, b), b.get("focus"))))
    T("Enter renames the reference (document, list, compare combo, page title), one undo step", ["rn_typed", "rn_done"], lambda a, b: (
        _names(b)[0] == "model" and b["refs_list"][0] == "model" and "model" in b["cmp_items"] and b["p_title"] == "参考图：model"
        and d_undo(a, b) == 1, (_names(b), b["refs_list"], b["cmp_items"], b["p_title"], d_undo(a, b))))
    T("Ctrl+click on the canvas selects the visible reference (hidden top one is skipped), canvas focused, nothing moved",
      ["rn_done", "ref_ctrl"], lambda a, b: (b["sel_ref"] == 0 and b.get("focus") == "view" and d_undo(a, b) == 0
                                             and _dump(_refs(a)) == _dump(_refs(b)), (b["sel_ref"], b.get("focus"), d_undo(a, b))))
    T("Shift+Right nudges the selected reference exactly +0.1 mm (other reference untouched), one undo step", ["ref_ctrl", "ref_nudge"],
      lambda a, b: (abs(_refs(b)[0]["matrix"][4] - _refs(a)[0]["matrix"][4] - 0.1) < 1e-9
                    and all(abs(x - y) < 1e-12 for i, (x, y) in enumerate(zip(_refs(a)[0]["matrix"], _refs(b)[0]["matrix"])) if i != 4)
                    and _dump(_refs(a)[1]) == _dump(_refs(b)[1]) and d_undo(a, b) == 1,
                    (_refs(a)[0]["matrix"], _refs(b)[0]["matrix"], d_undo(a, b))))

    # ================= white board
    T("View menu lists 画板白底", ["viewmenu"], lambda s: ("画板白底" in (_g(s, "popup", "items") or []), _g(s, "popup", "items")))
    T("View -> 画板白底 switches the white artboard off and on again, document untouched", ["wb_a", "wb_off", "wb_on"], lambda a, b, c: (
        a["white_board"] is True and b["white_board"] is False and c["white_board"] is True and a["undo"] == b["undo"] == c["undo"],
        (a["white_board"], b["white_board"], c["white_board"], a["undo"], c["undo"])))
    pa, pb = _px(r, "wb_a", S("wb_a"), *P_CLEAR), _px(r, "wb_b", S("wb_off"), *P_CLEAR)
    if pa is None or pb is None:
        O("white-board pixel check skipped (screenshot / state / PIL missing)", lambda: (pa, pb))
    else:
        ck(_close_rgb(pa, WHITE, 14) and _close_rgb(pb, CANVAS_BG, 14),
           "screenshots: white board shows white through the transparent reference corner, off shows the canvas grey", (pa, pb))

    # ================= multi-selection transform (complaint 2)
    T("click + Shift+click select SA and SB; one box = union (1.0,0.8) 5.0 x 5.2", ["ms0"], lambda s: (
        s["sel"] == [1, 2] and s["box"] is not None and near(s["box"], (1.0, 0.8, 5.0, 5.2), 0.08), (s["sel"], s["box"])))

    def ms_scale(a, b):
        bx = a["box"]
        e0 = [_E(a, 1), _E(a, 2)]
        e1 = [_E(b, 1), _E(b, 2)]
        k = e1[0][2] / e0[0][2]
        ok = True
        for p, q in zip(e0, e1):
            ok = ok and abs(q[2] - p[2] * k) < EPS and abs(q[3] - p[3] * k) < EPS \
                and abs(q[0] - (bx[0] + (p[0] - bx[0]) * k)) < EPS and abs(q[1] - (bx[1] + (p[1] - bx[1]) * k)) < EPS
        k_want = (SC_TO[0] - bx[0]) / bx[2]
        sw_ok = all(abs(_sw(shape(b, i)) - _sw(shape(a, i))) < 1e-9 for i in (1, 2))     # v2.2: stroke width kept
        box_ok = near(b["box"], (bx[0], bx[1], bx[2] * k, bx[3] * k), EPS)
        return (ok and sw_ok and box_ok and abs(k - k_want) < 0.012 and b["sel"] == [1, 2] and d_undo(a, b) == 1,
                {"k": round(k, 5), "k_want": round(k_want, 5), "e": e1, "box": b["box"], "stroke_ok": sw_ok, "undo": d_undo(a, b)})
    T("Shift + corner handle scales BOTH shapes by one factor about the union box's opposite corner (stroke width kept), one undo step",
      ["ms0", "ms_sc"], ms_scale)
    T("hover just outside the union box corner: rotate (bitmap) cursor", ["ms_rh"], lambda s: (s["cursor_shape"] == 24, s["cursor_shape"]))

    def ms_rot(a, b):
        bx = a["box"]
        c = (bx[0] + bx[2] / 2, bx[1] + bx[3] / 2)
        ok = True
        ev = {}
        for i in (1, 2):
            want = _rot_nodes(_ell_nodes(_E(a, i)), c, 30.0)
            got = _nodes(b, i)
            ok = ok and _nclose(got, want, 1e-6) and shape(b, i)["paths"][0]["closed"]
            ev[i] = {"n0": [round(v, 4) for v in (got or [[0] * 6])[0]], "want_n0": [round(v, 4) for v in want[0]]}
        return ok and b["sel"] == [1, 2] and d_undo(a, b) == 1, dict(ev, undo=d_undo(a, b), centre=c)
    T("Shift + drag outside the corner rotates BOTH shapes about the union centre, snapped to exactly 30 deg (one undo step)",
      ["ms_sc", "ms_rot"], ms_rot)
    T("Ctrl+Z undoes the group rotation exactly", ["ms_sc", "ms_rot_u"], lambda a, b: (
        _dump(a["doc"]["layers"]) == _dump(b["doc"]["layers"]) and b["redo"] == 1, (b["undo"], b["redo"])))

    # ================= opacity info (complaint 5)
    T("click inside the filled SA selects it alone", ["op0"], lambda s: (s["sel"] == [1], s["sel"]))

    def op_ok(a, b):
        row = _tree_row(b, 1) or {}
        info = str(b.get("p_info", ""))
        ok = (abs(shape(b, 1).get("opacity", -1) - 50) < 1e-9 and _g(b, "props", "opacity") == 50
              and (row.get("cols") or ["", "", ""])[2] == "50%" and "不透明度 50%" in str(row.get("tip", ""))
              and "不透明度 50%" in info and "矢量椭圆" in info and d_undo(a, b) == 1)
        return ok, {"opacity": shape(b, 1).get("opacity"), "tree": row.get("cols"), "tip": row.get("tip"), "info": info,
                    "undo": d_undo(a, b)}
    T("opacity 50 typed: shape, layers-tree 不透明 column, tree tooltip and props info all say 50 % (one undo step)",
      ["op0", "op50"], op_ok)

    # ================= colour dialogs
    for name, prev, label, which, col in (("sw", "op50", "double-click on the fill swatch", "fill", COLS[0]),
                                          ("fb", "sw_done", "the fill colour button", "fill", COLS[1]),
                                          ("sb", "fb_done", "the stroke colour button", "stroke", COLS[2])):
        T("%s opens the colour dialog 选择颜色" % label, ["dlg_" + name], lambda s: (
            _g(s, "modal", "class") == "QColorDialog" and _g(s, "modal", "title") == "选择颜色", s.get("modal")))

        def dlg_done(a, b, which=which, col=col, name=name):
            sa, sb_ = shape(a, 1), shape(b, 1)
            if name == "sw":      # v2.3: the swatch dialog changes only the swatch; the shape is untouched
                ok = (_dump(sb_) == _dump(sa) and _g(b, "style", "fill") == {"type": "solid", "color": col})
                return ok and b.get("modal") is None and d_undo(a, b) == 0, (_g(b, "style", "fill"), b.get("modal"), d_undo(a, b))
            if which == "fill":
                ok = _g(sb_, "fill") == {"type": "solid", "color": col} and _dump(_g(sb_, "stroke")) == _dump(_g(sa, "stroke"))
            else:
                ok = (str(_g(sb_, "stroke", "color")).lower() == col and abs(_sw(sb_) - _sw(sa)) < 1e-12
                      and _dump(_g(sb_, "fill")) == _dump(_g(sa, "fill")))
            return ok and b.get("modal") is None and d_undo(a, b) == 1, (_g(sb_, which), b.get("modal"), d_undo(a, b))
        T(("HTML %s + Enter in the swatch dialog sets only the fill swatch (SA unchanged, no undo step)" % col) if name == "sw" else
          ("HTML %s + Enter in that dialog sets SA's %s only (dialog closed, one undo step)" % (col, which)),
          [prev, name + "_done"], dlg_done)

    # ================= Ctrl+Shift+E
    T("Ctrl+Shift+E opens the PNG export dialog", ["exp_dlg"], lambda s: (_g(s, "modal", "title") == "导出 PNG", s.get("modal")))
    T("Cancel closes it: nothing exported, document untouched", ["pre_exp", "exp_cancel"], lambda a, b: (
        b.get("modal") is None and d_undo(a, b) == 0 and not str(b.get("tip", "")).startswith("已导出"), (b.get("modal"), b.get("tip"))))

    # ================= save / save again / new / open (complaint 7 + 1)
    fs = _fg(r, idx, "save_dlg")
    ck(fs is not None and "cls='#32770'" in fs and "title='保存'" in fs, "first Ctrl+S on the untitled document opens the Save dialog", fs)
    gname = ntpath.basename(save)
    T("first save: %s, clean title" % gname, ["sv1"], lambda s: (
        ntpath.normcase(str(s["path"])) == ntpath.normcase(save) and s["dirty"] is False and s["title"] == _title(gname, False),
        (s["path"], s["dirty"], s["title"])))
    T("saved references remember a path relative to the file (..\\ref\\…)", ["sv1"], lambda s: (
        len(_refs(s)) == 2 and all(ntpath.normcase(str(x.get("relpath", ""))).endswith(ntpath.normcase("ref\\" + ntpath.basename(x["path"])))
                                   for x in _refs(s)), [x.get("relpath") for x in _refs(s)]))
    T("edit after saving: title gets *", ["sv1", "ed1"], lambda a, b: (
        b["dirty"] is True and b["title"] == _title(gname, True) and abs(_E(b, 1)[0] - _E(a, 1)[0] - 0.1) < 1e-9,
        (b["dirty"], b["title"], _E(b, 1))))
    T("second Ctrl+S saves silently (no dialog), same path, clean title, status 已保存", ["ed1", "sv2"], lambda a, b: (
        b.get("modal") is None and b["path"] == a["path"] and b["dirty"] is False and b["title"] == _title(gname, False)
        and str(b.get("tip", "")).startswith("已保存"), (b.get("modal"), b["path"], b["dirty"], b["title"], b.get("tip"))))
    fa = _fg(r, idx, "after_s2")
    ck(fa is not None and "#32770" not in fa and ("title='%s'" % _title(gname, False)) in fa,
       "no native dialog after the second Ctrl+S (main window in front)", fa)
    txt = _read(os.path.join(getattr(r, "dir", "") or "", gname))
    meta = None
    if txt:
        m = re.search(r'<metadata id="eyedecal"><!\[CDATA\[(.*?)\]\]></metadata>', txt, re.S)
        if m:
            try:
                meta = json.loads(m.group(1).replace("]]]]><![CDATA[>", "]]>"))
            except ValueError:
                meta = None
    T("the file on disk holds the document of the SECOND save (nudge included, both references)", ["sv2"], lambda s: (
        meta is not None and _dump(meta) == _dump(s["doc"]),
        None if meta is None else {"meta_refs": [x.get("name") for x in meta.get("references", [])], "sa": _E({"doc": meta}, 1)}))
    T("Ctrl+N on a clean document goes straight to the New dialog", ["new_dlg"], lambda s: (
        _g(s, "modal", "title") == "新建", s.get("modal")))
    T("New (blank): no shapes, no references, empty lists, untitled", ["blank"], lambda s: (
        not shapes(s) and not _refs(s) and s["refs_list"] == [] and s["cmp_items"] == ["（不显示）"] and s["path"] is None
        and s["undo"] == 0, (len(shapes(s)), len(_refs(s)), s["refs_list"], s["cmp_items"], s["path"])))
    T("APP? after New the compare window no longer shows the previous document's reference", ["blank"], lambda s: (
        s["cmp_loaded"] is False, (s["cmp_index"], s["cmp_loaded"])))
    fo = _fg(r, idx, "open_dlg")
    ck(fo is not None and "cls='#32770'" in fo and "title='打开'" in fo, "Ctrl+O opens the native Open dialog", fo)
    T("Ctrl+O restores the saved document exactly: both references (renamed, hidden, nudged), shapes, colours", ["sv2", "reopened"],
      lambda a, b: (_dump(a["doc"]) == _dump(b["doc"]) and b["refs_list"] == _names(b) and b["cmp_items"] == ["（不显示）"] + _names(b)
                    and ntpath.normcase(str(b["path"])) == ntpath.normcase(save) and b["dirty"] is False and b["undo"] == 0
                    and b.get("modal") is None,
                    {"refs": [(x.get("name"), x.get("visible")) for x in _refs(b)], "list": b["refs_list"], "path": b["path"],
                     "modal": b.get("modal")}))

    # ================= runner
    errs = [e for e in (getattr(r, "errors", None) or []) if isinstance(e, dict)]
    ck(not errs, "runner executed every op without an error", [(e.get("i"), e.get("op"), e.get("err")) for e in errs][:8])
