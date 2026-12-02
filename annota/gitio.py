"""git (and other programs) as external processes.

Output is read as UTF-8 and returned as is, without newline translation: the payload carries it unchanged.
"""
import os
import re
import subprocess

from .util import CIDict, as_list, contains_ci

CREATE_NO_WINDOW = 0x08000000
SEP = "\x1f"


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


def branch_name(ref):
    """refs/heads/x and refs/remotes/<remote>/x are both branch x."""
    return re.sub(r"^refs/remotes/[^/]+/", "", re.sub(r"^refs/heads/", "", ref, flags=re.I), flags=re.I)


class Repo:
    """A watched repository as one run sees it: branch tips, current branch, identity and stage branches.

    Tips keep the for-each-ref order (the PowerShell version used an unordered hashtable).
    """

    def __init__(self, path, cfg):
        self.path = str(path)
        self.module = os.path.basename(self.path.rstrip("\\/"))
        self.cfg = cfg
        self.tips = CIDict()
        for l in lines(self.path, ["for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes"]):
            sha, ref = l.split(" ", 1)
            if not re.match(r"^refs/remotes/[^/]+/HEAD$", ref, re.I):
                self.tips[ref] = sha
        self.current = text(self.path, ["symbolic-ref", "--short", "-q", "HEAD"], soft=True).strip()
        self.my_name = text(self.path, ["config", "user.name"], soft=True).strip()
        self.my_mail = text(self.path, ["config", "user.email"], soft=True).strip()
        shared = cfg.get("sharedBranches") or {}
        self.shared_names = [b for s in shared for b in as_list(shared[s])]
        self.ignored = as_list(cfg.get("ignoredBranches"))
        self.shared_refs = [r for r in self.tips if contains_ci(self.shared_names, branch_name(r))]
        # Shared branches as published on the remote, by stage (dev, preprod, release).
        self.stage_refs = CIDict((s, [r for r in self.shared_refs if r.lower().startswith("refs/remotes/")
                                      and contains_ci(as_list(shared[s]), branch_name(r))]) for s in shared)

    def is_shared(self, branch):
        return contains_ci(self.shared_names, branch)

    def is_ignored(self, branch):
        return contains_ci(self.ignored, branch)

    def is_mine(self, name, mail):
        return bool((self.my_mail and (mail or "").lower() == self.my_mail.lower())
                    or (self.my_name and (name or "").lower() == self.my_name.lower()))

    def is_ancestor(self, a, b):
        return run("git.exe", ["merge-base", "--is-ancestor", a, b], self.path)[0] == 0

    def commits(self, include, exclude=()):
        """Commit metadata reachable from include and not from exclude, without merges."""
        revs = list(include) + ["^" + x for x in exclude if x]
        res = []
        for l in lines(self.path, ["log", "--no-merges", f"--format=%H{SEP}%an{SEP}%ae{SEP}%aI{SEP}%s"] + revs + ["--"]):
            f = l.split(SEP)
            res.append({"sha": f[0], "author": f[1], "email": f[2], "date": f[3], "subject": f[4], "mine": self.is_mine(f[1], f[2])})
        return res
