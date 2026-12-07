"""Real-machine test of the .ai export (Illustrator 2026 via COM). Builds a feature document + the Lagoon template,
exports .ai, then has Illustrator re-open each .ai, reads every item back and renders a PNG to compare with our own
render. Only COM/scripting is used; no mouse or keyboard input is sent."""
import json
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from eyedecal import core  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
OUT = HERE
fails = []


def check(cond, msg, ev=None):
    print(("PASS " if cond else "FAIL ") + msg + ("" if cond or ev is None else "   <- %s" % (ev,)))
    if not cond:
        fails.append(msg)


def feature_doc():
    d = core.new_doc(12, 7)
    L0 = d["layers"][0]
    L0["name"] = "底层"
    st = {"color": "#202040", "width": 0.1, "cap": "round", "join": "round"}
    e = core.new_shape(d, "ellipse", core.solid("#e8e0f0"), st, "眼白")
    e["ellipse"] = [6, 3.5, 4.5, 2.5]
    L0["shapes"].append(e)
    p = core.new_shape(d, "path", {"type": "linear", "stops": [[0, "#ff0000"], [100, "#0000ff"]], "vector": [[0.5, 0.5], [3.5, 0.5]]},
                       None, "线性渐变块")
    p["paths"] = [{"closed": True, "nodes": [[0.5, 0.5] * 3, [3.5, 0.5] * 3, [3.5, 1.5] * 3, [0.5, 1.5] * 3]}]
    L0["shapes"].append(p)
    o = core.new_shape(d, "path", {"type": "none"}, {"color": "#008000", "width": 0.2, "cap": "square", "join": "bevel"}, "开放曲线")
    o["paths"] = [{"closed": False, "nodes": [[8.5, 0.6, 8.5, 0.6, 9.5, 0.2], [11.5, 1.2, 10.5, 1.6, 11.5, 1.2]]}]
    o["opacity"] = 70.0
    L0["shapes"].append(o)
    L1 = core.new_layer("虹膜")
    L1["clip"] = e["id"]
    L1["opacity"] = 80.0
    r = core.new_shape(d, "ellipse", {"type": "radial", "stops": [[0, "#40e0d0"], [100, "#102060"]], "vector": [[6, 3.5], [8.0, 3.5]]},
                       None, "虹膜")
    r["ellipse"] = [6, 3.5, 2.0, 2.0]
    L1["shapes"].append(r)
    pu = core.new_shape(d, "ellipse", core.solid("#101018"), None, "瞳孔")
    pu["ellipse"] = [6, 3.5, 0.9, 1.3]
    L1["shapes"].append(pu)
    d["layers"].append(L1)
    L2 = core.new_layer("隐藏层")
    L2["visible"] = False
    h = core.new_shape(d, "ellipse", core.solid("#ff00ff"), None, "不该看见")
    h["ellipse"] = [1.5, 5.5, 1, 1]
    L2["shapes"].append(h)
    d["layers"].append(L2)
    return d


READBACK = r"""
(function () {
  var doc = app.activeDocument, out = {layers: [], ab: doc.artboards[0].artboardRect, w: doc.width, h: doc.height};
  function col(c) {
    if (!c) return null;
    if (c.typename == "RGBColor") return [Math.round(c.red), Math.round(c.green), Math.round(c.blue)];
    if (c.typename == "GradientColor") { var g = c.gradient, s = [];
      for (var i = 0; i < g.gradientStops.length; i++) { var gs = g.gradientStops[i];
        s.push([Math.round(gs.rampPoint), gs.color.typename == "RGBColor" ? [Math.round(gs.color.red), Math.round(gs.color.green), Math.round(gs.color.blue)] : gs.color.typename]); }
      return {gradient: g.type == GradientType.RADIAL ? "radial" : "linear", stops: s, angle: c.angle, origin: c.origin, length: c.length}; }
    return c.typename;
  }
  function item(it) {
    var o = {type: it.typename, name: it.name, hidden: it.hidden, opacity: Math.round(it.opacity), bounds: it.geometricBounds};
    if (it.typename == "PathItem") {
      o.closed = it.closed; o.points = it.pathPoints.length; o.clipping = it.clipping;
      o.filled = it.filled; o.fill = it.filled ? col(it.fillColor) : null;
      o.stroked = it.stroked; o.stroke = it.stroked ? col(it.strokeColor) : null; o.strokeWidth = it.stroked ? it.strokeWidth : 0;
      o.cap = it.stroked ? String(it.strokeCap) : null; o.join = it.stroked ? String(it.strokeJoin) : null;
    } else if (it.typename == "GroupItem") {
      o.clipped = it.clipped; o.children = [];
      for (var j = 0; j < it.pageItems.length; j++) o.children.push(item(it.pageItems[j]));
    }
    return o;
  }
  for (var k = 0; k < doc.layers.length; k++) {
    var L = doc.layers[k], lo = {name: L.name, visible: L.visible, opacity: Math.round(L.opacity), items: []};
    for (var m = 0; m < L.pageItems.length; m++) lo.items.push(item(L.pageItems[m]));
    out.layers.push(lo);
  }
  var s = '';
  function enc(v) {
    if (v === null || v === undefined) return 'null';
    if (typeof v == 'boolean' || typeof v == 'number') return String(v);
    if (typeof v == 'string') return '"' + v.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
    if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(enc(v[i])); return '[' + a.join(',') + ']'; }
    var p = []; for (var k in v) p.push(enc(k) + ':' + enc(v[k])); return '{' + p.join(',') + '}';
  }
  return enc(out);
}());
"""


def export_png_js(path, scale_pct):
    return r"""
(function () {
  var doc = app.activeDocument;
  for (var k = 0; k < doc.layers.length; k++) {}
  var o = new ExportOptionsPNG24(); o.antiAliasing = true; o.transparency = false; o.artBoardClipping = true;
  o.horizontalScale = %f; o.verticalScale = %f;
  doc.exportFile(new File(%s), ExportType.PNG24, o);
  return "png";
}());
""" % (scale_pct, scale_pct, json.dumps(path.replace("\\", "/")))


def img_diff(a, b):
    """Mean absolute RGB difference (0-255) after scaling b to a's size."""
    if a.size() != b.size():
        b = b.scaled(a.size())
    a = a.convertToFormat(QImage.Format_RGB32)
    b = b.convertToFormat(QImage.Format_RGB32)
    tot = n = 0
    step = max(1, a.width() // 300)
    for y in range(0, a.height(), step):
        for x in range(0, a.width(), step):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
            tot += abs(ca.red() - cb.red()) + abs(ca.green() - cb.green()) + abs(ca.blue() - cb.blue())
            n += 3
    return tot / max(1, n)


def close_all(ai):
    ai.DoJavaScript("while (app.documents.length) app.documents[0].close(SaveOptions.DONOTSAVECHANGES); 'ok';")


def main():
    import win32com.client
    t0 = time.time()
    ai = win32com.client.Dispatch("Illustrator.Application")
    print("Illustrator", ai.Version, "started in %.1f s" % (time.time() - t0))
    pt = 72 / 25.4
    import grad_test_doc
    cases = {"feature": feature_doc(), "lagoon": core.load_template(), "grad": grad_test_doc.doc()}
    for name, doc in cases.items():
        print("=" * 30, name)
        ai_path = os.path.join(OUT, name + ".ai")
        for p in (ai_path,):
            if os.path.exists(p):
                os.remove(p)
        t1 = time.time()
        r = core.export_ai(doc, ai_path)
        check(r == "ok" and os.path.exists(ai_path) and os.path.getsize(ai_path) > 1000,
              "%s: export_ai wrote %s (%s bytes, %.1f s)" % (name, os.path.basename(ai_path),
                                                            os.path.getsize(ai_path) if os.path.exists(ai_path) else None,
                                                            time.time() - t1), r)
        # close what export left open, then re-open the saved file to read it back as a user would get it
        close_all(ai)
        ai.Open(ai_path)
        rb = json.loads(ai.DoJavaScript(READBACK))
        with open(os.path.join(OUT, name + "_readback.json"), "w", encoding="utf-8") as f:
            json.dump(rb, f, ensure_ascii=False, indent=1)
        check(abs(rb["w"] - doc["width"] * pt) < 0.01 and abs(rb["h"] - doc["height"] * pt) < 0.01,
              "%s: artboard %.2f x %.2f mm" % (name, rb["w"] / pt, rb["h"] / pt))
        names_ai = [L["name"] for L in rb["layers"]]
        names_doc = [L["name"] for L in doc["layers"]]
        check(sorted(names_ai) == sorted(names_doc), "%s: layer names %s" % (name, names_ai), names_doc)
        for L in doc["layers"]:
            la = next((x for x in rb["layers"] if x["name"] == L["name"]), None)
            if la is None:
                continue
            check(la["visible"] == L.get("visible", True), "%s/%s: layer visible = %s" % (name, L["name"], la["visible"]))
            check(la["opacity"] == round(L.get("opacity", 100)), "%s/%s: layer opacity %s%%" % (name, L["name"], la["opacity"]),
                  L.get("opacity", 100))
            flat = []

            def walk(items):
                for it in items:
                    if it["type"] == "GroupItem":
                        walk(it["children"])
                    else:
                        flat.append(it)
            walk(la["items"])
            drawn = [x for x in flat if not x.get("clipping")]
            n_doc = sum(len(s["paths"]) if s["type"] == "path" else 1 for s in L["shapes"])
            check(len(drawn) == n_doc, "%s/%s: %d drawn path items (document has %d)" % (name, L["name"], len(drawn), n_doc))
            hidden = [x["name"] for x in drawn if x["hidden"]]
            want_hidden = [s["name"] for s in L["shapes"] if not s.get("visible", True)]
            check(sorted(hidden) == sorted(want_hidden), "%s/%s: hidden items %s" % (name, L["name"], hidden), want_hidden)
            if L.get("clip") is not None:
                groups = [x for x in la["items"] if x["type"] == "GroupItem"]
                check(groups and groups[0]["clipped"] and any(c.get("clipping") for c in groups[0]["children"]),
                      "%s/%s: clipping group with a clipping path" % (name, L["name"]))
            for s in L["shapes"]:
                it = next((x for x in drawn if x["name"] == s["name"]), None)
                if it is None:
                    check(False, "%s/%s: item %s present" % (name, L["name"], s["name"]))
                    continue
                f = s["fill"]
                if f["type"] == "solid":
                    want = [int(f["color"][i:i + 2], 16) for i in (1, 3, 5)]
                    check(it["filled"] and it["fill"] == want, "%s: %s solid fill %s" % (name, s["name"], f["color"]), it["fill"])
                elif f["type"] in ("linear", "radial"):
                    g = it["fill"] if isinstance(it["fill"], dict) else {}
                    check(g.get("gradient") == f["type"] and len(g.get("stops", [])) == len(f["stops"]),
                          "%s: %s %s gradient with %d stops" % (name, s["name"], f["type"], len(f["stops"])), it["fill"])
                else:
                    check(not it["filled"], "%s: %s no fill" % (name, s["name"]), it["fill"])
                st = s.get("stroke")
                if st and st.get("width", 0) > 0:
                    check(it["stroked"] and abs(it["strokeWidth"] - st["width"] * pt) < 0.01,
                          "%s: %s stroke %.3f mm" % (name, s["name"], st["width"]), (it["stroked"], it["strokeWidth"] / pt))
                else:
                    check(not it["stroked"], "%s: %s no stroke" % (name, s["name"]), it["stroke"])
                check(it["opacity"] == round(s.get("opacity", 100)), "%s: %s opacity %s%%" % (name, s["name"], it["opacity"]),
                      s.get("opacity", 100))
        # visual comparison: Illustrator's own render of the .ai vs our render of the document
        png_ai = os.path.join(OUT, name + "_illustrator.png")
        if os.path.exists(png_ai):
            os.remove(png_ai)
        ai.DoJavaScript(export_png_js(png_ai, 2400.0))
        ours = core.render_image(doc, 816, background="#ffffff")
        ours.save(os.path.join(OUT, name + "_ours.png"))
        img = QImage(png_ai)
        check(not img.isNull(), "%s: Illustrator rendered %s (%dx%d)" % (name, os.path.basename(png_ai), img.width(), img.height()))
        if not img.isNull():
            dval = img_diff(ours, img)
            check(dval < 8, "%s: Illustrator render vs ours mean diff %.2f (0-255)" % (name, dval))
        close_all(ai)
    ai.Quit()
    print("FAILED:", fails if fails else "none")


if __name__ == "__main__":
    main()
