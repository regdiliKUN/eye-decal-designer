"""Pen tool (real input).

Covers: click = corner; press-drag = smooth symmetric handles; Shift pressed mid-drag = out-handle on a 45 degree
line (and Shift-click snaps the anchor); close by clicking the start point (sharp) and by press-dragging on it
(smooth start point); Enter / Esc end an open path; Backspace and Ctrl+Z while drawing drop only the last point;
Ctrl held = temporary direct selection (move an anchor of the path being drawn), release Ctrl and keep drawing;
with a finished path selected: click a segment adds an anchor, click an anchor deletes it, click the last or the
first open endpoint continues the path; one click then Esc leaves nothing and no undo step; a whole path is one
undo step (also when Ctrl-editing mid-path); default look (no fill, black 0.03 mm stroke); pen cursor is a bitmap;
rubber-band preview (screenshot + pixel check); Alt pressed MID-drag moves only the out-handle, and after the Alt
release the menu bar has not taken the keyboard focus and the next tool shortcut (V) still works.
Follow-ups (added after run 1): while drawing, the layer tree / properties panel / status tip follow the path being
drawn; Alt held (eyedropper preview) and released without a click keeps the canvas focus; a lone Alt tap while
drawing, then Enter, still finishes the path; typing W in the properties panel while drawing resizes that path in place.

Layout on the 12 x 7 mm artboard (shapes kept >= 0.6 mm apart; pen hit tolerance is ~8 logical px ~ 0.16 mm):
  row 1 (y 0.8-2.6): P1 closed (x 1-3.5) | P2 closed, smooth start (x 4.4-7) | P3 open, edited (x 8.2-11.4)
  row 2 (y 3.5-4.5): PA Alt mid-drag (x 0.8-2.8) | P4 Esc (x 4.6-7.2) | P5 Backspace / Ctrl+Z (x 8.4-11.3)
  row 3 (y 5.0-6.4): P6 Ctrl temp-direct (x 0.8-3.4) | P7 rubber band (x 4.8-7.0) | one click + Esc at (9.6, 6)
"""
import math
import os

from edtest import mm, W, shapes, shape, near

TAG = "pen"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

TOL = 0.05    # mm, a pointer position (rounded to 1 logical px ~ 0.02 mm)
TOLH = 0.07   # mm, a value derived from two pointer positions (e.g. a mirrored handle)

# ---- P1: corner click, smooth drag, Shift mid-drag, Shift-click, close by clicking the start point
P1_N0 = (1.0, 1.0)
P1_N1, P1_N1_OUT = (2.4, 0.8), (3.0, 0.8)
P1_N2, P1_N2_G1, P1_N2_G2 = (3.4, 2.0), (3.9, 2.3), (3.9, 2.6)   # G2 is ~50 deg from N2 -> snaps to 45 deg
P1_N3_CLICK = (1.5, 2.25)        # Shift-click: ~172.5 deg from N2 -> snaps to 180 deg -> anchor (1.5, 2.0)
P1_N3 = (1.5, 2.0)
P1_SEG_MID = (1.25, 1.5)         # middle of the straight closing segment N3 -> N0 (Ctrl+click target)
# ---- P2: closed by press-dragging on the start point
P2_N0, P2_N1, P2_N2, P2_CLOSE_TO = (4.8, 1.0), (7.0, 1.0), (6.0, 2.6), (4.4, 1.5)
# ---- P3: open path (Enter); add an anchor on a segment; continue from the last and from the first endpoint
P3_N0, P3_N1, P3_N2 = (8.4, 2.4), (9.6, 0.9), (11.0, 2.4)
P3_MID = (9.0, 1.65)             # middle of the straight segment N0 -> N1
P3_N3, P3_N4 = (11.4, 1.0), (8.2, 1.0)
# ---- PA: Alt pressed in the middle of the drag
PA_N0, PA_N1, PA_G1, PA_G2 = (0.8, 4.4), (2.2, 3.6), (2.8, 3.6), (2.6, 4.4)
# ---- P4: open path ended with Esc
P4_N0, P4_N1, P4_N1_OUT, P4_N2 = (4.6, 4.4), (5.6, 3.5), (6.2, 3.5), (7.2, 4.4)
# ---- P5: Backspace / Ctrl+Z while drawing
P5 = [(8.4, 3.5), (9.4, 4.5), (10.4, 3.5), (11.3, 4.5)]
P5_NEW = (10.6, 4.2)
# ---- P6: Ctrl held = temporary direct selection
P6_N0, P6_N1, P6_N0_TO, P6_N2 = (0.8, 5.2), (2.0, 6.4), (1.2, 5.0), (3.4, 5.4)
# ---- P7: rubber band (last segment vertical, band horizontal)
P7_N0, P7_N1, P7_HOVER = (4.8, 5.0), (4.8, 6.2), (7.0, 6.2)
ONE_CLICK = (9.6, 6.0)
EMPTY = (10.5, 5.6)
# ---- follow-ups (row 3 right, x 8.4-11.6, y 5.0-6.8), run after the lone-Alt observation
AH_FROM, AH_TO = (10.0, 5.8), (10.4, 6.1)          # Alt held (eyedropper preview), released without a click
PC_N0, PC_N1, PC_AWAY = (8.8, 5.2), (11.2, 5.6), (10.0, 6.3)   # lone Alt tap while drawing, then Enter
PE_N0, PE_N1 = (9.0, 6.6), (11.0, 6.1)              # type W in the properties panel while drawing
PE_W = 1.5


def ops():
    o = [{"op": "start"}, {"op": "state", "name": "s0"}]
    # pen via the tool button; cursor over the canvas
    o += [{"op": "click", "at": W("tool:pen")}, {"op": "state", "name": "pen_tool"},
          {"op": "hover", "at": mm(6.0, 3.0), "ms": 400}, {"op": "state", "name": "pen_cursor"},
          {"op": "shot", "name": "pen_cursor", "region": "canvas", "cursor": True}]
    # P1
    o += [{"op": "click", "at": mm(*P1_N0)}, {"op": "state", "name": "p1_n0"},
          {"op": "drag", "from": mm(*P1_N1), "to": mm(*P1_N1_OUT)}, {"op": "state", "name": "p1_n1"},
          {"op": "press", "at": mm(*P1_N2)}, {"op": "glide", "to": mm(*P1_N2_G1)},
          {"op": "keydown", "key": "SHIFT"}, {"op": "glide", "to": mm(*P1_N2_G2)},
          {"op": "release"}, {"op": "keyup", "key": "SHIFT"}, {"op": "state", "name": "p1_n2"},
          {"op": "click", "at": mm(*P1_N3_CLICK), "mods": "shift"}, {"op": "state", "name": "p1_n3"},
          {"op": "click", "at": mm(*P1_N0)}, {"op": "state", "name": "p1_closed"},
          {"op": "shot", "name": "p1_closed", "region": "canvas"},
          {"op": "key", "key": "Z", "mods": "ctrl"}, {"op": "state", "name": "p1_undo"},
          {"op": "key", "key": "Y", "mods": "ctrl"}, {"op": "state", "name": "p1_redo"}]
    # P2
    o += [{"op": "click", "at": mm(*P2_N0)}, {"op": "click", "at": mm(*P2_N1)}, {"op": "click", "at": mm(*P2_N2)},
          {"op": "state", "name": "p2_open"},
          {"op": "drag", "from": mm(*P2_N0), "to": mm(*P2_CLOSE_TO)}, {"op": "state", "name": "p2"}]
    # P3
    o += [{"op": "click", "at": mm(*P3_N0)}, {"op": "click", "at": mm(*P3_N1)}, {"op": "click", "at": mm(*P3_N2)},
          {"op": "state", "name": "p3_draw"},
          {"op": "key", "key": "ENTER"}, {"op": "state", "name": "p3_enter"},
          {"op": "click", "at": mm(*P3_MID)}, {"op": "state", "name": "p3_add"},
          {"op": "click", "at": mm(*P3_N2)}, {"op": "state", "name": "p3_resume_last"},
          {"op": "click", "at": mm(*P3_N3)}, {"op": "key", "key": "ENTER"}, {"op": "state", "name": "p3_cont_last"},
          {"op": "click", "at": mm(*P3_N0)}, {"op": "state", "name": "p3_resume_first"},
          {"op": "click", "at": mm(*P3_N4)}, {"op": "key", "key": "ENTER"}, {"op": "state", "name": "p3_cont_first"},
          {"op": "shot", "name": "p3", "region": "canvas"}]
    # PA: Alt pressed mid-drag; no mouse input between the Alt release and the V shortcut
    o += [{"op": "click", "at": mm(*PA_N0)},
          {"op": "press", "at": mm(*PA_N1)}, {"op": "glide", "to": mm(*PA_G1)},
          {"op": "keydown", "key": "ALT"}, {"op": "glide", "to": mm(*PA_G2)},
          {"op": "release"}, {"op": "keyup", "key": "ALT"},
          {"op": "state", "name": "alt_node"}, {"op": "shot", "name": "alt_node", "region": "canvas"},
          {"op": "key", "key": "V"}, {"op": "state", "name": "alt_v"},
          {"op": "key", "key": "P"}, {"op": "state", "name": "p_key"}]
    # P4: Esc ends an open path
    o += [{"op": "click", "at": mm(*P4_N0)}, {"op": "drag", "from": mm(*P4_N1), "to": mm(*P4_N1_OUT)},
          {"op": "click", "at": mm(*P4_N2)}, {"op": "state", "name": "p4_draw"},
          {"op": "key", "key": "ESC"}, {"op": "state", "name": "p4_esc"}]
    # P5: Backspace and Ctrl+Z while drawing
    o += [{"op": "click", "at": mm(*p)} for p in P5]
    o += [{"op": "state", "name": "bs0"},
          {"op": "key", "key": "BACKSPACE"}, {"op": "state", "name": "bs1"},
          {"op": "key", "key": "Z", "mods": "ctrl"}, {"op": "state", "name": "bs2"},
          {"op": "click", "at": mm(*P5_NEW)}, {"op": "key", "key": "ENTER"}, {"op": "state", "name": "bs3"}]
    # P6: Ctrl held = temporary direct selection, then keep drawing
    o += [{"op": "click", "at": mm(*P6_N0)}, {"op": "click", "at": mm(*P6_N1)}, {"op": "state", "name": "ctrl0"},
          {"op": "keydown", "key": "CTRL"}, {"op": "state", "name": "ctrl_down"},
          {"op": "drag", "from": mm(*P6_N0), "to": mm(*P6_N0_TO)}, {"op": "state", "name": "ctrl_drag"},
          {"op": "keyup", "key": "CTRL"}, {"op": "state", "name": "ctrl_up"},
          {"op": "click", "at": mm(*P6_N2)}, {"op": "key", "key": "ENTER"}, {"op": "state", "name": "ctrl_done"}]
    # P7: rubber band preview from the last anchor to the pointer
    o += [{"op": "click", "at": mm(*P7_N0)}, {"op": "click", "at": mm(*P7_N1)},
          {"op": "move", "at": mm(*P7_HOVER), "after": 400}, {"op": "state", "name": "band"},
          {"op": "shot", "name": "band", "region": "canvas"},
          {"op": "shot", "name": "band_cursor", "region": "canvas", "cursor": True},
          {"op": "key", "key": "ENTER", "after": 400}, {"op": "state", "name": "band_after"},
          {"op": "shot", "name": "band_after", "region": "canvas"}]
    # one click then Esc: nothing left, no undo step
    o += [{"op": "click", "at": mm(*ONE_CLICK)}, {"op": "state", "name": "one_click"},
          {"op": "key", "key": "ESC"}, {"op": "state", "name": "one_esc"}]
    # Ctrl+click selects P1 (temporary direct selection), then a pen click on its anchor N2 deletes it
    o += [{"op": "click", "at": mm(*P1_SEG_MID), "mods": "ctrl"}, {"op": "state", "name": "ctrl_sel"},
          {"op": "click", "at": mm(*P1_N2)}, {"op": "state", "name": "p1_del"},
          {"op": "shot", "name": "final", "region": "canvas"}]
    # observation only: a lone Alt tap (no mouse in between), then a tool shortcut
    o += [{"op": "move", "at": mm(*EMPTY)}, {"op": "key", "key": "ALT"}, {"op": "state", "name": "alt_tap"},
          {"op": "shot", "name": "alt_tap", "region": "window"},
          {"op": "key", "key": "L"}, {"op": "state", "name": "alt_tap_l"},
          {"op": "key", "key": "ESC"}]
    # Alt held over the canvas (eyedropper preview) and released without clicking, then the V shortcut
    o += [{"op": "click", "at": W("tool:pen")}, {"op": "move", "at": mm(*AH_FROM), "after": 200},
          {"op": "keydown", "key": "ALT"}, {"op": "move", "at": mm(*AH_TO), "after": 300}, {"op": "state", "name": "althold"},
          {"op": "keyup", "key": "ALT"}, {"op": "state", "name": "althold_up"},
          {"op": "key", "key": "V"}, {"op": "state", "name": "althold_v"},
          {"op": "shot", "name": "althold_v", "region": "window"},
          {"op": "key", "key": "ESC"}, {"op": "key", "key": "ESC"}, {"op": "state", "name": "althold_esc"}]
    # lone Alt tap while a path is being drawn, then Enter (should finish the path)
    o += [{"op": "click", "at": W("tool:pen")},
          {"op": "click", "at": mm(*PC_N0)}, {"op": "click", "at": mm(*PC_N1)}, {"op": "state", "name": "alt2_draw"},
          {"op": "move", "at": mm(*PC_AWAY), "after": 200},
          {"op": "key", "key": "ALT"}, {"op": "state", "name": "alt2_tap"},
          {"op": "key", "key": "ENTER"}, {"op": "state", "name": "alt2_enter"},
          {"op": "shot", "name": "alt2_enter", "region": "window"},
          {"op": "key", "key": "ESC"}, {"op": "key", "key": "ESC"}, {"op": "state", "name": "alt2_esc"},
          {"op": "key", "key": "ENTER"}, {"op": "state", "name": "alt2_done"}]
    # while drawing a new path, type a width into the properties panel (W field) and press Enter
    o += [{"op": "click", "at": W("tool:pen")},
          {"op": "click", "at": mm(*PE_N0)}, {"op": "click", "at": mm(*PE_N1)}, {"op": "state", "name": "geo_draw"},
          {"op": "shot", "name": "geo_draw", "region": "window"},
          {"op": "click", "at": W("p_geo2", fx=0.3)}, {"op": "key", "key": "A", "mods": "ctrl"},
          {"op": "type", "text": "%g" % PE_W}, {"op": "key", "key": "ENTER", "after": 400}, {"op": "state", "name": "geo_after"},
          {"op": "shot", "name": "geo_after", "region": "window"},
          {"op": "kill"}]
    return o


# ------------------------------------------------------------------ check helpers
def _snap45(o, p):
    dx, dy = p[0] - o[0], p[1] - o[1]
    a = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    d = dx * math.cos(a) + dy * math.sin(a)
    return (o[0] + d * math.cos(a), o[1] + d * math.sin(a))


def _mirror(a, p):
    return (2 * a[0] - p[0], 2 * a[1] - p[1])


def _A(n):
    return n[0:2]


def _IN(n):
    return n[2:4]


def _OUT(n):
    return n[4:6]


def _corner(n):
    return near(_IN(n), _A(n), 1e-6) and near(_OUT(n), _A(n), 1e-6)


def _smooth(n):
    lx, ly = n[2] - n[0], n[3] - n[1]
    rx, ry = n[4] - n[0], n[5] - n[1]
    ll, lr = math.hypot(lx, ly), math.hypot(rx, ry)
    if ll < 1e-9 or lr < 1e-9:
        return False
    return (lx * rx + ly * ry) / (ll * lr) < -0.9986


def _same(a, b, tol=1e-9):
    return len(a) == len(b) and all(len(x) == len(y) and near(x, y, tol) for x, y in zip(a, b))


def _anchors(nodes):
    return [[round(v, 3) for v in n[:2]] for n in nodes]


def _blue_fraction(png, st, y, x0, x1):
    """Fraction of pixel columns between artboard x0..x1 (mm) that have a blue-ish pixel within +-4 px of row y."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    m, k = st["view"]["m"], st["view"]["dpr"]

    def P(x, yy):
        return ((m[0] * x + m[2] * yy + m[4]) * k, (m[1] * x + m[3] * yy + m[5]) * k)
    (ax, ay), (bx, _) = P(x0, y), P(x1, y)
    w, h = im.size
    px = im.load()
    cols = hit = 0
    for X in range(int(math.ceil(ax)), int(bx) + 1):
        if not 0 <= X < w:
            continue
        cols += 1
        for Y in range(int(round(ay)) - 4, int(round(ay)) + 5):
            if 0 <= Y < h:
                r_, g_, b_ = px[X, Y]
                if b_ >= 200 and b_ - r_ >= 50:
                    hit += 1
                    break
    return (hit / cols if cols else None), cols, [round(ax), round(ay), round(bx)]


def check(r, ck):
    names = ["s0", "pen_tool", "pen_cursor", "p1_n0", "p1_n1", "p1_n2", "p1_n3", "p1_closed", "p1_undo", "p1_redo",
             "p2_open", "p2", "p3_draw", "p3_enter", "p3_add", "p3_resume_last", "p3_cont_last", "p3_resume_first",
             "p3_cont_first", "alt_node", "alt_v", "p_key", "p4_draw", "p4_esc", "bs0", "bs1", "bs2", "bs3", "ctrl0",
             "ctrl_down", "ctrl_drag", "ctrl_up", "ctrl_done", "band", "band_after", "one_click", "one_esc", "ctrl_sel",
             "p1_del", "alt_tap", "alt_tap_l", "althold", "althold_up", "althold_v", "althold_esc", "alt2_draw", "alt2_tap",
             "alt2_enter", "alt2_esc", "alt2_done", "geo_draw", "geo_after"]
    st = {}
    for k in names:
        try:
            st[k] = r.s(k)
        except Exception:
            st[k] = None

    def X(name):
        v = st.get(name)
        if v is None:
            raise KeyError("state %s missing" % name)
        return v

    def t(msg, cond, ev=None):
        try:
            c = bool(cond())
        except Exception as e:
            return ck(False, msg, "not evaluable (state missing?): %r" % (e,))
        try:
            evv = ev() if callable(ev) else ev
        except Exception as e:
            evv = "evidence unavailable: %r" % (e,)
        return ck(c, msg, evv)

    def obs(msg, ev):
        try:
            evv = ev() if callable(ev) else ev
        except Exception as e:
            evv = "unavailable: %r" % (e,)
        return ck(True, "OBSERVE: " + msg, evv)

    def g(fn, default=None):
        try:
            return fn()
        except Exception:
            return default

    def S(name, sid):
        s = shape(X(name), sid)
        if s is None:
            raise KeyError("shape %s not in %s" % (sid, name))
        return s

    def N(name, sid):
        return S(name, sid)["paths"][0]["nodes"]

    def CL(name, sid):
        return S(name, sid)["paths"][0]["closed"]

    def cnt(name):
        return len(shapes(X(name)))

    def ids(name):
        return sorted(s["id"] for s in shapes(X(name)))

    def U(name):
        return X(name)["undo"]

    def brief(name, *keys):
        s = X(name)
        return {k: s.get(k) for k in keys}

    errs = getattr(r, "errors", None)
    t("runner executed every op without an error", lambda: errs is not None and len(errs) == 0,
      lambda: [(e.get("i"), e.get("op"), e.get("err")) for e in errs][:6])

    # ---------------- start / pen tool / cursor
    t("start: blank 12 x 7 mm document, no shapes, maximized", lambda: X("s0")["doc"]["width"] == 12 and
      X("s0")["doc"]["height"] == 7 and cnt("s0") == 0 and X("s0")["maximized"],
      lambda: (X("s0")["doc"]["width"], X("s0")["doc"]["height"], cnt("s0"), X("s0")["maximized"]))
    t("start: select tool, undo empty", lambda: X("s0")["tool"] == "select" and U("s0") == 0,
      lambda: brief("s0", "tool", "undo"))
    t("start: default style is no fill + black 0.03 mm stroke", lambda: X("s0")["style"]["fill"]["type"] == "none" and
      X("s0")["style"]["stroke"]["color"].lower() == "#000000" and abs(X("s0")["style"]["stroke"]["width"] - 0.03) < 1e-9,
      lambda: X("s0")["style"])
    obs("initial keyboard focus widget", lambda: X("s0")["focus"])
    t("clicking the pen tool button selects the pen", lambda: X("pen_tool")["tool"] == "pen",
      lambda: brief("pen_tool", "tool", "tip"))
    t("pen status tip is shown", lambda: "单击加角点" in X("pen_tool")["tip"], lambda: X("pen_tool")["tip"])
    t("pen cursor over the canvas is a custom bitmap (shape 24)", lambda: X("pen_cursor")["cursor_shape"] == 24,
      lambda: brief("pen_cursor", "tool", "cursor_shape"))

    # ---------------- P1
    id1 = g(lambda: X("p1_n0")["pen_id"])
    t("P1 first click starts a path in progress (1 corner node at the click, selected, no undo step yet)",
      lambda: id1 is not None and cnt("p1_n0") == 1 and X("p1_n0")["sel"] == [id1] and len(N("p1_n0", id1)) == 1
      and _corner(N("p1_n0", id1)[0]) and near(_A(N("p1_n0", id1)[0]), P1_N0) and U("p1_n0") == U("s0"),
      lambda: (brief("p1_n0", "pen_id", "sel", "undo"), N("p1_n0", id1)))
    t("P1 press-drag: anchor at the press point, out-handle at the release point",
      lambda: X("p1_n1")["pen_id"] == id1 and len(N("p1_n1", id1)) == 2 and near(_A(N("p1_n1", id1)[1]), P1_N1)
      and near(_OUT(N("p1_n1", id1)[1]), P1_N1_OUT), lambda: N("p1_n1", id1))
    t("P1 press-drag: in-handle mirrors the out-handle (smooth symmetric point)",
      lambda: near(_IN(N("p1_n1", id1)[1]), _mirror(P1_N1, P1_N1_OUT), TOLH) and _smooth(N("p1_n1", id1)[1])
      and near(_IN(N("p1_n1", id1)[1]), _mirror(_A(N("p1_n1", id1)[1]), _OUT(N("p1_n1", id1)[1])), 1e-6),
      lambda: N("p1_n1", id1)[1])
    t("P1 Shift pressed mid-drag: out-handle lies exactly on the 45 deg line from the anchor",
      lambda: near(_A(N("p1_n2", id1)[2]), P1_N2) and
      abs((N("p1_n2", id1)[2][4] - N("p1_n2", id1)[2][0]) - (N("p1_n2", id1)[2][5] - N("p1_n2", id1)[2][1])) < 1e-6
      and N("p1_n2", id1)[2][4] - N("p1_n2", id1)[2][0] > 0.3,
      lambda: N("p1_n2", id1)[2])
    t("P1 Shift mid-drag: out-handle = projection of the pointer on that line (~(3.95, 2.55)), in-handle mirrored",
      lambda: near(_OUT(N("p1_n2", id1)[2]), _snap45(P1_N2, P1_N2_G2), TOLH) and
      near(_IN(N("p1_n2", id1)[2]), _mirror(_A(N("p1_n2", id1)[2]), _OUT(N("p1_n2", id1)[2])), 1e-6),
      lambda: (N("p1_n2", id1)[2], "expected out", _snap45(P1_N2, P1_N2_G2)))
    t("P1 Shift-click: anchor snapped to the horizontal through the previous anchor (y 2.25 -> 2.0), corner",
      lambda: len(N("p1_n3", id1)) == 4 and abs(N("p1_n3", id1)[3][1] - N("p1_n3", id1)[2][1]) < 1e-6
      and abs(N("p1_n3", id1)[3][0] - P1_N3[0]) <= TOL and _corner(N("p1_n3", id1)[3]),
      lambda: (N("p1_n3", id1)[2][:2], N("p1_n3", id1)[3]))
    t("P1 clicking the start point closes the path without adding a node",
      lambda: CL("p1_closed", id1) and len(N("p1_closed", id1)) == 4 and X("p1_closed")["pen_id"] is None,
      lambda: (CL("p1_closed", id1), _anchors(N("p1_closed", id1)), X("p1_closed")["pen_id"]))
    t("P1 click-close keeps the start point a corner and moves nothing",
      lambda: _corner(N("p1_closed", id1)[0]) and _same(N("p1_closed", id1), N("p1_n3", id1)),
      lambda: N("p1_closed", id1))
    t("P1 whole path = exactly one undo step (none while drawing)",
      lambda: U("p1_n3") == U("s0") and U("p1_closed") == U("s0") + 1,
      lambda: (U("s0"), U("p1_n0"), U("p1_n3"), U("p1_closed")))
    t("P1 finished path stays selected and edited, pen tool kept",
      lambda: X("p1_closed")["sel"] == [id1] and X("p1_closed")["edit_id"] == id1 and X("p1_closed")["tool"] == "pen",
      lambda: brief("p1_closed", "sel", "edit_id", "tool", "node_sel"))
    t("P1 default look: no fill, black 0.03 mm round stroke, opacity 100",
      lambda: S("p1_closed", id1)["fill"]["type"] == "none" and S("p1_closed", id1)["stroke"]["color"].lower() == "#000000"
      and abs(S("p1_closed", id1)["stroke"]["width"] - 0.03) < 1e-9 and S("p1_closed", id1)["opacity"] == 100,
      lambda: {k: S("p1_closed", id1).get(k) for k in ("fill", "stroke", "opacity")})
    t("P1 properties panel shows no fill / stroke on / #000000 / 0.03 mm / 4 anchors closed",
      lambda: X("p1_closed")["props"]["fill_type"] == 0 and X("p1_closed")["props"]["stroke_on"]
      and X("p1_closed")["props"]["stroke_hex"].lower() == "#000000" and abs(X("p1_closed")["props"]["stroke_w"] - 0.03) < 1e-6
      and "无填色" in X("p1_closed")["p_info"] and "4 个锚点" in X("p1_closed")["p_info"] and "闭合" in X("p1_closed")["p_info"],
      lambda: (X("p1_closed")["props"]["fill_type"], X("p1_closed")["props"]["stroke_on"], X("p1_closed")["props"]["stroke_hex"],
               X("p1_closed")["props"]["stroke_w"], X("p1_closed")["p_info"]))
    t("Ctrl+Z after finishing removes the whole path in one step",
      lambda: cnt("p1_undo") == 0 and X("p1_undo")["redo"] == 1 and U("p1_undo") == U("p1_closed") - 1,
      lambda: (cnt("p1_undo"), brief("p1_undo", "undo", "redo")))
    t("after Ctrl+Z the pen tool is back (temporary Ctrl tool released)",
      lambda: X("p1_undo")["tool"] == "pen" and X("p1_undo")["temp_prev"] is None,
      lambda: brief("p1_undo", "tool", "temp_prev"))
    t("Ctrl+Y brings the identical path back",
      lambda: cnt("p1_redo") == 1 and _same(N("p1_redo", id1), N("p1_closed", id1)) and U("p1_redo") == U("p1_closed")
      and X("p1_redo")["redo"] == 0, lambda: (cnt("p1_redo"), brief("p1_redo", "undo", "redo")))

    # ---------------- P2: close by press-dragging on the start point
    id2 = g(lambda: X("p2_open")["pen_id"])
    t("P2 three clicks: new path in progress with 3 corner nodes",
      lambda: id2 is not None and id2 != id1 and len(N("p2_open", id2)) == 3 and all(_corner(n) for n in N("p2_open", id2))
      and not CL("p2_open", id2), lambda: (id2, N("p2_open", id2)))
    t("P2 press-drag on the start point closes the path without adding a node",
      lambda: CL("p2", id2) and len(N("p2", id2)) == 3 and X("p2")["pen_id"] is None and U("p2") == U("p1_redo") + 1,
      lambda: (CL("p2", id2), _anchors(N("p2", id2)), brief("p2", "pen_id", "undo")))
    t("P2 start point becomes smooth: out-handle at the drag end, in-handle mirrored",
      lambda: near(_A(N("p2", id2)[0]), P2_N0) and near(_OUT(N("p2", id2)[0]), P2_CLOSE_TO)
      and near(_IN(N("p2", id2)[0]), _mirror(P2_N0, P2_CLOSE_TO), TOLH) and _smooth(N("p2", id2)[0]),
      lambda: (N("p2", id2)[0], "expected in", _mirror(P2_N0, P2_CLOSE_TO)))
    t("P2 other nodes unchanged corners",
      lambda: _same(N("p2", id2)[1:], N("p2_open", id2)[1:]), lambda: N("p2", id2)[1:])

    # ---------------- P3: Enter, add anchor, continue from both endpoints
    id3 = g(lambda: X("p3_draw")["pen_id"])
    t("P3 three clicks in progress", lambda: id3 is not None and len(N("p3_draw", id3)) == 3 and U("p3_draw") == U("p2"),
      lambda: (id3, _anchors(N("p3_draw", id3)), U("p3_draw")))
    t("P3 Enter ends an open path (3 corner nodes, selected, one undo step)",
      lambda: not CL("p3_enter", id3) and len(N("p3_enter", id3)) == 3 and X("p3_enter")["pen_id"] is None
      and all(_corner(n) for n in N("p3_enter", id3)) and X("p3_enter")["sel"] == [id3] and X("p3_enter")["edit_id"] == id3
      and U("p3_enter") == U("p2") + 1, lambda: (_anchors(N("p3_enter", id3)), brief("p3_enter", "pen_id", "sel", "undo")))
    t("P3 anchors where clicked", lambda: all(near(_A(n), p) for n, p in zip(N("p3_enter", id3), (P3_N0, P3_N1, P3_N2))),
      lambda: _anchors(N("p3_enter", id3)))

    def _mid_expect():
        a, b = _A(N("p3_enter", id3)[0]), _A(N("p3_enter", id3)[1])
        L = lambda s: (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
        return L(0.5), L(0.25), L(0.75)
    t("P3 pen click on a segment inserts one anchor there (index 1)",
      lambda: len(N("p3_add", id3)) == 4 and near(_A(N("p3_add", id3)[1]), P3_MID) and near(_A(N("p3_add", id3)[1]), _mid_expect()[0])
      and _same([N("p3_add", id3)[i] for i in (0, 2, 3)], N("p3_enter", id3)),
      lambda: (_anchors(N("p3_add", id3)), "expected mid", _mid_expect()[0]))
    t("P3 anchor inserted on a straight segment is a corner point without handles (v2.2, like Illustrator)",
      lambda: near(_IN(N("p3_add", id3)[1]), _A(N("p3_add", id3)[1])) and near(_OUT(N("p3_add", id3)[1]), _A(N("p3_add", id3)[1])),
      lambda: (N("p3_add", id3)[1], "expected", _mid_expect()))
    t("P3 adding an anchor is one undo step and does not start drawing",
      lambda: X("p3_add")["pen_id"] is None and U("p3_add") == U("p3_enter") + 1 and cnt("p3_add") == cnt("p3_enter"),
      lambda: brief("p3_add", "pen_id", "undo", "tip"))
    t("P3 status tip says an anchor was added", lambda: X("p3_add")["tip"] == "加了一个锚点", lambda: X("p3_add")["tip"])
    t("P3 click on the last endpoint resumes drawing that path (no node added yet)",
      lambda: X("p3_resume_last")["pen_id"] == id3 and _same(N("p3_resume_last", id3), N("p3_add", id3))
      and U("p3_resume_last") == U("p3_add"), lambda: brief("p3_resume_last", "pen_id", "undo", "tip"))
    t("P3 resume tip", lambda: X("p3_resume_last")["tip"] == "接着画这条开放路径", lambda: X("p3_resume_last")["tip"])
    t("P3 continued from the last endpoint: new node appended at the end, no new shape, one undo step",
      lambda: len(N("p3_cont_last", id3)) == 5 and _same(N("p3_cont_last", id3)[:4], N("p3_add", id3))
      and near(_A(N("p3_cont_last", id3)[4]), P3_N3) and _corner(N("p3_cont_last", id3)[4]) and not CL("p3_cont_last", id3)
      and X("p3_cont_last")["pen_id"] is None and cnt("p3_cont_last") == cnt("p3_add") and U("p3_cont_last") == U("p3_add") + 1,
      lambda: (_anchors(N("p3_cont_last", id3)), brief("p3_cont_last", "pen_id", "undo"), cnt("p3_cont_last")))
    t("P3 click on the first endpoint resumes from it (path reversed so that endpoint is last)",
      lambda: X("p3_resume_first")["pen_id"] == id3 and len(N("p3_resume_first", id3)) == 5
      and _same([_A(n) for n in N("p3_resume_first", id3)], [_A(n) for n in reversed(N("p3_cont_last", id3))]),
      lambda: (_anchors(N("p3_resume_first", id3)), X("p3_resume_first")["pen_id"]))
    t("P3 continued from the first endpoint: old first anchor now second to last, new node last, one undo step",
      lambda: len(N("p3_cont_first", id3)) == 6 and near(_A(N("p3_cont_first", id3)[5]), P3_N4)
      and _same([_A(n) for n in N("p3_cont_first", id3)[:5]], [_A(n) for n in reversed(N("p3_cont_last", id3))])
      and not CL("p3_cont_first", id3) and X("p3_cont_first")["pen_id"] is None
      and U("p3_cont_first") == U("p3_cont_last") + 1 and cnt("p3_cont_first") == cnt("p3_cont_last"),
      lambda: (_anchors(N("p3_cont_first", id3)), brief("p3_cont_first", "pen_id", "undo")))
    t("P3 reversing swaps in/out handles (inserted anchor keeps its curve)",
      lambda: near(_IN(N("p3_cont_first", id3)[3]), _OUT(N("p3_cont_last", id3)[1]), 1e-9)
      and near(_OUT(N("p3_cont_first", id3)[3]), _IN(N("p3_cont_last", id3)[1]), 1e-9),
      lambda: (N("p3_cont_first", id3)[3], N("p3_cont_last", id3)[1]))

    # ---------------- PA: Alt mid-drag, focus after the Alt release, V shortcut
    ida = g(lambda: X("alt_node")["pen_id"])
    t("Alt mid-drag: path still in progress with 2 nodes after the Alt release",
      lambda: ida is not None and ida not in (id1, id2, id3) and len(N("alt_node", ida)) == 2 and X("alt_node")["tool"] == "pen"
      and near(_A(N("alt_node", ida)[0]), PA_N0) and _corner(N("alt_node", ida)[0]),
      lambda: (brief("alt_node", "pen_id", "tool"), N("alt_node", ida)))
    t("Alt mid-drag: in-handle stays where it was when Alt went down (mirror of the first glide end)",
      lambda: near(_A(N("alt_node", ida)[1]), PA_N1) and near(_IN(N("alt_node", ida)[1]), _mirror(PA_N1, PA_G1), TOLH),
      lambda: (N("alt_node", ida)[1], "expected in", _mirror(PA_N1, PA_G1)))
    t("Alt mid-drag: only the out-handle follows the pointer after Alt (node no longer smooth)",
      lambda: near(_OUT(N("alt_node", ida)[1]), PA_G2) and not _smooth(N("alt_node", ida)[1]),
      lambda: (N("alt_node", ida)[1], "expected out", PA_G2))
    t("after the Alt release the canvas keeps the keyboard focus (menu bar did not grab it), no popup",
      lambda: X("alt_node")["focus"] == "view" and X("alt_node")["popup"] is None and X("alt_node")["modal"] is None,
      lambda: brief("alt_node", "focus", "popup", "modal", "active_window"))
    obs("focus / cursor / tip right after the Alt release",
        lambda: brief("alt_node", "focus", "cursor_shape", "tip", "popup"))
    t("V right after the Alt release switches to the select tool and finishes the path",
      lambda: X("alt_v")["tool"] == "select" and X("alt_v")["pen_id"] is None and not CL("alt_v", ida)
      and _same(N("alt_v", ida), N("alt_node", ida)) and U("alt_v") == U("alt_node") + 1,
      lambda: (brief("alt_v", "tool", "pen_id", "undo", "focus", "popup"), U("alt_node")))
    t("focus still on the canvas after V", lambda: X("alt_v")["focus"] == "view" and X("alt_v")["popup"] is None,
      lambda: brief("alt_v", "focus", "popup"))
    t("P selects the pen tool", lambda: X("p_key")["tool"] == "pen", lambda: brief("p_key", "tool", "focus"))

    # ---------------- P4: Esc
    id4 = g(lambda: X("p4_draw")["pen_id"])
    t("P4 three nodes in progress (middle one smooth)",
      lambda: id4 is not None and len(N("p4_draw", id4)) == 3 and _smooth(N("p4_draw", id4)[1]) and U("p4_draw") == U("p_key"),
      lambda: (id4, N("p4_draw", id4)))
    t("P4 Esc ends an open path, kept and selected, one undo step",
      lambda: not CL("p4_esc", id4) and len(N("p4_esc", id4)) == 3 and X("p4_esc")["pen_id"] is None
      and X("p4_esc")["sel"] == [id4] and U("p4_esc") == U("p_key") + 1 and _same(N("p4_esc", id4), N("p4_draw", id4)),
      lambda: (_anchors(N("p4_esc", id4)), brief("p4_esc", "pen_id", "sel", "undo")))
    t("P4 nodes: corner, smooth symmetric (in mirrored), corner",
      lambda: near(_A(N("p4_esc", id4)[0]), P4_N0) and _corner(N("p4_esc", id4)[0]) and near(_A(N("p4_esc", id4)[1]), P4_N1)
      and near(_OUT(N("p4_esc", id4)[1]), P4_N1_OUT) and near(_IN(N("p4_esc", id4)[1]), _mirror(P4_N1, P4_N1_OUT), TOLH)
      and near(_A(N("p4_esc", id4)[2]), P4_N2) and _corner(N("p4_esc", id4)[2]), lambda: N("p4_esc", id4))

    # ---------------- P5: Backspace / Ctrl+Z while drawing
    id5 = g(lambda: X("bs0")["pen_id"])
    t("P5 four clicks in progress", lambda: id5 is not None and len(N("bs0", id5)) == 4
      and all(near(_A(n), p) for n, p in zip(N("bs0", id5), P5)), lambda: (id5, _anchors(N("bs0", id5))))
    t("Backspace while drawing removes only the last point (path still in progress, no undo step)",
      lambda: X("bs1")["pen_id"] == id5 and _same(N("bs1", id5), N("bs0", id5)[:3]) and U("bs1") == U("bs0")
      and cnt("bs1") == cnt("bs0"), lambda: (_anchors(N("bs1", id5)), brief("bs1", "pen_id", "undo")))
    t("Ctrl+Z while drawing removes only the last point (path still in progress, undo/redo untouched)",
      lambda: X("bs2")["pen_id"] == id5 and _same(N("bs2", id5), N("bs0", id5)[:2]) and U("bs2") == U("bs0")
      and X("bs2")["redo"] == X("bs0")["redo"] and cnt("bs2") == cnt("bs0"),
      lambda: (_anchors(N("bs2", id5)), brief("bs2", "pen_id", "undo", "redo")))
    t("after Ctrl+Z while drawing the pen tool is active again", lambda: X("bs2")["tool"] == "pen" and X("bs2")["temp_prev"] is None,
      lambda: brief("bs2", "tool", "temp_prev"))
    t("drawing continues on the same path after Backspace / Ctrl+Z; whole path one undo step",
      lambda: len(N("bs3", id5)) == 3 and near(_A(N("bs3", id5)[0]), P5[0]) and near(_A(N("bs3", id5)[1]), P5[1])
      and near(_A(N("bs3", id5)[2]), P5_NEW) and not CL("bs3", id5) and X("bs3")["pen_id"] is None
      and U("bs3") == U("bs0") + 1 and cnt("bs3") == cnt("bs0"),
      lambda: (_anchors(N("bs3", id5)), brief("bs3", "pen_id", "undo")))

    # ---------------- P6: Ctrl = temporary direct selection
    id6 = g(lambda: X("ctrl0")["pen_id"])
    t("P6 two clicks in progress", lambda: id6 is not None and len(N("ctrl0", id6)) == 2, lambda: (id6, _anchors(N("ctrl0", id6))))
    t("holding Ctrl while drawing switches to temporary direct selection on the path being drawn",
      lambda: X("ctrl_down")["tool"] == "direct" and X("ctrl_down")["temp_prev"] == "pen" and X("ctrl_down")["pen_id"] == id6
      and X("ctrl_down")["edit_id"] == id6, lambda: brief("ctrl_down", "tool", "temp_prev", "pen_id", "edit_id"))
    t("Ctrl-drag moves the start anchor (with its handles), path still in progress, no undo step",
      lambda: near(_A(N("ctrl_drag", id6)[0]), P6_N0_TO) and _corner(N("ctrl_drag", id6)[0])
      and _same(N("ctrl_drag", id6)[1:], N("ctrl0", id6)[1:]) and X("ctrl_drag")["pen_id"] == id6
      and U("ctrl_drag") == U("ctrl0") and X("ctrl_drag")["tool"] == "direct",
      lambda: (N("ctrl_drag", id6), brief("ctrl_drag", "tool", "pen_id", "undo")))
    t("releasing Ctrl returns to the pen, still drawing the same path",
      lambda: X("ctrl_up")["tool"] == "pen" and X("ctrl_up")["temp_prev"] is None and X("ctrl_up")["pen_id"] == id6,
      lambda: brief("ctrl_up", "tool", "temp_prev", "pen_id"))
    t("next click extends the same path; whole path incl. the Ctrl edit is one undo step",
      lambda: len(N("ctrl_done", id6)) == 3 and near(_A(N("ctrl_done", id6)[0]), P6_N0_TO) and near(_A(N("ctrl_done", id6)[1]), P6_N1)
      and near(_A(N("ctrl_done", id6)[2]), P6_N2) and X("ctrl_done")["pen_id"] is None and cnt("ctrl_done") == cnt("ctrl0")
      and U("ctrl_done") == U("ctrl0") + 1,
      lambda: (_anchors(N("ctrl_done", id6)), brief("ctrl_done", "pen_id", "undo"), cnt("ctrl_done"), cnt("ctrl0")))

    # ---------------- P7: rubber band
    id7 = g(lambda: X("band")["pen_id"])
    t("P7 in progress with 2 nodes while the pointer hovers away; pen bitmap cursor",
      lambda: id7 is not None and len(N("band", id7)) == 2 and X("band")["cursor_shape"] == 24,
      lambda: (id7, _anchors(N("band", id7)), X("band")["cursor_shape"]))
    d = getattr(r, "dir", None) or ""
    try:
        f_band = os.path.join(d, "band.png")
        f_after = os.path.join(d, "band_after.png")
        if not (os.path.isfile(f_band) and os.path.isfile(f_after)):
            ck(False, "rubber band visible from the last anchor to the pointer (pixel check)", "screenshot missing in %r" % d)
        elif st.get("band") is None:
            ck(False, "rubber band visible from the last anchor to the pointer (pixel check)", "state band missing")
        else:
            try:
                import PIL  # noqa: F401
                have_pil = True
            except Exception:
                have_pil = False
            if not have_pil:
                ck(True, "OBSERVE: rubber band pixel check skipped (Pillow missing on host); see band.png", None)
            else:
                fb = _blue_fraction(f_band, st["band"], P7_HOVER[1], P7_N1[0] + 0.3, P7_HOVER[0] - 0.3)
                fa = _blue_fraction(f_after, st["band"], P7_HOVER[1], P7_N1[0] + 0.3, P7_HOVER[0] - 0.3)
                ck(fb[0] is not None and fb[0] >= 0.3,
                   "rubber band (dashed blue) drawn from the last anchor to the pointer", {"band": fb, "after": fa})
                ck(fa[0] is not None and fa[0] <= 0.05, "rubber band gone after Enter", {"band": fb, "after": fa})
    except Exception as e:
        ck(False, "rubber band pixel check crashed", repr(e))
    t("P7 Enter finishes it (one undo step)",
      lambda: X("band_after")["pen_id"] is None and U("band_after") == U("band") + 1 and len(N("band_after", id7)) == 2,
      lambda: brief("band_after", "pen_id", "undo"))

    # ---------------- one click then Esc
    t("one click starts a 1-node path", lambda: X("one_click")["pen_id"] is not None and cnt("one_click") == cnt("band_after") + 1
      and len(N("one_click", X("one_click")["pen_id"])) == 1, lambda: (brief("one_click", "pen_id", "undo"), cnt("one_click")))
    t("one click then Esc leaves no shape and no undo step",
      lambda: ids("one_esc") == ids("band_after") and U("one_esc") == U("band_after")
      and X("one_esc")["redo"] == X("band_after")["redo"] and X("one_esc")["pen_id"] is None,
      lambda: (ids("one_esc"), ids("band_after"), brief("one_esc", "undo", "redo", "pen_id")))
    t("after the discarded click nothing is selected", lambda: X("one_esc")["sel"] == [] and X("one_esc")["edit_id"] is None,
      lambda: brief("one_esc", "sel", "edit_id"))

    # ---------------- Ctrl+click select, click on an anchor deletes it
    t("Ctrl+click on P1's outline (pen tool) selects P1 for editing and returns to the pen",
      lambda: X("ctrl_sel")["sel"] == [id1] and X("ctrl_sel")["edit_id"] == id1 and X("ctrl_sel")["tool"] == "pen"
      and X("ctrl_sel")["temp_prev"] is None and _same(N("ctrl_sel", id1), N("p1_redo", id1)) and U("ctrl_sel") == U("one_esc"),
      lambda: brief("ctrl_sel", "sel", "edit_id", "tool", "temp_prev", "undo"))
    t("pen click on an anchor of the selected closed path deletes that anchor (one undo step, no drawing)",
      lambda: CL("p1_del", id1) and len(N("p1_del", id1)) == 3
      and _same([_A(n) for n in N("p1_del", id1)], [_A(N("p1_redo", id1)[i]) for i in (0, 1, 3)])
      and X("p1_del")["pen_id"] is None and U("p1_del") == U("ctrl_sel") + 1,
      lambda: (_anchors(N("p1_del", id1)), brief("p1_del", "pen_id", "undo", "tip")))
    t("delete tip", lambda: X("p1_del")["tip"] == "删除了一个锚点", lambda: X("p1_del")["tip"])
    t("final document holds exactly the 8 drawn paths (no strays from Esc / Backspace / Ctrl tests)",
      lambda: cnt("p1_del") == 8 and all(s["type"] == "path" for s in shapes(X("p1_del"))),
      lambda: [(s["id"], len(s["paths"][0]["nodes"]), s["paths"][0]["closed"]) for s in shapes(X("p1_del"))])

    # ---------------- observation: lone Alt tap
    obs("lone Alt tap in the pen tool (no mouse in between): focus / popup / tool",
        lambda: brief("alt_tap", "focus", "popup", "tool", "cursor_shape", "active_window"))
    obs("tool shortcut L right after the lone Alt tap: tool / focus / popup",
        lambda: brief("alt_tap_l", "tool", "focus", "popup"))

    # ---------------- panels follow the path being drawn (Illustrator: the new path shows in Layers / Properties at once)
    def _tree_sel(name):
        return [tuple(t["key"]) for t in X(name)["tree"] if t["selected"]]
    for nm, sid in (("alt_node", ida), ("p4_draw", id4), ("band", id7)):
        t("while drawing (%s) the layer tree highlights the path being drawn" % nm,
          lambda nm=nm, sid=sid: sid is not None and _tree_sel(nm) == [("shape", sid)],
          lambda nm=nm, sid=sid: {"drawing": sid, "tree_selected": _tree_sel(nm), "sel": X(nm)["sel"]})
        t("while drawing (%s) the properties panel shows the path being drawn" % nm,
          lambda nm=nm, sid=sid: sid is not None and X(nm)["props"]["name"] == S(nm, sid)["name"],
          lambda nm=nm, sid=sid: {"drawing": S(nm, sid)["name"], "panel_name": X(nm)["props"]["name"],
                                  "panel_geo": X(nm)["props"]["geo"], "p_title": X(nm)["p_title"]})
    t("status tip while drawing a brand-new path is not a stale message about another path",
      lambda: X("alt_node")["tip"] != "接着画这条开放路径", lambda: X("alt_node")["tip"])

    # ---------------- Alt held (eyedropper preview) and released without a click
    t("Alt held in the pen tool (nothing being drawn) shows the eyedropper preview",
      lambda: X("althold")["pick_preview"] is not None and X("althold")["tool"] == "pen",
      lambda: brief("althold", "pick_preview", "cursor_shape", "tip", "focus"))
    t("after releasing Alt without a click the canvas keeps the keyboard focus (menu bar not activated)",
      lambda: X("althold_up")["focus"] == "view" and X("althold_up")["popup"] is None,
      lambda: brief("althold_up", "focus", "popup", "tool"))
    t("V after that Alt release switches to the select tool and opens no menu",
      lambda: X("althold_v")["tool"] == "select" and X("althold_v")["popup"] is None,
      lambda: brief("althold_v", "tool", "focus", "popup"))

    # ---------------- lone Alt tap while drawing, then Enter
    idc = g(lambda: X("alt2_draw")["pen_id"])
    t("C two clicks: a path in progress", lambda: idc is not None and len(N("alt2_draw", idc)) == 2,
      lambda: (idc, g(lambda: _anchors(N("alt2_draw", idc)))))
    obs("lone Alt tap while drawing: focus / popup / pen", lambda: brief("alt2_tap", "focus", "popup", "pen_id", "tool"))
    t("Enter after a lone Alt tap still finishes the path being drawn (no menu opens)",
      lambda: X("alt2_enter")["pen_id"] is None and X("alt2_enter")["popup"] is None and len(N("alt2_enter", idc)) == 2,
      lambda: brief("alt2_enter", "pen_id", "popup", "focus", "undo"))
    obs("after Esc, Esc, Enter: focus / pen / undo", lambda: (brief("alt2_esc", "focus", "popup", "pen_id"),
                                                             brief("alt2_done", "focus", "popup", "pen_id", "undo")))

    # ---------------- typing W in the properties panel while drawing
    ide = g(lambda: X("geo_draw")["pen_id"])

    def _bb(name, sid):
        a = [n[:2] for n in N(name, sid)]
        xs, ys = [p[0] for p in a], [p[1] for p in a]
        return [round(min(xs), 3), round(min(ys), 3), round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3)]
    t("E two clicks: a path in progress", lambda: ide is not None and ide != idc and len(N("geo_draw", ide)) == 2,
      lambda: (ide, g(lambda: _bb("geo_draw", ide))))
    obs("properties panel geometry while E is being drawn (E's own box is about [9.0, 6.1, 2.0, 0.5])",
        lambda: {"panel_geo": X("geo_draw")["props"]["geo"], "panel_name": X("geo_draw")["props"]["name"],
                 "E": _bb("geo_draw", ide), "box": X("geo_draw")["box"]})
    t("typing W=%g in the panel while drawing resizes the path being drawn and keeps its X / Y / H" % PE_W,
      lambda: near(_bb("geo_after", ide)[:2], _bb("geo_draw", ide)[:2]) and abs(_bb("geo_after", ide)[2] - PE_W) <= 0.01
      and abs(_bb("geo_after", ide)[3] - _bb("geo_draw", ide)[3]) <= 0.01,
      lambda: {"before": _bb("geo_draw", ide), "after": _bb("geo_after", ide), "panel_geo_before": X("geo_draw")["props"]["geo"],
               "state": brief("geo_after", "pen_id", "sel", "undo", "focus")})
    t("the path drawn before E (C) is untouched by the W edit",
      lambda: _same(N("geo_after", idc), N("geo_draw", idc)), lambda: (_anchors(N("geo_after", idc)), _anchors(N("geo_draw", idc))))
