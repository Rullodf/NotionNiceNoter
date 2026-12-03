"""Shared by the unit tests: sandboxed git, the fixture repositories and the recorded PowerShell results."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUNDLES = REPO / "tests" / "fixtures" / "repos"


def sandbox_git(tmp):
    """Git without the user's or the system's configuration, so the tests do not depend on them."""
    cfg = Path(tmp) / "gitconfig"
    cfg.write_text("[user]\nname = Me\nemail = me@x.it\n[init]\ndefaultBranch = main\n[core]\nautocrlf = false\n", encoding="ascii")
    os.environ["GIT_CONFIG_GLOBAL"] = str(cfg)
    os.environ["GIT_CONFIG_NOSYSTEM"] = "1"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo)] + list(args), check=True, capture_output=True).stdout.decode("utf-8")


def clone(name, dest):
    """Clones a fixture repository; local-only branches become local branches."""
    bundle = str(BUNDLES / f"{name}.bundle")
    subprocess.run(["git", "clone", "-q", bundle, str(dest)], check=True, capture_output=True)
    git(dest, "fetch", "-q", bundle, "refs/local/*:refs/heads/*")
    return Path(dest)


def ordered(value):
    """JSON value with key order kept (as lists of pairs), to compare order too."""
    return json.loads(json.dumps(value, ensure_ascii=False), object_pairs_hook=lambda pairs: [[k, v] for k, v in pairs])


def powershell(name):
    """What the PowerShell version returned for the same input, recorded before it was removed (ordered like ordered())."""
    return json.loads((REPO / "tests" / "fixtures" / "powershell.json").read_text(encoding="utf-8"))[name]


def tempdir(test):
    d = tempfile.mkdtemp(prefix="annota-test-")
    test.addCleanup(shutil.rmtree, d, True)
    return Path(d)
