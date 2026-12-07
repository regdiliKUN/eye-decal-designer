"""Wait for a logged-in guest desktop, deploy the current dist build, then run all scenarios serially."""
import io, contextlib, os, subprocess, sys, time
sys.path.insert(0, r"I:\claude code\eye_decal\vmtest")
import vmq, edtest

alive = r"I:\VMShare\ZBTest\results\agent_alive.txt"
src = open(r"I:\claude code\eye_decal\vmtest\unlockcheck.ps1", encoding="ascii").read()
t0 = time.time()
while True:
    if time.time() - t0 > 7200:
        print("gave up waiting for the guest desktop (2 h)", flush=True)
        sys.exit(1)
    age = time.time() - os.path.getmtime(alive) if os.path.exists(alive) else 1e9
    if age < 20:
        job = vmq.submit("unlockcheck", src)
        txt = vmq.wait(job, timeout=60) or ""
        if "UNLOCKED=True" in txt:
            print(time.strftime("%H:%M:%S"), "desktop ready:", txt.strip().splitlines()[0], flush=True)
            break
        print(time.strftime("%H:%M:%S"), "agent up, desktop not ready:", txt.strip()[:120], flush=True)
        time.sleep(20)
    else:
        time.sleep(10)
time.sleep(15)                       # let the desktop settle (start-up apps, Copilot pane ...)
print("deploy:", flush=True)
edtest.deploy()
mods = sys.argv[1:] or ["smoke", "pen", "direct", "selectbox", "refs", "color", "layers", "files", "gaps"]
r = subprocess.run([sys.executable, "-X", "utf8", r"I:\claude code\eye_decal\vmtest\run_all.py"] + mods)
print("run_all exit", r.returncode)
