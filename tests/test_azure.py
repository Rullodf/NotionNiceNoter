"""Azure Functions per stage on the api-az fixture. Expected values from tests/fixtures/payloads/az-backfill.md."""
import unittest

from annota import azure, gitio
from annota.util import CIDict
from tests.helpers import clone, sandbox_git, tempdir
from tests.test_golden import config


class AzureTest(unittest.TestCase):
    def test_stages(self):
        tmp = tempdir(self)
        sandbox_git(tmp)
        repo = gitio.Repo(clone("api-az", tmp / "api-az"), CIDict(config(tmp, tmp)))
        got = azure.stages(repo)
        self.assertEqual(list(got), ["dev", "preprod", "release"])
        self.assertTrue(all(got[s]["present"] for s in got))
        # pom.xml with ${env}, swagger servers on preprod, routePrefix of host.json.
        self.assertEqual(got["dev"]["exposedBase"], "https://edi-func-dev-we.azurewebsites.net/edi")
        self.assertEqual(got["preprod"]["exposedBase"], "https://edi-pre.example.com/edi")
        self.assertEqual(got["release"]["exposedBase"], "https://edi-func-prod-we.azurewebsites.net/edi")
        # The environment file wins over application.properties.
        self.assertEqual(got["dev"]["values"]["edi.5.web.host"], "https://edi-dev.example.com")
        self.assertEqual(got["release"]["values"]["edi.5.web.host"], "https://edi.example.com")
        self.assertEqual(got["dev"]["values"]["inv.6.storage.share"], "invoices")


if __name__ == "__main__":
    unittest.main()
