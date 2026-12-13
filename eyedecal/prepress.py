"""Prepress for water-slide decals: white underbase (choked, real /Separation /White PDF), a preflight check
(lines too thin to print, crumbs that fall off in water, art outside the board), and the A4 trial sheet
(95 / 100 / 105 %, both eyes, 20 mm ruler) that a decal printer expects.

Rules of thumb (water-slide decal printing):
  colour ink narrower than 0.10 mm prints broken; white ink narrower than 0.15 mm usually does not print;
  pieces smaller than 0.02 mm2 come off when the decal is soaked;
  the white underbase is choked (shrunk) 0.03-0.05 mm so misregistration does not show a white rim;
  shapes that are mostly transparent (< 50 %) get no white under them (same rule as alpha >= 128)."""
import datetime
import math
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QColorSpace, QFont, QImage, QPagedPaintDevice, QPageLayout, QPageSize, QPainter, QPainterPath,
                           QPainterPathStroker, QPdfOutputIntent, QPdfWriter, QPen, QTransform)
from PySide6.QtCore import QMarginsF

from . import core
from .i18n import T

PT = 72.0 / 25.4
THIN_INK = 0.10
THIN_WHITE = 0.15
CRUMB = 0.02
A4 = (210.0, 297.0)


# ================================================================ white underbase
def eff_opacity(L, s):
    return L.get("opacity", 100.0) / 100.0 * s.get("opacity", 100.0) / 100.0


def ink_path(doc, min_opacity=0.0):
    """Everything that prints colour (each sub-path on its own, the same way render() paints it)."""
    total = QPainterPath()
    total.setFillRule(Qt.WindingFill)
    for L in doc["layers"]:
        if not L.get("visible", True):
            continue
        cp = core.clip_path_of(doc, L)
        for s in L["shapes"]:
            if not s.get("visible", True) or eff_opacity(L, s) < min_opacity:
                continue
            a = QPainterPath()
            a.setFillRule(Qt.WindingFill)
            if s["fill"].get("type") != "none":
                for qp in core.sub_qpaths(s):
                    a.addPath(core.flatten(qp))    # winding: overlapping sub-paths stay filled, as they are painted
            so = core.stroke_outline(s)
            if not so.isEmpty():
                a.addPath(core.flatten(so))
            a = a.simplified()
            if cp is not None:
                a = a.intersected(core.flatten(cp))
            total.addPath(a)
    return total.simplified()


def choke(path, mm):
    if mm <= 0 or path.isEmpty():
        return path
    st = QPainterPathStroker()
    st.setWidth(2 * mm)
    st.setJoinStyle(Qt.RoundJoin)
    st.setCapStyle(Qt.RoundCap)
    return path.subtracted(core.flatten(st.createStroke(path)).simplified()).simplified()


GAP = 0.015          # preflight: gaps up to 0.03 mm wide between shapes count as seams


def white_base(doc, skip_translucent=True):
    """Ink that gets white under it; choke it per final scale with choke(). Seams are NOT bridged: white under a
    hairline gap in the colour would print a bright white line, the model's own colour showing through is less visible."""
    return ink_path(doc, 0.5 if skip_translucent else 0.0)


def white_path(doc, choke_mm=0.03, skip_translucent=True):
    return choke(white_base(doc, skip_translucent), choke_mm)


# ================================================================ minimal PDF with a White spot colour
def _pdf_path_ops(path, tf, page_h_pt):
    """QPainterPath (mm) -> PDF path operators in points, y up."""
    out = []
    n = path.elementCount()
    i = 0

    def P(e):
        p = tf.map(QPointF(e.x, e.y))
        return "%.4f %.4f" % (p.x() * PT, page_h_pt - p.y() * PT)
    while i < n:
        e = path.elementAt(i)
        if e.type == QPainterPath.ElementType.MoveToElement:
            out.append(P(e) + " m")
            i += 1
        elif e.type == QPainterPath.ElementType.LineToElement:
            out.append(P(e) + " l")
            i += 1
        elif e.type == QPainterPath.ElementType.CurveToElement:
            out.append("%s %s %s c" % (P(e), P(path.elementAt(i + 1)), P(path.elementAt(i + 2))))
            i += 3
        else:
            i += 1
    return out


class SpotPdf:
    """One-page PDF: fills in the /White separation, plus optional black guides (ruler, labels)."""

    def __init__(self, w_pt, h_pt):
        self.w, self.h = w_pt, h_pt
        self.ops = []

    def fill_white(self, path, tf=QTransform()):
        if path.isEmpty():
            return
        ops = _pdf_path_ops(path, tf, self.h)
        rule = "f*" if path.fillRule() == Qt.OddEvenFill else "f"
        self.ops += ["/CS1 cs 1 scn"] + ops + [rule]

    def line_black(self, x0, y0, x1, y1, w_mm=0.1):
        self.ops.append("0 g 0 G %.4f w %.4f %.4f m %.4f %.4f l S" % (
            w_mm * PT, x0 * PT, self.h - y0 * PT, x1 * PT, self.h - y1 * PT))

    def text_black(self, x, y, s, size_pt=7):
        s = s.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.ops.append("0 g BT /F1 %.1f Tf %.4f %.4f Td (%s) Tj ET" % (size_pt, x * PT, self.h - y * PT, s))

    def save(self, path):
        content = ("\n".join(self.ops) + "\n").encode("latin-1")
        objs = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] /Resources << /ColorSpace << /CS1 5 0 R >> "
             "/Font << /F1 7 0 R >> >> /Contents 4 0 R >>" % (self.w, self.h)).encode(),
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
            b"[/Separation /White /DeviceCMYK 6 0 R]",
            # on screen / on a printer without white ink the separation shows as 100 % black (same as the old files)
            b"<< /FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 0 0 1] /N 1 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ]
        data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for k, o in enumerate(objs, 1):
            offs.append(len(data))
            data += b"%d 0 obj\n" % k + o + b"\nendobj\n"
        x = len(data)
        data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
        for o in offs:
            data += b"%010d 00000 n \n" % o
        data += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
        with open(path, "wb") as f:
            f.write(bytes(data))


def page_points(w_mm, h_mm):
    """Qt writes PDF pages in whole points; round up so nothing is cut off and both plates match."""
    return math.ceil(w_mm * PT - 1e-6), math.ceil(h_mm * PT - 1e-6)


def export_white_pdf(doc, path, mirror=False, bleed=0.0, choke_mm=0.03, skip_translucent=True):
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    wp, hp = page_points(W, H)
    pdf = SpotPdf(wp, hp)
    pdf.fill_white(white_path(doc, choke_mm, skip_translucent), core._page_transform(doc, 1.0, bleed, mirror))
    pdf.save(path)


def export_white_png(doc, path, dpi=1200, mirror=False, bleed=0.0, choke_mm=0.03, skip_translucent=True):
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    px = int(round(W / 25.4 * dpi))
    scale = px / W
    img = QImage(px, max(1, int(round(H * scale))), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setTransform(core._page_transform(doc, scale, bleed, mirror))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawPath(white_path(doc, choke_mm, skip_translucent))
    p.end()
    dpm = int(round(dpi / 0.0254))
    img.setDotsPerMeterX(dpm)
    img.setDotsPerMeterY(dpm)
    if not img.save(path):
        raise IOError(T("写不了文件：") + path)


def export_color_pdf(doc, path, mirror=False, bleed=0.0):
    """Same as core.export_pdf but with the page rounded up to whole points (matches the white plate)."""
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    wp, hp = page_points(W, H)
    pdf = QPdfWriter(path)
    pdf.setPageSize(QPageSize(QSize(wp, hp), "decal", QPageSize.ExactMatch))
    pdf.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    pdf.setResolution(2400)
    p = QPainter(pdf)
    p.setTransform(core._page_transform(doc, 2400 / 25.4, bleed, mirror))
    core.render(doc, p)
    p.end()


# ================================================================ preflight (raster, Qt only: fast and no numpy)
K = 40.0          # px per mm for the checks (0.025 mm per pixel)


def _mask(path, rect, k=K):
    """Path -> alpha mask covering rect (mm) at k px/mm (no anti-aliasing: crisp morphology)."""
    img = QImage(max(1, int(math.ceil(rect.width() * k))), max(1, int(math.ceil(rect.height() * k))),
                 QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.scale(k, k)
    p.translate(-rect.x(), -rect.y())
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawPath(path)
    p.end()
    return img


def _disk(r):
    ri = int(math.ceil(r))
    return [(dx, dy) for dx in range(-ri, ri + 1) for dy in range(-ri, ri + 1) if dx * dx + dy * dy <= r * r + 1e-9]


def _morph(img, r, erode):
    out = QImage(img.size(), img.format())
    out.fill(Qt.white if erode else Qt.transparent)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn if erode else QPainter.CompositionMode_SourceOver)
    for dx, dy in _disk(r):
        p.drawImage(dx, dy, img)
    p.end()
    return out


def _minus(a, b):
    out = QImage(a)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
    p.drawImage(0, 0, b)
    p.end()
    return out


def _count(img):
    a = img.convertToFormat(QImage.Format_Alpha8)
    bpl, w = a.bytesPerLine(), a.width()
    b = bytes(a.constBits())[: bpl * a.height()]
    if bpl == w:
        return len(b) - b.count(0)
    return sum(w - b[y * bpl:y * bpl + w].count(0) for y in range(a.height()))


def _thin(m, width_mm):
    """Parts of mask m narrower than width_mm (m minus its opening), one-pixel speckles removed."""
    r = width_mm * K / 2.0
    # grow back one pixel more than we shrank: square corners are not "thin", only real hairlines and tips are
    thin = _minus(m, _morph(_morph(m, r, True), r + 1.5, False))
    return _morph(_morph(thin, 0.7, True), 0.7, False)


def crumbs(m, rect):
    """Separate printed pieces smaller than CRUMB mm2 in mask m (seams already closed): [(area, QRectF)]."""
    a = m.convertToFormat(QImage.Format_Alpha8)
    w, h, bpl = a.width(), a.height(), a.bytesPerLine()
    raw = bytes(a.constBits())[: bpl * h]
    grid = bytearray(w * h)
    for y in range(h):
        row = raw[y * bpl:y * bpl + w]
        grid[y * w:(y + 1) * w] = row.translate(bytes([0] + [1] * 255))
    limit = CRUMB * K * K
    out = []
    start = grid.find(1)
    while start >= 0:
        stack, n, x0, y0, x1, y1 = [start], 0, w, h, 0, 0
        grid[start] = 0
        while stack:
            i = stack.pop()
            n += 1
            y, x = divmod(i, w)
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
            for dy in (-w, 0, w):                 # 8-connected: a thin diagonal line is one piece
                for dx in ((-1, 0, 1) if 0 < x < w - 1 else ((0, 1) if x == 0 else (-1, 0))):
                    j = i + dy + dx
                    if 0 <= j < w * h and grid[j]:
                        grid[j] = 0
                        stack.append(j)
        if 6 <= n < limit:                        # a few loose pixels are raster noise at a tapered tip
            out.append((n / K / K, QRectF(rect.x() + x0 / K, rect.y() + y0 / K, (x1 - x0 + 1) / K, (y1 - y0 + 1) / K)))
        start = grid.find(1, start)
    return out


def preflight(doc, choke_mm=0.03, skip_translucent=True):
    """([(level, text)], marks) with level 'error' / 'warn' / 'info' / 'ok'; marks feed preview_image()."""
    items = []
    W, H = doc["width"], doc["height"]
    board = QRectF(0, 0, W, H)
    visible = [(L, s) for L in doc["layers"] if L.get("visible", True) for s in L["shapes"] if s.get("visible", True)]
    if not visible:
        return [("error", T("画板上没有可见的形状，导出会是空白。"))], {}
    for L, s in visible:
        st = s.get("stroke")
        if st and 0 < st.get("width", 0) < THIN_INK:
            items.append(("warn", T("“%s”的描边只有 %.3f mm，细于 %.2f mm，印出来容易断。") % (s["name"], st["width"], THIN_INK)))
        r = core.shape_bounds(s)
        if r.width() > 0 and not board.adjusted(-1e-3, -1e-3, 1e-3, 1e-3).contains(r):
            items.append(("warn", T("“%s”有一部分在画板外，导出时会被裁掉。") % s["name"]))
        if eff_opacity(L, s) < 0.5 and skip_translucent:
            items.append(("info", T("“%s”不透明度低于 50%%，下面不铺白墨（印出来是透明色，透出模型底色）。") % s["name"]))
    raw_path = ink_path(doc)
    rect = board.adjusted(-0.5, -0.5, 0.5, 0.5)
    raw = _mask(raw_path, rect)
    # seams are a few hundredths of a millimetre: look for them at 4x the resolution, then carry them down
    k2 = 4 * K
    raw2 = _mask(raw_path, rect, k2)
    g = GAP * k2
    seams2 = _minus(_morph(_morph(raw2, g, False), g, True), raw2)
    seams2 = _morph(_morph(seams2, 0.7, True), 0.7, False)
    seam_area = _count(seams2) / k2 / k2
    seams = seams2.scaled(raw.size(), Qt.IgnoreAspectRatio, Qt.FastTransformation)
    closed = QImage(raw)
    p = QPainter(closed)
    p.drawImage(0, 0, _morph(seams, 1.0, False))
    p.end()
    wraw = _mask(ink_path(doc, 0.5), rect) if skip_translucent else raw
    white = _morph(wraw, choke_mm * K, True) if choke_mm > 0 else wraw
    thin_i, thin_w = _thin(closed, THIN_INK), _thin(white, THIN_WHITE)
    area_i, area_w = _count(thin_i) / K / K, _count(thin_w) / K / K
    if seam_area > 0.003:
        items.append(("warn", T("形状之间有极窄的缝（窄于 0.03 mm，共 %.3f mm²，预览里标黄），印出来是白线或糊成一片。"
                                "让上面的形状盖过下面一点。") % seam_area))
    if area_i > 0.002:
        items.append(("warn", T("有 %.3f mm² 的彩色线条细于 %.2f mm（预览里标红），印刷容易断线或缺墨。") % (area_i, THIN_INK)))
    if area_w > 0.002:
        items.append(("info", T("有 %.3f mm² 的白墨细于 %.2f mm（预览里标蓝），这些地方白墨大多印不出来，颜色会偏透。") % (area_w, THIN_WHITE)))
    cr = crumbs(closed, rect)
    if cr:
        items.append(("warn", T("有 %d 个独立小碎块面积小于 %.2f mm²（预览里画橙圈），泡水揭膜时容易掉。") % (len(cr), CRUMB)))
    if _count(white) == 0 and _count(raw) > 0:
        items.append(("warn", T("白墨版是空的：所有形状都比 %.2f mm 还细（内缩后没剩下），白底文件会是空白。"
                                "细线下面本来就铺不上白墨；要白底就把形状画粗，或把“白墨内缩”调小。") % (2 * choke_mm)))
    if choke_mm <= 0:
        items.append(("warn", T("白墨没有内缩，套印稍有偏差就会在边上露白边（建议 0.03–0.05 mm）。")))
    if not items:
        items.append(("ok", T("没有发现问题。")))
    return items, {"rect": rect, "thin_ink": thin_i, "thin_white": thin_w, "seams": seams, "crumbs": cr}


def preview_image(doc, marks, px_per_mm=60.0):
    """Artwork on grey with thin colour in red, thin white in blue and crumbs circled."""
    W, H = doc["width"], doc["height"]
    img = QImage(int(W * px_per_mm), int(H * px_per_mm), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#9a9a9a"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(px_per_mm, px_per_mm)
    core.render(doc, p)
    p.setOpacity(1.0)
    for key, col in (("thin_white", QColor(40, 120, 255)), ("thin_ink", QColor(255, 30, 30)), ("seams", QColor(255, 230, 0))):
        m = marks.get(key)
        if m is None:
            continue
        tint = _morph(m, 1.0, False)             # thicken a little so it can be seen
        q = QPainter(tint)
        q.setCompositionMode(QPainter.CompositionMode_SourceIn)
        q.fillRect(tint.rect(), col)
        q.end()
        p.drawImage(marks["rect"], tint)
    pen = QPen(QColor(255, 140, 0), 2.0 / px_per_mm)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for _, r in marks.get("crumbs", []):
        c = r.center()
        rad = max(0.15, max(r.width(), r.height()))
        p.drawEllipse(c, rad, rad)
    p.end()
    return img


# ================================================================ A4 trial sheet
def sheet_layout(doc, scales=(95, 100, 105), pairs=3, other_mirrored=True, gap=3.0, margin=12.0):
    """Placements [(x, y, scale, mirror)] on A4 portrait, rows by scale, each pair = this eye + the other eye."""
    W, H = doc["width"], doc["height"]
    out, labels = [], []
    y = margin + 14.0
    for sc in scales:
        k = sc / 100.0
        w, h = W * k, H * k
        per = max(1, int((A4[0] - 2 * margin - 14 + gap * 2) // (2 * w + gap * 3)))
        n = min(pairs, per)
        x = margin + 14.0
        labels.append((margin, y + h / 2 + 1.2, "%g%%" % sc))
        for _ in range(n):
            out.append((x, y, k, False))
            out.append((x + w + gap, y, k, other_mirrored))
            x += 2 * w + gap * 3
        y += h + 9.0
        if y + H * 1.1 > A4[1] - margin - 20:
            break
    return out, labels, y


def _place(doc, x, y, k, mirror):
    t = QTransform()
    if mirror:
        t = QTransform(-1, 0, 0, 1, doc["width"], 0)
    return t * QTransform().scale(k, k) * QTransform().translate(x, y)


def _ruler_ticks(y0):
    x0 = 24.0
    ticks = [(x0, y0, x0 + 20.0, y0, 0.15)]
    for i in range(21):
        tl = 2.2 if i % 10 == 0 else (1.5 if i % 5 == 0 else 0.9)
        ticks.append((x0 + i, y0, x0 + i, y0 - tl, 0.08))
    return ticks, (x0, y0 + 3.2)


def export_sheet(doc, color_path, white_path_out, scales=(95, 100, 105), pairs=3, other_mirrored=True,
                 choke_mm=0.03, skip_translucent=True, title="", cmyk_profile=None):
    """cmyk_profile: path of a CMYK ICC profile -> the colour plate is a CMYK PDF/X-4 instead of RGB."""
    places, labels, y_end = sheet_layout(doc, scales, pairs, other_mirrored)
    ruler, rlabel = _ruler_ticks(min(A4[1] - 16.0, y_end + 6.0))
    note = "Print at 100% / actual size, no fit-to-page, no mirroring. Check the 20 mm ruler."
    head = (title or "EyeDecal") + "   " + datetime.date.today().isoformat() + "   %.2f x %.2f mm @100%%" % (
        doc["width"], doc["height"])
    # colour plate
    cmap = None
    if cmyk_profile:
        cs = load_profile(cmyk_profile)
        cmap = cmyk_mapper(cs)
        pdf = _cmyk_writer(color_path, cs, a4=True)
        head += "   CMYK: " + cs.description()
    else:
        pdf = QPdfWriter(color_path)
        pdf.setPageSize(QPageSize(QPageSize.A4))
        pdf.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
        pdf.setResolution(2400)
    k = 2400 / 25.4
    p = QPainter(pdf)
    for x, y, s, m in places:
        p.save()
        p.setTransform(_place(doc, x, y, s, m) * QTransform().scale(k, k))
        core.render(doc, p, cmap=cmap)
        p.restore()
    p.setOpacity(1.0)
    p.setTransform(QTransform().scale(k, k))
    for x0, y0, x1, y1, lw in ruler:
        p.setPen(QPen(QColor("#000000"), lw))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    p.resetTransform()
    f = QFont("Arial")
    f.setPointSizeF(7)
    p.setFont(f)
    p.setPen(QColor("#000000"))
    for x, y, s in labels + [(rlabel[0], rlabel[1], "20 mm"), (12.0, 12.0, head), (12.0, 17.0, note)]:
        p.drawText(QPointF(x * k, y * k), s)
    p.end()
    # white plate, same page and same placements
    a4 = QPageSize(QPageSize.A4).sizePoints()           # Qt writes A4 as 595 x 842 pt: use the same page
    wp = SpotPdf(a4.width(), a4.height())
    base = white_base(doc, skip_translucent)
    by_scale = {}
    for x, y, s, m in places:
        if s not in by_scale:                            # choke is in final millimetres: choke / scale on the base
            by_scale[s] = choke(base, choke_mm / s)
        wp.fill_white(by_scale[s], _place(doc, x, y, s, m))
    for x0, y0, x1, y1, lw in ruler:
        wp.line_black(x0, y0, x1, y1, lw)
    for x, y, s in labels + [(rlabel[0], rlabel[1], "20 mm"), (12.0, 12.0, "WHITE plate (spot colour /White)  " +
                                                               datetime.date.today().isoformat()), (12.0, 17.0, note)]:
        wp.text_black(x, y, s)
    wp.save(white_path_out)
    return len(places)


# ================================================================ CMYK (process colour) PDF
PROFILE_DIRS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), r"System32\spool\drivers\color"),
                r"C:\Program Files (x86)\Common Files\Adobe\Color\Profiles\Recommended",
                r"C:\Program Files (x86)\Common Files\Adobe\Color\Profiles",
                r"C:\Program Files\Common Files\Adobe\Color\Profiles\Recommended",
                r"C:\Program Files\Common Files\Adobe\Color\Profiles"]
# preferred order: Japanese printers first (the usual decal shops), then Europe / US standards
PREFERRED = ["Japan Color 2001 Coated", "Japan Color 2011 Coated", "Coated FOGRA39", "Coated GRACoL 2006",
             "U.S. Web Coated (SWOP)", "Japan Color 2001 Uncoated"]


def load_profile(path):
    """CMYK ICC profile -> QColorSpace, or raise ValueError."""
    try:
        with open(path, "rb") as f:
            cs = QColorSpace.fromIccProfile(f.read())
    except OSError as e:
        raise ValueError(T("打不开色彩配置文件：%s") % e)
    if not cs.isValid() or cs.colorModel() != QColorSpace.ColorModel.Cmyk:
        raise ValueError(T("这不是可用的 CMYK 色彩配置文件（ICC v2/v4 印刷配置，如 Japan Color 2001 Coated）：%s") % path)
    return cs


def cmyk_profiles():
    """[(description, path)] of CMYK ICC profiles installed on this computer (Windows colour folder, Adobe)."""
    seen, out = set(), []
    for d in PROFILE_DIRS:
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if not n.lower().endswith((".icc", ".icm")):
                continue
            p = os.path.join(d, n)
            try:
                with open(p, "rb") as f:
                    head = f.read(20)
                if head[16:20] != b"CMYK":
                    continue
                cs = load_profile(p)
            except (OSError, ValueError):
                continue
            desc = cs.description() or os.path.splitext(n)[0]
            if desc not in seen:
                seen.add(desc)
                out.append((desc, p))
    rank = {d: i for i, d in enumerate(PREFERRED)}
    out.sort(key=lambda t: (rank.get(t[0], len(rank)), t[0].lower()))
    return out


def cmyk_mapper(cs):
    """hex / QColor (sRGB) -> QColor in CMYK through the profile (perceptual), alpha kept; near-zero ink -> 0."""
    tf = QColorSpace(QColorSpace.NamedColorSpace.SRgb).transformationToColorSpace(cs)
    cache = {}

    def m(c):
        q = QColor(c)
        key = q.rgba()
        if key not in cache:
            o = tf.map(QColor(q.red(), q.green(), q.blue()))
            v = [0.0 if x < 0.004 else min(1.0, x) for x in (o.cyanF(), o.magentaF(), o.yellowF(), o.blackF())]
            cache[key] = QColor.fromCmykF(v[0], v[1], v[2], v[3], q.alphaF())
        return QColor(cache[key])
    return m


def _lab(q):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = lin(q.red()), lin(q.green()), lin(q.blue())
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def doc_colors(doc):
    """{hex: [shape names]} of every colour the visible artwork prints."""
    out = {}
    for L in doc["layers"]:
        if not L.get("visible", True):
            continue
        for s in L["shapes"]:
            if not s.get("visible", True):
                continue
            f = s["fill"]
            cols = [f["color"]] if f.get("type") == "solid" else [c for _, c in f.get("stops", [])]
            if s.get("stroke") and s["stroke"].get("width", 0) > 0:
                cols.append(s["stroke"]["color"])
            for c in cols:
                out.setdefault(QColor(c).name(), []).append(s["name"])
    return out


def gamut_check(doc, cs, limit=6.0):
    """Colours that change visibly when printed with this CMYK profile: [(hex, printed_hex, dE, cmyk%, names)], worst first.
    dE is CIE76 between the screen colour and the profile's own simulation of the print."""
    m = cmyk_mapper(cs)
    back = cs.transformationToColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
    out = []
    for hx, names in doc_colors(doc).items():
        k = m(hx)
        b = back.map(k).toRgb()
        a1, a2 = _lab(QColor(hx)), _lab(b)
        de = math.sqrt(sum((u - v) ** 2 for u, v in zip(a1, a2)))
        cm = [round(v * 100) for v in (k.cyanF(), k.magentaF(), k.yellowF(), k.blackF())]
        if de >= limit:
            out.append((hx, b.name(), de, cm, names))
    out.sort(key=lambda t: -t[2])
    return out


def _cmyk_writer(path, cs, size_pt=None, a4=False):
    pdf = QPdfWriter(path)
    if a4:
        pdf.setPageSize(QPageSize(QPageSize.A4))
    else:
        pdf.setPageSize(QPageSize(QSize(*size_pt), "decal", QPageSize.ExactMatch))
    pdf.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    pdf.setResolution(2400)
    pdf.setColorModel(QPdfWriter.ColorModel.CMYK)
    pdf.setPdfVersion(QPagedPaintDevice.PdfVersion.PdfVersion_X4)
    oi = QPdfOutputIntent()
    oi.setOutputConditionIdentifier(cs.description() or "CMYK")
    oi.setOutputCondition(cs.description() or "CMYK")
    oi.setOutputProfile(cs)
    pdf.setOutputIntent(oi)
    pdf.setTitle("EyeDecal CMYK")
    return pdf


def export_cmyk_pdf(doc, path, profile_path, mirror=False, bleed=0.0):
    """PDF/X-4, all colours converted to CMYK with the ICC profile (embedded as the output intent), same page as
    export_color_pdf / export_white_pdf."""
    cs = load_profile(profile_path)
    W, H = doc["width"] + 2 * bleed, doc["height"] + 2 * bleed
    pdf = _cmyk_writer(path, cs, page_points(W, H))
    p = QPainter(pdf)
    p.setTransform(core._page_transform(doc, 2400 / 25.4, bleed, mirror))
    core.render(doc, p, cmap=cmyk_mapper(cs))
    p.end()
    return cs.description()
