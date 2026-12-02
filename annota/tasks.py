"""Scheduled tasks for the current user, without admin rights. Port of Install-Annota.ps1.

Annota-Hourly: the hourly round, Mon-Fri at 9..18. Annota-Watcher: the IntelliJ watcher, at logon,
restarted if it fails. Both run pythonw.exe, so no window opens.
"""
import os
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from .util import BASE, write_log
from .watcher import python_gui

HOURLY, WATCHER = "Annota-Hourly", "Annota-Watcher"
DAYS = "".join(f"<{d} />" for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"))


def current_user():
    return f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".lstrip("\\")


def task_xml(script, triggers, settings, user, base=BASE, python=None):
    """Task definition as schtasks /XML reads it."""
    python = python or python_gui()
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
{settings}
  </Settings>
  <Triggers>
{triggers}
  </Triggers>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(python)}</Command>
      <Arguments>{escape(f'"{Path(base) / script}"')}</Arguments>
      <WorkingDirectory>{escape(str(base))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def hourly_xml(user, base=BASE, python=None, today=None):
    today = today or date.today()
    triggers = "\n".join(
        f"    <CalendarTrigger><StartBoundary>{today:%Y-%m-%d}T{h:02d}:00:00</StartBoundary>"
        f"<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek>{DAYS}</DaysOfWeek></ScheduleByWeek></CalendarTrigger>"
        for h in range(9, 19))
    return task_xml("annota_all.py", triggers, "    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>", user, base, python)


def watcher_xml(user, base=BASE, python=None):
    triggers = f"    <LogonTrigger><UserId>{escape(user)}</UserId></LogonTrigger>"
    settings = ("    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\n"
                "    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>")
    return task_xml("annota_watch.py", triggers, settings, user, base, python)


def schtasks(*args):
    return subprocess.run(["schtasks.exe", *args], capture_output=True, text=True, errors="replace")


def create(name, xml):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / f"{name}.xml"
        f.write_text(xml, encoding="utf-16")
        done = schtasks("/Create", "/TN", name, "/XML", str(f), "/F")
    if done.returncode:
        raise RuntimeError(f"{name} not registered: {(done.stderr or done.stdout).strip()}")


def stop_watcher(base=BASE):
    """Stops the PowerShell or the Python watcher of this folder; returns their process ids.

    schtasks /End only ends conhost.exe of the PowerShell watcher, not the powershell.exe it started."""
    scripts = [str(Path(base) / n).replace("'", "''") for n in ("Watch-IntelliJ.ps1", "annota_watch.py")]
    match = " -or ".join(f"$_.CommandLine.Contains('{s}')" for s in scripts)
    command = ("Get-CimInstance Win32_Process -Filter \"Name='powershell.exe' or Name='python.exe' or Name='pythonw.exe'\" | "
               f"Where-Object {{ $_.ProcessId -ne $PID -and $_.CommandLine -and ({match}) }} | "
               "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }")
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                          capture_output=True, text=True, errors="replace")
    return done.stdout.split()


def register(base=BASE):
    """Replaces both tasks and restarts the watcher, so the new one takes over from any old one."""
    user = current_user()
    create(HOURLY, hourly_xml(user, base))
    # The running watcher holds the mutex: end it, or the new one would only log "already running".
    schtasks("/End", "/TN", WATCHER)
    stop_watcher(base)
    create(WATCHER, watcher_xml(user, base))
    done = schtasks("/Run", "/TN", WATCHER)
    if done.returncode:
        raise RuntimeError(f"{WATCHER} not started: {(done.stderr or done.stdout).strip()}")
    write_log("installed", base)
