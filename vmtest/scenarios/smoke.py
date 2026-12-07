"""Smoke test: the runner reaches the app, coordinates map correctly, pen + undo work with real input."""
from edtest import mm, W, shapes, near

TAG = "smoke"


def ops():
    return [
        {"op": "start"},
        {"op": "state", "name": "s0"},
        {"op": "shot", "name": "s0_full"},
        {"op": "click", "at": W("tool:pen")},
        {"op": "state", "name": "tool"},
        {"op": "click", "at": mm(2, 2)},
        {"op": "drag", "from": mm(6, 1.5), "to": mm(8, 1.5)},
        {"op": "click", "at": mm(5, 5)},
        {"op": "click", "at": mm(2, 2)},
        {"op": "state", "name": "s1"},
        {"op": "shot", "name": "pen", "region": "window"},
        {"op": "key", "key": "Z", "mods": "ctrl"},
        {"op": "state", "name": "s2"},
        {"op": "key", "key": "Y", "mods": "ctrl"},
        {"op": "state", "name": "s3"},
        {"op": "key", "key": "I"},
        {"op": "hover", "at": mm(6, 3.5), "ms": 400},
        {"op": "state", "name": "pick"},
        {"op": "shot", "name": "pick_cursor", "region": "canvas", "cursor": True},
        {"op": "kill"},
    ]


def check(r, ck):
    s0, s1, s2, s3 = (r.s(k) for k in ("s0", "s1", "s2", "s3"))
    ck(s0 is not None and s0["maximized"], "app started maximized with hook", s0 and s0.get("maximized"))
    ck(r.s("tool") and r.s("tool")["tool"] == "pen", "clicking the pen tool button selects the pen", r.s("tool") and r.s("tool")["tool"])
    sh = shapes(s1)
    ck(len(sh) == 1 and sh[0]["paths"][0]["closed"] and len(sh[0]["paths"][0]["nodes"]) == 3, "pen: closed 3-node path",
       [(len(s["paths"][0]["nodes"]), s["paths"][0]["closed"]) for s in sh])
    if sh:
        n = sh[0]["paths"][0]["nodes"]
        ck(near(n[0][:2], (2, 2)) and near(n[1][:2], (6, 1.5)) and near(n[2][:2], (5, 5)), "pen: anchors where clicked", [x[:2] for x in n])
        ck(near(n[1][4:6], (8, 1.5)) and near(n[1][2:4], (4, 1.5)), "pen: drag gives symmetric handles", n[1])
    ck(s2 is not None and len(shapes(s2)) == 0 and s2["redo"] == 1, "Ctrl+Z removes the path", s2 and (len(shapes(s2)), s2["redo"]))
    ck(s3 is not None and len(shapes(s3)) == 1, "Ctrl+Y brings it back", s3 and len(shapes(s3)))
    p = r.s("pick")
    ck(p is not None and p["tool"] == "pick" and p["cursor_shape"] == 24, "I selects the eyedropper with a bitmap cursor", p and (p["tool"], p["cursor_shape"]))
