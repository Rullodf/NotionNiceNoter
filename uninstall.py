"""Removes the scheduled tasks and stops the watcher; optionally the installed skill and the local data.

Standard library only. Notion pages are never touched.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from annota import tasks, ui
from annota.ui import ask_yes_no

BASE = Path(__file__).resolve().parent
TASKS = ("Annota-Hourly", "Annota-Watcher")
DATA = ("config.json", "config.json.bak", "flows.json", "tickets.json", "state", "state-backup", "logs", "out", "run")


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace")


def remove_tasks():
    """Only tasks that run scripts of this folder: an installation elsewhere is left alone."""
    for name in TASKS:
        xml = run("schtasks.exe", "/Query", "/TN", name, "/XML")
        if xml.returncode:
            ui.info(f"{name}: non installata")
        elif str(BASE).lower() not in xml.stdout.lower():
            ui.info(f"{name}: appartiene a un'altra cartella, la lascio")
        else:
            run("schtasks.exe", "/End", "/TN", name)
            done = run("schtasks.exe", "/Delete", "/TN", name, "/F")
            if done.returncode == 0:
                ui.ok(f"{name}: rimossa")
            else:
                ui.warn(f"{name}: NON rimossa: {done.stderr.strip()}")


def stop_watcher():
    stopped = tasks.stop_watcher(BASE)
    ui.ok("watcher fermato") if stopped else ui.info("watcher: non era attivo")


def remove_skill():
    name = "annota"
    config = BASE / "config.json"
    if config.exists():
        name = json.loads(config.read_text(encoding="utf-8-sig")).get("skill") or name
    folder = Path.home() / ".claude" / "skills" / name
    if not folder.exists():
        ui.info("skill: non installata")
    elif ask_yes_no(f"Tolgo la skill installata ({folder})?", False):
        shutil.rmtree(folder)
        ui.ok("skill rimossa")


def remove_data():
    present = [BASE / n for n in DATA if (BASE / n).exists()]
    if not present:
        return
    ui.info("Dati locali: configurazione, ticket collegati, stato, log e anteprime.")
    if ask_yes_no("Li cancello? Non si possono recuperare", False):
        for path in present:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        ui.ok("dati locali cancellati")


def main():
    ui.setup()
    if sys.platform != "win32":
        sys.exit("Serve Windows.")
    ui.banner("annota · disinstallazione")
    ui.info("Le pagine Notion e gli script di questa cartella restano.")
    if not ask_yes_no("Fermo le annotazioni e tolgo le attività pianificate?", True):
        sys.exit("Nessuna modifica.")
    remove_tasks()
    stop_watcher()
    remove_skill()
    remove_data()
    ui.done("")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInterrotto.")
