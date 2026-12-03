"""Flows of the fixture repositories. Expected values are those of the PowerShell version in tests/fixtures/payloads."""
import json
import unittest

from annota import gitio
from annota.flows import FlowScan
from annota.util import CIDict
from tests.helpers import clone, git, sandbox_git, tempdir

CFG = {"sharedBranches": {"dev": ["dev", "develop"], "preprod": ["preprod"], "release": ["release"]},
       "ignoredBranches": ["main", "master"], "maxFlowsPerFile": 3}
FLOW_MAP = json.loads('{"api-x":{"flows":[{"name":"F4","branches":["feature/legacy"]}]}}', object_pairs_hook=CIDict)
TOUCHED = ["refs/heads/feature/a", "refs/heads/feature/c", "refs/heads/feature/hub", "refs/heads/feature/legacy",
           "refs/remotes/origin/feature/b"]
# Subject, branch, flows (x-backfill.md).
EXPECTED = [
    ("Initial flows", "dev", ["F1", "F2", "F3", "F4"]),
    ("F1: retry on SOAP fault", "dev", ["F1"]),
    ("F2: new cron", "feature/b", ["F2"]),
    ("SOAP endpoint v2", "feature/b", ["F1", "F2"]),
    ("F2: skip holidays", "feature/b", ["F2"]),
    ("Feature b (squash)", "dev", ["F2", "F1"]),
    ("Docs", "dev", ["Da classificare"]),
    ("F3: new mapping", "feature/c", ["F3"]),
    ("F3 notes", "feature/c", ["F3"]),
    ("Legacy export notes", "feature/legacy", ["F4"]),
    ("Shared helper", "feature/hub", ["Da classificare"]),
    ("F1: local tweak", "feature/a", ["F1"]),
]


def files_of(repo, sha):
    return gitio.lines(repo.path, ["show", "--format=", "--name-only", sha])


class FixtureFlowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempdir(cls)
        sandbox_git(cls.tmp)
        cls.path = clone("api-x", cls.tmp / "api-x")
        git(cls.path, "checkout", "-q", "feature/c")

    @classmethod
    def addCleanup(cls, *args):
        cls.addClassCleanup(*args)

    def scan(self, **cfg):
        repo = gitio.Repo(self.path, CIDict(CFG, **cfg))
        s = FlowScan(repo, FLOW_MAP)
        s.find(TOUCHED + repo.shared_refs)
        return repo, s

    def commit(self, repo, subject):
        return next(c for c in repo.commits(list(repo.tips.values())) if c["subject"] == subject)

    def test_flows_found(self):
        repo, s = self.scan()
        self.assertEqual([f.name for f in s.flows], ["F1", "F2", "F3", "F4"])
        self.assertEqual(dict(s.platforms), {n: "AKS" for n in ("F1", "F2", "F3", "F4")})
        f1 = s.flows[0]
        # Through the interface to its implementation, and to the SOAP client; not to the shared helper.
        self.assertIn("/src/main/java/service/impl/F1ServiceImpl.java", f1.paths)
        self.assertIn("/src/main/java/shared/SoapClient.java", f1.paths)
        self.assertFalse(any("CommonUtil" in p for f in s.flows for p in f.paths))
        self.assertEqual(s.flows[3].branches, ["feature/legacy"])

    def test_flow_of_each_commit(self):
        repo, s = self.scan()
        for subject, branch, want in EXPECTED:
            c = self.commit(repo, subject)
            self.assertEqual(s.flow_names(files_of(repo, c["sha"]), branch, c["sha"]), want, subject)

    def test_more_flows_per_file(self):
        repo, s = self.scan(maxFlowsPerFile=4)
        c = self.commit(repo, "Shared helper")
        self.assertEqual(s.flow_names(files_of(repo, c["sha"]), "feature/hub", c["sha"]), ["F1", "F2", "F3", "F4"])

    def test_keys(self):
        repo, s = self.scan()
        self.assertEqual(s.key_flows("soap.client.url"), ["F1", "F2"])
        self.assertEqual(s.key_flows("SOAP.Client.URL.extra"), ["F1", "F2"])
        self.assertEqual(s.key_flows("f2.job.cron"), ["F2"])
        self.assertEqual(s.key_flows("server.port"), [])
        c = self.commit(repo, "Feature b (squash)")
        self.assertEqual(s.config_keys(c["sha"], "src/main/resources/application.yml"), ["soap.client.url", "f2.job.cron"])

    def test_branch_flows(self):
        repo, s = self.scan()
        self.assertEqual(s.branch_flows("feature/c"), ["F3"])
        self.assertEqual(s.branch_flows("dev"), [])
        self.assertEqual(s.branch_flows("missing"), [])

    def test_uncommitted_flow(self):
        tmp = tempdir(self)
        path = clone("api-x", tmp / "api-x")
        new = path / "src/main/java/flow/f5/F5Job.java"
        new.parent.mkdir(parents=True)
        new.write_bytes(b'\xef\xbb\xbf@LogFlow(flowId = "F5_Manually")\nclass F5Job { SoapClient c; }\n')
        repo = gitio.Repo(path, CIDict(CFG))
        s = FlowScan(repo, FLOW_MAP)
        flows = {f.name: f for f in s.find(["refs/remotes/origin/dev"], worktree=True)}
        self.assertEqual(flows["F5"].paths, ["/flow/f5/", "/src/main/java/flow/f5/F5Job.java", "/src/main/java/shared/SoapClient.java"])


class AzureFlowsTest(unittest.TestCase):
    def test_function_names(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        path = clone("api-az", tmp / "api-az")
        repo = gitio.Repo(path, CIDict(CFG))
        s = FlowScan(repo)
        flows = {f.name: f for f in s.find(["refs/heads/feature/inv"] + repo.shared_refs)}
        self.assertEqual(list(flows), ["ERP_5_Edi", "INV_6_Invoices"])
        self.assertEqual(s.platforms["erp_5_edi"], "Azure Functions")
        self.assertEqual(flows["ERP_5_Edi"].paths[0], "/ERP_5_")
        self.assertIn("/src/main/java/util/EdiUtil.java", flows["ERP_5_Edi"].paths)
        c = next(c for c in repo.commits(list(repo.tips.values())) if c["subject"] == "EDI: new dev host")
        self.assertEqual(s.flow_names(files_of(repo, c["sha"]), "dev", c["sha"]), ["ERP_5_Edi"])
        c = next(c for c in repo.commits(list(repo.tips.values())) if c["subject"] == "Swagger for pre")
        self.assertEqual(s.flow_names(files_of(repo, c["sha"]), "preprod", c["sha"]), ["Da classificare"])


class GraphTest(unittest.TestCase):
    def test_flow_files(self):
        repo = type("R", (), {"cfg": {"maxFlowsPerFile": 2}, "path": ".", "module": "m"})()
        s = FlowScan(repo)
        sources = CIDict({
            "a/A.java": "class A { Svc s; /* Hidden */ }\n// Hidden\nimport static x.Static.y;",
            "b/B.java": "class B { Svc s; A notCrossed; }",
            "c/C.java": "class C { Svc s; }",
            "s/Svc.java": "interface Svc { }",
            "s/SvcImpl.java": "class SvcImpl implements Svc, Other<T> { Hidden h; }",
            "s/Hidden.java": "class Hidden { }",
            "s/Static.java": "class Static { }",
        })
        roots = CIDict(A=["a/A.java"], B=["b/B.java"], C=["c/C.java"])
        res = s.flow_files(sources, roots)
        # Svc and its implementation are reached by 3 flows (> 2): infrastructure, so none gets them.
        self.assertEqual(res["A"], ["a/A.java"])
        self.assertEqual(res["B"], ["b/B.java"])
        res = s.flow_files(sources, CIDict(A=["a/A.java"]))
        self.assertEqual(res["A"], ["a/A.java", "s/Svc.java", "s/SvcImpl.java", "s/Hidden.java"])

    def test_yaml_key(self):
        lines = ["a:", "  b:", "    c: 1", "  - d: 2", "e:", "  f: 3"]
        self.assertEqual([FlowScan.yaml_key(lines, i) for i in range(-1, 6)], ["", "a", "a.b", "a.b.c", "a.d", "e", "e.f"])



def azure_function(name, trigger):
    return f"""
    @FunctionName("{name}")
    public void run(@{trigger}(name = "x") String x, final ExecutionContext context) {{ }}
"""


class AzureGroupsTest(unittest.TestCase):
    """Azure Functions with the same number are one flow, named after the function with the strongest trigger."""

    def setUp(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        self.repo_dir = tmp / "api-az"
        self.repo_dir.mkdir()
        git(self.repo_dir, "init", "-q")

    def scan(self, functions):
        java = self.repo_dir / "src" / "main" / "java" / "Functions.java"
        java.parent.mkdir(parents=True, exist_ok=True)
        java.write_text("class Functions {" + "".join(azure_function(n, t) for n, t in functions) + "}\n", encoding="ascii")
        git(self.repo_dir, "add", "-A")
        git(self.repo_dir, "commit", "-q", "-m", "functions")
        s = FlowScan(gitio.Repo(self.repo_dir, CFG))
        flows = {f.name: f for f in s.find(["HEAD"])}
        return s, flows

    def test_same_number_is_one_flow(self):
        s, flows = self.scan([("ERP_5739_RET_Invoices_Manually", "HttpTrigger"),
                              ("ERP_5739_RET_Invoices_ServiceBus", "ServiceBusTopicTrigger"),
                              ("ERP_5739_RET_Invoices_Scheduler", "TimerTrigger"),
                              ("ERP_1042_RET_InventoryMovements", "HttpTrigger")])
        self.assertEqual(sorted(flows), ["ERP_1042_RET_InventoryMovements", "ERP_5739_RET_Invoices"])
        self.assertEqual(s.platforms["ERP_5739_RET_Invoices"], "Azure Functions")
        self.assertEqual(s.flow_names(["src/main/java/Functions.java"], "feature/x"),
                         ["ERP_5739_RET_Invoices", "ERP_1042_RET_InventoryMovements"])

    def test_trigger_priority_and_suffixes(self):
        # Scheduler, then JMS (a timer named JMS), then HTTP, then Service Bus; the number may be anywhere.
        cases = [([("Inv_77_Http", "HttpTrigger"), ("Inv_77_Jms", "TimerTrigger"), ("Inv_77_Sb", "ServiceBusQueueTrigger")], "Inv_77"),
                 ([("Http_88_A_Http", "HttpTrigger"), ("Sb_88_B_ServiceBus", "ServiceBusTopicTrigger")], "Http_88_A"),
                 ([("X_99_B_SB", "ServiceBusTopicTrigger"), ("X_99_A_SB", "ServiceBusTopicTrigger")], "X_99_A"),
                 ([("Pay_12_Sched_Scheduler", "TimerTrigger"), ("Pay_12_Jobs_JMS", "TimerTrigger")], "Pay_12_Sched")]
        for functions, expected in cases:
            with self.subTest(expected=expected):
                _, flows = self.scan(functions)
                self.assertEqual(list(flows), [expected])

    def test_numbers_attached_to_letters_do_not_count(self):
        _, flows = self.scan([("S4_5739_A_Scheduler", "TimerTrigger"), ("S4_5739_B_Http", "HttpTrigger"),
                              ("S4_100_C", "HttpTrigger"), ("Inv_7_Box_01_Scheduler", "TimerTrigger"),
                              ("Inv_7_Box_02_Scheduler", "TimerTrigger")])
        self.assertEqual(sorted(flows), ["Inv_7_Box_01", "S4_100_C", "S4_5739_A"])

    def test_function_of_two_flows(self):
        s, flows = self.scan([("ERP_431_5851_FIN_Wbs_JMS", "TimerTrigger"), ("ERP_431_FIN_Wbs_Sb_To_Tesi", "ServiceBusTopicTrigger"),
                              ("ERP_5851_FIN_Wbs_Sb_To_Ivalua", "ServiceBusTopicTrigger")])
        self.assertEqual(sorted(flows), ["ERP_431_FIN_Wbs", "ERP_5851_FIN_Wbs"])
        self.assertEqual(s.aliases["ERP_431_5851_FIN_Wbs_JMS"], ["ERP_431_FIN_Wbs", "ERP_5851_FIN_Wbs"])

    def test_same_names_on_a_stage_with_some_functions(self):
        s, _ = self.scan([("ERP_5739_RET_Invoices_Manually", "HttpTrigger"), ("ERP_5739_RET_Invoices_Scheduler", "TimerTrigger")])
        git(self.repo_dir, "branch", "release", "HEAD")
        java = self.repo_dir / "src" / "main" / "java" / "Functions.java"
        java.write_text("class Functions {" + azure_function("ERP_5739_RET_Invoices_Manually", "HttpTrigger") + "}\n", encoding="ascii")
        git(self.repo_dir, "commit", "-q", "-am", "only manual")
        self.assertEqual([f.name for f in s.find(["HEAD"], names_only=True)], ["ERP_5739_RET_Invoices"])



class SharedFilesTest(unittest.TestCase):
    """Subclasses of a common base and files shared on another branch (api-report, 2026-12-03)."""

    def setUp(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        self.repo_dir = tmp / "api-az"
        self.repo_dir.mkdir()
        git(self.repo_dir, "init", "-q")

    def write(self, files):
        for name, body in files.items():
            f = self.repo_dir / "src" / "main" / "java" / f"{name}.java"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body, encoding="ascii")
        git(self.repo_dir, "add", "-A")
        git(self.repo_dir, "commit", "-q", "-m", "code")

    @staticmethod
    def flow(n, uses=""):
        return {f"F{n}Function": f'class F{n}Function {{ F{n} f; @FunctionName("ERP_{n}_F{n}") public void run(@TimerTrigger(name = "t") String t) {{ }} }}',
                f"F{n}": f"class F{n} extends Base {{ {uses} }}"}

    def scan(self, refs):
        s = FlowScan(gitio.Repo(self.repo_dir, CFG))
        s.find(refs)
        return s

    def test_base_class_does_not_join_its_subclasses(self):
        files = {"Base": "abstract class Base { }"}
        for n in range(1, 5):
            files.update(self.flow(n))
        self.write(files)
        s = self.scan(["HEAD"])
        self.assertEqual(s.flow_names(["src/main/java/F1.java"], ""), ["ERP_1_F1"])
        self.assertEqual(s.flow_names(["src/main/java/Base.java"], ""), ["Da classificare"])

    def test_shared_on_one_branch_is_shared(self):
        files = {"Base": "abstract class Base { }", "Util": "class Util { }"}
        for n in range(1, 4):
            files.update(self.flow(n, "Util u;"))
        self.write(files)
        git(self.repo_dir, "branch", "release")
        files = {}
        for n in range(4, 6):
            files.update(self.flow(n, "Util u;"))
        self.write(files)
        s = self.scan(["HEAD", "release"])
        self.assertEqual(s.flow_names(["src/main/java/Util.java"], ""), ["Da classificare"])
        self.assertEqual(s.flow_names(["src/main/java/F5.java"], ""), ["ERP_5_F5"])


if __name__ == "__main__":
    unittest.main()
