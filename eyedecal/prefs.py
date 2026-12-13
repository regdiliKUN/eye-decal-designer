"""Persistent preferences (window layout, folders, options, recent files) and crash-recovery autosave.

Normal use: %APPDATA%\\EyeDecal\\settings.ini and %LOCALAPPDATA%\\EyeDecal\\autosave\\.
Under the test hook (EYEDECAL_TESTHOOK) both live inside the hook folder so every test starts clean."""
import ctypes
import glob
import json
import os
import time

from PySide6.QtCore import QSettings


def profile():
    """Folder name under %APPDATA% / %LOCALAPPDATA%. A preview build ships eyedecal/profile.json naming its own
    profile, so it never shares recent files, autosave or recovery with the installed program."""
    try:
        from . import core
        with open(core.resource("profile.json"), encoding="utf-8") as f:
            return json.load(f).get("profile") or "EyeDecal"
    except (OSError, ValueError):
        return "EyeDecal"


def _hook():
    return os.environ.get("EYEDECAL_TESTHOOK")


def settings_path():
    if _hook():
        return os.path.join(_hook(), "settings.ini")
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, profile(), "settings.ini")


def autosave_dir():
    if _hook():
        return os.path.join(_hook(), "autosave")
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, profile(), "autosave")


def autosave_interval_ms():
    try:
        return max(1000, int(float(os.environ.get("EYEDECAL_AUTOSAVE_SEC", "60")) * 1000))
    except ValueError:
        return 60000


class Prefs:
    def __init__(self):
        p = settings_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        self.s = QSettings(p, QSettings.IniFormat)

    def get(self, key, default=None):
        v = self.s.value(key)
        return default if v is None else v

    def get_bool(self, key, default=False):
        v = self.s.value(key)
        if v is None:
            return default
        return v in (True, "true", "1", 1)

    def get_json(self, key, default=None):
        v = self.s.value(key)
        if not v:
            return default
        try:
            return json.loads(v)
        except (TypeError, ValueError):
            return default

    def set(self, key, value):
        self.s.setValue(key, value)
        self.s.sync()

    def set_json(self, key, value):
        self.set(key, json.dumps(value, ensure_ascii=False))

    # ---- folders
    def last_dir(self):
        d = self.get("last_dir")
        return d if d and os.path.isdir(d) else os.path.join(os.path.expanduser("~"), "Documents")

    def remember_dir(self, path):
        if path:
            d = path if os.path.isdir(path) else os.path.dirname(path)
            if d:
                self.set("last_dir", d)

    # ---- recent files
    def recent(self):
        return [p for p in (self.get_json("recent", []) or []) if isinstance(p, str)]

    def add_recent(self, path):
        path = os.path.normpath(path)
        lst = [p for p in self.recent() if os.path.normcase(p) != os.path.normcase(path)]
        self.set_json("recent", ([path] + lst)[:8])

    def remove_recent(self, path):
        self.set_json("recent", [p for p in self.recent() if os.path.normcase(p) != os.path.normcase(path)])


def _pid_alive(pid):
    if pid == os.getpid():
        return True
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))         # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259                # STILL_ACTIVE
    except Exception:
        return False


class Autosave:
    """One autosave file per running instance: autosave_<pid>.svg + .json (original path, time)."""

    def __init__(self):
        self.dir = autosave_dir()
        os.makedirs(self.dir, exist_ok=True)
        self.svg = os.path.join(self.dir, "autosave_%d.svg" % os.getpid())
        self.meta = os.path.join(self.dir, "autosave_%d.json" % os.getpid())
        self.last_snapshot = None

    def write(self, core, doc, snapshot, path):
        if snapshot == self.last_snapshot:
            return False
        tmp = self.svg + ".tmp"
        core.save(doc, tmp)
        os.replace(tmp, self.svg)
        with open(self.meta, "w", encoding="utf-8") as f:
            json.dump({"path": path, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "pid": os.getpid()}, f, ensure_ascii=False)
        self.last_snapshot = snapshot
        return True

    def clear(self):
        self.last_snapshot = None
        for p in (self.svg, self.meta):
            try:
                os.remove(p)
            except OSError:
                pass

    def orphans(self):
        """Autosaves left behind by instances that are no longer running, newest first."""
        out = []
        for meta in glob.glob(os.path.join(self.dir, "autosave_*.json")):
            try:
                with open(meta, encoding="utf-8") as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            svg = meta[:-5] + ".svg"
            if not os.path.exists(svg) or _pid_alive(m.get("pid", 0)):
                continue
            m["svg"], m["meta"] = svg, meta
            out.append(m)
        out.sort(key=lambda m: os.path.getmtime(m["svg"]), reverse=True)
        return out

    @staticmethod
    def discard(m):
        for p in (m.get("svg"), m.get("meta")):
            try:
                os.remove(p)
            except (OSError, TypeError):
                pass
