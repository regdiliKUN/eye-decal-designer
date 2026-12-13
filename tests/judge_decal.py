"""眼贴制作质量评判：对照源图和印厂生产要求，给导出结果打分。

用法: python judge_decal.py <导出目录> [源图 PNG] [宽mm 高mm]
检查项（水贴印刷经验值）：
  还原度   导出彩色图 vs 源图：墨迹 IoU、墨迹内平均色差
  尺寸     PNG 像素/DPI 换算的毫米是否等于画板
  白墨     白底是否超出彩色墨迹（露白边）、内缩量
  细线     墨迹局部宽度 < 0.10 mm（彩墨难印）、白墨 < 0.15 mm（白墨印不出）
  碎片     面积 < 0.02 mm² 的孤立小块（泡水易掉/印不出）
  PDF      白底是否真 White 专色（/Separation /White）
  版面     是否有试贴多档、左右眼成对、标尺
"""
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

OUT = sys.argv[1]
SRC = sys.argv[2] if len(sys.argv) > 2 else None
MM = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else None


def load(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(float)


def widths(mask, px_mm):
    """每个墨迹像素所在笔画的局部宽度（mm）：距离变换脊线值×2 扩散回笔画。"""
    dt = ndimage.distance_transform_edt(mask)
    loc = ndimage.maximum_filter(dt, size=3)
    return (2 * loc - 1) * px_mm


def judge(out, src=None, mm=None):
    rep = {}
    col = [p for p in glob.glob(os.path.join(out, "*.png")) if "白底" not in p and "镜像" not in p and "White" not in p]
    col = sorted(col)[0]
    wht = [p for p in glob.glob(os.path.join(out, "*.png")) if ("白底" in p or "White" in p) and "镜像" not in p]
    im = Image.open(col)
    a = load(col)
    H, W = a.shape[:2]
    dpi = im.info.get("dpi", (0, 0))[0]
    px_mm = 25.4 / dpi if dpi else (mm[0] / W if mm else 0.01)
    rep["文件"] = os.path.basename(col)
    rep["尺寸_mm"] = [round(W * px_mm, 3), round(H * px_mm, 3)]
    if mm:
        rep["尺寸误差_mm"] = round(max(abs(W * px_mm - mm[0]), abs(H * px_mm - mm[1])), 3)
    ink = a[..., 3] >= 128
    rep["半透明边像素占比"] = round(float(((a[..., 3] > 0) & (a[..., 3] < 255)).sum() / max(1, (a[..., 3] > 0).sum())), 3)
    # 还原度
    if src:
        s = Image.open(src).convert("RGBA").resize((W, H), Image.LANCZOS)
        s = np.asarray(s).astype(float)
        sink = s[..., 3] >= 128
        rep["墨迹IoU"] = round(float((ink & sink).sum() / max(1, (ink | sink).sum())), 4)
        both = ink & sink
        de = np.sqrt(((a[..., :3] - s[..., :3]) ** 2).sum(-1))[both]
        rep["墨迹平均色差RGB"] = round(float(de.mean()), 1)
        rep["色差>40的像素占比"] = round(float((de > 40).mean()), 3)
    # 细线
    w = widths(ink, px_mm)
    rep["彩墨<0.10mm占比"] = round(float((w[ink] < 0.10).mean()), 4)
    lab, n = ndimage.label(ink)
    areas = ndimage.sum(ink, lab, range(1, n + 1)) * px_mm * px_mm
    rep["墨迹连通块"] = int(n)
    rep["碎片<0.02mm²"] = int((areas < 0.02).sum())
    # 白墨
    if wht:
        b = load(wht[0])
        if b.shape[:2] != a.shape[:2]:
            b = np.asarray(Image.open(wht[0]).convert("RGBA").resize((W, H))).astype(float)
        wm = b[..., 3] >= 128
        rep["白底文件"] = os.path.basename(wht[0])
        outside = wm & ~ink
        rep["白墨露出彩墨外_像素"] = int(outside.sum())
        rep["白墨露出占白墨比"] = round(float(outside.sum() / max(1, wm.sum())), 4)
        # 内缩量：彩墨边界到白墨边界的平均距离
        d_in = ndimage.distance_transform_edt(ink)
        edge_w = wm & ~ndimage.binary_erosion(wm)
        rep["白墨平均内缩_mm"] = round(float(d_in[edge_w].mean() * px_mm), 4) if edge_w.any() else None
        ww = widths(wm, px_mm)
        rep["白墨<0.15mm占比"] = round(float((ww[wm] < 0.15).mean()), 4) if wm.any() else None
    else:
        rep["白底文件"] = None
    # PDF 专色
    pdfs = [p for p in glob.glob(os.path.join(out, "*.pdf"), recursive=True)]
    sep = False
    for p in pdfs:
        if "白底" in p or "White" in p:
            sep |= b"/Separation" in open(p, "rb").read()
    rep["PDF白墨为专色"] = sep if pdfs else None
    rep["PDF页数据"] = []
    for p in pdfs:
        t = open(p, "rb").read()
        m = re.search(rb"/MediaBox\s*\[\s*([\d.\s-]+)\]", t)
        rep["PDF页数据"].append([os.path.basename(p), m.group(1).decode().split() if m else None])
    names = " ".join(os.path.basename(p) for p in glob.glob(os.path.join(out, "*")))
    rep["含镜像另一眼"] = ("镜像" in names) or ("画面右" in names)
    rep["含试贴多档/整版"] = bool(re.search(r"95|105|整版|试贴|sheet", names))
    return rep


if __name__ == "__main__":
    print(json.dumps(judge(OUT, SRC, MM), ensure_ascii=False, indent=1))
