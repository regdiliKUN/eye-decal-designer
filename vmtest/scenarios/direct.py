"""Direct selection (A) and anchor editing with real input.

Builds an open 5-node pen path (n1 smooth, the rest corners) and a circle, then covers: double-click with the select
tool -> direct selection; A key; click a path shows its anchors; click / Shift+click anchors; marquee and Shift+marquee
on empty space; dragging a selected anchor moves every selected anchor with its handles; arrow / Shift+arrow nudge;
dragging a smooth handle rotates the opposite one; Alt+drag moves one handle only; double-click toggles corner/smooth
(interior point both ways, open-path endpoint both ways); Delete removes the selected anchors; dragging an ellipse
anchor converts it to a path in one undo step; undo/redo after each kind of edit.

Layout (mm, artboard 12 x 7):  path 1  n0 (1.0,5.5)  n1 (2.5,2.0) smooth, handles (1.5,2.0)/(3.5,2.0)
                                        n2 (4.5,5.0)  n3 (6.0,2.5)  n4 (7.5,5.0)        (n2-n3 is a straight segment)
                               circle 2 centre (10,2) r 1, anchors (11,2) (10,3) (9,2) (10,1)
After the anchor move (n1, n2, n4 by +0.5,+0.3): n1 (3.0,2.3) handles (2.0,2.3)/(4.0,2.3), n2 (5.0,5.3), n4 (8.0,5.3).
"""
import math

from edtest import mm, W, shapes, shape, near

TAG = "direct"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

TOL = 0.05          # mm, pointer positions are rounded to 1 logical px (about 0.02 mm)
TOL2 = 0.08         # mm, ideal positions that accumulate several rounded pointer positions (exact rules are checked separately)
EPS = 1e-6          # exact arithmetic done by the app (nudge, undo, handle rotation)
KAPPA = 0.5522847498
IDEAL = [(1.0, 5.5), (2.5, 2.0), (4.5, 5.0), (6.0, 2.5), (7.5, 5.0)]
SEG_MID = (5.25, 3.75)          # middle of the straight n2-n3 segment (on the outline, far from anchors)
MOVE = (0.5, 0.3)               # anchor drag n2 (4.5,5.0) -> (5.0,5.3)
ELL_MOVE = (0.4, 0.5)           # ellipse right anchor (11,2) -> (11.4,2.5)


def ops():
    return [
        {"op": "start"},
        {"op": "state", "name": "s0"},
        # ---- build: open 5-node path with the pen (n1 dragged = smooth), then a circle with the ellipse tool
        {"op": "click", "at": W("tool:pen")},
        {"op": "click", "at": mm(1.0, 5.5)},
        {"op": "drag", "from": mm(2.5, 2.0), "to": mm(3.5, 2.0)},
        {"op": "click", "at": mm(4.5, 5.0)},
        {"op": "click", "at": mm(6.0, 2.5)},
        {"op": "click", "at": mm(7.5, 5.0)},
        {"op": "key", "key": "ENTER"},
        {"op": "state", "name": "b1"},
        {"op": "key", "key": "L"},
        {"op": "drag", "from": mm(9.0, 1.0), "to": mm(11.0, 3.0)},
        {"op": "state", "name": "b2"},
        # ---- select tool: double-click a shape switches to direct selection
        {"op": "key", "key": "V"},
        {"op": "state", "name": "v0"},
        {"op": "click", "at": mm(*SEG_MID), "double": True, "after": 500},
        {"op": "state", "name": "dbl"},
        {"op": "shot", "name": "01_dblclick_direct", "region": "canvas"},
        {"op": "key", "key": "ESC"},
        {"op": "state", "name": "esc"},
        # ---- A key, then clicking the path outline shows its anchors
        {"op": "key", "key": "V"},
        {"op": "key", "key": "A"},
        {"op": "state", "name": "a0"},
        {"op": "click", "at": mm(*SEG_MID)},
        {"op": "state", "name": "d1"},
        {"op": "shot", "name": "02_anchors_shown", "region": "canvas"},
        # ---- click selects one anchor; Shift+click adds / removes
        {"op": "click", "at": mm(6.0, 2.5)},                                   # n3
        {"op": "state", "name": "d2"},
        {"op": "shot", "name": "03_anchor_selected", "region": "canvas"},
        {"op": "click", "at": mm(4.5, 5.0), "mods": "shift"},                  # + n2
        {"op": "state", "name": "d3"},
        {"op": "click", "at": mm(6.0, 2.5), "mods": "shift"},                  # - n3
        {"op": "state", "name": "d4"},
        # ---- marquee on empty space (live screenshot), then Shift+marquee adds n1
        {"op": "press", "at": mm(8.2, 6.2)},
        {"op": "glide", "to": mm(4.0, 4.5)},                                   # rect x 4.0-8.2, y 4.5-6.2: n2, n4
        {"op": "shot", "name": "04_marquee_live", "region": "canvas"},
        {"op": "release"},
        {"op": "state", "name": "m1"},
        {"op": "drag", "from": mm(2.2, 1.2), "to": mm(2.8, 2.6), "mods": "shift"},   # rect around n1 only
        {"op": "state", "name": "m2"},
        {"op": "shot", "name": "05_marquee_added", "region": "canvas"},
        # ---- drag one selected anchor: all selected anchors (n1 with its handles, n2, n4) move
        {"op": "drag", "from": mm(4.5, 5.0), "to": mm(4.5 + MOVE[0], 5.0 + MOVE[1])},
        {"op": "state", "name": "mv"},
        {"op": "shot", "name": "06_anchors_moved", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "mv_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "mv_r"},
        # ---- arrow keys: 0.01 mm, Shift+arrow 0.1 mm (net zero after the four keys)
        {"op": "key", "key": "RIGHT"},
        {"op": "state", "name": "nd1"},
        {"op": "key", "key": "DOWN", "mods": "shift"},
        {"op": "state", "name": "nd2"},
        {"op": "key", "key": "LEFT"},
        {"op": "key", "key": "UP", "mods": "shift"},
        {"op": "state", "name": "nd3"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "nd3_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "nd3_r"},
        # ---- click empty space clears the anchor selection (path stays in edit)
        {"op": "click", "at": mm(0.6, 0.6)},
        {"op": "state", "name": "h0"},
        # ---- drag the smooth point's out-handle (4.0,2.3) straight down: the in-handle rotates, keeps its length
        {"op": "drag", "from": mm(4.0, 2.3), "to": mm(4.0, 3.3)},
        {"op": "state", "name": "h1"},
        {"op": "shot", "name": "07_handle_rotated", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "h1_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "h1_r"},
        # ---- Alt held: over a handle the cursor stays an arrow (no eyedropper), over empty space it is the eyedropper
        {"op": "keydown", "key": "ALT"},
        {"op": "hover", "at": mm(2.29, 1.59), "ms": 300},                     # rotated in-handle (~2.293,1.593)
        {"op": "state", "name": "alt_handle"},
        {"op": "shot", "name": "08_alt_over_handle", "region": "canvas", "cursor": True},
        {"op": "hover", "at": mm(0.6, 3.0), "ms": 300},
        {"op": "state", "name": "alt_empty"},
        {"op": "shot", "name": "09_alt_over_empty", "region": "canvas", "cursor": True},
        {"op": "keyup", "key": "ALT"},
        {"op": "wait", "ms": 200},
        {"op": "state", "name": "alt_up"},
        # ---- Alt+drag the in-handle: only that handle moves (cusp)
        {"op": "drag", "from": mm(2.29, 1.59), "to": mm(2.4, 1.1), "mods": "alt"},
        {"op": "wait", "ms": 200},
        {"op": "state", "name": "h2"},
        {"op": "shot", "name": "10_alt_handle_drag", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "h2_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "h2_r"},
        # ---- double-click anchors: interior corner -> smooth -> corner, open-path endpoint corner -> smooth -> corner
        {"op": "click", "at": mm(6.0, 2.5), "double": True, "after": 500},     # n3 corner -> smooth
        {"op": "state", "name": "t1"},
        {"op": "shot", "name": "11_toggle_smooth", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "t1_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "t1_r"},
        {"op": "click", "at": mm(6.0, 2.5), "double": True, "after": 500},     # n3 smooth -> corner
        {"op": "state", "name": "t2"},
        {"op": "click", "at": mm(1.0, 5.5), "double": True, "after": 500},     # endpoint n0 corner -> smooth
        {"op": "state", "name": "t3"},
        {"op": "shot", "name": "12_endpoint_smooth", "region": "canvas"},
        {"op": "click", "at": mm(1.0, 5.5), "double": True, "after": 500},     # endpoint n0 -> corner
        {"op": "state", "name": "t4"},
        # ---- Delete removes the selected anchors (n2 + n4)
        {"op": "click", "at": mm(5.0, 5.3)},                                   # n2 (moved)
        {"op": "click", "at": mm(8.0, 5.3), "mods": "shift"},                  # + n4 (moved)
        {"op": "state", "name": "del0"},
        {"op": "key", "key": "DELETE"},
        {"op": "state", "name": "del1"},
        {"op": "shot", "name": "13_anchors_deleted", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "del1_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "del1_r"},
        # ---- ellipse: click its outline (45 deg), drag its right anchor -> becomes a path, one undo step
        {"op": "click", "at": mm(10.7071, 2.7071)},
        {"op": "state", "name": "e0"},
        {"op": "shot", "name": "14_ellipse_anchors", "region": "canvas"},
        {"op": "drag", "from": mm(11.0, 2.0), "to": mm(11.0 + ELL_MOVE[0], 2.0 + ELL_MOVE[1])},
        {"op": "state", "name": "e1"},
        {"op": "shot", "name": "15_ellipse_converted", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "e1_u"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "e1_r"},
        {"op": "shot", "name": "16_final", "region": "window"},
        {"op": "kill"},
    ]


# ---------------------------------------------------------------- helpers (all None-safe)
def R(v, k=4):
    try:
        return [round(x, k) for x in v]
    except Exception:
        return v


def N(st, sid=1, pi=0):
    """Nodes of path pi of shape sid, or None."""
    s = shape(st, sid) if st else None
    if not s or s.get("type") != "path" or len(s.get("paths") or []) <= pi:
        return None
    return s["paths"][pi]["nodes"]


def closed(st, sid=1, pi=0):
    s = shape(st, sid) if st else None
    return bool(s and s.get("type") == "path" and len(s.get("paths") or []) > pi and s["paths"][pi]["closed"])


def eq1(a, b, eps=EPS):
    return a is not None and b is not None and len(a) == len(b) and all(abs(x - y) <= eps for x, y in zip(a, b))


def eqn(a, b, eps=EPS):
    return a is not None and b is not None and len(a) == len(b) and all(eq1(x, y, eps) for x, y in zip(a, b))


def sh(n, dx, dy):
    return [n[0] + dx, n[1] + dy, n[2] + dx, n[3] + dy, n[4] + dx, n[5] + dy]


def corner(n, eps=1e-9):
    return all(abs(n[i] - n[i % 2]) <= eps for i in (2, 3, 4, 5))


def smooth(n):
    lx, ly, rx, ry = n[2] - n[0], n[3] - n[1], n[4] - n[0], n[5] - n[1]
    ll, lr = math.hypot(lx, ly), math.hypot(rx, ry)
    return ll > 1e-9 and lr > 1e-9 and (lx * rx + ly * ry) / (ll * lr) < -0.9986


def toggled(nodes, ni, is_closed):
    """What a double-click on anchor ni should produce (same rule as the app's toggle_smooth)."""
    k = len(nodes)
    n = list(nodes[ni])
    if not corner(n):
        return [n[0], n[1], n[0], n[1], n[0], n[1]]
    prev = nodes[(ni - 1) % k] if (is_closed or ni > 0) else None
    nxt = nodes[(ni + 1) % k] if (is_closed or ni < k - 1) else None
    if prev is None:
        tx, ty = nxt[0] - n[0], nxt[1] - n[1]
    elif nxt is None:
        tx, ty = n[0] - prev[0], n[1] - prev[1]
    else:
        tx, ty = nxt[0] - prev[0], nxt[1] - prev[1]
    L = math.hypot(tx, ty) or 1.0
    d1 = math.hypot(n[0] - prev[0], n[1] - prev[1]) / 3 if prev else 0
    d2 = math.hypot(nxt[0] - n[0], nxt[1] - n[1]) / 3 if nxt else 0
    return [n[0], n[1], n[0] - tx / L * d1, n[1] - ty / L * d1, n[0] + tx / L * d2, n[1] + ty / L * d2]


def ell_nodes(e):
    cx, cy, rx, ry = e
    kx, ky = rx * KAPPA, ry * KAPPA
    return [[cx + rx, cy, cx + rx, cy - ky, cx + rx, cy + ky], [cx, cy + ry, cx + kx, cy + ry, cx - kx, cy + ry],
            [cx - rx, cy, cx - rx, cy + ky, cx - rx, cy - ky], [cx, cy - ry, cx - kx, cy - ry, cx + kx, cy - ry]]


def others_same(a, b, keep):
    """Nodes of states a and b are identical except the indices in keep."""
    na, nb = N(a), N(b)
    return na is not None and nb is not None and len(na) == len(nb) and \
        all(eq1(na[i], nb[i]) for i in range(len(na)) if i not in keep)


def ns(st):
    return st.get("node_sel") if st else None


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

    def undo_redo(label, before, after, u, rd):
        T("%s: Ctrl+Z restores the document" % label, [before, after, u],
          lambda b, a, x: (eqn(N(x), N(b)) and x["undo"] == a["undo"] - 1 and x["redo"] == 1,
                           {"undo/redo": (a["undo"], x["undo"], x["redo"]), "nodes": [R(n) for n in N(x) or []]}))
        T("%s: Ctrl+Y re-applies it" % label, [after, rd],
          lambda a, y: (eqn(N(y), N(a)) and y["undo"] == a["undo"] and y["redo"] == 0,
                        {"undo/redo": (y["undo"], y["redo"]), "nodes": [R(n) for n in N(y) or []]}))

    # ---- start and build
    T("start: blank 12 x 7 doc, select tool, default style", ["s0"], lambda s: (
        s["tool"] == "select" and not shapes(s) and abs(s["doc"]["width"] - 12) < 1e-9 and abs(s["doc"]["height"] - 7) < 1e-9
        and s["style"]["fill"]["type"] == "none" and (s["style"]["stroke"] or {}).get("color") == "#000000"
        and abs((s["style"]["stroke"] or {}).get("width", 0) - 0.03) < 1e-9,
        (s["tool"], len(shapes(s)), s["doc"]["width"], s["doc"]["height"], s["style"])))
    T("build: pen made one open 5-node path (id 1), one undo step", ["b1"], lambda b: (
        len(shapes(b)) == 1 and N(b) is not None and len(N(b)) == 5 and not closed(b) and b["undo"] == 1,
        ([(s["id"], s["type"]) for s in shapes(b)], len(N(b) or []), closed(b), b["undo"])))
    T("build: anchors where clicked, n1 smooth with handles (1.5,2)/(3.5,2), others corners", ["b1"], lambda b: (
        all(near(n[:2], p) for n, p in zip(N(b), IDEAL)) and near(N(b)[1][2:4], (1.5, 2.0)) and near(N(b)[1][4:6], (3.5, 2.0))
        and all(corner(N(b)[i]) for i in (0, 2, 3, 4)),
        [R(n) for n in N(b)]))
    T("build: ellipse tool made circle 2 at (10,2) r 1, selected", ["b2"], lambda b: (
        shape(b, 2) is not None and shape(b, 2)["type"] == "ellipse" and near(shape(b, 2)["ellipse"], (10, 2, 1, 1))
        and b["sel"] == [2] and b["undo"] == 2,
        (shape(b, 2) and R(shape(b, 2).get("ellipse", [])), b["sel"], b["undo"])))

    # ---- select-tool double-click -> direct
    T("V selects the select tool", ["v0"], lambda v: (v["tool"] == "select", v["tool"]))
    T("select tool: double-click the path switches to direct selection editing it", ["dbl"], lambda d: (
        d["tool"] == "direct" and d["sel"] == [1] and d["edit_id"] == 1 and d["node_sel"] == [],
        (d["tool"], d["sel"], d["edit_id"], d["node_sel"])))
    T("select tool: the double-click changed nothing in the document (no undo step)", ["b2", "dbl"], lambda b, d: (
        d["undo"] == b["undo"] and eqn(N(d), N(b)), (b["undo"], d["undo"])))
    T("Esc in direct selection clears selection and edit target", ["esc"], lambda e: (
        e["tool"] == "direct" and e["sel"] == [] and e["edit_id"] is None, (e["tool"], e["sel"], e["edit_id"])))

    # ---- A tool and click path
    T("A selects the direct selection tool (status tip explains it)", ["a0"], lambda a: (
        a["tool"] == "direct" and a["edit_id"] is None and str(a.get("tip", "")).startswith("改锚点"),
        (a["tool"], a["edit_id"], a.get("tip"))))
    T("direct: clicking the path outline puts it in edit (anchors shown), no anchor selected", ["d1"], lambda d: (
        d["edit_id"] == 1 and d["sel"] == [1] and d["node_sel"] == [] and d["tool"] == "direct",
        (d["edit_id"], d["sel"], d["node_sel"], d["tool"])))
    T("direct: canvas has keyboard focus after clicking it", ["d1"], lambda d: (d.get("focus") == "view", d.get("focus")))
    T("click an anchor selects only it (node_sel)", ["d2"], lambda d: (d["node_sel"] == [[0, 3]], d["node_sel"]))
    T("clicking an anchor neither moves it nor adds an undo step", ["d1", "d2"], lambda a, b: (
        eqn(N(a), N(b), 1e-12) and a["undo"] == b["undo"], (a["undo"], b["undo"])))
    T("Shift+click adds an anchor", ["d3"], lambda d: (d["node_sel"] == [[0, 2], [0, 3]], d["node_sel"]))
    T("Shift+click a selected anchor removes it", ["d4"], lambda d: (d["node_sel"] == [[0, 2]], d["node_sel"]))

    # ---- marquee
    T("marquee on empty space selects the anchors inside (n2, n4), path stays in edit", ["m1"], lambda m: (
        m["node_sel"] == [[0, 2], [0, 4]] and m["edit_id"] == 1 and m["sel"] == [1], (m["node_sel"], m["edit_id"], m["sel"])))
    T("Shift+marquee adds the anchors inside (n1)", ["m2"], lambda m: (
        m["node_sel"] == [[0, 1], [0, 2], [0, 4]], m["node_sel"]))
    T("marquees do not change the document", ["d1", "m2"], lambda a, b: (eqn(N(a), N(b), 1e-12) and a["undo"] == b["undo"],
                                                                         (a["undo"], b["undo"])))

    # ---- anchor drag
    def mv_check(a, b):
        na, nb = N(a), N(b)
        dx, dy = nb[2][0] - na[2][0], nb[2][1] - na[2][1]
        ok = near((dx, dy), MOVE, TOL) and all(eq1(nb[k], sh(na[k], dx, dy)) for k in (1, 2, 4))
        return ok, {"delta": R([dx, dy]), "n1": R(nb[1]), "n2": R(nb[2]), "n4": R(nb[4])}
    T("dragging a selected anchor moves all selected anchors by the drag (~+0.5,+0.3)", ["m2", "mv"], mv_check)
    T("the smooth anchor n1 moved together with both its handles", ["m2", "mv"], lambda a, b: (
        near(N(b)[1][2:4], (2.0, 2.3), TOL2) and near(N(b)[1][4:6], (4.0, 2.3), TOL2) and near(N(b)[1][:2], (3.0, 2.3), TOL2)
        and smooth(N(b)[1]),
        R(N(b)[1])))
    T("unselected anchors n0, n3 did not move", ["m2", "mv"], lambda a, b: (others_same(a, b, {1, 2, 4}),
                                                                          [R(N(b)[0]), R(N(b)[3])]))
    T("anchor drag keeps the anchor selection", ["mv"], lambda m: (m["node_sel"] == [[0, 1], [0, 2], [0, 4]], m["node_sel"]))
    undo_step("anchor drag is one undo step", "m2", "mv")
    undo_redo("anchor drag", "m2", "mv", "mv_u", "mv_r")
    T("undo/redo keep the path in edit with the same anchors selected", ["mv_u", "mv_r"], lambda u, r_: (
        u["edit_id"] == 1 and r_["edit_id"] == 1 and r_["node_sel"] == [[0, 1], [0, 2], [0, 4]],
        (u["edit_id"], r_["edit_id"], r_["node_sel"])))

    # ---- nudge
    def nudged(a, b, dx, dy):
        na, nb = N(a), N(b)
        ok = len(na) == len(nb) and all(eq1(nb[k], sh(na[k], dx, dy) if k in (1, 2, 4) else na[k]) for k in range(len(na)))
        return ok, {"before": [R(na[k][:2], 5) for k in (1, 2, 4)], "after": [R(nb[k][:2], 5) for k in (1, 2, 4)]}
    T("Right arrow nudges the selected anchors (and handles) +0.01 mm in x", ["mv_r", "nd1"], lambda a, b: nudged(a, b, 0.01, 0))
    T("arrow nudge happens with the canvas focused", ["nd1"], lambda s: (s.get("focus") == "view", s.get("focus")))
    undo_step("one arrow press = one undo step", "mv_r", "nd1")
    T("Shift+Down nudges the selected anchors +0.1 mm in y", ["nd1", "nd2"], lambda a, b: nudged(a, b, 0, 0.1))
    undo_step("Shift+arrow press = one undo step", "nd1", "nd2")
    T("Left then Shift+Up bring the anchors back exactly", ["mv_r", "nd3"], lambda a, b: (eqn(N(a), N(b)), [R(n[:2], 5) for n in N(b)]))
    undo_step("two more arrow presses = two undo steps", "nd2", "nd3", 2)
    T("Ctrl+Z undoes only the last nudge (Shift+Up)", ["nd3", "nd3_u"], lambda a, b: (
        nudged(a, b, 0, 0.1)[0] and b["undo"] == a["undo"] - 1 and b["redo"] == 1, (b["undo"], b["redo"], nudged(a, b, 0, 0.1)[1])))
    T("Ctrl+Y re-applies the nudge", ["nd3", "nd3_r"], lambda a, b: (eqn(N(a), N(b)) and b["redo"] == 0 and b["undo"] == a["undo"],
                                                                    (b["undo"], b["redo"])))

    # ---- empty click and handle drag
    T("click on empty space clears the anchor selection but keeps the path in edit", ["h0"], lambda h: (
        h["node_sel"] == [] and h["edit_id"] == 1 and h["sel"] == [1], (h["node_sel"], h["edit_id"], h["sel"])))

    def h1c(a, b):
        p, q = N(a)[1], N(b)[1]
        iv, ov = (q[2] - q[0], q[3] - q[1]), (q[4] - q[0], q[5] - q[1])
        li, lo = math.hypot(*iv), math.hypot(*ov)
        lin0 = math.hypot(p[2] - p[0], p[3] - p[1])
        anti = li > 1e-9 and lo > 1e-9 and abs(iv[0] / li + ov[0] / lo) < 1e-6 and abs(iv[1] / li + ov[1] / lo) < 1e-6
        d = (q[4] - p[4], q[5] - p[5])
        ok = eq1(q[:2], p[:2], 1e-12) and near(d, (0.0, 1.0)) and anti and abs(li - lin0) < 1e-6
        return ok, {"n1": R(q), "out_delta": R(d), "in_len": (round(lin0, 6), round(li, 6)), "anti_parallel": anti}
    T("dragging the smooth point's handle moves it; the opposite handle rotates opposite and keeps its length", ["h0", "h1"], h1c)
    T("rotated in-handle lands near (2.293,1.593)", ["h1"], lambda h: (near(N(h)[1][2:4], (3.0 - 0.7071, 2.3 - 0.7071), TOL2),
                                                                      R(N(h)[1][2:4])))
    T("handle drag leaves the other anchors alone and selects the handle's anchor", ["h0", "h1"], lambda a, b: (
        others_same(a, b, {1}) and b["node_sel"] == [[0, 1]], b["node_sel"]))
    undo_step("handle drag is one undo step", "h0", "h1")
    undo_redo("handle drag", "h0", "h1", "h1_u", "h1_r")

    # ---- Alt cursor over handle / empty space
    T("direct + Alt over a handle: arrow cursor (not the eyedropper)", ["alt_handle"], lambda s: (
        s["cursor_shape"] == 0, s["cursor_shape"]))
    T("direct + Alt over empty space: eyedropper cursor (bitmap)", ["alt_empty"], lambda s: (
        s["cursor_shape"] == 24, (s["cursor_shape"], s.get("tip"))))
    O("after Alt key-up over empty space (expected arrow cursor 0, canvas focus, no popup)", ["alt_up"], lambda s: {
        "cursor_shape": s["cursor_shape"], "focus": s.get("focus"), "popup": s.get("popup"), "active_window": s.get("active_window")})
    T("Alt hovering changed nothing", ["h1_r", "alt_up"], lambda a, b: (eqn(N(a), N(b), 1e-12) and a["undo"] == b["undo"],
                                                                       (a["undo"], b["undo"])))

    # ---- Alt+drag handle
    def h2c(a, b):
        p, q = N(a)[1], N(b)[1]
        d = (q[2] - p[2], q[3] - p[3])
        ok = eq1(q[:2], p[:2], 1e-12) and eq1(q[4:6], p[4:6], 1e-12) and near(d, (2.4 - 2.29, 1.1 - 1.59))
        return ok, {"before": R(p), "after": R(q), "in_delta": R(d)}
    T("Alt+drag a handle moves only that handle (other handle and anchor unchanged)", ["h1_r", "h2"], h2c)
    T("after Alt+drag the point is a cusp (no longer smooth)", ["h2"], lambda h: (not smooth(N(h)[1]), R(N(h)[1])))
    T("Alt+drag left the other anchors alone", ["h1_r", "h2"], lambda a, b: (others_same(a, b, {1}), None))
    undo_step("Alt handle drag is one undo step", "h1_r", "h2")
    O("after the Alt+drag release (expected canvas focus, no popup/menu)", ["h2"], lambda s: {
        "focus": s.get("focus"), "popup": s.get("popup"), "cursor_shape": s["cursor_shape"], "active_window": s.get("active_window")})
    undo_redo("Alt handle drag", "h1_r", "h2", "h2_u", "h2_r")

    # ---- toggle corner / smooth
    def tg(a, b, ni):
        want = toggled(N(a), ni, closed(a))
        got = N(b)[ni]
        return eq1(got, want) and others_same(a, b, {ni}), {"want": R(want), "got": R(got)}
    T("double-click interior corner n3 makes it smooth (handles along prev->next, 1/3 of each side)", ["h2_r", "t1"],
      lambda a, b: tg(a, b, 3))
    T("n3 smooth: symmetric-direction handles near (5.009,2.5)/(7.147,2.5)", ["t1"], lambda t: (
        smooth(N(t)[3]) and near(N(t)[3][2:4], (5.0089, 2.5), TOL2) and near(N(t)[3][4:6], (7.1470, 2.5), TOL2), R(N(t)[3])))
    T("double-click selects that anchor", ["t1"], lambda t: (t["node_sel"] == [[0, 3]], t["node_sel"]))
    undo_step("toggle is one undo step", "h2_r", "t1")
    undo_redo("corner->smooth toggle", "h2_r", "t1", "t1_u", "t1_r")
    T("double-click smooth n3 again makes it a corner (handles retracted)", ["t1_r", "t2"], lambda a, b: (
        corner(N(b)[3]) and eq1(N(b)[3][:2], N(a)[3][:2]) and others_same(a, b, {3}), R(N(b)[3])))
    undo_step("smooth->corner is one undo step", "t1_r", "t2")
    T("double-click open-path endpoint n0: one handle toward n1 at 1/3, in-handle stays on the anchor", ["t2", "t3"],
      lambda a, b: (tg(a, b, 0)[0] and eq1(N(b)[0][2:4], N(b)[0][:2], 1e-12) and not corner(N(b)[0]), tg(a, b, 0)[1]))
    T("endpoint handle near (1.667,4.433)", ["t3"], lambda t: (near(N(t)[0][4:6], (1.0 + 2.0 / 3, 5.5 - 3.2 / 3), TOL2), R(N(t)[0])))
    T("endpoint toggle selects n0", ["t3"], lambda t: (t["node_sel"] == [[0, 0]], t["node_sel"]))
    undo_step("endpoint toggle is one undo step", "t2", "t3")
    T("double-click endpoint again makes it a corner", ["t3", "t4"], lambda a, b: (
        corner(N(b)[0]) and eq1(N(b)[0][:2], N(a)[0][:2]) and others_same(a, b, {0}), R(N(b)[0])))
    undo_step("endpoint corner toggle is one undo step", "t3", "t4")
    T("path still open with 5 anchors after the toggles", ["t4"], lambda t: (not closed(t) and len(N(t)) == 5,
                                                                           (closed(t), len(N(t)))))

    # ---- delete
    T("click + Shift+click select the two anchors to delete (n2, n4)", ["del0"], lambda d: (
        d["node_sel"] == [[0, 2], [0, 4]], d["node_sel"]))
    T("Delete removes exactly the selected anchors (n0, n1, n3 stay where they were; v2.2 reshapes their handles)",
      ["del0", "del1"], lambda a, b: (
        len(N(b) or []) == 3 and all(abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) < 1e-9
                                     for p, q in zip(N(b), [N(a)[0], N(a)[1], N(a)[3]])) and not closed(b),
        [R(n) for n in N(b) or []]))
    T("after Delete: path still selected and in edit, anchor selection cleared, info says 3 anchors", ["del1"], lambda d: (
        d["sel"] == [1] and d["edit_id"] == 1 and d["node_sel"] == [] and "3 个锚点" in d.get("p_info", ""),
        (d["sel"], d["edit_id"], d["node_sel"], d.get("p_info"))))
    undo_step("Delete is one undo step", "del0", "del1")
    undo_redo("anchor delete", "del0", "del1", "del1_u", "del1_r")

    # ---- ellipse conversion
    T("direct: clicking the circle's outline edits it (still an ellipse, 4 anchor squares)", ["e0"], lambda e: (
        e["edit_id"] == 2 and e["sel"] == [2] and e["node_sel"] == [] and shape(e, 2)["type"] == "ellipse",
        (e["edit_id"], e["sel"], e["node_sel"], shape(e, 2) and shape(e, 2)["type"])))

    def e1c(a, b):
        orig = ell_nodes(shape(a, 2)["ellipse"])
        nb = N(b, 2)
        dx, dy = nb[0][0] - orig[0][0], nb[0][1] - orig[0][1]
        ok = closed(b, 2) and len(nb) == 4 and near((dx, dy), ELL_MOVE, TOL) and eq1(nb[0], sh(orig[0], dx, dy)) and \
            all(eq1(nb[i], orig[i]) for i in (1, 2, 3))
        return ok, {"delta": R([dx, dy]), "nodes": [R(n) for n in nb]}
    T("dragging an ellipse anchor converts it to a closed 4-node path and moves that anchor with its handles",
      ["e0", "e1"], e1c)
    T("conversion keeps fill/stroke and the path stays in edit with the dragged anchor selected", ["e0", "e1"], lambda a, b: (
        shape(b, 2)["fill"] == shape(a, 2)["fill"] and shape(b, 2)["stroke"] == shape(a, 2)["stroke"] and b["edit_id"] == 2
        and b["node_sel"] == [[0, 0]] and "4 个锚点" in b.get("p_info", ""),
        (shape(b, 2)["stroke"], b["edit_id"], b["node_sel"], b.get("p_info"))))
    T("ellipse conversion + anchor move is ONE undo step", ["e0", "e1"], lambda a, b: (
        b["undo"] == a["undo"] + 1 and b["redo"] == 0, (a["undo"], b["undo"])))
    T("one Ctrl+Z restores the original ellipse", ["e0", "e1_u"], lambda a, u: (
        shape(u, 2) is not None and shape(u, 2)["type"] == "ellipse" and eq1(shape(u, 2)["ellipse"], shape(a, 2)["ellipse"], 1e-9)
        and u["undo"] == a["undo"] and u["redo"] == 1,
        (shape(u, 2) and shape(u, 2)["type"], shape(u, 2) and R(shape(u, 2).get("ellipse", [])), u["undo"], u["redo"])))
    T("Ctrl+Y brings back the converted path", ["e1", "e1_r"], lambda a, b: (
        eqn(N(b, 2), N(a, 2)) and b["undo"] == a["undo"] and b["redo"] == 0, (b["undo"], b["redo"])))
    T("path 1 untouched by the ellipse edits", ["del1_r", "e1_r"], lambda a, b: (eqn(N(a), N(b), 1e-12), None))
