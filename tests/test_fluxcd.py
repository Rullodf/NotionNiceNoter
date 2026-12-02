import unittest

from annota import fluxcd
from annota.util import CIDict
from tests.helpers import clone, ordered, run_powershell, sandbox_git, tempdir

OVERLAYS = {"dev": ["dev"], "preprod": ["pre", "preprod"], "release": ["prod"], "qa": "test"}


class SafeValueTest(unittest.TestCase):
    def test_kept(self):
        for k, v in [("SOAP_URL", "https://h/x"), ("base_url", "https://b"), ("CRON_JOB", "0 0 * * *"), ("APPLICATION_ENV", "dev"),
                     ("AUTH_TOKEN_URL", "https://t"), ("SHARE_NAME", "s"), ("FEATURE_ENABLED", "true")]:
            self.assertTrue(fluxcd.is_safe_value(k, v), k)

    def test_dropped(self):
        for k, v in [("SOAP_URL", ""), ("NAME", "x"), ("DB_SQL_URL", "x"), ("REDIS_HOST", "r"), ("X_PASSWORD_PATH", "p"),
                     ("API_TOKEN", "t"), ("USER_URL", "u"), ("X_URL", "jdbc:sqlserver://h"), ("X_URL", "https://u:p@h"),
                     ("X_URL", "https://u@h"), ("X_URL", "https://h/a?sig=s"), ("X_URL", "https://h/a?x=1&Subscription-Key=k"),
                     ("X_URL", "DefaultEndpointsProtocol=https;AccountKey=k"), ("APPLICATION_ENV_X", "x")]:
            self.assertFalse(fluxcd.is_safe_value(k, v), (k, v))


class YamlTest(unittest.TestCase):
    def test_scalar(self):
        self.assertEqual(fluxcd.yaml_scalar(' "a # b" # c'), "a # b")
        self.assertEqual(fluxcd.yaml_scalar(" 'x' "), "x")
        self.assertEqual(fluxcd.yaml_scalar(" plain value   # comment"), "plain value")
        self.assertEqual(fluxcd.yaml_scalar(" a#b"), "a#b")

    def test_add_values(self):
        text = ("apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: \"X-Env\"\ndata:\n  A_URL: https://a\n# note\n  B_URL: 'https://b'\n"
                "other:\n  C_URL: no\n---\nkind: Deployment\nmetadata:\n  labels:\n    app: x\n  name: dp\nspec:\n  replicas: 0\n"
                "  template:\n    spec:\n      containers:\n        - name: c\n          env:\n            - name: lower_url\n"
                "              value: \"https://l\"\n            - name: S_URL\n              valueFrom:\n                secretKeyRef: {}\n"
                "---\nkind: Kustomization\nconfigMapGenerator:\n  - name: other\n    literals:\n      - O_URL=https://o\n"
                "  - behavior: merge\n    name: x-env\n    literals:\n      - \"G_URL=https://g\"\n      - H_URL=https://h \n")
        values, replicas = CIDict(), [1]
        fluxcd.add_values(text, "DP", ["x-env"], values, replicas)
        self.assertEqual(dict(values), {"A_URL": "https://a", "B_URL": "https://b", "lower_url": "https://l",
                                        "G_URL": "https://g", "H_URL": "https://h"})
        self.assertEqual(replicas, [0])


class StagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempdir(cls)
        sandbox_git(cls.tmp)
        cls.flux = clone("fluxcd", cls.tmp / "fluxcd")
        cls.cfg = {"fluxPath": str(cls.flux), "fluxRef": "origin/main", "fluxOverlays": OVERLAYS}

    @classmethod
    def addCleanup(cls, *args):
        cls.addClassCleanup(*args)

    def test_fixture(self):
        s = fluxcd.stages(self.cfg, "api-x", self.tmp / "py")
        self.assertEqual(list(s), ["dev", "preprod", "release", "qa"])
        self.assertEqual((s["dev"]["present"], s["dev"]["tag"]), (True, "1.0.0"))
        self.assertEqual(dict(s["preprod"]["values"]), {"BASE_URL": "https://base", "CRON_F2": "0 0 * * * *",
                                                        "SERVLET_CONTEXT_PATH": "/n-pre/x/api", "SOAP_URL": "https://soap-1.1.0"})
        # Zero replicas: not deployed there.
        self.assertEqual(dict(s["qa"]), {"present": False, "tag": "-", "values": {}})

    def test_other_module_and_missing_repo(self):
        s = fluxcd.stages(self.cfg, "api-zz", self.tmp / "py")
        self.assertFalse(any(e["present"] for e in s.values()))
        self.assertIsNone(fluxcd.stages(dict(self.cfg, fluxPath=str(self.tmp / "none")), "api-x", self.tmp / "py"))
        self.assertIsNone(fluxcd.stages(dict(self.cfg, fluxPath=""), "api-x", self.tmp / "py"))

    def test_same_as_powershell(self):
        for module in ("api-x", "api-xx", "API-X"):
            py = fluxcd.stages(self.cfg, module, self.tmp / "py")
            ps = run_powershell(f"Get-FluxStages $cfg '{module}'", self.cfg, self.tmp / "ps")
            self.assertEqual(ordered(py), ps, module)


if __name__ == "__main__":
    unittest.main()
