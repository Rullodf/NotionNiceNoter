"""Removes the scheduled tasks and stops the watcher; optionally the installed skill and the local data.

Standard library only. Notion pages are never touched.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS = ("Annota-Hourly", "Annota-Watcher")
DATA = ("config.json", "config.json.bak", "flows.json", "tickets.json", "state", "state-backup", "logs", "out", "run")


def ask_yes_no(label, default):
    while True:
        answer = input(f"{label} ({'Y/n' if default else 'y/N'}): ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes", "s", "si"):
            return True
        if answer in ("n", "no"):
            return False


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace")


def remove_tasks():
    """Only tasks that run scripts of this folder: an installation elsewhere is left alone."""
    for name in TASKS:
        xml = run("schtasks.exe", "/Query", "/TN", name, "/XML")
        if xml.returncode:
            print(f"  {name}: not installed")
        elif str(BASE).lower() not in xml.stdout.lower():
            print(f"  {name}: belongs to another folder, left alone")
        else:
            run("schtasks.exe", "/End", "/TN", name)
            done = run("schtasks.exe", "/Delete", "/TN", name, "/F")
            print(f"  {name}: {'removed' if done.returncode == 0 else 'NOT removed: ' + done.stderr.strip()}")


def stop_watcher():
    """The PowerShell or the Python watcher of this folder, whoever started it."""
    scripts = [str(BASE / n).replace("'", "''") for n in ("Watch-IntelliJ.ps1", "annota_watch.py")]
    match = " -or ".join(f"$_.CommandLine.Contains('{s}')" for s in scripts)
    command = ("Get-CimInstance Win32_Process -Filter \"Name='powershell.exe' or Name='python.exe' or Name='pythonw.exe'\" | "
               f"Where-Object {{ $_.CommandLine -and ({match}) }} | "
               "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }")
    stopped = run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command).stdout.split()
    print(f"  watcher: {'stopped' if stopped else 'not running'}")


def remove_skill():
    name = "annota"
    config = BASE / "config.json"
    if config.exists():
        name = json.loads(config.read_text(encoding="utf-8-sig")).get("skill") or name
    folder = Path.home() / ".claude" / "skills" / name
    if not folder.exists():
        print("  skill: not installed")
    elif ask_yes_no(f"Remove the installed skill ({folder})?", False):
        shutil.rmtree(folder)
        print("  skill: removed")


def remove_data():
    present = [BASE / n for n in DATA if (BASE / n).exists()]
    if not present:
        return
    print("  Local data: configuration, linked tickets, state, logs and previews.")
    if ask_yes_no("Delete it? It cannot be recovered", False):
        for path in present:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        print("  local data: deleted")


def main():
    if sys.platform != "win32":
        sys.exit("Windows is required")
    if not sys.stdin.isatty():
        # Piped answers may start with a BOM, which would spoil the first one.
        sys.stdin.reconfigure(encoding="utf-8-sig")
    print("Notion pages and the scripts in this folder are kept.")
    if not ask_yes_no("Stop the annotations and remove the scheduled tasks?", True):
        sys.exit("Nothing changed.")
    remove_tasks()
    stop_watcher()
    remove_skill()
    remove_data()
    print("Done.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInterrupted.")
