"""Host-side helper for the ZBTest guest agent queue (eyedecal_ jobs).

Jobs are .ps1 files dropped into I:\\VMShare\\ZBTest\\jobs; the guest agent runs them and writes
results\\<name>.txt ending with "__EXIT__ <code>". Plans are JSON files executed in the guest by
aipen\\run_plan.ps1 (real mouse/keyboard input via SendInput; COM only for read-back).
"""
import json
import os
import subprocess
import sys
import time

SHARE = os.environ.get("ED_VMSHARE", r"I:\VMShare\ZBTest")   # another clone: set ED_VMSHARE
JOBS = os.path.join(SHARE, "jobs")
RES = os.path.join(SHARE, "results")
AP = os.path.join(SHARE, "aipen")
PLANS = os.path.join(AP, "plans")
OUT = os.path.join(AP, "out")
LOCK = os.path.join(SHARE, "VM_LOCK.txt")
MY_LOCK_MARK = "eyedecal_"
VNC_PY = r"I:\VMShare\tools\venv\Scripts\python.exe"
VM_PY = r"I:\VMShare\tools\vm.py"

for d in (PLANS, OUT):
    os.makedirs(d, exist_ok=True)


def have_lock():
    try:
        with open(LOCK, encoding="utf-8", errors="replace") as f:
            return MY_LOCK_MARK in f.read()
    except FileNotFoundError:
        return False


def submit(name, ps1, force=False):
    """Write jobs\\aipen_<name>.ps1 (ASCII only). Refuses unless we hold the VM lock."""
    if not force and not have_lock():
        raise SystemExit("REFUSED: VM_LOCK.txt is not ours")
    ps1.encode("ascii")  # guest PS 5.1 reads BOM-less files as GBK: keep jobs ASCII
    job = "eyedecal_" + name
    res = os.path.join(RES, job + ".txt")
    if os.path.exists(res):
        os.remove(res)
    tmp = os.path.join(JOBS, job + ".tmp")
    with open(tmp, "w", encoding="ascii", newline="\r\n") as f:
        f.write(ps1)
    os.replace(tmp, os.path.join(JOBS, job + ".ps1"))
    return job


def wait(job, timeout=300, poll=1.0):
    res = os.path.join(RES, job + ".txt")
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(res):
            try:
                with open(res, encoding="utf-8-sig", errors="replace") as f:
                    txt = f.read()
            except PermissionError:
                txt = ""
            if "__EXIT__" in txt or "__ERROR__" in txt:
                return txt
        time.sleep(poll)
    return None


WRAP = r"""$ErrorActionPreference = 'Continue'
$share = '\\vmware-host\Shared Folders\ZBTest\aipen'
New-Item -ItemType Directory -Force 'C:\aipen' | Out-Null
foreach ($f in 'AiPen.cs', 'lib.ps1', 'run_plan.ps1') { Copy-Item (Join-Path $share $f) (Join-Path 'C:\aipen' $f) -Force }
$plan = Join-Path $share 'plans\__PLAN__.json'
Remove-Item (Join-Path $share 'out\__TAG__.json'), (Join-Path $share 'out\__TAG__.summary.txt') -ErrorAction SilentlyContinue
$p = Start-Process powershell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'C:\aipen\run_plan.ps1', '-Plan', ('"' + $plan + '"'), '-Tag', '__TAG__') -WindowStyle Hidden -PassThru
if (-not $p.WaitForExit(__TIMEOUT__)) { try { $p.Kill() } catch { }; Write-Output 'TIMEOUT: plan process killed' }
else { Write-Output ('plan process exit=' + $p.ExitCode) }
$sum = Join-Path $share 'out\__TAG__.summary.txt'
if (Test-Path $sum) { Get-Content $sum } else { Write-Output 'NO SUMMARY' }
"""


def run_plan(tag, ops, settings=None, timeout=600):
    """Write plans\\<tag>.json, submit wrapper job, wait, return parsed log (or None)."""
    plan = {"settings": settings or {}, "ops": ops}
    with open(os.path.join(PLANS, tag + ".json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    ps1 = (WRAP.replace("__PLAN__", tag).replace("__TAG__", tag)
           .replace("__TIMEOUT__", str(int(timeout * 1000))))
    job = submit("plan_" + tag, ps1)
    txt = wait(job, timeout=timeout + 60)
    print(txt if txt is not None else "WAIT TIMEOUT (job still running?)")
    return load(tag)


def load(tag):
    p = os.path.join(OUT, tag + ".json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def vncshot(name):
    """Capture the guest screen through VMware VNC (read-only). Returns thumbnail path."""
    out = os.path.join(OUT, "vnc_" + name + ".png")
    r = subprocess.run([VNC_PY, VM_PY, "shot", out], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print("vncshot failed rc=%s %s %s" % (r.returncode, r.stdout, r.stderr))
        return None
    return out[:-4] + "_s.png"


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "lock":
        print("have_lock:", have_lock())
    elif cmd == "job":  # vmq.py job <name> <ps1 file> [timeout]
        name, path = sys.argv[2], sys.argv[3]
        to = int(sys.argv[4]) if len(sys.argv) > 4 else 300
        with open(path, encoding="ascii") as f:
            ps1 = f.read()
        job = submit(name, ps1)
        txt = wait(job, timeout=to)
        print(txt if txt is not None else "WAIT TIMEOUT")
    elif cmd == "shot":
        print(vncshot(sys.argv[2]))
