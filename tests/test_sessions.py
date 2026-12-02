"""Sessions: times as [datetimeoffset] reads them, and which messages are handed to the skill."""
import json
import os
import unittest
from datetime import datetime

from annota import sessions
from tests.helpers import tempdir


class TimeTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(sessions.parse_time("2026-01-02T10:00:00.1234567Z"), datetime(2026, 1, 2, 10, 0, 0, 123456))
        self.assertEqual(sessions.parse_time("2026-01-02T10:00:00+01:00"), datetime(2026, 1, 2, 9, 0, 0))

    def test_format(self):
        self.assertEqual(sessions.format_time(datetime(2026, 1, 2, 9, 5, 7, 123456)), "2026-01-02T09:05:07.1234560Z")

    def test_round_trip(self):
        t = "2026-01-01T00:00:00.0000000Z"
        self.assertEqual(sessions.format_time(sessions.parse_time(t)), t)


class ReadTest(unittest.TestCase):
    def setUp(self):
        self.prof = tempdir(self)
        self.repo = r"C:\work\api-x"
        self.dir = sessions.transcript_dir(self.repo, str(self.prof))
        self.dir.mkdir(parents=True)

    def write(self, name, rows):
        (self.dir / name).write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n", encoding="utf-8")

    def msg(self, kind, ts, content, **extra):
        return dict(type=kind, timestamp=ts, message={"content": content}, **extra)

    def test_folder_name(self):
        self.assertEqual(self.dir.name, "C--work-api-x")

    def test_window_filters_and_order(self):
        self.write("a.jsonl", [
            self.msg("user", "2026-01-01T10:00:02Z", "second"),
            self.msg("assistant", "2026-01-01T10:00:01Z", [{"type": "text", "text": "first"}, {"type": "tool_use", "name": "x"}]),
            self.msg("user", "2026-01-01T09:00:00Z", "too old"),
            self.msg("user", "2026-01-01T12:00:00Z", "too new"),
            self.msg("user", "2026-01-01T10:00:03Z", "meta", isMeta=True),
            self.msg("user", "2026-01-01T10:00:04Z", "side", isSidechain=True),
            self.msg("user", "2026-01-01T10:00:05Z", "<system-reminder>hidden</system-reminder>"),
            {"type": "summary", "timestamp": "2026-01-01T10:00:06Z"},
        ])
        os.utime(self.dir / "a.jsonl", (datetime(2026, 1, 1, 11).timestamp(),) * 2)
        got = sessions.read(self.repo, datetime(2026, 1, 1, 9, 30), datetime(2026, 1, 1, 11), 1000, str(self.prof))
        self.assertEqual(got, "[assistant] first\n\n[user] second")

    def test_old_file_skipped(self):
        self.write("a.jsonl", [self.msg("user", "2026-01-01T10:00:00Z", "x")])
        os.utime(self.dir / "a.jsonl", (datetime(2020, 1, 1).timestamp(),) * 2)
        self.assertEqual(sessions.read(self.repo, datetime(2025, 1, 1), datetime(2027, 1, 1), 1000, str(self.prof)), "")

    def test_cut_keeps_the_end(self):
        self.write("a.jsonl", [self.msg("user", "2026-01-01T10:00:00Z", "a" * 50), self.msg("user", "2026-01-01T10:00:01Z", "last")])
        got = sessions.read(self.repo, datetime(2025, 1, 1), datetime(2027, 1, 1), 20, str(self.prof))
        self.assertTrue(got.startswith("[...truncated...]\n") and got.endswith("[user] last"))


if __name__ == "__main__":
    unittest.main()
