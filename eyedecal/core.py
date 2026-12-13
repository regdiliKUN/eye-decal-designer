"""EyeDecal core (format eyedecal/2): document model in millimetres, geometry, rendering, save/export.

Document
  width, height              artboard size in mm (y down, origin top-left)
  references[]               {name, path, matrix:[m11,m12,m21,m22,dx,dy], opacity, visible, locked}
  layers[] (bottom -> top)   {name, visible, locked, opacity, clip: shape id or None, shapes[]}
Shape
  {id, name, type: "path"|"ellipse", paths:[{closed, nodes:[[ax,ay,lx,ly,rx,ry]...]}] | ellipse:[cx,cy,rx,ry],
   fill: {type:"none"} | {type:"solid", color} | {type:"linear"|"radial", stops:[[pos%, hex]], vector:[[x1,y1],[x2,y2]]}
        (linear: start -> end; radial: centre -> a point on the outer circle),
   stroke: None | {color, width, cap:"round"|"flat"|"square", join:"round"|"miter"|"bevel"},
   opacity, visible, locked}
Saving writes a normal SVG (layers, clip paths, gradients, strokes) with the full document embedded in
<metadata id="eyedecal"> so the file both previews anywhere and reopens losslessly here.
"""
import copy
import json
import math
import os
import time

from .i18n import T
import re
import sys
from xml.sax.saxutils import escape

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPainterPathStroker, QPdfWriter, QPen, QRadialGradient, QTransform)

FORMAT = "eyedecal/2"
KAPPA = 0.5522847498


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for p in (os.path.join(base, name), os.path.join(base, "eyedecal", name)):
        if os.path.exists(p):
            return p
    return os.path.join(base, name)


# ================================================================ model
def new_doc(width=12.0, height=7.0):
    return {"format": FORMAT, "width": float(width), "height": float(height), "references": [],
            "layers": [new_layer(T("图层 1"))], "next_id": 1}


def new_layer(name):
    return {"name": name, "visible": True, "locked": False, "opacity": 100.0, "clip": None, "shapes": []}


def solid(color):
    return {"type": "solid", "color": QColor(color).name()}


def new_id(doc):
    i = doc.get("next_id", 1)
    doc["next_id"] = i + 1
    return i


def new_shape(doc, kind, fill=None, stroke=None, name=None):
    sid = new_id(doc)
    s = {"id": sid, "name": name or (T("路径 %d") % sid if kind == "path" else T("椭圆 %d") % sid), "type": kind,
         "fill": copy.deepcopy(fill) if fill else solid("#ffffff"), "stroke": copy.deepcopy(stroke),
         "opacity": 100.0, "visible": True, "locked": False}
    if kind == "path":
        s["paths"] = []
    else:
        s["ellipse"] = [0, 0, 1, 1]
    return s


def iter_shapes(doc):
    for li, L in enumerate(doc["layers"]):
        for s in L["shapes"]:
            yield li, L, s


def find_shape(doc, sid):
    for li, L, s in iter_shapes(doc):
        if s["id"] == sid:
            return li, s
    return None, None


def layer_of(doc, sid):
    li, _ = find_shape(doc, sid)
    return li


def remove_shape(doc, sid):
    for L in doc["layers"]:
        for i, s in enumerate(L["shapes"]):
            if s["id"] == sid:
                del L["shapes"][i]
                for L2 in doc["layers"]:
                    if L2.get("clip") == sid:
                        L2["clip"] = None
                return s
    return None


def shape_info(s):
    if s["type"] == "ellipse":
        kind = T("矢量椭圆")
    else:
        n = sum(len(p["nodes"]) for p in s["paths"])
        cl = all(p["closed"] for p in s["paths"]) if s["paths"] else False
        sub = T("，%d 段") % len(s["paths"]) if len(s["paths"]) > 1 else ""
        kind = T("矢量路径 · %d 个锚点 · %s%s") % (n, T("闭合") if cl else T("开放"), sub)
    f = s.get("fill") or {}
    fill = {"none": T("无填色"), "solid": T("纯色 %s") % f.get("color", ""), "linear": T("线性渐变 %d 色标") % len(f.get("stops", [])),
            "radial": T("径向渐变 %d 色标") % len(f.get("stops", []))}.get(f.get("type"), T("无填色"))
    st = s.get("stroke")
    stroke = T("描边 %s %.3g mm") % (st["color"], st["width"]) if st and st.get("width", 0) > 0 else T("无描边")
    return T("%s · %s · %s · 不透明度 %d%%") % (kind, fill, stroke, round(s.get("opacity", 100)))


# ================================================================ geometry
def path_qpath(p):
    nodes = p["nodes"]
    qp = QPainterPath()
    if not nodes:
        return qp
    qp.moveTo(nodes[0][0], nodes[0][1])
    n = len(nodes)
    for i in range(n if p["closed"] else n - 1):
        a, b = nodes[i], nodes[(i + 1) % n]
        qp.cubicTo(a[4], a[5], b[2], b[3], b[0], b[1])
    if p["closed"]:
        qp.closeSubpath()
    return qp


def ellipse_qpath(e):
    qp = QPainterPath()
    qp.addEllipse(QPointF(e[0], e[1]), abs(e[2]), abs(e[3]))
    return qp


def sub_qpaths(s):
    if s["type"] == "ellipse":
        return [ellipse_qpath(s["ellipse"])]
    return [path_qpath(p) for p in s["paths"] if p["nodes"]]


def shape_qpath(s):
    qp = QPainterPath()
    qp.setFillRule(Qt.WindingFill)
    for p in sub_qpaths(s):
        qp.addPath(p)
    return qp


def stroke_outline(s):
    st = s.get("stroke")
    if not st or st.get("width", 0) <= 0:
        return QPainterPath()
    ps = QPainterPathStroker()
    ps.setWidth(st["width"])
    ps.setCapStyle({"round": Qt.RoundCap, "square": Qt.SquareCap}.get(st.get("cap"), Qt.FlatCap))
    ps.setJoinStyle({"round": Qt.RoundJoin, "bevel": Qt.BevelJoin}.get(st.get("join"), Qt.MiterJoin))
    return ps.createStroke(shape_qpath(s))


def shape_bounds(s):
    r = shape_qpath(s).boundingRect()
    st = s.get("stroke")
    if st and st.get("width", 0) > 0:
        w = st["width"] / 2
        r = r.adjusted(-w, -w, w, w)
    return r


def ellipse_to_path(s):
    """Convert an ellipse shape into an equivalent 4-node bezier path (in place)."""
    if s["type"] != "ellipse":
        return s
    cx, cy, rx, ry = s["ellipse"]
    kx, ky = rx * KAPPA, ry * KAPPA
    nodes = [[cx + rx, cy, cx + rx, cy - ky, cx + rx, cy + ky],
             [cx, cy + ry, cx + kx, cy + ry, cx - kx, cy + ry],
             [cx - rx, cy, cx - rx, cy + ky, cx - rx, cy - ky],
             [cx, cy - ry, cx - kx, cy - ry, cx + kx, cy - ry]]
    s["type"] = "path"
    s["paths"] = [{"closed": True, "nodes": nodes}]
    del s["ellipse"]
    return s


def _map(t, x, y):
    p = t.map(QPointF(x, y))
    return p.x(), p.y()


def transform_shape(s, t, scale_stroke=True):
    """Apply QTransform t to a shape (in place). Ellipses stay ellipses under axis-aligned transforms.
    scale_stroke=False keeps the stroke width (Illustrator's "scale strokes" off)."""
    axis = abs(t.m12()) < 1e-12 and abs(t.m21()) < 1e-12
    if s["type"] == "ellipse":
        if axis:
            cx, cy = _map(t, s["ellipse"][0], s["ellipse"][1])
            s["ellipse"] = [cx, cy, abs(s["ellipse"][2] * t.m11()), abs(s["ellipse"][3] * t.m22())]
        else:
            ellipse_to_path(s)
    if s["type"] == "path":
        for p in s["paths"]:
            p["nodes"] = [list(_map(t, n[0], n[1]) + _map(t, n[2], n[3]) + _map(t, n[4], n[5])) for n in p["nodes"]]
    f = s["fill"]
    if is_gradient(f):
        f["vector"] = [list(_map(t, *v)) for v in f["vector"]]
    st = s.get("stroke")
    if st and scale_stroke:
        st["width"] = st["width"] * math.sqrt(abs(t.determinant()))
    return s


def is_gradient(f):
    return f.get("type") in ("linear", "radial")


def default_vector(s, angle_deg=-90.0, kind="linear"):
    r = shape_qpath(s).boundingRect()
    if kind == "radial":
        c = r.center()
        return [[c.x(), c.y()], [c.x() + max(r.width(), r.height()) / 2 or 1.0, c.y()]]
    c = r.center()
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), -math.sin(a)
    half = 0.5 * (abs(r.width() * dx) + abs(r.height() * dy)) or 1.0
    return [[c.x() - dx * half, c.y() - dy * half], [c.x() + dx * half, c.y() + dy * half]]


def vector_angle(v):
    return math.degrees(math.atan2(-(v[1][1] - v[0][1]), v[1][0] - v[0][0]))


def matrix_of(t):
    return [t.m11(), t.m12(), t.m21(), t.m22(), t.dx(), t.dy()]


def qtransform(m):
    return QTransform(m[0], m[1], m[2], m[3], m[4], m[5])


# ================================================================ rendering
def fill_brush(f, cmap=None):
    """cmap: optional colour converter (e.g. sRGB -> CMYK for a print PDF); default QColor."""
    C = cmap or QColor
    t = f.get("type")
    if t == "solid":
        return QBrush(C(f["color"]))
    if t in ("linear", "radial"):
        v = f["vector"]
        if t == "linear":
            g = QLinearGradient(QPointF(*v[0]), QPointF(*v[1]))
        else:
            g = QRadialGradient(QPointF(*v[0]), max(1e-6, math.hypot(v[1][0] - v[0][0], v[1][1] - v[0][1])))
        for pos, col in f["stops"]:
            g.setColorAt(max(0.0, min(1.0, pos / 100.0)), C(col))
        return QBrush(g)
    return QBrush(Qt.NoBrush)


def stroke_pen(st, cmap=None):
    if not st or st.get("width", 0) <= 0:
        return QPen(Qt.NoPen)
    pen = QPen((cmap or QColor)(st["color"]), st["width"])
    pen.setCapStyle({"round": Qt.RoundCap, "square": Qt.SquareCap}.get(st.get("cap"), Qt.FlatCap))
    pen.setJoinStyle({"round": Qt.RoundJoin, "bevel": Qt.BevelJoin}.get(st.get("join"), Qt.MiterJoin))
    return pen


def draw_shape(painter, s, opacity, cmap=None):
    painter.setOpacity(opacity)
    br = fill_brush(s["fill"], cmap)
    pen = stroke_pen(s.get("stroke"), cmap)
    for qp in sub_qpaths(s):                 # each sub-path is its own object, like Illustrator paths
        if br.style() != Qt.NoBrush:
            painter.setPen(Qt.NoPen)
            painter.setBrush(br)
            painter.drawPath(qp)
        if pen.style() != Qt.NoPen:
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(qp)


def clip_path_of(doc, L):
    cid = L.get("clip")
    if cid is None:
        return None
    _, cs = find_shape(doc, cid)
    return shape_qpath(cs) if cs else None


def render(doc, painter, skip_ids=(), cmap=None):
    painter.setRenderHint(QPainter.Antialiasing, True)
    base = painter.opacity()
    for L in doc["layers"]:
        if not L.get("visible", True):
            continue
        painter.save()
        cp = clip_path_of(doc, L)
        if cp is not None:
            painter.setClipPath(cp, Qt.IntersectClip)
        lo = L.get("opacity", 100.0) / 100.0
        for s in L["shapes"]:
            if not s.get("visible", True) or s["id"] in skip_ids:
                continue
            draw_shape(painter, s, base * lo * s.get("opacity", 100.0) / 100.0, cmap)
        painter.restore()
    painter.setOpacity(base)


def flatten(path, per_mm=400.0):
    """Curves -> fine polylines (0.0025 mm). Qt's boolean operations (united / subtracted / intersected) flatten
    curves themselves far too coarsely at millimetre scale - an ellipse comes back as an octagon - so flatten first."""
    out = QPainterPath()
    out.setFillRule(path.fillRule())
    inv = QTransform.fromScale(1.0 / per_mm, 1.0 / per_mm)
    for poly in path.toSubpathPolygons(QTransform.fromScale(per_mm, per_mm)):
        out.addPolygon(inv.map(poly))
        out.closeSubpath()
    return out


def silhouette(doc):
    total = QPainterPath()
    total.setFillRule(Qt.WindingFill)
    for L in doc["layers"]:
        if not L.get("visible", True):
            continue
        cp = clip_path_of(doc, L)
        for s in L["shapes"]:
            if not s.get("visible", True):
                continue
            a = QPainterPath()
            if s["fill"].get("type") != "none":
                for qp in sub_qpaths(s):                  # each sub-path is painted on its own (see draw_shape)
                    a.addPath(flatten(qp))
            so = stroke_outline(s)
            if not so.isEmpty():
                a.addPath(flatten(so))
            a.setFillRule(Qt.WindingFill)
            a = a.simplified()
            if cp is not None:
                a = a.intersected(flatten(cp))
            total.addPath(a)
    return total.simplified()


def _page_transform(doc, scale, bleed, mirror):
    t = QTransform()
    t.scale(scale, scale)
    t.translate(bleed, bleed)
    if mirror:
        t = QTransform(-1, 0, 0, 1, doc["width"], 0) * t
    return t


def render_image(doc, px_width, mirror=False, underlay=False, bleed=0.0, background=None):
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    scale = px_width / W
    img = QImage(max(1, int(round(W * scale))), max(1, int(round(H * scale))), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(background) if background else Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setTransform(_page_transform(doc, scale, bleed, mirror))
    if underlay:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(silhouette(doc))
    else:
        render(doc, p)
    p.end()
    return img


# ================================================================ export
def export_png(doc, path, dpi=1200, mirror=False, underlay=False, bleed=0.0):
    px = int(round((doc["width"] + 2 * bleed) / 25.4 * dpi))
    img = render_image(doc, px, mirror=mirror, underlay=underlay, bleed=bleed)
    dpm = int(round(dpi / 0.0254))
    img.setDotsPerMeterX(dpm)
    img.setDotsPerMeterY(dpm)
    if not img.save(path):
        raise IOError(T("写不了文件：") + path)
    return img.width(), img.height()


def export_pdf(doc, path, mirror=False, underlay=False, bleed=0.0):
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    pdf = QPdfWriter(path)
    pdf.setPageSize(QPageSize(QSizeF(W, H), QPageSize.Millimeter, "decal"))
    pdf.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    pdf.setResolution(2400)
    p = QPainter(pdf)
    p.setTransform(_page_transform(doc, 2400 / 25.4, bleed, mirror))
    if underlay:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#000000"))
        p.drawPath(silhouette(doc))
    else:
        render(doc, p)
    p.end()


def _svg_d(p):
    n = p["nodes"]
    if not n:
        return ""
    out = ["M%.5f %.5f" % (n[0][0], n[0][1])]
    for i in range(len(n) if p["closed"] else len(n) - 1):
        a, b = n[i], n[(i + 1) % len(n)]
        out.append("C%.5f %.5f %.5f %.5f %.5f %.5f" % (a[4], a[5], b[2], b[3], b[0], b[1]))
    if p["closed"]:
        out.append("Z")
    return " ".join(out)


def _svg_shape_el(s, ids):
    f = s["fill"]
    if f.get("type") == "solid":
        fill = f["color"]
    elif is_gradient(f):
        fill = "url(#%s)" % ids["grad"][s["id"]]
    else:
        fill = "none"
    attrs = ['fill="%s"' % fill]
    st = s.get("stroke")
    if st and st.get("width", 0) > 0:
        attrs.append('stroke="%s" stroke-width="%.5f" stroke-linecap="%s" stroke-linejoin="%s"'
                     % (st["color"], st["width"], {"round": "round", "square": "square"}.get(st.get("cap"), "butt"),
                        st.get("join", "miter")))
    op = s.get("opacity", 100.0) / 100.0
    if op < 0.999:
        attrs.append('opacity="%.3f"' % op)
    if not s.get("visible", True):
        attrs.append('display="none"')
    a = " ".join(attrs)
    name = escape(s.get("name", ""), {'"': "&quot;"})
    if s["type"] == "ellipse":
        cx, cy, rx, ry = s["ellipse"]
        return ['<ellipse id="s%d" data-name="%s" cx="%.5f" cy="%.5f" rx="%.5f" ry="%.5f" %s/>' % (s["id"], name, cx, cy, abs(rx), abs(ry), a)]
    els = []
    for k, p in enumerate(s["paths"]):
        sid = "s%d" % s["id"] if k == 0 else "s%d_%d" % (s["id"], k)
        els.append('<path id="%s" data-name="%s" d="%s" %s/>' % (sid, name, _svg_d(p), a))
    return els


def svg_text(doc, mirror=False, with_metadata=True):
    W, H = doc["width"], doc["height"]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!-- 眼贴设计器 EyeDecal: 普通 SVG 矢量图；metadata 里存着可再编辑的完整数据 -->',
           '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
           'width="%.4fmm" height="%.4fmm" viewBox="0 0 %.5f %.5f">' % (W, H, W, H)]
    if with_metadata:
        meta = json.dumps(doc, ensure_ascii=False).replace("]]>", "]]]]><![CDATA[>")
        out.append('<metadata id="eyedecal"><![CDATA[%s]]></metadata>' % meta)
    ids = {"grad": {}, "clip": {}}
    out.append("<defs>")
    for li, L, s in iter_shapes(doc):
        if is_gradient(s["fill"]):
            gid = "g%d" % s["id"]
            ids["grad"][s["id"]] = gid
            v = s["fill"]["vector"]
            if s["fill"]["type"] == "linear":
                out.append('<linearGradient id="%s" gradientUnits="userSpaceOnUse" x1="%.5f" y1="%.5f" x2="%.5f" y2="%.5f">'
                           % (gid, v[0][0], v[0][1], v[1][0], v[1][1]))
            else:
                out.append('<radialGradient id="%s" gradientUnits="userSpaceOnUse" cx="%.5f" cy="%.5f" r="%.5f">'
                           % (gid, v[0][0], v[0][1], max(1e-6, math.hypot(v[1][0] - v[0][0], v[1][1] - v[0][1]))))
            for pos, col in s["fill"]["stops"]:
                out.append('<stop offset="%.4f" stop-color="%s"/>' % (pos / 100.0, col))
            out.append("</%sGradient>" % s["fill"]["type"])
    for li, L in enumerate(doc["layers"]):
        if L.get("clip") is not None:
            _, cs = find_shape(doc, L["clip"])
            if cs:
                cid = "clip%d" % li
                ids["clip"][li] = cid
                body = [_svg_d(p) for p in cs.get("paths", [])] if cs["type"] == "path" else []
                if cs["type"] == "ellipse":
                    cx, cy, rx, ry = cs["ellipse"]
                    out.append('<clipPath id="%s"><ellipse cx="%.5f" cy="%.5f" rx="%.5f" ry="%.5f"/></clipPath>' % (cid, cx, cy, abs(rx), abs(ry)))
                else:
                    out.append('<clipPath id="%s"><path d="%s"/></clipPath>' % (cid, " ".join(body)))
    out.append("</defs>")
    out.append('<g transform="matrix(-1 0 0 1 %.5f 0)">' % W if mirror else "<g>")
    for li, L in enumerate(doc["layers"]):
        name = escape(L["name"], {'"': "&quot;"})
        attrs = ['id="layer%d"' % li, 'inkscape:groupmode="layer"', 'inkscape:label="%s"' % name, 'data-name="%s"' % name]
        if L.get("opacity", 100) < 99.9:
            attrs.append('opacity="%.3f"' % (L["opacity"] / 100.0))
        if not L.get("visible", True):
            attrs.append('display="none"')
        out.append("<g %s>" % " ".join(attrs))
        if li in ids["clip"]:
            out.append('<g clip-path="url(#%s)">' % ids["clip"][li])
        for s in L["shapes"]:
            out.extend(_svg_shape_el(s, ids))
        if li in ids["clip"]:
            out.append("</g>")
        out.append("</g>")
    out.append("</g></svg>")
    return "\n".join(out)


def save(doc, path):
    base = os.path.dirname(os.path.abspath(path))
    for r in doc.get("references", []):
        try:
            r["relpath"] = os.path.relpath(r["path"], base)
        except ValueError:          # different drive
            r.pop("relpath", None)
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg_text(doc))


def has_metadata(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return '<metadata id="eyedecal">' in f.read()
    except OSError:
        return False


def export_svg(doc, path, mirror=False):
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg_text(doc, mirror=mirror, with_metadata=False))


def load(path):
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    if path.lower().endswith(".svg") or txt.lstrip().startswith("<"):
        m = re.search(r'<metadata id="eyedecal"><!\[CDATA\[(.*?)\]\]></metadata>', txt, re.S)
        if not m:
            raise ValueError(T("这个 SVG 不是眼贴设计器保存的（没有可编辑数据）。"))
        doc = json.loads(m.group(1).replace("]]]]><![CDATA[>", "]]>"))
    else:
        doc = json.loads(txt)
    if doc.get("format") == "eyedecal/1":
        doc = from_v1(doc)
    if doc.get("format") != FORMAT:
        raise ValueError(T("不认识的文件格式"))
    base = os.path.dirname(os.path.abspath(path))
    for r in doc.get("references", []):
        if not os.path.exists(r["path"]) and r.get("relpath"):
            cand = os.path.normpath(os.path.join(base, r["relpath"]))
            if os.path.exists(cand):
                r["path"] = cand
    return doc


# ================================================================ v1 template / migration
def from_v1(d):
    """Convert the old design-unit format (Lagoon template) to millimetres."""
    k = d["width_mm"] / d["size"][0]
    doc = new_doc(d["size"][0] * k, d["size"][1] * k)
    doc["layers"] = []
    grads = {g["name"]: g for g in d["gradients"]}
    t = QTransform().scale(k, k)
    sclera_id = None
    mask = [list(n) for n in d["mask"]]
    for L in d["layers"]:
        nl = new_layer(L["name"])
        for i, s in enumerate(L["shapes"]):
            if s["fill"].startswith("#"):
                fill = solid(s["fill"])
            else:
                g = grads[s["fill"]]
                fill = {"type": "linear", "stops": [list(x) for x in g["stops"]], "vector": None}
            if "ellipse" in s:
                shapes = [("ellipse", s["ellipse"])]
            else:
                shapes = [("path", p) for p in s["paths"]]
            for kind, geo in shapes:
                ns = new_shape(doc, kind, fill, None, "%s %d" % (L["name"], len(nl["shapes"]) + 1))
                if kind == "ellipse":
                    ns["ellipse"] = list(geo)
                else:
                    ns["paths"] = [{"closed": True, "nodes": [list(n) for n in geo]}]
                ns["opacity"] = s["opacity"]
                if fill["type"] == "linear":
                    ns["fill"]["vector"] = [list(v) for v in s["gradient_vector"]] if "gradient_vector" in s else None
                    if ns["fill"]["vector"] is None:
                        ns["fill"]["vector"] = default_vector(ns)
                if kind == "path" and sclera_id is None and [list(n) for n in geo] == mask:
                    sclera_id = ns["id"]
                transform_shape(ns, t)
                nl["shapes"].append(ns)
        doc["layers"].append(nl)
    for L, L1 in zip(doc["layers"], d["layers"]):
        if L1.get("clip"):
            L["clip"] = sclera_id
    return doc


def load_template(name="lagoon"):
    with open(resource("template_%s.json" % name), encoding="utf-8") as f:
        return from_v1(json.load(f))


# ================================================================ Illustrator
def jsx_text(doc, mirror=False, ai_path=None):
    d = copy.deepcopy(doc)
    if mirror:
        t = QTransform(-1, 0, 0, 1, d["width"], 0)
        for _, _, s in iter_shapes(d):
            transform_shape(s, t)
    pt = 72.0 / 25.4
    js = r"""#target illustrator
(function () {
  var D = __DOC__, pt = __PT__;
  var doc = app.documents.add(DocumentColorSpace.RGB, D.width * pt, D.height * pt);
  var rect = doc.artboards[0].artboardRect;
  function pos(x, y) { return [rect[0] + x * pt, rect[1] - y * pt]; }
  function rgb(h) { var c = new RGBColor(); c.red = parseInt(h.substr(1, 2), 16); c.green = parseInt(h.substr(3, 2), 16); c.blue = parseInt(h.substr(5, 2), 16); return c; }
  function mkPath(parent, p) {
    var it = parent.pathItems.add();
    for (var i = 0; i < p.nodes.length; i++) { var n = p.nodes[i], q = it.pathPoints.add();
      q.anchor = pos(n[0], n[1]); q.leftDirection = pos(n[2], n[3]); q.rightDirection = pos(n[4], n[5]); q.pointType = PointType.CORNER; }
    it.closed = p.closed; return it;
  }
  function style(it, s) {
    var f = s.fill;
    if (f.type == "solid") { it.filled = true; it.fillColor = rgb(f.color); }
    else if (f.type == "linear" || f.type == "radial") {
      var g = doc.gradients.add(); g.type = f.type == "radial" ? GradientType.RADIAL : GradientType.LINEAR;
      for (var j = 0; j < f.stops.length; j++) { var st = j < 2 ? g.gradientStops[j] : g.gradientStops.add(); st.rampPoint = f.stops[j][0]; st.color = rgb(f.stops[j][1]); }
      var gc = new GradientColor(); gc.gradient = g;
      it.filled = true; it.fillColor = gc;
      // Illustrator puts a fresh gradient at its default place (read it back); move only the gradient onto our vector:
      // linear start -> end, radial centre -> edge. Similarity transform x' = a x + c y + tx, y' = b x + d y + ty.
      var A = pos(f.vector[0][0], f.vector[0][1]), B = pos(f.vector[1][0], f.vector[1][1]);
      var cur = it.fillColor, o = cur.origin, L0 = cur.length, a0 = cur.angle * Math.PI / 180;
      var L1 = Math.sqrt((B[0] - A[0]) * (B[0] - A[0]) + (B[1] - A[1]) * (B[1] - A[1]));
      var a1 = f.type == "radial" ? a0 : Math.atan2(B[1] - A[1], B[0] - A[0]);
      if (L0 > 1e-9 && L1 > 1e-9) {
        var k = L1 / L0, th = a1 - a0, m = app.getIdentityMatrix();
        m.mValueA = k * Math.cos(th); m.mValueB = k * Math.sin(th); m.mValueC = -k * Math.sin(th); m.mValueD = k * Math.cos(th);
        m.mValueTX = A[0] - (m.mValueA * o[0] + m.mValueC * o[1]); m.mValueTY = A[1] - (m.mValueB * o[0] + m.mValueD * o[1]);
        it.transform(m, false, false, true, false, 100, Transformation.DOCUMENTORIGIN);
      }
    } else { it.filled = false; }
    if (s.stroke && s.stroke.width > 0) { it.stroked = true; it.strokeColor = rgb(s.stroke.color); it.strokeWidth = s.stroke.width * pt;
      it.strokeCap = s.stroke.cap == "round" ? StrokeCap.ROUNDENDCAP : (s.stroke.cap == "square" ? StrokeCap.PROJECTINGENDCAP : StrokeCap.BUTTENDCAP);
      it.strokeJoin = s.stroke.join == "round" ? StrokeJoin.ROUNDENDJOIN : (s.stroke.join == "bevel" ? StrokeJoin.BEVELENDJOIN : StrokeJoin.MITERENDJOIN);
    } else { it.stroked = false; }
    it.opacity = s.opacity; it.hidden = !s.visible;
  }
  function geo(s) { if (s.type == "ellipse") { var e = s.ellipse, xy = pos(e[0] - e[2], e[1] - e[3]); return { ellipse: [xy[1], xy[0], 2 * e[2] * pt, 2 * e[3] * pt] }; } return null; }
  var byId = {};
  for (var k = 0; k < D.layers.length; k++) for (var m = 0; m < D.layers[k].shapes.length; m++) byId[D.layers[k].shapes[m].id] = D.layers[k].shapes[m];
  for (var k = 0; k < D.layers.length; k++) {
    var L = D.layers[k], layer = k ? doc.layers.add() : doc.layers[0];
    layer.name = L.name; layer.opacity = L.opacity;
    var parent = L.clip != null ? layer.groupItems.add() : layer;
    for (var m = 0; m < L.shapes.length; m++) {
      var s = L.shapes[m];
      if (s.type == "ellipse") { var e = s.ellipse, xy = pos(e[0] - e[2], e[1] - e[3]); var o = parent.pathItems.ellipse(xy[1], xy[0], 2 * e[2] * pt, 2 * e[3] * pt); o.name = s.name; style(o, s); }
      else for (var pi = 0; pi < s.paths.length; pi++) { var it = mkPath(parent, s.paths[pi]); it.name = s.name; style(it, s); }
    }
    if (L.clip != null && byId[L.clip]) {
      var cs = byId[L.clip], mk;
      if (cs.type == "ellipse") { var e2 = cs.ellipse, xy2 = pos(e2[0] - e2[2], e2[1] - e2[3]); mk = parent.pathItems.ellipse(xy2[1], xy2[0], 2 * e2[2] * pt, 2 * e2[3] * pt); }
      else mk = mkPath(parent, cs.paths[0]);
      mk.filled = false; mk.stroked = false; mk.clipping = true; mk.zOrder(ZOrderMethod.BRINGTOFRONT); parent.clipped = true;
    }
    layer.visible = L.visible;
  }
  __SAVE__
  return "ok";
}());
"""
    save_js = ""
    if ai_path:
        save_js = ('var so = new IllustratorSaveOptions(); so.pdfCompatible = true; doc.saveAs(new File(%s), so);'
                   % json.dumps(ai_path.replace("\\", "/")))
    body = {k: d[k] for k in ("width", "height", "layers")}
    return js.replace("__DOC__", json.dumps(body, ensure_ascii=False)).replace("__PT__", repr(pt)).replace("__SAVE__", save_js)


def export_jsx(doc, path, mirror=False):
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(jsx_text(doc, mirror=mirror))


AI_FROM_SVG_JS = r"""
(function () {
  var P = __PAYLOAD__, oldLevel = app.userInteractionLevel;
  app.userInteractionLevel = UserInteractionLevel.DONTDISPLAYALERTS;   // no import warnings popping up on the user
  try {
    var doc = app.open(new File(P.svg));
    var src = doc.layers[0], root = null;
    for (var i = 0; i < src.groupItems.length; i++) root = src.groupItems[i];
    function find(parent, name) {
      for (var i = 0; i < parent.groupItems.length; i++) if (parent.groupItems[i].name == name) return parent.groupItems[i];
      return null;
    }
    function rename(item) {
      if (P.names[item.name] !== undefined) { if (P.hidden[item.name]) item.hidden = true; item.name = P.names[item.name]; }
      if (item.typename == "GroupItem") for (var i = 0; i < item.pageItems.length; i++) rename(item.pageItems[i]);
    }
    var made = [];
    for (var k = 0; k < P.layers.length; k++) {              // bottom -> top, each new layer goes on top
      var L = P.layers[k], lay = doc.layers.add();
      lay.name = L.name;
      var g = root ? find(root, "layer" + k) : null;
      if (g) {
        while (g.pageItems.length) g.pageItems[g.pageItems.length - 1].move(lay, ElementPlacement.PLACEATBEGINNING);
        g.remove();
      }
      for (var m = 0; m < lay.pageItems.length; m++) rename(lay.pageItems[m]);
      lay.opacity = L.opacity;
      made.push(lay);
    }
    if (root && root.pageItems.length == 0) root.remove();
    if (src.pageItems.length == 0) src.remove();
    for (var k = 0; k < made.length; k++) made[k].visible = P.layers[k].visible;
    var so = new IllustratorSaveOptions(); so.pdfCompatible = true;
    doc.saveAs(new File(P.ai), so);
    return "ok";
  } finally {
    app.userInteractionLevel = oldLevel;
  }
}());
"""


def export_ai(doc, ai_path, mirror=False):
    """Save an Illustrator .ai through the local Illustrator (COM): Illustrator opens our SVG export (its SVG import
    places gradients exactly) and we rebuild the layers, names, opacity and visibility before saving."""
    import tempfile
    import win32com.client
    d = copy.deepcopy(doc)
    layers, names, hidden = [], {}, {}
    for L in d["layers"]:
        layers.append({"name": L["name"], "visible": L.get("visible", True), "opacity": L.get("opacity", 100)})
        L["visible"] = True                       # hidden content is dropped by the SVG import: show it, hide it later
        for sh in L["shapes"]:
            n_el = len(sh["paths"]) if sh["type"] == "path" else 1
            for k in range(n_el):
                sid = "s%d" % sh["id"] if k == 0 else "s%d_%d" % (sh["id"], k)
                names[sid] = sh["name"]
                if not sh.get("visible", True):
                    hidden[sid] = True
            sh["visible"] = True
    tmp = tempfile.mkdtemp(prefix="eyedecal_ai_")
    svg = os.path.join(tmp, "export.svg")
    with open(svg, "w", encoding="utf-8") as f:
        f.write(svg_text(d, mirror=mirror, with_metadata=False))
    payload = {"svg": svg.replace("\\", "/"), "ai": os.path.abspath(ai_path).replace("\\", "/"),
               "layers": layers, "names": names, "hidden": hidden}
    code = AI_FROM_SVG_JS.replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False))
    try:
        last = None
        for attempt in range(2):                  # an Illustrator that is just closing answers once with an RPC error
            try:
                app = win32com.client.Dispatch("Illustrator.Application")
                r = app.DoJavaScript(code, None)
                if r != "ok" or not os.path.exists(ai_path):
                    raise RuntimeError(T("Illustrator 脚本没有完成：%s") % r)
                return r
            except Exception as e:
                last = e
                time.sleep(3)
        msg = str(last)
        if "Invalid class string" in msg or "-2147221005" in msg:
            raise RuntimeError(T("这台电脑上没有可用的 Illustrator（没有注册 Illustrator.Application）。可以改用导出 SVG 或 PDF，"
                               "再用 Illustrator 打开。"))
        raise RuntimeError(T("Illustrator 没有响应（%s）。请把 Illustrator 关掉，或在它里面关掉弹出的对话框后再导出一次。") % msg)
    finally:
        try:
            os.remove(svg)
            os.rmdir(tmp)
        except OSError:
            pass
