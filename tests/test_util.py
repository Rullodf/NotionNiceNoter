import json
import subprocess
import unittest

from annota.util import CIDict, as_list, culture_sorted, dotnet_escape, like, read_json, write_text
from tests.helpers import tempdir


class CIDictTest(unittest.TestCase):
    def test_keys_ignore_case_and_keep_first_spelling(self):
        d = CIDict()
        d["Key"] = 1
        d["KEY"] = 2
        self.assertEqual(list(d.items()), [("Key", 2)])
        self.assertIn("key", d)
        self.assertEqual(d.get("kEy"), 2)
        del d["key"]
        self.assertNotIn("Key", d)

    def test_order_kept(self):
        d = CIDict(b=1, a=2)
        d["c"] = 3
        self.assertEqual(list(d), ["b", "a", "c"])


class HelpersTest(unittest.TestCase):
    def test_like(self):
        self.assertTrue(like("Namespaces/N/base/X.YAML", "namespaces/n/base/*.y*ml"))
        self.assertTrue(like("a/b/c.yml", "a/*.yml"))
        self.assertFalse(like("a/b.json", "a/*.y*ml"))
        self.assertTrue(like("api-x", "api-?"))

    def test_as_list(self):
        self.assertEqual(as_list(None), [])
        self.assertEqual(as_list("dev"), ["dev"])
        self.assertEqual(as_list(["a", "b"]), ["a", "b"])

    def test_dotnet_escape_keeps_dash(self):
        self.assertEqual(dotnet_escape("api-x.y"), "api-x\\.y")

    def test_write_text_without_bom_and_translation(self):
        d = tempdir(self)
        write_text(d / "f.txt", "a\nb\r\nc")
        self.assertEqual((d / "f.txt").read_bytes(), b"a\nb\r\nc")
        self.assertFalse((d / "f.txt.tmp").exists())

    def test_read_json_accepts_bom(self):
        d = tempdir(self)
        (d / "c.json").write_bytes(b"\xef\xbb\xbf{\"Root\": 1}")
        self.assertEqual(read_json(d / "c.json")["root"], 1)


class CultureSortTest(unittest.TestCase):
    """Sort-Object order on strings, checked against PowerShell itself."""

    def test_same_order_as_sort_object(self):
        items = ["b", "A", "a-b", "ab", "_x", "a_b", "B1", "b10", "b2", "SOAP_URL", "SERVLET_CONTEXT_PATH",
                 "BASE_URL", "base.url", "Z", "e", "è", "CRON_F2", "x-y", "xy", "x.y", "1a", "10", "9"]
        d = tempdir(self)
        (d / "in.json").write_text(json.dumps(items), encoding="ascii")
        script = d / "sort.ps1"
        script.write_text(f"$v = @(([IO.File]::ReadAllText('{d}\\in.json') | ConvertFrom-Json) | Sort-Object)\n"
                          f"[IO.File]::WriteAllText('{d}\\out.json', (ConvertTo-Json -InputObject $v -Compress))\n", encoding="ascii")
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], check=True, capture_output=True)
        expected = json.loads((d / "out.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(culture_sorted(items), expected)


if __name__ == "__main__":
    unittest.main()


class LogWithoutConsoleTest(unittest.TestCase):
    def test_closed_output(self):
        """As the hourly task runs: pythonw.exe gives its runs a pipe nobody reads. Logging must not fail."""
        import subprocess
        import sys
        from pathlib import Path
        from tests.helpers import REPO
        tmp = tempdir(self)
        pythonw = str(Path(sys.executable).with_name("pythonw.exe"))
        child = (f"import sys; sys.path.insert(0, {str(REPO)!r}); from annota.util import write_log; "
                 f"write_log('one', {str(tmp)!r}); write_log('two', {str(tmp)!r})")
        p = subprocess.Popen([pythonw, "-c", child], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.wait(60), 0)
        log = "".join(f.read_text(encoding="utf-8") for f in (tmp / "logs").glob("*.log"))
        self.assertIn("one", log)
        self.assertIn("two", log)
