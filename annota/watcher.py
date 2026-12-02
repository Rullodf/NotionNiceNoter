"""Detects IntelliJ projects that get closed or replaced, across all windows. Port of Watch-IntelliJ.ps1.

A project counts as open while a visible window of idea64.exe has its name in the title. After
missesBeforeClose polls without it, a close run starts for its repository.
"""
import ctypes
import re
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from . import config
from .payload import to_json
from .util import BASE, CIDict, dotnet_strip, read_json, write_log, write_text

DASH = "\u2013"
TH32CS_SNAPPROCESS = 0x2
CREATE_NO_WINDOW = 0x08000000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def process_ids(exe):
    """Ids of the running processes with this executable name."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    ids = []
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == exe.lower():
                ids.append(e.th32ProcessID)
            ok = k.Process32NextW(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return ids


def window_titles(pids):
    """Titles of the visible windows of these processes."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [proc, wintypes.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    wanted, found = set(pids), []

    def visit(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in wanted and u.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(512)
            if u.GetWindowTextW(h, buf, 512) > 0:
                found.append(buf.value)
        return True

    u.EnumWindows(proc(visit), 0)
    return found


def intellij_titles():
    pids = process_ids("idea64.exe")
    return window_titles(pids) if pids else []


def project_name(title):
    """'api-x [C:\\...] – File.java' -> 'api-x'."""
    return re.sub(r"\s+\[[^\]]*\]$", "", title.split(f" {DASH} ", 1)[0]).strip()


def python_gui():
    """pythonw.exe next to the running interpreter: no console window for the runs."""
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe)


def start_close_run(repo, base=BASE):
    subprocess.Popen([python_gui(), str(Path(base) / "annota_run.py"), repo, "--trigger", "close"], cwd=str(base),
                     creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Watcher:
    def __init__(self, base=BASE, titles=intellij_titles, launch=start_close_run, clock=datetime.now):
        self.base, self.titles, self.launch, self.clock = Path(base), titles, launch, clock
        self.cfg = config.load(self.base)
        self.open_file = self.base / "state" / "open-projects.json"
        # path -> consecutive misses. Reloaded at start, so a project open at shutdown still gets its close.
        self.open = CIDict()
        if self.open_file.exists():
            try:
                for p in read_json(self.open_file) or []:
                    if p:
                        self.open[p] = 0
            except (OSError, ValueError):
                pass
        self.by_name, self.refreshed = CIDict(), datetime.min

    def log(self, message):
        write_log(f"watcher: {message}", self.base)

    def refresh(self):
        self.by_name = CIDict()
        repos = [str(r) for r in config.module_repos(self.cfg)] + ([self.cfg["libPath"]] if self.cfg.get("libPath") else [])
        for r in repos:
            name = Path(r).name
            custom = Path(r) / ".idea" / ".name"
            if custom.exists():
                name = dotnet_strip(custom.read_bytes().decode("utf-8-sig", "replace"))
            self.by_name[name] = r
        self.refreshed = self.clock()

    def tick(self):
        if (self.clock() - self.refreshed).total_seconds() > 60:
            self.refresh()
        seen = CIDict()
        for t in self.titles():
            name = project_name(t)
            if name in self.by_name:
                seen[self.by_name[name]] = True
        changed = False
        for p in seen:
            if p not in self.open:
                changed = True
                self.log(f"opened {p}")
            self.open[p] = 0
        for p in list(self.open):
            if p in seen:
                continue
            self.open[p] += 1
            if self.open[p] < int(self.cfg.get("missesBeforeClose") or 0):
                continue
            del self.open[p]
            changed = True
            self.log(f"closed {p}")
            if Path(p).exists():
                self.launch(p, self.base)
        if changed:
            write_text(self.open_file, to_json(list(self.open)))

    def loop(self):
        self.log("started")
        while True:
            try:
                self.tick()
            except Exception as e:
                self.log(f"ERROR {e}")
            time.sleep(int(self.cfg.get("pollSeconds") or 3))
