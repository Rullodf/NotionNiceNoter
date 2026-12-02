"""Claude Code sessions of a repository, only to understand the reasons of the work.

They are read from the transcripts and handed to the skill: never saved anywhere, not even in previews.
Port of Get-Transcript in Invoke-Annota.ps1.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .util import as_list, dotnet_strip, limit_text


def parse_time(text):
    """[datetimeoffset] of an ISO 8601 time, as naive UTC. Accepts up to 7 fraction digits, Z or an offset."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)(?:\.(\d+))?\s*(Z|[+-]\d{2}:?\d{2})?$", text.strip(), re.I)
    if not m:
        raise ValueError(f"not a time: {text}")
    fmt = "%Y-%m-%dT%H:%M:%S" if m.group(2).count(":") == 2 else "%Y-%m-%dT%H:%M"
    dt = datetime.strptime(f"{m.group(1)}T{m.group(2)}", fmt)
    if m.group(3):
        dt = dt.replace(microsecond=int((m.group(3) + "000000")[:6]))
    zone = m.group(4)
    if zone and zone.upper() != "Z":
        dt = dt.replace(tzinfo=datetime.strptime(zone.replace(":", ""), "%z").tzinfo)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    if not zone:
        # No zone: local time, as [datetimeoffset] reads it.
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def format_time(dt):
    """DateTime.ToString('o') of a UTC time: 7 fraction digits and Z."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{dt.microsecond * 10:07d}Z"


def transcript_dir(repo_path, profile=None):
    profile = profile or os.environ.get("USERPROFILE", "")
    return Path(profile) / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", repo_path)


def read(repo_path, since, started_at, max_chars, profile=None):
    """Messages of the sessions between since and started_at (naive UTC), oldest first, cut from the start."""
    folder = transcript_dir(repo_path, profile)
    if not folder.is_dir():
        return ""
    rows = []
    files = sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() == ".jsonl"), key=lambda f: f.name.lower())
    for f in files:
        if datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).replace(tzinfo=None) <= since:
            continue
        # The session may still be writing: read what is there.
        with open(f, "rb") as fh:
            data = fh.read()
        # Lines end only at \r and \n, as StreamReader.ReadLine reads them (JSON may hold a raw U+2028).
        for line in re.split(r"\r\n|\r|\n", data.decode("utf-8-sig", "replace")):
            if not re.search(r'"type":"(user|assistant)"', line, re.I):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            kind = d.get("type")
            if not isinstance(kind, str) or kind.lower() not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain") or not d.get("timestamp"):
                continue
            try:
                ts = parse_time(str(d["timestamp"]))
            except ValueError:
                continue
            if ts <= since or ts > started_at:
                continue
            content = (d.get("message") or {}).get("content") if isinstance(d.get("message"), dict) else None
            if isinstance(content, str):
                text = content
            else:
                text = "\n".join(str(x.get("text") or "") for x in as_list(content) if isinstance(x, dict) and str(x.get("type") or "").lower() == "text")
            text = dotnet_strip(re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S | re.I))
            if text:
                rows.append((ts, f"[{kind}] {text}"))
    rows.sort(key=lambda r: r[0])
    return limit_text("\n\n".join(t for _, t in rows), max_chars, keep_end=True)
