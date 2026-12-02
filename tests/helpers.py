"""Shared by the unit tests: sandboxed git, the fixture repositories and the PowerShell version for parity checks."""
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


def run_powershell(expression, cfg, workdir):
    """Evaluates an expression with the PowerShell scripts loaded and $cfg set; returns its JSON value (ordered).

    The scripts run from a copy in workdir, so their state and log folders stay there.
    """
    work = Path(workdir)
    work.mkdir(parents=True, exist_ok=True)
    for f in REPO.glob("Annota.*.ps1"):
        shutil.copy(f, work)
    (work / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = work / "run.ps1"
    script.write_text(
        "$ErrorActionPreference = 'Stop'\n"
        f". '{work}\\Annota.Common.ps1'; . '{work}\\Annota.Flux.ps1'; . '{work}\\Annota.AppConfig.ps1'\n"
        f"$cfg = Read-Json '{work}\\cfg.json'\n"
        f"$r = & {{ {expression} }}\n"
        f"[IO.File]::WriteAllText('{work}\\out.json', ($r | ConvertTo-Json -Depth 10 -Compress), $Utf8)\n",
        encoding="utf-8-sig")  # Windows PowerShell reads a BOM-less script as ANSI
    p = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace"))
    return json.loads((work / "out.json").read_text(encoding="utf-8"), object_pairs_hook=lambda pairs: [[k, v] for k, v in pairs])


def tempdir(test):
    d = tempfile.mkdtemp(prefix="annota-test-")
    test.addCleanup(shutil.rmtree, d, True)
    return Path(d)
