"""Selection and the free-transform box (select tool V) with real input.

Covers: ellipse tool drag, Shift = circle, Alt = from centre; select tool click on a filled shape; click on the
outline of an unfilled shape selects it, click inside it does not; hover cursors (inside box = SizeAll, corner /
edge handles = resize arrows, just outside a corner = rotate bitmap, screenshot with cursor); drag inside the box
moves, Shift (pressed mid-drag) constrains to horizontal / vertical; corner handle scale, edge handle scale (one
axis), Shift = proportional, Alt = from centre; rotate by dragging just outside a corner, Shift snaps to 15 degrees
(ellipse becomes a 4-node path); Shift+click toggles; Esc deselects; marquee on empty space, Shift+marquee adds;
Ctrl+A; arrow / Shift+arrow nudge of the whole selection; Ctrl+C, Ctrl+V (+0.2 mm), Ctrl+Shift+V (in place), Ctrl+X,
Delete; arrange Ctrl+] Ctrl+Shift+] Ctrl+[ Ctrl+Shift+[; Object menu horizontal / vertical flip with the mouse;
typing X / Y / W / H into the properties geometry boxes + Enter; every document change is exactly one undo step and
selection changes add none.

Layout (mm, artboard 12 x 7; ids in creation order):
  A (id 1) unfilled ellipse, drag (1.0,0.8)->(3.0,2.3): centre (2,1.55) r (1,0.75)
      after the move tests ("base A"): centre (3.1,1.85), box x 2.1-4.1, y 1.1-2.6; every scale is undone again
  B (id 2) unfilled circle, Shift-drag (5.0,0.8)->(6.4,1.6): box (5.0,0.8)-(6.4,2.2), centre (5.7,1.5) r 0.7
  C (id 3) unfilled ellipse, Alt-drag (9.6,1.5)->(10.8,2.1): centre (9.6,1.5) r (1.2,0.6), box x 8.4-10.8, y 0.9-2.1
  T (id 4) white-filled triangle (after D), pen (1.0,4.2) (3.0,4.2) (1.0,6.2) closed: box (1,4.2) 2 x 2
  Rotate zone: 0.22 mm right of C's top-right corner (11.02,0.9): >8 px from the handle and <22 px from the corner
  for any zoom between ~42 and ~95 px/mm (an offscreen dry run of this plan fitted the view at ~77 px/mm).  Pasted copy of B (id 5) sits at B + (0.2,0.2) from the clipboard phase on.
"""
import math

from edtest import mm, W, shapes, shape, near

TAG = "select"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

TOL = 0.05          # mm, one pointer position (rounded to 1 logical px, about 0.02 mm)
TOL2 = 0.08         # mm, a value built from two or more pointer positions
EPS = 1e-9          # exact arithmetic done by the app (translate, flip, undo)
KAPPA = 0.5522847498
A_ID, B_ID, C_ID, T_ID = 1, 2, 3, 4

# ---- build
A_FROM, A_TO = (1.0, 0.8), (3.0, 2.3)
B_FROM, B_TO = (5.0, 0.8), (6.4, 1.6)                  # Shift: |dx| 1.4 > |dy| 0.8 -> 1.4 x 1.4 circle
C_FROM, C_TO = (9.6, 1.5), (10.8, 2.1)                 # Alt: press point is the centre
T_PTS = [(1.0, 4.2), (3.0, 4.2), (1.0, 6.2)]
T_IN = (1.6, 4.9)                                      # inside T (>= 0.49 mm from every edge)
# ---- A, original position
A_CEN0, A_RIGHT0, A_BR0, A_TOPMID0 = (2.0, 1.55), (3.0, 1.55), (3.0, 2.3), (2.0, 0.8)
EMPTY_HOVER = (6.5, 4.0)
# ---- moves
MOVE1_TO = (2.5, 1.85)                                 # +0.5, +0.3
MOVE2_TO = (3.1, 2.05)                                 # +0.6, +0.2 with Shift -> horizontal only
MOVE3_FROM, MOVE3_TO = (3.1, 1.85), (3.2, 2.35)        # +0.1, +0.5 with Shift -> vertical only (undone)
# ---- scale on base A (box 2.1-4.1 x 1.1-2.6, centre 3.1,1.85); each one is undone afterwards
SC1_FROM, SC1_TO = (4.1, 2.6), (4.5, 3.1)              # bottom-right corner: sx 1.2, sy 1.333
SC2_FROM, SC2_TO = (2.1, 1.85), (1.6, 2.05)            # left edge: sx 1.25, the y movement is ignored
SC3_FROM, SC3_TO = (2.1, 1.1), (1.7, 1.0)              # top-left corner + Shift: sx 1.2 > sy 1.067 -> both 1.2
SC4_FROM, SC4_TO = (4.1, 2.6), (4.4, 2.8)              # bottom-right corner + Alt: about the centre
A_TOP = (3.1, 1.1)
# ---- rotate C
C_CEN = (9.6, 1.5)
C_TOP = (9.6, 0.9)
ROT_START = (11.02, 0.9)                               # 0.22 mm right of the corner: 9-20 px at 45-90 px/mm


def _rot_pt(c, s, deg):
    a = math.atan2(s[1] - c[1], s[0] - c[0]) + math.radians(deg)
    r = math.hypot(s[0] - c[0], s[1] - c[1])
    return (round(c[0] + r * math.cos(a), 3), round(c[1] + r * math.sin(a), 3))


ROT1_TO = _rot_pt(C_CEN, ROT_START, 30)                # free rotation, about +30 deg
ROT2_TO = _rot_pt(C_CEN, ROT_START, 41)                # Shift: about +41 deg -> snapped to 45
# ---- toggles / marquee / clipboard / arrange
B_TOP, B_BOT = (5.7, 0.8), (5.7, 2.2)
M1_FROM, M1_TO = (6.0, 3.0), (2.8, 2.0)                # touches A (bottom) and B (bottom) only
M2_FROM, M2_TO = (0.5, 6.6), (1.3, 5.6)                # touches T's lower-left corner only
# ---- geometry (T after both flips: (3,6.2) (1,6.2) (3,4.2) -> after X/Y/W/H: (4,6) (1.5,6) (4,4.5))
GEO = [("p_geo0", "1.5"), ("p_geo1", "4.5"), ("p_geo2", "2.5"), ("p_geo3", "1.5")]
T_IN2 = (3.4, 5.6)

CUR_ARROW, CUR_CROSS, CUR_VER, CUR_HOR, CUR_FDIAG, CUR_ALL, CUR_BITMAP = 0, 2, 5, 6, 8, 9, 24


def ops():
    def st(n):
        return {"op": "state", "name": n}

    def key(k, mods=None, **kw):
        d = {"op": "key", "key": k}
        if mods:
            d["mods"] = mods
        d.update(kw)
        return d

    def click(p, mods=None, **kw):
        d = {"op": "click", "at": mm(*p) if isinstance(p, tuple) else p}
        if mods:
            d["mods"] = mods
        d.update(kw)
        return d

    def drag(a, b, mods=None):
        d = {"op": "drag", "from": mm(*a), "to": mm(*b)}
        if mods:
            d["mods"] = mods
        return d

    def hover(p, ms=300):
        return {"op": "hover", "at": mm(*p), "ms": ms}

    def shot(n, region="canvas", cursor=False):
        d = {"op": "shot", "name": n, "region": region}
        if cursor:
            d["cursor"] = True
        return d

    undo, redo = key("Z", "ctrl"), key("Y", "ctrl")
    o = [{"op": "start"}, st("s0")]
    # ---------------- build: ellipse tool (button), plain / Shift / Alt drags
    o += [click(W("tool:ellipse")), hover(EMPTY_HOVER, 250), st("l_hover"),
          drag(A_FROM, A_TO), st("e1"),
          drag(B_FROM, B_TO, "shift"), st("e2"),
          drag(C_FROM, C_TO, "alt"), {"op": "wait", "ms": 150}, st("e3"),
          shot("01_ellipses")]
    # ---------------- filled triangle: Esc, D (white fill + black stroke), pen
    o += [key("ESC"), st("esc0"), key("D"), st("d0"), key("P"),
          click(T_PTS[0]), click(T_PTS[1]), click(T_PTS[2]), click(T_PTS[0]), st("tri"),
          key("V"), st("v0"), shot("02_triangle_selected")]
    # ---------------- click selection
    o += [key("ESC"), st("n0"),
          click(T_IN), st("c1"),
          click(A_CEN0), st("c2"),
          click(A_RIGHT0), st("c3"), shot("03_outline_selected")]
    # ---------------- hover cursors on A's box
    o += [hover(A_CEN0), st("h_in"),
          hover(A_BR0), st("h_br"), shot("04_corner_handle_cursor", cursor=True),
          hover(A_RIGHT0), st("h_r"),
          hover(A_TOPMID0), st("h_t"),
          hover(EMPTY_HOVER), st("h_out")]
    # ---------------- move, Shift-constrained moves (Shift pressed after the button so the press is not a toggle)
    o += [drag(A_CEN0, MOVE1_TO), st("mv1"), undo, st("mv1_u"), redo, st("mv1_r"),
          {"op": "press", "at": mm(*MOVE1_TO)}, {"op": "keydown", "key": "SHIFT"}, {"op": "glide", "to": mm(*MOVE2_TO)},
          {"op": "release"}, {"op": "keyup", "key": "SHIFT"}, st("mv2"),
          {"op": "press", "at": mm(*MOVE3_FROM)}, {"op": "keydown", "key": "SHIFT"}, {"op": "glide", "to": mm(*MOVE3_TO)},
          {"op": "release"}, {"op": "keyup", "key": "SHIFT"}, st("mv3"),
          undo, st("mv3_u")]
    # ---------------- scale handles (each undone so all start from base A)
    o += [{"op": "press", "at": mm(*SC1_FROM)}, {"op": "glide", "to": mm(*SC1_TO)}, shot("05_scale_live"),
          {"op": "release"}, st("sc1"), undo, st("sc1_u"),
          drag(SC2_FROM, SC2_TO), st("sc2"), shot("06_edge_scaled"), undo, st("sc2_u"),
          drag(SC3_FROM, SC3_TO, "shift"), st("sc3"), undo, st("sc3_u"),
          drag(SC4_FROM, SC4_TO, "alt"), {"op": "wait", "ms": 150}, st("sc4"), shot("07_alt_scaled"), undo, st("sc4_u")]
    # ---------------- rotate C by dragging just outside its top-right corner
    o += [click(C_TOP), st("r0"),
          hover(ROT_START, 400), st("r_hover"), shot("08_rotate_cursor", cursor=True),
          drag(ROT_START, ROT1_TO), st("r1"), shot("09_rotated_free"), undo, st("r1_u"),
          drag(ROT_START, ROT2_TO, "shift"), st("r2"), shot("10_rotated_45"), undo, st("r2_u")]
    # ---------------- Shift+click toggles, Esc, marquee, Shift+marquee, Ctrl+A
    o += [click(B_TOP), st("k0"),
          click(A_TOP, "shift"), st("k1"),
          click(B_BOT, "shift"), st("k2"),
          click(T_IN, "shift"), st("k3"), shot("11_shift_multi"),
          key("ESC"), st("k4"),
          {"op": "press", "at": mm(*M1_FROM)}, {"op": "glide", "to": mm(*M1_TO)}, shot("12_marquee_live"),
          {"op": "release"}, st("m1"),
          drag(M2_FROM, M2_TO, "shift"), st("m2"),
          key("ESC"), st("m3"),
          key("A", "ctrl"), st("all"), shot("13_select_all")]
    # ---------------- arrow nudge of the whole selection
    o += [key("RIGHT"), st("n1"), key("DOWN", "shift"), st("n2"),
          key("LEFT"), key("UP", "shift"), st("n3"), undo, st("n3_u"), redo, st("n3_r")]
    # ---------------- clipboard on B
    o += [key("ESC"), click(B_TOP), st("cb0"),
          key("C", "ctrl"), st("cc"),
          key("V", "ctrl"), st("pv"),
          key("V", "ctrl+shift"), st("pvi"), shot("14_pasted"),
          key("X", "ctrl"), st("cx"),
          key("V", "ctrl+shift"), st("pvx"),
          key("DELETE"), st("del"), undo, st("del_u"), redo, st("del_r")]
    # ---------------- arrange B (layer order [A, B, C, T, copy])
    o += [click(B_TOP), st("ar0"),
          key("RBRACKET", "ctrl"), st("ar1"),
          key("RBRACKET", "ctrl+shift"), st("ar2"),
          key("LBRACKET", "ctrl"), st("ar3"),
          key("LBRACKET", "ctrl+shift"), st("ar4"),
          undo, st("ar4_u")]
    # ---------------- Object menu flips on T with the mouse
    o += [click(T_IN), st("f0"),
          click(W("menu:object"), after=500), st("f_menu"), shot("15_object_menu", "window"),
          click(W("popup:水平翻转"), after=400), st("f1"), shot("16_flip_h"),
          click(W("menu:object"), after=500), click(W("popup:垂直翻转"), after=400), st("f2"), shot("17_flip_v"),
          undo, st("f2_u"), redo, st("f2_r")]
    # ---------------- exact X / Y / W / H in the properties panel
    for i, (wname, text) in enumerate(GEO):
        o += [click(W(wname, 0.3)), key("END"), key("BACKSPACE", repeat=8), {"op": "type", "text": text},
              key("ENTER"), st("g%d" % (i + 1))]
    o += [shot("18_geometry", "window"),
          click(T_IN2), st("g_focus"), undo, st("g4_u"), redo, st("g4_r"),
          shot("19_final", "window"),
          {"op": "kill"}]
    return o


# ---------------------------------------------------------------- helpers (all None-safe or raising inside T())
def R(v, k=4):
    try:
        if isinstance(v, (int, float)):
            return round(v, k)
        return [R(x, k) for x in v]
    except Exception:
        return v


def ids(st):
    return [s["id"] for s in shapes(st)]


def E(st, sid):
    s = shape(st, sid) if st else None
    return s["ellipse"] if s and s.get("type") == "ellipse" else None


def ebox(e):
    """[left, top, right, bottom] of an ellipse [cx, cy, rx, ry]."""
    return [e[0] - abs(e[2]), e[1] - abs(e[3]), e[0] + abs(e[2]), e[1] + abs(e[3])]


def nodes(st, sid, pi=0):
    s = shape(st, sid) if st else None
    if not s or s.get("type") != "path" or len(s.get("paths") or []) <= pi:
        return None
    return s["paths"][pi]["nodes"]


def corner_bounds(ns):
    xs, ys = [n[0] for n in ns], [n[1] for n in ns]
    return [min(xs), min(ys), max(xs), max(ys)]


def deep_close(a, b, eps):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= eps
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(deep_close(a[k], b[k], eps) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(deep_close(x, y, eps) for x, y in zip(a, b))
    return a == b


def map_shape(s, f):
    """Copy of shape s with every point mapped by f (translate / flip: radii and stroke unchanged)."""
    import copy
    s = copy.deepcopy(s)
    if s["type"] == "ellipse":
        s["ellipse"][0], s["ellipse"][1] = f(s["ellipse"][0], s["ellipse"][1])
    else:
        for p in s["paths"]:
            out = []
            for n in p["nodes"]:
                a, b, c = f(n[0], n[1]), f(n[2], n[3]), f(n[4], n[5])
                out.append([a[0], a[1], b[0], b[1], c[0], c[1]])
            p["nodes"] = out
    return s


def without_id(s):
    return {k: v for k, v in s.items() if k != "id"}


def ell_nodes(e):
    cx, cy, rx, ry = e
    kx, ky = rx * KAPPA, ry * KAPPA
    return [[cx + rx, cy, cx + rx, cy - ky, cx + rx, cy + ky], [cx, cy + ry, cx + kx, cy + ry, cx - kx, cy + ry],
            [cx - rx, cy, cx - rx, cy + ky, cx - rx, cy - ky], [cx, cy - ry, cx - kx, cy - ry, cx + kx, cy - ry]]


def rot_nodes(ns, c, deg):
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


def arranged(order, chosen, how):
    """Same rule as MainWindow.arrange for one layer."""
    s = list(order)
    if how == "top":
        return [i for i in s if i not in chosen] + [i for i in s if i in chosen]
    if how == "bottom":
        return [i for i in s if i in chosen] + [i for i in s if i not in chosen]
    if how == "up":
        for k in range(len(s) - 2, -1, -1):
            if s[k] in chosen and s[k + 1] not in chosen:
                s[k], s[k + 1] = s[k + 1], s[k]
        return s
    for k in range(1, len(s)):
        if s[k] in chosen and s[k - 1] not in chosen:
            s[k], s[k - 1] = s[k - 1], s[k]
    return s


def sw(s):
    return (s.get("stroke") or {}).get("width", 0.0)


# ---------------------------------------------------------------- checks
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

    def O(msg, names, fn):
        sts = [S(n) for n in names]
        if any(x is None for x in sts):
            ck(False, "OBSERVE: " + msg, "missing state %s" % [n for n, x in zip(names, sts) if x is None])
            return
        try:
            ev = fn(*sts)
        except Exception as e:
            ev = "observe raised %r" % (e,)
        ck(True, "OBSERVE: " + msg, ev)

    def undo_step(msg, a, b, n=1):
        T(msg, [a, b], lambda x, y: (y["undo"] == x["undo"] + n and y["redo"] == 0, (x["undo"], y["undo"], y["redo"])))

    def no_step(msg, a, b):
        T(msg, [a, b], lambda x, y: (y["undo"] == x["undo"] and deep_close(x["doc"], y["doc"], 0),
                                     (x["undo"], y["undo"], len(shapes(x)), len(shapes(y)))))

    def undo_back(msg, before, after, u):
        T(msg, [before, after, u], lambda b, a, x: (
            deep_close(x["doc"]["layers"], b["doc"]["layers"], 0) and x["undo"] == a["undo"] - 1 and x["redo"] == 1,
            {"undo/redo": (a["undo"], x["undo"], x["redo"])}))

    def cursor(msg, name, want):
        T(msg, [name], lambda s: (s["cursor_shape"] == want, (s["cursor_shape"], s.get("tip"))))

    def sel(msg, name, want):
        T(msg, [name], lambda s: (s["sel"] == want, (s["sel"], s.get("edit_id"))))

    # ================= start and build
    T("start: blank 12 x 7 doc, select tool, default style (no fill, black 0.03 stroke)", ["s0"], lambda s: (
        s["tool"] == "select" and not shapes(s) and abs(s["doc"]["width"] - 12) < 1e-9 and abs(s["doc"]["height"] - 7) < 1e-9
        and s["style"]["fill"]["type"] == "none" and (s["style"]["stroke"] or {}).get("color") == "#000000"
        and abs((s["style"]["stroke"] or {}).get("width", 0) - 0.03) < 1e-9,
        (s["tool"], len(shapes(s)), s["doc"]["width"], s["doc"]["height"], s["style"])))
    T("ellipse tool button selects the ellipse tool; cross cursor over the canvas", ["l_hover"], lambda s: (
        s["tool"] == "ellipse" and s["cursor_shape"] == CUR_CROSS, (s["tool"], s["cursor_shape"])))
    T("ellipse drag: ellipse 1 inscribed in the dragged rectangle (centre (2,1.55), r 1 x 0.75)", ["e1"], lambda s: (
        E(s, A_ID) is not None and near(E(s, A_ID), (2.0, 1.55, 1.0, 0.75), TOL), R(E(s, A_ID))))
    T("new ellipse uses the default style (no fill, black 0.03 stroke) and is selected; one undo step", ["s0", "e1"],
      lambda a, b: (shape(b, A_ID)["fill"]["type"] == "none" and (shape(b, A_ID)["stroke"] or {}).get("color") == "#000000"
                    and abs(sw(shape(b, A_ID)) - 0.03) < 1e-12 and b["sel"] == [A_ID] and b["undo"] == a["undo"] + 1,
                    (shape(b, A_ID)["fill"], shape(b, A_ID)["stroke"], b["sel"], b["undo"])))
    T("Shift+ellipse drag makes a circle (rx == ry) of the larger side 1.4 mm", ["e2"], lambda s: (
        E(s, B_ID) is not None and abs(E(s, B_ID)[2] - E(s, B_ID)[3]) < 1e-9 and near(E(s, B_ID)[2:], (0.7, 0.7), TOL2),
        R(E(s, B_ID))))
    T("Shift circle keeps the press point as its top-left corner and grows toward the drag (centre ~(5.7,1.5))", ["e2"],
      lambda s: (near(ebox(E(s, B_ID))[:2], B_FROM, TOL) and near(E(s, B_ID)[:2], (5.7, 1.5), TOL2),
                 {"box": R(ebox(E(s, B_ID))), "e": R(E(s, B_ID))}))
    T("Alt+ellipse drag draws from the centre: centre at the press point (9.6,1.5)", ["e3"], lambda s: (
        E(s, C_ID) is not None and near(E(s, C_ID)[:2], C_FROM, TOL), R(E(s, C_ID))))
    T("Alt ellipse radii = drag offsets (1.2 x 0.6), so the far corner is the release point", ["e3"], lambda s: (
        near(E(s, C_ID)[2:], (1.2, 0.6), TOL2) and near(ebox(E(s, C_ID))[2:], C_TO, TOL), R(ebox(E(s, C_ID)))))
    T("each ellipse is one undo step, the newest is selected", ["e1", "e2", "e3"], lambda a, b, c: (
        b["undo"] == a["undo"] + 1 and c["undo"] == b["undo"] + 1 and b["sel"] == [B_ID] and c["sel"] == [C_ID],
        (a["undo"], b["undo"], c["undo"], b["sel"], c["sel"])))
    T("Alt in the ellipse tool did not pick a colour (no fill, style unchanged)", ["e2", "e3"], lambda a, b: (
        shape(b, C_ID)["fill"]["type"] == "none" and b["style"] == a["style"], (shape(b, C_ID)["fill"], b["style"])))
    O("after the Alt+drag release (expected canvas focus, no popup, no modal)", ["e3"], lambda s: {
        "focus": s.get("focus"), "popup": s.get("popup"), "modal": s.get("modal"), "cursor": s.get("cursor_shape"),
        "active_window": s.get("active_window")})
    T("Esc (ellipse tool) deselects", ["esc0"], lambda s: (s["sel"] == [] and s["edit_id"] is None, (s["sel"], s["edit_id"])))
    T("D with nothing selected sets white fill + black stroke for new shapes, no document change", ["esc0", "d0"],
      lambda a, b: (b["style"]["fill"] == {"type": "solid", "color": "#ffffff"} and (b["style"]["stroke"] or {}).get("color") == "#000000"
                    and b["undo"] == a["undo"] and deep_close(a["doc"], b["doc"], 0), (b["style"], a["undo"], b["undo"])))

    def tri_ok(s):
        ns = nodes(s, T_ID)
        sh = shape(s, T_ID)
        ok = (ns is not None and len(ns) == 3 and sh["paths"][0]["closed"] and all(near(n[:2], p, TOL) for n, p in zip(ns, T_PTS))
              and all(n[2:4] == n[:2] and n[4:6] == n[:2] for n in ns) and sh["fill"] == {"type": "solid", "color": "#ffffff"})
        return ok, ([R(n[:2]) for n in ns or []], sh and sh["fill"])
    T("pen: closed white-filled triangle 4 with corner anchors where clicked", ["tri"], tri_ok)
    T("triangle is one undo step and selected after closing", ["d0", "tri"], lambda a, b: (
        b["undo"] == a["undo"] + 1 and b["sel"] == [T_ID] and b["pen_id"] is None, (a["undo"], b["undo"], b["sel"], b["pen_id"])))
    T("V selects the select tool; box (1,4.2) 2 x 2 around the triangle", ["v0"], lambda s: (
        s["tool"] == "select" and str(s.get("tip", "")).startswith("移动/缩放/旋转") and s["box"] is not None
        and near(s["box"], (1.0, 4.2, 2.0, 2.0), TOL2), (s["tool"], R(s["box"]), s.get("tip", "")[:12])))

    # ================= click selection
    T("Esc in the select tool clears the selection", ["n0"], lambda s: (s["sel"] == [] and s["box"] is None, (s["sel"], s["box"])))
    T("click inside the FILLED triangle selects it", ["c1"], lambda s: (s["sel"] == [T_ID] and s["page"] == 0 and s["p_title"] == "路径 4",
                                                                       (s["sel"], s["page"], s["p_title"])))
    T("selected triangle: box shown in the properties X/Y/W/H (3 decimals)", ["c1"], lambda s: (
        s["box"] is not None and all(abs(g - b) <= 6e-4 for g, b in zip(s["props"]["geo"], s["box"])),
        {"geo": s["props"]["geo"], "box": R(s["box"])}))
    T("canvas has keyboard focus after clicking it", ["c1"], lambda s: (s.get("focus") == "view", s.get("focus")))
    no_step("selecting by click changes nothing in the document", "n0", "c1")
    T("click INSIDE the unfilled ellipse 1 does not select it (and clears the old selection)", ["c2"], lambda s: (
        s["sel"] == [] and s["box"] is None, (s["sel"], s["box"])))
    no_step("click inside the unfilled shape moves nothing (no undo step)", "c1", "c2")
    T("click ON the outline of the unfilled ellipse 1 selects it", ["c3"], lambda s: (
        s["sel"] == [A_ID] and s["p_title"] == "椭圆 1", (s["sel"], s["p_title"])))
    T("selection box of ellipse 1 = its bounds (1,0.8) 2 x 1.5", ["c3"], lambda s: (
        s["box"] is not None and near(s["box"], (1.0, 0.8, 2.0, 1.5), TOL2), R(s["box"])))
    no_step("selecting the outline changes nothing in the document", "c2", "c3")

    # ================= hover cursors
    cursor("hover inside the box: move cursor (SizeAll)", "h_in", CUR_ALL)
    cursor("hover on the bottom-right corner handle: diagonal resize cursor (SizeFDiag)", "h_br", CUR_FDIAG)
    cursor("hover on the right edge handle: horizontal resize cursor", "h_r", CUR_HOR)
    cursor("hover on the top edge handle: vertical resize cursor", "h_t", CUR_VER)
    cursor("hover on empty canvas outside the box: arrow", "h_out", CUR_ARROW)

    # ================= move
    def moved(a, b, sid, want, exact_axis=None):
        e0, e1 = E(a, sid), E(b, sid)
        d = (e1[0] - e0[0], e1[1] - e0[1])
        ok = near(d, want, TOL) and abs(e1[2] - e0[2]) < 1e-12 and abs(e1[3] - e0[3]) < 1e-12 \
            and abs(sw(shape(b, sid)) - sw(shape(a, sid))) < 1e-12
        if exact_axis is not None:
            ok = ok and abs(d[exact_axis]) < 1e-12
        others = all(deep_close(shape(a, i), shape(b, i), 0) for i in ids(a) if i != sid)
        return ok and others, {"delta": R(d, 5), "e": R(e1), "others_unchanged": others}
    T("drag inside the box moves ellipse 1 by the drag (~+0.5,+0.3), size and stroke unchanged", ["c3", "mv1"],
      lambda a, b: moved(a, b, A_ID, (0.5, 0.3)))
    T("move keeps ellipse 1 selected", ["mv1"], lambda s: (s["sel"] == [A_ID], s["sel"]))
    undo_step("move is one undo step", "c3", "mv1")
    undo_back("Ctrl+Z puts ellipse 1 back exactly", "c3", "mv1", "mv1_u")
    T("Ctrl+Y re-applies the move", ["mv1", "mv1_r"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["undo"] == a["undo"] and b["redo"] == 0, (b["undo"], b["redo"])))
    T("Shift pressed during the drag: horizontal only (dy exactly 0, dx ~0.6)", ["mv1_r", "mv2"],
      lambda a, b: moved(a, b, A_ID, (0.6, 0.0), exact_axis=1))
    undo_step("Shift move is one undo step", "mv1_r", "mv2")
    T("Shift move with mostly vertical drag: vertical only (dx exactly 0, dy ~0.5)", ["mv2", "mv3"],
      lambda a, b: moved(a, b, A_ID, (0.0, 0.5), exact_axis=0))
    undo_step("vertical Shift move is one undo step", "mv2", "mv3")
    undo_back("Ctrl+Z undoes only the vertical move (base A at centre ~(3.1,1.85))", "mv2", "mv3", "mv3_u")
    T("base A where planned (centre ~(3.1,1.85))", ["mv3_u"], lambda s: (near(E(s, A_ID)[:2], (3.1, 1.85), TOL2), R(E(s, A_ID))))

    # ================= scale
    def scale_info(a, b):
        e0, e1 = E(a, A_ID), E(b, A_ID)
        b0, b1 = ebox(e0), ebox(e1)
        sx, sy = e1[2] / e0[2], e1[3] / e0[3]
        st_ok = abs(sw(shape(b, A_ID)) - sw(shape(a, A_ID))) < 1e-9          # v2.2: stroke width kept by default
        return e0, e1, b0, b1, sx, sy, st_ok

    def sc1c(a, b):
        e0, e1, b0, b1, sx, sy, st_ok = scale_info(a, b)
        ok = abs(b1[0] - b0[0]) < 1e-6 and abs(b1[1] - b0[1]) < 1e-6 and near(b1[2:], SC1_TO, TOL) and abs(sx - sy) > 0.05
        return ok and st_ok, {"box": R(b1), "sx,sy": R([sx, sy]), "stroke_ok": st_ok}
    T("corner handle drag: opposite corner fixed, dragged corner follows the pointer, non-proportional",
      ["mv3_u", "sc1"], sc1c)
    T("scaled ellipse stays an ellipse (stroke width kept)", ["sc1"], lambda s: (
        shape(s, A_ID)["type"] == "ellipse" and s["sel"] == [A_ID], (shape(s, A_ID)["type"], s["sel"])))
    undo_step("corner scale is one undo step", "mv3_u", "sc1")
    undo_back("Ctrl+Z restores base A after the corner scale", "mv3_u", "sc1", "sc1_u")

    def sc2c(a, b):
        e0, e1, b0, b1, sx, sy, st_ok = scale_info(a, b)
        ok = (abs(b1[2] - b0[2]) < 1e-6 and abs(e1[3] - e0[3]) < 1e-12 and abs(e1[1] - e0[1]) < 1e-9
              and abs(SC2_TO[0] - b1[0]) <= TOL and abs(sx - 1.25) < 0.04)
        return ok and st_ok, {"box": R(b1), "sx,sy": R([sx, sy]), "stroke_ok": st_ok}
    T("left edge handle: only the width changes (right edge fixed, height and y unchanged although the drag went down)",
      ["sc1_u", "sc2"], sc2c)
    undo_step("edge scale is one undo step", "sc1_u", "sc2")
    undo_back("Ctrl+Z restores base A after the edge scale", "sc1_u", "sc2", "sc2_u")

    def sc3c(a, b):
        e0, e1, b0, b1, sx, sy, st_ok = scale_info(a, b)
        ok = (abs(b1[2] - b0[2]) < 1e-6 and abs(b1[3] - b0[3]) < 1e-6 and abs(sx - sy) < 1e-9 and abs(sx - 1.2) < 0.02
              and abs(b1[0] - SC3_TO[0]) <= TOL)
        return ok and st_ok, {"box": R(b1), "sx,sy": R([sx, sy], 6), "stroke_ok": st_ok}
    T("Shift + corner handle: proportional (sx == sy ~1.2 from the larger axis), bottom-right corner fixed",
      ["sc2_u", "sc3"], sc3c)
    undo_step("Shift scale is one undo step", "sc2_u", "sc3")
    undo_back("Ctrl+Z restores base A after the Shift scale", "sc2_u", "sc3", "sc3_u")

    def sc4c(a, b):
        e0, e1, b0, b1, sx, sy, st_ok = scale_info(a, b)
        ok = (abs(e1[0] - e0[0]) < 1e-6 and abs(e1[1] - e0[1]) < 1e-6 and near(b1[2:], SC4_TO, TOL) and abs(sx - sy) > 0.01)
        return ok and st_ok, {"centre": R(e1[:2]), "box": R(b1), "sx,sy": R([sx, sy]), "stroke_ok": st_ok}
    T("Alt + corner handle: scales about the centre (centre fixed, both sides grow)", ["sc3_u", "sc4"], sc4c)
    T("Alt on the handle did not pick a colour (fill/style unchanged)", ["sc3_u", "sc4"], lambda a, b: (
        shape(b, A_ID)["fill"] == shape(a, A_ID)["fill"] and b["style"] == a["style"] and b.get("pick_preview") is None,
        (shape(b, A_ID)["fill"], b.get("pick_preview"))))
    undo_step("Alt scale is one undo step", "sc3_u", "sc4")
    O("after the Alt+drag release on a handle (expected canvas focus, no popup)", ["sc4"], lambda s: {
        "focus": s.get("focus"), "popup": s.get("popup"), "cursor": s.get("cursor_shape"), "active_window": s.get("active_window")})
    undo_back("Ctrl+Z restores base A after the Alt scale", "sc3_u", "sc4", "sc4_u")

    # ================= rotate
    sel("click on ellipse 3's outline selects it", "r0", [C_ID])
    cursor("hover just outside the top-right corner: rotate cursor (bitmap)", "r_hover", CUR_BITMAP)

    def rotc(a, b, want=None):
        e0 = E(a, C_ID)
        ns = nodes(b, C_ID)
        c = (e0[0], e0[1])
        th = math.degrees(math.atan2(ns[0][1] - c[1], ns[0][0] - c[0]))
        exp = rot_nodes(ell_nodes(e0), c, th)
        ok = shape(b, C_ID)["paths"][0]["closed"] and len(ns) == 4 and deep_close(ns, exp, 1e-6) \
            and abs(sw(shape(b, C_ID)) - sw(shape(a, C_ID))) < 1e-9
        if want is None:
            ok = ok and abs(th - 30) < 2.0
        else:
            ok = ok and abs(th - want) < 1e-6
        return ok, {"angle": round(th, 6), "n0": R(ns[0]), "type": shape(b, C_ID)["type"]}
    T("drag from outside the corner rotates about the box centre (~+30 deg); the ellipse becomes a 4-node path",
      ["r0", "r1"], rotc)
    T("rotation keeps ellipse 3 selected", ["r1"], lambda s: (s["sel"] == [C_ID], s["sel"]))
    undo_step("rotation is one undo step", "r0", "r1")
    T("Ctrl+Z after the rotation restores the ellipse", ["r0", "r1_u"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["redo"] == 1, (shape(b, C_ID)["type"], b["redo"])))
    T("Shift rotation snaps to a multiple of 15 deg (~41 deg drag -> exactly 45)", ["r1_u", "r2"], lambda a, b: rotc(a, b, 45.0))
    undo_step("Shift rotation is one undo step", "r1_u", "r2")
    undo_back("Ctrl+Z restores the ellipse after the Shift rotation", "r1_u", "r2", "r2_u")

    # ================= Shift+click, Esc, marquee, Ctrl+A
    sel("click on circle 2's outline selects it", "k0", [B_ID])
    sel("Shift+click ellipse 1 adds it", "k1", [B_ID, A_ID])

    def union_ok(s):
        b1, b2 = ebox(E(s, A_ID)), ebox(E(s, B_ID))
        u = [min(b1[0], b2[0]), min(b1[1], b2[1]), max(b1[2], b2[2]), max(b1[3], b2[3])]
        want = [u[0], u[1], u[2] - u[0], u[3] - u[1]]
        return deep_close(s["box"], want, 1e-9), {"box": R(s["box"]), "union": R(want)}
    T("two selected shapes share one box (union of both bounds)", ["k1"], union_ok)
    T("properties panel shows the multi-selection", ["k1"], lambda s: (
        s["p_title"] == "选中 2 个形状" and s["props"]["name_enabled"] is False, (s["p_title"], s["props"]["name_enabled"])))
    sel("Shift+click a selected shape (circle 2) removes it", "k2", [A_ID])
    sel("Shift+click the filled triangle adds it", "k3", [A_ID, T_ID])
    T("selection changes (click / Shift+click) add no undo step", ["r2_u", "k3"], lambda a, b: (
        b["undo"] == a["undo"] and deep_close(a["doc"], b["doc"], 0), (a["undo"], b["undo"])))
    T("Esc deselects everything; properties show the new-shape defaults", ["k4"], lambda s: (
        s["sel"] == [] and s["edit_id"] is None and s["box"] is None and s["p_title"].startswith("新形状的默认外观"),
        (s["sel"], s["box"], s["p_title"])))
    sel("marquee on empty space selects every shape it touches (ellipse 1 and circle 2)", "m1", [A_ID, B_ID])
    sel("Shift+marquee adds the triangle it touches", "m2", [A_ID, B_ID, T_ID])
    no_step("marquees change nothing in the document", "k4", "m2")
    sel("Esc clears the marquee selection", "m3", [])
    sel("Ctrl+A selects all four shapes", "all", [A_ID, B_ID, C_ID, T_ID])
    no_step("Ctrl+A changes nothing in the document", "m3", "all")

    # ================= nudge
    def nudged(a, b, dx, dy, eps=EPS):
        ok = len(shapes(a)) == len(shapes(b))
        bad = []
        for s in shapes(a):
            want = map_shape(s, lambda x, y: (x + dx, y + dy))
            if not deep_close(shape(b, s["id"]), want, eps):
                bad.append(s["id"])
        return ok and not bad, {"moved_wrong": bad, "A": R(E(b, A_ID) or [], 5)}
    T("Right arrow nudges the whole selection +0.01 mm in x", ["all", "n1"], lambda a, b: nudged(a, b, 0.01, 0))
    undo_step("one arrow press = one undo step", "all", "n1")
    T("Shift+Down nudges the whole selection +0.1 mm in y", ["n1", "n2"], lambda a, b: nudged(a, b, 0, 0.1))
    undo_step("Shift+arrow = one undo step", "n1", "n2")
    T("Left then Shift+Up bring every shape back", ["all", "n3"], lambda a, b: nudged(a, b, 0, 0))
    undo_step("two more presses = two undo steps", "n2", "n3", 2)
    T("Ctrl+Z undoes only the last nudge (Shift+Up)", ["n3", "n3_u"], lambda a, b: (
        nudged(a, b, 0, 0.1)[0] and b["undo"] == a["undo"] - 1 and b["redo"] == 1, (b["undo"], b["redo"])))
    T("Ctrl+Y re-applies it", ["n3", "n3_r"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["undo"] == a["undo"] and b["redo"] == 0, (b["undo"], b["redo"])))
    T("nudging keeps the selection and canvas focus", ["n3_r"], lambda s: (
        s["sel"] == [A_ID, B_ID, C_ID, T_ID] and s.get("focus") == "view", (s["sel"], s.get("focus"))))

    # ================= clipboard
    sel("Esc + click selects circle 2 alone", "cb0", [B_ID])
    no_step("Ctrl+C changes nothing in the document", "cb0", "cc")

    def new_ids(a, b):
        return [i for i in ids(b) if i not in ids(a)]

    def pv_ok(a, b):
        n = new_ids(a, b)
        src = shape(a, B_ID)
        if len(n) != 1:
            return False, {"new": n}
        s = shape(b, n[0])
        want = map_shape(src, lambda x, y: (x + 0.2, y + 0.2))
        ok = deep_close(without_id(s), without_id(want), EPS) and ids(b) == ids(a) + n and b["sel"] == n
        return ok, {"new": n, "ellipse": R(s.get("ellipse", [])), "src": R(src["ellipse"]), "sel": b["sel"], "name": s["name"]}
    T("Ctrl+V pastes a copy offset by +0.2 mm (x and y), on top, selected", ["cc", "pv"], pv_ok)
    undo_step("paste is one undo step", "cc", "pv")

    def pvi_ok(a, b):
        n = new_ids(a, b)
        if len(n) != 1:
            return False, {"new": n}
        s = shape(b, n[0])
        ok = without_id(s) == without_id(shape(a, B_ID)) and ids(b) == ids(a) + n and b["sel"] == n
        return ok, {"new": n, "ellipse": R(s.get("ellipse", [])), "sel": b["sel"]}
    T("Ctrl+Shift+V pastes in place (identical to circle 2), selected", ["pv", "pvi"], pvi_ok)
    undo_step("paste in place is one undo step", "pv", "pvi")
    T("Ctrl+X removes the selected copy and clears the selection", ["pv", "pvi", "cx"], lambda a, p, b: (
        ids(b) == ids(a) and b["sel"] == [] and deep_close(a["doc"]["layers"], b["doc"]["layers"], 0), (ids(b), b["sel"])))
    undo_step("cut is one undo step", "pvi", "cx")
    T("Ctrl+Shift+V after Ctrl+X pastes the cut shape (identical to circle 2) in place", ["cx", "pvx"], lambda a, b: (
        len(new_ids(a, b)) == 1 and without_id(shape(b, new_ids(a, b)[0])) == without_id(shape(a, B_ID)) and b["sel"] == new_ids(a, b),
        (new_ids(a, b), b["sel"])))
    T("Delete removes the selected shape", ["cx", "del"], lambda a, b: (
        ids(b) == ids(a) and b["sel"] == [] and deep_close(a["doc"]["layers"], b["doc"]["layers"], 0), (ids(b), b["sel"])))
    undo_step("Delete is one undo step", "pvx", "del")
    T("Ctrl+Z brings the deleted shape back", ["pvx", "del_u"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["redo"] == 1, (ids(b), b["redo"])))
    T("Ctrl+Y deletes it again", ["del", "del_r"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["redo"] == 0, (ids(b), b["redo"])))

    # ================= arrange
    T("before arranging: layer order is [1, 2, 3, 4, copy] and circle 2 is selected", ["ar0"], lambda s: (
        ids(s)[:4] == [A_ID, B_ID, C_ID, T_ID] and len(ids(s)) == 5 and s["sel"] == [B_ID], (ids(s), s["sel"])))
    for name, prev, how, label in (("ar1", "ar0", "up", "Ctrl+] brings circle 2 forward one step"),
                                   ("ar2", "ar1", "top", "Ctrl+Shift+] brings circle 2 to the front"),
                                   ("ar3", "ar2", "down", "Ctrl+[ sends circle 2 backward one step"),
                                   ("ar4", "ar3", "bottom", "Ctrl+Shift+[ sends circle 2 to the back")):
        T(label, [prev, name], lambda a, b, how=how: (
            ids(b) == arranged(ids(a), {B_ID}, how) and b["sel"] == [B_ID],
            {"before": ids(a), "after": ids(b), "want": arranged(ids(a), {B_ID}, how), "sel": b["sel"]}))
        undo_step(label.split(" ")[0] + " is one undo step", prev, name)
    T("arranging changes only the order (shapes themselves untouched)", ["ar0", "ar4"], lambda a, b: (
        all(deep_close(shape(a, i), shape(b, i), 0) for i in ids(a)) and sorted(ids(a)) == sorted(ids(b)), ids(b)))
    T("layers panel lists the shapes top-most first", ["ar4"], lambda s: (
        [t["key"][1] for t in s["tree"] if t["key"][0] == "shape"] == list(reversed(ids(s))),
        [t["key"] for t in s["tree"]]))
    T("Ctrl+Z undoes Send to Back", ["ar3", "ar4_u"], lambda a, b: (ids(b) == ids(a) and b["redo"] == 1, (ids(b), b["redo"])))

    # ================= Object menu flips
    sel("click inside the triangle selects it", "f0", [T_ID])
    T("Object menu opens with flips and arrange items", ["f_menu"], lambda s: (
        s.get("popup") is not None and all(t in (s["popup"].get("items") or []) for t in
                                           ("水平翻转", "垂直翻转", "置于顶层", "前移一层", "后移一层", "置于底层")),
        s.get("popup")))

    def flipped(a, b, horizontal):
        bx = a["box"]
        cx, cy = bx[0] + bx[2] / 2, bx[1] + bx[3] / 2
        f = (lambda x, y: (2 * cx - x, y)) if horizontal else (lambda x, y: (x, 2 * cy - y))
        want = map_shape(shape(a, T_ID), f)
        ok = deep_close(shape(b, T_ID), want, EPS) and deep_close(b["box"], a["box"], EPS) and b.get("popup") is None
        others = all(deep_close(shape(a, i), shape(b, i), 0) for i in ids(a) if i != T_ID)
        return ok and others, {"nodes": [R(n[:2]) for n in nodes(b, T_ID) or []], "box": R(b["box"]), "popup": b.get("popup")}
    T("Object > 水平翻转 mirrors the triangle left-right inside its own box", ["f0", "f1"], lambda a, b: flipped(a, b, True))
    undo_step("horizontal flip is one undo step", "f0", "f1")
    O("focus after choosing a menu item (expected canvas 'view')", ["f1"], lambda s: {"focus": s.get("focus"), "popup": s.get("popup")})
    T("Object > 垂直翻转 mirrors it top-bottom", ["f1", "f2"], lambda a, b: flipped(a, b, False))
    undo_step("vertical flip is one undo step", "f1", "f2")
    undo_back("Ctrl+Z undoes the vertical flip", "f1", "f2", "f2_u")
    T("Ctrl+Y re-applies it", ["f2", "f2_r"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["redo"] == 0, (b["undo"], b["redo"])))

    # ================= geometry boxes
    def geo_step(a, b, idx, val):
        b0, b1 = a["box"], b["box"]
        want = [round(v, 3) for v in b0]
        want[idx] = val
        ok = deep_close(b1, want, 1e-6) and b["sel"] == [T_ID] and abs(b["props"]["geo"][idx] - val) < 1e-9
        return ok, {"before": R(b0, 6), "after": R(b1, 6), "want": want, "geo": b["props"]["geo"]}
    prev = "f2_r"
    for i, (wname, text) in enumerate(GEO):
        name = "g%d" % (i + 1)
        label = ("X", "Y", "W", "H")[i]
        T("typing %s = %s + Enter sets it exactly (other values stay as shown, rounded to 3 decimals)" % (label, text),
          [prev, name], lambda a, b, i=i, v=float(text): geo_step(a, b, i, v))
        undo_step("%s entry is one undo step" % label, prev, name)
        prev = name
    T("after X/Y/W/H the triangle's box is exactly (1.5, 4.5) 2.5 x 1.5", ["g4"], lambda s: (
        deep_close(s["box"], [1.5, 4.5, 2.5, 1.5], 1e-6), R(s["box"], 6)))

    def rel_ok(a, b):
        ba, bb = a["box"], b["box"]
        ra = [((n[0] - ba[0]) / ba[2], (n[1] - ba[1]) / ba[3]) for n in nodes(a, T_ID)]
        rb = [((n[0] - bb[0]) / bb[2], (n[1] - bb[1]) / bb[3]) for n in nodes(b, T_ID)]
        k = math.sqrt((bb[2] / ba[2]) * (bb[3] / ba[3]))
        st_ok = abs(sw(shape(b, T_ID)) - sw(shape(a, T_ID))) < 1e-6
        return deep_close(ra, rb, 1e-6) and st_ok, {"rel": R(rb), "nodes": [R(n[:2]) for n in nodes(b, T_ID)],
                                                    "stroke": R(sw(shape(b, T_ID)), 6)}
    T("geometry entry scales the triangle (same relative anchor layout, stroke width kept)", ["f2_r", "g4"], rel_ok)
    T("geometry entry changes only the triangle", ["f2_r", "g4"], lambda a, b: (
        all(deep_close(shape(a, i), shape(b, i), 0) for i in ids(a) if i != T_ID), ids(b)))
    T("clicking the selected triangle gives the canvas focus back without changing anything", ["g4", "g_focus"], lambda a, b: (
        b["sel"] == [T_ID] and b.get("focus") == "view" and b["undo"] == a["undo"] and deep_close(a["doc"], b["doc"], 0),
        (b["sel"], b.get("focus"), a["undo"], b["undo"])))
    T("Ctrl+Z undoes only the H entry", ["g3", "g4_u"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and deep_close(a["box"], b["box"], 1e-9) and b["redo"] == 1,
        (R(b["box"], 6), b["redo"])))
    T("Ctrl+Y re-applies it", ["g4", "g4_r"], lambda a, b: (
        deep_close(a["doc"]["layers"], b["doc"]["layers"], 0) and b["redo"] == 0, (R(b["box"], 6), b["redo"])))
