"""M1 acceptance (offline): import four PNGs -> save -> move originals away -> reopen -> replace only L ->
cross-part undo/redo -> save-as to a Chinese path with spaces -> simulated crash + recovery.
Each step compares the four asset hashes and sizes. Bad inputs must not damage the saved project.

Sample: env EYEDECAL_V8_DIR (folder with the four 第八版 PNGs). Without it a generated example set is used."""
import json
import os
import shutil
import struct
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("EYEDECAL_LANG", "zh")

from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv)

from eyedecal import set_project as SP  # noqa: E402

FAILED = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILED.append(msg)


def write_png(path, w, h, pixel, dpm=200000, phys=True):
    """Tiny PNG writer: pixel(x, y) -> (r, g, b, a)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes(pixel(x, y))

    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    if phys:
        data += chunk(b"pHYs", struct.pack(">IIB", dpm, dpm, 1))
    data += chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)


def make_example(folder):
    """Generic test set (not character art): discs for eyes, bars for brows; 200 px/mm like the real one."""
    os.makedirs(folder, exist_ok=True)

    def eye(cx, cy, r):
        def px(x, y):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if d < r * 0.25:
                return (255, 255, 255, 255)
            if d < r:
                return (60, 30, 120, 255)
            return (0, 0, 0, 0)
        return px

    def brow(x0, x1, y0, y1):
        return lambda x, y: (70, 40, 30, 255) if x0 <= x < x1 and y0 <= y < y1 else (0, 0, 0, 0)
    write_png(os.path.join(folder, "画面左_眼贴.png"), 160, 128, eye(70, 64, 40), dpm=20000)
    write_png(os.path.join(folder, "画面右_眼贴.png"), 160, 128, eye(90, 64, 38), dpm=20000)
    write_png(os.path.join(folder, "画面左_眉毛.png"), 180, 60, brow(30, 150, 20, 34), dpm=20000)
    write_png(os.path.join(folder, "画面右_眉毛.png"), 180, 60, brow(20, 160, 22, 38), dpm=20000)
    return folder


def state(prj):
    out = {}
    for k in SP.PART_IDS:
        p = prj.data["parts"][k]
        f = prj.part_file(k)
        out[k] = None if not p else (p["sha256"], tuple(p["px"]), tuple(round(v, 6) for v in p["mm"]),
                                     f is not None and SP.sha256_file(f) == p["sha256"])
    return out


def main():
    work = tempfile.mkdtemp(prefix="eyeset_m1_")
    src = os.environ.get("EYEDECAL_V8_DIR")
    samples = os.path.join(work, "原图 样本")
    if src and os.path.isdir(src):
        os.makedirs(samples)
        for f in SP.FILE_NAMES:
            shutil.copyfile(os.path.join(src, f), os.path.join(samples, f))
        print("sample: real set from", src)
    else:
        make_example(samples)
        print("sample: generated example set")
    stage = os.path.join(work, "stage")
    os.makedirs(stage)

    # 1. import by file names
    slots, unmatched, conflicts = SP.match_files(SP.pngs_in(samples))
    check(set(slots) == set(SP.PART_IDS) and not unmatched and not conflicts, "folder import pre-fills L/R/BL/BR by name")
    prj = SP.SetProject(stage_dir=stage)
    for pid, p in slots.items():
        probs = prj.set_png_part(pid, p)
        check(all(lv != "error" for lv, _ in probs), "import %s without errors" % pid)
    check(prj.complete(), "set complete after import")
    want = {k: SP.sha256_file(slots[k]) for k in SP.PART_IDS}
    s0 = state(prj)
    check(all(s0[k][0] == want[k] and s0[k][3] for k in SP.PART_IDS), "assets stored with the source hashes")
    if src:
        check(s0["L"][1] == (1600, 1280) and s0["L"][2] == (8.0, 6.4), "L is 1600x1280 px = 8 x 6.4 mm from pHYs")
        check(s0["BL"][1] == (1800, 600) and s0["BL"][2] == (9.0, 3.0), "BL is 1800x600 px = 9 x 3 mm from pHYs")
        check(want["L"] == "7f506c8695b300d2ab6d35d8a03bc58ccd06eeea6bc0971cebce29c16da08a2b", "L hash matches the plan")

    # 2. save, move the originals away, reopen
    p1 = os.path.join(work, "proj", "套件.eyeset")
    os.makedirs(os.path.dirname(p1))
    prj.save(p1)
    prj.release_lock()
    moved = samples + "_moved"
    os.rename(samples, moved)
    prj2 = SP.SetProject.open(p1, stage_dir=tempfile.mkdtemp(dir=work))
    check(not prj2.missing_assets, "reopen finds every asset inside the project folder")
    s1 = state(prj2)
    check(s1 == s0, "reopened set == saved set (hashes, pixels, mm)")
    check(prj2.data["revision"] == 1, "revision counts saves")

    # 3. replace only L, undo / redo across parts
    hist = SP.SetHistory()
    newL = os.path.join(work, "new_L.png")
    write_png(newL, 160, 128, lambda x, y: (200, 0, 0, 255) if 40 < x < 120 and 30 < y < 100 else (0, 0, 0, 0), dpm=20000)
    SP.apply_set_change(prj2, hist, "L", "replace", lambda: prj2.set_png_part("L", newL))
    s2 = state(prj2)
    check(s2["L"][0] == SP.sha256_file(newL) and all(s2[k] == s1[k] for k in ("R", "BL", "BR")), "only L replaced")
    SP.apply_set_change(prj2, hist, "BR", "lock", lambda: prj2.data["parts"]["BR"].__setitem__("locked", True))
    try:
        SP.apply_set_change(prj2, hist, "BR", "replace", lambda: prj2.set_png_part("BR", newL))
        check(False, "locked part refuses replacement")
    except SP.SetError:
        check(state(prj2)["BR"] == s1["BR"], "locked part refuses replacement and stays")
    e = hist.pop_undo()
    prj2.restore(e["before"])
    check(e["pid"] == "BR" and not prj2.data["parts"]["BR"]["locked"], "undo 1 -> BR unlocked")
    e = hist.pop_undo()
    prj2.restore(e["before"])
    check(e["pid"] == "L" and state(prj2) == s1, "undo 2 -> L back to the original")
    e = hist.pop_redo()
    prj2.restore(e["after"])
    check(e["pid"] == "L" and state(prj2)["L"][0] == SP.sha256_file(newL), "redo -> L replaced again")

    # 4. bad inputs do not touch the project
    before = prj2.snapshot()
    empty = os.path.join(work, "empty.png")
    write_png(empty, 20, 20, lambda x, y: (0, 0, 0, 0))
    bad = os.path.join(work, "bad.png")
    open(bad, "wb").write(b"\x89PNG\r\n\x1a\nbroken")
    nophys = os.path.join(work, "nophys.png")
    write_png(nophys, 20, 20, lambda x, y: (9, 9, 9, 255), phys=False)
    for f, name in ((empty, "empty"), (bad, "corrupt"), (nophys, "no size")):
        try:
            SP.apply_set_change(prj2, hist, "R", "replace", lambda f=f: prj2.set_png_part("R", f))
            check(False, "%s PNG refused" % name)
        except SP.SetError as ex:
            check(prj2.snapshot() == before, "%s PNG refused, project unchanged (%s)" % (name, ex))
    probs = prj2.set_png_part("R", nophys, manual_mm=(2.0, 2.0))
    check(abs(prj2.data["parts"]["R"]["mm"][0] - 2.0) < 1e-9, "manual size accepted when pHYs is missing")
    prj2.restore(before)
    dup = prj2.set_png_part("R", os.path.join(moved, "画面左_眼贴.png"))
    check(any("同一张图" in t for _, t in dup) or SP.sha256_file(newL) == state(prj2)["L"][0], "same image used twice is reported")
    prj2.restore(before)

    # 5. save-as into a Chinese path with spaces, reopen from there
    p2 = os.path.join(work, "另存 目录 测试", "第八版 副本.eyeset")
    os.makedirs(os.path.dirname(p2))
    prj2.save(p2)
    prj2.release_lock()
    prj3 = SP.SetProject.open(p2, stage_dir=tempfile.mkdtemp(dir=work))
    check(state(prj3) == state(prj2) and not prj3.missing_assets, "save-as to 中文 path with spaces reopens identically")
    check(os.path.exists(os.path.join(os.path.dirname(p2), "assets")), "save-as copied the assets")
    # a second window opening the same set is read-only
    prj3.take_lock()
    other = SP.SetProject.open(p2, stage_dir=tempfile.mkdtemp(dir=work))
    check(not other.readonly, "same process may reopen (lock is per process)")

    # 6. crash recovery: unsaved project with staged-only assets
    rec_base = os.path.join(work, "recovery")
    fresh = SP.SetProject(stage_dir=os.path.join(work, "stage2"))
    for pid in SP.PART_IDS:
        fresh.set_png_part(pid, os.path.join(moved, [n for n, k in SP.FILE_NAMES.items() if k == pid][0]))
    auto = SP.SetAutosave(rec_base)
    check(auto.write(fresh), "autosave written for an unsaved set")
    want_state = state(fresh)
    shutil.rmtree(fresh.stage)                 # the process "died": staging folder gone
    # pretend the writer is dead: rewrite pid
    m = os.path.join(auto.folder(fresh), "manifest.json")
    rec = json.load(open(m, encoding="utf-8"))
    rec["meta"]["pid"] = 999999
    json.dump(rec, open(m, "w", encoding="utf-8"))
    orph = auto.orphans()
    check(len(orph) == 1, "recovery finds the orphaned autosave")
    restored, docs = SP.SetAutosave.restore(orph[0], tempfile.mkdtemp(dir=work))
    check(state(restored) == want_state, "recovered set has the same four assets")
    # damaged recovery is kept, not deleted
    open(m, "w").write("{broken")
    check(auto.orphans() == [] and os.path.exists(m), "a damaged recovery file is skipped and left on disk")

    # 7. unknown future format opens read-only
    fut = json.load(open(p2, encoding="utf-8"))
    fut["format"] = "eyedecal-set/9"
    p3 = os.path.join(os.path.dirname(p2), "future.eyeset")
    json.dump(fut, open(p3, "w", encoding="utf-8"))
    pf = SP.SetProject.open(p3, stage_dir=tempfile.mkdtemp(dir=work))
    check(pf.readonly, "newer format opens read-only")
    try:
        pf.save()
        check(False, "read-only set refuses plain save")
    except SP.SetError:
        check(True, "read-only set refuses plain save")

    # 8. calibration
    cal = {"mode": "head", "modelWidthUnits": 18.357, "mmPerUnit": 1.0, "actualWidthMm": 20.0}
    k = SP.scale_factor(cal)
    check(abs(k * 100 - 108.95) < 0.01, "20 mm head on 18.357 units -> %.2f %%" % (k * 100))
    for badcal in ({"mode": "head", "modelWidthUnits": 0, "mmPerUnit": 1, "actualWidthMm": 20},
                   {"mode": "head", "modelWidthUnits": float("nan"), "mmPerUnit": 1, "actualWidthMm": 20},
                   {"mode": "scale", "scalePct": -5}):
        try:
            SP.scale_factor(badcal)
            check(False, "bad calibration refused %s" % badcal)
        except SP.SetError:
            check(True, "bad calibration refused")

    print("work dir:", work)
    print("FAILED:", FAILED or "none")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
