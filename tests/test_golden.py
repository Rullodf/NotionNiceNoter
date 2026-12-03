"""The Python version must write the same payloads as the PowerShell one: tests/fixtures/payloads, recorded
with the PowerShell version. Each case of scenarios.json is set up the same way and compared byte for byte."""
import json
import re
import shutil
import unittest
from datetime import datetime
from pathlib import Path

from annota import runner
from annota.util import md5_hex
from tests.helpers import REPO, clone, git, sandbox_git, tempdir

FIXTURES = REPO / "tests" / "fixtures"


def config(case_dir, tmp):
    return {"dryRun": False, "root": str(case_dir), "modulePattern": "api-*", "libPath": str(case_dir / "lib"), "model": "stub",
            "skill": "annota", "notionParentPage": "00000000-0000-0000-0000-000000000000", "fluxPath": str(tmp / "fluxcd"),
            "fluxRef": "origin/main", "appConfigPath": str(tmp / "common"), "appConfigRef": "origin/main",
            "fluxOverlays": {"dev": ["dev"], "preprod": ["pre", "preprod"], "release": ["prod"]},
            "jiraBrowseUrl": "https://jira.example.com/browse/",
            "sharedBranches": {"dev": ["dev", "develop"], "preprod": ["preprod"], "release": ["release"]},
            "ignoredBranches": ["main", "master"], "claudeTimeoutSeconds": 60, "maxDiffChars": 120000,
            "maxSourceChars": 80000, "maxTranscriptChars": 20000}


def prepare(case, tmp, base):
    """Sets up one case as the PowerShell recording did; returns the repository path."""
    case_dir = tmp / "root" / case["name"]
    repo = clone(case["repo"], case_dir / case["repo"])
    git(repo, "checkout", "-q", case["checkout"])
    for d in ("state", "logs", "out"):
        shutil.rmtree(base / d, ignore_errors=True)
    (base / "state").mkdir(parents=True)
    cfg = config(case_dir, tmp)
    cfg.update(case.get("config") or {})
    (base / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    tickets = case.get("tickets") or {"api-x": {"F1": "ABC-1"}, "api-az": {"ERP_5_Edi": "EDI-5, EDI-6"}}
    (base / "tickets.json").write_text(json.dumps(tickets), encoding="utf-8")
    path = runner.resolve(str(repo))
    if case.get("state") is not None:
        st = case["state"]
        refs = {}
        for l in git(repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes").splitlines():
            sha, ref = l.split(" ", 1)
            if not re.match(r"^refs/remotes/[^/]+/HEAD$", ref):
                refs[ref] = sha
        for ref, rev in (st.get("refs") or {}).items():
            refs[ref] = git(repo, "rev-parse", f"{rev}^{{commit}}").strip()
        for ref in st.get("drop") or []:
            refs.pop(ref, None)
        state = {"refs": refs, "transcriptUtc": "2026-01-01T00:00:00.0000000Z", "wipHash": st.get("wipHash") or "", "context": st.get("context") or {}}
        (base / "state" / f"{case['repo']}-{md5_hex(path.lower())[:8]}.json").write_text(json.dumps(state), encoding="utf-8")
    for rel, text in (case.get("files") or {}).items():
        f = repo / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text.encode("utf-8"))
    return path


class GoldenTest(unittest.TestCase):
    def test_payloads(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        base = tmp / "annota"
        base.mkdir()
        shutil.copy(REPO / "template.md", base)
        (base / "flows.json").write_text('{"api-x":{"flows":[{"name":"F4","branches":["feature/legacy"]}]}}', encoding="utf-8")
        clone("fluxcd", tmp / "fluxcd")
        clone("common", tmp / "common")
        today = datetime.now().strftime("%Y-%m-%d")
        for case in json.loads((FIXTURES / "scenarios.json").read_text(encoding="utf-8")):
            with self.subTest(case["name"]):
                path = prepare(case, tmp, base)
                out = tmp / "new" / f"{case['name']}.md"
                out.parent.mkdir(exist_ok=True)
                code = runner.run(path, case["trigger"], bool(case.get("backfill")), False, case.get("testFlow") or "", str(out), base)
                self.assertEqual(code, 0, (base / "logs").glob("*.log") and "".join(p.read_text(encoding="utf-8") for p in (base / "logs").glob("*.log")))
                want = FIXTURES / "payloads" / f"{case['name']}.md"
                if case.get("expect") == "none":
                    self.assertFalse(out.exists())
                    continue
                got = out.read_text(encoding="utf-8", newline="")
                got = re.sub(r'"date":(\s+)"' + today + '"', r'"date":\1"<DATE>"', got, count=1)
                self.assertEqual(got, want.read_text(encoding="utf-8", newline=""))


if __name__ == "__main__":
    unittest.main()
