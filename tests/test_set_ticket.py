"""set_ticket.py writes the same tickets.json as Set-Ticket.ps1 did and rejects the same input."""
import json
import shutil
import subprocess
import sys
import unittest

from tests.helpers import REPO, powershell, tempdir

STEPS = [("api-x", "F1_Manually", "https://jira.example.com/browse/abc-80?x=1"),
         ("api-x", "F2_Scheduler", "ABC-1, xyz-2 ABC-1"),
         ("api-y", " F3 ", "Q-9"),
         ("api-x", "F1", "ABC-80,XYZ-1"),
         ("api-x", "F4", "pippo"),
         ("other", "F5", "ABC-1"),
         ("api-x", "_Manually", "ABC-1")]


def make_base(tmp, name):
    base = tmp / name
    base.mkdir()
    (base / "config.json").write_text(json.dumps({"modulePattern": "api-*"}), encoding="ascii")
    return base


class SetTicketTest(unittest.TestCase):
    def test_same_as_powershell(self):
        expected = powershell("set_ticket")
        py = make_base(tempdir(self), "py")
        shutil.copy(REPO / "set_ticket.py", py)
        shutil.copytree(REPO / "annota", py / "annota", ignore=shutil.ignore_patterns("__pycache__"))
        accepted = []
        for module, flow, ticket in STEPS:
            b = subprocess.run([sys.executable, str(py / "set_ticket.py"), "--module", module, "--flow", flow, "--ticket", ticket],
                               capture_output=True)
            accepted.append(b.returncode == 0)
        self.assertEqual(accepted, expected["accepted"])
        self.assertEqual((py / "tickets.json").read_bytes(), expected["tickets"].encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
