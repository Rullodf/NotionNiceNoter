"""git (and other programs) as external processes.

Output is read as UTF-8 and returned as is, without newline translation: the payload carries it unchanged.
"""
import os
import re
import subprocess

from .util import CIDict

CREATE_NO_WINDOW = 0x08000000


class GitError(RuntimeError):
    pass


def _env():
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    # Git must never take optional locks: the IDE works in the same repository.
    env["GIT_OPTIONAL_LOCKS"] = "0"
    # Claude must wait for the Notion connector: otherwise it may start without its tools.
    env["MCP_CONNECTION_NONBLOCKING"] = "false"
    return env


def run(exe, args, cwd, stdin="", timeout=120):
    """Runs a program; stdin is sent as UTF-8 without BOM. Returns (code, out, err).

    On timeout the whole process tree is killed and TimeoutError is raised.
    """
    p = subprocess.Popen([exe] + list(args), cwd=cwd, env=_env(), stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
    try:
        out, err = p.communicate((stdin or "").encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill.exe", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        p.communicate()
        raise TimeoutError(f"Timeout after {timeout}s: {exe}")
    return p.returncode, _decode(out), _decode(err)


def _decode(data):
    # Like the .NET stream reader: a leading BOM is dropped (git show of a file saved with BOM).
    s = data.decode("utf-8", "replace")
    return s[1:] if s.startswith("﻿") else s


def text(repo, args, soft=False, timeout=120):
    """git output; raises GitError on failure, or returns '' with soft=True."""
    code, out, err = run("git.exe", ["-c", "core.quotepath=false"] + list(args), repo, "", timeout)
    if code != 0:
        if soft:
            return ""
        raise GitError(f"git {args[0]} failed ({code}): {err.strip()}")
    return out


def lines(repo, args, soft=False):
    """Non-empty output lines."""
    return [l for l in re.split(r"\r?\n", text(repo, args, soft)) if l != ""]


def fetch(repo, timeout=120):
    """git fetch --all: the only write allowed on the watched repositories."""
    text(repo, ["fetch", "--all", "--quiet"], timeout=timeout)


def read_blobs(repo, ref, files):
    """Contents of files at ref in one git call (cat-file --batch). Missing files are left out."""
    res = CIDict()
    if not files:
        return res
    p = subprocess.run(["git.exe", "cat-file", "--batch"], cwd=repo, env=_env(), capture_output=True,
                       input="".join(f"{ref}:{f}\n" for f in files).encode("utf-8"), creationflags=CREATE_NO_WINDOW)
    data = p.stdout
    pos = 0
    for f in files:
        nl = data.find(b"\n", pos)
        if nl < 0:
            break
        head = data[pos:nl].decode("ascii", "replace").split(" ")
        pos = nl + 1
        if len(head) > 2 and head[1] == "blob":
            size = int(head[2])
            res[f] = data[pos:pos + size].decode("utf-8", "replace")
            pos += size + 1
    return res
