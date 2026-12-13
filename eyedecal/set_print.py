"""Set prepress (M2): one placement table for the whole A4 trial sheet, raster white underbase per part and scale,
raster preflight, and an all-or-nothing export of colour PDF + /White spot PDF + previews + placement list.

Units: millimetres, origin at the paper's top-left, x right, y down. Every output (PDF plates, previews, report) is
drawn from the same placement table, so they can not disagree.

Printed pixels are never resampled: the colour PDF embeds each part's original RGBA (Flate, lossless, with a soft
mask) and maps it onto its millimetre rectangle; the white plate is a 1-bit stencil (ImageMask) at the same pixel
grid, painted in /Separation /White. Editable vector parts are rasterised at the set's pixel density (200 px/mm)."""
import datetime
import json
import math
import os
import shutil
import tempfile
import uuid
import zlib

import numpy as np

from . import set_project as SP
from .i18n import T

A4 = (210.0, 297.0)
PT = 72.0 / 25.4
THIN_INK = 0.10
THIN_WHITE = 0.15
CRUMB = 0.02
SEAM = 0.03
SPECK = 0.0004                         # below (0.02 mm)^2: anti-aliasing specks, summarised instead of listed
VECTOR_PPM = 200.0                     # px per mm for rasterised editable parts
ALGO = "set_print/1"


# ================================================================ part pixels
_cache = {}


def part_pixels(prj, pid, docs=None):
    """(rgba uint8 HxWx4, (w_mm, h_mm), source hash). docs: live documents of editable parts (unsaved edits)."""
    p = prj.data["parts"][pid]
    if p is None:
        raise SP.SetError(T("缺少 %s") % SP.part_label(pid))
    if p["type"] == "png":
        key = ("png", p["sha256"])
        if key not in _cache:
            raw, w, h = SP.load_rgba(prj.part_file(pid))
            _cache[key] = np.frombuffer(raw, np.uint8).reshape(h, w, 4).copy()
        return _cache[key], tuple(p["mm"]), p["sha256"]
    from . import core
    doc = (docs or {}).get(pid) or prj.load_doc(pid)
    h = SP.sha256_bytes(json.dumps(doc, sort_keys=True).encode())
    key = ("doc", h)
    if key not in _cache:
        img = core.render_image(doc, int(round(doc["width"] * VECTOR_PPM)))
        from PySide6.QtGui import QImage
        img = img.convertToFormat(QImage.Format_RGBA8888)
        w, hh, bpl = img.width(), img.height(), img.bytesPerLine()
        a = np.frombuffer(bytes(img.constBits())[: bpl * hh], np.uint8).reshape(hh, bpl)[:, : w * 4]
        _cache[key] = a.reshape(hh, w, 4).copy()
    return _cache[key], (doc["width"], doc["height"]), h


def clear_cache():
    _cache.clear()
    _mask_cache.clear()


# ================================================================ placement table
def plan_sheet(sizes, k, opts):
    """sizes: {pid: (w_mm, h_mm, hash)} at base size. k: calibration factor. Returns a dict:
    {"page": [210, 297], "pages": n, "items": [...], "labels": [...], "rulers": [...], "error": None | text}
    item = {page, setIndex, partId, scalePct, s, xMm, yMm, widthMm, heightMm, sourceHash}.
    Whole sets wrap to the next line / page. Nothing is dropped, cut or shrunk: a set wider than the page is an error."""
    W, H = A4
    m = float(opts.get("marginMm", 10.0))
    gap = float(opts.get("gapMm", 3.0))
    sgap = float(opts.get("setGapMm", 5.0))
    rgap = float(opts.get("rowGapMm", 1.5))
    n_sets = int(opts.get("setsPerScale", 3))
    ruler = float(opts.get("rulerMm", 20.0))
    x0 = m + 12.0                         # left column holds the "95%" labels
    top = m + 12.0                        # two header lines
    bottom = H - m - 10.0                 # ruler zone
    items, labels, rulers = [], [], []
    missing = [p for p in SP.PART_IDS if p not in sizes]
    if missing:
        return {"page": [W, H], "pages": 0, "items": [], "labels": [], "rulers": [],
                "error": T("缺少：%s。完整套件才能排整版。") % "、".join(SP.part_label(p) for p in missing)}
    if n_sets < 1 or not opts.get("scalePct"):
        return {"page": [W, H], "pages": 0, "items": [], "labels": [], "rulers": [],
                "error": T("每档至少 1 套，至少要有一个比例档。")}
    page, y = 0, top
    for pct in opts["scalePct"]:
        s = k * float(pct) / 100.0
        if not (math.isfinite(s) and s > 0):
            return {"page": [W, H], "pages": 0, "items": [], "labels": [], "rulers": [], "error": T("比例必须是正数。")}
        colL = max(sizes["BL"][0], sizes["L"][0]) * s
        colR = max(sizes["BR"][0], sizes["R"][0]) * s
        brow_h = max(sizes["BL"][1], sizes["BR"][1]) * s
        eye_h = max(sizes["L"][1], sizes["R"][1]) * s
        set_w, set_h = colL + gap + colR, brow_h + rgap + eye_h
        if x0 + set_w > W - m + 1e-9 or top + set_h > bottom + 1e-9:
            return {"page": [W, H], "pages": 0, "items": [], "labels": [], "rulers": [],
                    "error": T("%g%% 档一套宽 %.1f mm、高 %.1f mm，A4 放不下。请减小比例或分开排版（不会自动缩小）。")
                    % (pct, set_w, set_h)}
        x = x0
        if y + set_h > bottom:
            page, y = page + 1, top
        labels.append({"page": page, "x": m, "y": y + set_h / 2 + 1.2, "text": "%g%%" % pct})
        for si in range(n_sets):
            if x + set_w > W - m + 1e-9:          # wrap the whole set
                x = x0
                y += set_h + sgap
                if y + set_h > bottom:
                    page, y = page + 1, top
                labels.append({"page": page, "x": m, "y": y + set_h / 2 + 1.2, "text": "%g%%" % pct})
            for pid, cx, cy, cw in (("BL", x, y, colL), ("BR", x + colL + gap, y, colR),
                                    ("L", x, y + brow_h + rgap, colL), ("R", x + colL + gap, y + brow_h + rgap, colR)):
                w, h = sizes[pid][0] * s, sizes[pid][1] * s
                items.append({"page": page, "setIndex": si, "partId": pid, "scalePct": float(pct), "s": s,
                              "xMm": cx + (cw - w) / 2.0, "yMm": cy, "widthMm": w, "heightMm": h,
                              "sourceHash": sizes[pid][2]})
            x += set_w + sgap
        y += set_h + sgap
    pages = page + 1
    for pg in range(pages):
        rulers.append({"page": pg, "x": x0, "y": H - m - 4.0, "lengthMm": ruler})
    return {"page": [W, H], "pages": pages, "items": items, "labels": labels, "rulers": rulers, "error": None}


def plan_sample(sizes, k=1.0):
    """The 26 x 15 mm small sample (第八版 试印_下方标尺10mm.svg): column centres 7 / 19 mm, brows at y 0.8,
    eyes at y 4.3, 10 mm ruler from x 8 to 18 at y 12.5. Used as a position cross-check."""
    items = []
    for pid, cx, y in (("BL", 7, .8), ("BR", 19, .8), ("L", 7, 4.3), ("R", 19, 4.3)):
        w, h = sizes[pid][0] * k, sizes[pid][1] * k
        items.append({"page": 0, "setIndex": 0, "partId": pid, "scalePct": 100.0 * k, "s": k, "xMm": cx - w / 2,
                      "yMm": y, "widthMm": w, "heightMm": h, "sourceHash": sizes[pid][2]})
    return {"page": [26.0, 15.0], "pages": 1, "items": items, "labels": [],
            "rulers": [{"page": 0, "x": 8.0, "y": 12.5, "lengthMm": 10.0}], "error": None}


# ================================================================ masks
_mask_cache = {}


def _edt(mask, sampling):
    from scipy import ndimage
    pad = np.pad(mask, 1)
    return ndimage.distance_transform_edt(pad, sampling=sampling)[1:-1, 1:-1]


def mm_per_px(arr, mm, s):
    h, w = arr.shape[:2]
    return (mm[1] * s / h, mm[0] * s / w)          # (y, x)


def ink_mask(arr, alpha_min=128, skip_translucent=True):
    a = arr[..., 3]
    return a >= alpha_min if skip_translucent else a > 0


def white_mask(arr, mm, s, choke_mm=0.03, alpha_min=128, skip_translucent=True, custom=None, key=None):
    """White underbase at final scale s: ink (alpha >= alpha_min, never by RGB), choked by choke_mm in final mm.
    Distances are physical (per-axis mm per pixel); outside the image counts as transparent."""
    ck = None if key is None else (key, round(s, 9), choke_mm, alpha_min, skip_translucent)
    if ck is not None and ck in _mask_cache:
        return _mask_cache[ck]
    if custom is not None:
        if custom.shape != arr.shape[:2]:
            raise SP.SetError(T("自定义白墨蒙版尺寸和图不一致。"))
        ink = custom >= 128
    else:
        ink = ink_mask(arr, alpha_min, skip_translucent)
    if choke_mm > 0 and ink.any():
        d = _edt(ink, mm_per_px(arr, mm, s))
        out = ink & (d > choke_mm + 1e-12)
    else:
        out = ink
    if ck is not None:
        _mask_cache[ck] = out
    return out


def _thin(mask, width_mm, sampling):
    """Pixels of mask narrower than width_mm: mask minus its morphological opening (disk of radius width/2)."""
    if not mask.any():
        return mask
    r = width_mm / 2.0
    core = _edt(mask, sampling) > r
    if not core.any():
        return mask.copy()
    reach = _edt(~core, sampling) <= r + 0.75 * max(sampling)
    return mask & ~reach


def _components(mask):
    from scipy import ndimage
    lab, n = ndimage.label(mask, structure=np.ones((3, 3), bool))       # 8-connected
    if n == 0:
        return lab, []
    objs = ndimage.find_objects(lab)
    counts = np.bincount(lab.ravel())
    return lab, [(i + 1, counts[i + 1], objs[i]) for i in range(n)]


# ================================================================ preflight
def ack_key(pid, sha, kind, box, pct, opts):
    return "%s|%s|%s|%s|%g|%g|%d" % (pid, sha[:16], kind, ",".join(str(int(v)) for v in box), pct,
                                     float(opts.get("chokeMm", .03)), int(opts.get("alphaMin", 128)))


def preflight_part(arr, mm, s, opts, pid="", sha="", pct=100.0):
    """Findings for one part at one final scale: [{level, kind, text, box:[x0,y0,x1,y1] px, areaMm2, key}]."""
    choke = float(opts.get("chokeMm", 0.03))
    amin = int(opts.get("alphaMin", 128))
    skip = bool(opts.get("skipTranslucent", True))
    samp = mm_per_px(arr, mm, s)
    px_area = samp[0] * samp[1]
    out = []
    name = SP.part_label(pid) if pid else ""

    def add(level, kind, text, box=None, area=None):
        box = [int(v) for v in box] if box is not None else None
        out.append({"level": level, "kind": kind, "text": text, "box": box, "areaMm2": area, "partId": pid,
                    "scalePct": pct, "key": ack_key(pid, sha, kind, box or [], pct, opts)})
    a = arr[..., 3]
    vis = a > 0
    if not vis.any():
        add("error", "empty", T("%s：没有可见图案，导出会是空白。") % name)
        return out
    ink = ink_mask(arr, amin, True)
    border = np.zeros_like(vis)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    if (vis & border).any():
        ys, xs = np.nonzero(vis & border)
        add("warn", "edge", T("%s：图案碰到了画布边，可能被裁掉了一部分（展开时裁切边要留透明余量）。") % name,
            [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1])
    low = vis & ~ink
    if low.any() and skip:
        add("info", "translucent", T("%s：%.4f mm² 的像素不透明度低于 %d/255，按规则不铺白墨（印出来是透明色）。")
            % (name, low.sum() * px_area, amin), area=float(low.sum() * px_area))
    white = white_mask(arr, mm, s, choke, amin, skip, key=(sha, mm))
    if ink.any() and not white.any():
        add("warn", "white_empty", T("%s：白墨内缩 %.3f mm 后整张白墨都没了，眼白和高光会透明。") % (name, choke))
    thin_i = _thin(ink, THIN_INK, samp)
    if thin_i.sum() * px_area > 0.002:
        ys, xs = np.nonzero(thin_i)
        add("warn", "thin_ink", T("%s：有 %.3f mm² 的彩色细于 %.2f mm，容易断线。") % (name, thin_i.sum() * px_area, THIN_INK),
            [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], float(thin_i.sum() * px_area))
    thin_w = _thin(white, THIN_WHITE, samp)
    if thin_w.sum() * px_area > 0.002:
        ys, xs = np.nonzero(thin_w)
        add("info", "thin_white", T("%s：有 %.3f mm² 的白墨细于 %.2f mm，大多印不出来。") % (name, thin_w.sum() * px_area, THIN_WHITE),
            [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], float(thin_w.sum() * px_area))
    lab, comps = _components(ink)
    noise = max(6 * px_area, SPECK)
    specks = [(i, n, sl) for i, n, sl in comps if n * px_area < noise]
    if specks:
        add("info", "speck", T("%s：另有 %d 个小于 %.4f mm² 的抗锯齿散点（几个像素），印不出来，不单独列出。")
            % (name, len(specks), noise), area=float(sum(n for _, n, _ in specks) * px_area))
    for i, n, sl in comps:
        area = n * px_area
        box = [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop]
        if area < noise:
            continue
        if area < CRUMB:
            has_white = bool(white[sl][lab[sl] == i].any())
            add("warn", "crumb", T("%s：独立小块 %.4f mm²（小于 %.2f mm²，像素 x %d–%d、y %d–%d），泡水时容易掉；%s")
                % (name, area, CRUMB, box[0], box[2] - 1, box[1], box[3] - 1,
                   T("内缩后白墨还在。") if has_white else T("内缩后这块没有白墨。")), box, float(area))
        elif not white[sl][lab[sl] == i].any() and choke > 0:
            add("info", "white_lost", T("%s：一块 %.4f mm² 的图案内缩后没有白墨（太细），印出来偏透。") % (name, area), box, float(area))
    # visible narrow gaps between inked areas (pixel gaps; path gaps of editable parts are reported separately)
    r = SEAM / 2.0
    if min(samp) * 2 > SEAM:
        add("info", "coarse", T("%s：分辨率太低（每像素 %.3f mm），测不出 %.2f mm 的窄缝。") % (name, max(samp), SEAM))
    else:
        dil = _edt(~ink, samp) <= r + 1e-12
        closed = dil & (_edt(dil, samp) > r)
        seam = closed & ~ink & ~low
        if seam.sum() * px_area > 0.003:
            ys, xs = np.nonzero(seam)
            add("info", "seam", T("%s：图案之间有 %.4f mm² 的极窄透明缝（窄于 %.2f mm），印出来可能断开或糊在一起。")
                % (name, seam.sum() * px_area, SEAM), [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1],
                float(seam.sum() * px_area))
    return out


def preflight_set(prj, k, opts, docs=None):
    """Findings for every part at every scale, plus acknowledged ones marked. Vector parts also get the old path check."""
    from . import prepress
    res = []
    if not prj.complete():
        res.append({"level": "error", "kind": "missing", "partId": "", "scalePct": None, "box": None, "areaMm2": None,
                    "key": "missing", "text": T("缺少：%s。缺件时不能导出完整套件。") % "、".join(SP.part_label(p) for p in prj.missing())})
    acks = {a["key"] for a in prj.data.get("acks", [])}
    for pid in SP.PART_IDS:
        if not prj.data["parts"].get(pid):
            continue
        arr, mm, sha = part_pixels(prj, pid, docs)
        for pct in opts["scalePct"]:
            for f in preflight_part(arr, mm, k * pct / 100.0, opts, pid, sha, pct):
                f["acked"] = f["key"] in acks
                res.append(f)
        p = prj.data["parts"][pid]
        if p["type"] == "eye-svg":
            doc = (docs or {}).get(pid) or prj.load_doc(pid)
            items, _ = prepress.preflight(doc, float(opts.get("chokeMm", .03)), bool(opts.get("skipTranslucent", True)))
            for lv, text in items:
                if lv != "ok":
                    res.append({"level": lv, "kind": "vector", "partId": pid, "scalePct": 100.0, "box": None,
                                "areaMm2": None, "key": "vector|" + pid + "|" + text, "acked": False,
                                "text": T("%s（矢量路径检查，100%%）：%s") % (SP.part_label(pid), text)})
    return res


def ack(prj, finding, note=""):
    """Record "keep this stroke" for one finding (tied to the part hash, scale and prepress settings)."""
    rec = {"key": finding["key"], "partId": finding["partId"], "kind": finding["kind"], "box": finding["box"],
           "scalePct": finding["scalePct"], "sha256": prj.data["parts"][finding["partId"]]["sha256"],
           "chokeMm": prj.data["print"]["chokeMm"], "alphaMin": prj.data["print"]["alphaMin"],
           "note": note, "time": datetime.datetime.now().isoformat(timespec="seconds")}
    prj.data.setdefault("acks", [])
    if all(a["key"] != rec["key"] for a in prj.data["acks"]):
        prj.data["acks"].append(rec)
    return rec


# ================================================================ PDF writer (multi-page, lossless images, White spot)
class Pdf:
    def __init__(self, w_mm, h_mm):
        self.w, self.h = w_mm * PT, h_mm * PT
        self.objs = [None, None]                # 1 catalog, 2 pages (filled at save)
        self.pages = []
        self.xobjects = {}
        self.font = self._add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        fn = self._add(b"<< /FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 0 0 1] /N 1 >>")
        self.white_cs = self._add(b"[/Separation /White /DeviceCMYK %d 0 R]" % fn)

    def _add(self, body, stream=None):
        self.objs.append((body, stream))
        return len(self.objs)

    def _stream(self, dict_body, data):
        return self._add(dict_body + b" /Length %d >>" % len(data), data)

    def image_rgba(self, arr, name):
        h, w = arr.shape[:2]
        rgb = np.ascontiguousarray(arr[..., :3]).tobytes()
        a = arr[..., 3]
        smask = ""
        if (a < 255).any():
            sm = self._stream(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray "
                              b"/BitsPerComponent 8 /Filter /FlateDecode" % (w, h), zlib.compress(a.tobytes(), 9))
            smask = " /SMask %d 0 R" % sm
        n = self._stream(("<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                          "/BitsPerComponent 8 /Filter /FlateDecode%s" % (w, h, smask)).encode(), zlib.compress(rgb, 9))
        self.xobjects[name] = n
        return name

    def image_mask(self, mask, name):
        h, w = mask.shape
        bits = np.packbits(mask, axis=1).tobytes()     # rows padded to whole bytes, 1 = paint (Decode [1 0])
        n = self._stream(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ImageMask true /BitsPerComponent 1 "
                         b"/Decode [1 0] /Filter /FlateDecode" % (w, h), zlib.compress(bits, 9))
        self.xobjects[name] = n
        return name

    def new_page(self):
        self.pages.append([])

    def _rect(self, x, y, w, h):
        return "%.5f 0 0 %.5f %.5f %.5f cm" % (w * PT, h * PT, x * PT, self.h - (y + h) * PT)

    def draw_image(self, name, x, y, w, h):
        self.pages[-1].append("q %s /%s Do Q" % (self._rect(x, y, w, h), name))

    def fill_mask_white(self, name, x, y, w, h):
        self.pages[-1].append("q /CSW cs 1 scn %s /%s Do Q" % (self._rect(x, y, w, h), name))

    def line(self, x0, y0, x1, y1, w_mm=0.1):
        self.pages[-1].append("q 0 G %.4f w %.4f %.4f m %.4f %.4f l S Q" % (w_mm * PT, x0 * PT, self.h - y0 * PT,
                                                                              x1 * PT, self.h - y1 * PT))

    def text(self, x, y, s, size=7):
        s = s.encode("cp1252", "replace").decode("cp1252").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.pages[-1].append("q 0 g BT /F1 %.1f Tf %.4f %.4f Td (%s) Tj ET Q" % (size, x * PT, self.h - y * PT, s))

    def save(self, path):
        xo = " ".join("/%s %d 0 R" % (k, v) for k, v in self.xobjects.items())
        res = "<< /ColorSpace << /CSW %d 0 R >> /Font << /F1 %d 0 R >> /XObject << %s >> >>" % (self.white_cs, self.font, xo)
        kids = []
        for ops in self.pages:
            content = ("\n".join(ops) + "\n").encode("cp1252")
            c = self._add(b"<< /Length %d >>" % len(content), content)
            kids.append(self._add(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] /Resources %s /Contents %d 0 R >>"
                                   % (self.w, self.h, res, c)).encode()))
        self.objs[0] = (b"<< /Type /Catalog /Pages 2 0 R >>", None)
        self.objs[1] = (("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % k for k in kids), len(kids))).encode(), None)
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, (body, stream) in enumerate(self.objs, 1):
            offs.append(len(out))
            out += b"%d 0 obj\n" % i + body
            if stream is not None:
                out += b"\nstream\n" + stream + b"\nendstream"
            out += b"\nendobj\n"
        x = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(self.objs) + 1)
        for o in offs:
            out += b"%010d 00000 n \n" % o
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(self.objs) + 1, x)
        with open(path, "wb") as f:
            f.write(bytes(out))


# ================================================================ export
def _ruler(pdf, r):
    x, y, L = r["x"], r["y"], r["lengthMm"]
    pdf.line(x, y, x + L, y, 0.15)
    for i in range(int(round(L)) + 1):
        tl = 2.2 if i % 10 == 0 else (1.5 if i % 5 == 0 else 0.9)
        pdf.line(x + i, y, x + i, y - tl, 0.08)
    pdf.text(x + L + 2.0, y + 0.8, "%g mm" % L)


def _guides(pdf, plan, pg, title, plate):
    W, H = plan["page"]
    note = "Print at 100% / actual size, no fit-to-page, no mirroring. Check the ruler."
    if W >= 100:
        pdf.text(10.0, 13.0, "%s   %s   page %d/%d   %s" % (title, plate, pg + 1, plan["pages"], datetime.date.today().isoformat()))
        pdf.text(10.0, 18.0, note)
    for lab in plan["labels"]:
        if lab["page"] == pg:
            pdf.text(lab["x"], lab["y"], lab["text"])
    for it in plan["items"]:
        if it["page"] == pg and it["setIndex"] == 0 and it["partId"] in ("BL", "BR") and W >= 100:
            pdf.text(it["xMm"], it["yMm"] - 0.6, it["partId"], 4)
    for r in plan["rulers"]:
        if r["page"] == pg:
            _ruler(pdf, r)


def sizes_of(prj, docs=None):
    out = {}
    for pid in SP.PART_IDS:
        if prj.data["parts"].get(pid):
            arr, mm, sha = part_pixels(prj, pid, docs)
            out[pid] = (mm[0], mm[1], sha)
    return out


def write_pdfs(prj, plan, opts, color_path, white_path, docs=None, title="EyeDecal set"):
    choke = float(opts.get("chokeMm", .03))
    amin = int(opts.get("alphaMin", 128))
    skip = bool(opts.get("skipTranslucent", True))
    W, H = plan["page"]
    cpdf, wpdf = Pdf(W, H), Pdf(W, H)
    names, wnames = {}, {}
    for pid in SP.PART_IDS:
        arr, mm, sha = part_pixels(prj, pid, docs)
        names[pid] = cpdf.image_rgba(arr, "I" + pid)
    for pg in range(plan["pages"]):
        cpdf.new_page()
        wpdf.new_page()
        for it in plan["items"]:
            if it["page"] != pg:
                continue
            pid = it["partId"]
            cpdf.draw_image(names[pid], it["xMm"], it["yMm"], it["widthMm"], it["heightMm"])
            key = (pid, round(it["s"], 9))
            if key not in wnames:
                arr, mm, sha = part_pixels(prj, pid, docs)
                m = white_mask(arr, mm, it["s"], choke, amin, skip, key=(sha, mm))
                wnames[key] = wpdf.image_mask(m, "W%s_%d" % (pid, len(wnames))) if m.any() else None
            if wnames[key]:
                wpdf.fill_mask_white(wnames[key], it["xMm"], it["yMm"], it["widthMm"], it["heightMm"])
        _guides(cpdf, plan, pg, title, "COLOUR")
        _guides(wpdf, plan, pg, title, "WHITE plate (spot colour /White)")
    cpdf.save(color_path)
    wpdf.save(white_path)


def render_preview(prj, plan, px_per_mm, mode, docs=None, opts=None, page=0, crop=None):
    """QImage of a page: mode 'skin' (colour on skin tone), 'dark', 'white' (white plate alone on dark),
    'overlay' (colour with the white plate outlined in cyan). crop = (x, y, w, h) mm."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    opts = opts or prj.data["print"]
    x0, y0, cw, ch = crop or (0, 0, plan["page"][0], plan["page"][1])
    img = QImage(max(1, int(cw * px_per_mm)), max(1, int(ch * px_per_mm)), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor({"skin": "#f5d0bf", "dark": "#2b2b30", "white": "#2b2b30", "overlay": "#7a7a7a"}[mode]))
    p = QPainter(img)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.scale(px_per_mm, px_per_mm)
    p.translate(-x0, -y0)
    for it in plan["items"]:
        if it["page"] != page:
            continue
        arr, mm, sha = part_pixels(prj, it["partId"], docs)
        r = QRectF(it["xMm"], it["yMm"], it["widthMm"], it["heightMm"])
        if crop and not r.intersects(QRectF(x0, y0, cw, ch)):
            continue
        if mode in ("skin", "dark", "overlay"):
            q = QImage(arr.tobytes(), arr.shape[1], arr.shape[0], arr.shape[1] * 4, QImage.Format_RGBA8888)
            p.drawImage(r, q)
        if mode in ("white", "overlay"):
            m = white_mask(arr, mm, it["s"], float(opts["chokeMm"]), int(opts["alphaMin"]), bool(opts["skipTranslucent"]),
                           key=(sha, mm))
            rgba = np.zeros(m.shape + (4,), np.uint8)
            if mode == "white":
                rgba[m] = (255, 255, 255, 255)
            else:
                from scipy import ndimage
                edge = m & ~ndimage.binary_erosion(m, iterations=max(1, int(round(0.01 / (mm[0] * it["s"] / m.shape[1])))))
                rgba[edge] = (0, 220, 255, 255)
            q = QImage(rgba.tobytes(), m.shape[1], m.shape[0], m.shape[1] * 4, QImage.Format_RGBA8888)
            p.drawImage(r, q)
    p.setPen(QColor("#000000"))
    for rr in plan["rulers"]:
        if rr["page"] == page:
            p.drawLine(rr["x"], rr["y"], rr["x"] + rr["lengthMm"], rr["y"])
    p.end()
    return img


def export_set(prj, out_dir, k, opts=None, docs=None, title=None, allow_warnings=True, preflight=None):
    """All-or-nothing: write into <out_dir>.partial-xxxx, check, then rename to out_dir (must not exist).
    Returns the summary dict (also saved as 检查报告.json)."""
    opts = dict(prj.data["print"], **(opts or {}))
    if not prj.complete():
        raise SP.SetError(T("缺少：%s。缺件时不能导出完整套件。") % "、".join(SP.part_label(p) for p in prj.missing()))
    if os.path.exists(out_dir):
        raise SP.SetError(T("输出文件夹已存在，换一个名字（不会混进旧文件）：%s") % out_dir)
    sizes = sizes_of(prj, docs)
    plan = plan_sheet(sizes, k, opts)
    if plan["error"]:
        raise SP.SetError(plan["error"])
    findings = preflight if preflight is not None else preflight_set(prj, k, opts, docs)
    blocking = [f for f in findings if f["level"] == "error"]
    if blocking:
        raise SP.SetError(T("印前检查有错误，没有导出：\n") + "\n".join(f["text"] for f in blocking))
    tmp = out_dir.rstrip("\\/") + ".partial-" + uuid.uuid4().hex[:6]
    os.makedirs(tmp)
    try:
        title = title or ("EyeDecal set %s rev %s" % (prj.data["id"], prj.data.get("revision", 0)))
        cpath, wpath = os.path.join(tmp, "套件_彩色.pdf"), os.path.join(tmp, "套件_White专色.pdf")
        write_pdfs(prj, plan, opts, cpath, wpath, docs, title)
        previews = {}
        for mode, fname in (("skin", "预览_肤色底.png"), ("dark", "预览_深色底.png"), ("white", "预览_白墨单看.png"),
                            ("overlay", "预览_套准叠加.png")):
            for pg in range(plan["pages"]):
                f = fname if plan["pages"] == 1 else fname.replace(".png", "_p%d.png" % (pg + 1))
                render_preview(prj, plan, 12.0, mode, docs, opts, pg).save(os.path.join(tmp, f))
                previews.setdefault(mode, []).append(f)
        # zoom of the first set of each scale (colour + white outline) for a close look
        for pct in opts["scalePct"]:
            its = [i for i in plan["items"] if i["scalePct"] == float(pct) and i["setIndex"] == 0]
            x0 = min(i["xMm"] for i in its) - 1
            y0 = min(i["yMm"] for i in its) - 1
            x1 = max(i["xMm"] + i["widthMm"] for i in its) + 1
            y1 = max(i["yMm"] + i["heightMm"] for i in its) + 1
            render_preview(prj, plan, 100.0, "overlay", docs, opts, its[0]["page"], (x0, y0, x1 - x0, y1 - y0)).save(
                os.path.join(tmp, "放大_套准_%g%%.png" % pct))
        inputs = {pid: {"sha256": sizes[pid][2], "mm": list(sizes[pid][:2]), "type": prj.data["parts"][pid]["type"],
                        "role": prj.data["parts"][pid]["role"]} for pid in SP.PART_IDS}
        summary = {"format": "eyedecal-set-export/1", "algorithm": ALGO, "project": prj.data["id"],
                   "revision": prj.data.get("revision", 0), "time": datetime.datetime.now().isoformat(timespec="seconds"),
                   "k": k, "calibration": prj.data.get("calibration"), "print": opts, "pages": plan["pages"],
                   "pieces": len(plan["items"]), "inputs": inputs,
                   "files": {"color": "套件_彩色.pdf", "white": "套件_White专色.pdf", "previews": previews},
                   "findings": [{k2: v for k2, v in f.items()} for f in findings]}
        with open(os.path.join(tmp, "放置表.json"), "w", encoding="utf-8") as f:
            json.dump({"units": "mm, origin top-left of the page, x right, y down", "page": plan["page"],
                       "pages": plan["pages"], "items": plan["items"], "labels": plan["labels"], "rulers": plan["rulers"]},
                      f, ensure_ascii=False, indent=1)
        with open(os.path.join(tmp, "检查报告.json"), "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
        with open(os.path.join(tmp, "检查报告.txt"), "w", encoding="utf-8") as f:
            f.write(report_text(summary))
        # self-check before handing over: both plates parse with the same page count and page size
        pc, pw = pdf_pages(cpath), pdf_pages(wpath)
        if pc != pw or len(pc) != plan["pages"]:
            raise SP.SetError(T("彩色版和白墨版页数或页面尺寸不一致，没有导出。"))
        os.replace(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    summary["dir"] = out_dir
    return summary


def pdf_pages(path):
    """[MediaBox] of each page, read back from the file we wrote."""
    import re
    data = open(path, "rb").read()
    return [m.group(1).decode() for m in re.finditer(rb"/Type /Page /Parent 2 0 R /MediaBox \[([^\]]+)\]", data)]


def report_text(summary):
    lines = [T("眉眼套件 试印导出检查报告"), "",
             T("工程 %s 修订 %s，%s") % (summary["project"], summary["revision"], summary["time"]),
             T("实物校准倍数 k = %.4f；比例档 %s；每档 %d 套；共 %d 片，%d 页 A4") % (
                 summary["k"], "/".join("%g%%" % p for p in summary["print"]["scalePct"]),
                 summary["print"]["setsPerScale"], summary["pieces"], summary["pages"]),
             T("白墨内缩 %.3f mm；不透明度 ≥ %d/255 才铺白墨") % (summary["print"]["chokeMm"], summary["print"]["alphaMin"]), ""]
    for pid, inp in summary["inputs"].items():
        lines.append("%s  %s  %.3f × %.3f mm  sha256 %s" % (pid, SP.part_label(pid), inp["mm"][0], inp["mm"][1], inp["sha256"]))
    lines.append("")
    lv = {"error": T("错误"), "warn": T("注意"), "info": T("提示")}
    for f in summary["findings"]:
        lines.append("[%s]%s %s" % (lv.get(f["level"], f["level"]), T("（已确认保留）") if f.get("acked") else "", f["text"]))
    if not summary["findings"]:
        lines.append(T("没有发现问题。"))
    lines += ["", T("实物未验：请按实际大小打印（关掉适应纸张），先量标尺，再在试头上湿贴。")]
    return "\n".join(lines) + "\n"
