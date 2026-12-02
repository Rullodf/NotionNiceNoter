"""config.json: reading, default values and the module repositories it points to."""
from collections import deque
from pathlib import Path

from .util import BASE, like, read_json

CONFIG_FILE = "config.json"
# Values written by the guided setup. A key missing from config.json is not filled from here: the
# runs treat it as empty, like the PowerShell version did.
DEFAULTS = {
    "dryRun": True,
    "root": "",
    "modulePattern": "api-*",
    "libPath": "",
    "model": "claude-sonnet-5-5",
    "skill": "annota",
    "notionParentPage": "",
    "fluxPath": "",
    "fluxRef": "origin/main",
    "fluxOverlays": {"dev": ["dev"], "preprod": ["preprod", "pre"], "release": ["prod"]},
    "appConfigPath": "",
    "appConfigRef": "origin/main",
    "jiraBrowseUrl": "",
    "sharedBranches": {"dev": ["dev", "develop"], "preprod": ["preprod"], "release": ["release"]},
    "ignoredBranches": ["main", "master"],
    "pollSeconds": 3,
    "missesBeforeClose": 2,
    "claudeTimeoutSeconds": 900,
    "maxDiffChars": 120000,
    "maxSourceChars": 80000,
    "maxTranscriptChars": 20000,
}
# A file reached by more flows than this is infrastructure.
MAX_FLOWS_PER_FILE = 3


def ensure_dirs(base=BASE):
    for d in ("state", "out", "logs"):
        (Path(base) / d).mkdir(parents=True, exist_ok=True)


def load(base=BASE):
    """config.json as written, with case-insensitive keys."""
    cfg = read_json(Path(base) / CONFIG_FILE)
    if not cfg.get("maxFlowsPerFile"):
        cfg["maxFlowsPerFile"] = MAX_FLOWS_PER_FILE
    return cfg


def module_repos(cfg):
    """Folders below root that are git repositories matching modulePattern, up to 4 levels, breadth first."""
    found = []
    if not cfg.get("root"):
        return found
    todo = deque([(Path(cfg["root"]), 0)])
    while todo:
        folder, depth = todo.popleft()
        try:
            children = sorted((p for p in folder.iterdir() if p.is_dir()), key=lambda p: p.name.lower())
        except OSError:
            continue
        for d in children:
            is_repo = (d / ".git").exists()
            if is_repo and like(d.name, cfg.get("modulePattern") or ""):
                found.append(d)
            elif not is_repo and depth < 4:
                todo.append((d, depth + 1))
    return found
