# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

See `README.md` for the purpose, rules on what gets noted, setup and `config.json` keys.

## Commands

There is no build or linter.

```powershell
# Preview without calling Claude or advancing the state (add --backfill for the whole history)
python annota_run.py <repo> --dry-run

# Real annotation of one flow: WRITES TO NOTION even when dryRun is true
python annota_run.py <repo> --backfill --test-flow <flow>

# Tests: about 6 minutes, stubbed Claude, nothing reaches Notion or the real installation
python -m unittest
python -m unittest tests.test_flows
```

The scheduled tasks run these same files: an edit is live at the next run. The watcher is the exception: it loads code and config at start, so restart the `Annota-Watcher` task (or run `python install.py`) after changing `annota_watch.py`, `annota\watcher.py` or the config keys it uses.

Develop on a branch in a separate worktree: changing branch in the installed folder changes what the tasks run.

## Architecture

`annota_all.py` (hourly) and `annota_watch.py` (project closed, `annota\watcher.py`) both start one `annota_run.py` process per repository; `annota\runner.py` does all the work:

- **State** (`state\<module>-<hash>.json`): branch tips, transcript time, hash of the uncommitted work and `context`. The first run only records a baseline. A per-repository mutex serializes runs.
- **Context**: one hash per annotated flow over ticket, status and overlays. A changed hash triggers a run without commits; such a run must not consume the sessions (`transcriptUtc` stays).
- **Status**: derived from the remote stage branches, where `release` means Prod. `Status.pending_work` decides "Parziale" and handles cherry-pick and squash merges. A missing branch falls back to the overlay. `Status.merge_tables` adds, per flow, the newest commit day up to which all my commits reached each stage (ancestry, or the same file content for cherry-picks and squashes); the skill puts a small table under that day in "Modifiche fatte da me".
- **`annota\fluxcd.py`**: parses the Kustomize overlays with `git show` on `fluxRef`. `is_safe_value` is the filter that keeps credentials, databases and caches out of the payload. If FluxCD is unreadable it returns `None` and context changes are not evaluated.
- **Flow of a file** (`annota\flows.py`, `FlowScan.find`, `flow_names`): no naming convention is assumed, except that Azure functions with the same number are one flow (`_group_functions`, also used by `set_ticket.py`; a function with two numbers belongs to both flows). From each `@LogFlow`/`@FunctionName` class, `flow_files` follows the class names it uses (and implementations of reached interfaces, never the other subclasses of a reached base class) inside the module; a file reached by more than `maxFlowsPerFile` flows (default 3) on any scanned ref is infrastructure and is neither assigned nor crossed. These are only candidates: the skill checks in the diff whether a commit was really made for each of them. A changed configuration key goes to the flows whose code reads it (`key_flows`). Then `flows.json` branches, then the only flow of a working branch (`branch_flows`). Otherwise "Da classificare".
- **Azure Functions** (`annota\azure.py`): per stage, from that stage's branch, the exposed base URL (swagger `servers`, else `pom.xml` `functionAppName` with `${env}`, plus `host.json` `routePrefix`, default `api`) and `application[-<env>].properties`. Each flow gets only the keys its code reads, filtered by `is_safe_value`.
- **`annota\appconfig.py`**: replays the Liquibase changesets of `appConfigPath` per environment (include order, `context`, `ignore`) on an in-memory `APP_CONFIGURATION`: `INSERT ... VALUES`, `UPDATE ... SET ... WHERE`, `DELETE ... WHERE` with `AND`-ed equalities. Anything else is skipped and counted in the log. The result per module is cached in `state\appconfig.json` by commit. Each flow gets the `key.<property>` rows its code reads.
- **Payload**: `/annota` plus HEADER, TEMPLATE, COMMITS, DIFFS, WORK IN PROGRESS, SOURCE, SESSIONS, sent on stdin to `claude -p` with only the Notion create, update and fetch tools allowed.

Responsibilities are split: scripts decide facts, `template.md` the page structure, and `skill\SKILL.md` the fixed rules. Claude runs the copy in `~\.claude\skills\annota`: after editing the skill run `python install.py`, or copy it. Renaming a HEADER key or section requires updating the skill too.

`install.py` and `uninstall.py` are the guided setup and removal; their messages are in Italian, with the helpers of `annota\ui.py`. `find_repos` mirrors `config.module_repos`: change them together. Task registration is in `annota\tasks.py` (`schtasks` with XML, `pythonw.exe`, no console); it also stops the watcher of this folder, the PowerShell one of older versions included. `set_ticket.py` links Jira tickets to a flow in `tickets.json`. `uninstall.py` removes only the tasks whose action points to this folder, which keeps the tests away from a real installation.

## Constraints

- Python standard library only, Python 3.9 or later. `template.md` and the skill are UTF-8.
- The payload must stay byte for byte what the PowerShell version wrote (`ConvertTo-Json` of 5.1, case-insensitive keys, culture sort): the context hashes depend on it. `tests\fixtures\payloads` and `tests\fixtures\powershell.json` hold the recorded results.
- Claude's stdin has no BOM: a BOM hides the leading `/annota`.
- Under `pythonw.exe` there is no console: child processes get `DEVNULL`, and printing must not fail.
- Claude starts in `%LOCALAPPDATA%\Annota\run`, outside this repository, so this file is not loaded into annotations.
- The tests replace `runner.claude_command` to inject the stub: keep that function.
- Success requires `ANNOTA_OK` as the last output line. Never advance the state otherwise.
- FluxCD and the watched repositories are read only: fetch is the only allowed Git write.
- Transcripts must never be saved, not even in previews.
- Uncommitted work on shared or ignored branches is never noted.
