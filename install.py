"""Guided setup: checks the requirements, writes config.json, installs the skill and registers the scheduled tasks.

Standard library only. Safe to run again: current values are the defaults.
"""
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"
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


def ask(label, default="", check=None, problem=""):
    while True:
        answer = input(f"{label} [{default}]: " if default else f"{label}: ").strip().strip('"')
        answer = answer or str(default)
        if answer == "-":  # clears an optional value
            answer = ""
        if check is None or check(answer):
            return answer
        print(f"  {problem}")


def ask_yes_no(label, default):
    while True:
        answer = input(f"{label} ({'Y/n' if default else 'y/N'}): ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes", "s", "si"):
            return True
        if answer in ("n", "no"):
            return False


def is_repo(path):
    return (Path(path) / ".git").exists()


def optional_repo(path):
    return not path or is_repo(path)


def page_id(text):
    """The ID is the last 32 hex digits of a page link, with or without dashes."""
    path = re.split(r"[?#]", text)[0].replace("-", "")
    match = re.search(r"([0-9a-fA-F]{32})/?$", path)
    return str(uuid.UUID(match.group(1))) if match else ""


def jira_prefix(site):
    return re.sub(r"/(browse/?)?$", "", site) + "/browse/" if site else ""


def find_repos(folder, pattern, depth=0):
    """Same rules as Get-ModuleRepos in Annota.Common.ps1."""
    found = []
    try:
        children = sorted(p for p in Path(folder).iterdir() if p.is_dir())
    except OSError:
        return found
    for child in children:
        if is_repo(child):
            if fnmatch.fnmatch(child.name.lower(), pattern.lower()):
                found.append(child)
        elif depth < 4:
            found += find_repos(child, pattern, depth + 1)
    return found


def write_text(path, text):
    """UTF-8 without BOM, never half written."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def check_requirements():
    if sys.platform != "win32":
        sys.exit("Windows is required")
    claude = Path.home() / ".local" / "bin" / "claude.exe"
    if not shutil.which("git"):
        sys.exit("git is missing: install Git for Windows")
    print("  git: ok")
    if not claude.exists():
        sys.exit(f"Claude Code is missing: expected {claude}")
    print("  Claude Code: ok")
    name = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True)
    if not name.stdout.strip():
        print("  git user.name is not set globally: it is needed to recognize your commits")
    print("  Not checked: Claude Code must be logged in and have the Notion connector (claude.ai > Settings > Connectors)")


def configure():
    cfg = json.loads(json.dumps(DEFAULTS))
    known = CONFIG_FILE.exists()
    if known:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))

    cfg["root"] = ask("Folder that contains your repositories", cfg["root"],
                      lambda v: v and Path(v).is_dir(), "This folder does not exist")
    cfg["modulePattern"] = ask("Name pattern of the repositories to note", cfg["modulePattern"], bool, "A pattern is required")
    cfg["libPath"] = ask("Shared library repository (optional)", cfg["libPath"], optional_repo, "Not a git repository")
    print("  Create an empty Notion page: the diary is written inside it.")
    cfg["notionParentPage"] = page_id(ask("Link or ID of that Notion page", cfg["notionParentPage"],
                                          page_id, "No page ID found in this text"))
    print("  Without FluxCD, versions and addresses are unknown, and ticket changes are noted only with new work.")
    cfg["fluxPath"] = ask("FluxCD repository (optional, only read)", cfg["fluxPath"], optional_repo, "Not a git repository")
    if cfg["fluxPath"]:
        cfg["fluxRef"] = ask("FluxCD ref to read", cfg["fluxRef"], lambda v: v and not v.startswith("-"), "A ref is required")
    print("  The Liquibase repository of the APP_CONFIGURATION table resolves ${key...} addresses.")
    cfg["appConfigPath"] = ask("Integration common data repository (optional, only read)", cfg["appConfigPath"], optional_repo, "Not a git repository")
    if cfg["appConfigPath"]:
        cfg["appConfigRef"] = ask("Integration common data ref to read", cfg["appConfigRef"], lambda v: v and not v.startswith("-"), "A ref is required")
    cfg["jiraBrowseUrl"] = jira_prefix(ask("Jira site, e.g. https://example.atlassian.net (optional)", cfg["jiraBrowseUrl"],
                                           lambda v: not v or re.fullmatch(r"https://[^/\s]+(/\S*)?", v), "Must start with https://"))
    cfg["dryRun"] = ask_yes_no("Preview mode? (no Claude calls, nothing written to Notion)", bool(cfg["dryRun"]))

    repos = find_repos(cfg["root"], cfg["modulePattern"])
    print(f"  Repositories found: {len(repos)}")
    for repo in repos:
        print(f"    {repo}")
    if not ask_yes_no("Save this configuration?", True):
        sys.exit("Nothing saved.")
    if known:
        shutil.copy2(CONFIG_FILE, CONFIG_FILE.with_name("config.json.bak"))
    write_text(CONFIG_FILE, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
    flows = BASE / "flows.json"
    if not flows.exists():
        write_text(flows, "{}\n")
    return cfg


def install_skill(name):
    source = BASE / "skill" / "SKILL.md"
    target = Path.home() / ".claude" / "skills" / name / "SKILL.md"
    if target.exists():
        # Git may change the line endings.
        if source.read_text(encoding="utf-8-sig") == target.read_text(encoding="utf-8-sig", errors="replace"):
            print("  already up to date")
            return
        if not ask_yes_no("  The installed skill is different. Replace it? (a .bak copy is kept)", False):
            return
        shutil.copy2(target, target.with_name("SKILL.md.bak"))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    print(f"  installed in {target}")


def register_tasks():
    print("  Hourly run (Mon-Fri, 9-18) and IntelliJ watcher, for the current user.")
    if not ask_yes_no("Register and start them now?", True):
        print("  skipped: run Install-Annota.ps1 when ready")
        return
    done = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(BASE / "Install-Annota.ps1")])
    if done.returncode:
        sys.exit("The scheduled tasks were not registered.")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    if not sys.stdin.isatty():
        # Piped answers may start with a BOM, which would spoil the first one.
        sys.stdin.reconfigure(encoding="utf-8-sig")
    print("\n1/5 Requirements")
    check_requirements()
    print("\n2/5 Configuration (Enter keeps the value in brackets, - clears an optional one)")
    cfg = configure()
    print("\n3/5 Skill")
    install_skill(cfg["skill"])
    print("\n4/5 Jira tickets in chat")
    print("  To let Claude Code link a ticket when you mention it, add this to ~\\.claude\\CLAUDE.md:")
    print(f"    When I give you the Jira ticket of a flow, run: & '{BASE / 'Set-Ticket.ps1'}' -Module <repository> -Flow <flow> -Ticket <key>")
    print("\n5/5 Scheduled tasks")
    register_tasks()
    print("\nDone. The first run of each repository only records its starting point.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nInterrupted.")
