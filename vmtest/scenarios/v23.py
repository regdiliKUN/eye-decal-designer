"""v2.3 user feedback, real input: drag-and-drop a picture from another window, Ctrl+click deselect, short tool
tooltips, slanted pen cursor, eyedropper only loads the swatch (bucket fills), opaque references, scrubby zoom."""
from edtest import mm, W, shapes, REF_ART

TAG = "v23"
SETTINGS = {"continueOnError": True, "maxSeconds": 600}
SRC = {"x": 120, "y": 1380, "w": 420, "h": 260}
SRC_PT = {"px": [SRC["x"] + 210, SRC["y"] + 150]}


def ops():
    return [
        {"op": "start"},
        {"op": "state", "name": "s0"},
        # 1. drag a picture in from another window (real OLE drag, the same path as from Explorer)
        {"op": "dropsource", "path": REF_ART, **SRC},
        {"op": "shot", "name": "drag_src"},
        {"op": "dragfrom", "from": SRC_PT, "to": W("canvas")},
        {"op": "killdropsource"},
        {"op": "focus"},
        {"op": "state", "name": "dropped"},
        {"op": "shot", "name": "dropped", "region": "window"},
        # 2. Ctrl+click on the selected reference -> deselect; again -> select; Ctrl+click empty -> deselect
        {"op": "click", "at": mm(6, 3.5), "mods": "ctrl", "after": 400},
        {"op": "state", "name": "c1"},
        {"op": "click", "at": mm(6, 3.5), "mods": "ctrl", "after": 400},
        {"op": "state", "name": "c2"},
        {"op": "click", "at": W("canvas", 0.03, 0.04), "mods": "ctrl", "after": 400},
        {"op": "state", "name": "c3"},
        # 3. hover a tool button: short name tooltip + long text in the status bar
        {"op": "hover", "at": W("tool:pen"), "ms": 1800},
        {"op": "state", "name": "tip"},
        {"op": "shot", "name": "tooltip", "cursor": True},
        # 4. pen cursor over the canvas
        {"op": "click", "at": W("tool:pen")},
        {"op": "hover", "at": mm(6, 3.5), "ms": 500},
        {"op": "state", "name": "pencur"},
        {"op": "shot", "name": "pen_cursor", "region": "canvas", "cursor": True},
        {"op": "key", "key": "ESC"},
        # 5. eyedropper loads only the swatch; bucket fills
        {"op": "key", "key": "L"},
        {"op": "drag", "from": mm(1.0, 1.0), "to": mm(3.0, 3.0)},
        {"op": "key", "key": "V"},
        {"op": "state", "name": "ell"},
        {"op": "click", "at": mm(6, 3.5), "mods": "alt", "after": 400},
        {"op": "state", "name": "picked"},
        {"op": "key", "key": "K"},
        {"op": "click", "at": mm(3.0, 2.0), "after": 400},
        {"op": "state", "name": "filled"},
        # 6. zoom tool: drag right = in, right-click = out, Ctrl+0 fit
        {"op": "key", "key": "Z"},
        {"op": "state", "name": "z0"},
        {"op": "drag", "from": mm(6, 3.5), "to": W("canvas", 0.75, 0.5)},
        {"op": "state", "name": "zin"},
        {"op": "click", "at": W("canvas", 0.5, 0.5), "right": True, "after": 400},
        {"op": "state", "name": "zout"},
        {"op": "key", "key": "0", "mods": "ctrl"},
        {"op": "state", "name": "zfit"},
        {"op": "kill"},
    ]


def check(r, ck):
    g = r.s
    d = g("dropped")
    refs = (d or {}).get("doc", {}).get("references", [])
    ck(d is not None and len(refs) == 1 and refs[0].get("opacity") == 1.0,
       "drag-and-drop from another window imports the picture as an OPAQUE reference", [(x.get("name"), x.get("opacity")) for x in refs])
    ck(d is not None and d.get("sel_ref") == 0, "the dropped reference is selected", d and d.get("sel_ref"))
    for name, want, msg in (("c1", None, "Ctrl+click on the selected reference deselects it"),
                            ("c2", 0, "Ctrl+click on the reference selects it again"),
                            ("c3", None, "Ctrl+click on empty canvas deselects")):
        s = g(name)
        ck(s is not None and s.get("sel_ref") == want and s.get("sel") == [], msg, s and (s.get("sel_ref"), s.get("sel")))
    t = g("tip")
    ck(t is not None and t.get("tooltip") == "钢笔工具（P）", "hovering the pen button shows the short tooltip 钢笔工具（P）",
       t and t.get("tooltip"))
    ck(t is not None and "单击加角点" in (t.get("status_message") or ""), "the long description shows in the status bar",
       t and t.get("status_message"))
    pc = g("pencur")
    ck(pc is not None and pc.get("tool") == "pen" and pc.get("cursor_shape") == 24, "pen tool shows its bitmap cursor",
       pc and (pc.get("tool"), pc.get("cursor_shape")))
    e, p, f = g("ell"), g("picked"), g("filled")
    sh = lambda st: shapes(st)[-1] if st and shapes(st) else None
    ck(e is not None and sh(e) is not None and sh(e)["fill"]["type"] == "none" and e.get("sel") == [sh(e)["id"]],
       "setup: an unfilled ellipse is drawn and selected", e and sh(e))
    ck(p is not None and sh(p) is not None and sh(p)["fill"] == sh(e)["fill"] and p.get("undo") == e.get("undo"),
       "Alt+click (eyedropper) with a shape selected does NOT change the shape", p and (sh(p) or {}).get("fill"))
    ck(p is not None and p["style"]["fill"].get("type") == "solid" and p["style"]["fill"]["color"] != "#ffffff",
       "the picked colour goes into the fill swatch", p and p["style"]["fill"])
    ck(f is not None and sh(f) is not None and sh(f)["fill"] == p["style"]["fill"] and f.get("undo") == p.get("undo") + 1,
       "bucket click fills the shape with the picked colour (one undo step)", f and (sh(f) or {}).get("fill"))
    z0, zi, zo, zf = g("z0"), g("zin"), g("zout"), g("zfit")
    ck(z0 and zi and zi["zoom"] > z0["zoom"] * 1.5, "zoom tool: dragging right zooms in", z0 and zi and (z0["zoom"], zi["zoom"]))
    ck(zi and zo and zo["zoom"] < zi["zoom"] * 0.8, "zoom tool: right-click zooms out", zi and zo and (zi["zoom"], zo["zoom"]))
    ck(z0 and zf and abs(zf["zoom"] - z0["zoom"]) < 0.5, "Ctrl+0 fits the artboard again", z0 and zf and (z0["zoom"], zf["zoom"]))
