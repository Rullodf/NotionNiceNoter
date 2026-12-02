"""Status and merge tables of the fixture repository. Expected values are those of the PowerShell version
in tests/fixtures/payloads (x-backfill.md, x-noflux.md)."""
import unittest

from annota import gitio
from annota.flows import FlowScan
from annota.status import YES, Status
from annota.util import CIDict
from tests.helpers import clone, git, ordered, sandbox_git, tempdir
from tests.test_flows import CFG, FLOW_MAP, TOUCHED

FLUX = {"dev": {"present": True}, "preprod": {"present": True}, "release": {"present": True}}
OVERLAY = f"{YES} (overlay)"


class StatusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempdir(cls)
        sandbox_git(cls.tmp)
        path = clone("api-x", cls.tmp / "api-x")
        git(path, "checkout", "-q", "feature/c")
        cls.repo = gitio.Repo(path, CIDict(CFG))
        cls.refs = TOUCHED + cls.repo.shared_refs
        cls.scan = FlowScan(cls.repo, FLOW_MAP)
        cls.scan.find(cls.refs)

    @classmethod
    def addCleanup(cls, *args):
        cls.addClassCleanup(*args)

    def test_stage_refs(self):
        self.assertEqual(dict(self.repo.stage_refs), {"dev": ["refs/remotes/origin/dev"], "preprod": ["refs/remotes/origin/preprod"], "release": []})

    def test_status(self):
        st = Status(self.repo, self.scan)
        names = st.stage_names()
        got = {f.name: dict(st.stage_status(f, FLUX, names, self.refs)) for f in self.scan.flows}
        self.assertEqual(got, {
            "F1": {"dev": "Parziale", "preprod": "Parziale", "release": OVERLAY},
            "F2": {"dev": YES, "preprod": "Parziale", "release": OVERLAY},
            "F3": {"dev": "Parziale", "preprod": "Parziale", "release": OVERLAY},
            "F4": {"dev": YES, "preprod": YES, "release": OVERLAY}})
        self.assertEqual(st.stage_status(self.scan.flows[0], None, names, self.refs)["release"], "Da verificare")
        self.assertEqual(st.stage_status(self.scan.flows[0], {"release": {"present": False}}, names, self.refs)["release"], "No")

    def test_merge_tables(self):
        st = Status(self.repo, self.scan)

        def table(d, dev, pre):
            return {"date": d, "dev": dev, "preprod": pre, "release": "-"}

        got = {f.name: ordered(st.merge_tables(f, self.refs)) for f in self.scan.flows}
        # F1: cherry-picked to preprod. F2: squash-merged to dev, not to preprod.
        self.assertEqual(got["F1"], ordered([table("2026-01-02", YES, YES)]))
        self.assertEqual(got["F2"], ordered([table("2026-01-08", YES, "No"), table("2026-01-01", YES, YES)]))
        self.assertEqual(got["F3"], ordered([table("2026-01-01", YES, YES)]))


if __name__ == "__main__":
    unittest.main()
