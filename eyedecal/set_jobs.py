"""Background jobs for heavy 3D work (unrolling, baking, rendering) in a separate local process.

Each job is a folder:  request.json  (project, revision, task id, action, part, input hash, output dir, payload)
                       result.json   (same identity, status, files with hashes, metrics, error)  + log.txt + outputs
The window only accepts a result whose identity and input hash still match what it expects now: a late result of an
older edit is refused and the last good result stays. Cancelling, crashes and full disks leave the previous result.
Program and arguments go to QProcess as a list (Chinese, Japanese and spaces in paths are fine)."""
import hashlib
import json
import os
import sys
import time
import traceback
import uuid


def new_job(base_dir, project, revision, action, part, input_hash, payload=None):
    task = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    d = os.path.join(base_dir, "%s-%s-%s" % (action, part or "all", task))
    os.makedirs(d)
    req = {"project": project, "revision": revision, "task": task, "action": action, "part": part,
           "inputHash": input_hash, "outputDir": d, "payload": payload or {}, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    _write(os.path.join(d, "request.json"), req)
    return d, req


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=float)
    os.replace(tmp, path)


def command(job_dir):
    """(program, [arguments]) to run a job in a fresh process (the packaged exe or this Python)."""
    if getattr(sys, "frozen", False):
        return sys.executable, ["--job", job_dir]
    return sys.executable, ["-X", "utf8", "-m", "eyedecal.set_jobs", job_dir]


def file_hash(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_result(job_dir, expect):
    """expect: {"project", "revision", "part", "inputHash", "task"?}. Returns (ok, result_or_reason)."""
    p = os.path.join(job_dir, "result.json")
    try:
        with open(p, encoding="utf-8") as f:
            res = json.load(f)
    except (OSError, ValueError):
        return False, "no result"
    for k in ("project", "part", "inputHash"):
        if res.get(k) != expect.get(k):
            return False, "stale (%s differs)" % k
    if expect.get("task") and res.get("task") != expect["task"]:
        return False, "stale (other task)"
    if res.get("status") != "ok":
        return False, res.get("error") or res.get("status")
    for name, h in res.get("files", {}).items():
        f = os.path.join(job_dir, name)
        if not os.path.exists(f) or file_hash(f) != h:
            return False, "output %s missing or changed" % name
    return True, res


def run(job_dir):
    """Worker entry: performs the action, writes result.json (never raises)."""
    with open(os.path.join(job_dir, "request.json"), encoding="utf-8") as f:
        req = json.load(f)
    res = {k: req[k] for k in ("project", "revision", "task", "action", "part", "inputHash")}
    log = open(os.path.join(job_dir, "log.txt"), "a", encoding="utf-8")
    try:
        files, metrics = ACTIONS[req["action"]](req, job_dir, log)
        res.update(status="ok", files={n: file_hash(os.path.join(job_dir, n)) for n in files}, metrics=metrics)
    except Exception as e:
        log.write(traceback.format_exc())
        res.update(status="failed", error="%s: %s" % (type(e).__name__, e))
    log.close()
    _write(os.path.join(job_dir, "result.json"), res)
    return res


def _echo(req, d, log):
    time.sleep(float(req["payload"].get("sleep", 0)))
    name = "echo.txt"
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(json.dumps(req["payload"], ensure_ascii=False))
    return [name], {"echo": True}


def _unfold(req, d, log):
    """payload: mesh (OBJ path), designImage, designToPx [scale, ox, oy], camera, placement, box, center, axisHalf,
    canvasMm, ppm. Writes chart.npz + piece.png."""
    import numpy as np
    from . import head_fit as HF, review as RV, unfold as UF
    P = req["payload"]
    mesh = HF.read_obj(P["mesh"])
    tris, src_face, src_corners = HF.triangulate(mesh)
    cam, pl = P["camera"], P["placement"]
    vis = HF.visible_faces(mesh["v"], tris, cam)
    sel, dco = HF.select_patch(mesh["v"], tris, cam, pl, P["box"], P["center"], vis)
    ch, st = UF.solve_chart(mesh["v"], tris, src_face, src_corners, sel, dco, np.array(P["center"]),
                            np.array(P["axisHalf"]), P["canvasMm"], pl["scale"], P["box"])
    des = RV.load_rgba_np(P["designImage"])
    d2p = (P["designToPx"][0], np.array(P["designToPx"][1:]))
    rgba, cov, br = UF.bake(ch, des, d2p, P.get("ppm", 200.0))
    st["coverageProblems"] = UF.coverage_check(ch, des, d2p, rgba)
    with open(os.path.join(d, "piece.png"), "wb") as f:
        f.write(UF.png_bytes(rgba, P.get("ppm", 200.0)))
    with open(os.path.join(d, "chart.npz"), "wb") as f:
        f.write(UF.chart_bytes(ch, {"algorithm": UF.ALGO, "part": req["part"], "inputHash": req["inputHash"]}))
    log.write(json.dumps(st, default=float) + "\n")
    if st["coverageProblems"]:
        raise RuntimeError("design pieces missing after unrolling: %s" % st["coverageProblems"][:3])
    return ["piece.png", "chart.npz"], st


ACTIONS = {"echo": _echo, "unfold": _unfold}


def run_sync(job_dir, timeout=600):
    """Run a job in a child process and wait (tests / command line). Returns the exit code."""
    import subprocess
    prog, args = command(job_dir)
    env = dict(os.environ)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([prog] + args, timeout=timeout, env=env, cwd=root).returncode


def selftest_stale(base):
    """An older job that finishes late must not be accepted after the input changed."""
    jd = os.path.join(base, "jobs")
    os.makedirs(jd, exist_ok=True)
    d1, r1 = new_job(jd, "p", 1, "echo", "L", "hash-old", {"sleep": 0.0, "v": 1})
    d2, r2 = new_job(jd, "p", 1, "echo", "L", "hash-new", {"sleep": 0.0, "v": 2})
    run_sync(d2)
    run_sync(d1)                       # the old one finishes last
    expect = {"project": "p", "part": "L", "inputHash": "hash-new", "task": r2["task"]}
    ok1, why1 = read_result(d1, expect)
    ok2, res2 = read_result(d2, expect)
    # a tampered output is refused as well
    open(os.path.join(d2, "echo.txt"), "a").write("x")
    ok3, why3 = read_result(d2, expect)
    return {"stale_rejected": not ok1, "reason": why1, "fresh_accepted": ok2, "tampered_rejected": not ok3}


if __name__ == "__main__":
    sys.exit(0 if run(sys.argv[1]).get("status") == "ok" else 1)
