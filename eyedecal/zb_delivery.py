"""M6: delivery package that keeps preview, print and ZBrush files apart.

<out>/头模预览/  two OBJ copies (original vertex/face/corner order, with the head's UV), MTL, whole-face texture in the
                normal OBJ orientation, posed previews
<out>/ZBrush/   the same whole-face texture flipped vertically as an 8-bit RGB PSD (ZBrush texture orientation), steps
<out>/水贴/     the four transparent PNGs (printed pieces), set PDFs (colour + White), placement list
<out>/对照/     direct texture / re-applied pieces / difference, reports
<out>/manifest.json  versions and SHA-256 of every file, which file goes where, and four separate result columns:
                offline checks, real ZBrush import, save + reopen, physical trial (never filled in by guesswork)
The flip happens exactly once, when writing the ZBrush PSD, and the manifest says so."""
import json
import os
import shutil
import struct
import time
import uuid

import numpy as np

from .i18n import T


# ================================================================ texture in the head's UV space
def raster_uv(pos, size):
    """Triangles given in pixel space (T,3,2) -> per-pixel (tri, bary); first triangle wins on shared edges."""
    w, h = size
    p = pos
    x0 = np.floor(p[:, :, 0].min(1) - .5).astype(np.int64) + 1
    x1 = np.floor(p[:, :, 0].max(1) - .5).astype(np.int64)
    y0 = np.floor(p[:, :, 1].min(1) - .5).astype(np.int64) + 1
    y1 = np.floor(p[:, :, 1].max(1) - .5).astype(np.int64)
    x0, y0, x1, y1 = np.maximum(x0, 0), np.maximum(y0, 0), np.minimum(x1, w - 1), np.minimum(y1, h - 1)
    bw, bh = np.maximum(x1 - x0 + 1, 0), np.maximum(y1 - y0 + 1, 0)
    tri = np.full(w * h, -1, np.int64)
    bary = np.zeros((w * h, 3))
    n = bw * bh
    order = np.flatnonzero(n > 0)
    cs = np.cumsum(n[order])
    s = 0
    while s < len(order):
        e = max(s + 1, int(np.searchsorted(cs, (cs[s - 1] if s else 0) + 8_000_000, side="right")))
        sub = order[s:e]
        k = n[sub]
        rep = np.repeat(np.arange(len(sub)), k)
        offs = np.arange(k.sum()) - np.repeat(np.cumsum(k) - k, k)
        tw = bw[sub][rep]
        px, py = x0[sub][rep] + offs % tw, y0[sub][rep] + offs // tw
        q = p[sub][rep]
        e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
        det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        rx, ry = px + .5 - q[:, 0, 0], py + .5 - q[:, 0, 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = (rx * e2[:, 1] - e2[:, 0] * ry) / det
            v = (e1[:, 0] * ry - rx * e1[:, 1]) / det
        ins = (np.abs(det) > 1e-12) & (u >= -1e-9) & (v >= -1e-9) & (1 - u - v >= -1e-9)
        pix = (py * w + px)[ins]
        src = np.flatnonzero(ins)
        free = tri[pix] < 0
        pix, src = pix[free], src[free]
        pix, first = np.unique(pix, return_index=True)
        src = src[first]
        tri[pix] = sub[rep[src]]
        bary[pix] = np.stack([1 - u[src] - v[src], u[src], v[src]], 1)
        s = e
    return tri.reshape(h, w), bary.reshape(h, w, 3)


def face_texture(mesh, layers, size=4096, skin=(245, 208, 191)):
    """Whole-face texture in the mesh's own UV layout (normal OBJ orientation: v up -> image row (1 - v) * H).
    layers: [{"img": RGBA, "vertexUV": (N,2) design pixel coords, "faces": bool per triangulated tri}] bottom->top."""
    from .head_fit import triangulate
    from .render3d import sample
    if mesh.get("fvt") is None:
        raise ValueError(T("这颗头没有 UV，不能直接烘焙到原 UV。"))
    tris, src, corners = triangulate(mesh)
    starts = np.r_[0, np.cumsum(mesh["fsize"])[:-1]]
    tvt = mesh["fvt"][starts[src][:, None] + corners]          # (T,3) uv index per corner
    uv = mesh["vt"][tvt]
    pos = np.stack([uv[..., 0] * size, (1 - uv[..., 1]) * size], -1)
    tri, bary = raster_uv(pos, (size, size))
    out = np.zeros((size * size, 3))
    out[:] = skin
    t = tri.ravel()
    hit = t >= 0
    ti, b = t[hit], bary.reshape(-1, 3)[hit]
    col = out[hit]
    for L in layers:
        on = L["faces"][ti]
        if not on.any():
            continue
        d = (L["vertexUV"][tris[ti[on]]] * b[on][:, :, None]).sum(1)
        s = sample(L["img"], d)
        a = s[:, 3:]
        col[on] = s[:, :3] * a + col[on] * (1 - a)
    out[hit] = col
    # overlapping / shared UV islands: report, never silently overwrite
    return np.clip(np.rint(out), 0, 255).astype(np.uint8).reshape(size, size, 3), {"uvTriangles": int(len(tris)),
                                                                                    "coveredPixels": int(hit.sum())}


# ================================================================ PSD writer (8-bit RGB, no layers, RLE)
def _rle_row(row):
    out = bytearray()
    x, n = 0, len(row)
    while x < n:
        end = min(n, x + 128)
        if x + 2 < end and row[x] == row[x + 1] == row[x + 2]:
            a = x
            while x < end and row[x] == row[a]:
                x += 1
            out += bytes([257 - (x - a), row[a]])
        else:
            a = x
            x += 1
            while x < end and not (x + 2 < n and row[x] == row[x + 1] == row[x + 2]):
                x += 1
            out += bytes([x - a - 1]) + bytes(row[a:x])
    return bytes(out)


def write_psd_rgb(rgb, path):
    h, w = rgb.shape[:2]
    rows, lens = [], []
    for c in range(3):
        for y in range(h):
            r = _rle_row(rgb[y, :, c].tobytes())
            rows.append(r)
            lens.append(len(r))
    data = (b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6 + struct.pack(">HIIHH", 3, h, w, 8, 3) +
            struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">H", 1) +
            struct.pack(">%dH" % len(lens), *lens) + b"".join(rows))
    with open(path, "wb") as f:
        f.write(data)


# ================================================================ the package
def _sha(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def export_bundle(out_dir, heads, face_rgb, prints, previews=None, compare=None, set_export=None, info=None):
    """heads: {"Upright": mesh, "Original": mesh} (parsed, with UV); face_rgb: whole-face texture (normal orientation);
    prints: {pid: png path}; previews / compare: {name: RGB/RGBA array}; set_export: callable(folder) that writes the
    set PDFs; info: dict merged into the manifest (project id, revision, head fingerprint, chart hashes ...).
    All-or-nothing: built in <out>.partial-xxxx, verified, then renamed."""
    from .head_fit import write_obj
    from .review import save_rgba_np
    if os.path.exists(out_dir):
        raise FileExistsError(out_dir)
    tmp = out_dir.rstrip("\\/") + ".partial-" + uuid.uuid4().hex[:6]
    try:
        dirs = {k: os.path.join(tmp, k) for k in ("头模预览", "ZBrush", "水贴", "对照")}
        for d in dirs.values():
            os.makedirs(d)
        man = {"format": "eyedecal-zb-bundle/1", "time": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {},
               "where": {}, "orientation": {"头模预览/face.png":"OBJ normal (v up = image top)",
                                            "ZBrush/整脸贴图_ZBrush.psd": "flipped vertically once for ZBrush"},
               "results": {"offline": "passed (see checks)", "zbrushImport": T("未验证：没有在 ZBrush 里实际导入"),
                           "saveReopen": T("未验证：阶段待在 ZBrush 里保存重开后核对"), "physical": T("实物未验")},
               "checks": {}}
        man.update(info or {})
        mtl = "Head.mtl"
        with open(os.path.join(dirs["头模预览"], mtl), "w", encoding="ascii", newline="\n") as f:
            f.write("newmtl Head\nKa 0.2 0.2 0.2\nKd 1 1 1\nKs 0.02 0.02 0.02\nNs 8\nd 1\nillum 2\nmap_Kd face.png\n")
        for name, mesh in heads.items():
            write_obj(mesh, os.path.join(dirs["头模预览"], name + ".obj"), mtl)
            man["where"]["头模预览/%s.obj" % name] = T("预览用头模（%s），和 Head.mtl、face.png 放在一起") % name
        h, w = face_rgb.shape[:2]
        rgba = np.dstack([face_rgb, np.full((h, w), 255, np.uint8)])
        save_rgba_np(rgba, os.path.join(dirs["头模预览"], "face.png"))
        man["where"]["头模预览/face.png"] = T("整脸贴图（OBJ 正常方向，预览软件用）")
        write_psd_rgb(face_rgb[::-1], os.path.join(dirs["ZBrush"], "整脸贴图_ZBrush.psd"))
        man["where"]["ZBrush/整脸贴图_ZBrush.psd"] = T("挂到 ZBrush 头上的贴图（已上下翻转一次，导入时不要再翻）")
        with open(os.path.join(dirs["ZBrush"], "操作单.txt"), "w", encoding="utf-8") as f:
            f.write(T("ZBrush 操作单（只在完整 ZTL 的副本上操作）\n\n"
                      "第 1 步　另存一份完整 ZTL 副本，打开副本，选中实际的头部子工具，核对当前细分层的点数和面数与清单一致。\n\n"
                      "第 2 步　头已有匹配的 UV：Texture → Import 选“整脸贴图_ZBrush.psd”，Tool → Texture Map 选它。不要再翻转。\n"
                      "　　　　头没有 UV：先用 UV Master 从同版头复制 UV 粘回带原阶段的头；有其他 UV 或纹理的，先保留原数据另做预览副本。\n\n"
                      "第 3 步　保留原有阶段：不替换子工具，不重建阶段，不全局切换。\n\n"
                      "第 4 步　另存副本并重开，分别切到装配 A、摆正 B、回到装配 A2，导出 GoZ 和纹理，对比保存前后顶点、面和 UV。\n\n"
                      "没有在 ZBrush 里实际重开切换过的批次，只能写“已生成交付包，阶段待验证”。\n"))
        for pid, p in prints.items():
            shutil.copyfile(p, os.path.join(dirs["水贴"], os.path.basename(p)))
            man["where"]["水贴/" + os.path.basename(p)] = T("印刷用透明水贴（%s）：只用于印刷，不要挂到头上") % pid
        if set_export:
            set_export(os.path.join(dirs["水贴"], "试印"))
            man["where"]["水贴/试印/"] = T("整套试印：彩色 PDF + White 专色 PDF + 放置表 + 检查报告")
        for name, img in (previews or {}).items():
            a = img if img.shape[2] == 4 else np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
            save_rgba_np(a, os.path.join(dirs["头模预览"], name + ".png"))
        for name, img in (compare or {}).items():
            if isinstance(img, (dict, list)):
                with open(os.path.join(dirs["对照"], name + ".json"), "w", encoding="utf-8") as f:
                    json.dump(img, f, ensure_ascii=False, indent=1, default=float)
            else:
                a = img if img.shape[2] == 4 else np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
                save_rgba_np(a, os.path.join(dirs["对照"], name + ".png"))
        # verify: the PSD reads back as the flipped texture; nothing printable sits in the head folders
        from .review import read_psd
        back = read_psd(os.path.join(dirs["ZBrush"], "整脸贴图_ZBrush.psd"))["composite"][..., :3]
        man["checks"]["psdIsFlippedOnce"] = bool(np.array_equal(back[::-1], face_rgb))
        man["checks"]["printsOnlyIn水贴"] = all(not f.startswith("画面") for d in ("头模预览", "ZBrush")
                                               for f in os.listdir(dirs[d]))
        for root, _, files in os.walk(tmp):
            for fn in files:
                p = os.path.join(root, fn)
                man["files"][os.path.relpath(p, tmp).replace("\\", "/")] = _sha(p)
        with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=1, default=float)
        if not all(man["checks"].values()):
            raise RuntimeError("bundle self-check failed: %s" % man["checks"])
        os.replace(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return man


def verify_bundle(folder):
    """Re-hash every file listed in 清单.json (after moving the folder anywhere)."""
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    bad = [rel for rel, h in man["files"].items() if not os.path.exists(os.path.join(folder, rel)) or _sha(os.path.join(folder, rel)) != h]
    return man, bad
