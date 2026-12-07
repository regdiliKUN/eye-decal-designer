"""Run scenarios serially in the VM (start + collect) and print a compact failure summary."""
import io, contextlib, json, sys, time
sys.path.insert(0, r"I:\claude code\eye_decal\vmtest")
import edtest

mods = sys.argv[1:] or ["direct", "selectbox", "refs", "color", "layers", "files", "gaps"]
summary = []
for m in mods:
    t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        edtest.start_scenario(m)
    rep = None
    while rep is None and time.time() - t0 < 1500:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rep = edtest.collect_scenario(m, 300)
    if rep is None:
        line = "%s: NO RESULT after %.0f s" % (m, time.time() - t0)
        print(line, flush=True)
        summary.append(line)
        continue
    line = "%s: %d checks, %d failed, runner errors %d, %.0f s" % (m, len(rep["checks"]), rep["fails"], len(rep["runner_errors"]), time.time() - t0)
    print("=" * 100 + "\n" + line, flush=True)
    summary.append(line)
    for e in rep["runner_errors"]:
        print("  RUNNER #%s %s: %s" % (e.get("i"), e.get("op"), str(e.get("err"))[:220]))
    for c in rep["checks"]:
        if not c["ok"]:
            print("  FAIL %s  <- %s" % (c["msg"][:170], json.dumps(c["evidence"], ensure_ascii=False, default=str)[:230]))
    sys.stdout.flush()
print("\n".join(["", "SUMMARY"] + summary))
