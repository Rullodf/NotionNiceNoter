import json
import unittest

from annota import appconfig
from annota.util import CIDict, culture_sorted
from tests.helpers import clone, git, ordered, run_powershell, sandbox_git, tempdir

T = "DATA_COMMON.APP_CONFIGURATION"
INS = f"INSERT INTO {T} ([resource-group], module, [consumer-source], [key], value) VALUES"
SQL = f"""
{INS} (N'rg', N'api-x', N'default', N'key.a.url', N'https://a'), ('rg', 'api-x', 'sap', 'key.a.url', 'it''s'),
  ('rg', 'API-X', 'default', 'key.n', NULL), ('rg', 'api-x', 'default', 'key.num', 42);
GO
-- a comment with 'quotes' and INSERT INTO {T}
insert into [sqldb-datacommon-dev].{T} (module, [key], value) values ('api-y', 'key.b.url', 'https://b')
UPDATE {T} SET value = 'https://a2', [resource-group] = 'rg2' WHERE [key] = 'KEY.A.URL' AND [consumer-source] = 'default';
UPDATE {T} SET value = REPLACE(value, 'a', 'b') WHERE module = 'api-x';
UPDATE {T} SET value = 'x' WHERE value LIKE 'https%';
UPDATE [db] . {T} SET [resource-group] = 'all';
INSERT INTO {T} ([key], module, value) SELECT [key], 'api-z', value FROM {T};
INSERT INTO {T} VALUES ('rg', 'api-z', 'default', 'key.c', 'c');
INSERT INTO {T} (module, [key], value) VALUES ('api-z', 'key.d'), ('api-z', 'key.e', 'e');
INSERT INTO OTHER_TABLE (a) VALUES ('ignored');
DELETE FROM {T} WHERE [key] = 'key.n' AND module = 'API-x';
DELETE FROM {T};
DELETE FROM {T} WHERE value <> 'x';
"""


def sorted_rows(rows):
    return [{k: r[k] for k in culture_sorted(list(r))} for r in rows]


class SqlTest(unittest.TestCase):
    def apply(self, sql):
        rows, stats = [], {"applied": 0, "skipped": 0}
        appconfig.apply_sql(sql, rows, stats)
        return rows, stats

    def test_supported_and_skipped(self):
        rows, stats = self.apply(SQL)
        by_key = {(r["module"].lower(), r["key"], r.get("consumer-source")): r for r in rows}
        self.assertEqual(by_key[("api-x", "key.a.url", "default")]["value"], "https://a2")
        self.assertEqual(by_key[("api-x", "key.a.url", "sap")]["value"], "it's")
        self.assertEqual(by_key[("api-x", "key.num", "default")]["value"], "42")
        self.assertEqual(by_key[("api-y", "key.b.url", None)]["value"], "https://b")
        self.assertEqual(by_key[("api-z", "key.e", None)]["value"], "e")
        self.assertNotIn(("api-x", "key.n", "default"), by_key)
        # The UPDATE without WHERE reaches every row inserted before it, not the later ones.
        self.assertEqual([r.get("resource-group") for r in rows], ["all", "all", "all", "all", None])
        self.assertEqual(stats, {"applied": 9, "skipped": 7})

    def test_same_as_powershell(self):
        d = tempdir(self)
        for i, sql in enumerate([SQL, f"UPDATE {T} SET", f"{INS} ('a'", "DELETE FROM", f"UPDATE {T} SET value = N'multi\nline' WHERE module = 'api-x'"]):
            rows, stats = self.apply(SQL + sql if i else sql)
            ps = run_powershell(
                "$rows = New-Object Collections.Generic.List[object]; $st = @{ applied = 0; skipped = 0 }; "
                "Invoke-AppConfigSql $cfg.sql $rows $st; [ordered]@{ applied = $st.applied; skipped = $st.skipped; "
                "rows = @($rows | ForEach-Object { $h = $_; $o = [ordered]@{}; foreach ($k in ($h.Keys | Sort-Object)) { $o[$k] = $h[$k] }; $o }) }",
                {"sql": SQL + sql if i else sql}, d / f"ps{i}")
            self.assertEqual(ordered({"applied": stats["applied"], "skipped": stats["skipped"], "rows": sorted_rows(rows)}), ps, i)


class ContextTest(unittest.TestCase):
    def test_forms(self):
        cases = [('context="dev"', "dev", True), ('context="dev"', "prod", False), ('context="dev, pre"', "PRE", True),
                 ('context="dev or pre"', "pre", True), ('context="!dev"', "prod", True), ('context="!dev"', "dev", False),
                 ('context=""', "dev", True), ("", "dev", True), ('context="dev" ignore="true"', "dev", False),
                 ('CONTEXT = "Dev"', "dev", True), ('context="dev OR pre"', "pre", True)]
        for attrs, env, want in cases:
            self.assertEqual(appconfig.context_applies(attrs, env), want, (attrs, env))
        self.assertTrue(appconfig.context_applies('context="!dev"', None))


class ChangelogTest(unittest.TestCase):
    def test_include_order_relative_comments_and_cdata(self):
        base = "src/main/resources/database"
        blobs = CIDict({
            f"{base}/changelog/changelog-master.xml": '<x><!-- <include file="/database/changelog/no.xml"/> -->'
            '<include file="/database/changelog/a.xml"/><include file="sub/b.xml" relativeToChangelogFile="true" context="dev"/>'
            '<include file="/database/changelog/a.xml"/><include file="/database/changelog/missing.xml"/></x>',
            f"{base}/changelog/a.xml": f"<x><changeSet id=\"1\" author=\"a\"><sql>{INS} ('rg', 'm', 'default', 'k', 'a')</sql>"
            f"<sql><![CDATA[UPDATE {T} SET value = 'a&amp;b' WHERE [key] = 'k';]]></sql></changeSet></x>",
            f"{base}/changelog/sub/b.xml": f"<x><changeSet id=\"2\" author=\"a\"><sql>UPDATE {T} SET value = '&lt;b&gt;' WHERE [key] = 'k'</sql></changeSet></x>",
            f"{base}/changelog/no.xml": f"<x><changeSet id=\"3\" author=\"a\"><sql>{INS} ('rg', 'm', 'default', 'no', 'no')</sql></changeSet></x>",
        })
        stats = {"applied": 0, "skipped": 0}
        self.assertEqual([r["value"] for r in appconfig.rows_for("dev", blobs, stats)], ["<b>"])
        # Entities are decoded after CDATA is unwrapped, as in the PowerShell version.
        self.assertEqual([r["value"] for r in appconfig.rows_for("prod", blobs, stats)], ["a&b"])

    def test_missing_master(self):
        with self.assertRaises(RuntimeError):
            appconfig.rows_for("dev", CIDict(), {"applied": 0, "skipped": 0})


class ReadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempdir(cls)
        sandbox_git(cls.tmp)
        cls.common = clone("common", cls.tmp / "common")
        cls.cfg = {"appConfigPath": str(cls.common), "appConfigRef": "origin/main",
                   "fluxOverlays": {"dev": ["dev"], "preprod": ["pre", "preprod"], "release": ["prod"]},
                   "sharedBranches": {"dev": ["dev"], "preprod": ["preprod"], "release": ["release"], "qa": ["qa"]}}

    @classmethod
    def addCleanup(cls, *args):
        cls.addClassCleanup(*args)

    def base(self, name):
        b = self.tmp / name
        (b / "state").mkdir(parents=True, exist_ok=True)
        return b

    def test_fixture(self):
        b = self.base("fixture")
        x = appconfig.read(self.cfg, "api-x", b)
        self.assertEqual(ordered(x), ordered({"dev": {"key.soap.client.url": "https://soap-dev/v1", "key.soap.client.password": "segretissima"},
                                              "preprod": {"key.soap.client.password": "segretissima"},
                                              "release": {"key.soap.client.url": "https://soap-common/v1", "key.soap.client.password": "segretissima"},
                                              "qa": {"key.soap.client.url": "https://soap-common/v1", "key.soap.client.password": "segretissima"}}))
        self.assertEqual(appconfig.read(self.cfg, "api-az", b)["release"]["key.edi.5.web.path"], "/v2/it's; sap: /v1/sap")
        self.assertEqual(ordered(appconfig.read(self.cfg, "api-none", b)), ordered({"dev": {}, "preprod": {}, "release": {}, "qa": {}}))
        log = "".join(p.read_text(encoding="utf-8") for p in (b / "logs").glob("*.log"))
        self.assertIn("integration common data dev: 1 statements not understood", log)

    def test_cache_by_commit(self):
        b = self.base("cache")
        sha = git(self.common, "rev-parse", "origin/main").strip()
        (b / "state" / "appconfig.json").write_text(json.dumps({"sha": sha, "modules": {"api-x": {"dev": {"k": "cached"}}}}), encoding="utf-8")
        self.assertEqual(appconfig.read(self.cfg, "API-X", b)["dev"]["k"], "cached")
        (b / "state" / "appconfig.json").write_text(json.dumps({"sha": "old", "modules": {}}), encoding="utf-8")
        self.assertNotIn("k", appconfig.read(self.cfg, "api-x", b)["dev"])
        self.assertEqual(json.loads((b / "state" / "appconfig.json").read_text(encoding="utf-8"))["sha"], sha)

    def test_not_configured(self):
        b = self.base("none")
        self.assertIsNone(appconfig.read(dict(self.cfg, appConfigPath=""), "api-x", b))
        self.assertIsNone(appconfig.read(dict(self.cfg, appConfigRef="origin/nothing"), "api-x", b))

    def test_same_as_powershell(self):
        for module in ("api-x", "api-az", "api-none"):
            py = appconfig.read(self.cfg, module, self.base("py-" + module))
            ps = run_powershell(f"Get-AppConfig $cfg '{module}'", self.cfg, self.tmp / ("ps-" + module))
            self.assertEqual(ordered(py), ps, module)


if __name__ == "__main__":
    unittest.main()
