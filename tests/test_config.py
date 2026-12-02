import json
import unittest

from annota import config
from tests.helpers import run_powershell, tempdir


class LoadTest(unittest.TestCase):
    def test_keys_ignore_case_and_default_max_flows(self):
        d = tempdir(self)
        (d / "config.json").write_text(json.dumps({"FluxPath": "x", "sharedBranches": {"Dev": ["dev"]}}), encoding="utf-8")
        cfg = config.load(d)
        self.assertEqual(cfg["fluxpath"], "x")
        self.assertEqual(cfg["sharedBranches"]["dev"], ["dev"])
        self.assertEqual(cfg["maxFlowsPerFile"], 3)

    def test_missing_keys_stay_missing(self):
        d = tempdir(self)
        (d / "config.json").write_text("{}", encoding="utf-8")
        self.assertIsNone(config.load(d).get("dryRun"))

    def test_ensure_dirs(self):
        d = tempdir(self)
        config.ensure_dirs(d)
        self.assertTrue(all((d / x).is_dir() for x in ("state", "out", "logs")))


class ModuleReposTest(unittest.TestCase):
    def test_breadth_first_depth_and_pattern(self):
        d = tempdir(self)
        for p in ("API-b", "group/api-a", "group/x/y/z/api-deep", "group/x/y/z/w/api-too-deep", "other", "api-c", "api-c/sub/api-inner"):
            (d / "root" / p / ".git").mkdir(parents=True)
        (d / "root" / "api-nogit").mkdir()
        cfg = {"root": str(d / "root"), "modulePattern": "api-*"}
        names = [p.name for p in config.module_repos(cfg)]
        # Top level first (case ignored), then deeper; nothing below a repository or past 4 levels.
        self.assertEqual(names, ["API-b", "api-c", "api-a", "api-deep"])
        self.assertEqual(names, run_powershell("@(Get-ModuleRepos $cfg | ForEach-Object { Split-Path $_ -Leaf })", cfg, d / "ps"))

    def test_no_root(self):
        self.assertEqual(config.module_repos({"root": "", "modulePattern": "api-*"}), [])


if __name__ == "__main__":
    unittest.main()
