"""Guided setup and uninstall, with the answers on stdin, ported from the tests of the PowerShell version.

Safety net: in the sandbox annota/tasks.py is replaced, so no real scheduled task can be registered.
The real tasks point to another folder and must survive the uninstall.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

from tests.helpers import REPO, tempdir

ID = "0123456789abcdef0123456789abcdef"


def real_tasks():
    out = subprocess.run(["schtasks.exe", "/Query", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace").stdout
    return sorted(l for l in out.splitlines() if "Annota-" in l)


class InstallTest(unittest.TestCase):
    def setUp(self):
        T = self.T = tempdir(self)
        self.base = T / "annota"
        shutil.copytree(REPO / "annota", self.base / "annota", ignore=shutil.ignore_patterns("__pycache__"))
        with open(self.base / "annota" / "tasks.py", "a", encoding="ascii") as f:
            f.write("\n\ndef register(base=None):\n    raise RuntimeError('not in the sandbox')\n")
        for f in ("install.py", "uninstall.py", "annota_run.py", "template.md"):
            shutil.copy(REPO / f, self.base)
        (self.base / "skill").mkdir()
        shutil.copy(REPO / "skill" / "SKILL.md", self.base / "skill")
        (T / "root").mkdir()
        self.prof = T / "prof"
        (self.prof / ".local" / "bin").mkdir(parents=True)
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "where.exe"), self.prof / ".local" / "bin" / "claude.exe")
        (self.prof / ".claude" / "skills" / "annota").mkdir(parents=True)
        self.skill = self.prof / ".claude" / "skills" / "annota" / "SKILL.md"
        self.skill.write_text("x\n", encoding="ascii")
        self.out = ""

    def setup_run(self, answers, script="install.py"):
        env = dict(os.environ, USERPROFILE=str(self.prof))
        p = subprocess.run([sys.executable, "-B", str(self.base / script)], input="\n".join(answers) + "\n", capture_output=True,
                           text=True, encoding="utf-8", errors="replace", env=env, timeout=60)
        self.out = p.stdout + p.stderr
        return p.returncode

    def cfg(self):
        return json.loads((self.base / "config.json").read_text(encoding="utf-8-sig"))

    def test_setup_and_uninstall(self):
        T, base = self.T, self.base
        # Invalid folder, page and answer first: each must be asked again. No scheduled tasks are registered.
        code = self.setup_run([str(T / "missing"), str(T / "root"), "", "", "no page here", f"https://www.notion.so/My-page-{ID}?v=1",
                               "", "", "https://jira.example.com/", "y", "y", "n", "n"])
        k = self.cfg()
        self.assertEqual(code, 0, self.out)
        self.assertEqual((k["root"], k["dryRun"], k["libPath"], k["fluxPath"]), (str(T / "root"), True, "", ""))
        self.assertEqual(k["notionParentPage"], "01234567-89ab-cdef-0123-456789abcdef")
        self.assertEqual(k["jiraBrowseUrl"], "https://jira.example.com/browse/")
        self.assertIsInstance(k["fluxOverlays"]["dev"], list)
        self.assertEqual(len(k["sharedBranches"]["dev"]), 2)
        self.assertTrue((base / "flows.json").exists())
        self.assertIn("This folder does not exist", self.out)

        self.skill.write_text("mine\n", encoding="ascii")
        k["maxDiffChars"] = 5
        (base / "config.json").write_text(json.dumps(k), encoding="ascii")
        flux = T / "flux"
        (flux / ".git").mkdir(parents=True)
        code = self.setup_run(["", "", "", "", str(flux), "", "", "", "n", "y", "n", "n"])
        k = self.cfg()
        self.assertEqual(code, 0, self.out)
        self.assertEqual((k["maxDiffChars"], k["root"], k["jiraBrowseUrl"]), (5, str(T / "root"), "https://jira.example.com/browse/"))
        self.assertEqual((k["fluxPath"], k["dryRun"]), (str(flux), False))
        self.assertEqual(self.skill.read_text(encoding="ascii").strip(), "mine")

        code = self.setup_run(["", "", "", "", "-", "", "", "", "y", "y", "n"])
        self.assertEqual(self.cfg()["fluxPath"], "")
        self.assertEqual((self.skill.parent / "SKILL.md.bak").read_text(encoding="ascii").strip(), "mine")
        self.assertTrue(self.skill.read_text(encoding="utf-8").startswith("---"))

        before = (base / "config.json").read_bytes()
        code = self.setup_run(["", "other-*", "", "", "", "", "", "y", "n"])
        self.assertEqual(code, 1)
        self.assertEqual((base / "config.json").read_bytes(), before)

        # Registering goes through annota/tasks.py: in the sandbox it fails, and says so.
        code = self.setup_run(["", "", "", "", "", "", "", "", "y", "y"])
        self.assertEqual(code, 1)
        self.assertIn("not in the sandbox", self.out)

        tasks_before = real_tasks()
        self.assertEqual(self.setup_run(["n"], "uninstall.py"), 1)
        self.assertTrue((base / "config.json").exists() and self.skill.exists())
        self.assertEqual(self.setup_run(["", "n", "n"], "uninstall.py"), 0, self.out)
        self.assertTrue((base / "config.json").exists() and self.skill.exists())
        self.assertEqual(real_tasks(), tasks_before)
        self.assertEqual(self.setup_run(["y", "y", "y"], "uninstall.py"), 0, self.out)
        self.assertFalse((self.prof / ".claude" / "skills" / "annota").exists())
        self.assertFalse((base / "config.json").exists() or (base / "state").exists())
        self.assertTrue((base / "annota_run.py").exists())


if __name__ == "__main__":
    unittest.main()
