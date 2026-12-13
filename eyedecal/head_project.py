"""Project-level glue for M4-M6 (no widgets): head pair in the project, design layers + placements, previews,
generating the four printed pieces (unroll + bake, as jobs), re-applying them, round-trip report, binding a legacy
mapping, and the ZBrush delivery package.

prj.data["head"] = {
  "upright": {sha256, ext, fp}, "original": {sha256, ext, fp}, "pair": {...check_pair...}, "verified": bool,
  "fingerprint": str, "camera": {...}, "designs": {pid: design}, "invalid": [reasons]}
design = {"sha256", "ext", "pxPerUnit", "originPx": [x, y], "placement": {...}, "center": [u, v], "axisHalf": [u, v],
          "box": [u0, v0, u1, v1], "canvasMm": [W, H], "group": "L" | "R"}   (units = design units)
A printed part made from a design carries "chart" = {"sha256", "ext": ".npz", "head", "design", "inputHash"}."""
import copy
import hashlib
import json
import os

import numpy as np

from . import head_fit as HF
from . import set_project as SP
from .i18n import T

_mesh_cache = {}


class HeadProjectError(Exception):
    pass


# ================================================================ head
def attach_head(prj, upright_path, original_path):
    a, b, rep = HF.load_head(upright_path, original_path)
    sa, ea = prj.add_asset_file(upright_path)
    sb, eb = prj.add_asset_file(original_path)
    old = prj.data.get("head") or {}
    head = {"upright": {"sha256": sa, "ext": ea, "fp": rep["upright"], "name": os.path.basename(upright_path)},
            "original": {"sha256": sb, "ext": eb, "fp": rep["original"], "name": os.path.basename(original_path)},
            "pair": {k: rep[k] for k in rep if k not in ("upright", "original")}, "verified": bool(rep["ok"]),
            "fingerprint": HF.head_fingerprint(rep), "camera": old.get("camera"), "designs": old.get("designs", {}),
            "invalid": []}
    if old and old.get("fingerprint") and old["fingerprint"] != head["fingerprint"]:
        # another head: the drawing stays, every placement / mapping that was verified on the old head does not
        head["invalid"].append(T("换了头模：原来的落点和映射需要重新定位、验证。"))
        for d in head["designs"].values():
            d["verified"] = False
        for pid, p in prj.data["parts"].items():
            if p and p.get("chart"):
                p["chart"]["stale"] = True
    prj.data["head"] = head
    _mesh_cache[(sa, sb)] = (a, b)
    return rep


def meshes(prj):
    h = prj.data.get("head")
    if not h:
        raise HeadProjectError(T("还没有载入头模。"))
    key = (h["upright"]["sha256"], h["original"]["sha256"])
    if key not in _mesh_cache:
        a = HF.read_obj(prj.asset_path(h["upright"]["sha256"], h["upright"]["ext"]))
        b = HF.read_obj(prj.asset_path(h["original"]["sha256"], h["original"]["ext"]))
        _mesh_cache.clear()
        _mesh_cache[key] = (a, b)
    a, b = _mesh_cache[key]
    if "_tris" not in b:
        b["_tris"] = HF.triangulate(b)
    return a, b


def default_camera(prj, forward=(0, 0, -1), up=(0, 1, 0), pose="original"):
    a, b = meshes(prj)
    V = b["v"] if pose == "original" else a["v"]
    cam = HF.camera(pose, forward, up, (0, 0, 0), 0.01, (1520, 1040))
    # frame the half of the head that faces the camera
    s = (V - V.mean(0)) @ np.array(cam["M"])[2]
    front = V[s < np.percentile(s, 35)]
    return HF.framed(cam, front, 0.05)


# ================================================================ designs
def set_design(prj, pid, png_path, group, px_per_unit=1.0, origin_px=(0.0, 0.0), placement=None, center=None,
               axis_half=None, box=None, canvas_mm=None):
    from .review import load_rgba_np
    img = load_rgba_np(png_path)
    sha, ext = prj.add_asset_file(png_path)
    a = img[..., 3] >= 1
    if not a.any():
        raise HeadProjectError(T("设计图是空的。"))
    ys, xs = np.nonzero(a)
    to_u = lambda x, y: ((x - origin_px[0]) / px_per_unit, (y - origin_px[1]) / px_per_unit)
    u0, v0 = to_u(xs.min(), ys.min())
    u1, v1 = to_u(xs.max() + 1, ys.max() + 1)
    d = {"sha256": sha, "ext": ext, "pxPerUnit": float(px_per_unit), "originPx": list(map(float, origin_px)), "group": group,
         "box": list(box) if box else [u0, v0, u1, v1],
         "center": list(center) if center else [(u0 + u1) / 2, (v0 + v1) / 2],
         "axisHalf": list(axis_half) if axis_half else [max(1.0, (u1 - u0) * 0.2), 0.0],
         "canvasMm": list(canvas_mm) if canvas_mm else None, "placement": placement, "verified": False}
    prj.data.setdefault("head", {}).setdefault("designs", {})[pid] = d
    return d


def design_image(prj, pid):
    from .review import load_rgba_np
    d = prj.data["head"]["designs"][pid]
    return load_rgba_np(prj.asset_path(d["sha256"], d["ext"]))


def design_vertex_px(prj, pid, V, cam=None):
    """Per-vertex pixel coordinates in the design image of part pid (projection in the design's own camera)."""
    h = prj.data["head"]
    d = h["designs"][pid]
    pl = d.get("placement") or h["designs"].get(d.get("group"), {}).get("placement")
    if not pl:
        raise HeadProjectError(T("%s 还没有落点。") % SP.part_label(pid))
    cam = cam or h["camera"]
    u = HF.design_coords(pl, HF.camera_plane(cam, V))
    return u * d["pxPerUnit"] + d["originPx"], u, pl


def import_uvplan(prj, uvplan_path, cam=None):
    """Old 落点表 (uvplan.json: angle, L/R {cx, cy, sx, sy}) -> placements for the eye groups in the current camera."""
    plan = json.load(open(uvplan_path, encoding="utf-8-sig"))
    cam = cam or prj.data["head"]["camera"]
    out = {}
    for side in "LR":
        e = plan[side]
        c = HF.camera_plane(cam, np.array([[e["cx"], e["cy"], 0.0]]))[0]
        out[side] = HF.placement(c, plan["angle"], (e["sx"], e["sy"]), (380.0, 270.0))
    return out


# ================================================================ previews
def views(prj, size=(760, 520), which=("original", "upright", "left32", "right32"), mode="direct", focus_pids=None):
    """mode "direct": design layers projected; "reapply": printed pieces through their charts."""
    from . import render3d as R3
    a, b = meshes(prj)
    tris = b["_tris"][0]
    h = prj.data["head"]
    cam = h["camera"]
    vis = HF.visible_faces(b["v"], tris, cam)
    layers = layers_direct(prj, b, tris, vis) if mode == "direct" else layers_reapply(prj, tris)
    focus = focus_vertices(prj, b, tris, layers)
    out = {}
    R, t, _ = HF.rigid_fit(b["v"], a["v"])
    for name in which:
        V = b["v"] if name == "original" else a["v"]
        base = HF.camera(cam["pose"], np.array(cam["M"])[2], -np.array(cam["M"])[1], (0, 0, 0), 0.01, size)
        if name == "original":
            c = HF.framed(dict(cam, size=list(size)), V[focus], 0.08)
        else:
            c = HF.framed(base, V[focus], 0.08)                     # the upright head seen straight
            if name in ("left32", "right32"):
                c = HF.framed(HF.rotated(c, -32 if name == "left32" else 32, V[focus].mean(0)), V[focus], 0.08)
        out[name] = R3.shade(V, tris, c, R3.rasterize(V, tris, c), layers)
    return out


def focus_vertices(prj, b, tris, layers):
    on = np.zeros(len(tris), bool)
    for L in layers:
        on |= L["faces"]
    if not on.any():
        return np.arange(len(b["v"]))
    return np.unique(tris[on])


def layers_direct(prj, b, tris, vis):
    out = []
    designs = prj.data["head"].get("designs", {})
    for pid in ("BL", "BR", "L", "R"):
        if pid in designs:
            px, u, pl = design_vertex_px(prj, pid, b["v"])
            box = designs[pid]["box"]
            pad = 6.0
            pts = u[tris]
            near = ((pts.max(1) > np.array(box[:2]) - pad) & (pts.min(1) < np.array(box[2:]) + pad)).all(1)
            out.append({"img": design_image(prj, pid), "vertexUV": px, "faces": vis & near})
    return out


def layers_reapply(prj, tris):
    from . import unfold as UF
    from .review import load_rgba_np
    out = []
    lookup = {}
    for i, t in enumerate(tris):
        lookup.setdefault(tuple(sorted(int(x) for x in t)), i)
    for pid in ("BL", "BR", "L", "R"):
        p = prj.data["parts"].get(pid)
        if not p or not p.get("chart") or p["chart"].get("stale"):
            continue
        ch, meta = UF.load_chart(prj.asset_path(p["chart"]["sha256"], ".npz"))
        img = load_rgba_np(prj.part_file(pid))
        idx, uvpx = UF.on_mesh(ch, tris, (img.shape[1], img.shape[0]), lookup)
        full = np.zeros((len(tris), 3, 2))
        faces = np.zeros(len(tris), bool)
        full[idx] = uvpx
        faces[idx] = True
        out.append({"img": img, "cornerUV": full, "faces": faces, "pid": pid})
    return out


# ================================================================ generation (unroll + bake) and binding
def input_hash(prj, pid):
    h = prj.data["head"]
    d = h["designs"][pid]
    pl = d.get("placement") or h["designs"].get(d.get("group"), {}).get("placement")
    key = {"head": h["fingerprint"], "camera": h["camera"], "design": d["sha256"], "placement": pl,
           "geom": [d["center"], d["axisHalf"], d["box"], d["canvasMm"], d["pxPerUnit"], d["originPx"]]}
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()


def job_payload(prj, pid):
    h = prj.data["head"]
    d = h["designs"][pid]
    pl = d.get("placement") or h["designs"].get(d.get("group"), {}).get("placement")
    if not h.get("verified"):
        raise HeadProjectError(T("两个姿势的头模没有通过一致性检查，不能生成映射。"))
    if not pl:
        raise HeadProjectError(T("%s 还没有落点。") % SP.part_label(pid))
    canvas = d["canvasMm"] or (prj.data["parts"].get(pid) or {}).get("mm") or ([9.0, 3.0] if pid.startswith("B") else [8.0, 6.4])
    return {"mesh": prj.asset_path(h["original"]["sha256"], h["original"]["ext"]),
            "designImage": prj.asset_path(d["sha256"], d["ext"]),
            "designToPx": [d["pxPerUnit"], d["originPx"][0], d["originPx"][1]], "camera": h["camera"], "placement": pl,
            "box": d["box"], "center": d["center"], "axisHalf": d["axisHalf"], "canvasMm": list(canvas), "ppm": 200.0}


def accept_generated(prj, pid, job_dir, res):
    """Put the generated piece into the part slot with its chart (one manifest change; the caller makes it undoable)."""
    png = os.path.join(job_dir, "piece.png")
    sha_c, _ = prj.add_asset_file(os.path.join(job_dir, "chart.npz"))
    prj.set_png_part(pid, png, "flat")
    prj.data["parts"][pid]["chart"] = {"sha256": sha_c, "ext": ".npz", "head": prj.data["head"]["fingerprint"],
                                       "design": prj.data["head"]["designs"][pid]["sha256"], "inputHash": res["inputHash"],
                                       "metrics": res.get("metrics", {}), "algorithm": "unfold-arap/1"}
    prj.data["parts"][pid]["name"] = "%s_generated.png" % pid
    prj.data["head"]["designs"][pid]["verified"] = True


def bind_legacy(prj, patch_npz, flat_npz):
    """Bind 第八版-style mappings to the current flat parts (only for maps that belong to this head and these PNGs)."""
    from . import unfold as UF
    a, b = meshes(prj)
    done = {}
    for pid in SP.PART_IDS:
        p = prj.data["parts"].get(pid)
        if not p:
            continue
        ch = UF.import_legacy(patch_npz, flat_npz, b, p["mm"], pid)
        if flat_npz and ch.get("legacyMaxDiff", 0) > 1e-9:
            raise HeadProjectError(T("%s：旧映射和面角 UV 对不上（差 %.2e）。") % (pid, ch["legacyMaxDiff"]))
        sha = prj.add_asset_bytes(UF.chart_bytes(ch, {"algorithm": "legacy-import", "part": pid}), ".npz")
        p["chart"] = {"sha256": sha, "ext": ".npz", "head": prj.data["head"]["fingerprint"], "design": None,
                      "inputHash": None, "algorithm": "legacy-import", "png": p["sha256"]}
        done[pid] = len(ch["vertexIds"])
    return done


# ================================================================ round trip
def roundtrip(prj, size=(1520, 1040)):
    """Direct texture vs re-applied pieces in the same camera; per part: region = the part's own faces on screen."""
    from . import render3d as R3, unfold as UF
    a, b = meshes(prj)
    tris = b["_tris"][0]
    cam = dict(prj.data["head"]["camera"])
    vis = HF.visible_faces(b["v"], tris, cam)
    Ld = layers_direct(prj, b, tris, vis)
    Lr = layers_reapply(prj, tris)
    focus = focus_vertices(prj, b, tris, Ld + Lr)
    c = HF.framed(dict(cam, size=list(size)), b["v"][focus], 0.06)
    rast = R3.rasterize(b["v"], tris, c)
    A = R3.shade(b["v"], tris, c, rast, Ld)
    B = R3.shade(b["v"], tris, c, rast, Lr)
    rep = {}
    for L in Lr:
        m = (rast["tri"] >= 0) & L["faces"][np.maximum(rast["tri"], 0)]
        ys, xs = np.nonzero(m)
        if not len(xs):
            continue
        rect = (max(4, xs.min()), min(size[0] - 4, xs.max() + 1), max(4, ys.min()), min(size[1] - 4, ys.max() + 1))
        r = UF.offset_check(np.dstack([A, A[..., :1]]), np.dstack([B, B[..., :1]]), rect)
        r["rect"] = list(map(int, rect))
        r["pass"] = r["bestOffset"] == [0, 0] and r["zero"] <= 1.0
        rep[L["pid"]] = r
    diff = np.clip(np.abs(A.astype(int) - B.astype(int)) * 8, 0, 255).astype(np.uint8)
    return {"direct": A, "reapply": B, "diff": diff, "parts": rep}


# ================================================================ ZBrush delivery
def zb_export(prj, out_dir, set_export=None):
    from . import zb_delivery as ZB
    a, b = meshes(prj)
    if b.get("fvt") is None:
        raise HeadProjectError(T("原位头模没有 UV：先在 ZBrush / UV Master 给同版头做好 UV 再导出 OBJ。"))
    tris = b["_tris"][0]
    vis = HF.visible_faces(b["v"], tris, prj.data["head"]["camera"])
    face, _ = ZB.face_texture(b, layers_direct(prj, b, tris, vis), 4096)
    prints = {pid: prj.part_file(pid) for pid in SP.PART_IDS if prj.data["parts"].get(pid)}
    tmpdir = os.path.join(prj.stage, "named_prints")
    os.makedirs(tmpdir, exist_ok=True)
    named = {}
    for pid, f in prints.items():
        dst = os.path.join(tmpdir, [n for n, k in SP.FILE_NAMES.items() if k == pid][0])
        import shutil
        shutil.copyfile(f, dst)
        named[pid] = dst
    rt = roundtrip(prj) if any((p or {}).get("chart") for p in prj.data["parts"].values()) else None
    previews = views(prj, (760, 520))
    compare = {}
    if rt:
        compare = {"直接贴图": rt["direct"], "四片回贴": rt["reapply"], "差异x8": rt["diff"], "回贴检查": rt["parts"]}
    info = {"project": prj.data["id"], "revision": prj.data.get("revision"), "head": prj.data["head"]["fingerprint"],
            "parts": {pid: (p or {}).get("sha256") for pid, p in prj.data["parts"].items()},
            "charts": {pid: ((p or {}).get("chart") or {}).get("sha256") for pid, p in prj.data["parts"].items()}}
    return ZB.export_bundle(out_dir, {"Upright": a, "Original": b}, face, named, previews, compare, set_export, info)
