"""References and compare window: import (Ctrl+I native dialog and File menu), z-order, transform box on a reference
(move, corner scale, rotate, proportional-only scaling once rotated), compare dock (shows a reference, flip, wheel zoom,
Alt+click picks the ORIGINAL colour into the fill swatch and into a selected shape), reference list (click selects,
checkbox hides), reference props page (opacity slider = one undo step, lock), Ctrl+click selection on the canvas,
fit-to-artboard, delete, View -> outline mode (Ctrl+Shift+Y) and art half-opacity.

Geometry (both reference images are 816 x 480 px, artboard 12 x 7 mm):
  fit matrix M0 = [s, 0, 0, s, 0.05, 0] with s = 7/480 -> the reference covers x 0.05..11.95, y 0..7 mm.
  The dark pupil (#252942) of both images is solid around image px (360..455, 135..240) -> artboard mm x 5.3..6.7,
  y 2.0..3.5 at the fit position.  A small ellipse is drawn over the pupil (centre 6.0, 2.7, r 0.25 mm) so screenshots
  can prove the z-order: art above reference above white board.
"""
import math
import os

from edtest import mm, W, shapes, shape, near, REF_ART, REF_PHOTO, WORK  # noqa: F401

TAG = "refs"
SETTINGS = {"continueOnError": True, "maxSeconds": 840}

# ------------------------------------------------------------------ planned geometry (mm)
S = 7.0 / 480.0                                   # fit scale of an 816 x 480 image on a 12 x 7 board
M0 = [S, 0.0, 0.0, S, 0.05, 0.0]
ELL_A, ELL_B = (5.75, 2.45), (6.25, 2.95)         # ellipse drag -> centre (6.0, 2.7), r 0.25
ELL_C = (6.0, 2.7)
PUPIL_ONLY = (6.0, 2.2)                           # reference pupil, 0.25 mm above the ellipse
MOVE_FROM, MOVE_TO = (3.0, 5.0), (4.0, 5.5)       # ref box (0.05,0)-(11.95,7) -> (1.05,0.5)-(12.95,7.5)
SCALE_FROM, SCALE_TO = (1.05, 0.5), (3.05, 1.5)   # top-left handle; anchor bottom-right (12.95, 7.5)
BOX2 = (3.05, 1.5, 12.95, 7.5)                    # free (non-uniform) scale result: sx 9.9/11.9, sy 6/7
C2 = ((BOX2[0] + BOX2[2]) / 2, (BOX2[1] + BOX2[3]) / 2)       # (8.0, 4.5) rotation centre
ROT_DEG = 15.0
ROT_FROM = (BOX2[0] - 0.24, BOX2[1])              # just outside the top-left corner: rotate zone, not a handle


def _rot_target():
    dx, dy = ROT_FROM[0] - C2[0], ROT_FROM[1] - C2[1]
    a = math.radians(ROT_DEG)                     # Qt y-down: (x cos - y sin, x sin + y cos)
    rx, ry = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
    return (round(C2[0] + 0.8 * rx, 4), round(C2[1] + 0.8 * ry, 4))   # same ray, a bit closer to the centre


ROT_TO = _rot_target()                            # ~ (4.6106, 1.1072)
_HW, _HH = (BOX2[2] - BOX2[0]) / 2, (BOX2[3] - BOX2[1]) / 2
_c, _s = math.cos(math.radians(ROT_DEG)), math.sin(math.radians(ROT_DEG))
BOX3_TL = (round(C2[0] - (_HW * _c + _HH * _s), 4), round(C2[1] - (_HW * _s + _HH * _c), 4))   # ~ (2.4422, 0.3211)
PROP_FROM = BOX3_TL                               # top-left handle of the rotated reference's bounding box
PROP_TO = (round(BOX3_TL[0] + 1.0, 4), round(BOX3_TL[1] + 0.5, 4))  # asks for sx 0.910, sy 0.940 -> both 0.940
CTRL_PT = (9.0, 4.5)                              # inside the (rotated) art reference, far from the ellipse
LOCKDRAG_TO = (10.0, 5.2)
CTRLDRAG_TO = (9.5, 4.8)
CMP_PICK = W("cmp_view", 0.5, 0.5, dy=-40)        # 20 logical px above the compare-view centre: inside the pupil

POPUP_IMPORT = "popup:导入参考图…（可多选：立绘、模型照片）"
POPUP_HALF = "popup:图稿半透明（描摹用，不影响导出）"

PUPIL = "#252942"
WHITE = (255, 255, 255)
ART_COL = (37, 41, 66)                            # #252942 drawn opaque
REF_COL = tuple(round(0.6 * c + 0.4 * 255) for c in ART_COL)        # reference pupil at 60 % over white ~ (124,127,142)
HALF_COL = tuple(round(0.5 * a + 0.5 * b) for a, b in zip(ART_COL, REF_COL))   # art at 50 % over that ~ (81,84,104)
CMP_BG = (70, 70, 76)                             # compare-view background colour


def _st(name):
    return {"op": "state", "name": name}


def ops():
    return [
        {"op": "start"},
        _st("s0"),
        # --- a small ellipse over the future pupil position (tool button, then D = white fill + black stroke)
        {"op": "click", "at": W("tool:ellipse")},
        {"op": "drag", "from": mm(*ELL_A), "to": mm(*ELL_B)},
        _st("ell"),
        {"op": "key", "key": "D"},                           # v2.3: D sets the swatches; the bucket fills
        {"op": "key", "key": "K"},
        {"op": "click", "at": mm(ELL_B[0], ELL_C[1]), "after": 300},
        _st("ellD"),
        {"op": "key", "key": "V"},
        # --- Ctrl+I -> native file dialog -> type full path + Enter
        {"op": "key", "key": "I", "mods": "ctrl", "after": 1500},
        {"op": "windows"},
        {"op": "shot", "name": "dlg_art"},
        {"op": "type", "text": REF_ART, "after": 400},
        {"op": "key", "key": "ENTER", "after": 1500},
        {"op": "windows"},
        _st("imp"),
        {"op": "shot", "name": "imp", "region": "canvas"},
        # --- transform box on the reference: move
        {"op": "hover", "at": mm(*MOVE_FROM), "ms": 300},
        _st("h_move"),
        {"op": "drag", "from": mm(*MOVE_FROM), "to": mm(*MOVE_TO)},
        _st("mv"),
        # corner scale (unrotated reference: free, non-uniform)
        {"op": "hover", "at": mm(*SCALE_FROM), "ms": 300},
        _st("h_scale"),
        {"op": "drag", "from": mm(*SCALE_FROM), "to": mm(*SCALE_TO)},
        _st("sc"),
        # rotate from outside the top-left corner
        {"op": "hover", "at": mm(*ROT_FROM), "ms": 300},
        _st("h_rot"),
        {"op": "shot", "name": "rot_cursor", "region": "canvas", "cursor": True},
        {"op": "drag", "from": mm(*ROT_FROM), "to": mm(*ROT_TO)},
        _st("rot"),
        # corner scale of the rotated reference: proportional only
        {"op": "hover", "at": mm(*PROP_FROM), "ms": 300},
        _st("h_prop"),
        {"op": "drag", "from": mm(*PROP_FROM), "to": mm(*PROP_TO)},
        _st("prop"),
        {"op": "shot", "name": "prop", "region": "canvas"},
        # --- second reference via File menu -> import (mouse on the menu), native dialog
        {"op": "click", "at": W("menu:file"), "after": 500},
        _st("filemenu"),
        {"op": "click", "at": W(POPUP_IMPORT), "after": 1500},
        {"op": "windows"},
        {"op": "shot", "name": "dlg_photo"},
        {"op": "type", "text": REF_PHOTO, "after": 400},
        {"op": "key", "key": "ENTER", "after": 1500},
        {"op": "windows"},
        _st("imp2"),
        {"op": "shot", "name": "imp2", "region": "window"},
        {"op": "shot", "name": "cmp_a", "region": "cmp_view"},
        # --- compare window: Alt+click picks the original colour into the fill swatch (nothing selected)
        {"op": "click", "at": CMP_PICK, "mods": "alt", "after": 300},
        _st("pick1"),
        # flip
        {"op": "click", "at": W("btn:compare:翻转")},
        _st("flip"),
        {"op": "shot", "name": "cmp_b", "region": "cmp_view"},
        # wheel zoom over the compare view
        {"op": "wheel", "at": W("cmp_view"), "delta": 120, "repeat": 3},
        _st("zoom"),
        {"op": "shot", "name": "cmp_c", "region": "cmp_view"},
        # select the (white) ellipse on the canvas, then Alt-hover the compare view (pick cursor) and Alt+click it
        {"op": "click", "at": mm(*ELL_C)},
        _st("selell"),
        {"op": "keydown", "key": "ALT"},
        {"op": "move", "at": CMP_PICK},
        {"op": "shot", "name": "cmp_alt_cursor", "region": "dock:compare", "cursor": True},
        {"op": "keyup", "key": "ALT"},
        _st("after_alt"),
        {"op": "click", "at": CMP_PICK, "mods": "alt", "after": 300},
        _st("pick2"),
        {"op": "shot", "name": "pick2", "region": "window"},
        # v2.3: the eyedropper only loads the swatch; fill the selected ellipse with the bucket
        {"op": "key", "key": "K"},
        {"op": "click", "at": mm(*ELL_C), "after": 300},
        _st("pick2b"),
        {"op": "key", "key": "V"},
        # --- reference list: click selects, checkbox hides
        {"op": "click", "at": W("ref:0")},
        _st("rl_sel"),
        {"op": "click", "at": W("ref:1:check"), "after": 500},
        _st("rl_hide"),
        {"op": "shot", "name": "rl_hide", "region": "window"},
        # --- props page: opacity slider drag = one undo step
        {"op": "click", "at": W("ref:0")},
        _st("op0"),
        {"op": "drag", "from": W("r_opacity", 0.985), "to": W("r_opacity", 0.3), "after": 400},
        _st("op1"),
        {"op": "shot", "name": "op1", "region": "canvas"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        _st("op2"),
        # --- lock: no longer selectable / draggable on the canvas
        {"op": "click", "at": W("r_lock", 0.0, 0.5, dx=16)},
        _st("lock"),
        {"op": "click", "at": mm(*CTRL_PT), "mods": "ctrl"},
        _st("lk_click"),
        {"op": "drag", "from": mm(*CTRL_PT), "to": mm(*LOCKDRAG_TO), "mods": "ctrl"},
        _st("lk_drag"),
        # unlock again (select via the list, untick lock)
        {"op": "click", "at": W("ref:0")},
        _st("ul_sel"),
        {"op": "click", "at": W("r_lock", 0.0, 0.5, dx=16)},
        _st("unlock"),
        # --- Ctrl+click selects a reference on the canvas; Ctrl+drag now moves it (contrast with the locked case)
        {"op": "key", "key": "A", "mods": "ctrl+shift"},
        _st("desel"),
        {"op": "click", "at": mm(*CTRL_PT), "mods": "ctrl"},
        _st("ctrlsel"),
        {"op": "shot", "name": "ctrlsel", "region": "canvas"},
        {"op": "key", "key": "A", "mods": "ctrl+shift"},
        _st("desel2"),
        {"op": "drag", "from": mm(*CTRL_PT), "to": mm(*CTRLDRAG_TO), "mods": "ctrl"},
        _st("ctrldrag"),
        # --- 适配画板 refits
        {"op": "click", "at": W("btn:refs:适配画板")},
        _st("fit"),
        # --- delete the (hidden) photo reference with the 删除 button
        {"op": "click", "at": W("ref:1")},
        _st("sel1"),
        {"op": "click", "at": W("btn:refs:删除")},
        _st("del"),
        # --- View: outline mode (Ctrl+Shift+Y) and art half-opacity (menu)
        # v2.3: references import opaque; the user sets 60 % (slider handle + PageDown x4) before the pixel checks
        {"op": "click", "at": W("ref:0")},
        {"op": "click", "at": W("r_opacity", 0.985), "after": 300},
        {"op": "key", "key": "PGDN", "repeat": 4, "after": 1900},
        {"op": "key", "key": "A", "mods": "ctrl+shift", "after": 300},
        _st("pxn"),
        {"op": "shot", "name": "pxn", "region": "canvas"},
        {"op": "key", "key": "Y", "mods": "ctrl+shift"},
        _st("outl"),
        {"op": "shot", "name": "outl", "region": "canvas"},
        {"op": "key", "key": "Y", "mods": "ctrl+shift"},
        _st("outl_off"),
        {"op": "click", "at": W("menu:view"), "after": 500},
        _st("viewmenu"),
        {"op": "click", "at": W(POPUP_HALF)},
        _st("half"),
        {"op": "shot", "name": "half", "region": "canvas"},
        {"op": "click", "at": W("menu:view"), "after": 500},
        {"op": "click", "at": W(POPUP_HALF)},
        _st("half_off"),
        {"op": "shot", "name": "final", "region": "window"},
        {"op": "kill"},
    ]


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
    return cur


def _refs(st):
    r = _get(st, "doc", "references")
    return r if isinstance(r, list) else []


def _ref(st, i):
    rs = _refs(st)
    return rs[i] if 0 <= i < len(rs) else None


def _mat(st, i=0):
    m = _get(_ref(st, i), "matrix")
    return m if isinstance(m, list) and len(m) == 6 else None


def _box(st):
    b = _get(st, "box")
    return b if isinstance(b, list) and len(b) == 4 else None


def _close(a, b, tol):
    return a is not None and b is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _delta(a, b, key="undo"):
    x, y = _get(a, key), _get(b, key)
    return None if x is None or y is None else y - x


def _ang(m):
    return math.degrees(math.atan2(m[1], m[0])) if m else None


def _norms(m):
    return (math.hypot(m[0], m[1]), math.hypot(m[2], m[3])) if m else None


def _ellipse(st):
    for s in shapes(st):
        if s.get("type") == "ellipse":
            return s
    return None


def _fill(s):
    f = _get(s, "fill")
    return f if isinstance(f, dict) else None


def _solid(f, col):
    return f is not None and f.get("type") == "solid" and str(f.get("color", "")).lower() == col


def _norm_path(p):
    return str(p or "").replace("\\", "/").lower()


def _shot_path(r, name):
    d = getattr(r, "dir", None)
    p = os.path.join(d, name + ".png") if d else None
    return p if p and os.path.exists(p) else None


def _img(r, name):
    p = _shot_path(r, name)
    if not p:
        return None
    try:
        from PIL import Image
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def _px(r, shot, st, x, y, rad=2):
    """Median RGB of a (2*rad+1)^2 physical-pixel patch at artboard point (x, y) mm in canvas screenshot <shot>.png,
    mapped with the view transform of state st (logical viewport coords * dpr). None when not available."""
    m = _get(st, "view", "m")
    if not m or len(m) != 6:
        return None
    im = _img(r, shot)
    if im is None:
        return None
    try:
        k = float(_get(st, "view", "dpr") or 2.0)
        px = int(round((m[0] * x + m[2] * y + m[4]) * k))
        py = int(round((m[1] * x + m[3] * y + m[5]) * k))
        vals = [im.getpixel((px + dx, py + dy)) for dx in range(-rad, rad + 1) for dy in range(-rad, rad + 1)
                if 0 <= px + dx < im.size[0] and 0 <= py + dy < im.size[1]]
        if not vals:
            return None
        return tuple(sorted(c[i] for c in vals)[len(vals) // 2] for i in range(3))
    except Exception:
        return None


def _rgb_close(c, ref, tol=14):
    return c is not None and all(abs(a - b) <= tol for a, b in zip(c, ref))


def _content_frac(im, bg=CMP_BG, tol=4):
    """Fraction of pixels that are not the compare-view background (image content + scroll bars)."""
    try:
        from PIL import Image, ImageChops
        d = ImageChops.difference(im, Image.new("RGB", im.size, bg))
        r_, g, b = d.split()
        mask = ImageChops.lighter(ImageChops.lighter(r_, g), b).point(lambda v: 255 if v > tol else 0)
        return mask.histogram()[255] / float(im.size[0] * im.size[1])
    except Exception:
        return None


def _mean_diff(a, b):
    try:
        from PIL import ImageChops, ImageStat
        return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0
    except Exception:
        return None


def _windows_logs(r):
    try:
        return [e.get("res") for e in (getattr(r, "log", None) or []) if e.get("op") == "windows"]
    except Exception:
        return []


# ================================================================== checks
def check(r, ck):
    S_ = {n: r.s(n) for n in ("s0", "ell", "ellD", "imp", "h_move", "mv", "h_scale", "sc", "h_rot", "rot", "h_prop",
                              "prop", "filemenu", "imp2", "pick1", "flip", "zoom", "selell", "after_alt", "pick2", "pick2b",
                              "rl_sel", "rl_hide", "op0", "op1", "op2", "lock", "lk_click", "lk_drag", "ul_sel",
                              "unlock", "desel", "ctrlsel", "desel2", "ctrldrag", "fit", "sel1", "del", "pxn", "outl",
                              "outl_off", "viewmenu", "half", "half_off")}
    g = S_.get

    # ---------------- start + ellipse
    s0 = g("s0")
    ck(s0 is not None and _refs(s0) == [] and shapes(s0) == [] and _get(s0, "tool") == "select"
       and _get(s0, "style", "fill", "type") == "none",
       "start: blank document, no references, select tool, no-fill default style",
       s0 and (len(_refs(s0)), len(shapes(s0)), _get(s0, "tool"), _get(s0, "style")))
    e = _ellipse(g("ell"))
    ck(e is not None and _close(_get(e, "ellipse"), [ELL_C[0], ELL_C[1], 0.25, 0.25], 0.05),
       "setup: ellipse drawn over the pupil position (centre 6.0,2.7 r 0.25)", _get(e, "ellipse"))
    eD = _ellipse(g("ellD"))
    ck(_solid(_fill(eD), "#ffffff") and _delta(g("ell"), g("ellD")) == 1,
       "setup: D gives the selected ellipse a white fill (one undo step)", (_fill(eD), _delta(g("ell"), g("ellD"))))
    eid = _get(eD, "id") if eD else _get(e, "id")

    # ---------------- Ctrl+I import (native dialog)
    imp = g("imp")
    r0 = _ref(imp, 0)
    ck(len(_refs(imp)) == 1 and _get(r0, "name") == "art" and _norm_path(_get(r0, "path")).endswith("/ref/art.png"),
       "Ctrl+I + typed path + Enter imports art.png as a reference",
       imp and [(x.get("name"), x.get("path")) for x in _refs(imp)])
    ck(_close(_mat(imp), M0, 1e-3) and abs((_mat(imp) or [0])[0] - S) < 1e-6,
       "import: reference fitted to the artboard (matrix [s,0,0,s,0.05,0], s=7/480)", _mat(imp))
    ck(r0 is not None and abs(_get(r0, "opacity", default=-1) - 1.0) < 1e-6 and _get(r0, "visible") is True
       and _get(r0, "locked") is False, "import: opaque by default (v2.3), visible, unlocked",
       r0 and (r0.get("opacity"), r0.get("visible"), r0.get("locked")))
    ck(_get(imp, "sel_ref") == 0 and _get(imp, "sel") == [] and _get(imp, "page") == 2 and _get(imp, "tool") == "select",
       "import: new reference selected (sel_ref 0, props page 2, select tool)",
       imp and (imp.get("sel_ref"), imp.get("sel"), imp.get("page"), imp.get("tool")))
    ck(_get(imp, "p_title") == "参考图：art" and "816×480" in str(_get(imp, "p_info", default="")),
       "import: props title/info describe the reference bitmap", imp and (imp.get("p_title"), imp.get("p_info")))
    ck(_get(imp, "refs_list") == ["art"] and _get(imp, "cmp_index") == 0 and _get(imp, "cmp_items") == ["（不显示）", "art"]
       and _get(imp, "cmp_loaded") is False, "import: listed; first reference does not switch the compare window yet",
       imp and (imp.get("refs_list"), imp.get("cmp_index"), imp.get("cmp_items"), imp.get("cmp_loaded")))
    ck(_delta(g("ellD"), imp) == 1, "import is one undo step", _delta(g("ellD"), imp))
    ck(_close(_box(imp), [0.05, 0.0, 11.9, 7.0], 0.01), "import: transform box around the reference", _box(imp))
    wl = _windows_logs(r)
    ck(True, "OBSERVE: top-level windows while the Ctrl+I file dialog was open / after Enter",
       wl[:2] if wl else None)
    c_ell, c_pup = _px(r, "imp", imp, *ELL_C), _px(r, "imp", imp, *PUPIL_ONLY)
    if c_ell is None or c_pup is None:
        ck(True, "OBSERVE: z-order pixel check skipped (screenshot/state/PIL missing)", (c_ell, c_pup))
    else:
        ck(_rgb_close(c_pup, ART_COL), "z-order: reference drawn above the white artboard (opaque pupil ~ %s)" % (ART_COL,),
           c_pup)
        ck(_rgb_close(c_ell, WHITE, 10), "z-order: art drawn above the reference (white ellipse stays white)", c_ell)

    # ---------------- move
    ck(_get(g("h_move"), "cursor_shape") == 9, "hover inside the reference box shows the move cursor (SizeAll)",
       _get(g("h_move"), "cursor_shape"))
    mv = g("mv")
    m = _mat(mv)
    ck(m is not None and abs(m[4] - 1.05) <= 0.05 and abs(m[5] - 0.5) <= 0.05 and _close(m[:4], M0[:4], 1e-6),
       "drag inside the box moves the reference by (1, 0.5) mm", m)
    ck(_close(_box(mv), [1.05, 0.5, 11.9, 7.0], 0.05) and _delta(imp, mv) == 1, "move: box follows, one undo step",
       (_box(mv), _delta(imp, mv)))

    # ---------------- corner scale (free)
    ck(_get(g("h_scale"), "cursor_shape") == 8, "hover on the top-left handle shows the diagonal resize cursor",
       _get(g("h_scale"), "cursor_shape"))
    sc = g("sc")
    b = _box(sc)
    ck(b is not None and abs(b[0] - 3.05) <= 0.05 and abs(b[1] - 1.5) <= 0.05 and abs(b[0] + b[2] - 12.95) <= 0.05
       and abs(b[1] + b[3] - 7.5) <= 0.05, "corner scale: top-left to the drop point, opposite corner anchored", b)
    m = _mat(sc)
    ratio = (m[0] / m[3]) if m and abs(m[3]) > 1e-12 else None
    ck(m is not None and abs(m[1]) < 1e-9 and abs(m[2]) < 1e-9 and ratio is not None and abs(ratio - (9.9 / 11.9) / (6 / 7.0)) < 0.01,
       "corner scale of an unrotated reference is free (non-uniform sx 0.832, sy 0.857)", (m, ratio))
    ck(_delta(mv, sc) == 1, "scale: one undo step", _delta(mv, sc))

    # ---------------- rotate
    ck(_get(g("h_rot"), "cursor_shape") == 24, "hover just outside the corner shows the rotate (bitmap) cursor",
       _get(g("h_rot"), "cursor_shape"))
    rot = g("rot")
    m2, m3 = _mat(sc), _mat(rot)
    ang = _ang(m3)
    ck(ang is not None and abs(ang - ROT_DEG) <= 0.8, "rotate: reference turned by ~%g deg" % ROT_DEG, ang)
    n2, n3 = _norms(m2), _norms(m3)
    ck(n2 is not None and n3 is not None and abs(n3[0] / n2[0] - 1) < 0.005 and abs(n3[1] / n2[1] - 1) < 0.005,
       "rotate: no scaling while rotating", (n2, n3))
    b2, b3 = _box(sc), _box(rot)
    ck(b2 is not None and b3 is not None and abs((b3[0] + b3[2] / 2) - (b2[0] + b2[2] / 2)) <= 0.05
       and abs((b3[1] + b3[3] / 2) - (b2[1] + b2[3] / 2)) <= 0.05, "rotate: about the box centre (8, 4.5)", (b2, b3))
    ck(_delta(sc, rot) == 1, "rotate: one undo step", _delta(sc, rot))

    # ---------------- proportional-only scaling of a rotated reference
    ck(_get(g("h_prop"), "cursor_shape") == 8, "hover on the rotated box's top-left handle shows the resize cursor",
       _get(g("h_prop"), "cursor_shape"))
    prop = g("prop")
    m4 = _mat(prop)
    n4 = _norms(m4)
    ck(m4 is not None and ang is not None and abs(_ang(m4) - ang) <= 0.1,
       "rotated reference scale keeps the angle", (ang, _ang(m4)))
    if n3 and n4:
        dot = (m4[0] * m4[2] + m4[1] * m4[3]) / (n4[0] * n4[1])
        ck(abs(dot) < 1e-3 and abs((n4[0] / n4[1]) / (n3[0] / n3[1]) - 1) < 0.003 and n4[0] < n3[0] * 0.99,
           "rotated reference scales proportionally only (no shear, same x/y ratio, smaller)",
           {"dot": dot, "ratio_before": n3[0] / n3[1], "ratio_after": n4[0] / n4[1], "k": n4[0] / n3[0]})
    else:
        ck(False, "rotated reference scales proportionally only", (n3, n4))
    b4 = _box(prop)
    if b3 and b4:
        ax, ay = b3[0] + b3[2], b3[1] + b3[3]
        kx, ky = (ax - PROP_TO[0]) / (ax - b3[0]), (ay - PROP_TO[1]) / (ay - b3[1])
        k = kx if abs(kx) > abs(ky) else ky
        ck(abs(b4[0] + b4[2] - ax) <= 0.05 and abs(b4[1] + b4[3] - ay) <= 0.05,
           "proportional scale: opposite corner anchored", (b3, b4))
        ck(abs(b4[2] - b3[2] * k) <= 0.06 and abs(b4[3] - b3[3] * k) <= 0.06 and b4[0] < PROP_TO[0] - 0.2,
           "proportional scale uses the larger factor (%.3f), x does not follow the pointer (free would give x %.3f)"
           % (k, PROP_TO[0]), {"box": b4, "k": k, "kx": kx, "ky": ky})
    else:
        ck(False, "proportional scale box", (b3, b4))
    ck(_delta(rot, prop) == 1, "proportional scale: one undo step", _delta(rot, prop))

    # ---------------- import via File menu
    fm = g("filemenu")
    items = _get(fm, "popup", "items") or []
    ck(POPUP_IMPORT[len("popup:"):] in items, "File menu opens with the import-reference item", items)
    imp2 = g("imp2")
    r1 = _ref(imp2, 1)
    ck(len(_refs(imp2)) == 2 and _get(r1, "name") == "photo" and _norm_path(_get(r1, "path")).endswith("/ref/photo.png")
       and _close(_mat(imp2, 1), M0, 1e-3), "File -> import: photo.png added as second reference, fitted",
       imp2 and [(x.get("name"), x.get("path"), x.get("matrix")) for x in _refs(imp2)])
    ck(_close(_mat(imp2, 0), _mat(prop, 0), 1e-9), "second import leaves the first reference where it was",
       (_mat(prop), _mat(imp2)))
    ck(_get(imp2, "sel_ref") == 1 and _get(imp2, "page") == 2 and _delta(prop, imp2) == 1,
       "second import: new reference selected, one undo step", imp2 and (imp2.get("sel_ref"), imp2.get("page"),
                                                                          _delta(prop, imp2)))
    ck(_get(imp2, "cmp_index") == 1 and _get(imp2, "cmp_loaded") is True
       and _get(imp2, "cmp_items") == ["（不显示）", "art", "photo"] and _get(imp2, "cmp_flipped") is False,
       "compare window now shows a reference (cmp_index 1 = art)",
       imp2 and (imp2.get("cmp_index"), imp2.get("cmp_loaded"), imp2.get("cmp_items"), imp2.get("cmp_flipped")))
    ck("cmp_view" in (_get(imp2, "widgets") or {}) and "dock:compare" in (_get(imp2, "widgets") or {}),
       "compare dock is visible", sorted(k for k in (_get(imp2, "widgets") or {}) if "compare" in k or "cmp" in k))

    # ---------------- compare pick 1: nothing selected -> fill swatch
    p1 = g("pick1")
    ck(_solid(_get(p1, "style", "fill"), PUPIL) and _get(p1, "active_swatch") == "fill",
       "Alt+click in the compare view picks the original pupil colour %s into the fill swatch" % PUPIL,
       p1 and (p1.get("style"), p1.get("active_swatch")))
    ck(PUPIL in str(_get(p1, "tip", default="")) and "原图颜色" in str(_get(p1, "tip", default="")),
       "status tip names the compare-window original colour", _get(p1, "tip"))
    ck(_delta(imp2, p1) == 0 and _solid(_fill(_ellipse(p1)), "#ffffff"),
       "pick with nothing selected changes no shape (no undo step)", (_delta(imp2, p1), _fill(_ellipse(p1))))

    # ---------------- flip
    fl = g("flip")
    ck(_get(fl, "cmp_flipped") is True and _get(fl, "cmp_loaded") is True, "翻转 button flips the compare view",
       fl and (fl.get("cmp_flipped"), fl.get("cmp_loaded")))
    ia, ib, ic = _img(r, "cmp_a"), _img(r, "cmp_b"), _img(r, "cmp_c")
    if ia is not None and ib is not None and ia.size == ib.size:
        try:
            from PIL import ImageOps
            d_same, d_mirr = _mean_diff(ia, ib), _mean_diff(ImageOps.mirror(ia), ib)
        except Exception:
            d_same = d_mirr = None
        if d_same is not None and d_mirr is not None:
            ck(d_same > 3 and d_mirr < 0.5 * d_same, "compare screenshot after 翻转 is the mirror image of before",
               {"diff_plain": round(d_same, 2), "diff_vs_mirror": round(d_mirr, 2)})
        else:
            ck(True, "OBSERVE: flip screenshot comparison unavailable", None)
    else:
        ck(True, "OBSERVE: flip screenshot comparison skipped (missing/size mismatch)",
           (ia and ia.size, ib and ib.size))

    # ---------------- wheel zoom
    zm = g("zoom")
    ck(_get(zm, "cmp_flipped") is True and _get(zm, "cmp_index") == 1, "wheel over the compare view keeps image and flip",
       zm and (zm.get("cmp_flipped"), zm.get("cmp_index")))
    if ib is not None and ic is not None and ib.size == ic.size:
        fb, fc = _content_frac(ib), _content_frac(ic)
        ck(fb is not None and fc is not None and fc > fb + 0.05,
           "mouse wheel over the compare view zooms in (image fills more of the view)", (fb, fc))
    else:
        ck(True, "OBSERVE: zoom screenshot comparison skipped (missing/size mismatch)", (ib and ib.size, ic and ic.size))

    # ---------------- compare pick 2: selected shape
    se = g("selell")
    ck(_get(se, "sel") == [eid] and _get(se, "sel_ref") is None
       and _delta(p1, se) == 0, "clicking the white ellipse selects it (reference deselected; swatches keep the picked colour)",
       se and (se.get("sel"), se.get("sel_ref"), se.get("style"), _delta(p1, se)))
    aa = g("after_alt")
    ck(_get(aa, "sel") == [eid], "Alt press/release over the compare view keeps the shape selected", _get(aa, "sel"))
    ck(True, "OBSERVE: after Alt hover+release: popup / focus / active window",
       aa and {"popup": aa.get("popup"), "focus": aa.get("focus"), "active": aa.get("active_window")})
    p2 = g("pick2")
    ep2 = shape(p2, eid) if p2 and eid is not None else None
    ck(_solid(_fill(ep2), "#ffffff") and _solid(_get(p2, "style", "fill"), PUPIL) and _delta(se, p2) == 0,
       "Alt+click in the (flipped, zoomed) compare view puts the original colour into the swatch only (shape unchanged)",
       (_fill(ep2), _get(p2, "style", "fill"), _delta(se, p2)))
    p2b = g("pick2b")
    ep2b = shape(p2b, eid) if p2b and eid is not None else None
    ck(_solid(_fill(ep2b), PUPIL) and _delta(p2, p2b) == 1 and _get(p2b, "sel") == [eid],
       "bucket click then fills the selected shape with the picked colour (one undo step)",
       (_fill(ep2b), _delta(p2, p2b), _get(p2b, "sel")))

    # ---------------- reference list
    rs = g("rl_sel")
    ck(_get(rs, "sel_ref") == 0 and _get(rs, "sel") == [] and _get(rs, "page") == 2 and _get(rs, "p_title") == "参考图：art",
       "clicking a reference in the list selects it (props page 2)",
       rs and (rs.get("sel_ref"), rs.get("sel"), rs.get("page"), rs.get("p_title")))
    rh = g("rl_hide")
    ck(_get(_ref(rh, 1), "visible") is False and _get(_ref(rh, 0), "visible") is True and _delta(rs, rh) == 1,
       "unticking a reference's checkbox hides it (one undo step)",
       ([x.get("visible") for x in _refs(rh)], _delta(rs, rh)))
    ck(True, "OBSERVE: selection after clicking the checkbox of row 1", rh and {"sel_ref": rh.get("sel_ref"),
                                                                            "refs_list": rh.get("refs_list")})

    # ---------------- opacity slider
    o0, o1, o2 = g("op0"), g("op1"), g("op2")
    ck(_get(o0, "sel_ref") == 0 and _get(o0, "props", "r_opacity") == 100, "props page shows the reference opacity 100",
       o0 and (o0.get("sel_ref"), _get(o0, "props", "r_opacity")))
    op = _get(_ref(o1, 0), "opacity")
    ck(op is not None and 0.10 <= op <= 0.50, "dragging the opacity slider lowers the reference opacity", op)
    ck(op is not None and _get(o1, "props", "r_opacity") == int(round(op * 100)), "slider and document agree",
       (_get(o1, "props", "r_opacity"), op))
    ck(_delta(o0, o1) == 1 and _get(o1, "redo") == 0, "the whole slider drag is ONE undo step",
       (_delta(o0, o1), _get(o1, "redo")))
    ck(abs((_get(_ref(o2, 0), "opacity") or -1) - 1.0) < 1e-6 and _delta(o0, o2) == 0 and _get(o2, "redo") == 1
       and _get(o2, "props", "r_opacity") == 100, "one Ctrl+Z restores opacity 1.0",
       (_get(_ref(o2, 0), "opacity"), _delta(o0, o2), _get(o2, "redo"), _get(o2, "props", "r_opacity")))

    # ---------------- lock
    lk = g("lock")
    rl0 = (_get(lk, "refs_list") or [""])[0]
    ck(_get(_ref(lk, 0), "locked") is True and _get(lk, "props", "r_lock") is True and str(rl0).endswith("[锁定]")
       and _box(lk) is None and _delta(o2, lk) == 1, "lock checkbox locks the reference (list shows [锁定], no box)",
       lk and (_get(_ref(lk, 0), "locked"), _get(lk, "props", "r_lock"), rl0, _box(lk), _delta(o2, lk)))
    lc = g("lk_click")
    ck(lc is not None and _get(lc, "sel_ref") is None and _get(lc, "page") != 2,
       "Ctrl+click on a locked reference does not select it", lc and (lc.get("sel_ref"), lc.get("page")))
    ld = g("lk_drag")
    ck(ld is not None and _close(_mat(ld), _mat(lk), 1e-9) and _delta(lk, ld) == 0 and _get(ld, "sel_ref") is None
       and _get(ld, "sel") == [], "Ctrl+drag on a locked reference does not move it",
       (_mat(lk), _mat(ld), _delta(lk, ld), _get(ld, "sel_ref"), _get(ld, "sel")))
    us, ul = g("ul_sel"), g("unlock")
    ck(_get(us, "sel_ref") == 0 and _get(us, "page") == 2, "a locked reference can still be selected in the list",
       us and (us.get("sel_ref"), us.get("page")))
    ck(_get(_ref(ul, 0), "locked") is False and _box(ul) is not None and (_get(ul, "refs_list") or [""])[0] == "art"
       and _delta(us, ul) == 1, "unticking lock unlocks it (box back)",
       ul and (_get(_ref(ul, 0), "locked"), _box(ul), ul.get("refs_list"), _delta(us, ul)))

    # ---------------- Ctrl+click / Ctrl+drag on the canvas
    ds, cs = g("desel"), g("ctrlsel")
    ck(_get(ds, "sel_ref") is None and _box(ds) is None, "Ctrl+Shift+A deselects the reference",
       ds and (ds.get("sel_ref"), _box(ds)))
    ck(_get(cs, "sel_ref") == 0 and _get(cs, "page") == 2 and _close(_box(cs), _box(prop), 0.01),
       "Ctrl+click on the canvas selects the reference under the pointer",
       cs and (cs.get("sel_ref"), cs.get("page"), _box(cs)))
    ck(_delta(ds, cs) == 0 and _close(_mat(cs), _mat(ul), 1e-9), "Ctrl+click without moving changes nothing",
       (_delta(ds, cs), _mat(ul), _mat(cs)))
    d2, cd = g("desel2"), g("ctrldrag")
    mb, ma = _mat(d2), _mat(cd)
    ck(mb is not None and ma is not None and abs((ma[4] - mb[4]) - (CTRLDRAG_TO[0] - CTRL_PT[0])) <= 0.05
       and abs((ma[5] - mb[5]) - (CTRLDRAG_TO[1] - CTRL_PT[1])) <= 0.05 and _close(ma[:4], mb[:4], 1e-9)
       and _get(cd, "sel_ref") == 0 and _delta(d2, cd) == 1,
       "Ctrl+drag on an unlocked, unselected reference selects and moves it (contrast with locked)",
       (mb, ma, _get(cd, "sel_ref"), _delta(d2, cd)))

    # ---------------- 适配画板
    ft = g("fit")
    ck(_close(_mat(ft), M0, 1e-3) and abs((_mat(ft) or [0])[0] - S) < 1e-6 and _close(_box(ft), [0.05, 0, 11.9, 7], 0.01)
       and _delta(cd, ft) == 1, "适配画板 refits the selected reference to the artboard (rotation removed)",
       (_mat(ft), _box(ft), _delta(cd, ft)))

    # ---------------- delete
    s1, dl = g("sel1"), g("del")
    ck(_get(s1, "sel_ref") == 1, "list click selects the hidden photo reference", _get(s1, "sel_ref"))
    ck(len(_refs(dl)) == 1 and _get(_ref(dl, 0), "name") == "art" and _get(dl, "refs_list") == ["art"]
       and _get(dl, "sel_ref") is None and _delta(s1, dl) == 1, "删除 button deletes the selected reference (one undo step)",
       dl and ([x.get("name") for x in _refs(dl)], dl.get("refs_list"), dl.get("sel_ref"), _delta(s1, dl)))
    ck(_get(dl, "cmp_items") == ["（不显示）", "art"] and _get(dl, "cmp_index") == 1,
       "compare combo updated after delete (still shows art)", dl and (dl.get("cmp_items"), dl.get("cmp_index")))
    pn = g("pxn")
    ck(_close(_mat(pn, 0), M0, 1e-3) and abs((_get(_ref(pn, 0), "opacity") or -1) - 0.6) < 1e-6 and _get(pn, "sel_ref") is None,
       "slider handle + PageDown x4 sets the remaining reference to exactly 60 % (precondition for the pixel checks)",
       (_mat(pn, 0), _get(_ref(pn, 0), "opacity"), _get(pn, "sel_ref")))

    # ---------------- view toggles (+ pixels)
    pn, ol, oo, vm, hf, ho = g("pxn"), g("outl"), g("outl_off"), g("viewmenu"), g("half"), g("half_off")
    ck(_get(pn, "outline") is False and _get(pn, "art_opacity") == 1.0, "normal view before toggles",
       pn and (pn.get("outline"), pn.get("art_opacity")))
    ck(_get(ol, "outline") is True and _get(oo, "outline") is False, "Ctrl+Shift+Y toggles outline mode on and off",
       (_get(ol, "outline"), _get(oo, "outline")))
    ck(_get(hf, "art_opacity") == 0.5 and _get(ho, "art_opacity") == 1.0 and _get(hf, "outline") is False,
       "View -> 图稿半透明 toggles art opacity 0.5 / 1.0", (_get(hf, "art_opacity"), _get(ho, "art_opacity")))
    ck(POPUP_HALF[len("popup:"):] in (_get(vm, "popup", "items") or []), "View menu contains the half-opacity item",
       _get(vm, "popup", "items"))
    ck(_get(ho, "undo") == _get(g("pxn"), "undo") and _get(ho, "undo") is not None, "view toggles do not touch the document",
       (_get(dl, "undo"), _get(ho, "undo")))
    px = {k: (_px(r, k, g(k), *ELL_C), _px(r, k, g(k), *PUPIL_ONLY)) for k in ("pxn", "outl", "half")}
    if any(v[0] is None or v[1] is None for v in px.values()):
        ck(True, "OBSERVE: view pixel checks skipped (screenshot/state/PIL missing)", px)
    else:
        ck(_rgb_close(px["pxn"][0], ART_COL) and _rgb_close(px["pxn"][1], REF_COL),
           "normal view: picked ellipse fill opaque %s over the 60%% reference %s" % (ART_COL, REF_COL), px["pxn"])
        ck(_rgb_close(px["outl"][0], REF_COL) and _rgb_close(px["outl"][1], REF_COL),
           "outline mode: ellipse fill not drawn, the reference shows through", px["outl"])
        ck(_rgb_close(px["half"][0], HALF_COL) and _rgb_close(px["half"][1], REF_COL),
           "art half-opacity: ellipse blends 50%% with the reference (~%s)" % (HALF_COL,), px["half"])
