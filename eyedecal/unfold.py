"""M5: per-part local unrolling (near-isometric ARAP), baking the flat PNG, charts per face corner, the legacy
mapping importer, and the round-trip image check.

Chart (one per part, one connected patch without inner cuts in this version):
  sourceFaceId (T,)  sourceCornerIds (T,3)  vertexIds (T,3)   triangles reference the original OBJ face corners
  designXY (T,3,2)   design units at each corner          flatXYmm (T,3,2)  unrolled mm, centre origin, x right, y down
  cornerUV (T,3,2)   u = 0.5 + x / W,  v = 0.5 - y / H    canvasMm [W, H]
  quads keep the fixed split diagonal (corners 0-2); a vertex may carry different UVs in different charts.
All inputs (head, transform, region, base size) are passed explicitly; nothing is read from older folders."""
import hashlib
import json

import numpy as np

from .i18n import T

ALGO = "unfold-arap/1"


class UnfoldError(Exception):
    pass


# ================================================================ geometry helpers
def _cross2(u, v):
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def area_and_gradient(xyz, tri):
    import scipy.sparse as sp
    a0 = xyz[tri[:, 0]]
    ab, ac = xyz[tri[:, 1]] - a0, xyz[tri[:, 2]] - a0
    area2 = np.linalg.norm(np.cross(ab, ac), axis=1)
    length = np.linalg.norm(ab, axis=1)
    proj = (ab * ac).sum(1) / length
    inv = np.zeros((len(tri), 2, 2))
    inv[:, 0, 0] = 1 / length
    inv[:, 1, 0] = -proj / area2
    inv[:, 1, 1] = length / area2
    grad = inv @ np.array([[-1., 1., 0.], [-1., 0., 1.]])
    cols = np.broadcast_to(tri[:, None, :], grad.shape).ravel()
    rows = np.arange(grad.size) // 3
    G = sp.coo_matrix((grad.ravel(), (rows, cols)), shape=(len(tri) * 2, len(xyz))).tocsr()
    return area2 * .5, G


def arap(xyz, tri, init, anchor, max_iter=4800, tol=1e-9):
    """Local/global ARAP from an initial 2D layout. Returns (xy, iterations, last_delta, singular values)."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu
    area, G = area_and_gradient(xyz, tri)
    H = G.T @ sp.diags(np.repeat(area, 2))
    free = np.arange(len(xyz)) != anchor
    solver = splu((H @ G)[free][:, free].tocsc())
    Hf = H[free, :]
    xy = init - init[anchor]
    delta = np.inf
    n = 0
    for n in range(1, max_iter + 1):
        J = (G @ xy).reshape(-1, 2, 2)
        ca, sa = J[:, 0, 0] + J[:, 1, 1], J[:, 0, 1] - J[:, 1, 0]
        d = np.hypot(ca, sa)
        ca, sa = ca / d, sa / d
        rot = np.stack((ca, sa, -sa, ca), 1).reshape(-1, 2)
        new = solver.solve(Hf @ rot)
        delta = np.linalg.norm(new - xy[free], axis=1).max()
        xy[free] = new
        if delta < tol:
            break
    sv = np.linalg.svd((G @ xy).reshape(-1, 2, 2), compute_uv=False)
    return xy, n, float(delta), sv


def barycentric_lookup(pts, tri, p):
    """Point p inside the 2D mesh (pts, tri) -> (triangle index, weights) or raise."""
    a0 = pts[tri[:, 0]]
    ab, ac = pts[tri[:, 1]] - a0, pts[tri[:, 2]] - a0
    ap = np.asarray(p, float) - a0
    det = _cross2(ab, ac)
    u, v = _cross2(ap, ac) / det, _cross2(ab, ap) / det
    W = np.stack([1 - u - v, u, v], 1)
    i = int(np.argmax(W.min(1)))
    if W[i].min() < -1e-5:
        raise UnfoldError(T("取样点不在面片上：%s") % (list(p),))
    return i, W[i]


def boundary(tri, nv):
    edges = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    key = np.sort(edges, 1)
    uniq, idx, cnt = np.unique(key, axis=0, return_index=True, return_counts=True)
    if cnt.max() > 2:
        raise UnfoldError(T("面片有非流形边（一条边连着 3 个以上的面）。"))
    border = edges[idx[cnt == 1]]
    euler = nv - len(uniq) + len(tri)
    return uniq, border, euler


# ================================================================ solve one part
def solve_chart(V_geom, tris, src_face, src_corners, sel, design, center, axis_half, canvas_mm, scale_mm_per_unit,
                art_box=None):
    """Unroll the selected triangles of one part.
    V_geom: (N,3) positions (either pose: rigid motion does not change lengths); design: (N,2) design units per vertex;
    center: design point that becomes the canvas centre; axis_half: design offset whose direction is "horizontal";
    canvas_mm: [W, H]; scale: mm per design unit for the starting layout; art_box: [x0,y0,x1,y1] design units that must
    lie strictly inside the patch."""
    t_all = tris[sel]
    ids, local = np.unique(t_all.ravel(), return_inverse=True)
    tri = local.reshape(-1, 3)
    uv = design[ids]
    xyz = V_geom[ids]
    a0 = uv[tri[:, 0]]
    s0 = _cross2(uv[tri[:, 1]] - a0, uv[tri[:, 2]] - a0)
    if (s0 < 0).sum() > len(s0) // 2:                      # make the design winding positive (y down)
        tri = tri[:, [0, 2, 1]]
        flip_corners = True
    else:
        flip_corners = False
    a0 = uv[tri[:, 0]]
    s0 = _cross2(uv[tri[:, 1]] - a0, uv[tri[:, 2]] - a0)
    if (s0 <= 0).any():
        raise UnfoldError(T("设计平面里有 %d 个三角形翻面（投影方向和表面不一致，或选区含背面）。") % int((s0 <= 0).sum()))
    uniq, border, euler = boundary(tri, len(ids))
    if euler != 1:
        raise UnfoldError(T("面片不是一整块（有洞或分成几块，欧拉数 %d）。首版只支持一个连续面片。") % euler)
    scale = np.broadcast_to(np.asarray(scale_mm_per_unit, float), (2,))
    anchor = int(np.argmin(np.linalg.norm(uv - center, axis=1)))
    xy, n, delta, sv = arap(xyz, tri, (uv - uv[anchor]) * scale, anchor)
    if delta > 1e-7:
        raise UnfoldError(T("展开没有收敛（%d 次迭代后仍差 %.2e mm）。") % (n, delta))
    ci, cw = barycentric_lookup(uv, tri, center)
    origin = cw @ xy[tri[ci]]
    ri, rw = barycentric_lookup(uv, tri, np.asarray(center) + axis_half)
    li, lw = barycentric_lookup(uv, tri, np.asarray(center) - axis_half)
    ax = rw @ xy[tri[ri]] - lw @ xy[tri[li]]
    co, si = ax / np.linalg.norm(ax)
    xy = (xy - origin) @ np.array([[co, -si], [si, co]])
    f0 = xy[tri[:, 0]]
    flips = int((_cross2(xy[tri[:, 1]] - f0, xy[tri[:, 2]] - f0) <= 0).sum())
    if flips:
        raise UnfoldError(T("展开后有 %d 个三角形翻面。") % flips)
    if art_box is not None:
        u0, u1 = uv[border[:, 0]], uv[border[:, 1]]
        lo, hi = np.array(art_box[:2]), np.array(art_box[2:])
        outside = ((np.maximum(u0, u1) <= lo) | (np.minimum(u0, u1) >= hi)).any(1)
        if not outside.all():
            raise UnfoldError(T("面片边界切进了图案（图案超出了选区），需要扩大选区。"))
    du = np.linalg.norm(xy[uniq[:, 1]] - xy[uniq[:, 0]], axis=1)
    dl = np.linalg.norm(xyz[uniq[:, 1]] - xyz[uniq[:, 0]], axis=1)
    err = np.abs(du / dl - 1) * 100
    W, H = canvas_mm
    if (np.abs(xy[:, 0]) >= W / 2).any() or (np.abs(xy[:, 1]) >= H / 2).any():
        raise UnfoldError(T("展开后的面片超出画布 %.2f × %.2f mm，请加大画布。") % (W, H))
    # per corner records (original face corners)
    sel_corners = src_corners[sel]
    if flip_corners:
        sel_corners = sel_corners[:, [0, 2, 1]]
    chart = {"sourceFaceId": src_face[sel].astype(np.int32), "sourceCornerIds": sel_corners.astype(np.int8),
             "vertexIds": ids[tri].astype(np.int32), "designXY": uv[tri], "flatXYmm": xy[tri],
             "canvasMm": np.array([W, H], float)}
    chart["cornerUV"] = corner_uv(chart["flatXYmm"], W, H)
    stats = {"algorithm": ALGO, "vertices": int(len(ids)), "triangles": int(len(tri)), "iterations": int(n),
             "lastDeltaMm": delta, "flipped": 0, "edgeP95Pct": float(np.percentile(err, 95)),
             "edgeMaxPct": float(err.max()), "edgeMeanPct": float(err.mean()), "stretch": [float(sv.min()), float(sv.max())],
             "extentMm": [xy.min(0).tolist(), xy.max(0).tolist()]}
    return chart, stats


def corner_uv(flat, W, H):
    return np.stack([0.5 + flat[..., 0] / W, 0.5 - flat[..., 1] / H], -1)


# ================================================================ bake the printed PNG
def bake(chart, design_img, design_to_px, ppm=200.0, alpha_cut=0.5):
    """Inverse sampling: every canvas pixel centre -> flat triangle -> design point -> premultiplied bilinear sample.
    design_to_px: (scale, offset) so that pixel = design * scale + offset (pixel centres at i + 0.5).
    Returns (rgba uint8, coverage bool, report)."""
    from .render3d import sample
    W, H = chart["canvasMm"]
    w, h = int(round(W * ppm)), int(round(H * ppm))
    p = chart["flatXYmm"] * ppm + [w / 2.0, h / 2.0]          # pixel coordinates, centres at i + 0.5
    d = chart["designXY"]
    out = np.zeros((h * w, 4))
    hit = np.zeros(h * w, bool)
    x0 = np.floor(p[:, :, 0].min(1) - .5).astype(int) + 1
    x1 = np.floor(p[:, :, 0].max(1) - .5).astype(int)
    y0 = np.floor(p[:, :, 1].min(1) - .5).astype(int) + 1
    y1 = np.floor(p[:, :, 1].max(1) - .5).astype(int)
    bw, bh = np.maximum(x1 - x0 + 1, 0), np.maximum(y1 - y0 + 1, 0)
    n = bw * bh
    rep = np.repeat(np.arange(len(p)), n)
    offs = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    px = x0[rep] + offs % np.maximum(bw[rep], 1)
    py = y0[rep] + offs // np.maximum(bw[rep], 1)
    q = p[rep]
    e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    det = _cross2(e1, e2)
    r = np.stack([px + .5, py + .5], 1) - q[:, 0]
    u = _cross2(r, e2) / det
    v = _cross2(e1, r) / det
    inside = (u >= -1e-10) & (v >= -1e-10) & (1 - u - v >= -1e-10) & (px >= 0) & (py >= 0) & (px < w) & (py < h)
    pix = (py * w + px)[inside]
    o = np.argsort(pix, kind="stable")
    pix_s = pix[o]
    first = np.r_[True, pix_s[1:] != pix_s[:-1]]
    dup = int((~first).sum())
    src = np.flatnonzero(inside)[o][first]
    pix = pix_s[first]
    t = rep[src]
    wts = np.stack([1 - u[src] - v[src], u[src], v[src]], 1)
    dd = (d[t] * wts[:, :, None]).sum(1)
    sc, off = design_to_px
    s = sample(design_img, dd * sc + off)
    keep = s[:, 3] * 255 >= alpha_cut
    out[pix[keep], :3] = s[keep, :3]
    out[pix[keep], 3] = s[keep, 3] * 255
    hit[pix] = True
    rgba = np.clip(np.rint(out), 0, 255).astype(np.uint8).reshape(h, w, 4)
    rep_ = {"px": [w, h], "ppm": ppm, "edgeSharedPixels": dup}
    return rgba, hit.reshape(h, w), rep_


def coverage_check(chart, design_img, design_to_px, baked, alpha_min=1):
    """Every opaque connected piece of the design inside the chart's design box must appear in the baked PNG
    (catches cut edges and lost dots). Returns list of problems."""
    from scipy import ndimage
    sc, off = design_to_px
    a = design_img[..., 3] >= 128
    lab, n = ndimage.label(a, structure=np.ones((3, 3), bool))
    probs = []
    if not n:
        return probs
    # design pixels covered by the chart: rasterise design triangles coarsely via their bounding boxes is not exact;
    # instead map each component's centre through the chart (design -> flat) and look at the baked alpha there.
    d = chart["designXY"].reshape(-1, 3, 2)
    flat = chart["flatXYmm"]
    W, H = chart["canvasMm"]
    bh, bw = baked.shape[:2]
    ppm = bw / W
    inner = ndimage.distance_transform_edt(np.pad(a, 1))[1:-1, 1:-1]
    coms = ndimage.maximum_position(inner, lab, range(1, n + 1))     # most interior pixel (never inside a hole)
    sizes = ndimage.sum(a, lab, range(1, n + 1))
    dpts = (np.array(coms, float)[:, ::-1] + .5 - off) / sc         # (x, y) design units
    for k, (dp, sz) in enumerate(zip(dpts, sizes)):
        a0 = d[:, 0]
        ab, ac = d[:, 1] - a0, d[:, 2] - a0
        ap = dp - a0
        det = _cross2(ab, ac)
        u, v = _cross2(ap, ac) / det, _cross2(ab, ap) / det
        W3 = np.stack([1 - u - v, u, v], 1)
        i = int(np.argmax(W3.min(1)))
        if W3[i].min() < -1e-6:
            probs.append({"component": k + 1, "designUnits": dp.tolist(), "pixels": int(sz), "problem": "outside-chart"})
            continue
        fp = W3[i] @ flat[i]
        x, y = int(fp[0] * ppm + bw / 2), int(fp[1] * ppm + bh / 2)
        win = baked[max(0, y - 2):y + 3, max(0, x - 2):x + 3, 3]
        if not (win >= alpha_min).any():
            probs.append({"component": k + 1, "designUnits": dp.tolist(), "pixels": int(sz), "problem": "missing"})
    return probs


def png_bytes(rgba, ppm):
    """PNG with pHYs (pixels per metre) so the canvas size in mm travels with the file."""
    import struct
    import zlib
    h, w = rgba.shape[:2]
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xffffffff)
    dpm = int(round(ppm * 1000))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"pHYs", struct.pack(">IIB", dpm, dpm, 1)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# ================================================================ legacy mapping importer (test / migration only)
def import_legacy(patch_npz, flat_npz, mesh, canvas, key):
    """第八版 patch8.npz (+ flat_reattach.npz) -> chart for one key. The triangles Lids[Ltri] are matched back to the
    original faces using the fixed split rule; any ambiguity aborts. Only for maps that are known to belong to
    this head and these PNGs."""
    from .head_fit import triangulate
    P = np.load(patch_npz, allow_pickle=False)
    ids, tri, uv, xy = P[key + "ids"], P[key + "tri"], P[key + "uv"], P[key + "xy"]
    tris, src_face, src_corners = triangulate(mesh)
    table = {}
    for i, t in enumerate(tris):
        k = tuple(sorted(t))
        table.setdefault(k, []).append(i)
    want = ids[tri]
    hit = []
    for t in want:
        cands = table.get(tuple(sorted(t)), [])
        if len(cands) != 1:
            raise UnfoldError(T("%s：旧映射的三角形 %s 在原网格里有 %d 种解释，停止匹配。") % (key, list(map(int, t)), len(cands)))
        hit.append(cands[0])
    hit = np.array(hit)
    # corner order of the legacy triangle (it may be wound the other way)
    corners = np.zeros((len(hit), 3), np.int8)
    for j, (ti, t) in enumerate(zip(hit, want)):
        pos = {int(v): c for v, c in zip(tris[ti], src_corners[ti])}
        corners[j] = [pos[int(v)] for v in t]
    W, H = canvas
    chart = {"sourceFaceId": src_face[hit].astype(np.int32), "sourceCornerIds": corners, "vertexIds": want.astype(np.int32),
             "designXY": uv[tri], "flatXYmm": xy[tri], "canvasMm": np.array([W, H], float)}
    chart["cornerUV"] = corner_uv(chart["flatXYmm"], W, H)
    if flat_npz:
        F = np.load(flat_npz, allow_pickle=False)
        loc = F[key][want]
        chart["legacyMaxDiff"] = float(np.abs(loc - chart["cornerUV"]).max())
    return chart


# ================================================================ store / load charts (npz, no pickle)
CHART_KEYS = ("sourceFaceId", "sourceCornerIds", "vertexIds", "designXY", "flatXYmm", "cornerUV", "canvasMm")


def chart_bytes(chart, meta):
    import io
    buf = io.BytesIO()
    arrays = {k: np.asarray(chart[k]) for k in CHART_KEYS}
    arrays["meta"] = np.frombuffer(json.dumps(meta, sort_keys=True).encode(), np.uint8)
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def load_chart(path):
    Z = np.load(path, allow_pickle=False)
    ch = {k: Z[k] for k in CHART_KEYS}
    meta = json.loads(bytes(Z["meta"]).decode())
    return ch, meta


def on_mesh(chart, tris, img_px, lookup=None):
    """Per-triangle UVs of the triangulated mesh for re-applying a printed piece:
    (tri indices, (k,3,2) pixel coordinates ordered like tris[idx]). Chart triangles may be wound differently."""
    if lookup is None:
        lookup = {}
        for i, t in enumerate(tris):
            lookup.setdefault(tuple(sorted(int(x) for x in t)), i)
    uvpx = corner_uv_px(chart, img_px)
    idx = np.empty(len(chart["vertexIds"]), np.int64)
    out = np.empty_like(uvpx)
    for j, t in enumerate(chart["vertexIds"]):
        i = lookup.get(tuple(sorted(int(x) for x in t)))
        if i is None:
            raise UnfoldError(T("映射里的三角形在这颗头上找不到（换头了？）。"))
        idx[j] = i
        pos = {int(v): c for c, v in enumerate(t)}
        out[j] = uvpx[j][[pos[int(v)] for v in tris[i]]]
    return idx, out


def corner_uv_px(chart, img_px):
    """cornerUV -> pixel coordinates in the printed PNG (x right, y down; pixel centres at i + 0.5)."""
    w, h = img_px
    cu = chart["cornerUV"]
    return np.stack([cu[..., 0] * w, (1 - cu[..., 1]) * h], -1)


# ================================================================ round-trip image check (section 7.3)
def offset_check(A, B, rect, search=4):
    """Mean |A - B| over RGB in rect [x0, x1) x [y0, y1) for every integer offset in [-search, search]^2.
    Returns {"zero", "best", "bestOffset", "second", "decidable"}; B is sampled at (x + dx, y + dy)."""
    x0, x1, y0, y1 = rect
    a = A[y0:y1, x0:x1, :3].astype(np.int32)
    res = {}
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            b = B[y0 + dy:y1 + dy, x0 + dx:x1 + dx, :3].astype(np.int32)
            res[(dx, dy)] = float(np.abs(a - b).mean())
    order = sorted(res.items(), key=lambda kv: kv[1])
    (bo, bv), (so, sv) = order[0], order[1]
    flat = float(a.std()) < 1.0
    return {"zero": res[(0, 0)], "best": bv, "bestOffset": list(bo), "second": sv, "secondOffset": list(so),
            "decidable": (not flat) and sv - bv > 1e-6}
