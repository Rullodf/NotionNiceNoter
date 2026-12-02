"""IntelliJ watcher: starts a close run when a project is closed. Replaces Watch-IntelliJ.ps1.

Run by the Annota-Watcher scheduled task at logon. Only one watcher runs at a time, the PowerShell one included.
"""
import sys

from annota import watcher
from annota.runner import Mutex
from annota.util import write_log


def main():
    mutex = Mutex("Local\\Annota-Watcher")
    try:
        if not mutex.acquire(0):
            write_log("watcher: already running")
            return 0
        watcher.Watcher().loop()
    finally:
        mutex.close()


if __name__ == "__main__":
    sys.exit(main())
