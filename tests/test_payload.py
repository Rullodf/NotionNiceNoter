"""JSON written as Windows PowerShell 5.1 ConvertTo-Json writes it: the context hashes depend on it."""
import json
import subprocess
import unittest

from annota.payload import to_json
from annota.util import CIDict
from tests.helpers import tempdir

SAMPLE = CIDict(module="api-x", flag=True, off=False, none=None, n=3, empty=CIDict(), list=[], one=["a"],
                nested=CIDict(a=CIDict(b=[1, "x"]), long_key_name="v"),
                text="quote \" back \\ < > & ' tab\t nl\n à€   \x01")


def powershell_json(value, compress, tmp):
    """ConvertTo-Json of the same value, read back from JSON as ordered hashtables."""
    src = tmp / "in.json"
    src.write_text(json.dumps(value, ensure_ascii=True), encoding="ascii")
    out = tmp / "out.json"
    flag = " -Compress" if compress else ""
    script = tmp / "conv.ps1"
    script.write_text(
        "function Conv($o) { if ($null -ne $o -and $o.GetType() -eq [Management.Automation.PSCustomObject]) { $h = [ordered]@{}; foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = Conv $p.Value }; return $h }\n"
        "  if ($o -is [array]) { return ,@($o | ForEach-Object { Conv $_ }) }; return $o }\n"
        f"$v = Conv ([IO.File]::ReadAllText('{src}') | ConvertFrom-Json)\n"
        f"[IO.File]::WriteAllText('{out}', ($v | ConvertTo-Json -Depth 10{flag}))\n", encoding="utf-8-sig")
    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], check=True, capture_output=True)
    return out.read_bytes().decode("utf-8-sig")


class PayloadTest(unittest.TestCase):
    def test_compress_matches_powershell(self):
        self.assertEqual(to_json(SAMPLE, compress=True), powershell_json(SAMPLE, True, tempdir(self)))

    def test_pretty_matches_powershell(self):
        self.assertEqual(to_json(SAMPLE), powershell_json(SAMPLE, False, tempdir(self)))

    def test_escapes(self):
        self.assertEqual(to_json("<&'>"), '"\\u003c\\u0026\\u0027\\u003e"')


if __name__ == "__main__":
    unittest.main()
