"""Definitions of the scheduled tasks, as the PowerShell installer made them. Nothing is registered here."""
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from annota import tasks

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
BASE = Path(r"C:\Users\me\.claude\annota")
PY = r"C:\Python\pythonw.exe"


def parse(xml):
    return ET.fromstring(xml.split("?>", 1)[1])


class TasksTest(unittest.TestCase):
    def test_hourly(self):
        t = parse(tasks.hourly_xml("PC\\me", BASE, PY, date(2026, 1, 5)))
        starts = [e.text for e in t.findall(".//t:CalendarTrigger/t:StartBoundary", NS)]
        self.assertEqual(starts, [f"2026-01-05T{h:02d}:00:00" for h in range(9, 19)])
        days = [d.tag.split("}")[1] for d in t.find(".//t:DaysOfWeek", NS)]
        self.assertEqual(days, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])
        self.assertEqual(t.find(".//t:ExecutionTimeLimit", NS).text, "PT2H")
        self.assertEqual(t.find(".//t:MultipleInstancesPolicy", NS).text, "IgnoreNew")
        self.assertEqual(t.find(".//t:DisallowStartIfOnBatteries", NS).text, "false")
        self.assertEqual(t.find(".//t:Command", NS).text, PY)
        self.assertEqual(t.find(".//t:Arguments", NS).text, f'"{BASE}\\annota_all.py"')
        self.assertEqual(t.find(".//t:RunLevel", NS).text, "LeastPrivilege")

    def test_watcher(self):
        t = parse(tasks.watcher_xml("PC\\me & co", BASE, PY))
        self.assertEqual(t.find(".//t:LogonTrigger/t:UserId", NS).text, "PC\\me & co")
        self.assertEqual(t.find(".//t:ExecutionTimeLimit", NS).text, "PT0S")
        self.assertEqual(t.find(".//t:RestartOnFailure/t:Count", NS).text, "999")
        self.assertEqual(t.find(".//t:RestartOnFailure/t:Interval", NS).text, "PT1M")
        self.assertEqual(t.find(".//t:Arguments", NS).text, f'"{BASE}\\annota_watch.py"')
        # uninstall.py recognizes its own tasks by the folder in the definition.
        self.assertIn(str(BASE).lower(), tasks.watcher_xml("me", BASE, PY).lower())

    def test_stop_watcher(self):
        """Only the watcher of this folder is stopped, whatever started it."""
        import subprocess
        import sys
        from tests.helpers import tempdir
        tmp = tempdir(self)
        mine, other = tmp / "mine", tmp / "other"
        procs = []
        for folder in (mine, other):
            folder.mkdir()
            (folder / "annota_watch.py").write_text("import time\ntime.sleep(60)\n", encoding="ascii")
            procs.append(subprocess.Popen([sys.executable, str(folder / "annota_watch.py")]))
        try:
            import time
            time.sleep(1)
            self.assertEqual(tasks.stop_watcher(mine), [str(procs[0].pid)])
            self.assertIsNotNone(procs[0].wait(10))
            self.assertIsNone(procs[1].poll())
        finally:
            for p in procs:
                p.kill()
                p.wait()

    def test_runs_without_console(self):
        self.assertTrue(tasks.python_gui().lower().endswith("pythonw.exe"))


if __name__ == "__main__":
    unittest.main()
