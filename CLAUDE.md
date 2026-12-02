# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

See `README.md` for the purpose, rules on what gets noted, setup and `config.json` keys.

## Commands

There is no build or linter.

```powershell
# Preview without calling Claude or advancing the state (add -Backfill for the whole history)
.\Invoke-Annota.ps1 -RepoPath <repo> -DryRun

# Real annotation of one flow: WRITES TO NOTION even when dryRun is true
.\Invoke-Annota.ps1 -RepoPath <repo> -Backfill -TestFlow <flow>

# Tests: end to end, about 3 minutes, stubbed Claude. Checks depend on each other, so -Filter only limits the output
.\tests\Run-Tests.ps1
.\tests\Run-Tests.ps1 -Filter 'flux*'

# Syntax check
$e = $null; [void][Management.Automation.Language.Parser]::ParseFile("$PWD\Invoke-Annota.ps1", [ref]$null, [ref]$e); $e
```

The scheduled tasks run these same files: an edit is live at the next run. `Watch-IntelliJ.ps1` is the exception: it loads code and config at start, so restart the `Annota-Watcher` task after changing it, `Annota.Common.ps1` or the config keys it uses.

## Architecture

`Invoke-AnnotaAll.ps1` (hourly) and `Watch-IntelliJ.ps1` (project closed) both start one `Invoke-Annota.ps1` process per repository, which does all the work:

- **State** (`state\<module>-<hash>.json`): branch tips, transcript time, hash of the uncommitted work and `context`. The first run only records a baseline. A per-repository mutex serializes runs.
- **Context**: one hash per annotated flow over ticket, status and overlays. A changed hash triggers a run without commits; such a run must not consume the sessions (`transcriptUtc` stays).
- **Status**: derived from the remote stage branches, where `release` means Prod. `Test-PendingWork` decides "Parziale" and handles cherry-pick and squash merges. A missing branch falls back to the overlay. `Get-MergeTables` adds, per flow, the newest commit day up to which all my commits reached each stage (ancestry, or the same file content for cherry-picks and squashes); the skill puts a small table under that day in "Modifiche fatte da me".
- **`Annota.Flux.ps1`**: parses the Kustomize overlays with `git show` on `fluxRef`. `Test-FluxValue` is the filter that keeps credentials, databases and caches out of the payload. If FluxCD is unreadable it returns `$null` and context changes are not evaluated.
- **Flow of a file** (`Find-Flows`, `Get-FlowNames`): no naming convention is assumed. From each `@LogFlow`/`@FunctionName` class, `Get-FlowFiles` follows the class names it uses (and implementations of reached interfaces) inside the module; a file reached by more than `maxFlowsPerFile` flows (default 3) is infrastructure and is neither assigned nor crossed. A changed configuration key goes to the flows whose code reads it (`Get-KeyFlows`). Then `flows.json` branches, then the only flow of a working branch (`Get-BranchFlows`). Otherwise "Da classificare".
- **Azure Functions** (`Get-AzureStages`): per stage, from that stage's branch, the exposed base URL (swagger `servers`, else `pom.xml` `functionAppName` with `${env}`, plus `host.json` `routePrefix`, default `api`) and `application[-<env>].properties`. Each flow gets only the keys its code reads, filtered by `Test-FluxValue`.
- **`Annota.AppConfig.ps1`**: replays the Liquibase changesets of `appConfigPath` per environment (include order, `context`, `ignore`) on an in-memory `APP_CONFIGURATION`: `INSERT ... VALUES`, `UPDATE ... SET ... WHERE`, `DELETE ... WHERE` with `AND`-ed equalities. Anything else is skipped and counted in the log. The result per module is cached in `state\appconfig.json` by commit. Each flow gets the `key.<property>` rows its code reads.
- **Payload**: `/annota` plus HEADER, TEMPLATE, COMMITS, DIFFS, WORK IN PROGRESS, SOURCE, SESSIONS, sent on stdin to `claude -p` with only the Notion create, update and fetch tools allowed.

Responsibilities are split: scripts decide facts, `template.md` the page structure, and `skill\SKILL.md` the fixed rules. Claude runs the copy in `~\.claude\skills\annota`: after editing the skill run `python install.py`, or copy it. Renaming a HEADER key or section requires updating the skill too.

`install.py` and `uninstall.py` are the guided setup and removal (standard library only). `find_repos` mirrors `Get-ModuleRepos`: change them together. Task registration is delegated to `Install-Annota.ps1`. `uninstall.py` removes only the tasks whose action points to this folder, which keeps the tests away from a real installation.

## Constraints

- Scripts run on Windows PowerShell 5.1 and must stay **ASCII only** (files have no BOM); `template.md` and the skill are UTF-8. Build accented characters with `[char]`.
- `Invoke-Proc` forces a BOM-less stdin: a BOM hides the leading `/annota`.
- Claude starts in `%LOCALAPPDATA%\Annota\run`, outside this repository, so this file is not loaded into annotations.
- The tests rewrite the `Invoke-Proc $claude (@(` call to inject the stub: keep that text.
- Success requires `ANNOTA_OK` as the last output line. Never advance the state otherwise.
- FluxCD and the watched repositories are read only: fetch is the only allowed Git write.
- Transcripts must never be saved, not even in previews.
- Uncommitted work on shared or ignored branches is never noted.
