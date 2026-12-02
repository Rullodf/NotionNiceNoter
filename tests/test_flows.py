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


if __name__ == "__main__":
    unittest.main()
