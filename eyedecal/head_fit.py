"""M4: two poses of one head share one drawing.

OBJ reading keeps the original data: vertex order, face order, face corner order, and any vt per corner.
Faces may reference v, v/vt, v//vn, v/vt/vn, with legal negative indices; triangles and quads are supported
(anything larger is reported). Calculations use a triangulated copy: a quad (0,1,2,3) becomes (0,1,2) + (0,2,3)
(diagonal between corners 0 and 2), and every triangle remembers its source face and corner numbers.

Pair check: the two OBJ files must have identical face/corner vertex sequences; the vertex positions must be related by
one orientation-preserving rigid motion  p_original = R @ p_upright + t,  det(R) = +1 (column vectors). Mirror, a unit
change, a different vertex order and a different head with the same topology are refused.

Camera: orthographic, screen x right, y down, z = depth away from the viewer. "right" is fixed by the user's landmark
for the viewer's-left eye (it must land on the left half), so a mirrored export cannot swap L and R silently.
Placement (per part): design-plane pixels <-> camera-plane millimetres, a similarity (default uniform scale).
The design is projected once, in its own camera; other views only look at the same per-vertex design coordinates."""
import hashlib
import json
import math
import os

import numpy as np

from .i18n import T


class HeadError(Exception):
    pass


# ================================================================ OBJ
def read_obj(path):
    """{"v": (N,3) float64, "vt": (M,2) or None, "fsize": (F,) int32, "fv": (C,) int32 zero-based vertex per corner,
        "fvt": (C,) int32 or None, "lines": raw line count info} — order exactly as in the file."""
    v, vt, sizes, fv, fvt = [], [], [], [], []
    has_vt = None
    with open(path, "rb") as f:
        for raw in f:
            if raw.startswith(b"v "):
                a = raw.split()
                v.append((float(a[1]), float(a[2]), float(a[3])))
            elif raw.startswith(b"vt "):
                a = raw.split()
                vt.append((float(a[1]), float(a[2])))
            elif raw.startswith(b"f "):
                corners = raw.split()[1:]
                if len(corners) not in (3, 4):
                    raise HeadError(T("面 %d 有 %d 个角：只支持三角面和四边面。") % (len(sizes) + 1, len(corners)))
                sizes.append(len(corners))
                for c in corners:
                    parts = c.split(b"/")
                    fv.append(int(parts[0]))
                    t = int(parts[1]) if len(parts) > 1 and parts[1] else None
                    if has_vt is None:
                        has_vt = t is not None
                    elif has_vt != (t is not None):
                        raise HeadError(T("有的面带 UV、有的面不带，先统一导出。"))
                    if t is not None:
                        fvt.append(t)
    V = np.array(v, np.float64).reshape(-1, 3)
    fv = np.array(fv, np.int64)
    nv = len(V)
    fv = np.where(fv < 0, nv + fv, fv - 1)                 # negative = relative to the vertices read so far (end)
    if len(fv) and (fv.min() < 0 or fv.max() >= nv):
        raise HeadError(T("面引用了不存在的顶点。"))
    out = {"v": V, "vt": np.array(vt, np.float64).reshape(-1, 2) if vt else None,
           "fsize": np.array(sizes, np.int32), "fv": fv.astype(np.int32), "fvt": None}
    if fvt:
        a = np.array(fvt, np.int64)
        a = np.where(a < 0, len(vt) + a, a - 1)
        if a.min() < 0 or a.max() >= len(vt):
            raise HeadError(T("面引用了不存在的 UV。"))
        out["fvt"] = a.astype(np.int32)
    if not np.isfinite(V).all():
        raise HeadError(T("顶点坐标里有非数字（NaN / 无穷大）。"))
    return out


def write_obj(mesh, path, mtl=None, header="# EyeDecal copy (original vertex / face / corner order)"):
    """Write an OBJ copy that keeps the vertex order, face order and corner order (and vt when present)."""
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(header + "\n")
        if mtl:
            f.write("mtllib %s\n" % mtl)
        f.write("".join("v %.9g %.9g %.9g\n" % tuple(p) for p in mesh["v"]))
        if mesh.get("vt") is not None:
            f.write("".join("vt %.9f %.9f\n" % tuple(p) for p in mesh["vt"]))
        if mtl:
            f.write("usemtl %s\n" % os.path.splitext(mtl)[0])
        starts = np.r_[0, np.cumsum(mesh["fsize"])[:-1]]
        fv, fvt = mesh["fv"] + 1, (mesh["fvt"] + 1 if mesh.get("fvt") is not None else None)
        lines = []
        for s, n in zip(starts, mesh["fsize"]):
            if fvt is None:
                lines.append("f " + " ".join(str(x) for x in fv[s:s + n]))
            else:
                lines.append("f " + " ".join("%d/%d" % (a, b) for a, b in zip(fv[s:s + n], fvt[s:s + n])))
        f.write("\n".join(lines) + "\n")


def fingerprints(mesh, path=None):
    fp = {"vertices": int(len(mesh["v"])), "faces": int(len(mesh["fsize"])),
          "quads": int((mesh["fsize"] == 4).sum()), "triangles": int((mesh["fsize"] == 3).sum()),
          "coords": hashlib.sha256(np.ascontiguousarray(mesh["v"]).tobytes()).hexdigest(),
          "topology": hashlib.sha256(mesh["fsize"].tobytes() + mesh["fv"].tobytes()).hexdigest(),
          "hasUV": mesh.get("fvt") is not None}
    if path:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        fp["file"] = h.hexdigest()
    return fp


def triangulate(mesh):
    """(tris (T,3) vertex ids, src_face (T,), src_corners (T,3) corner numbers within the face)."""
    sizes = mesh["fsize"]
    starts = np.r_[0, np.cumsum(sizes)[:-1]].astype(np.int64)
    fv = mesh["fv"]
    tri_f = np.flatnonzero(sizes == 3)
    quad_f = np.flatnonzero(sizes == 4)
    t3 = fv[starts[tri_f][:, None] + np.array([0, 1, 2])]
    qa = fv[starts[quad_f][:, None] + np.array([0, 1, 2])]
    qb = fv[starts[quad_f][:, None] + np.array([0, 2, 3])]
    tris = np.concatenate([t3, qa, qb])
    src = np.concatenate([tri_f, quad_f, quad_f])
    corners = np.concatenate([np.tile([0, 1, 2], (len(tri_f), 1)), np.tile([0, 1, 2], (len(quad_f), 1)),
                              np.tile([0, 2, 3], (len(quad_f), 1))])
    order = np.lexsort((np.r_[np.zeros(len(tri_f)), np.zeros(len(quad_f)), np.ones(len(quad_f))], src))
    return tris[order].astype(np.int32), src[order].astype(np.int32), corners[order].astype(np.int8)


def degenerate(V, tris, eps=1e-12):
    a, b, c = V[tris[:, 0]], V[tris[:, 1]], V[tris[:, 2]]
    return np.linalg.norm(np.cross(b - a, c - a), axis=1) <= eps


# ================================================================ pair check
def rigid_fit(A, B, allow_reflection=False):
    """Least squares B ≈ R A + t. Returns (R, t, residuals)."""
    ca, cb = A.mean(0), B.mean(0)
    H = (A - ca).T @ (B - cb)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1, 1, d if not allow_reflection else 1])
    if allow_reflection:
        R = Vt.T @ U.T
    else:
        R = Vt.T @ D @ U.T
    t = cb - R @ ca
    res = np.linalg.norm(A @ R.T + t - B, axis=1)
    return R, t, res


def check_pair(upright, original, tol=None):
    """Prove two OBJ meshes are the same head in two poses. Returns a report dict with "ok" and "problems"."""
    rep = {"ok": False, "problems": []}
    fa, fb = fingerprints(upright), fingerprints(original)
    rep["upright"], rep["original"] = fa, fb
    if fa["vertices"] != fb["vertices"] or fa["faces"] != fb["faces"]:
        rep["problems"].append(T("两个模型点数或面数不同（%d/%d 对 %d/%d），不是同一颗头的两个姿势。")
                               % (fa["vertices"], fa["faces"], fb["vertices"], fb["faces"]))
        return rep
    if fa["topology"] != fb["topology"]:
        rep["problems"].append(T("面的顶点顺序不一致（导出时重排过？）。不能共用映射。"))
        return rep
    A, B = upright["v"], original["v"]
    size = float(np.linalg.norm(A.max(0) - A.min(0)))
    ra = np.sqrt(((A - A.mean(0)) ** 2).sum(1).mean())
    rb = np.sqrt(((B - B.mean(0)) ** 2).sum(1).mean())
    rep["sizeRatio"] = float(rb / ra) if ra else float("nan")
    R, t, res = rigid_fit(A, B)
    Rm, tm, resm = rigid_fit(A, B, allow_reflection=True)
    rep.update(R=R.tolist(), t=t.tolist(), det=float(np.linalg.det(R)), maxResidual=float(res.max()),
               rmsResidual=float(np.sqrt((res ** 2).mean())), modelSize=size)
    tol = tol if tol is not None else max(5e-5, 2e-6 * size)
    rep["tolerance"] = tol
    tris, _, _ = triangulate(upright)
    rep["degenerateTriangles"] = int(degenerate(A, tris).sum())
    if abs(rep["sizeRatio"] - 1) > 0.05:
        rep["problems"].append(T("两个模型大小差 %.3f 倍（单位不同？）。") % rep["sizeRatio"])
    elif np.linalg.det(Rm) < 0 and resm.max() < tol < res.max():
        rep["problems"].append(T("原位模型是摆正模型的镜像（左右翻转），不能共用映射。"))
    elif res.max() > tol:
        rep["problems"].append(T("两个模型不是同一颗头的刚体移动：最大偏差 %.6g（允许 %.6g）。可能换了头或改过形。")
                               % (res.max(), tol))
    rep["ok"] = not rep["problems"]
    return rep


# ================================================================ camera / placement
def camera(pose, forward, up, center, mm_per_px, size_px, right=None):
    """Orthographic camera. Rows of M: screen right, screen down, depth (away from the viewer)."""
    f = np.asarray(forward, float)
    f /= np.linalg.norm(f)
    u = np.asarray(up, float)
    u = u - f * (u @ f)
    u /= np.linalg.norm(u)
    r = np.cross(f, u) if right is None else np.asarray(right, float)      # right = down x forward (no mirror)
    r = r - f * (r @ f) - u * (r @ u)
    r /= np.linalg.norm(r)
    return {"pose": pose, "M": [r.tolist(), (-u).tolist(), f.tolist()], "center": list(map(float, center)),
            "mmPerPx": float(mm_per_px), "size": [int(size_px[0]), int(size_px[1])]}


def rotated(cam, yaw_deg, pivot):
    """Same camera turned around the screen's up axis by yaw (side views); pivot in world coordinates."""
    M = np.array(cam["M"])
    up = -M[1]
    a = math.radians(yaw_deg)
    K = np.array([[0, -up[2], up[1]], [up[2], 0, -up[0]], [-up[1], up[0], 0]])
    Rot = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
    c2 = dict(cam)
    c2["M"] = (M @ Rot.T).tolist()
    c2["center"] = list(map(float, pivot))
    return c2


def framed(cam, P, margin=0.08, size_px=None):
    """Same camera orientation, centre and scale chosen so the points P fill the picture (with a margin)."""
    M = np.array(cam["M"])
    s = np.asarray(P, float) @ M.T
    lo, hi = s.min(0), s.max(0)
    w, h = size_px or cam["size"]
    mid = (lo + hi) / 2.0
    k = max((hi[0] - lo[0]) / (w * (1 - 2 * margin)), (hi[1] - lo[1]) / (h * (1 - 2 * margin)))
    c = dict(cam, size=[int(w), int(h)], mmPerPx=float(k))
    c["center"] = (M.T @ np.array([mid[0], mid[1], 0.0])).tolist()
    return c


def to_screen(cam, P):
    """World -> (x px, y px, depth mm)."""
    M = np.array(cam["M"])
    s = (np.asarray(P, float) - np.array(cam["center"])) @ M.T
    w, h = cam["size"]
    k = cam["mmPerPx"]
    return np.stack([s[:, 0] / k + w / 2.0, s[:, 1] / k + h / 2.0, s[:, 2]], 1)


def camera_plane(cam, P):
    """World -> camera-plane millimetres (x right, y down), the plane the design is projected from."""
    M = np.array(cam["M"])
    return (np.asarray(P, float) - np.array(cam["center"])) @ M[:2].T


def placement(center_mm, angle_deg, scale_mm_per_unit, origin_units):
    """Design units -> camera plane mm: p = C + Rot(angle) @ diag(sx, sy) @ (d - origin)."""
    sx, sy = (scale_mm_per_unit, scale_mm_per_unit) if np.isscalar(scale_mm_per_unit) else scale_mm_per_unit
    return {"center": list(map(float, center_mm)), "angle": float(angle_deg), "scale": [float(sx), float(sy)],
            "origin": list(map(float, origin_units))}


def design_coords(pl, plane_mm):
    """Camera plane mm -> design units (inverse of placement)."""
    a = math.radians(pl["angle"])
    Rinv = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
    q = (np.asarray(plane_mm) - pl["center"]) @ Rinv.T
    return q / np.array(pl["scale"]) + pl["origin"]


def design_to_plane(pl, d):
    a = math.radians(pl["angle"])
    Rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return ((np.asarray(d, float) - pl["origin"]) * pl["scale"]) @ Rot.T + pl["center"]


def check_sides(cam, P_eyeL, P_eyeR):
    """The viewer's-left eye must be left of the viewer's-right eye on screen."""
    s = to_screen(cam, np.array([P_eyeL, P_eyeR]))
    if not s[0, 0] < s[1, 0]:
        raise HeadError(T("“画面左眼”标在了画面右边（或左右标反了 / 模型是镜像）。请核对左右。"))
    return True


# ================================================================ face selection
def visible_faces(V, tris, cam, raster=None):
    """Faces facing the camera and not hidden (depth test on a z-buffer)."""
    from . import render3d
    if raster is None:      # judge visibility on the whole head, never on a cropped preview frame
        raster = render3d.rasterize(V, tris, framed(cam, V, 0.01, (2400, 2400)))
    seen = np.zeros(len(tris), bool)
    ids = raster["tri"]
    seen[ids[ids >= 0]] = True
    return seen


def select_patch(V, tris, cam, pl, box_units, seed_units, visible, pad_units=6.0):
    """Faces of one part: visible, all three corners projected near the part's design box, connected to the seed."""
    d = design_coords(pl, camera_plane(cam, V))
    lo = np.array(box_units[:2]) - pad_units
    hi = np.array(box_units[2:]) + pad_units
    p = d[tris]
    hit = ((p.max(1) > lo) & (p.min(1) < hi)).all(1) & visible
    sel = np.flatnonzero(hit)
    if not len(sel):
        raise HeadError(T("这个落点下没有可见的脸部表面。"))
    # connected component containing the seed (via shared vertices)
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    t = tris[sel]
    n = len(sel)
    rows = np.repeat(np.arange(n), 3)
    inc = sp.coo_matrix((np.ones(3 * n), (rows, t.ravel())), shape=(n, len(V))).tocsr()
    adj = inc @ inc.T
    ncomp, lab = connected_components(adj, directed=False)
    seed = np.asarray(seed_units, float)
    cen = p[sel].mean(1)
    near = int(np.argmin(np.linalg.norm(cen - seed, axis=1)))
    keep = sel[lab == lab[near]]
    return keep, d


# ================================================================ head record for the project
def load_head(path_upright, path_original):
    a = read_obj(path_upright)
    b = read_obj(path_original)
    rep = check_pair(a, b)
    rep["upright"]["file"] = fingerprints(a, path_upright)["file"]
    rep["original"]["file"] = fingerprints(b, path_original)["file"]
    return a, b, rep


def head_fingerprint(rep):
    return hashlib.sha256(json.dumps([rep["upright"]["coords"], rep["original"]["coords"], rep["upright"]["topology"]]).encode()).hexdigest()
