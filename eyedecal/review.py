"""M3 review round trip: export a base picture for Photoshop, read the user's notes back at the right place.

Export ("导出给 PS 批改") writes three files into a new folder:
  base.png     the picture to draw on (no text on it)
  notes.png    same size, fully transparent: draw notes on a new layer, hide base, export the whole canvas as PNG
  review.json  project / revision ids, base hash, canvas pixels, crop, frames (which rectangle shows which camera),
               base-to-view transform, head and part fingerprints at that time
Import accepts the exported full-canvas PNG, or a PSD (8-bit RGB, raw or RLE): every non-background layer keeps its
own offset (a 757 x 380 stroke layer at (1037, 153) goes back exactly there, it is never centred or stretched).
Anything that cannot prove its placement (no record, different canvas, newer revision, crop) is flagged as a
misplacement risk and needs a manual move / scale / rotate and a confirmation; the original notes are kept as is.
Notes and comparison pictures never enter the printable assets."""
import json
import os
import struct
import time

import numpy as np

from . import set_project as SP
from .i18n import T

FORMAT = "eyedecal-review/1"


# ================================================================ PSD (8-bit RGB) layers
class PsdError(Exception):
    pass


def read_psd(path):
    """{"w", "h", "layers": [{"name", "left", "top", "w", "h", "rgba": HxWx4 uint8, "visible"}], "composite": HxWx4}.
    Supports colour mode RGB, 8 bits, compression raw (0) or RLE (1); other files raise PsdError with a reason."""
    b = open(path, "rb").read()
    if b[:4] != b"8BPS":
        raise PsdError(T("不是 PSD 文件"))
    ver, = struct.unpack(">H", b[4:6])
    nch, H, W, depth, mode = struct.unpack(">HIIHH", b[12:26])
    if ver != 1:
        raise PsdError(T("这是 PSB（大文档格式），请在 PS 里另存为 PSD，或导出整画布 PNG。"))
    if depth != 8 or mode != 3:
        raise PsdError(T("只支持 8 位 RGB 的 PSD（这个是 %d 位、颜色模式 %d）。请在 PS 里：图像 → 模式 → RGB 颜色 / 8 位，"
                         "或隐藏底图后 文件 → 导出 → 导出为 PNG（整个画布）。") % (depth, mode))
    p = 26
    p += 4 + struct.unpack(">I", b[p:p + 4])[0]          # colour mode data
    p += 4 + struct.unpack(">I", b[p:p + 4])[0]          # image resources
    lm_len, = struct.unpack(">I", b[p:p + 4])
    lm_end = p + 4 + lm_len
    p += 4
    layers = []
    if lm_len:
        li_len, = struct.unpack(">I", b[p:p + 4])
        p += 4
        count, = struct.unpack(">h", b[p:p + 2])
        p += 2
        recs = []
        for _ in range(abs(count)):
            t, l, bt, r = struct.unpack(">iiii", b[p:p + 16])
            p += 16
            n, = struct.unpack(">H", b[p:p + 2])
            p += 2
            chans = []
            for _ in range(n):
                cid, size = struct.unpack(">hI", b[p:p + 6])
                chans.append((cid, size))
                p += 6
            p += 4 + 4                                     # blend signature + key
            opacity, clipping, flags = b[p], b[p + 1], b[p + 2]
            p += 4
            extra, = struct.unpack(">I", b[p:p + 4])
            p += 4
            end = p + extra
            q = p
            p += 4 + struct.unpack(">I", b[p:p + 4])[0]    # mask data
            p += 4 + struct.unpack(">I", b[p:p + 4])[0]    # blending ranges
            nl = b[p]
            name = b[p + 1:p + 1 + nl].decode("latin-1")
            p = p + ((1 + nl + 3) // 4) * 4
            while p + 12 <= end:
                key = b[p + 4:p + 8]
                size, = struct.unpack(">I", b[p + 8:p + 12])
                if key == b"luni":
                    u, = struct.unpack(">I", b[p + 12:p + 16])
                    name = b[p + 16:p + 16 + 2 * u].decode("utf-16-be")
                p += 12 + size + (size % 2)
            p = end
            recs.append({"name": name, "top": t, "left": l, "h": bt - t, "w": r - l, "chans": chans,
                         "opacity": opacity, "visible": not (flags & 2)})
        for rec in recs:
            w, h = rec["w"], rec["h"]
            rgba = np.full((max(h, 0), max(w, 0), 4), 255, np.uint8)
            for cid, size in rec["chans"]:
                end = p + size
                if w * h and -1 <= cid <= 2:
                    plane = _decode(b, p, w, h, 1, size)
                    rgba[..., 3 if cid == -1 else cid] = plane.reshape(h, w)
                p = end
            rec["rgba"] = rgba
            del rec["chans"]
            layers.append(rec)
    p = lm_end
    comp = _decode(b, p, W, H, nch, len(b) - p)
    planes = comp.reshape(nch, H, W)
    composite = np.full((H, W, 4), 255, np.uint8)
    for i in range(min(3, nch)):
        composite[..., i] = planes[i]
    return {"w": W, "h": H, "layers": layers, "composite": composite}


def _decode(b, p, w, h, n, size):
    comp, = struct.unpack(">H", b[p:p + 2])
    p += 2
    if comp == 0:
        return np.frombuffer(b[p:p + w * h * n], np.uint8).copy()
    if comp != 1:
        raise PsdError(T("PSD 用了不支持的压缩方式（%d）。请导出整画布 PNG。") % comp)
    counts = struct.unpack(">%dH" % (h * n), b[p:p + 2 * h * n])
    p += 2 * h * n
    out = bytearray(w * h * n)
    j = 0
    for c in counts:
        end = p + c
        while p < end:
            k = b[p]
            p += 1
            if k < 128:
                out[j:j + k + 1] = b[p:p + k + 1]
                p += k + 1
                j += k + 1
            elif k > 128:
                out[j:j + 257 - k] = bytes([b[p]]) * (257 - k)
                p += 1
                j += 257 - k
    if j != w * h * n:
        raise PsdError(T("PSD 图层数据损坏。"))
    return np.frombuffer(bytes(out), np.uint8)


# ================================================================ images
def load_rgba_np(path):
    raw, w, h = SP.load_rgba(path)
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4).copy()


def save_rgba_np(arr, path):
    from PySide6.QtGui import QImage
    h, w = arr.shape[:2]
    img = QImage(np.ascontiguousarray(arr).tobytes(), w, h, w * 4, QImage.Format_RGBA8888)
    if not img.save(path):
        raise OSError(T("写不了文件：") + path)


def over(dst, src, x=0, y=0):
    """Paint straight-alpha RGBA src over dst (in place) with its top-left at (x, y); clipped to dst."""
    H, W = dst.shape[:2]
    h, w = src.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return dst
    s = src[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float64)
    d = dst[y0:y1, x0:x1].astype(np.float64)
    sa, da = s[..., 3:] / 255.0, d[..., 3:] / 255.0
    oa = sa + da * (1 - sa)
    rgb = np.where(oa > 0, (s[..., :3] * sa + d[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-9), 0)
    dst[y0:y1, x0:x1, :3] = np.clip(np.rint(rgb), 0, 255).astype(np.uint8)
    dst[y0:y1, x0:x1, 3:] = np.clip(np.rint(oa * 255), 0, 255).astype(np.uint8)
    return dst


# ================================================================ export / import
def export_review(prj, base_path, out_dir, camera="", frames=None, note_image=None):
    """New folder with base.png / notes.png / review.json; the review is also recorded in the project (base kept as
    an asset). frames: [{"id", "rect": [x, y, w, h] in base pixels, "camera": {...}}]."""
    if os.path.exists(out_dir):
        raise SP.SetError(T("输出文件夹已存在：%s") % out_dir)
    base = load_rgba_np(base_path)
    h, w = base.shape[:2]
    os.makedirs(out_dir)
    bp = os.path.join(out_dir, "base.png")
    save_rgba_np(base, bp)
    save_rgba_np(np.zeros((h, w, 4), np.uint8), os.path.join(out_dir, "notes.png"))
    sha, ext = prj.add_asset_file(bp)
    rid = time.strftime("%Y%m%d-%H%M%S") + "-" + sha[:6]
    rec = {"format": FORMAT, "id": rid, "project": prj.data["id"], "revision": prj.data.get("revision", 0),
           "base": {"sha256": sha, "ext": ext, "px": [w, h]}, "crop": [0, 0, w, h], "camera": camera,
           "frames": frames or [], "viewTransform": [1, 0, 0, 1, 0, 0],
           "parts": {k: (v or {}).get("sha256") for k, v in prj.data["parts"].items()},
           "head": (prj.data.get("head") or {}).get("fingerprint"), "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    with open(os.path.join(out_dir, "review.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "说明.txt"), "w", encoding="utf-8") as f:
        f.write(T("在 PS 打开 base.png，新建透明图层画意见（不要裁切、缩放、旋转画布）。\n"
                  "画完隐藏底图，文件 → 导出 → 导出为 PNG（整个画布），存成 notes.png，回到设计器“导入修改意见”。\n"
                  "也可以直接导入保存的 PSD（8 位 RGB）：每个图层按原位置放回。\n"))
    prj.data.setdefault("reviews", []).append(rec)
    return rec


def import_notes(prj, review, src_path, layer_names=None):
    """Read notes for a review. Returns {"notes": HxWx4 (canvas of the base), "layers": [...], "status", "risks": [...]}.
    status "aligned" only when the placement is proven by the canvas size / PSD offsets and the review matches."""
    W, H = review["base"]["px"]
    risks = []
    layers = []
    if src_path.lower().endswith(".psd"):
        psd = read_psd(src_path)
        if (psd["w"], psd["h"]) != (W, H):
            risks.append(T("PSD 画布 %d × %d 和导出的底图 %d × %d 不一样（裁切或缩放过）。") % (psd["w"], psd["h"], W, H))
        base_like = []
        for L in psd["layers"]:
            full = L["w"] == psd["w"] and L["h"] == psd["h"] and L["left"] == 0 and L["top"] == 0
            opaque = L["w"] * L["h"] and (L["rgba"][..., 3] == 255).all()
            if full and opaque:
                base_like.append(L["name"])        # the base picture (or a flattened copy): not a note
                continue
            if layer_names is not None and L["name"] not in layer_names:
                continue
            if not L["w"] * L["h"]:
                continue
            layers.append({"name": L["name"], "left": L["left"], "top": L["top"], "w": L["w"], "h": L["h"], "rgba": L["rgba"],
                           "visible": L["visible"]})
        canvas = np.zeros((psd["h"], psd["w"], 4), np.uint8)
        for L in layers:
            over(canvas, L["rgba"], L["left"], L["top"])
        src_kind = "psd"
    else:
        canvas = load_rgba_np(src_path)
        if (canvas[..., 3] == 255).all():
            risks.append(T("这张图没有透明部分，像是合成截图：只能当参考，不能当透明笔触。"))
        if canvas.shape[1] != W or canvas.shape[0] != H:
            risks.append(T("批注图 %d × %d 和导出的底图 %d × %d 不一样（裁切或缩放过）。") % (canvas.shape[1], canvas.shape[0], W, H))
        layers.append({"name": os.path.basename(src_path), "left": 0, "top": 0, "w": canvas.shape[1], "h": canvas.shape[0],
                       "rgba": canvas, "visible": True})
        src_kind = "png"
    if review.get("project") not in (None, prj.data["id"]):
        risks.append(T("这份批注属于另一个工程。"))
    cur = {k: (v or {}).get("sha256") for k, v in prj.data["parts"].items()}
    if review.get("parts") and review["parts"] != cur:
        risks.append(T("批注之后部件已经换过版本（批注画在旧版上）。"))
    base_now = prj.asset_path(review["base"]["sha256"], review["base"].get("ext", ".png"))
    if not base_now:
        risks.append(T("找不到这次批注用的底图。"))
    ink = canvas[..., 3] > 0
    if not ink.any():
        risks.append(T("批注是空的（全透明）。"))
    box = None
    if ink.any():
        ys, xs = np.nonzero(ink)
        box = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    frame = None
    for fr in review.get("frames", []):
        x, y, w, h = fr["rect"]
        if box and box[0] >= x and box[1] >= y and box[2] <= x + w and box[3] <= y + h:
            frame = fr["id"]
    return {"notes": canvas, "layers": layers, "status": "aligned" if not risks else "needs-confirm", "risks": risks,
            "bbox": box, "frame": frame, "source": src_kind}


def place(notes, shape, dx=0.0, dy=0.0, scale=1.0, rot_deg=0.0):
    """Manual placement for a notes picture that could not be proven: uniform scale + rotation + move, onto a canvas
    of `shape` (h, w). Returns the transformed RGBA (the original stays untouched)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter, QTransform
    h, w = notes.shape[:2]
    src = QImage(np.ascontiguousarray(notes).tobytes(), w, h, w * 4, QImage.Format_RGBA8888)
    out = QImage(shape[1], shape[0], QImage.Format_RGBA8888)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.setTransform(QTransform().translate(dx, dy).rotate(rot_deg).scale(scale, scale))
    p.drawImage(0, 0, src)
    p.end()
    bpl = out.bytesPerLine()
    a = np.frombuffer(bytes(out.constBits())[: bpl * shape[0]], np.uint8).reshape(shape[0], bpl)[:, : shape[1] * 4]
    return a.reshape(shape[0], shape[1], 4).copy()


def accept_notes(prj, review, result, transform=None):
    """Store the notes canvas as an asset on the review (confirmed placement); printable parts are not touched."""
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".png", dir=prj.stage)
    os.close(fd)
    try:
        save_rgba_np(result["notes"], tmp)
        sha, ext = prj.add_asset_file(tmp)
    finally:
        os.remove(tmp)
    review["notes"] = {"sha256": sha, "ext": ext, "status": "confirmed" if result["risks"] else "aligned",
                       "risks": result["risks"], "transform": transform or [0, 0, 1, 0], "bbox": result["bbox"],
                       "frame": result["frame"], "layers": [{k: v for k, v in L.items() if k != "rgba"} for L in result["layers"]]}
    return review["notes"]


def composite_view(prj, review, notes_opacity=1.0, show_notes=True):
    """Base with notes on top (for the comparison view only)."""
    base = load_rgba_np(prj.asset_path(review["base"]["sha256"], review["base"].get("ext", ".png")))
    if show_notes and review.get("notes"):
        n = load_rgba_np(prj.asset_path(review["notes"]["sha256"], review["notes"]["ext"]))
        if notes_opacity < 1:
            n = n.copy()
            n[..., 3] = (n[..., 3] * notes_opacity).astype(np.uint8)
        over(base, n)
    return base
