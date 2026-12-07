"""Layers panel, properties pages, keyboard routing and view navigation - all with real input.

Flow (one app session, blank 12 x 7 mm document, default style = no fill + black 0.03 mm stroke):
  click the canvas, L (ellipse) -> E1 (2,2 r1) and E2 (5,2 r1) in layer "图层 1"
  -> 新建图层 (layer "图层 2" above, current) -> E3 (8,2 r1) and E4 (2,5.5 r1) land in it
  -> tree: double-click the UNSELECTED name of E1 (does the editor open?), Esc; click it, double-click, type "pupil", Enter
  -> select E2 on the canvas; props 名称: type "pvadx" (P V A D X must not switch tools / colours), Enter;
     stroke hex: type "pvx" (no shortcuts), then "dacafe", Enter -> stroke #dacafe
  -> tree 显示 / 锁定 checkboxes of E2 (hidden / locked -> canvas click does not select it; unlocked -> it does)
  -> tree 显示 / 锁定 of layer "图层 2" (hidden / locked -> E3 not selectable, Ctrl+A skips it; drawing into the
     locked current layer shows an information box)
  -> double-click the layer name "图层 1" (OBSERVE: layers are not editable in the tree; the row collapses?)
  -> click the "图层 2" row: layer page; type 40 in 图层不透明度, rename to "iris" in 图层名, 剪切到 "图层 1 / pupil", reset
  -> right-click E2's row -> 移到图层 -> iris
  -> 上移 / 下移 with a shape selected (order inside the layer) and with a layer row selected (layer order)
  -> 删除 with the "iris" layer row: question box (OBSERVE button texts) -> N keeps it, Y deletes it
  -> Alt pressed and released alone, then P (OBSERVE: menu-bar keyboard mode / focus / tool), Esc Esc
  -> F1 help box, Enter
  -> view: hover status (mm), wheel zoom around the cursor (in and out), Shift+wheel, tilt wheel (OBSERVE),
     Ctrl+1 / Ctrl+= / Ctrl+- / Ctrl+0, Space+drag pan (cursor shapes), hand tool drag, zoom tool click / Alt+click.
Expected values are derived from eyedecal/gui.py (refresh_tree, tree_changed, show_layer_props, arrange,
delete_tree_item, eventFilter, Canvas.wheelEvent/keyPressEvent/mousePressEvent, fit_view, actual_size, update_status).
"""
import re

from edtest import mm, W

TAG = "layers"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

EMPTY = (10.5, 6.2)              # blank artboard spot, far from every shape
CHK = {"fx": 0, "dx": 19}        # tree check indicator: ~9.5 logical px right of the cell's left edge (19 physical px)
HELP_TITLE = "工具和快捷键"


# ---------------------------------------------------------------------------------------------------- plan
def ops():
    o = []

    def add(*xs):
        o.extend(xs)

    add({"op": "start"},
        {"op": "state", "name": "s0"},
        {"op": "shot", "name": "s0_layers", "region": "dock:layers"})

    # ---- 1. two unfilled ellipses into the only layer; L shortcut with the canvas focused
    add({"op": "click", "at": mm(*EMPTY)},
        {"op": "key", "key": "L"},
        {"op": "state", "name": "tool_L"},
        {"op": "drag", "from": mm(1, 1), "to": mm(3, 3)},          # E1 id 1: ellipse [2, 2, 1, 1]
        {"op": "drag", "from": mm(4, 1), "to": mm(6, 3)},          # E2 id 2: ellipse [5, 2, 1, 1]
        {"op": "state", "name": "two"})

    # ---- 2. 新建图层: inserted above the current layer and made current; new shapes go into it
    add({"op": "click", "at": W("btn:layers:新建图层"), "after": 400},
        {"op": "state", "name": "newlayer"},
        {"op": "drag", "from": mm(7, 1), "to": mm(9, 3)},          # E3 id 3: [8, 2, 1, 1]  -> layer index 1
        {"op": "drag", "from": mm(1, 4.5), "to": mm(3, 6.5)},      # E4 id 4: [2, 5.5, 1, 1] -> layer index 1
        {"op": "state", "name": "drawn"},
        {"op": "shot", "name": "tree_columns", "region": "dock:layers"},
        {"op": "click", "at": W("tool:select")},
        {"op": "state", "name": "select_tool"})

    # ---- 3. rename E1 in the tree (first: double-click on a row that is not selected yet)
    add({"op": "click", "at": W("tree:S1:c0"), "double": True, "after": 600},
        {"op": "state", "name": "dbl_unsel"},
        {"op": "key", "key": "ESC", "after": 300},                 # cancels the editor if it did open
        {"op": "click", "at": W("tree:S1:c0"), "after": 800},     # make sure it is selected; wait > double-click time
        {"op": "click", "at": W("tree:S1:c0"), "double": True, "after": 600},
        {"op": "state", "name": "tree_edit"},
        {"op": "key", "key": "END"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "pupil"},                           # p = pen, i = eyedropper, l = ellipse shortcuts
        {"op": "state", "name": "tree_typed"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "tree_renamed"},
        {"op": "shot", "name": "tree_renamed", "region": "dock:layers"})

    # ---- 4. letters typed into the props name box and the stroke hex box must not trigger tool/colour shortcuts
    add({"op": "click", "at": mm(4, 2)},                           # left point of E2's outline
        {"op": "state", "name": "sel2"},
        {"op": "click", "at": W("p_name")},
        {"op": "key", "key": "END"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "pvadx"},
        {"op": "state", "name": "name_typed"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "name_done"},
        {"op": "click", "at": W("p_stroke_hex")},
        {"op": "key", "key": "END"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "pvx"},
        {"op": "state", "name": "hex_letters"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "dacafe"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "hex_done"})

    # ---- 5. tree 显示 / 锁定 checkboxes of a shape (E2)
    add({"op": "click", "at": W("tree:S2:c3", **CHK)},
        {"op": "state", "name": "s2_hidden"},
        {"op": "shot", "name": "s2_hidden", "region": "canvas"},
        {"op": "click", "at": mm(4, 2)},
        {"op": "state", "name": "s2_hidden_click"},
        {"op": "click", "at": W("tree:S2:c3", **CHK)},
        {"op": "state", "name": "s2_shown"},
        {"op": "click", "at": W("tree:S2:c4", **CHK)},
        {"op": "state", "name": "s2_locked"},
        {"op": "click", "at": mm(4, 2)},
        {"op": "state", "name": "s2_locked_click"},
        {"op": "click", "at": W("tree:S2:c4", **CHK)},
        {"op": "state", "name": "s2_unlocked"},
        {"op": "click", "at": mm(4, 2)},
        {"op": "state", "name": "s2_click_ok"})

    # ---- 6. tree 显示 / 锁定 checkboxes of a layer ("图层 2", index 1, holds E3 and E4)
    add({"op": "click", "at": W("tree:L1:c3", **CHK)},
        {"op": "state", "name": "L1_hidden"},
        {"op": "shot", "name": "L1_hidden", "region": "canvas"},
        {"op": "click", "at": mm(7, 2)},                           # left point of E3's outline
        {"op": "state", "name": "L1_hidden_click"},
        {"op": "click", "at": W("tree:L1:c3", **CHK)},
        {"op": "click", "at": W("tree:L1:c4", **CHK)},
        {"op": "state", "name": "L1_locked"},
        {"op": "click", "at": mm(7, 2)},
        {"op": "state", "name": "L1_locked_click"},
        {"op": "key", "key": "A", "mods": "ctrl"},
        {"op": "state", "name": "L1_locked_all"},
        {"op": "key", "key": "ESC"},
        {"op": "click", "at": W("tree:L1:c0"), "after": 400},     # locked layer becomes the current layer
        {"op": "state", "name": "L1_row_locked"},
        {"op": "click", "at": W("tool:ellipse")},
        {"op": "click", "at": mm(10, 5.5), "after": 900},          # press_ellipse -> information box
        {"op": "state", "name": "locked_draw"},
        {"op": "shot", "name": "locked_draw", "region": "dlg"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "locked_draw_closed"},
        {"op": "click", "at": W("tool:select")},
        {"op": "click", "at": W("tree:L1:c4", **CHK)},
        {"op": "state", "name": "L1_unlocked"})

    # ---- 7. layer rows: double-click a layer name (observe), layer page: opacity typing, rename, clip combo
    add({"op": "click", "at": W("tree:L0:c0"), "double": True, "after": 600},
        {"op": "state", "name": "dbl_layer"},
        {"op": "key", "key": "ESC", "after": 300},
        {"op": "click", "at": W("tree:L1:c0"), "after": 400},
        {"op": "state", "name": "layer_page"},
        {"op": "shot", "name": "layer_page", "region": "dock:props"},
        {"op": "click", "at": W("l_opacity", fx=0.3)},
        {"op": "key", "key": "END"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "40"},
        {"op": "key", "key": "ENTER", "after": 900},
        {"op": "state", "name": "l_opacity"},
        {"op": "click", "at": W("l_name")},
        {"op": "key", "key": "END"},
        {"op": "key", "key": "HOME", "mods": "shift"},
        {"op": "type", "text": "iris"},                            # i = eyedropper shortcut
        {"op": "state", "name": "l_name_typed"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "l_name_done"},
        {"op": "click", "at": W("l_clip"), "after": 600},
        {"op": "state", "name": "clip_popup"},
        {"op": "click", "at": W("popup:图层 1 / pupil"), "after": 500},
        {"op": "state", "name": "clip"},
        {"op": "shot", "name": "clip_canvas", "region": "canvas"},
        {"op": "shot", "name": "clip_layers", "region": "dock:layers"},
        {"op": "click", "at": W("l_clip"), "after": 600},
        {"op": "click", "at": W("popup:（不剪切）"), "after": 500},
        {"op": "state", "name": "unclip"})

    # ---- 8. right-click a shape row -> 移到图层 -> iris
    add({"op": "click", "at": W("tree:S2:c0"), "right": True, "after": 700},
        {"op": "state", "name": "ctx"},
        {"op": "click", "at": W("popup:移到图层"), "after": 700},
        {"op": "state", "name": "ctx_sub"},
        {"op": "shot", "name": "ctx_sub", "region": "window"},
        {"op": "click", "at": W("popup:iris"), "after": 500},
        {"op": "state", "name": "moved"})

    # ---- 9. 上移 / 下移: a selected shape moves inside its layer; a selected layer row moves the layer
    add({"op": "click", "at": mm(7, 2)},
        {"op": "state", "name": "sel3"},
        {"op": "click", "at": W("btn:layers:上移")},
        {"op": "state", "name": "shape_up"},
        {"op": "click", "at": W("btn:layers:下移")},
        {"op": "state", "name": "shape_down"},
        {"op": "click", "at": W("tree:L0:c0"), "after": 400},
        {"op": "state", "name": "L0_row"},
        {"op": "click", "at": W("btn:layers:上移")},
        {"op": "state", "name": "layer_up"},
        {"op": "click", "at": W("btn:layers:下移")},
        {"op": "state", "name": "layer_down"},
        {"op": "shot", "name": "layer_down", "region": "dock:layers"})

    # ---- 10. 删除 a layer that holds shapes asks first (N keeps, Y deletes); mnemonic keys work for EN and ZH buttons
    add({"op": "click", "at": W("tree:L1:c0"), "after": 400},
        {"op": "state", "name": "del_target"},
        {"op": "click", "at": W("btn:layers:删除"), "after": 900},
        {"op": "state", "name": "del_q"},
        {"op": "shot", "name": "del_q", "region": "dlg"},
        {"op": "key", "key": "N", "after": 600},
        {"op": "key", "key": "ESC", "after": 300},                 # fallback only; a no-op once the box has closed
        {"op": "state", "name": "del_no"},
        {"op": "click", "at": W("btn:layers:删除"), "after": 900},
        {"op": "state", "name": "del_q2"},
        {"op": "key", "key": "Y", "after": 700},
        {"op": "state", "name": "del_yes"},
        {"op": "shot", "name": "del_yes", "region": "window"})

    # ---- 11. Alt pressed and released alone, then P
    add({"op": "click", "at": mm(*EMPTY)},
        {"op": "state", "name": "pre_alt"},
        {"op": "key", "key": "ALT", "after": 600},
        {"op": "state", "name": "alt"},
        {"op": "windows", "label": "after_alt"},
        {"op": "shot", "name": "alt_menubar", "region": "window"},
        {"op": "key", "key": "P", "after": 500},
        {"op": "state", "name": "alt_p"},
        {"op": "key", "key": "ESC", "after": 400},
        {"op": "state", "name": "alt_esc"},
        {"op": "key", "key": "ESC", "after": 300},
        {"op": "click", "at": W("tool:select")},
        {"op": "click", "at": mm(*EMPTY)},
        {"op": "state", "name": "post_alt"})

    # ---- 12. F1 help box
    add({"op": "key", "key": "F1", "after": 900},
        {"op": "state", "name": "help"},
        {"op": "shot", "name": "help", "region": "dlg"},
        {"op": "key", "key": "ENTER", "after": 500},
        {"op": "state", "name": "help_closed"})

    # ---- 13. view navigation
    add({"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "hover", "at": mm(3.25, 2.75), "ms": 400},
        {"op": "state", "name": "hover_status"},
        # wheel zooms around the cursor
        {"op": "wheel", "at": mm(9, 5), "delta": 120},
        {"op": "state", "name": "w_in"},
        {"op": "shot", "name": "w_in", "region": "canvas", "cursor": True},
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "state", "name": "w_fit2"},
        {"op": "wheel", "at": mm(3, 2), "delta": -120},
        {"op": "state", "name": "w_out"},
        # Shift+wheel scrolls horizontally; tilt wheel observed
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "state", "name": "h_fit"},
        {"op": "wheel", "at": W("canvas"), "delta": -120, "repeat": 2, "mods": "shift"},
        {"op": "state", "name": "h_scroll"},
        {"op": "wheel", "at": W("canvas"), "delta": 120, "horizontal": True},
        {"op": "state", "name": "h_tilt"},
        # keyboard zoom
        {"op": "key", "key": "1", "mods": "ctrl"},
        {"op": "state", "name": "k_actual"},
        {"op": "key", "key": "EQUALS", "mods": "ctrl"},
        {"op": "state", "name": "k_in"},
        {"op": "key", "key": "MINUS", "mods": "ctrl"},
        {"op": "state", "name": "k_out"},
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "state", "name": "k_fit"},
        # Space + drag pans (canvas focused first: Space on a focused push button would click it)
        {"op": "click", "at": mm(*EMPTY)},
        {"op": "keydown", "key": "SPACE"},
        {"op": "state", "name": "space_down"},
        {"op": "press", "at": mm(6, 3.5)},
        {"op": "glide", "to": mm(8, 4.5)},                         # resolved before the pan starts
        {"op": "state", "name": "space_drag"},
        {"op": "shot", "name": "space_drag", "region": "canvas", "cursor": True},
        {"op": "release"},
        {"op": "keyup", "key": "SPACE"},
        {"op": "state", "name": "space_pan"},
        # hand tool drag
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "click", "at": W("tool:hand")},
        {"op": "hover", "at": mm(6, 3.5), "ms": 300},
        {"op": "state", "name": "hand"},
        {"op": "shot", "name": "hand_cursor", "region": "canvas", "cursor": True},
        {"op": "drag", "from": mm(6, 3.5), "to": mm(4.5, 2.5)},
        {"op": "state", "name": "hand_pan"},
        # zoom tool: click zooms in, Alt+click zooms out
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "key", "key": "Z"},
        {"op": "state", "name": "zt_pre"},
        {"op": "click", "at": mm(9, 2)},
        {"op": "state", "name": "zt_in"},
        {"op": "click", "at": W("canvas"), "mods": "alt"},
        {"op": "state", "name": "zt_out"},
        {"op": "shot", "name": "zt_out", "region": "canvas", "cursor": True},
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "key", "key": "V"},
        {"op": "state", "name": "final"},
        {"op": "kill"})
    return o


# ---------------------------------------------------------------------------------------------------- helpers
def _get(d, *path, default=None):
    cur = d
    for k in path:
        if cur is None:
            return default
        try:
            cur = cur[k]
        except (KeyError, IndexError, TypeError):
            return default
    return default if cur is None else cur


def _layers(st):
    v = _get(st, "doc", "layers")
    return v if isinstance(v, list) else []


def _lnames(st):
    return [L.get("name") for L in _layers(st)]


def _ids(st, li):
    Ls = _layers(st)
    if 0 <= li < len(Ls):
        return [s.get("id") for s in Ls[li].get("shapes", [])]
    return None


def _all(st):
    return [s for L in _layers(st) for s in L.get("shapes", [])]


def _shape(st, sid):
    for s in _all(st):
        if s.get("id") == sid:
            return s
    return None


def _row(st, kind, v):
    for t in _get(st, "tree") or []:
        if list(t.get("key") or []) == [kind, v]:
            return t
    return None


def _keys(st):
    return [list(t.get("key") or []) for t in (_get(st, "tree") or [])]


def _sel(st):
    return _get(st, "sel")


def _near(a, b, tol=0.05):
    return a is not None and b is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _vp(st):
    vp = _get(st, "view", "vp")
    dpr = _get(st, "view", "dpr") or 1.0
    return (vp[2] - vp[0]) / dpr, (vp[3] - vp[1]) / dpr


def _map(st, x, y):
    """Artboard mm -> viewport logical px with the state's viewportTransform."""
    m = _get(st, "view", "m")
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _unmap(st, px, py):
    m = _get(st, "view", "m")
    return (px - m[4]) / m[0], (py - m[5]) / m[3]


def _ratio(a, b):
    return _get(a, "zoom") / _get(b, "zoom")


def _dxy(a, b):
    ma, mb = _get(a, "view", "m"), _get(b, "view", "m")
    return mb[4] - ma[4], mb[5] - ma[5]


def _fit(st):
    """(ok, evidence): view equals fit_view(): fitInView of the artboard grown by 12 % / 16 %, 2 px margin, centred.
    fitInView measures the viewport before the (queued) scroll-bar show/hide, so coming from a zoom where the scene
    had no scroll bars (Ctrl+1) the scale is up to ~2 % larger and the centre up to ~half a scroll bar (≈9 px) off."""
    wd, ht = _get(st, "doc", "width"), _get(st, "doc", "height")
    w, h = _vp(st)
    s = min((w - 4) / (1.12 * wd), (h - 4) / (1.16 * ht))
    cx, cy = _map(st, wd / 2, ht / 2)
    z = _get(st, "zoom")
    ok = 0.995 <= z / s <= 1.03 and abs(cx - w / 2) <= 12 and abs(cy - h / 2) <= 12
    return ok, {"zoom": round(z, 3), "expected": round(s, 3), "centre_px": [round(cx, 1), round(cy, 1)],
                "vp_centre": [round(w / 2, 1), round(h / 2, 1)]}


def _pos_mm(st):
    m = re.search(r"X\s*(-?[\d.]+)\s*mm\s+Y\s*(-?[\d.]+)\s*mm", _get(st, "pos") or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def _modal_text(st):
    md = _get(st, "modal") or {}
    return " | ".join([md.get("title") or ""] + list(md.get("texts") or []))


def _popup_keys(st):
    return sorted(k for k in (_get(st, "widgets") or {}) if k.startswith("popup:"))


def _ell(st, sid):
    s = _shape(st, sid)
    return s.get("ellipse") if s else None


def _plain_stroke(s, col="#000000"):
    st = (s or {}).get("stroke") or {}
    return (s or {}).get("fill", {}).get("type") == "none" and st.get("color") == col and abs(st.get("width", 0) - 0.03) < 1e-6


def _mk(ck):
    def C(msg, cond, ev=None):
        try:
            ok = bool(cond())
        except Exception as e:      # missing / malformed state -> a failed check, never a crash
            ok, ev = False, ("unreadable state: %r" % (e,))
        try:
            evv = ev() if callable(ev) else ev
        except Exception as e:
            evv = "evidence error: %r" % (e,)
        ck(ok, msg, evv)

    def O(msg, st, val):
        try:
            v = val() if callable(val) else val
        except Exception as e:
            v = "unreadable: %r" % (e,)
        ck(st is not None, "OBSERVE: %s -> %s" % (msg, v), v)
    return C, O


# ---------------------------------------------------------------------------------------------------- checks
def check(r, ck):
    C, O = _mk(ck)
    S = r.s

    # ---- start
    s0 = S("s0")
    C("start: exactly one layer row: 图层 1 | 图层·0 | 100% | shown | unlocked",
      lambda: len(_get(s0, "tree")) == 1 and _get(s0, "tree")[0]["cols"] == ["图层 1", "图层·0", "100%", "", ""]
      and _get(s0, "tree")[0]["vis"] and not _get(s0, "tree")[0]["lock"], lambda: _get(s0, "tree"))
    C("start: the layer tree has 5 visible columns (header text 名称/类型/不透明/显示/锁定 only in shot s0_layers)",
      lambda: all(("tree:L0:c%d" % c) in _get(s0, "widgets") for c in range(5)),
      lambda: sorted(k for k in (_get(s0, "widgets") or {}) if k.startswith("tree:")))
    C("start: select tool, default style (no fill, black 0.03 mm stroke), current layer 0",
      lambda: _get(s0, "tool") == "select" and _get(s0, "style", "fill", "type") == "none"
      and _get(s0, "style", "stroke", "color") == "#000000" and abs(_get(s0, "style", "stroke", "width") - 0.03) < 1e-9
      and _get(s0, "cur_layer") == 0, lambda: (_get(s0, "tool"), _get(s0, "style"), _get(s0, "cur_layer")))
    C("start: view is fitted to the artboard", lambda: _fit(s0)[0], lambda: _fit(s0)[1])

    # ---- 1. two ellipses
    t = S("tool_L")
    C("L with the canvas focused selects the ellipse tool", lambda: _get(t, "tool") == "ellipse",
      lambda: (_get(t, "tool"), _get(t, "focus")))
    two = S("two")
    C("two ellipses land in layer 0 (ids 1, 2) with the default style", lambda: _ids(two, 0) == [1, 2]
      and _plain_stroke(_shape(two, 1)) and _plain_stroke(_shape(two, 2)), lambda: [(_s.get("id"), _s.get("fill"), _s.get("stroke")) for _s in _all(two)])
    C("ellipse geometry from the drags: E1 [2,2,1,1], E2 [5,2,1,1]",
      lambda: _near(_ell(two, 1), [2, 2, 1, 1]) and _near(_ell(two, 2), [5, 2, 1, 1]), lambda: (_ell(two, 1), _ell(two, 2)))
    C("tree: layer row then its shapes topmost first (S2, S1)", lambda: _keys(two) == [["layer", 0], ["shape", 2], ["shape", 1]],
      lambda: _keys(two))
    C("tree: layer row type column counts its shapes (图层·2)", lambda: _row(two, "layer", 0)["cols"][1] == "图层·2",
      lambda: _row(two, "layer", 0))
    C("tree: shape rows show 矢量椭圆 and 100%", lambda: all(_row(two, "shape", i)["cols"][1:3] == ["矢量椭圆", "100%"]
                                                     for i in (1, 2)), lambda: [_row(two, "shape", i) for i in (1, 2)])

    # ---- 2. new layer, new shapes go to it
    nl = S("newlayer")
    C("新建图层 adds 图层 2 above (index 1), empty", lambda: _lnames(nl) == ["图层 1", "图层 2"] and _ids(nl, 1) == [],
      lambda: (_lnames(nl), _ids(nl, 1)))
    C("新建图层 makes the new layer current and clears the selection", lambda: _get(nl, "cur_layer") == 1 and _sel(nl) == [],
      lambda: (_get(nl, "cur_layer"), _sel(nl)))
    C("tree: the new layer is the top row: 图层 2 | 图层·0 | 100%",
      lambda: _keys(nl)[0] == ["layer", 1] and _row(nl, "layer", 1)["cols"][:3] == ["图层 2", "图层·0", "100%"],
      lambda: (_keys(nl), _row(nl, "layer", 1)))
    C("props title names the current layer (当前图层：图层 2)", lambda: "当前图层：图层 2" in _get(nl, "p_title"),
      lambda: _get(nl, "p_title"))
    dr = S("drawn")
    C("new shapes go into the current layer: layer 1 = [3, 4], layer 0 = [1, 2]",
      lambda: _ids(dr, 1) == [3, 4] and _ids(dr, 0) == [1, 2], lambda: (_ids(dr, 0), _ids(dr, 1)))
    C("ellipse geometry: E3 [8,2,1,1], E4 [2,5.5,1,1]", lambda: _near(_ell(dr, 3), [8, 2, 1, 1]) and _near(_ell(dr, 4), [2, 5.5, 1, 1]),
      lambda: (_ell(dr, 3), _ell(dr, 4)))
    C("tree order: 图层 2 (S4, S3) above 图层 1 (S2, S1)",
      lambda: _keys(dr) == [["layer", 1], ["shape", 4], ["shape", 3], ["layer", 0], ["shape", 2], ["shape", 1]], lambda: _keys(dr))
    C("tree: every shape row says 矢量 and a percentage",
      lambda: all("矢量" in t_["cols"][1] and re.fullmatch(r"\d+%", t_["cols"][2]) for t_ in _get(dr, "tree") if t_["key"][0] == "shape"),
      lambda: [t_["cols"] for t_ in _get(dr, "tree")])
    C("tree: shape name tooltip describes it (矢量椭圆 …)", lambda: "矢量椭圆" in _row(dr, "shape", 3)["tip"],
      lambda: _row(dr, "shape", 3).get("tip"))
    C("select tool button works", lambda: _get(S("select_tool"), "tool") == "select", lambda: _get(S("select_tool"), "tool"))

    # ---- 3. tree rename
    du = S("dbl_unsel")
    C("APP? double-click on an UNSELECTED shape name opens the inline editor (first click rebuilds the tree)",
      lambda: "LineEdit" in str(_get(du, "focus")), lambda: {"focus": _get(du, "focus"), "sel": _sel(du)})
    te = S("tree_edit")
    C("double-click on the selected shape name opens the inline editor", lambda: "LineEdit" in str(_get(te, "focus")),
      lambda: _get(te, "focus"))
    tt = S("tree_typed")
    C("typing 'pupil' in the tree editor does not switch tools (P/I/L)", lambda: _get(tt, "tool") == "select"
      and "LineEdit" in str(_get(tt, "focus")), lambda: (_get(tt, "tool"), _get(tt, "focus")))
    tr = S("tree_renamed")
    C("Enter renames the shape: E1 name 'pupil' in doc and tree", lambda: _shape(tr, 1)["name"] == "pupil"
      and _row(tr, "shape", 1)["cols"][0] == "pupil", lambda: (_shape(tr, 1) or {}).get("name"))
    C("tool still select after the tree rename", lambda: _get(tr, "tool") == "select", lambda: _get(tr, "tool"))

    # ---- 4. props name / hex typing
    s2 = S("sel2")
    C("clicking E2's outline selects it; shape page with its name", lambda: _sel(s2) == [2] and _get(s2, "page") == 0
      and _get(s2, "props", "name") == "椭圆 2" and _get(s2, "props", "name_enabled"),
      lambda: (_sel(s2), _get(s2, "page"), _get(s2, "props", "name")))
    nt = S("name_typed")
    C("typing 'pvadx' in 名称: text arrives in the box, tool stays select",
      lambda: _get(nt, "props", "name") == "pvadx" and _get(nt, "tool") == "select" and _get(nt, "focus") == "p_name",
      lambda: (_get(nt, "props", "name"), _get(nt, "tool"), _get(nt, "focus")))
    C("typing 'pvadx' in 名称: D (default colours) / X (swap) not applied to style or E2",
      lambda: _get(nt, "style", "fill", "type") == "none" and _get(nt, "style", "stroke", "color") == "#000000"
      and _plain_stroke(_shape(nt, 2)), lambda: (_get(nt, "style"), (_shape(nt, 2) or {}).get("fill")))
    nd = S("name_done")
    C("Enter in 名称 renames E2 to 'pvadx' (doc + tree), style untouched", lambda: _shape(nd, 2)["name"] == "pvadx"
      and _row(nd, "shape", 2)["cols"][0] == "pvadx" and _plain_stroke(_shape(nd, 2)) and _get(nd, "tool") == "select",
      lambda: (_shape(nd, 2), _get(nd, "tool")))
    hl = S("hex_letters")
    C("typing 'pvx' in the stroke hex box: text arrives, tool stays select",
      lambda: _get(hl, "props", "stroke_hex") == "pvx" and _get(hl, "tool") == "select" and _get(hl, "focus") == "p_stroke_hex",
      lambda: (_get(hl, "props", "stroke_hex"), _get(hl, "tool"), _get(hl, "focus")))
    C("typing 'pvx' in the hex box: no X swap (style + E2 still no fill / black stroke)",
      lambda: _get(hl, "style", "fill", "type") == "none" and _get(hl, "style", "stroke", "color") == "#000000"
      and _plain_stroke(_shape(hl, 2)), lambda: (_get(hl, "style"), _shape(hl, 2)))
    hd = S("hex_done")
    C("hex 'dacafe' + Enter: E2 stroke #dacafe 0.03 mm, fill still none (no D default)",
      lambda: _plain_stroke(_shape(hd, 2), "#dacafe"), lambda: _shape(hd, 2))
    C("tool still select after typing in the hex box", lambda: _get(hd, "tool") == "select", lambda: _get(hd, "tool"))

    # ---- 5. shape show / lock checkboxes
    a = S("s2_hidden")
    C("显示 checkbox hides E2 (doc + tree) and drops it from the selection",
      lambda: _shape(a, 2)["visible"] is False and _row(a, "shape", 2)["vis"] is False and 2 not in _sel(a),
      lambda: ((_shape(a, 2) or {}).get("visible"), (_row(a, "shape", 2) or {}).get("vis"), _sel(a)))
    a = S("s2_hidden_click")
    C("hidden E2 cannot be selected on the canvas", lambda: _sel(a) == [], lambda: _sel(a))
    a = S("s2_shown")
    C("显示 checkbox shows E2 again", lambda: _shape(a, 2)["visible"] is True and _row(a, "shape", 2)["vis"] is True,
      lambda: (_shape(a, 2) or {}).get("visible"))
    a = S("s2_locked")
    C("锁定 checkbox locks E2 (doc + tree)", lambda: _shape(a, 2)["locked"] is True and _row(a, "shape", 2)["lock"] is True,
      lambda: ((_shape(a, 2) or {}).get("locked"), (_row(a, "shape", 2) or {}).get("lock")))
    a = S("s2_locked_click")
    C("locked E2 cannot be selected on the canvas", lambda: 2 not in _sel(a), lambda: _sel(a))
    a = S("s2_unlocked")
    C("锁定 checkbox unlocks E2", lambda: _shape(a, 2)["locked"] is False and _row(a, "shape", 2)["lock"] is False,
      lambda: (_shape(a, 2) or {}).get("locked"))
    a = S("s2_click_ok")
    C("control: the same canvas click selects the unlocked, visible E2", lambda: _sel(a) == [2], lambda: _sel(a))

    # ---- 6. layer show / lock checkboxes
    a = S("L1_hidden")
    C("layer 显示 checkbox hides 图层 2 (doc + tree); its shapes keep visible=True",
      lambda: _layers(a)[1]["visible"] is False and _row(a, "layer", 1)["vis"] is False
      and _shape(a, 3)["visible"] is True and _shape(a, 4)["visible"] is True,
      lambda: (_layers(a)[1].get("visible"), (_row(a, "layer", 1) or {}).get("vis")))
    a = S("L1_hidden_click")
    C("shape in a hidden layer cannot be selected on the canvas", lambda: _sel(a) == [], lambda: _sel(a))
    a = S("L1_locked")
    C("layer 锁定 checkbox locks 图层 2 (doc + tree) after showing it again",
      lambda: _layers(a)[1]["locked"] is True and _layers(a)[1]["visible"] is True and _row(a, "layer", 1)["lock"] is True
      and _row(a, "layer", 1)["vis"] is True, lambda: {k: _layers(a)[1].get(k) for k in ("visible", "locked")})
    a = S("L1_locked_click")
    C("shape in a locked layer cannot be selected on the canvas", lambda: _sel(a) == [], lambda: _sel(a))
    a = S("L1_locked_all")
    C("Ctrl+A selects only editable shapes (skips the locked layer)", lambda: sorted(_sel(a)) == [1, 2], lambda: _sel(a))
    a = S("L1_row_locked")
    C("clicking a layer row shows the layer page and makes it current", lambda: _get(a, "page") == 1 and _get(a, "cur_layer") == 1,
      lambda: (_get(a, "page"), _get(a, "cur_layer"), _get(a, "p_title")))
    a = S("locked_draw")
    C("ellipse tool in a locked current layer shows the '隐藏或锁定' information box",
      lambda: _get(a, "modal") is not None and "隐藏或锁定" in _modal_text(a), lambda: _get(a, "modal"))
    O("information box buttons (EN 'OK' vs ZH '确定')", a, lambda: _get(a, "modal", "buttons"))
    a = S("locked_draw_closed")
    C("Enter closes the box; nothing was drawn into the locked layer",
      lambda: _get(a, "modal") is None and len(_all(a)) == 4 and _ids(a, 1) == [3, 4], lambda: (_get(a, "modal"), _ids(a, 1)))
    a = S("L1_unlocked")
    C("layer 锁定 checkbox unlocks 图层 2", lambda: _layers(a)[1]["locked"] is False and _row(a, "layer", 1)["lock"] is False,
      lambda: _layers(a)[1].get("locked"))

    # ---- 7. layer page
    a = S("dbl_layer")
    O("double-click a LAYER name in the tree (使用说明 7.1 says names rename by double-click; layer items are not "
      "editable in code) - focus / editor", a, lambda: _get(a, "focus"))
    O("double-click a layer name collapsed its children (tree:S1 row gone)", a,
      lambda: "tree:S1" not in (_get(a, "widgets") or {}))
    a = S("layer_page")
    C("layer page: title 图层：图层 2, 2 shapes, opacity 100, clip （不剪切）",
      lambda: _get(a, "page") == 1 and _get(a, "p_title") == "图层：图层 2" and "2 个形状" in _get(a, "p_info")
      and _get(a, "props", "l_opacity") == 100 and _get(a, "props", "l_clip") == "（不剪切）" and _get(a, "cur_layer") == 1,
      lambda: (_get(a, "page"), _get(a, "p_title"), _get(a, "p_info"), _get(a, "props", "l_opacity"), _get(a, "props", "l_clip")))
    a = S("l_opacity")
    C("typing 40 + Enter in 图层不透明度 sets the layer opacity (doc 40, tree 40%, spin 40)",
      lambda: abs(_layers(a)[1]["opacity"] - 40) < 1e-6 and _row(a, "layer", 1)["cols"][2] == "40%"
      and _get(a, "props", "l_opacity") == 40 and _get(a, "page") == 1,
      lambda: (_layers(a)[1].get("opacity"), (_row(a, "layer", 1) or {}).get("cols"), _get(a, "props", "l_opacity")))
    a = S("l_name_typed")
    C("typing 'iris' in 图层名 does not switch tools (I)", lambda: _get(a, "tool") == "select" and _get(a, "focus") == "l_name",
      lambda: (_get(a, "tool"), _get(a, "focus")))
    a = S("l_name_done")
    C("Enter in 图层名 renames the layer to iris (doc, tree, page title)",
      lambda: _lnames(a)[1] == "iris" and _row(a, "layer", 1)["cols"][0] == "iris" and _get(a, "p_title") == "图层：iris",
      lambda: (_lnames(a), (_row(a, "layer", 1) or {}).get("cols"), _get(a, "p_title")))
    a = S("clip_popup")
    C("剪切到 list: （不剪切） + shapes of OTHER layers only",
      lambda: {"popup:（不剪切）", "popup:图层 1 / pupil", "popup:图层 1 / pvadx"} <= set(_popup_keys(a))
      and not any(k.startswith("popup:iris / ") for k in _popup_keys(a)), lambda: _popup_keys(a))
    a = S("clip")
    C("choosing 图层 1 / pupil clips iris to E1 (doc clip=1, tree name suffix, combo text, page kept)",
      lambda: _layers(a)[1]["clip"] == 1 and _row(a, "layer", 1)["cols"][0] == "iris（剪切到 pupil）"
      and _get(a, "props", "l_clip") == "图层 1 / pupil" and _get(a, "page") == 1,
      lambda: (_layers(a)[1].get("clip"), (_row(a, "layer", 1) or {}).get("cols"), _get(a, "props", "l_clip"), _get(a, "page")))
    a = S("unclip")
    C("choosing （不剪切） removes the clip", lambda: _layers(a)[1]["clip"] is None and _row(a, "layer", 1)["cols"][0] == "iris",
      lambda: (_layers(a)[1].get("clip"), (_row(a, "layer", 1) or {}).get("cols")))

    # ---- 8. move to layer
    a = S("ctx")
    C("right-click a shape row: menu 移到图层 / 复制 / 删除 and the shape is selected",
      lambda: _get(a, "popup", "items") == ["移到图层", "复制", "删除"] and _sel(a) == [2], lambda: (_get(a, "popup"), _sel(a)))
    a = S("ctx_sub")
    C("移到图层 submenu lists the layers top first (iris, 图层 1)", lambda: _get(a, "popup", "items") == ["iris", "图层 1"],
      lambda: _get(a, "popup"))
    a = S("moved")
    C("移到图层 -> iris moves E2 on top of iris: iris=[3,4,2], 图层 1=[1]; iris current",
      lambda: _ids(a, 1) == [3, 4, 2] and _ids(a, 0) == [1] and _get(a, "cur_layer") == 1,
      lambda: (_ids(a, 0), _ids(a, 1), _get(a, "cur_layer")))
    C("tree after the move: iris (S2, S4, S3) above 图层 1 (S1)",
      lambda: _keys(a) == [["layer", 1], ["shape", 2], ["shape", 4], ["shape", 3], ["layer", 0], ["shape", 1]], lambda: _keys(a))

    # ---- 9. up / down
    a = S("sel3")
    C("canvas click selects E3", lambda: _sel(a) == [3], lambda: _sel(a))
    a = S("shape_up")
    C("上移 with E3 selected: iris order [4, 3, 2]", lambda: _ids(a, 1) == [4, 3, 2], lambda: _ids(a, 1))
    a = S("shape_down")
    C("下移 with E3 selected: iris order back to [3, 4, 2]", lambda: _ids(a, 1) == [3, 4, 2], lambda: _ids(a, 1))
    a = S("L0_row")
    C("clicking the 图层 1 row: layer page, current layer 0, no shape selected",
      lambda: _get(a, "page") == 1 and _get(a, "cur_layer") == 0 and _sel(a) == [],
      lambda: (_get(a, "page"), _get(a, "cur_layer"), _sel(a)))
    a = S("layer_up")
    C("上移 with a layer row: layers swap to [iris, 图层 1], the moved layer stays current",
      lambda: _lnames(a) == ["iris", "图层 1"] and _get(a, "cur_layer") == 1 and _ids(a, 1) == [1],
      lambda: (_lnames(a), _get(a, "cur_layer")))
    a = S("layer_down")
    C("下移 with a layer: back to [图层 1, iris], current 0", lambda: _lnames(a) == ["图层 1", "iris"] and _get(a, "cur_layer") == 0
      and _ids(a, 1) == [3, 4, 2], lambda: (_lnames(a), _get(a, "cur_layer")))

    # ---- 10. delete layer
    a = S("del_target")
    C("iris row selected: layer page, current layer 1", lambda: _get(a, "page") == 1 and _get(a, "cur_layer") == 1,
      lambda: (_get(a, "page"), _get(a, "cur_layer")))
    a = S("del_q")
    C("删除 on a layer with 3 shapes asks '删除图层“iris”和里面的 3 个形状？'",
      lambda: _get(a, "modal") is not None and "删除图层“iris”和里面的 3 个形状？" in _modal_text(a), lambda: _get(a, "modal"))
    O("delete-layer question buttons (EN Yes/No vs ZH 是/否) and title", a,
      lambda: {"buttons": _get(a, "modal", "buttons"), "title": _get(a, "modal", "title"), "class": _get(a, "modal", "class")})
    a = S("del_no")
    C("N (No) keeps the layer", lambda: _get(a, "modal") is None and _lnames(a) == ["图层 1", "iris"] and _ids(a, 1) == [3, 4, 2],
      lambda: (_get(a, "modal"), _lnames(a)))
    a = S("del_q2")
    C("删除 again asks again", lambda: _get(a, "modal") is not None, lambda: _get(a, "modal"))
    a = S("del_yes")
    C("Y (Yes) deletes iris and its shapes; 图层 1 with E1 stays current",
      lambda: _get(a, "modal") is None and _lnames(a) == ["图层 1"] and _ids(a, 0) == [1] and _get(a, "cur_layer") == 0,
      lambda: (_get(a, "modal"), _lnames(a), _ids(a, 0), _get(a, "cur_layer")))

    # ---- 11. Alt alone
    a = S("pre_alt")
    C("before Alt: canvas focused, select tool", lambda: _get(a, "focus") == "view" and _get(a, "tool") == "select",
      lambda: (_get(a, "focus"), _get(a, "tool")))
    a = S("alt")
    O("after Alt pressed+released alone: focus / popup / active window (Qt menu-bar keyboard mode would focus QMenuBar)", a,
      lambda: {"focus": _get(a, "focus"), "popup": _get(a, "popup"), "active": _get(a, "active_window"), "tool": _get(a, "tool")})
    a = S("alt_p")
    O("then P: tool / focus (does the menu bar keep focus? does P still pick the pen?)", a,
      lambda: {"tool": _get(a, "tool"), "focus": _get(a, "focus"), "popup": _get(a, "popup")})
    a = S("alt_esc")
    O("then Esc: focus", a, lambda: {"focus": _get(a, "focus"), "popup": _get(a, "popup"), "tool": _get(a, "tool")})
    a = S("post_alt")
    C("after Esc + clicks: select tool, canvas focused again", lambda: _get(a, "tool") == "select" and _get(a, "focus") == "view",
      lambda: (_get(a, "tool"), _get(a, "focus")))

    # ---- 12. F1
    a = S("help")
    C("F1 opens the 工具和快捷键 box listing tools and view keys",
      lambda: _get(a, "modal", "title") == HELP_TITLE and "钢笔（P）" in _modal_text(a) and "Ctrl+0 适合窗口" in _modal_text(a),
      lambda: (_get(a, "modal", "title"), _get(a, "modal", "buttons"), _modal_text(a)[:160]))
    a = S("help_closed")
    C("Enter closes the help box", lambda: S("help_closed") is not None and _get(a, "modal") is None, lambda: _get(a, "modal"))

    # ---- 13. view navigation
    hs = S("hover_status")
    C("status bar shows the hovered point in mm (X 3.250 / Y 2.750 ±0.05)",
      lambda: _near(_pos_mm(hs), (3.25, 2.75)) and "缩放" in _get(hs, "pos"), lambda: _get(hs, "pos"))
    C("Ctrl+0 fits the view", lambda: _fit(hs)[0], lambda: _fit(hs)[1])
    wi = S("w_in")
    C("wheel up zooms in x1.2", lambda: abs(_ratio(wi, hs) - 1.2) < 0.004, lambda: _ratio(wi, hs))
    C("APP? wheel zoom keeps the point under the cursor (mm 9,5) in place (±4 px)",
      lambda: max(abs(p - q) for p, q in zip(_map(wi, 9, 5), _map(hs, 9, 5))) <= 4,
      lambda: {"before_px": [round(v, 1) for v in _map(hs, 9, 5)], "after_px": [round(v, 1) for v in _map(wi, 9, 5)],
               "mm_now_under_cursor": [round(v, 2) for v in _unmap(wi, *_map(hs, 9, 5))]})
    wf = S("w_fit2")
    C("Ctrl+0 fits again", lambda: _fit(wf)[0], lambda: _fit(wf)[1])
    wo = S("w_out")
    C("wheel down zooms out x1/1.2", lambda: abs(_ratio(wo, wf) - 1 / 1.2) < 0.004, lambda: _ratio(wo, wf))
    C("APP? wheel zoom-out keeps the point under the cursor (mm 3,2) in place (±4 px)",
      lambda: max(abs(p - q) for p, q in zip(_map(wo, 3, 2), _map(wf, 3, 2))) <= 4,
      lambda: {"before_px": [round(v, 1) for v in _map(wf, 3, 2)], "after_px": [round(v, 1) for v in _map(wo, 3, 2)],
               "mm_now_under_cursor": [round(v, 2) for v in _unmap(wo, *_map(wf, 3, 2))]})
    hf, hsc, ht = S("h_fit"), S("h_scroll"), S("h_tilt")
    C("Shift+wheel down x2 scrolls right by 240 px (dx -240), no vertical move, no zoom",
      lambda: abs(_dxy(hf, hsc)[0] + 240) <= 3 and abs(_dxy(hf, hsc)[1]) <= 1 and abs(_ratio(hsc, hf) - 1) < 1e-6,
      lambda: (_dxy(hf, hsc), _ratio(hsc, hf)))
    O("tilt wheel (WM_MOUSEHWHEEL +120) horizontal shift dx/dy px", ht, lambda: _dxy(hsc, ht))
    ka = S("k_actual")
    C("Ctrl+1 = actual size: status 缩放 100%", lambda: "缩放 100%" in _get(ka, "pos"),
      lambda: (_get(ka, "pos"), _get(ka, "zoom")))
    O("actual-size scale px/mm (96 dpi -> 3.78)", ka, lambda: _get(ka, "zoom"))
    ki, ko, kf = S("k_in"), S("k_out"), S("k_fit")
    C("Ctrl+= zooms in x1.25", lambda: abs(_ratio(ki, ka) - 1.25) < 0.004, lambda: _ratio(ki, ka))
    C("Ctrl+- zooms out x0.8", lambda: abs(_ratio(ko, ki) - 0.8) < 0.004, lambda: _ratio(ko, ki))
    C("Ctrl+0 fits after keyboard zooms", lambda: _fit(kf)[0], lambda: _fit(kf)[1])

    sd, sg, sp = S("space_down"), S("space_drag"), S("space_pan")
    C("Space held over the focused canvas: open-hand cursor (17)",
      lambda: _get(sd, "focus") == "view" and _get(sd, "cursor_shape") == 17, lambda: (_get(sd, "focus"), _get(sd, "cursor_shape")))
    C("Space+drag: closed-hand cursor (18) while dragging", lambda: _get(sg, "cursor_shape") == 18, lambda: _get(sg, "cursor_shape"))
    C("Space+drag pans by the mouse delta (mm 6,3.5 -> 8,4.5: dx +2 mm, dy +1 mm in px, ±3 px), no zoom",
      lambda: abs(_dxy(sd, sp)[0] - 2 * _get(sd, "zoom")) <= 3 and abs(_dxy(sd, sp)[1] - 1 * _get(sd, "zoom")) <= 3
      and abs(_ratio(sp, sd) - 1) < 1e-6,
      lambda: {"d_px": _dxy(sd, sp), "expected": (2 * _get(sd, "zoom"), _get(sd, "zoom"))})
    C("Space+drag did not edit or select anything", lambda: _near(_ell(sp, 1), _ell(sd, 1), 1e-9) and _sel(sp) == []
      and _get(sp, "undo") == _get(sd, "undo"), lambda: (_ell(sp, 1), _sel(sp), _get(sp, "undo"), _get(sd, "undo")))
    C("Space released: cursor back to the select arrow (0)", lambda: _get(sp, "cursor_shape") == 0, lambda: _get(sp, "cursor_shape"))

    hn, hp = S("hand"), S("hand_pan")
    C("hand tool: open-hand cursor (17)", lambda: _get(hn, "tool") == "hand" and _get(hn, "cursor_shape") == 17,
      lambda: (_get(hn, "tool"), _get(hn, "cursor_shape")))
    C("hand drag pans by the mouse delta (mm 6,3.5 -> 4.5,2.5: dx -1.5 mm, dy -1 mm in px, ±3 px)",
      lambda: abs(_dxy(hn, hp)[0] + 1.5 * _get(hn, "zoom")) <= 3 and abs(_dxy(hn, hp)[1] + 1.0 * _get(hn, "zoom")) <= 3
      and abs(_ratio(hp, hn) - 1) < 1e-6,
      lambda: {"d_px": _dxy(hn, hp), "expected": (-1.5 * _get(hn, "zoom"), -_get(hn, "zoom"))})

    zp, zi, zo = S("zt_pre"), S("zt_in"), S("zt_out")
    C("Z selects the zoom tool with its bitmap cursor (24)", lambda: _get(zp, "tool") == "zoom" and _get(zp, "cursor_shape") == 24,
      lambda: (_get(zp, "tool"), _get(zp, "cursor_shape")))
    C("Ctrl+0 fits before the zoom tool test", lambda: _fit(zp)[0], lambda: _fit(zp)[1])
    C("zoom tool click zooms in x1.5", lambda: abs(_ratio(zi, zp) - 1.5) < 0.005, lambda: _ratio(zi, zp))
    C("APP? zoom tool click: the clicked point (mm 9,2) stays inside the viewport",
      lambda: 0 <= _map(zi, 9, 2)[0] <= _vp(zi)[0] and 0 <= _map(zi, 9, 2)[1] <= _vp(zi)[1],
      lambda: {"px": [round(v, 1) for v in _map(zi, 9, 2)], "vp": _vp(zi)})
    C("zoom tool Alt+click zooms out x1/1.5", lambda: abs(_ratio(zo, zi) - 1 / 1.5) < 0.005, lambda: _ratio(zo, zi))

    fn = S("final")
    C("end: V selects the select tool; one shape left; no dialog open",
      lambda: _get(fn, "tool") == "select" and len(_all(fn)) == 1 and _get(fn, "modal") is None,
      lambda: (_get(fn, "tool"), len(_all(fn)), _get(fn, "modal")))
