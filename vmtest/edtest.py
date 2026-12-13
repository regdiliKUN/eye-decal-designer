"""Host-side driver for real-input EyeDecal tests in the ZBTest VM.

deploy()            mirror dist\\眼贴设计器 + reference images + runner into the guest (C:\\eyedecal)
run(tag, ops)       write plans\\<tag>.json, run it in the guest via the jobs agent, return a Result
Ops are executed by I:\\VMShare\\ZBTest\\eyedecal\\edrun.ps1 with SendInput (real OS input). Targets:
  mm(x, y)                         a point on the artboard in millimetres
  W(name, fx=.5, fy=.5, dx=0, dy=0) a point inside a widget rectangle reported by the app's read-only hook
  {"px": [x, y]}                   physical screen pixels
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vmq  # noqa: E402

SHARE = os.path.join(vmq.SHARE, "eyedecal")
PLANS = os.path.join(SHARE, "plans")
OUT = os.path.join(SHARE, "out")
PKG = os.path.join(SHARE, "app")
DIST = r"I:\claude code\eye_decal\dist\眼贴设计器"
GUEST_OUT = r"\\vmware-host\Shared Folders\ZBTest\eyedecal\out"
REF_ART = r"C:\eyedecal\ref\art.png"
REF_PHOTO = r"C:\eyedecal\ref\photo.png"
WORK = r"C:\eyedecal\work"
for d in (PLANS, OUT):
    os.makedirs(d, exist_ok=True)


def mm(x, y):
    return {"mm": [x, y]}


def W(name, fx=0.5, fy=0.5, dx=0, dy=0):
    return {"w": name, "fx": fx, "fy": fy, "dx": dx, "dy": dy}


DEPLOY_PS1 = r"""$ErrorActionPreference = 'Continue'
$s = '\\vmware-host\Shared Folders\ZBTest\eyedecal'
New-Item -ItemType Directory -Force 'C:\eyedecal\app', 'C:\eyedecal\ref', 'C:\eyedecal\work', 'C:\eyedecal\hook' | Out-Null
Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith('C:\eyedecal\app', [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { try { $_.Kill(); $_.WaitForExit(5000) | Out-Null } catch { } }
robocopy (Join-Path $s 'app') 'C:\eyedecal\app' /MIR /NJH /NJS /NP /NFL /NDL /R:1 /W:1 | Out-Null
'robocopy app=' + $LASTEXITCODE
robocopy (Join-Path $s 'ref') 'C:\eyedecal\ref' /MIR /NJH /NJS /NP /NFL /NDL /R:1 /W:1 | Out-Null
'robocopy ref=' + $LASTEXITCODE
Copy-Item (Join-Path $s 'edrun.ps1'), (Join-Path $s 'EdIn.cs') 'C:\eyedecal\' -Force
$m = Get-ChildItem 'C:\eyedecal\app' -Recurse -File | Measure-Object -Sum Length
'app files=' + $m.Count + ' bytes=' + $m.Sum
Get-ChildItem 'C:\eyedecal\app' -Filter '*.exe' | ForEach-Object { 'exe ' + $_.Length + ' ' + $_.LastWriteTime.ToString('s') }
"""

RUN_PS1 = r"""$ErrorActionPreference = 'Continue'
$s = '\\vmware-host\Shared Folders\ZBTest\eyedecal'
Copy-Item (Join-Path $s 'edrun.ps1'), (Join-Path $s 'EdIn.cs') 'C:\eyedecal\' -Force
$o = 'C:\eyedecal\work\__TAG__.stdout.txt'
Remove-Item $o -ErrorAction SilentlyContinue
$p = Start-Process powershell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'C:\eyedecal\edrun.ps1', '-Plan', ('"' + (Join-Path $s 'plans\__TAG__.json') + '"'), '-Tag', '__TAG__') -WindowStyle Hidden -RedirectStandardOutput $o -PassThru
if (-not $p.WaitForExit(__TIMEOUT__)) { try { $p.Kill() } catch { }; 'TIMEOUT: runner killed' } else { 'runner exit=' + $p.ExitCode }
if (Test-Path $o) { Get-Content $o }
"""


def sync_pkg():
    r = subprocess.run(["robocopy", DIST, PKG, "/MIR", "/NJH", "/NJS", "/NP", "/NFL", "/NDL"], capture_output=True)
    if r.returncode >= 8:
        raise SystemExit("robocopy to share failed rc=%s" % r.returncode)
    return r.returncode


def deploy():
    print("host robocopy rc", sync_pkg())
    job = vmq.submit("deploy", DEPLOY_PS1)
    txt = vmq.wait(job, timeout=600)
    print(txt)
    return txt


class Result:
    def __init__(self, tag, console):
        self.tag = tag
        self.console = console or ""
        self.dir = os.path.join(OUT, tag)
        self.log = []
        p = os.path.join(self.dir, "log.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig") as f:
                self.log = json.load(f).get("log", [])
        self.errors = [e for e in self.log if e.get("err")]
        self.states = {}
        if os.path.isdir(self.dir):
            for fn in os.listdir(self.dir):
                if fn.startswith("state_") and fn.endswith(".json"):
                    with open(os.path.join(self.dir, fn), encoding="utf-8-sig") as f:
                        d = json.load(f)
                    self.states[fn[6:-5]] = d.get("state", d)
        self.shots = sorted(fn for fn in os.listdir(self.dir) if fn.endswith(".png")) if os.path.isdir(self.dir) else []

    def s(self, name):
        return self.states.get(name)

    def summary(self):
        lines = ["[%s] ops=%d errors=%d states=%s shots=%s" % (self.tag, len(self.log), len(self.errors),
                                                               sorted(self.states), self.shots)]
        for e in self.errors:
            lines.append("  ERR #%s %s: %s" % (e.get("i"), e.get("op"), e.get("err")))
        return "\n".join(lines)


def run(tag, ops, settings=None, timeout=600):
    plan = {"settings": settings or {}, "ops": ops}
    with open(os.path.join(PLANS, tag + ".json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    ps1 = RUN_PS1.replace("__TAG__", tag).replace("__TIMEOUT__", str(int(timeout * 1000)))
    job = vmq.submit("run_" + tag, ps1)
    txt = vmq.wait(job, timeout=timeout + 90)
    return Result(tag, txt if txt is not None else "WAIT TIMEOUT")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "deploy":
        deploy()
    elif cmd == "plan":                # edtest.py plan <tag> <plan.json>
        with open(sys.argv[3], encoding="utf-8") as f:
            pl = json.load(f)
        r = run(sys.argv[2], pl["ops"], pl.get("settings"))
        print(r.console)
        print(r.summary())


# ---------------------------------------------------------------- scenario modules
class Checker:
    def __init__(self):
        self.items = []

    def __call__(self, cond, msg, evidence=None):
        self.items.append({"ok": bool(cond), "msg": msg, "evidence": evidence})
        print(("PASS " if cond else "FAIL ") + msg + ("" if cond or evidence is None else "   <- %s" % (evidence,)))
        return bool(cond)

    @property
    def fails(self):
        return [i for i in self.items if not i["ok"]]


def shapes(st):
    return [s for L in st["doc"]["layers"] for s in L["shapes"]] if st else []


def shape(st, sid):
    for s in shapes(st):
        if s["id"] == sid:
            return s
    return None


def near(a, b, tol=0.05):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def run_scenario(modname, timeout=900):
    """Import scenarios/<modname>.py (TAG, SETTINGS?, ops(), check(r, ck)), run it in the VM, check, save report."""
    import importlib
    sys.path.insert(0, os.path.join(HERE, "scenarios"))
    mod = importlib.import_module(modname)
    importlib.reload(mod)
    tag = getattr(mod, "TAG", modname)
    r = run(tag, mod.ops(), getattr(mod, "SETTINGS", {"continueOnError": True}), timeout=timeout)
    print(r.console)
    print(r.summary())
    ck = Checker()
    try:
        mod.check(r, ck)
    except Exception as e:  # a crashing check is a test bug, report it
        import traceback
        ck(False, "check() crashed: %r" % e, traceback.format_exc()[-1500:])
    rep = {"tag": tag, "console": r.console, "runner_errors": r.errors, "checks": ck.items,
           "fails": len(ck.fails), "shots": r.shots, "dir": r.dir}
    os.makedirs(r.dir, exist_ok=True)
    with open(os.path.join(r.dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("REPORT %s: %d checks, %d failed, runner errors %d -> %s" % (tag, len(ck.items), len(ck.fails), len(r.errors),
                                                                       os.path.join(r.dir, "report.json")))
    return rep


if __name__ == "__main__" and sys.argv[1] == "scenario":
    run_scenario(sys.argv[2], timeout=int(sys.argv[3]) if len(sys.argv) > 3 else 900)


# ---------------------------------------------------------------- detached runs (for agents with a 10-minute command limit)
def _load_mod(modname):
    import importlib
    if os.path.join(HERE, "scenarios") not in sys.path:
        sys.path.insert(0, os.path.join(HERE, "scenarios"))
    mod = importlib.import_module(modname)
    return importlib.reload(mod)


def start_scenario(modname, timeout=900):
    """Submit the scenario's plan to the VM and return at once (use collect_scenario to wait and check)."""
    mod = _load_mod(modname)
    tag = getattr(mod, "TAG", modname)
    plan = {"settings": getattr(mod, "SETTINGS", {"continueOnError": True}), "ops": mod.ops()}
    with open(os.path.join(PLANS, tag + ".json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    for fn in ("report.json", "log.json"):
        p = os.path.join(OUT, tag, fn)
        if os.path.exists(p):
            os.remove(p)
    ps1 = RUN_PS1.replace("__TAG__", tag).replace("__TIMEOUT__", str(int(timeout * 1000)))
    job = vmq.submit("run_" + tag, ps1)
    print("STARTED %s as job %s (%d ops). Now run: python -X utf8 edtest.py collect %s" % (modname, job, len(plan["ops"]), modname))
    return job


def collect_scenario(modname, maxwait=540):
    mod = _load_mod(modname)
    tag = getattr(mod, "TAG", modname)
    txt = vmq.wait("eyedecal_run_" + tag, timeout=maxwait)
    if txt is None:
        print("STILL RUNNING - call collect again")
        return None
    r = Result(tag, txt)
    print(r.console)
    print(r.summary())
    ck = Checker()
    try:
        mod.check(r, ck)
    except Exception as e:
        import traceback
        ck(False, "check() crashed: %r" % e, traceback.format_exc()[-1500:])
    rep = {"tag": tag, "console": r.console, "runner_errors": r.errors, "checks": ck.items,
           "fails": len(ck.fails), "shots": r.shots, "dir": r.dir}
    os.makedirs(r.dir, exist_ok=True)
    with open(os.path.join(r.dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("REPORT %s: %d checks, %d failed, runner errors %d -> %s" % (tag, len(ck.items), len(ck.fails), len(r.errors),
                                                                       os.path.join(r.dir, "report.json")))
    return rep


if __name__ == "__main__" and sys.argv[1] == "start":
    start_scenario(sys.argv[2])
if __name__ == "__main__" and sys.argv[1] == "collect":
    collect_scenario(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 540)


def recheck(modname):
    """Re-run check() against the results already in out/<TAG> (after fixing a test bug in check())."""
    mod = _load_mod(modname)
    tag = getattr(mod, "TAG", modname)
    r = Result(tag, "(recheck)")
    ck = Checker()
    try:
        mod.check(r, ck)
    except Exception as e:
        import traceback
        ck(False, "check() crashed: %r" % e, traceback.format_exc()[-1500:])
    rep = {"tag": tag, "console": "(recheck)", "runner_errors": r.errors, "checks": ck.items,
           "fails": len(ck.fails), "shots": r.shots, "dir": r.dir}
    with open(os.path.join(r.dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("RECHECK %s: %d checks, %d failed, runner errors %d" % (tag, len(ck.items), len(ck.fails), len(r.errors)))
    return rep


if __name__ == "__main__" and sys.argv[1] == "recheck":
    recheck(sys.argv[2])
