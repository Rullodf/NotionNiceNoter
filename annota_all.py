"""Hourly round over every module and the shared library. Replaces Invoke-AnnotaAll.ps1.

Each repository runs in its own process, one after the other.
"""
import subprocess
import sys

from annota import config
from annota.util import BASE
from annota.watcher import CREATE_NO_WINDOW


def main():
    cfg = config.load(BASE)
    repos = [str(r) for r in config.module_repos(cfg)] + ([cfg["libPath"]] if cfg.get("libPath") else [])
    for r in repos:
        subprocess.run([sys.executable, str(BASE / "annota_run.py"), r, "--trigger", "hourly"], cwd=str(BASE),
                       creationflags=CREATE_NO_WINDOW,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
