"""Eye/brow set project (format eyedecal-set/1): four separate parts L / R / BL / BR saved as one project.

Layout on disk (one folder per project):
  <name>.eyeset          UTF-8 JSON manifest (this module)
  assets/<sha256>.<ext>  immutable inputs (printed PNGs, editable part SVGs, notes, OBJ, mappings), named by content hash
  cache/                 anything that can be regenerated
  exports/<rev>-<task>/  complete deliveries

Part ids never change with language, camera or mirroring: L / R = the eye on the viewer's left / right (facing the
figure), BL / BR = the brow on the viewer's left / right.

A part is
  {"role": "flat" | "design",          flat = already unrolled for the face (print as is), design = drawing plane
   "type": "png" | "eye-svg",
   "sha256", "ext", "name" (original file name, information only),
   "px": [w, h] (png), "mm": [w, h] canvas size, "mmSource": "pHYs" | "manual" | "doc",
   "visible": [x0, y0, x1, y1] px box of alpha > 0 (png), "locked": bool, "chart": null | {...} (M5)}
Nothing here touches Qt widgets; QImage is used only to read pixels."""
import copy
import hashlib
import json
import os
import shutil
import struct
import tempfile
import time
import uuid
import zlib

FORMAT = "eyedecal-set/1"
EXT = ".eyeset"
PART_IDS = ("L", "R", "BL", "BR")
FILE_NAMES = {"画面左_眼贴.png": "L", "画面右_眼贴.png": "R", "画面左_眉毛.png": "BL", "画面右_眉毛.png": "BR"}
EYE_ALIASES = {  # loose name hints for "import a folder" (viewer's side); exact names above win
    "L": ("画面左_眼", "画面左眼", "左眼", "eye_l", "eyel", "l_eye"),
    "R": ("画面右_眼", "画面右眼", "右眼", "eye_r", "eyer", "r_eye"),
    "BL": ("画面左_眉", "画面左眉", "左眉", "brow_l", "browl", "l_brow"),
    "BR": ("画面右_眉", "画面右眉", "右眉", "brow_r", "browr", "r_brow"),
}
DEFAULT_PRINT = {"scalePct": [95, 100, 105], "setsPerScale": 3, "rulerMm": 20, "chokeMm": 0.03, "alphaMin": 128,
                 "skipTranslucent": True, "marginMm": 10.0, "gapMm": 3.0, "setGapMm": 5.0, "rowGapMm": 1.5}


class SetError(Exception):
    pass


def part_label(pid):
    from .i18n import T
    return {"L": T("画面左眼"), "R": T("画面右眼"), "BL": T("画面左眉"), "BR": T("画面右眉")}[pid]


# ================================================================ files and hashes
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def png_info(path):
    """Read a PNG header without decoding pixels: size, colour type, alpha, pHYs (pixels per metre) and its unit."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SetError("not a PNG")
    pos, info = 8, {"dpm": None, "alpha": False}
    while pos + 8 <= len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if len(body) < n:
            raise SetError("PNG truncated")
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            info.update(w=w, h=h, depth=depth, ctype=ctype, alpha=ctype in (4, 6))
        elif typ == b"tRNS":
            info["alpha"] = True
        elif typ == b"pHYs":
            px, py, unit = struct.unpack(">IIB", body[:9])
            info["dpm"] = (px, py) if unit == 1 else None
            info["phys_unit"] = unit
        elif typ == b"IEND":
            break
        pos += 12 + n
    if "w" not in info:
        raise SetError("PNG without IHDR")
    return info


def load_rgba(path):
    """PNG -> (bytes RGBA8888 row-major, w, h) via Qt (no premultiplication, original pixels)."""
    from PySide6.QtGui import QImage
    img = QImage(path)
    if img.isNull():
        raise SetError("cannot decode image")
    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    bpl = img.bytesPerLine()
    raw = bytes(img.constBits())[: bpl * h]           # copy while img is alive
    if bpl != w * 4:
        raw = b"".join(raw[y * bpl:y * bpl + w * 4] for y in range(h))
    return raw, w, h


def alpha_box(raw, w, h, threshold=1):
    """Bounding box [x0, y0, x1, y1) of pixels with alpha >= threshold, or None when empty."""
    a = raw[3::4]
    lut = bytes(0 if i < threshold else 1 for i in range(256))
    m = a.translate(lut)
    rows = [y for y in range(h) if m.find(1, y * w, (y + 1) * w) >= 0]
    if not rows:
        return None
    x0, x1 = w, 0
    for y in rows:
        r = m[y * w:(y + 1) * w]
        x0 = min(x0, r.find(1))
        x1 = max(x1, r.rfind(1) + 1)
    return [x0, rows[0], x1, rows[-1] + 1]


def guess_part(filename):
    base = os.path.basename(filename)
    if base in FILE_NAMES:
        return FILE_NAMES[base]
    low = base.lower().replace(" ", "")
    hits = [pid for pid, keys in EYE_ALIASES.items() if any(k in low for k in keys)]
    return hits[0] if len(hits) == 1 else None


# ================================================================ inspect one candidate PNG
def inspect_png(path, manual_mm=None):
    """Return (part_dict_without_role, problems[(level, text)]). Raises SetError for files that cannot be used."""
    from .i18n import T
    probs = []
    try:
        info = png_info(path)
    except (OSError, SetError) as e:
        raise SetError(T("读不了这张 PNG：%s（%s）") % (os.path.basename(path), e))
    try:
        raw, w, h = load_rgba(path)
    except SetError:
        raise SetError(T("这张图打不开（文件损坏？）：%s") % os.path.basename(path))
    box = alpha_box(raw, w, h)
    if box is None:
        raise SetError(T("这张图完全透明，没有图案：%s") % os.path.basename(path))
    if not info["alpha"]:
        probs.append(("warn", T("%s 没有透明通道：整张画布都会印出来（不会自动抠白，眼白和高光也是图案）。") % os.path.basename(path)))
    if manual_mm:
        mm = [float(manual_mm[0]), float(manual_mm[1])]
        src = "manual"
    elif info["dpm"]:
        dx, dy = info["dpm"]
        if dx <= 0 or dy <= 0:
            raise SetError(T("%s 的像素密度记录无效，请手填尺寸。") % os.path.basename(path))
        if abs(dx - dy) > max(1, 0.001 * dx):
            probs.append(("warn", T("%s 横竖像素密度不同（%d / %d 像素每米），请核对尺寸。") % (os.path.basename(path), dx, dy)))
        mm = [w * 1000.0 / dx, h * 1000.0 / dy]
        src = "pHYs"
    else:
        mm, src = None, None
        probs.append(("need_mm", T("%s 没有记录真实尺寸（pHYs），需要手填一个长度。") % os.path.basename(path)))
    part = {"type": "png", "ext": ".png", "name": os.path.basename(path), "px": [w, h], "mm": mm, "mmSource": src,
            "visible": box, "locked": False, "chart": None}
    return part, probs


def visible_mm(part):
    if part.get("type") != "png" or not part.get("mm") or not part.get("visible"):
        return part.get("visibleMm")
    x0, y0, x1, y1 = part["visible"]
    return [(x1 - x0) * part["mm"][0] / part["px"][0], (y1 - y0) * part["mm"][1] / part["px"][1]]


# ================================================================ project
def new_manifest(name="", pid=None):
    return {"format": FORMAT, "id": pid or uuid.uuid4().hex[:12], "name": name, "revision": 0, "side": "viewer",
            "parts": {k: None for k in PART_IDS}, "extras": {},
            "calibration": {"mode": "none", "modelWidthUnits": None, "mmPerUnit": 1.0, "actualWidthMm": None,
                            "scalePct": 100.0},
            "print": copy.deepcopy(DEFAULT_PRINT), "acks": [], "head": None, "reviews": [], "results": {},
            "created": time.strftime("%Y-%m-%d %H:%M:%S")}


def scale_factor(cal):
    """Final scale k from the calibration (applied once, on the paper only)."""
    from .i18n import T
    import math
    mode = (cal or {}).get("mode", "none")
    if mode == "head":
        W = float(cal.get("modelWidthUnits") or 0) * float(cal.get("mmPerUnit") or 0)
        A = float(cal.get("actualWidthMm") or 0)
        if not (math.isfinite(W) and math.isfinite(A)) or W <= 0 or A <= 0:
            raise SetError(T("头宽校准需要正数：模型头宽 × 每单位毫米，以及实物头宽。"))
        return A / W
    if mode == "scale":
        s = float(cal.get("scalePct") or 0)
        if not math.isfinite(s) or s <= 0:
            raise SetError(T("统一比例必须是正数。"))
        return s / 100.0
    return 1.0


class SetProject:
    """In-memory project. Assets added before the first save live in a staging folder (kept for recovery)."""

    def __init__(self, data=None, path=None, stage_dir=None):
        self.data = data or new_manifest()
        self.path = path                          # .eyeset file, None until first save
        self.stage = stage_dir or tempfile.mkdtemp(prefix="eyeset_stage_")
        self.readonly = False
        self.lock_path = None

    # ---- paths
    @property
    def root(self):
        return os.path.dirname(self.path) if self.path else None

    def asset_path(self, sha, ext):
        name = sha + ext
        if self.root:
            p = os.path.join(self.root, "assets", name)
            if os.path.exists(p):
                return p
        p = os.path.join(self.stage, name)
        if os.path.exists(p):
            return p
        return None

    def part_file(self, pid):
        p = self.data["parts"].get(pid)
        return self.asset_path(p["sha256"], p.get("ext", ".png")) if p else None

    def add_asset_file(self, src):
        sha = sha256_file(src)
        ext = os.path.splitext(src)[1].lower() or ".bin"
        if not self.asset_path(sha, ext):
            os.makedirs(self.stage, exist_ok=True)
            tmp = os.path.join(self.stage, sha + ext + ".tmp")
            shutil.copyfile(src, tmp)
            if sha256_file(tmp) != sha:
                os.remove(tmp)
                raise SetError("copy changed the file (disk problem?)")
            os.replace(tmp, os.path.join(self.stage, sha + ext))
        return sha, ext

    def add_asset_bytes(self, b, ext):
        sha = sha256_bytes(b)
        if not self.asset_path(sha, ext):
            os.makedirs(self.stage, exist_ok=True)
            tmp = os.path.join(self.stage, sha + ext + ".tmp")
            with open(tmp, "wb") as f:
                f.write(b)
            os.replace(tmp, os.path.join(self.stage, sha + ext))
        return sha

    # ---- parts
    def missing(self):
        return [k for k in PART_IDS if not self.data["parts"].get(k)]

    def complete(self):
        return not self.missing()

    def set_png_part(self, pid, path, role="flat", manual_mm=None):
        """Put a PNG into slot pid (replaces what was there). Returns problems; raises SetError when unusable."""
        from .i18n import T
        if pid not in PART_IDS:
            raise SetError("unknown part " + str(pid))
        old = self.data["parts"].get(pid)
        if old and old.get("locked"):
            raise SetError(T("%s 已锁定，先解锁再替换。") % part_label(pid))
        part, probs = inspect_png(path, manual_mm)
        if part["mm"] is None:
            raise SetError(probs[-1][1])
        sha, ext = self.add_asset_file(path)
        part.update(role=role, sha256=sha, ext=ext)
        for k, other in self.data["parts"].items():
            if k != pid and other and other.get("sha256") == sha:
                probs.append(("warn", T("同一张图同时用在了 %s 和 %s，请确认没有放错。") % (part_label(k), part_label(pid))))
        self.data["parts"][pid] = part
        return probs

    def set_doc_part(self, pid, doc, role="design"):
        """An editable eye-svg part (copy of a single-design document)."""
        from . import core
        if pid not in PART_IDS:
            raise SetError("unknown part " + str(pid))
        old = self.data["parts"].get(pid)
        if old and old.get("locked"):
            from .i18n import T
            raise SetError(T("%s 已锁定，先解锁再替换。") % part_label(pid))
        sha = self.store_doc(doc)
        self.data["parts"][pid] = {"type": "eye-svg", "role": role, "ext": ".svg", "sha256": sha,
                                   "name": "", "mm": [doc["width"], doc["height"]], "mmSource": "doc",
                                   "locked": False, "chart": None}
        return []

    def store_doc(self, doc):
        """Save a copy of an eye-svg document as an immutable asset; references are copied in and made relative."""
        from . import core
        d = copy.deepcopy(doc)                         # core.save rewrites paths: never on the live document
        for r in d.get("references", []):
            p = r.get("path")
            if p and os.path.exists(p) and not os.path.basename(p).startswith("ref_"):
                sha, ext = self.add_asset_file(p)
                r["path"] = "ref_" + sha + ext
        fd, tmp = tempfile.mkstemp(suffix=".svg", dir=self.stage)
        os.close(fd)
        try:
            core.save(d, tmp)
            with open(tmp, "rb") as f:
                b = f.read()
        finally:
            os.remove(tmp)
        return self.add_asset_bytes(b, ".svg")

    def load_doc(self, pid):
        from . import core
        p = self.part_file(pid)
        if not p:
            raise SetError("missing asset for " + pid)
        d = core.load(p)
        for r in d.get("references", []):
            q = r.get("path", "")
            base = os.path.basename(q)
            if base.startswith("ref_"):
                sha, ext = os.path.splitext(base[4:])
                found = self.asset_path(sha, ext)
                if found:
                    r["path"] = found
        return d

    def clear_part(self, pid):
        self.data["parts"][pid] = None

    def referenced(self):
        """All (sha, ext) the manifest needs (parts, docs' references, extras)."""
        out = set()
        for p in self.data["parts"].values():
            if p:
                out.add((p["sha256"], p.get("ext", ".png")))
                for a in p.get("assets", []):
                    out.add((a["sha256"], a["ext"]))
                ch = p.get("chart")
                if ch and ch.get("sha256"):
                    out.add((ch["sha256"], ch.get("ext", ".npz")))
        for a in self.data.get("extras", {}).values():
            if isinstance(a, dict) and a.get("sha256"):
                out.add((a["sha256"], a.get("ext", ".bin")))
        for r in self.data.get("reviews", []):
            for k in ("base", "notes"):
                if r.get(k):
                    out.add((r[k]["sha256"], r[k].get("ext", ".png")))
        head = self.data.get("head") or {}
        for k in ("upright", "original"):
            if head.get(k) and head[k].get("sha256"):
                out.add((head[k]["sha256"], head[k].get("ext", ".obj")))
        for d in (head.get("designs") or {}).values():
            if d.get("sha256"):
                out.add((d["sha256"], d.get("ext", ".png")))
        # editable parts reference their own images as ref_<sha><ext> inside the SVG
        for pid, p in self.data["parts"].items():
            if p and p.get("type") == "eye-svg":
                f = self.asset_path(p["sha256"], ".svg")
                if f:
                    try:
                        txt = open(f, encoding="utf-8").read()
                    except OSError:
                        txt = ""
                    import re
                    for m in re.finditer(r"ref_([0-9a-f]{64})(\.[A-Za-z0-9]+)", txt):
                        out.add((m.group(1), m.group(2).lower()))
        return out

    # ---- save / open
    def save(self, path=None):
        """Assets first (verified), then the manifest via a temp file on the same volume and an atomic replace."""
        from .i18n import T
        if self.readonly and (path is None or path == self.path):
            raise SetError(T("这个套件在另一个窗口里打开着，这里是只读，只能另存为。"))
        target = os.path.abspath(path or self.path)
        if not target.lower().endswith(EXT):
            target += EXT
        root = os.path.dirname(target)
        adir = os.path.join(root, "assets")
        os.makedirs(adir, exist_ok=True)
        for sha, ext in sorted(self.referenced()):
            dst = os.path.join(adir, sha + ext)
            if os.path.exists(dst) and sha256_file(dst) == sha:
                continue
            src = self.asset_path(sha, ext)
            if not src:
                raise SetError(T("找不到工程素材 %s%s，没有保存（上一次保存的文件没动）。") % (sha[:12], ext))
            tmp = dst + ".tmp"
            shutil.copyfile(src, tmp)
            if sha256_file(tmp) != sha:
                os.remove(tmp)
                raise SetError(T("素材复制后校验不一致（磁盘问题？），没有保存。"))
            os.replace(tmp, dst)
        data = copy.deepcopy(self.data)
        data["revision"] = int(data.get("revision", 0)) + 1
        data["saved"] = time.strftime("%Y-%m-%d %H:%M:%S")
        text = json.dumps(data, ensure_ascii=False, indent=1)
        fd, tmp = tempfile.mkstemp(prefix=".eyeset_", suffix=".tmp", dir=root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            json.loads(open(tmp, encoding="utf-8").read())          # what is on disk parses
            os.replace(tmp, target)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        if self.path and os.path.normcase(self.path) != os.path.normcase(target):
            self.release_lock()
        self.path = target
        self.data = data
        self.readonly = False
        self.take_lock()
        return target

    @classmethod
    def open(cls, path, stage_dir=None):
        from .i18n import T
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            raise SetError(T("打不开套件文件：%s") % e)
        fmt = data.get("format", "")
        if not fmt.startswith("eyedecal-set/"):
            raise SetError(T("这不是眉眼套件文件。"))
        prj = cls(data, os.path.abspath(path), stage_dir)
        if fmt != FORMAT:
            prj.readonly = True                    # newer format: show, never overwrite in the old layout
            prj.future = True
        for k in PART_IDS:
            data["parts"].setdefault(k, None)
        for k, v in DEFAULT_PRINT.items():
            data.setdefault("print", {}).setdefault(k, v)
        data.setdefault("acks", [])
        data.setdefault("extras", {})
        missing = [(s, e) for s, e in prj.referenced() if not prj.asset_path(s, e)]
        prj.missing_assets = missing
        if not prj.readonly and not prj.take_lock():
            prj.readonly = True
        return prj

    # ---- one writer per project
    def take_lock(self):
        from .prefs import _pid_alive
        if not self.path:
            return True
        lp = self.path + ".lock"
        try:
            with open(lp, encoding="utf-8") as f:
                other = int(f.read().strip() or 0)
            if other and other != os.getpid() and _pid_alive(other):
                return False
        except (OSError, ValueError):
            pass
        try:
            with open(lp, "w", encoding="utf-8") as f:
                f.write(str(os.getpid()))
            self.lock_path = lp
        except OSError:
            pass
        return True

    def release_lock(self):
        if self.lock_path:
            try:
                with open(self.lock_path, encoding="utf-8") as f:
                    if int(f.read().strip() or 0) == os.getpid():
                        f.close()
                        os.remove(self.lock_path)
            except (OSError, ValueError):
                pass
            self.lock_path = None

    # ---- light snapshots for undo (manifest only: assets are immutable and kept)
    def snapshot(self):
        return json.dumps(self.data, sort_keys=True, ensure_ascii=False)

    def restore(self, snap):
        self.data = json.loads(snap)

    def fingerprint(self, pid):
        p = self.data["parts"].get(pid)
        return None if not p else p["sha256"]


# ================================================================ one undo history across the four parts
class SetHistory:
    """Global order of edits. Entries are {"kind": "set", "pid", "label", "before", "after"} (manifest snapshots)
    or {"kind": "doc", "pid"} (the editable part keeps its own document snapshots; undo goes back to that part)."""

    def __init__(self, limit=300):
        self.limit = limit
        self.undo_list, self.redo_list = [], []

    def push(self, entry):
        self.undo_list.append(entry)
        del self.undo_list[:-self.limit]
        self.redo_list.clear()

    def can_undo(self):
        return bool(self.undo_list)

    def can_redo(self):
        return bool(self.redo_list)

    def pop_undo(self):
        e = self.undo_list.pop()
        self.redo_list.append(e)
        return e

    def pop_redo(self):
        e = self.redo_list.pop()
        self.undo_list.append(e)
        return e


def apply_set_change(prj, history, pid, label, fn):
    """Run fn() on the project as one undo step; nothing is recorded when fn raises or changes nothing."""
    before = prj.snapshot()
    try:
        out = fn()
    except Exception:
        prj.restore(before)
        raise
    after = prj.snapshot()
    if after != before:
        history.push({"kind": "set", "pid": pid, "label": label, "before": before, "after": after})
    return out


# ================================================================ import a folder / several files
def match_files(paths):
    """Pre-fill slots from file names: ({pid: path}, unmatched[paths], conflicts[(pid, [paths])])."""
    by = {}
    unmatched = []
    for p in paths:
        pid = guess_part(p)
        if pid is None:
            unmatched.append(p)
        else:
            by.setdefault(pid, []).append(p)
    slots, conflicts = {}, []
    for pid, lst in by.items():
        exact = [p for p in lst if os.path.basename(p) in FILE_NAMES]
        pick = exact if len(exact) == 1 else lst
        if len(pick) == 1:
            slots[pid] = pick[0]
            unmatched += [p for p in lst if p != pick[0]]
        else:
            conflicts.append((pid, lst))
    return slots, unmatched, conflicts


def pngs_in(folder):
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".png"))


# ================================================================ crash recovery (per project and session)
class SetAutosave:
    """recovery/<project id>_<pid>/: manifest.json + staged assets + part docs being edited. Never deleted on failure."""

    def __init__(self, base_dir):
        self.base = os.path.join(base_dir, "sets")
        os.makedirs(self.base, exist_ok=True)
        self.last = None

    def folder(self, prj):
        return os.path.join(self.base, "%s_%d" % (prj.data["id"], os.getpid()))

    def write(self, prj, docs=None, history_key=None):
        from . import core
        key = (prj.snapshot(), tuple(sorted((k, json.dumps(v, sort_keys=True)) for k, v in (docs or {}).items())))
        if key == self.last:
            return False
        d = self.folder(prj)
        os.makedirs(d, exist_ok=True)
        for sha, ext in prj.referenced():
            src = prj.asset_path(sha, ext)
            dst = os.path.join(d, sha + ext)
            if src and not os.path.exists(dst):
                shutil.copyfile(src, dst)
        for pid, doc in (docs or {}).items():
            core.save(copy.deepcopy(doc), os.path.join(d, "doc_%s.svg.tmp" % pid))
            os.replace(os.path.join(d, "doc_%s.svg.tmp" % pid), os.path.join(d, "doc_%s.svg" % pid))
        meta = {"path": prj.path, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "pid": os.getpid(),
                "name": prj.data.get("name", ""), "docs": sorted((docs or {}).keys())}
        tmp = os.path.join(d, "manifest.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"meta": meta, "data": prj.data}, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(d, "manifest.json"))
        self.last = key
        return True

    def clear(self, prj):
        self.last = None
        shutil.rmtree(self.folder(prj), ignore_errors=True)

    def orphans(self):
        from .prefs import _pid_alive
        out = []
        if not os.path.isdir(self.base):
            return out
        for name in os.listdir(self.base):
            d = os.path.join(self.base, name)
            m = os.path.join(d, "manifest.json")
            try:
                with open(m, encoding="utf-8") as f:
                    rec = json.load(f)
            except (OSError, ValueError):
                continue
            if _pid_alive(rec["meta"].get("pid", 0)):
                continue
            rec["dir"] = d
            out.append(rec)
        out.sort(key=lambda r: os.path.getmtime(os.path.join(r["dir"], "manifest.json")), reverse=True)
        return out

    @staticmethod
    def restore(rec, stage_dir=None):
        """Rebuild a SetProject from a recovery folder (assets copied to a fresh staging folder)."""
        from . import core
        stage = stage_dir or tempfile.mkdtemp(prefix="eyeset_stage_")
        for f in os.listdir(rec["dir"]):
            if len(f) > 64 and not f.startswith("doc_") and not f.startswith("manifest"):
                shutil.copyfile(os.path.join(rec["dir"], f), os.path.join(stage, f))
        prj = SetProject(rec["data"], rec["meta"].get("path"), stage)
        if prj.path and not os.path.exists(prj.path):
            prj.path = None
        if prj.path and not prj.take_lock():
            prj.readonly = True
        docs = {}
        for pid in rec["meta"].get("docs", []):
            p = os.path.join(rec["dir"], "doc_%s.svg" % pid)
            if os.path.exists(p):
                docs[pid] = core.load(p)
        return prj, docs

    @staticmethod
    def discard(rec):
        shutil.rmtree(rec["dir"], ignore_errors=True)
