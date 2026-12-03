"""One run on one repository: collects what is new and hands it to the annota skill.

State (state\\<module>-<hash>.json): branch tips, transcript time, hash of the uncommitted work and context.
The first run only records a baseline. A per-repository mutex serializes runs, shared with the PowerShell
version. The state advances only when the last line of Claude's answer is ANNOTA_OK.
Port of the main body of Invoke-Annota.ps1.
"""
import ctypes
import os
import re
import sys
import traceback
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

from . import appconfig, azure, config, fluxcd, gitio, sessions
from .flows import UNCLASSIFIED, FlowScan, unique
from .payload import NL, to_json
from .status import Status
from .util import (BASE, CIDict, contains_ci, culture_sorted, dotnet_strip, len16, like, limit_text, md5_hex,
                   ps_string, read_json, write_log, write_text)

TOOLS = [f"mcp__claude_ai_Notion__notion-{t}" for t in ("create-pages", "update-page", "fetch")]
WIP_FILE = re.compile(r"(\.(java|xml|yml|yaml|properties|json|md|sql|xsd|wsdl|bat|ps1|txt)|Dockerfile)$", re.I)
MUTEX_WAIT_MS = 20 * 60 * 1000


class Stop(Exception):
    """Ends a run early with exit code 0."""


def claude_command():
    """The Claude Code executable. Tests replace this function with a stub."""
    return [str(Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin" / "claude.exe")]


class Mutex:
    """Named Windows mutex Local\\Annota-<key>, the same the PowerShell version takes."""

    def __init__(self, name):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = wintypes.HANDLE
        k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.ReleaseMutex.argtypes = [wintypes.HANDLE]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.k = k
        self.handle = k.CreateMutexW(None, False, name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.owned = False

    def acquire(self, ms):
        # 0 = acquired, 0x80 = abandoned by a run that died: ours now.
        self.owned = self.k.WaitForSingleObject(self.handle, ms) in (0, 0x80)
        return self.owned

    def close(self):
        if self.owned:
            self.k.ReleaseMutex(self.handle)
        self.k.CloseHandle(self.handle)


def resolve(path):
    return os.path.abspath(path).rstrip("\\")


def repo_key(repo_path):
    return md5_hex(repo_path.lower())[:8]


def run(repo_path, trigger="manual", backfill=False, dry_run=False, test_flow="", save_payload="", base=BASE):
    """Runs annota on a repository; returns the exit code."""
    base = Path(base)
    config.ensure_dirs(base)
    cfg = config.load(base)
    dry = bool(dry_run or save_payload or (cfg.get("dryRun") and not test_flow))
    repo_path = resolve(repo_path)
    module = os.path.basename(repo_path)
    is_lib = repo_path.lower() == str(cfg.get("libPath") or "").lower() and cfg.get("libPath") is not None
    if not is_lib and not like(module, cfg.get("modulePattern") or ""):
        write_log(f"{module}: not a module, skipped", base)
        return 0
    key = repo_key(repo_path)
    mutex = Mutex(f"Local\\Annota-{key}")
    try:
        if not mutex.acquire(MUTEX_WAIT_MS):
            raise RuntimeError("another run holds the lock")
        _Run(base, cfg, repo_path, module, is_lib, key, trigger, backfill, dry, test_flow, save_payload).execute()
        return 0
    except Stop:
        return 0
    except Exception as e:
        line = traceback.extract_tb(e.__traceback__)[-1].lineno if e.__traceback__ else 0
        write_log(f"{module}: ERROR line {line}: {e}", base)
        return 1
    finally:
        mutex.close()


class _Run:
    def __init__(self, base, cfg, repo_path, module, is_lib, key, trigger, backfill, dry, test_flow, save_payload):
        self.base, self.cfg, self.path, self.module, self.is_lib = base, cfg, repo_path, module, is_lib
        self.trigger, self.backfill, self.dry, self.test_flow, self.save_payload = trigger, backfill, dry, test_flow, save_payload
        self.state_file = base / "state" / f"{module}-{key}.json"

    def log(self, message):
        write_log(f"{self.module}: {message}", self.base)

    def write_state(self, state):
        write_text(self.state_file, to_json(state))

    # ------------------------------------------------------------------ main
    def execute(self):
        cfg, base = self.cfg, self.base
        started = datetime.now(timezone.utc).replace(tzinfo=None)
        fetch_failed = False
        try:
            gitio.fetch(self.path)
        except Exception as e:
            fetch_failed = True
            self.log(f"fetch failed, using local data: {e}")
        repo = gitio.Repo(self.path, cfg)
        if not repo.my_name and not repo.my_mail:
            raise RuntimeError("git user.name and user.email are not set")
        flow_map = read_json(base / "flows.json")
        template_file = base / "template.md"
        template = dotnet_strip(template_file.read_bytes().decode("utf-8-sig", "replace")) if template_file.exists() else ""
        if not re.search(r"^<h2[ >]|^## ", template, re.I | re.M):
            raise RuntimeError("template.md is missing or has no sections")
        tips, current = repo.tips, repo.current

        # Jira tickets given by the user in chat, stored by set_ticket.
        tickets = CIDict()
        ticket_file = base / "tickets.json"
        if not self.is_lib and ticket_file.exists():
            entry = read_json(ticket_file).get(self.module)
            if entry:
                for k, v in entry.items():
                    tickets[k] = ps_string(v)

        state = read_json(self.state_file) if self.state_file.exists() else None
        if state is None and not self.backfill:
            if self.save_payload:
                self.log("no state, nothing saved")
                raise Stop
            self.write_state(CIDict(refs=tips, transcriptUtc=sessions.format_time(started), wipHash="", context=CIDict()))
            self.log("baseline recorded, nothing annotated")
            raise Stop
        old, since, old_wip = CIDict(), datetime.min, ""
        if state is not None:
            old_wip = ps_string(state.get("wipHash"))
            if not self.backfill:
                for ref, sha in (state.get("refs") or {}).items():
                    # A rewritten branch may have lost its old tip to gc.
                    if gitio.text(self.path, ["rev-parse", "-q", "--verify", f"{sha}^{{commit}}"], soft=True):
                        old[ref] = sha
                since = sessions.parse_time(str(state.get("transcriptUtc")))
        old_shas = unique(old.values())

        shared_refs, stage_refs = repo.shared_refs, repo.stage_refs
        ignored_shas = [tips[r] for r in tips if repo.is_ignored(gitio.branch_name(r))]
        commits = CIDict()

        def add_commit(c, branch):
            if c["sha"] not in commits:
                c["branches"] = []
                commits[c["sha"]] = c
            if branch not in commits[c["sha"]]["branches"]:
                commits[c["sha"]]["branches"].append(branch)

        touched_refs = []
        if self.is_lib:
            for ref in tips:
                for c in repo.commits([tips[ref]], old_shas):
                    if c["mine"]:
                        add_commit(c, gitio.branch_name(ref))
        else:
            # Shared branches: only my commits, compared with their own old tip so arrivals from a feature branch are seen.
            for ref in shared_refs:
                for c in repo.commits([tips[ref]], [old[ref]] if old.get(ref) else old_shas):
                    if c["mine"]:
                        add_commit(c, gitio.branch_name(ref))
            # Branches I touch: every commit not already on a shared or ignored branch.
            base_shas = [tips[r] for r in shared_refs] + ignored_shas
            for ref in tips:
                b = gitio.branch_name(ref)
                if repo.is_shared(b) or repo.is_ignored(b):
                    continue
                own = repo.commits([tips[ref]], base_shas)
                if b.lower() != current.lower() and not any(c["mine"] for c in own):
                    continue
                touched_refs.append(ref)
                seen = [old[ref]] if old.get(ref) else old_shas
                for c in repo.commits([tips[ref]], base_shas + seen):
                    add_commit(c, b)

        # Work in progress: collected on close; cleared by any run once the tree is clean.
        wip, new_wip, wip_files = "", old_wip, []
        # On shared branches only commits count: uncommitted work there is never reported.
        wip_allowed = not repo.is_ignored(current) and not repo.is_shared(current)
        status = gitio.lines(self.path, ["status", "--porcelain", "-uall"])
        if not status:
            new_wip = ""
        elif wip_allowed and self.trigger.lower() != "hourly":
            wip_files = [re.sub(r"^.* -> ", "", s[3:]).strip('"') for s in status]
            wip = gitio.text(self.path, ["diff", "HEAD", "--no-color", "--no-ext-diff"], soft=True)
            for s in status:
                if not s.startswith("??"):
                    continue
                rel = s[3:].strip('"')
                full = Path(self.path) / rel
                if WIP_FILE.search(rel) and full.is_file() and full.stat().st_size < 200 * 1024:
                    wip += f"\n+++ new file: {rel}\n" + full.read_bytes().decode("utf-8-sig", "replace")
            new_wip = md5_hex("\n".join(status) + wip)
        wip_state = "unchanged" if new_wip.lower() == old_wip.lower() else "changed" if new_wip else "cleared"

        # Data shown on each page that can change without commits: ticket, status, overlays.
        pages, flux, context, context_changed, hashes = CIDict(), None, CIDict(), [], None
        if state is not None and state.get("context"):
            for k, v in state["context"].items():
                context[k] = ps_string(v)
        data_only = not commits and wip_state == "unchanged"
        scan = FlowScan(repo, flow_map)
        refs = touched_refs + shared_refs
        if not self.is_lib and (not data_only or context):
            flux = fluxcd.stages(cfg, self.module, base)
            app_cfg = None
            try:
                app_cfg = appconfig.read(cfg, self.module, base)
            except Exception as e:
                self.log(f"integration common data not read: {e}")
            scan.find(refs, worktree=bool(wip))
            st = Status(repo, scan)
            in_stage = st.stage_names()
            jira = cfg.get("jiraBrowseUrl")
            for flow in scan.flows:
                # Accept only plain keys: the file can be edited by hand.
                keys = re.findall(r"\b[A-Z][A-Z0-9_]*-\d+\b", tickets.get(flow.name) or "")
                links = [f"[{k}]({jira}{k})" if jira else k for k in keys]
                page = CIDict(platform=scan.platforms.get(flow.name), ticket=", ".join(links) if links else "UNKNOWN",
                              status=st.stage_status(flow, flux, in_stage, refs), mergeTables=st.merge_tables(flow, refs))
                if app_cfg is not None:
                    # APP_CONFIGURATION keys this flow reads ("key." + the property name), with the same filter as the FluxCD values.
                    ac = CIDict()
                    for s, values in app_cfg.items():
                        ac[s] = CIDict((k, v) for k, v in values.items()
                                       if fluxcd.is_safe_value(k, v) and contains_ci(scan.key_flows(re.sub(r"^key\.", "", k, flags=re.I)), flow.name))
                    page["appConfig"] = ac
                if scan.platforms.get(flow.name) == "Azure Functions":
                    # Only the addresses this flow's code reads, with the same filter as the FluxCD values.
                    az = CIDict()
                    for s, e in self.azure_stages(repo).items():
                        # The function app exists on that stage, but this flow may not have reached it yet.
                        az[s] = CIDict(present=e["present"] and contains_ci(in_stage.get(s) or [], flow.name), exposedBase=e["exposedBase"],
                                       values=CIDict((k, v) for k, v in e["values"].items()
                                                     if fluxcd.is_safe_value(k, v) and contains_ci(scan.key_flows(k), flow.name)))
                    page["azure"] = az
                pages[flow.name] = page
            # Without fluxcd the comparison would be meaningless; configured but unreadable data must not look like a change.
            if flux is not None and (app_cfg is not None or not cfg.get("appConfigPath")):
                flux_json = to_json(flux, compress=True)
                hashes = CIDict((n, md5_hex(to_json(pages[n], compress=True) + flux_json)) for n in pages)
                context_changed = culture_sorted([k for k in context if hashes.get(k) and hashes[k].lower() != context[k].lower()])
                for n in context_changed:
                    context[n] = hashes[n]

        if data_only and not context_changed:
            self.log(f"nothing new ({self.trigger})")
            # Keep tips fresh, so irrelevant commits are not re-read every hour.
            if state is not None and not self.dry and not self.backfill and not self.test_flow and not fetch_failed:
                state["refs"] = tips
                self.write_state(state)
            raise Stop

        payload, talk, touched, annotated, sorted_commits = self.build(
            repo, scan, cfg, template, commits, old_shas, wip, wip_files, status, wip_state, fetch_failed,
            pages, flux, context_changed, data_only, since, started)

        if self.dry:
            # Transcripts are only counted here: they must not be saved anywhere.
            preview = Path(self.save_payload) if self.save_payload else base / "out" / f"{self.module}-{self.trigger}.md"
            shown = payload[:len(payload) - len(talk) - len(NL)]
            write_text(preview, shown + f"[{len16(talk)} characters, not saved]")
            self.log(f"DRY RUN {self.trigger} commits={len(commits)} wip={wip_state} flows=[{', '.join(touched)}] "
                     f"sessions={len16(talk)} chars={len16(payload)}")
            raise Stop

        out = self.ask_claude(payload)
        if flux is not None and hashes is not None:
            for n in annotated:
                if hashes.get(n):
                    context[n] = hashes[n]
        if self.test_flow:
            # The page now exists: follow its data from here on.
            if state is not None:
                state["context"] = context
                self.write_state(state)
            self.log(f"test annotation of {self.test_flow} written")
            print(out)
            raise Stop
        talk_utc = sessions.format_time(started)
        if data_only and state is not None:
            # Sessions not consumed: keep the old time (already in this format when a run wrote it).
            old_utc = str(state.get("transcriptUtc"))
            talk_utc = old_utc if re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{7}Z$", old_utc) else sessions.format_time(sessions.parse_time(old_utc))
        self.write_state(CIDict(refs=tips, transcriptUtc=talk_utc, wipHash=new_wip, context=context))
        self.log(f"annotated ({self.trigger})")

    def azure_stages(self, repo):
        if not hasattr(self, "_azure"):
            self._azure = azure.stages(repo)
        return self._azure

    # ------------------------------------------------------------------ payload
    def build(self, repo, scan, cfg, template, commits, old_shas, wip, wip_files, status, wip_state, fetch_failed,
              pages, flux, context_changed, data_only, since, started):
        """/annota payload: HEADER, TEMPLATE, COMMITS, DIFFS, WORK IN PROGRESS, SOURCE, SESSIONS."""
        tips, stage_refs, current = repo.tips, repo.stage_refs, repo.current
        head = CIDict(module=self.module, kind="library" if self.is_lib else "module", trigger=self.trigger,
                      date=datetime.now().strftime("%Y-%m-%d"), currentBranch=current, workInProgress=wip_state,
                      fetchFailed=fetch_failed, notionParentPage=cfg.get("notionParentPage"),
                      knownFlows=[f.name for f in scan.flows], branchExists=CIDict(), contextChanged=context_changed,
                      pages=pages, fluxcd=flux)
        # A missing branch means "not foreseen", not "late".
        for stage in stage_refs:
            head["branchExists"][stage] = bool(stage_refs[stage])
        parts = ["## HEADER", to_json(head), "## TEMPLATE", template]

        touched = []
        diff_text = ""
        max_diff = int(cfg.get("maxDiffChars") or 0)
        sorted_commits = sorted(commits.values(), key=lambda c: sessions.parse_time(c["date"]))
        parts.append("## COMMITS (context only, never list them in the notes)")
        for c in sorted_commits:
            files = gitio.lines(self.path, ["show", "--format=", "--name-only", c["sha"]])
            names = unique(n for b in c["branches"] for n in scan.flow_names(files, b, c["sha"]))
            if self.test_flow and not contains_ci(names, self.test_flow):
                continue
            if self.test_flow:
                names = [self.test_flow]
            # A branch match beats the fallback.
            if len(names) > 1:
                names = [n for n in names if n.lower() != UNCLASSIFIED.lower()]
            for n in names:
                if n not in touched:
                    touched.append(n)
            present = [s for s in stage_refs if any(repo.is_ancestor(c["sha"], tips[r]) for r in stage_refs[s])]
            seen = any(repo.is_ancestor(c["sha"], o) for o in old_shas)
            body = dotnet_strip(gitio.text(self.path, ["log", "-1", "--format=%b", c["sha"]]))
            parts.append(to_json(CIDict(date=c["date"], author="me" if c["mine"] else c["author"], subject=c["subject"], body=body,
                                        branches=c["branches"], presentIn=present, flows=names, alreadyAnnotated=seen, files=files),
                                 compress=True))
            if not seen and len16(diff_text) < max_diff:
                diff_text += f"### {c['date']} {c['subject']}{NL}" + gitio.text(self.path, ["show", "--format=", "--no-color", "--no-ext-diff", c["sha"]]) + NL
        parts += ["## DIFFS", limit_text(diff_text, max_diff)]
        if wip:
            wip_flows = scan.flow_names(wip_files, current)
            for n in wip_flows:
                if n not in touched:
                    touched.append(n)
            parts += [f"## WORK IN PROGRESS (not committed) flows={', '.join(wip_flows)}", "\n".join(status), limit_text(wip, max_diff)]

        # Current source of the touched flows, to explain how they work.
        annotated = [t for t in touched if t.lower() != UNCLASSIFIED.lower()]
        for n in context_changed:
            if not self.test_flow and n not in touched:
                touched.append(n)
        if not self.is_lib and touched:
            ref_branch = current
            # With no work to describe, the most recent shared branch that has the flow is the reference.
            if data_only:
                first = next((r for refs in stage_refs.values() for r in refs), None)
                if first:
                    ref_branch = gitio.branch_name(first)
            if sorted_commits:
                ref_branch = sorted_commits[-1]["branches"][0]
            names = [r for r in (f"refs/heads/{ref_branch}", f"refs/remotes/origin/{ref_branch}") if tips.get(r)]
            if names:
                # Prefer the side that contains the other.
                ref = names[1] if len(names) == 2 and repo.is_ancestor(names[0], names[1]) else names[0]
                max_src = int(cfg.get("maxSourceChars") or 0)
                sel = [p for f in scan.flows if contains_ci(touched, f.name) for p in f.paths]
                files = [f for f in gitio.lines(self.path, ["ls-tree", "-r", "--name-only", ref]) if like(f, "src/main/*")]
                first = [f for f in files if any(p in "/" + f for p in sel)]
                rest = [f for f in files if re.search(r"/shared/|application\.yml$", f, re.I)]
                src = ""
                for f in first + rest:
                    if re.search(r"\.gitkeep$|package-info\.java$", f, re.I):
                        continue
                    if len16(src) >= max_src:
                        break
                    src += f"### {f}{NL}" + gitio.text(self.path, ["show", f"{ref}:{f}"], soft=True) + NL
                parts += [f"## SOURCE ({ref_branch})", limit_text(src, max_src)]
        # A data-only run must not consume the sessions: the next commit needs them.
        talk = "" if data_only else sessions.read(self.path, since, started, int(cfg.get("maxTranscriptChars") or 0))
        parts += ["## SESSIONS (only to understand the reasons, never copy into the notes)", talk]
        return "".join(p + NL for p in parts), talk, touched, annotated, sorted_commits

    # ------------------------------------------------------------------ Claude
    def ask_claude(self, payload):
        skill = self.cfg.get("skill")
        if not (Path(os.environ.get("USERPROFILE", "")) / ".claude" / "skills" / str(skill) / "SKILL.md").exists():
            raise RuntimeError(f"skill '{skill}' is missing")
        # Claude starts outside this repository, so its CLAUDE.md is not loaded into every annotation.
        run_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Annota" / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        cmd = claude_command()
        args = cmd[1:] + ["-p", "--model", str(self.cfg.get("model")), "--permission-mode", "dontAsk", "--no-session-persistence",
                          "--tools", "Skill,ToolSearch", "--allowedTools", f"Skill({skill})", "ToolSearch"] + TOOLS
        code, out, err = gitio.run(cmd[0], args, str(run_dir), f"/{skill}\n\n{payload}", int(self.cfg.get("claudeTimeoutSeconds") or 120))
        # The skill must end its answer with ANNOTA_OK, only after re-reading what it wrote.
        if code != 0 or not re.search(r"^ANNOTA_OK\s*\Z", dotnet_strip(out, end_only=True), re.I | re.M):
            raise RuntimeError(f"claude failed (exit {code}): {limit_text(dotnet_strip(out + err), 500)}")
        return out
