# Guided setup: checks the requirements, writes config.json, installs the skill and registers the scheduled tasks.
# Safe to run again: current values are the defaults. ASCII only, like the other scripts.
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')

function Read-Value($label, $default, [scriptblock]$check, $problem) {
    while ($true) {
        $answer = Read-Host $(if ($default) { "$label [$default]" } else { $label })
        if ($null -eq $answer) { throw 'input closed' }
        $answer = $answer.Trim().Trim('"')
        if (-not $answer) { $answer = [string]$default }
        # '-' clears an optional value.
        if ($answer -eq '-') { $answer = '' }
        if (-not $check -or (& $check $answer)) { return $answer }
        Write-Host "  $problem" -ForegroundColor Yellow
    }
}
function Read-YesNo($label, [bool]$default) {
    $hint = if ($default) { 'Y/n' } else { 'y/N' }
    while ($true) {
        $answer = Read-Host "$label ($hint)"
        if ($null -eq $answer) { throw 'input closed' }
        if (-not $answer.Trim()) { return $default }
        if ($answer -match '^\s*(y|yes|s|si)\s*$') { return $true }
        if ($answer -match '^\s*(n|no)\s*$') { return $false }
    }
}
function Test-Repo($path) { Test-Path -LiteralPath (Join-Path $path '.git') }
function Get-PageId($text) {
    # The ID is the last 32 hex digits of a page link, with or without dashes.
    $path = ($text -split '[?#]')[0] -replace '-', ''
    if ($path -match '([0-9a-fA-F]{32})/?$') {
        return ([guid]$Matches[1]).ToString()
    }
    ''
}

Write-Host "`n1/5 Requirements" -ForegroundColor Cyan
$claude = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { throw 'git is missing: install Git for Windows' }
Write-Host '  git: ok'
if (-not (Test-Path -LiteralPath $claude)) { throw "Claude Code is missing: expected $claude" }
Write-Host '  Claude Code: ok'
if (-not (Invoke-Proc 'git.exe' @('config', '--global', 'user.name') $Base).Out.Trim()) {
    Write-Host '  git user.name is not set globally: it is needed to recognize your commits' -ForegroundColor Yellow
}
Write-Host '  Not checked: Claude Code must be logged in and have the Notion connector (claude.ai > Settings > Connectors)'

Write-Host "`n2/5 Configuration (Enter keeps the value in brackets, - clears an optional one)" -ForegroundColor Cyan
$configFile = Join-Path $Base 'config.json'
$cfg = [ordered]@{
    dryRun = $true; root = ''; modulePattern = 'api-*'; libPath = ''; model = 'claude-sonnet-5-5'; skill = 'annota'
    notionParentPage = ''; fluxPath = ''; fluxRef = 'origin/main'
    fluxOverlays = [ordered]@{ dev = @('dev'); preprod = @('preprod', 'pre'); release = @('prod') }
    jiraBrowseUrl = ''
    sharedBranches = [ordered]@{ dev = @('dev', 'develop'); preprod = @('preprod'); release = @('release') }
    ignoredBranches = @('main', 'master')
    pollSeconds = 3; missesBeforeClose = 2; claudeTimeoutSeconds = 900
    maxDiffChars = 120000; maxSourceChars = 80000; maxTranscriptChars = 20000
}
$known = Test-Path -LiteralPath $configFile
if ($known) { foreach ($p in (Read-Json $configFile).PSObject.Properties) { $cfg[$p.Name] = $p.Value } }

$cfg.root = Read-Value 'Folder that contains your repositories' $cfg.root { param($v) $v -and (Test-Path -LiteralPath $v -PathType Container) } 'This folder does not exist'
$cfg.modulePattern = Read-Value 'Name pattern of the repositories to note' $cfg.modulePattern { param($v) $v } 'A pattern is required'
$cfg.libPath = Read-Value 'Shared library repository (optional)' $cfg.libPath { param($v) -not $v -or (Test-Repo $v) } 'Not a git repository'
Write-Host '  Create an empty Notion page: the diary is written inside it.'
$page = Read-Value 'Link or ID of that Notion page' $cfg.notionParentPage { param($v) Get-PageId $v } 'No page ID found in this text'
$cfg.notionParentPage = Get-PageId $page
Write-Host '  Without FluxCD, versions and addresses are unknown, and ticket changes are noted only with new work.'
$cfg.fluxPath = Read-Value 'FluxCD repository (optional, only read)' $cfg.fluxPath { param($v) -not $v -or (Test-Repo $v) } 'Not a git repository'
if ($cfg.fluxPath) { $cfg.fluxRef = Read-Value 'FluxCD ref to read' $cfg.fluxRef { param($v) $v -and $v -notmatch '^-' } 'A ref is required' }
$jira = Read-Value 'Jira site, e.g. https://example.atlassian.net (optional)' $cfg.jiraBrowseUrl { param($v) -not $v -or $v -match '^https://[^/\s]+(/\S*)?$' } 'Must start with https://'
if ($jira) { $cfg.jiraBrowseUrl = ($jira -replace '/(browse/?)?$', '') + '/browse/' } else { $cfg.jiraBrowseUrl = '' }
$cfg.dryRun = Read-YesNo 'Preview mode? (no Claude calls, nothing written to Notion)' ([bool]$cfg.dryRun)

$repos = @(Get-ModuleRepos ([pscustomobject]$cfg))
Write-Host "  Repositories found: $($repos.Count)"
foreach ($r in $repos) { Write-Host "    $r" }
if (-not (Read-YesNo 'Save this configuration?' $true)) { Write-Host 'Nothing saved.'; exit 1 }
if ($known) { Copy-Item -LiteralPath $configFile "$configFile.bak" -Force }
Write-Text $configFile ($cfg | ConvertTo-Json -Depth 5)
$flowsFile = Join-Path $Base 'flows.json'
if (-not (Test-Path -LiteralPath $flowsFile)) { Write-Text $flowsFile '{}' }

Write-Host "`n3/5 Skill" -ForegroundColor Cyan
$source = Join-Path $Base 'skill\SKILL.md'
$target = Join-Path $env:USERPROFILE ".claude\skills\$($cfg.skill)\SKILL.md"
$install = $true
if (Test-Path -LiteralPath $target) {
    if ([IO.File]::ReadAllText($source) -ceq [IO.File]::ReadAllText($target)) { $install = $false; Write-Host '  already up to date' }
    else {
        $install = Read-YesNo '  The installed skill is different. Replace it? (a .bak copy is kept)' $false
        if ($install) { Copy-Item -LiteralPath $target "$target.bak" -Force }
    }
}
if ($install) {
    [void][IO.Directory]::CreateDirectory((Split-Path $target))
    Copy-Item -LiteralPath $source $target -Force
    Write-Host "  installed in $target"
}

Write-Host "`n4/5 Jira tickets in chat" -ForegroundColor Cyan
Write-Host '  To let Claude Code link a ticket when you mention it, add this to ~\.claude\CLAUDE.md:'
Write-Host "    When I give you the Jira ticket of a flow, run: & '$Base\Set-Ticket.ps1' -Module <repository> -Flow <flow> -Ticket <key>"

Write-Host "`n5/5 Scheduled tasks" -ForegroundColor Cyan
Write-Host '  Hourly run (Mon-Fri, 9-18) and IntelliJ watcher, for the current user.'
if (Read-YesNo 'Register and start them now?' $true) { & (Join-Path $Base 'Install-Annota.ps1') } else { Write-Host '  skipped: run Install-Annota.ps1 when ready' }
Write-Host "`nDone. The first run of each repository only records its starting point." -ForegroundColor Green
