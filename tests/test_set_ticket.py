"""set_ticket.py writes the same tickets.json as Set-Ticket.ps1 did and rejects the same input."""
import json
import shutil
import subprocess
import sys
import unittest

import set_ticket

from tests.helpers import REPO, git, powershell, sandbox_git, tempdir
from tests.test_flows import azure_function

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


    def test_azure_function_goes_to_its_flow(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        repo = tmp / "root" / "api-az"
        java = repo / "src" / "main" / "java" / "Functions.java"
        java.parent.mkdir(parents=True)
        git(repo, "init", "-q")
        java.write_text("class Functions {" + azure_function("ERP_5_Inv_Scheduler", "TimerTrigger") + azure_function("ERP_5_Inv_Manually", "HttpTrigger")
                        + azure_function("ERP_5_6_Inv_JMS", "TimerTrigger") + "}\n", encoding="ascii")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "functions")
        base = tmp / "base"
        base.mkdir()
        (base / "config.json").write_text(json.dumps({"root": str(tmp / "root"), "modulePattern": "api-*"}), encoding="ascii")
        self.assertEqual(set_ticket.set_ticket("api-az", "ERP_5_Inv_Manually", "ABC-1", base), "api-az / ERP_5_Inv: ABC-1")
        with self.assertRaisesRegex(ValueError, "several flows: ERP_5_Inv, ERP_6_Inv"):
            set_ticket.set_ticket("api-az", "ERP_5_6_Inv_JMS", "ABC-2", base)
        self.assertEqual(set_ticket.set_ticket("api-az", "ERP_6_Inv", "ABC-3", base), "api-az / ERP_6_Inv: ABC-3")


if __name__ == "__main__":
    unittest.main()
