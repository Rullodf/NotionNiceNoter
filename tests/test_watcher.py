"""IntelliJ watcher: which titles open a project and when a close run starts. No real windows or runs."""
import json
import unittest
from datetime import datetime, timedelta

from annota import watcher
from tests.helpers import tempdir


class TitleTest(unittest.TestCase):
    def test_project_name(self):
        self.assertEqual(watcher.project_name("api-x [C:\\work\\api-x] \u2013 A.java"), "api-x")
        self.assertEqual(watcher.project_name("api-x \u2013 A.java"), "api-x")
        self.assertEqual(watcher.project_name("Welcome to IntelliJ IDEA"), "Welcome to IntelliJ IDEA")

    def test_own_process_listed(self):
        import os
        self.assertIn(os.getpid(), watcher.process_ids("python.exe") + watcher.process_ids("pythonw.exe"))


class WatcherTest(unittest.TestCase):
    def setUp(self):
        T = self.T = tempdir(self)
        self.base = T / "annota"
        (self.base / "state").mkdir(parents=True)
        root = T / "root"
        for name in ("api-a", "api-b"):
            (root / name / ".git").mkdir(parents=True)
        (root / "api-b" / ".idea").mkdir()
        (root / "api-b" / ".idea" / ".name").write_text("Custom B\n", encoding="utf-8")
        self.a, self.b = str(root / "api-a"), str(root / "api-b")
        (self.base / "config.json").write_text(json.dumps({"root": str(root), "modulePattern": "api-*", "libPath": "",
                                                           "missesBeforeClose": 2, "pollSeconds": 3}), encoding="utf-8")
        self.titles, self.launched, self.now = [], [], datetime(2026, 1, 1)

    def make(self):
        return watcher.Watcher(self.base, titles=lambda: self.titles, launch=lambda p, b: self.launched.append(p), clock=lambda: self.now)

    def open_list(self):
        return json.loads((self.base / "state" / "open-projects.json").read_text(encoding="utf-8"))

    def test_close_after_misses(self):
        w = self.make()
        self.titles = ["api-a \u2013 X.java", "Custom B [C:\\x] \u2013 Y.java", "other \u2013 Z.java"]
        w.tick()
        self.assertEqual(sorted(self.open_list()), sorted([self.a, self.b]))
        self.titles = ["Custom B \u2013 Y.java"]
        w.tick()
        self.assertEqual(self.launched, [])
        w.tick()
        self.assertEqual(self.launched, [self.a])
        self.assertEqual(self.open_list(), [self.b])

    def test_reopened_resets_misses(self):
        w = self.make()
        self.titles = ["api-a \u2013 X.java"]
        w.tick()
        self.titles = []
        w.tick()
        self.titles = ["api-a \u2013 X.java"]
        w.tick()
        self.titles = []
        w.tick()
        self.assertEqual(self.launched, [])

    def test_open_at_shutdown_still_closed(self):
        (self.base / "state" / "open-projects.json").write_text(json.dumps([self.a]), encoding="utf-8")
        w = self.make()
        w.tick()
        w.tick()
        self.assertEqual(self.launched, [self.a])

    def test_missing_repository_not_run(self):
        gone = str(self.T / "gone")
        (self.base / "state" / "open-projects.json").write_text(json.dumps([gone]), encoding="utf-8")
        w = self.make()
        w.tick()
        w.tick()
        self.assertEqual(self.launched, [])
        self.assertEqual(self.open_list(), [])

    def test_names_refreshed_every_minute(self):
        w = self.make()
        w.tick()
        (self.T / "root" / "api-c" / ".git").mkdir(parents=True)
        self.titles = ["api-c \u2013 X.java"]
        w.tick()
        self.assertNotIn(str(self.T / "root" / "api-c"), w.open)
        self.now += timedelta(seconds=61)
        w.tick()
        self.assertIn(str(self.T / "root" / "api-c"), w.open)


if __name__ == "__main__":
    unittest.main()
