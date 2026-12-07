from eyedecal import core
def doc():
    d = core.new_doc(12, 7)
    L = d["layers"][0]
    a = core.new_shape(d, "path", {"type": "linear", "stops": [[0, "#ff0000"], [100, "#0000ff"]], "vector": [[2.0, 1.0], [3.0, 2.5]]}, None, "斜线性")
    a["paths"] = [{"closed": True, "nodes": [[0.5, 0.5] * 3, [5.5, 0.5] * 3, [5.5, 3.5] * 3, [0.5, 3.5] * 3]}]
    b = core.new_shape(d, "ellipse", {"type": "radial", "stops": [[0, "#ffff00"], [100, "#008000"]], "vector": [[7.5, 4.0], [8.5, 4.0]]}, None, "偏心径向")
    b["ellipse"] = [9.0, 4.5, 2.5, 2.0]
    L["shapes"] += [a, b]
    return d
