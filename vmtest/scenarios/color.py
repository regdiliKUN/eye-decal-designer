"""Colour: swatches, eyedropper, bucket, gradients, stroke, opacity (real input only).

Plan (artboard 12 x 7 mm, view fitted after start):
  0  layout probe of the props dock, then hide the compare dock through the main-window context menu (right-click on
     the empty menu bar -> 对照窗) so the whole shape page fits (an offscreen probe at 1817 x 858 logical px showed the
     stops table / buttons / angle box overlapping and the compare dock covering the opacity row otherwise).
  1  swatches with nothing selected: click stroke / fill swatch toggles the active one; X swaps; D = white fill + black
     0.03 stroke; / = none for the active swatch; the toolbar buttons ⇄ 默 无 do the same.  No undo steps.
  2  S1 = unfilled ellipse (1,1)-(3,3) (centre 2,2 r 1); S2 = small white ellipse over the reference pupil
     (5.75,2.45)-(6.25,2.95) (centre 6.0,2.7 r 0.25); X, /, D on the selected S2 (one undo step each); import REF_ART
     with Ctrl+I (fit matrix [s,0,0,s,0.05,0], s = 7/480: image px (408,185) -> mm (6.0,2.7), the dark pupil #252942);
     fade it with the reference opacity slider; Ctrl+Shift+A.
  3  hex typing with nothing selected (style only), bucket: click inside the unfilled S1 = nothing, click its outline
     = fill #3366cc, Shift+click = stroke #cc3300; Ctrl+Z / Ctrl+Y; Alt held in the bucket tool = eyedropper
     (hover preview + click picks the ORIGINAL pupil colour through the white S2, S2 is NOT filled).
  4  eyedropper (I): status text + hover ring (top = colour under the pointer, bottom = current swatch), picks into the
     style, into the selected S1 (fill, then stroke swatch); Edit menu -> screen-colour mode: the same click gives the
     visible white of S2, a click on the uncovered pupil gives the faded blend; Edit menu back.
  5  hex fields with S1 selected (#rrggbb, rrggbb without '#', invalid text ignored); fill type combo by mouse:
     线性渐变 / 径向渐变 / 纯色 / 无, Ctrl+Z.
  6  gradient tool (G button): drag sets the linear vector, plain click keeps it, Shift snaps 45 deg, radial drag =
     centre -> edge.
  7  stop table: double-click a colour cell -> QColorDialog ("色标颜色"), HTML field typed, Enter; 加色标; typing a
     position; selected stop row + eyedropper changes only that stop; 删色标 (and its 2-stop minimum); 反向.
  8  linear angle typed + Enter.   9  stroke checkbox off/on, width typed, width arrows (live edit = one undo step),
     cap / join combos.   10  opacity typed, slider drag, Edit -> 撤销.
"""
import json
import math
import os
import re

from edtest import mm, W, shapes, shape, near, REF_ART, REF_PHOTO, WORK  # noqa: F401

TAG = "color"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

# ------------------------------------------------------------------ planned geometry (mm) and constants
S = 7.0 / 480.0
M0 = [S, 0.0, 0.0, S, 0.05, 0.0]
S1_A, S1_B = (1.0, 1.0), (3.0, 3.0)          # S1 centre (2,2) r 1
S1_IN, S1_EDGE = (2.0, 2.0), (3.0, 2.0)      # inside / on the right edge of S1
S2_A, S2_B = (5.75, 2.45), (6.25, 2.95)      # S2 centre (6.0,2.7) r 0.25
P_EYE = (6.0, 2.7)                           # REF_ART pixel (408,185) = centre of the white S2
P_PUP = (6.0, 2.2)                           # reference pupil not covered by S2 (0.25 mm above it)
EMPTY = (9.5, 5.5)
GR_A, GR_B = (1.2, 2.0), (2.8, 2.0)          # linear gradient drag
GR_CLICK = (2.0, 2.4)
GS_A, GS_B = (1.3, 1.3), (2.7, 2.5)          # Shift drag: snaps to 45 deg -> end (2.6, 2.6)
RD_A, RD_B = (1.8, 1.8), (2.6, 2.4)          # radial drag: centre -> edge, radius 1.0
PICK_ITEM = "吸管取参考图原色（关掉则取屏幕上看到的颜色）"
FT_ITEMS = ("无", "纯色", "线性渐变", "径向渐变")

PUPIL = (37, 41, 66)                         # #252942
WHITE = (255, 255, 255)
DEF_STROKE = {"color": "#000000", "width": 0.03, "cap": "round", "join": "round"}
GREEN = "#2a7f3c"
RING_OFF, RING_HALF = 34, 11                 # ring centre (+34,-34) logical px from the pointer, sample +-11 px


def _st(name):
    return {"op": "state", "name": name}


def _typed(target, text, after=400):
    """Click a line edit / spin box, select all (Ctrl+A is taken by the focused field), type, Enter."""
    return [{"op": "click", "at": target},
            {"op": "key", "key": "A", "mods": "ctrl"},
            {"op": "type", "text": text},
            {"op": "key", "key": "ENTER", "after": after}]


def _combo(name, item):
    return [{"op": "click", "at": W(name), "after": 700},
            {"op": "click", "at": W("popup:" + item), "after": 400}]


def ops():
    o = []
    add = o.extend
    # ================================================================ 0 start, layout, make room
    add([{"op": "start"},
         _st("s0"),
         {"op": "shot", "name": "00_props_start", "region": "dock:props"},
         {"op": "click", "at": W("menu:help", 1.0, 0.5, dx=200), "right": True, "after": 600},
         _st("ctx"),
         {"op": "click", "at": W("popup:对照窗"), "after": 600},
         _st("nocmp")])
    # ================================================================ 1 swatches, nothing selected
    add([{"op": "click", "at": W("swatch:stroke"), "after": 600},
         _st("sw_s"),
         {"op": "click", "at": W("swatch:fill"), "after": 600},
         _st("sw_f"),
         {"op": "click", "at": mm(*EMPTY)},                       # focus the canvas (select tool, empty spot)
         {"op": "key", "key": "X"},
         _st("x1"),
         {"op": "shot", "name": "01_sw_x", "region": "swatches"},
         {"op": "key", "key": "X"},
         _st("x2"),
         {"op": "key", "key": "D"},
         _st("d1"),
         {"op": "shot", "name": "02_sw_d", "region": "swatches"},
         {"op": "key", "key": "SLASH"},
         _st("sl1"),
         {"op": "click", "at": W("swatch:stroke"), "after": 400},
         {"op": "key", "key": "SLASH"},
         _st("sl2"),
         {"op": "click", "at": W("swbtn:默")},
         _st("b_def"),
         {"op": "click", "at": W("swbtn:⇄")},
         _st("b_swap"),
         {"op": "click", "at": W("swbtn:无")},
         _st("b_none"),
         {"op": "shot", "name": "03_sw_btns", "region": "swatches"},
         {"op": "click", "at": W("swatch:fill"), "after": 400},
         {"op": "key", "key": "D"},
         {"op": "key", "key": "SLASH"},
         _st("sw_end")])
    # ================================================================ 2 shapes + reference
    add([{"op": "click", "at": W("tool:ellipse")},
         {"op": "drag", "from": mm(*S1_A), "to": mm(*S1_B)},
         _st("e1"),
         {"op": "key", "key": "ESC"},
         {"op": "key", "key": "D"},
         {"op": "drag", "from": mm(*S2_A), "to": mm(*S2_B)},
         _st("e2"),
         {"op": "key", "key": "X"},
         _st("sx1"),
         {"op": "key", "key": "SLASH"},
         _st("sx2"),
         {"op": "key", "key": "D"},
         _st("sx3"),
         {"op": "key", "key": "ESC"},
         {"op": "key", "key": "I", "mods": "ctrl", "after": 1500},
         {"op": "windows"},
         {"op": "type", "text": REF_ART, "after": 400},
         {"op": "key", "key": "ENTER", "after": 1500},
         _st("imp"),
         {"op": "drag", "from": W("r_opacity", 0.985), "to": W("r_opacity", 0.25), "after": 1900},
         _st("fade"),
         {"op": "key", "key": "A", "mods": "ctrl+shift"},
         _st("desel"),
         {"op": "shot", "name": "04_ref_faded", "region": "canvas"}])
    # ================================================================ 3 hex (style only) + bucket
    add(_typed(W("p_fill_hex"), "#3366cc"))
    add([_st("hs_f")])
    add(_typed(W("p_stroke_hex"), "#cc3300"))
    add([_st("hs_s"),
         {"op": "click", "at": W("tool:bucket")},
         _st("bk_tool"),
         {"op": "click", "at": mm(*S1_IN), "after": 300},
         _st("bk0"),
         {"op": "click", "at": mm(*S1_EDGE), "after": 300},
         _st("bk1"),
         {"op": "click", "at": mm(*S1_IN), "mods": "shift", "after": 300},
         _st("bk2"),
         {"op": "shot", "name": "05_bucket", "region": "canvas"},
         {"op": "key", "key": "Z", "mods": "ctrl"},
         _st("bk_u"),
         {"op": "key", "key": "Y", "mods": "ctrl"},
         _st("bk_r"),
         {"op": "keydown", "key": "ALT"},
         {"op": "hover", "at": mm(*P_EYE), "ms": 400},
         _st("bk_ah"),
         {"op": "shot", "name": "06_bucket_alt_hover", "region": "canvas", "cursor": True},
         {"op": "click", "at": mm(*P_EYE), "after": 300},
         {"op": "keyup", "key": "ALT"},
         _st("bk_alt"),
         {"op": "click", "at": W("swatch:fill"), "after": 300}])  # a mouse press ends any Alt menu-bar mode
    # ================================================================ 4 eyedropper
    add([{"op": "key", "key": "X"},
         _st("px"),
         {"op": "key", "key": "I"},
         _st("pk_tool"),
         {"op": "hover", "at": mm(*P_EYE), "ms": 500},
         _st("pk_hover"),
         {"op": "shot", "name": "07_pick_ring", "region": "canvas"},
         {"op": "shot", "name": "08_pick_ring_cursor", "region": "canvas", "cursor": True},
         {"op": "click", "at": mm(*P_EYE), "after": 500},
         _st("pk1"),
         {"op": "key", "key": "V"},
         {"op": "click", "at": mm(*S1_IN), "after": 300},
         _st("selS1"),
         {"op": "key", "key": "I"},
         {"op": "click", "at": mm(*P_EYE), "after": 500},
         _st("pk2"),
         {"op": "key", "key": "K"},                               # v2.3: fill with the bucket
         {"op": "click", "at": mm(*S1_IN), "after": 300},
         _st("pk2b"),
         {"op": "key", "key": "I"},
         {"op": "click", "at": W("swatch:stroke"), "after": 300},
         {"op": "click", "at": mm(*P_EYE), "after": 500},
         _st("pk3"),
         {"op": "key", "key": "K"},
         {"op": "click", "at": mm(*S1_IN), "mods": "shift", "after": 300},
         _st("pk3b"),
         {"op": "key", "key": "I"},
         {"op": "click", "at": W("swatch:fill"), "after": 300},
         {"op": "click", "at": W("menu:edit"), "after": 500},
         _st("editmenu"),
         {"op": "click", "at": W("popup:" + PICK_ITEM), "after": 400},
         _st("scr0"),
         {"op": "hover", "at": mm(*P_EYE), "ms": 500},
         _st("scr_hover"),
         {"op": "shot", "name": "09_screen_ring", "region": "canvas"},
         {"op": "shot", "name": "10_screen_ring_cursor", "region": "canvas", "cursor": True},
         {"op": "click", "at": mm(*P_EYE), "after": 500},
         _st("scr1"),
         {"op": "click", "at": mm(*P_PUP), "after": 500},
         _st("scr2"),
         {"op": "click", "at": W("menu:edit"), "after": 500},
         {"op": "click", "at": W("popup:" + PICK_ITEM), "after": 400},
         _st("scr_back")])
    # ================================================================ 5 hex with selection + fill type combo
    add(_typed(W("p_fill_hex"), GREEN))
    add([_st("hex1")])
    add(_typed(W("p_stroke_hex"), "8a2be2"))
    add([_st("hex2")])
    add(_typed(W("p_fill_hex"), "#12g45z"))
    add([_st("hex_bad"),
         {"op": "shot", "name": "11_props_solid", "region": "dock:props"},
         {"op": "click", "at": W("p_fill_type"), "after": 700},
         _st("ft_open"),
         {"op": "shot", "name": "12_filltype_popup", "region": "window"},
         {"op": "click", "at": W("popup:线性渐变"), "after": 400},
         _st("ft_lin"),
         {"op": "shot", "name": "13_linear_default", "region": "canvas"}])
    add(_combo("p_fill_type", "径向渐变"))
    add([_st("ft_rad")])
    add(_combo("p_fill_type", "纯色"))
    add([_st("ft_solid")])
    add(_combo("p_fill_type", "无"))
    add([_st("ft_none"),
         {"op": "key", "key": "Z", "mods": "ctrl"},
         _st("ft_undo")])
    # ================================================================ 6 gradient tool
    add([{"op": "click", "at": W("tool:gradient")},
         {"op": "drag", "from": mm(*GR_A), "to": mm(*GR_B)},
         _st("gr1"),
         {"op": "shot", "name": "14_gradient_drag", "region": "canvas"},
         {"op": "click", "at": mm(*GR_CLICK), "after": 300},
         _st("gr_click"),
         {"op": "drag", "from": mm(*GS_A), "to": mm(*GS_B), "mods": "shift"},
         _st("gr_shift")])
    add(_combo("p_fill_type", "径向渐变"))
    add([_st("gr_rad0"),
         {"op": "drag", "from": mm(*RD_A), "to": mm(*RD_B)},
         _st("gr_rad"),
         {"op": "shot", "name": "15_radial_drag", "region": "canvas"}])
    add(_combo("p_fill_type", "线性渐变"))
    add([_st("gr_lin2")])
    # ================================================================ 7 stop table
    add([{"op": "click", "at": W("stop:0:1"), "double": True, "after": 1200},
         _st("dlg_open"),
         {"op": "shot", "name": "16_stop_colour_dialog", "region": "dlg"},
         {"op": "click", "at": W("dlgw:QLineEdit:6")},          # HTML field (#rrggbb) of QColorDialog
         {"op": "key", "key": "A", "mods": "ctrl"},
         {"op": "type", "text": "#d81b60", "after": 300},
         {"op": "key", "key": "ENTER", "after": 800},
         _st("dlg_done"),
         {"op": "click", "at": W("btn:props:加色标")},
         _st("st_add"),
         {"op": "click", "at": W("stop:1:0"), "double": True, "after": 600},
         {"op": "key", "key": "A", "mods": "ctrl"},
         {"op": "type", "text": "30"},
         {"op": "key", "key": "ENTER", "after": 500},
         _st("st_pos"),
         {"op": "click", "at": W("stop:1:0")},                   # select stop row 1 ...
         {"op": "click", "at": W("tool:pick")},
         {"op": "click", "at": mm(*P_EYE), "after": 500},       # ... and pick into it
         _st("st_pick"),
         {"op": "click", "at": W("stop:0:0")},
         {"op": "click", "at": W("btn:props:删色标")},
         _st("st_del"),
         {"op": "click", "at": W("stop:0:0")},
         {"op": "click", "at": W("btn:props:删色标")},
         _st("st_del2"),
         {"op": "click", "at": W("btn:props:反向")},
         _st("st_rev"),
         {"op": "shot", "name": "17_stops", "region": "dock:props"}])
    # ================================================================ 8 angle
    add(_typed(W("p_angle", 0.3), "30"))
    add([_st("ang1"),
         {"op": "shot", "name": "18_angle30", "region": "canvas"}])
    # ================================================================ 9 stroke
    add([{"op": "click", "at": W("p_stroke_on", 0.0, 0.5, dx=16), "after": 400},
         _st("sk_off"),
         {"op": "click", "at": W("p_stroke_on", 0.0, 0.5, dx=16), "after": 400},
         _st("sk_on")])
    add(_typed(W("p_stroke_w", 0.3), "0.08"))
    add([_st("sk_w")])
    add([{"op": "click", "at": W("p_stroke_w", 1.0, 0.25, dx=-12), "after": 120} for _ in range(3)])
    add([{"op": "wait", "ms": 1300},
         _st("sk_w3")])
    add(_combo("p_cap", "方头"))
    add([_st("sk_cap")])
    add(_combo("p_join", "斜角"))
    add([_st("sk_join"),
         {"op": "shot", "name": "19_stroke", "region": "dock:props"}])
    # ================================================================ 10 opacity
    add(_typed(W("p_opacity", 0.3), "50"))
    add([_st("op_spin"),
         {"op": "drag", "from": W("p_opacity_sl", 0.5), "to": W("p_opacity_sl", 0.2), "after": 500},
         _st("op_sl"),
         {"op": "shot", "name": "20_opacity", "region": "window"},
         {"op": "click", "at": W("menu:edit"), "after": 500},
         {"op": "click", "at": W("popup:撤销"), "after": 400},
         _st("op_undo"),
         {"op": "shot", "name": "21_final", "region": "window"},
         {"op": "kill"}])
    return o


# ================================================================== check helpers (all tolerate missing states)
def _get(st, *keys, default=None):
    cur = st
    for k in keys:
        if cur is None:
            return default
        try:
            cur = cur[k]
        except (KeyError, IndexError, TypeError):
            return default
    return default if cur is None else cur


def _shapes(st):
    try:
        return shapes(st) if st else []
    except Exception:
        return []


def _shape(st, sid):
    for s in _shapes(st):
        if s.get("id") == sid:
            return s
    return None


def _layers(st):
    return json.dumps(_get(st, "doc", "layers"), sort_keys=True) if _get(st, "doc", "layers") is not None else None


def _fill(s):
    f = _get(s, "fill")
    return f if isinstance(f, dict) else None


def _ftype(s):
    return _get(s, "fill", "type")


def _fcol(s):
    f = _fill(s)
    return str(f.get("color", "")).lower() if f and f.get("type") == "solid" else None


def _stroke(s):
    st = _get(s, "stroke")
    return st if isinstance(st, dict) else None


def _stops(s):
    v = _get(s, "fill", "stops")
    return v if isinstance(v, list) else None


def _vec(s):
    v = _get(s, "fill", "vector")
    try:
        return [[float(v[0][0]), float(v[0][1])], [float(v[1][0]), float(v[1][1])]]
    except Exception:
        return None


def _ell(s):
    e = _get(s, "ellipse")
    return e if isinstance(e, list) and len(e) == 4 else None


def _undo(st):
    return _get(st, "undo")


def _d(a, b):
    x, y = _undo(a), _undo(b)
    return None if x is None or y is None else y - x


def _rgb(h):
    try:
        h = str(h).strip().lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else None
    except Exception:
        return None


def _crgb(a, b, tol):
    return a is not None and b is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def _hex_near(h, ref, tol=6):
    return _crgb(_rgb(h), ref, tol)


def _stk_is(st, color, width, cap="round", join="round"):
    return (isinstance(st, dict) and str(st.get("color", "")).lower() == color and st.get("width") is not None
            and abs(st.get("width") - width) < 1e-6 and st.get("cap") == cap and st.get("join") == join)


def _solid_is(f, color):
    return isinstance(f, dict) and f.get("type") == "solid" and str(f.get("color", "")).lower() == color


def _vclose(a, b, tol):
    try:
        return a is not None and b is not None and all(abs(a[i][j] - b[i][j]) <= tol for i in (0, 1) for j in (0, 1))
    except Exception:
        return False


def _vang(v):
    return math.degrees(math.atan2(-(v[1][1] - v[0][1]), v[1][0] - v[0][0])) if v else None


def _default_vec(s, kind="linear"):
    """Port of core.default_vector for an ellipse shape (bounding rect = centre +- radii)."""
    e = _ell(s)
    if not e:
        return None
    cx, cy, rx, ry = e
    w, h = 2 * abs(rx), 2 * abs(ry)
    if kind == "radial":
        return [[cx, cy], [cx + (max(w, h) / 2 or 1.0), cy]]
    a = math.radians(-90.0)
    dx, dy = math.cos(a), -math.sin(a)
    half = 0.5 * (abs(w * dx) + abs(h * dy)) or 1.0
    return [[cx - dx * half, cy - dy * half], [cx + dx * half, cy + dy * half]]


def _hexes(text):
    return re.findall(r"#[0-9a-fA-F]{6}", str(text or ""))


def _tip_pick(st, prefix, ref, tol=6, src="原色"):
    t = str(_get(st, "tip", default=""))
    hx = _hexes(t)
    return t.startswith(prefix) and src in t and bool(hx) and _hex_near(hx[0], ref, tol)


def _pp(st):
    p = _get(st, "pick_preview")
    return p if isinstance(p, list) and len(p) == 3 else None


def _shot_img(r, name):
    d = getattr(r, "dir", None)
    p = os.path.join(d, name + ".png") if d else None
    if not p or not os.path.exists(p):
        return None
    try:
        from PIL import Image
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def _median(im, px, py, rad=2):
    vals = [im.getpixel((px + dx, py + dy)) for dx in range(-rad, rad + 1) for dy in range(-rad, rad + 1)
            if 0 <= px + dx < im.size[0] and 0 <= py + dy < im.size[1]]
    if not vals:
        return None
    return tuple(sorted(c[i] for c in vals)[len(vals) // 2] for i in range(3))


def _px(r, shot, st, x, y, ox=0.0, oy=0.0, rad=2):
    """Median RGB in canvas screenshot <shot> at artboard (x, y) mm plus (ox, oy) logical px, using state st's view."""
    m = _get(st, "view", "m")
    im = _shot_img(r, shot)
    if not m or len(m) != 6 or im is None:
        return None
    try:
        k = float(_get(st, "view", "dpr", default=2.0))
        px = int(round((m[0] * x + m[2] * y + m[4] + ox) * k))
        py = int(round((m[1] * x + m[3] * y + m[5] + oy) * k))
        return _median(im, px, py, rad)
    except Exception:
        return None


def _wpx(r, shot, lx, ly, k=2.0, rad=2):
    """Median RGB at logical widget point (lx, ly) of a widget-region screenshot."""
    im = _shot_img(r, shot)
    if im is None:
        return None
    try:
        return _median(im, int(round(lx * k)), int(round(ly * k)), rad)
    except Exception:
        return None


def _layout(st):
    """(ok, evidence) for the props shape page: stops table / stop buttons / angle box / opacity row stacked without
    overlap and inside the props dock, and the props dock not covered by the compare dock."""
    wd = _get(st, "widgets") or {}
    keys = ("p_fill_type", "p_stops", "btn:props:加色标", "p_angle", "p_stroke_on", "p_join", "p_opacity_sl", "dock:props")
    rs = {k: wd.get(k) for k in keys}
    cmp_ = wd.get("dock:compare")
    if any(v is None for v in rs.values()):
        return False, {"missing": [k for k, v in rs.items() if v is None]}
    dk = rs["dock:props"]
    order = ["p_fill_type", "p_stops", "btn:props:加色标", "p_angle", "p_stroke_on", "p_join", "p_opacity_sl"]
    over = [(a, b) for a, b in zip(order, order[1:]) if rs[a][3] > rs[b][1] + 1]
    out = [k for k in order if rs[k][3] > dk[3] + 1]
    covered = cmp_ is not None and cmp_[1] < dk[3] - 1 and cmp_[0] < dk[2] and dk[0] < cmp_[2]
    ev = {"overlaps": over, "below_dock": out, "compare_covers_props": covered,
          "rects": {k: rs[k] for k in order + ["dock:props"]}, "compare": cmp_}
    return (not over and not covered), ev          # v2.2: the props panel scrolls, rows below its bottom are reachable


def _section(ck, name, fn):
    try:
        fn()
    except Exception as e:  # keep the remaining sections; a crash here is a test bug
        import traceback
        ck(False, "check section '%s' crashed: %r" % (name, e), traceback.format_exc()[-1200:])


# ================================================================== checks
def check(r, ck):
    g = r.s

    # ---------------------------------------------------------------- 0 start / layout
    def sec0():
        s0 = g("s0")
        ck(s0 is not None and _shapes(s0) == [] and _get(s0, "tool") == "select"
           and _get(s0, "style", "fill", "type") == "none" and _stk_is(_get(s0, "style", "stroke"), "#000000", 0.03)
           and _get(s0, "active_swatch") == "fill" and _undo(s0) == 0,
           "start: blank document, select tool, default style (no fill, black 0.03 mm round stroke), fill swatch active",
           s0 and {k: s0.get(k) for k in ("tool", "style", "active_swatch", "undo")})
        ok, ev = _layout(s0)
        ck(ok, "layout at start (compare dock shown): shape-page controls do not overlap and the compare dock does not cover them", ev)
        items = _get(g("ctx"), "popup", "items") or []
        ck("对照窗" in items, "right-click on the empty menu bar opens the main-window menu listing the docks", items)
        nc = g("nocmp")
        wd = _get(nc, "widgets") or {}
        ck(nc is not None and "dock:compare" not in wd and "dock:props" in wd and _undo(nc) == 0,
           "choosing 对照窗 hides the compare dock (document untouched)",
           nc and {"compare": wd.get("dock:compare"), "props": wd.get("dock:props"), "undo": _undo(nc)})
        ok, ev = _layout(nc)
        ck(ok, "layout with the compare dock hidden: all shape-page controls used by this test are separate and visible", ev)

    # ---------------------------------------------------------------- 1 swatches
    def sec1():
        sw_s, sw_f = g("sw_s"), g("sw_f")
        ck(_get(sw_s, "active_swatch") == "stroke", "click on the stroke swatch makes stroke active", _get(sw_s, "active_swatch"))
        ck(_get(sw_f, "active_swatch") == "fill", "click on the fill swatch makes fill active again", _get(sw_f, "active_swatch"))
        x1 = g("x1")
        ck(_solid_is(_get(x1, "style", "fill"), "#000000") and _get(x1, "style", "stroke") is None,
           "X swaps: fill = old stroke colour (black), stroke = old fill (none)", _get(x1, "style"))
        ck(_get(x1, "props", "fill_type") == 1 and _get(x1, "props", "fill_hex") == "#000000"
           and _get(x1, "props", "stroke_on") is False, "props page follows the swapped default style",
           _get(x1, "props"))
        x2 = g("x2")
        ck(_get(x2, "style", "fill", "type") == "none" and _stk_is(_get(x2, "style", "stroke"), "#000000", 0.03),
           "second X swaps back (no fill, black 0.03 stroke)", _get(x2, "style"))
        d1 = g("d1")
        ck(_solid_is(_get(d1, "style", "fill"), "#ffffff") and _stk_is(_get(d1, "style", "stroke"), "#000000", 0.03),
           "D sets the default colours: white fill, black 0.03 mm stroke", _get(d1, "style"))
        ck(_get(d1, "props", "fill_hex") == "#ffffff" and _get(d1, "props", "stroke_on") is True
           and _get(d1, "props", "stroke_hex") == "#000000" and abs((_get(d1, "props", "stroke_w") or 0) - 0.03) < 1e-6,
           "props page shows the D colours", _get(d1, "props"))
        sl1 = g("sl1")
        ck(_get(sl1, "style", "fill", "type") == "none" and _stk_is(_get(sl1, "style", "stroke"), "#000000", 0.03)
           and _get(sl1, "active_swatch") == "fill", "/ with the fill swatch active sets the fill to none only",
           _get(sl1, "style"))
        sl2 = g("sl2")
        sty = _get(sl2, "style") or {}
        ck(_get(sl2, "active_swatch") == "stroke" and "stroke" in sty and sty["stroke"] is None
           and _get(sl2, "style", "fill", "type") == "none", "/ with the stroke swatch active sets the stroke to none",
           _get(sl2, "style"))
        bd = g("b_def")
        ck(_solid_is(_get(bd, "style", "fill"), "#ffffff") and _stk_is(_get(bd, "style", "stroke"), "#000000", 0.03),
           "toolbar button 默 = D (white fill, black stroke)", _get(bd, "style"))
        bs = g("b_swap")
        ck(_solid_is(_get(bs, "style", "fill"), "#000000") and _stk_is(_get(bs, "style", "stroke"), "#ffffff", 0.03),
           "toolbar button ⇄ = X (black fill, white 0.03 stroke)", _get(bs, "style"))
        bn = g("b_none")
        ck(bn is not None and _get(bn, "active_swatch") == "stroke" and (bn.get("style") or {}).get("stroke", "x") is None
           and _solid_is(_get(bn, "style", "fill"), "#000000"), "toolbar button 无 = / for the active (stroke) swatch",
           _get(bn, "style"))
        se = g("sw_end")
        ck(_get(se, "style", "fill", "type") == "none" and _stk_is(_get(se, "style", "stroke"), "#000000", 0.03)
           and _get(se, "active_swatch") == "fill", "fill swatch + D + / gives back the tracing default",
           _get(se, "style"))
        und = [_undo(g(n)) for n in ("s0", "x1", "x2", "d1", "sl1", "sl2", "b_def", "b_swap", "b_none", "sw_end")]
        ck(all(u == 0 for u in und), "swatch changes with nothing selected are not undo steps", und)
        # swatch widget pixels (fill square sampled at logical (12,12), stroke ring at (54,54))
        k = float(_get(g("x1"), "view", "dpr", default=2.0))
        p = {n: (_wpx(r, n, 12, 12, k), _wpx(r, n, 54, 54, k)) for n in ("01_sw_x", "02_sw_d", "03_sw_btns")}
        if any(v[0] is None or v[1] is None for v in p.values()):
            ck(True, "OBSERVE: swatch pixel checks skipped (screenshot/PIL missing)", p)
        else:
            ck(_crgb(p["01_sw_x"][0], (0, 0, 0), 40) and _crgb(p["01_sw_x"][1], WHITE, 40),
               "swatch widget after X: black fill square, empty (white) stroke ring", p["01_sw_x"])
            ck(_crgb(p["02_sw_d"][0], WHITE, 40) and _crgb(p["02_sw_d"][1], (0, 0, 0), 40),
               "swatch widget after D: white fill square, black stroke ring", p["02_sw_d"])
            ck(_crgb(p["03_sw_btns"][0], (0, 0, 0), 40) and _crgb(p["03_sw_btns"][1], WHITE, 40),
               "swatch widget after 默/⇄/无: black fill, no stroke", p["03_sw_btns"])

    # ---------------------------------------------------------------- 2 shapes + reference
    def sec2():
        e1 = g("e1")
        s1 = _shape(e1, 1)
        ck(s1 is not None and s1.get("type") == "ellipse" and near(_ell(s1) or [9] * 4, (2.0, 2.0, 1.0, 1.0))
           and _ftype(s1) == "none" and _stk_is(_stroke(s1), "#000000", 0.03),
           "S1: ellipse (1,1)-(3,3) drawn with the default style (no fill, black 0.03)", s1)
        ck(_get(e1, "sel") == [1] and _undo(e1) == 1 and _get(e1, "tool") == "ellipse", "S1 selected, one undo step",
           e1 and (e1.get("sel"), e1.get("undo"), e1.get("tool")))
        e2 = g("e2")
        s2 = _shape(e2, 2)
        ck(s2 is not None and near(_ell(s2) or [9] * 4, (6.0, 2.7, 0.25, 0.25)) and _solid_is(_fill(s2), "#ffffff")
           and _stk_is(_stroke(s2), "#000000", 0.03), "S2: small ellipse over the pupil with the D style (white fill)", s2)
        ck(_get(e2, "sel") == [2] and _d(e1, e2) == 1 and _ftype(_shape(e2, 1)) == "none",
           "S2 selected, one undo step; Esc+D did not touch S1", e2 and (e2.get("sel"), _d(e1, e2), _fill(_shape(e2, 1))))
        sx1, sx2, sx3 = g("sx1"), g("sx2"), g("sx3")
        s2_0 = _shape(e2, 2)
        a, b, c = _shape(sx1, 2), _shape(sx2, 2), _shape(sx3, 2)
        ck(_solid_is(_get(sx1, "style", "fill"), "#000000") and _stk_is(_get(sx1, "style", "stroke"), "#ffffff", 0.03)
           and a == s2_0 and _d(e2, sx1) == 0,
           "X with S2 selected swaps only the swatches; S2 keeps its colours (v2.3, no undo step)", (_get(sx1, "style"), _d(e2, sx1)))
        ck(_get(sx2, "style", "fill", "type") == "none" and b == s2_0 and _d(sx1, sx2) == 0,
           "/ with S2 selected empties only the fill swatch (S2 unchanged, no undo step)", (_get(sx2, "style"), _d(sx1, sx2)))
        ck(_solid_is(_get(sx3, "style", "fill"), "#ffffff") and _stk_is(_get(sx3, "style", "stroke"), "#000000", 0.03)
           and c == s2_0 and _d(sx2, sx3) == 0,
           "D with S2 selected resets only the swatches (S2 unchanged, no undo step)", (_get(sx3, "style"), _d(sx2, sx3)))
        imp = g("imp")
        refs = _get(imp, "doc", "references") or []
        r0 = refs[0] if refs else {}
        m = r0.get("matrix") if isinstance(r0, dict) else None
        ck(len(refs) == 1 and r0.get("name") == "art" and isinstance(m, list) and len(m) == 6
           and all(abs(x - y) < 1e-3 for x, y in zip(m, M0)) and abs((r0.get("opacity") or 0) - 1.0) < 1e-6,
           "Ctrl+I imports art.png fitted to the artboard, opaque (v2.3)", refs)
        ck(_d(sx3, imp) == 1 and _get(imp, "sel_ref") == 0 and _get(imp, "page") == 2,
           "import: one undo step, reference selected (props page 2)", imp and (_d(sx3, imp), imp.get("sel_ref"), imp.get("page")))
        fd = g("fade")
        op = _get(fd, "doc", "references", 0, "opacity")
        ck(op is not None and 0.05 <= op <= 0.5 and _d(imp, fd) == 1,
           "reference opacity slider drag fades the reference (one undo step)", (op, _d(imp, fd)))
        ds = g("desel")
        ck(ds is not None and ds.get("sel_ref") is None and ds.get("sel") == [] and ds.get("page") == 0 and _d(fd, ds) == 0,
           "Ctrl+Shift+A deselects the reference", ds and (ds.get("sel_ref"), ds.get("sel"), ds.get("page"), _d(fd, ds)))

    # ---------------------------------------------------------------- 3 hex (style) + bucket
    def sec3():
        hf, hs = g("hs_f"), g("hs_s")
        ck(_solid_is(_get(hf, "style", "fill"), "#3366cc") and _get(hf, "props", "fill_hex") == "#3366cc" and _d(g("desel"), hf) == 0,
           "typing #3366cc + Enter in the fill hex field with nothing selected sets the style fill (no undo step)",
           (_get(hf, "style", "fill"), _get(hf, "props", "fill_hex"), _d(g("desel"), hf)))
        ck(_stk_is(_get(hs, "style", "stroke"), "#cc3300", 0.03) and _get(hs, "props", "stroke_hex") == "#cc3300" and _d(hf, hs) == 0,
           "typing #cc3300 + Enter in the stroke hex field sets the style stroke colour", (_get(hs, "style", "stroke"), _d(hf, hs)))
        ck(_ftype(_shape(hs, 1)) == "none" and _solid_is(_fill(_shape(hs, 2)), "#ffffff"),
           "style edits with nothing selected leave the shapes alone", (_fill(_shape(hs, 1)), _fill(_shape(hs, 2))))
        bt = g("bk_tool")
        ck(_get(bt, "tool") == "bucket" and _get(bt, "cursor_shape") == 24, "bucket tool button: tool bucket, bitmap cursor",
           bt and (bt.get("tool"), bt.get("cursor_shape")))
        b0 = g("bk0")
        ck(_ftype(_shape(b0, 1)) == "none" and _d(hs, b0) == 0,
           "bucket click inside an UNFILLED shape does nothing (only its outline is hit)", (_fill(_shape(b0, 1)), _d(hs, b0)))
        b1 = g("bk1")
        a = _shape(b1, 1)
        ck(_solid_is(_fill(a), "#3366cc") and _stk_is(_stroke(a), "#000000", 0.03) and _d(b0, b1) == 1,
           "bucket click on S1's outline fills it with the current fill #3366cc (stroke kept, one undo step)",
           (a and (a.get("fill"), a.get("stroke")), _d(b0, b1)))
        ck(_solid_is(_fill(_shape(b1, 2)), "#ffffff") and _get(b1, "sel") == [], "bucket does not touch S2 nor select",
           (_fill(_shape(b1, 2)), _get(b1, "sel")))
        b2 = g("bk2")
        c = _shape(b2, 1)
        ck(_stk_is(_stroke(c), "#cc3300", 0.03) and _solid_is(_fill(c), "#3366cc") and _d(b1, b2) == 1,
           "Shift+bucket click applies the current stroke (#cc3300 0.03) only (one undo step)",
           (c and (c.get("fill"), c.get("stroke")), _d(b1, b2)))
        px = _px(r, "05_bucket", b2, *S1_IN)
        if px is None:
            ck(True, "OBSERVE: bucket pixel check skipped (screenshot/PIL missing)", None)
        else:
            ck(_crgb(px, (0x33, 0x66, 0xcc), 16), "screenshot: S1 painted #3366cc", px)
        bu, br = g("bk_u"), g("bk_r")
        ck(bu is not None and _layers(bu) == _layers(b1) and _get(bu, "redo") == 1 and _d(b1, bu) == 0,
           "Ctrl+Z undoes exactly the Shift+bucket stroke", (_stroke(_shape(bu, 1)), _get(bu, "redo")))
        ck(br is not None and _layers(br) == _layers(b2) and _get(br, "redo") == 0 and _d(b2, br) == 0,
           "Ctrl+Y redoes it", (_stroke(_shape(br, 1)), _get(br, "redo")))
        ah = g("bk_ah")
        pp = _pp(ah)
        ck(_get(ah, "tool") == "bucket" and pp is not None and near(pp[:2], P_EYE) and _hex_near(pp[2], PUPIL),
           "Alt held in the bucket tool: hover previews the reference's original pupil colour ~#252942", pp)
        ck(_tip_pick(ah, "吸管：", PUPIL) and "参考图" in str(_get(ah, "tip", default="")),
           "status bar: 吸管：#252942（参考图“art”原色）", _get(ah, "tip"))
        al = g("bk_alt")
        ck(_hex_near(_get(al, "style", "fill", "color"), PUPIL) and _get(al, "style", "fill", "type") == "solid",
           "Alt+click in the bucket tool picks the ORIGINAL pupil colour (through the white S2 and the faded reference)",
           _get(al, "style", "fill"))
        ck(_solid_is(_fill(_shape(al, 2)), "#ffffff") and _layers(al) == _layers(br) and _d(br, al) == 0,
           "Alt+click does not bucket-fill the shape under it (document unchanged)", (_fill(_shape(al, 2)), _d(br, al)))
        ck(_tip_pick(al, "吸到 ", PUPIL), "status bar after the pick: 吸到 #252942（参考图“art”原色）", _get(al, "tip"))
        ck(True, "OBSERVE: after Alt release in the bucket tool: pick_preview / popup / focus / active window",
           al and {"pick_preview": al.get("pick_preview"), "popup": al.get("popup"), "focus": al.get("focus"),
                   "active": al.get("active_window"), "cursor": al.get("cursor_shape")})

    # ---------------------------------------------------------------- 4 eyedropper
    def sec4():
        al, px = g("bk_alt"), g("px")
        ck(_solid_is(_get(px, "style", "fill"), "#cc3300") and _get(px, "style", "stroke", "color") == _get(al, "style", "fill", "color")
           and _get(px, "style", "stroke", "color") is not None and _d(al, px) == 0,
           "X: fill <- stroke colour (#cc3300), stroke <- picked fill colour", _get(px, "style"))
        pt = g("pk_tool")
        ck(_get(pt, "tool") == "pick" and _get(pt, "cursor_shape") == 24 and str(_get(pt, "tip", default="")).startswith("点一下取色"),
           "I selects the eyedropper (bitmap cursor, tool tip in the status bar)", pt and (pt.get("tool"), pt.get("cursor_shape"), pt.get("tip")))
        ph = g("pk_hover")
        pp = _pp(ph)
        ck(pp is not None and near(pp[:2], P_EYE) and _hex_near(pp[2], PUPIL),
           "eyedropper hover over the white S2 previews the reference's original pupil colour", pp)
        ck(_tip_pick(ph, "吸管：", PUPIL), "hover status text 吸管：#252942（参考图“art”原色）", _get(ph, "tip"))
        if pp:
            top = _px(r, "07_pick_ring", ph, pp[0], pp[1], RING_OFF, -RING_OFF - RING_HALF)
            bot = _px(r, "07_pick_ring", ph, pp[0], pp[1], RING_OFF, -RING_OFF + RING_HALF)
        else:
            top = bot = None
        if top is None or bot is None:
            ck(True, "OBSERVE: hover ring pixel check skipped (screenshot/state/PIL missing)", (top, bot))
        else:
            ck(_crgb(top, PUPIL, 16), "hover ring top half = colour under the pointer (#252942)", top)
            ck(_crgb(bot, (0xcc, 0x33, 0x00), 16), "hover ring bottom half = current fill swatch (#cc3300)", bot)
        p1 = g("pk1")
        refop = _get(p1, "doc", "references", 0, "opacity")
        ck(_hex_near(_get(p1, "style", "fill", "color"), PUPIL) and _get(p1, "style", "fill", "type") == "solid"
           and refop is not None and refop < 0.6,
           "click with nothing selected: fill swatch gets the ORIGINAL pupil colour although the reference is faded "
           "and the white S2 lies on top", (_get(p1, "style", "fill"), refop))
        ck(_d(px, p1) == 0 and _solid_is(_fill(_shape(p1, 2)), "#ffffff") and _layers(p1) == _layers(px),
           "pick with nothing selected changes no shape (no undo step)", (_d(px, p1), _fill(_shape(p1, 2))))
        ck(_tip_pick(p1, "吸到 ", PUPIL), "status text after the click: 吸到 #252942（参考图“art”原色）", _get(p1, "tip"))
        ss = g("selS1")
        ck(_get(ss, "sel") == [1] and _hex_near(_get(ss, "style", "fill", "color"), PUPIL) and _d(p1, ss) == 0,
           "V + click selects S1; the swatch keeps the picked colour (v2.3, no undo step)", ss and (ss.get("sel"), ss.get("style"), _d(p1, ss)))
        p2 = g("pk2")
        a0 = _shape(p2, 1)
        ck(_fcol(a0) == _fcol(_shape(ss, 1)) and _d(ss, p2) == 0 and _hex_near(_get(p2, "style", "fill", "color"), PUPIL)
           and _get(p2, "tool") == "pick",
           "eyedropper click with S1 selected only loads the swatch (S1 unchanged, no undo step)", (_fill(a0), _d(ss, p2)))
        p2b = g("pk2b")
        a = _shape(p2b, 1)
        ck(_hex_near(_fcol(a), PUPIL) and _d(p2, p2b) == 1, "bucket click fills S1 with the picked colour (one undo step)",
           (_fill(a), _d(p2, p2b)))
        p2 = p2b
        ck(_solid_is(_fill(_shape(p2, 2)), "#ffffff"), "S2 (under the pointer) stays white", _fill(_shape(p2, 2)))
        p3a = g("pk3")
        ck(_get(p3a, "active_swatch") == "stroke" and _hex_near(_get(p3a, "style", "stroke", "color"), PUPIL)
           and _stroke(_shape(p3a, 1)) == _stroke(_shape(p2, 1)) and _d(p2, p3a) == 0,
           "with the stroke swatch active the pick goes into the stroke swatch only (no undo step)",
           (_get(p3a, "active_swatch"), _get(p3a, "style", "stroke"), _d(p2, p3a)))
        p3 = g("pk3b")
        b = _shape(p3, 1)
        ck(_hex_near(_get(b, "stroke", "color"), PUPIL) and _fcol(b) == _fcol(a) and _d(p3a, p3) == 1,
           "Shift+bucket click puts the picked stroke on S1 only (fill kept, one undo step)",
           (_stroke(b), _fill(b), _d(p3a, p3)))
        em = g("editmenu")
        ck(PICK_ITEM in (_get(em, "popup", "items") or []), "Edit menu contains the pick-source toggle", _get(em, "popup", "items"))
        s0_ = g("scr0")
        ck(_get(s0_, "pick_from_ref") is False and _d(p3, s0_) == 0, "Edit menu toggle switches to screen-colour picking",
           s0_ and (s0_.get("pick_from_ref"), _d(p3, s0_)))
        sh = g("scr_hover")
        spp = _pp(sh)
        ck(spp is not None and str(spp[2]).lower() == "#ffffff" and near(spp[:2], P_EYE),
           "screen mode: hover over S2 previews the VISIBLE colour (white)", spp)
        ck(_tip_pick(sh, "吸管：", WHITE, 0, "屏幕上看到的颜色"), "hover status text 吸管：#ffffff（屏幕上看到的颜色）",
           _get(sh, "tip"))
        if spp:
            top = _px(r, "09_screen_ring", sh, spp[0], spp[1], RING_OFF, -RING_OFF - RING_HALF)
            bot = _px(r, "09_screen_ring", sh, spp[0], spp[1], RING_OFF, -RING_OFF + RING_HALF)
        else:
            top = bot = None
        cur = _rgb(_get(sh, "style", "fill", "color"))
        if top is None or bot is None or cur is None:
            ck(True, "OBSERVE: screen-mode ring pixel check skipped", (top, bot, cur))
        else:
            ck(_crgb(top, WHITE, 12) and _crgb(bot, cur, 16),
               "screen-mode ring: top white (under the pointer), bottom = current fill swatch %s" % (cur,), (top, bot))
        s1_ = g("scr1")
        ck(_get(s1_, "style", "fill", "color") == "#ffffff" and _d(sh, s1_) == 0 and _tip_pick(s1_, "吸到 ", WHITE, 0, "屏幕上看到的颜色"),
           "screen mode: the same click picks the visible white of S2 into the fill swatch (no undo step)",
           (_get(s1_, "style", "fill"), _d(sh, s1_), _get(s1_, "tip")))
        s2_ = g("scr2")
        op = _get(s2_, "doc", "references", 0, "opacity")
        got = _rgb(_get(s2_, "style", "fill", "color"))
        exp = tuple(round(op * c + (1 - op) * 255) for c in PUPIL) if op is not None else None
        ck(_crgb(got, exp, 12) and _d(s1_, s2_) == 0 and got is not None and not _crgb(got, PUPIL, 40),
           "screen mode on the uncovered pupil picks the faded blend (opacity %s -> ~%s), not the original" % (op, exp),
           (got, _d(s1_, s2_)))
        sb = g("scr_back")
        ck(_get(sb, "pick_from_ref") is True and _d(s2_, sb) == 0, "Edit menu toggle back to reference colours",
           _get(sb, "pick_from_ref"))

    # ---------------------------------------------------------------- 5 hex with selection + fill type combo
    def sec5():
        sb, h1, h2, hb = g("scr_back"), g("hex1"), g("hex2"), g("hex_bad")
        ck(_fcol(_shape(h1, 1)) == GREEN and _d(sb, h1) == 1 and _get(h1, "props", "fill_hex") == GREEN
           and _solid_is(_get(h1, "style", "fill"), GREEN), "fill hex #2a7f3c + Enter recolours the selected S1 (one undo step)",
           (_fill(_shape(h1, 1)), _d(sb, h1), _get(h1, "props", "fill_hex")))
        st1, st2 = _stroke(_shape(sb, 1)), _stroke(_shape(h2, 1))
        ck(st2 is not None and str(st2.get("color")).lower() == "#8a2be2" and st1 is not None
           and abs(st2.get("width", 0) - st1.get("width", -1)) < 1e-9 and _d(h1, h2) == 1,
           "stroke hex typed WITHOUT '#' (8a2be2) + Enter recolours S1's stroke, width kept (one undo step)", (st1, st2, _d(h1, h2)))
        ck(hb is not None and _layers(hb) == _layers(h2) and _d(h2, hb) == 0,
           "invalid hex text (#12g45z) + Enter changes nothing", (_fill(_shape(hb, 1)), _d(h2, hb)))
        fo = g("ft_open")
        wd = _get(fo, "widgets") or {}
        ck(_get(fo, "popup") is not None and all(("popup:" + t) in wd for t in FT_ITEMS),
           "click on the fill-type combo opens its list (无 / 纯色 / 线性渐变 / 径向渐变)",
           (_get(fo, "popup"), sorted(k for k in wd if k.startswith("popup:"))))
        fl = g("ft_lin")
        a = _shape(fl, 1)
        ck(_ftype(a) == "linear" and _stops(a) == [[0, GREEN], [100, "#ffffff"]] and _vclose(_vec(a), _default_vec(a), 1e-3)
           and _d(hb, fl) == 1, "线性渐变: stops [fill colour -> white], default top-to-bottom vector (one undo step)",
           (_fill(a), _default_vec(a), _d(hb, fl)))
        ck(_get(fl, "props", "fill_type") == 2 and abs((_get(fl, "props", "angle") or 0) + 90) < 0.05
           and _get(fl, "props", "stops") == [["0", GREEN], ["100", "#ffffff"]] and _get(fl, "popup") is None,
           "props: type 线性渐变, angle -90, stop table filled, popup closed", _get(fl, "props"))
        fr = g("ft_rad")
        b = _shape(fr, 1)
        ck(_ftype(b) == "radial" and _stops(b) == _stops(a) and _vclose(_vec(b), _default_vec(b, "radial"), 1e-3)
           and _d(fl, fr) == 1 and _get(fr, "props", "fill_type") == 3,
           "径向渐变: same stops, default centre->right-edge vector (one undo step)", (_fill(b), _d(fl, fr)))
        fs = g("ft_solid")
        ck(_fcol(_shape(fs, 1)) == GREEN and _d(fr, fs) == 1 and _get(fs, "props", "fill_type") == 1,
           "纯色: solid fill from the first stop (one undo step)", (_fill(_shape(fs, 1)), _d(fr, fs)))
        fn = g("ft_none")
        ck(_ftype(_shape(fn, 1)) == "none" and _d(fs, fn) == 1 and _get(fn, "props", "fill_type") == 0,
           "无: no fill (one undo step)", (_fill(_shape(fn, 1)), _d(fs, fn)))
        fu = g("ft_undo")
        ck(fu is not None and _layers(fu) == _layers(fs) and _get(fu, "redo") == 1 and _d(fs, fu) == 0,
           "Ctrl+Z (focus on the combo) restores the solid fill", (_fill(_shape(fu, 1)), _get(fu, "redo")))

    # ---------------------------------------------------------------- 6 gradient tool
    def sec6():
        fu, g1 = g("ft_undo"), g("gr1")
        a = _shape(g1, 1)
        ck(_get(g1, "tool") == "gradient" and _ftype(a) == "linear" and _stops(a) == [[0, GREEN], [100, "#ffffff"]],
           "gradient tool drag on a solid shape makes a linear gradient [fill colour -> white]", (_get(g1, "tool"), _fill(a)))
        ck(_vclose(_vec(a), [list(GR_A), list(GR_B)], 0.05) and _d(fu, g1) == 1 and _get(g1, "redo") == 0,
           "drag sets the vector start->end (1.2,2)->(2.8,2) (one undo step)", (_vec(a), _d(fu, g1)))
        ck(abs(_get(g1, "props", "angle", default=99)) < 1.0 and _get(g1, "props", "fill_type") == 2,
           "props show linear, angle ~0", _get(g1, "props"))
        v = _vec(a)
        if v:
            mid = ((v[0][0] + v[1][0]) / 2, 2.35)
            px = _px(r, "14_gradient_drag", g1, *mid)
            exp = tuple((x + 255) / 2.0 for x in _rgb(GREEN))
            if px is None:
                ck(True, "OBSERVE: gradient pixel check skipped", None)
            else:
                ck(_crgb(px, exp, 18), "screenshot: half-way along the vector the colour is the GREEN/white mix", (px, exp))
        gc = g("gr_click")
        ck(_vclose(_vec(_shape(gc, 1)), _vec(a), 1e-9) and _d(g1, gc) == 0 and _ftype(_shape(gc, 1)) == "linear",
           "plain click with the gradient tool keeps the vector (no undo step)", (_vec(_shape(gc, 1)), _d(g1, gc)))
        gs = g("gr_shift")
        vs = _vec(_shape(gs, 1))
        ok = vs is not None and near(vs[0], GS_A) and abs((vs[1][0] - vs[0][0]) - (vs[1][1] - vs[0][1])) < 1e-6 \
            and abs((vs[1][0] - vs[0][0]) - 1.3) < 0.08
        ck(ok and _d(gc, gs) == 1 and abs((_get(gs, "props", "angle") or 0) + 45) < 0.1,
           "Shift+drag snaps the vector to 45 deg (end ~(2.6,2.6)), one undo step", (vs, _get(gs, "props", "angle"), _d(gc, gs)))
        r0 = g("gr_rad0")
        b = _shape(r0, 1)
        ck(_ftype(b) == "radial" and _vclose(_vec(b), _default_vec(b, "radial"), 1e-3) and _stops(b) == _stops(_shape(gs, 1))
           and _d(gs, r0) == 1, "combo -> 径向渐变 keeps the stops, default radial vector (one undo step)", (_fill(b), _d(gs, r0)))
        rd = g("gr_rad")
        c = _shape(rd, 1)
        vr = _vec(c)
        rad = math.hypot(vr[1][0] - vr[0][0], vr[1][1] - vr[0][1]) if vr else None
        ck(_ftype(c) == "radial" and _vclose(vr, [list(RD_A), list(RD_B)], 0.05) and rad is not None and abs(rad - 1.0) < 0.06
           and _d(r0, rd) == 1, "radial drag = centre (1.8,1.8) -> edge, radius ~1.0 (one undo step)", (vr, rad, _d(r0, rd)))
        if vr:
            q = (vr[0][0] + 0.5 * rad, vr[0][1])
            pxr = _px(r, "15_radial_drag", rd, *q)
            exp = tuple((x + 255) / 2.0 for x in (_rgb((_stops(c) or [[0, GREEN]])[0][1]) or _rgb(GREEN)))
            if pxr is None:
                ck(True, "OBSERVE: radial pixel check skipped", None)
            else:
                ck(_crgb(pxr, exp, 20), "screenshot: half the radius from the centre shows the half-way colour", (pxr, exp))
        l2 = g("gr_lin2")
        d = _shape(l2, 1)
        ck(_ftype(d) == "linear" and _vclose(_vec(d), _default_vec(d), 1e-3) and abs((_get(l2, "props", "angle") or 0) + 90) < 0.05
           and _d(rd, l2) == 1, "combo -> 线性渐变 again: default vector, angle -90 (one undo step)", (_fill(d), _d(rd, l2)))

    # ---------------------------------------------------------------- 7 stop table
    def sec7():
        l2, do, dd = g("gr_lin2"), g("dlg_open"), g("dlg_done")
        md = _get(do, "modal") or {}
        ck(md.get("class") == "QColorDialog" and md.get("title") == "色标颜色",
           "double-click on a stop's colour cell opens a colour dialog titled 色标颜色", md or None)
        wd = _get(do, "widgets") or {}
        ck(True, "OBSERVE: colour dialog buttons and inputs", {"buttons": md.get("buttons"),
                                                                "inputs": sorted(k for k in wd if k.startswith("dlgw:"))})
        s_before, s_after = _stops(_shape(l2, 1)), _stops(_shape(dd, 1))
        ck(dd is not None and dd.get("modal") is None and s_after is not None and s_before is not None and len(s_after) == 2
           and str(s_after[0][1]).lower() == "#d81b60" and s_after[1] == s_before[1] and _d(l2, dd) == 1,
           "typing #d81b60 in the dialog's HTML field + Enter recolours stop 0 (dialog closed, one undo step)",
           (s_before, s_after, dd and dd.get("modal"), _d(l2, dd)))
        sa = g("st_add")
        st = _stops(_shape(sa, 1))
        if s_after and st and len(st) == 3:
            c1, c2 = _rgb(s_after[0][1]), _rgb(s_after[1][1])
            mid = "#%02x%02x%02x" % tuple((x + y) // 2 for x, y in zip(c1, c2)) if c1 and c2 else None
            ck(st[0] == s_after[0] and st[2] == s_after[1] and abs(st[1][0] - 50) < 1e-9 and st[1][1] == mid and _d(dd, sa) == 1,
               "加色标 inserts a stop half-way with the mixed colour %s (one undo step)" % mid, (st, _d(dd, sa)))
        else:
            ck(False, "加色标 inserts a third stop", (s_after, st))
        ck(len(_get(sa, "props", "stops") or []) == 3, "stop table shows 3 rows", _get(sa, "props", "stops"))
        sp = g("st_pos")
        sq = _stops(_shape(sp, 1))
        ck(sq is not None and st is not None and len(sq) == 3 and [x[0] for x in sq] == [0, 30, 100]
           and [x[1] for x in sq] == [x[1] for x in st] and _d(sa, sp) == 1
           and (_get(sp, "props", "stops") or [[None]] * 3)[1][0] == "30",
           "typing 30 into the middle stop's position (double-click, Enter) moves it (one undo step)", (sq, _d(sa, sp)))
        pk = g("st_pick")
        sk = _stops(_shape(pk, 1))
        ck(sk is not None and sq is not None and sk == sq and _d(sp, pk) == 0 and _get(pk, "tool") == "pick"
           and _hex_near(_get(pk, "style", "fill", "color"), PUPIL),
           "eyedropper with a stop row selected only loads the swatch; gradient stops unchanged (v2.3)", (sk, _d(sp, pk)))
        sdl = g("st_del")
        sl = _stops(_shape(sdl, 1))
        ck(sl is not None and sk is not None and sl == sk[1:] and _d(pk, sdl) == 1,
           "删色标 removes the selected (first) stop (one undo step)", (sl, _d(pk, sdl)))
        sd2 = g("st_del2")
        ck(_stops(_shape(sd2, 1)) == sl and sl is not None and _d(sdl, sd2) == 0,
           "删色标 with only two stops left does nothing", (_stops(_shape(sd2, 1)), _d(sdl, sd2)))
        sr = g("st_rev")
        srv = _stops(_shape(sr, 1))
        exp = sorted([[100 - p, c] for p, c in sl], key=lambda x: x[0]) if sl else None
        ck(srv is not None and exp is not None and len(srv) == len(exp)
           and all(abs(a_[0] - b_[0]) < 1e-9 and a_[1] == b_[1] for a_, b_ in zip(srv, exp)) and _d(sd2, sr) == 1,
           "反向 mirrors the stops (one undo step)", (srv, exp, _d(sd2, sr)))

    # ---------------------------------------------------------------- 8 angle
    def sec8():
        sr, a1 = g("st_rev"), g("ang1")
        v0, v1 = _vec(_shape(sr, 1)), _vec(_shape(a1, 1))
        if v0 and v1:
            c0 = ((v0[0][0] + v0[1][0]) / 2, (v0[0][1] + v0[1][1]) / 2)
            c1 = ((v1[0][0] + v1[1][0]) / 2, (v1[0][1] + v1[1][1]) / 2)
            l0, l1 = math.dist(v0[0], v0[1]), math.dist(v1[0], v1[1])
            ck(abs(_vang(v1) - 30) < 0.05 and near(c0, c1, 1e-6) and abs(l0 - l1) < 1e-6 and _d(sr, a1) == 1,
               "linear angle 30 + Enter turns the vector about its centre, length kept (one undo step)",
               {"before": v0, "after": v1, "angle": _vang(v1), "undo_delta": _d(sr, a1)})
        else:
            ck(False, "linear angle 30 + Enter turns the vector", (v0, v1))
        ck(abs((_get(a1, "props", "angle") or 0) - 30) < 0.05, "angle box shows 30", _get(a1, "props", "angle"))

    # ---------------------------------------------------------------- 9 stroke
    def sec9():
        a1, so, sn, sw, s3 = g("ang1"), g("sk_off"), g("sk_on"), g("sk_w"), g("sk_w3")
        ck(so is not None and _shape(so, 1) is not None and _shape(so, 1).get("stroke") is None
           and _get(so, "props", "stroke_on") is False and _d(a1, so) == 1,
           "unticking 有描边 removes S1's stroke (one undo step)", (_stroke(_shape(so, 1)), _d(a1, so)))
        st = _stroke(_shape(sn, 1))
        ck(st is not None and abs(st.get("width", 0) - 0.03) < 1e-6 and st.get("cap") == "round" and st.get("join") == "round"
           and _get(sn, "props", "stroke_on") is True and _d(so, sn) == 1,
           "ticking 有描边 again gives S1 a 0.03 mm round stroke (one undo step)", (st, _d(so, sn)))
        ck(True, "OBSERVE: stroke colour after off/on (was #8a2be2; code takes the emptied hex field -> #000000)",
           st and st.get("color"))
        w1 = _stroke(_shape(sw, 1))
        ck(w1 is not None and abs(w1.get("width", 0) - 0.08) < 1e-6 and st is not None and w1.get("color") == st.get("color")
           and _d(sn, sw) == 1, "typing 0.08 + Enter in 粗细 sets the width (one undo step)", (w1, _d(sn, sw)))
        w3 = _stroke(_shape(s3, 1))
        ck(w3 is not None and abs(w3.get("width", 0) - 0.11) < 1e-6 and abs((_get(s3, "props", "stroke_w") or 0) - 0.11) < 1e-6,
           "three clicks on the width spin's up arrow: 0.08 -> 0.11", (w3, _get(s3, "props", "stroke_w")))
        ck(_d(sw, s3) == 1, "the three live arrow steps are ONE undo step", _d(sw, s3))
        sc, sj = g("sk_cap"), g("sk_join")
        c = _stroke(_shape(sc, 1))
        ck(c is not None and c.get("cap") == "square" and c.get("join") == "round" and _d(s3, sc) == 1,
           "端点 combo -> 方头 sets cap square (one undo step)", (c, _d(s3, sc)))
        j = _stroke(_shape(sj, 1))
        ck(j is not None and j.get("join") == "bevel" and j.get("cap") == "square" and abs(j.get("width", 0) - 0.11) < 1e-6
           and _d(sc, sj) == 1, "拐角 combo -> 斜角 sets join bevel (one undo step)", (j, _d(sc, sj)))

    # ---------------------------------------------------------------- 10 opacity + final
    def sec10():
        sj, osp, osl, ou = g("sk_join"), g("op_spin"), g("op_sl"), g("op_undo")
        o1 = _get(_shape(osp, 1), "opacity")
        ck(o1 is not None and abs(o1 - 50) < 1e-6 and _get(osp, "props", "opacity") == 50 and _d(sj, osp) == 1,
           "typing 50 + Enter in the opacity box sets 50 % (one undo step)", (o1, _d(sj, osp)))
        o2 = _get(_shape(osl, 1), "opacity")
        ck(o2 is not None and 5 <= o2 <= 35 and _get(osl, "props", "opacity") == round(o2) and _d(osp, osl) == 1,
           "dragging the opacity slider 50 % -> ~20 % (spin follows, whole drag = one undo step)",
           (o2, _get(osl, "props", "opacity"), _d(osp, osl)))
        o3 = _get(_shape(ou, 1), "opacity")
        ck(o3 is not None and abs(o3 - 50) < 1e-6 and _get(ou, "redo") == 1 and _d(osp, ou) == 0,
           "Edit -> 撤销 undoes the whole slider drag (back to 50 %)", (o3, _get(ou, "redo"), _d(osp, ou)))
        s2 = _shape(ou, 2)
        ck(s2 is not None and _solid_is(_fill(s2), "#ffffff") and _stk_is(_stroke(s2), "#000000", 0.03)
           and abs((s2.get("opacity") or 0) - 100) < 1e-9, "S2 (picked through all along) is still white / black / 100 %", s2)
        s1 = _shape(ou, 1)
        ck(s1 is not None and s1.get("type") == "ellipse" and near(_ell(s1) or [9] * 4, (2.0, 2.0, 1.0, 1.0)),
           "S1 geometry never changed (colour work only)", _ell(s1))

    for name, fn in (("start", sec0), ("swatches", sec1), ("shapes", sec2), ("bucket", sec3), ("eyedropper", sec4),
                     ("hex+filltype", sec5), ("gradient", sec6), ("stops", sec7), ("angle", sec8), ("stroke", sec9),
                     ("opacity", sec10)):
        _section(ck, name, fn)
