"""Small orthographic software renderer (numpy, no Blender needed for previews).

rasterize(): z-buffer with per-pixel triangle id and barycentric weights (pixel centres at i + 0.5).
shade(): skin base + lambert light; layers paint textures through either per-vertex design coordinates (the direct
projection) or per-triangle-corner UVs (unrolled PNG re-applied), with straight-alpha "over" in a fixed order.
Direct texture and re-applied pieces use the same camera, mesh, light, sampling and size, so their difference
images mean something. Out-of-range UVs are transparent (clip, never tile)."""
import numpy as np

SKIN = (245, 208, 191)


def rasterize(V, tris, cam, sel=None):
    from .head_fit import to_screen
    w, h = cam["size"]
    S = to_screen(cam, V)
    T_ = tris if sel is None else tris[sel]
    ids_all = np.arange(len(tris)) if sel is None else np.asarray(sel)
    p = S[T_]                                            # (T,3,3)
    x0 = np.floor(p[:, :, 0].min(1) - 0.5).astype(np.int64) + 1
    x1 = np.floor(p[:, :, 0].max(1) - 0.5).astype(np.int64)
    y0 = np.floor(p[:, :, 1].min(1) - 0.5).astype(np.int64) + 1
    y1 = np.floor(p[:, :, 1].max(1) - 0.5).astype(np.int64)
    x0, y0 = np.maximum(x0, 0), np.maximum(y0, 0)
    x1, y1 = np.minimum(x1, w - 1), np.minimum(y1, h - 1)
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    ok = (bw > 0) & (bh > 0)
    zbuf = np.full(w * h, np.inf)
    tri_map = np.full(w * h, -1, np.int64)
    bary = np.zeros((w * h, 3))
    idx = np.flatnonzero(ok)
    # chunks keep memory bounded for big triangles
    area = (bw[idx] * bh[idx]).astype(np.int64)
    order = np.argsort(area)
    idx, area = idx[order], area[order]
    csum = np.cumsum(area)
    start = 0
    CH = 6_000_000
    while start < len(idx):
        end = int(np.searchsorted(csum, (csum[start - 1] if start else 0) + CH, side="right"))
        end = max(end, start + 1)
        sub = idx[start:end]
        n = bw[sub] * bh[sub]
        rep = np.repeat(np.arange(len(sub)), n)
        offs = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        tw = bw[sub][rep]
        px = x0[sub][rep] + offs % tw
        py = y0[sub][rep] + offs // tw
        q = p[sub][rep]
        cx, cy = px + 0.5, py + 0.5
        ax, ay = q[:, 0, 0], q[:, 0, 1]
        e1x, e1y = q[:, 1, 0] - ax, q[:, 1, 1] - ay
        e2x, e2y = q[:, 2, 0] - ax, q[:, 2, 1] - ay
        det = e1x * e2y - e2x * e1y
        good = np.abs(det) > 1e-12
        dx, dy = cx - ax, cy - ay
        with np.errstate(divide="ignore", invalid="ignore"):
            u = (dx * e2y - e2x * dy) / det
            v = (e1x * dy - dx * e1y) / det
        wgt0 = 1 - u - v
        inside = good & (u >= -1e-9) & (v >= -1e-9) & (wgt0 >= -1e-9)
        if inside.any():
            z = q[:, 0, 2] * wgt0 + q[:, 1, 2] * u + q[:, 2, 2] * v
            pix = (py * w + px)[inside]
            zz = z[inside]
            o = np.lexsort((zz, pix))
            pix, zz = pix[o], zz[o]
            first = np.r_[True, pix[1:] != pix[:-1]]
            pix, zz = pix[first], zz[first]
            src = np.flatnonzero(inside)[o][first]
            better = zz < zbuf[pix]
            pix, zz, src = pix[better], zz[better], src[better]
            zbuf[pix] = zz
            tri_map[pix] = ids_all[sub[rep[src]]]
            bary[pix] = np.stack([wgt0[src], u[src], v[src]], 1)
        start = end
    return {"tri": tri_map.reshape(h, w), "bary": bary.reshape(h, w, 3), "z": zbuf.reshape(h, w), "size": (w, h)}


def normals(V, tris):
    n = np.cross(V[tris[:, 1]] - V[tris[:, 0]], V[tris[:, 2]] - V[tris[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)


def sample(img, uv_px):
    """Bilinear sample of straight RGBA img (H,W,4) at pixel coords (x, y) with pixel centres at i + 0.5;
    outside -> transparent. Colours are averaged premultiplied (no dark fringes)."""
    h, w = img.shape[:2]
    x = uv_px[:, 0] - 0.5
    y = uv_px[:, 1] - 0.5
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx, fy = x - x0, y - y0
    out = np.zeros((len(x), 4))
    acc = np.zeros((len(x), 4))
    for dx, dy, wt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        xi, yi = x0 + dx, y0 + dy
        ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        c = np.zeros((len(x), 4))
        c[ok] = img[yi[ok], xi[ok]].astype(np.float64)
        a = c[:, 3:] / 255.0
        acc[:, :3] += c[:, :3] * a * wt[:, None]
        acc[:, 3] += a[:, 0] * wt
    out[:, 3] = acc[:, 3]
    out[:, :3] = np.where(acc[:, 3:] > 1e-9, acc[:, :3] / np.maximum(acc[:, 3:], 1e-9), 0)
    return out                                             # rgb 0..255, alpha 0..1


def shade(V, tris, cam, raster, layers, light=True):
    """layers: list of dicts painted bottom->top:
         {"img": RGBA, "vertexUV": (N,2) pixel coords in img, "faces": bool mask (T,)}       direct projection
         {"img": RGBA, "cornerUV": (T,3,2) pixel coords in img, "faces": bool mask (T,)}     unrolled piece
    Returns uint8 RGB (H,W,3); background stays neutral grey."""
    h, w = raster["tri"].shape
    tri = raster["tri"].ravel()
    hit = tri >= 0
    ti = tri[hit]
    b = raster["bary"].reshape(-1, 3)[hit]
    col = np.tile(np.array(SKIN, float), (len(ti), 1))
    for L in layers:
        on = L["faces"][ti]
        if not on.any():
            continue
        if "vertexUV" in L:
            uv = (L["vertexUV"][tris[ti[on]]] * b[on][:, :, None]).sum(1)
        else:
            uv = (L["cornerUV"][ti[on]] * b[on][:, :, None]).sum(1)
        s = sample(L["img"], uv)
        a = s[:, 3:]
        col[on] = s[:, :3] * a + col[on] * (1 - a)
    if light:
        n = normals(V, tris)[ti]
        M = np.array(cam["M"])
        n = n * -np.sign(n @ M[2])[:, None]           # face the viewer whatever the winding
        key = -M[0] * 0.45 - M[1] * 0.55 - M[2] * 0.70  # key light from upper left, in front
        key /= np.linalg.norm(key)
        lam = np.clip(n @ key, 0, 1)
        fill = np.clip(n @ -M[2], 0, 1)
        col = col * (0.42 + 0.43 * lam[:, None] + 0.15 * fill[:, None])
    out = np.full((h * w, 3), 128.0)
    out[hit] = col
    return np.clip(np.rint(out), 0, 255).astype(np.uint8).reshape(h, w, 3)
