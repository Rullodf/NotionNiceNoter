import sys
import time
import unittest

from annota import gitio
from tests.helpers import git, sandbox_git, tempdir


class GitTest(unittest.TestCase):
    def setUp(self):
        d = tempdir(self)
        sandbox_git(d)
        self.repo = d / "r"
        git(d, "init", "-q", str(self.repo))
        (self.repo / "bom.txt").write_bytes(b"\xef\xbb\xbfwith bom\r\nline\n")
        (self.repo / "utf8.txt").write_bytes("caffè €\n".encode("utf-8"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first")

    def test_text_keeps_newlines_and_drops_leading_bom(self):
        self.assertEqual(gitio.text(self.repo, ["show", "HEAD:bom.txt"]), "with bom\r\nline\n")

    def test_utf8(self):
        self.assertEqual(gitio.text(self.repo, ["show", "HEAD:utf8.txt"]), "caffè €\n")

    def test_lines(self):
        self.assertEqual(gitio.lines(self.repo, ["ls-tree", "--name-only", "HEAD"]), ["bom.txt", "utf8.txt"])

    def test_quotepath_off(self):
        (self.repo / "è.txt").write_text("x", encoding="utf-8")
        self.assertIn("?? è.txt", gitio.lines(self.repo, ["status", "--porcelain"]))

    def test_failure(self):
        with self.assertRaises(gitio.GitError) as e:
            gitio.text(self.repo, ["show", "HEAD:missing"])
        self.assertTrue(str(e.exception).startswith("git show failed (128): "))
        self.assertEqual(gitio.text(self.repo, ["show", "HEAD:missing"], soft=True), "")

    def test_read_blobs(self):
        b = gitio.read_blobs(self.repo, "HEAD", ["utf8.txt", "missing.txt", "bom.txt"])
        self.assertEqual(list(b), ["utf8.txt", "bom.txt"])
        self.assertEqual(b["UTF8.txt"], "caffè €\n")
        # Blobs are decoded as they are, BOM included.
        self.assertEqual(b["bom.txt"], "﻿with bom\r\nline\n")
        self.assertEqual(gitio.read_blobs(self.repo, "HEAD", []), {})


class RunTest(unittest.TestCase):
    def test_stdin_without_bom(self):
        code, out, _ = gitio.run(sys.executable, ["-c", "import sys; print(sys.stdin.buffer.read()[:3].hex())"], ".", "/annota")
        self.assertEqual((code, out.strip()), (0, b"/an".hex()))

    def test_timeout_kills(self):
        start = time.time()
        with self.assertRaises(TimeoutError):
            gitio.run(sys.executable, ["-c", "import time; time.sleep(30)"], ".", "", timeout=1)
        self.assertLess(time.time() - start, 15)


if __name__ == "__main__":
    unittest.main()
