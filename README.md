# NotionNiceNoter

Automatic conceptual work diary for developers. Python scripts watch your Git repositories and IntelliJ projects; a headless Claude Code agent then writes to Notion what changed, how each flow works and where it is deployed.

The notes explain behaviour and reasons. They are not changelogs.

## How it works

```
Task Scheduler (Mon-Fri, hourly 9-18) ─┐
                                       ├─> annota_run.py ─> claude -p /annota ─> Notion
IntelliJ project closed or replaced ───┘
```

1. A run fetches the repository and compares it with the last saved state. Nothing new: it stops without calling Claude.
2. Otherwise it collects commits, diffs, source, the flow's deployment status and the Claude Code sessions (used only to understand the reasons, never copied into the notes).
3. The `annota` skill updates Notion following `template.md`, then reads the pages back.
4. The state advances only if the skill ends with `ANNOTA_OK`. A failed run is retried at the next one.

Notion structure: parent page > one page per module > one page per flow.

## What gets noted

| Source | Noted |
|---|---|
| `dev`, `preprod`, `release` | Only your commits |
| Branches you work on | All commits (colleagues' work only updates how the flow works) and, on project close, uncommitted work |
| `main`, `master`, untouched branches | Nothing |
| Shared library | Only your commits |

Flow names come from the code: `@LogFlow(flowId)` (AKS) and `@FunctionName` (Azure Functions). Azure functions with the same number in the name (for example `ERP_5739_..._Scheduler`, `..._Manually`, `..._ServiceBus`) are one flow, named after the scheduler, JMS, HTTP or Service Bus function, in this order, without the trigger suffix. Image versions and addresses come from the overlays of a FluxCD repository, which is only read. Changes to tickets, status or overlays update existing pages even without commits.

## Requirements

- Windows, Git
- Python 3.9 or later (standard library only)
- Claude Code in `~\.local\bin\claude.exe`, logged in, with the Notion connector
- IntelliJ IDEA for the close trigger

## Setup

```powershell
git clone https://github.com/Rullodf/NotionNiceNoter.git "$env:USERPROFILE\.claude\annota"
cd "$env:USERPROFILE\.claude\annota"
python install.py
```

The guided setup checks the requirements, writes `config.json`, installs the skill and registers the scheduled tasks. No admin rights needed. Start in preview mode, and run it again whenever you want to change something.

To update: `git pull`, then `python install.py` again: it recreates the scheduled tasks and replaces the PowerShell watcher of older versions.

| `config.json` key | Meaning |
|---|---|
| `dryRun` | `true` writes previews to `out\` instead of calling Claude |
| `root`, `modulePattern` | Where the repositories are and how their folders are named |
| `libPath` | Shared library repository |
| `model`, `skill` | Claude model and skill name |
| `notionParentPage` | ID of the Notion parent page |
| `fluxPath`, `fluxRef`, `fluxOverlays` | FluxCD repository, ref to read, overlays per stage |
| `appConfigPath`, `appConfigRef` | Liquibase repository that builds the `APP_CONFIGURATION` table, and the ref to read |
| `jiraBrowseUrl` | Prefix of the ticket links |
| `sharedBranches`, `ignoredBranches` | Branches per stage, branches to skip |
| `pollSeconds`, `missesBeforeClose` | IntelliJ window polling |
| `claudeTimeoutSeconds` | Maximum duration of a Claude call |
| `maxDiffChars`, `maxSourceChars`, `maxTranscriptChars` | Limits on the data sent |

## Usage

```powershell
# Preview one repository: writes to out\, does not call Claude
python annota_run.py <repo> --dry-run

# Link Jira tickets to a flow
python set_ticket.py --module <api-*> --flow <flow> --ticket ABC-123,ABC-124

# Run the tests (throwaway repositories, no Claude calls)
python -m unittest

# Remove the scheduled tasks; asks before removing the skill and the local data
python uninstall.py
```

To change the pages, edit `template.md`: it is read at every run. Pages that already exist need a migration when sections are renamed or removed.

## Privacy

Commits, diffs, source and sessions are sent to Claude, and the notes to Notion. Only the FluxCD values are filtered for credentials; diffs and source are not. `out\` may contain code and secrets: it is ignored by Git, never commit it.
