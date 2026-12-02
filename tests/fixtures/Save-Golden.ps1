# Reference payloads for the Python rewrite: runs Invoke-Annota.ps1 -SavePayload on the fixed repositories
# of repos\*.bundle, one run per case of scenarios.json, and saves the payloads in payloads\.
# -Check compares with the saved payloads instead of writing them. ASCII only.
#
# A case: repo, checkout, trigger, backfill, testFlow, config (overrides), tickets (overrides), files (written
# before the run), expect ("none" = no payload), state. State starts from the current tips: "refs" moves some
# of them to another revision, "drop" removes some, "context" and "wipHash" are copied as they are.
param([switch]$Check, [string]$Filter = '*')
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot; $repo = Split-Path (Split-Path $here)
$bundles = Join-Path $here 'repos'; $golden = Join-Path $here 'payloads'
$T = Join-Path ([IO.Path]::GetTempPath()) 'annota-golden'
$Utf8 = New-Object Text.UTF8Encoding $false
if (Test-Path $T) { Remove-Item $T -Recurse -Force }
New-Item -ItemType Directory "$T\annota", "$T\prof", "$T\root", "$T\new", $golden -Force | Out-Null
Copy-Item "$repo\Invoke-Annota.ps1", "$repo\Annota.*.ps1", "$repo\template.md" "$T\annota"
$env:GIT_CONFIG_GLOBAL = "$T\gitconfig"; $env:GIT_CONFIG_NOSYSTEM = '1'
[IO.File]::WriteAllText("$T\gitconfig", "[user]`nname = Me`nemail = me@x.it`n[init]`ndefaultBranch = main`n[core]`nautocrlf = false`n")
function Invoke-Git([string]$dir) {
    $ErrorActionPreference = 'Continue'
    $o = & git -C $dir @args 2>&1
    if ($LASTEXITCODE) { throw "git $($args -join ' ') failed: $o" }
    $o
}
function Clone([string]$name, [string]$dir) {
    $ErrorActionPreference = 'Continue'
    & git clone -q (Join-Path $bundles "$name.bundle") $dir 2>&1 | Out-Null
    if ($LASTEXITCODE) { throw "clone of $name failed" }
}
Clone 'fluxcd' "$T\fluxcd"; Clone 'common' "$T\common"
'{"api-x":{"flows":[{"name":"F4","branches":["feature/legacy"]}]}}' | ForEach-Object { [IO.File]::WriteAllText("$T\annota\flows.json", $_) }
$md5 = [Security.Cryptography.MD5]::Create()

$failed = 0
# Windows PowerShell returns a JSON array as one object: assign it first, so foreach enumerates it.
$cases = [IO.File]::ReadAllText("$here\scenarios.json") | ConvertFrom-Json
foreach ($s in $cases) {
    if ($s.name -notlike $Filter) { continue }
    $caseDir = "$T\root\$($s.name)"; $R = "$caseDir\$($s.repo)"
    Clone $s.repo $R
    [void](Invoke-Git $R fetch -q (Join-Path $bundles "$($s.repo).bundle") 'refs/local/*:refs/heads/*')
    [void](Invoke-Git $R checkout -q $s.checkout)
    foreach ($d in 'state', 'logs', 'out') { if (Test-Path "$T\annota\$d") { Remove-Item "$T\annota\$d" -Recurse -Force } }
    New-Item -ItemType Directory "$T\annota\state" | Out-Null

    $c = [ordered]@{ dryRun = $false; root = $caseDir; modulePattern = 'api-*'; libPath = "$caseDir\lib"; model = 'stub'; skill = 'annota'
        notionParentPage = '00000000-0000-0000-0000-000000000000'; fluxPath = "$T\fluxcd"; fluxRef = 'origin/main'
        appConfigPath = "$T\common"; appConfigRef = 'origin/main'
        fluxOverlays = [ordered]@{ dev = @('dev'); preprod = @('pre', 'preprod'); release = @('prod') }; jiraBrowseUrl = 'https://jira.example.com/browse/'
        sharedBranches = [ordered]@{ dev = @('dev', 'develop'); preprod = @('preprod'); release = @('release') }; ignoredBranches = @('main', 'master')
        claudeTimeoutSeconds = 60; maxDiffChars = 120000; maxSourceChars = 80000; maxTranscriptChars = 20000 }
    if ($s.config) { foreach ($p in $s.config.PSObject.Properties) { $c[$p.Name] = $p.Value } }
    [IO.File]::WriteAllText("$T\annota\config.json", ($c | ConvertTo-Json -Depth 5))
    $tk = if ($s.tickets) { $s.tickets } else { [ordered]@{ 'api-x' = [ordered]@{ F1 = 'ABC-1' }; 'api-az' = [ordered]@{ ERP_5_Edi = 'EDI-5, EDI-6' } } }
    [IO.File]::WriteAllText("$T\annota\tickets.json", ($tk | ConvertTo-Json -Depth 5))

    $path = (Resolve-Path -LiteralPath $R).ProviderPath.TrimEnd('\')
    if ($null -ne $s.state) {
        $refs = [ordered]@{}
        foreach ($l in @(Invoke-Git $R for-each-ref '--format=%(objectname) %(refname)' refs/heads refs/remotes)) {
            $sha, $ref = "$l" -split ' ', 2
            if ($ref -notmatch '^refs/remotes/[^/]+/HEAD$') { $refs[$ref] = $sha }
        }
        if ($s.state.refs) { foreach ($p in $s.state.refs.PSObject.Properties) { $refs[$p.Name] = "$(Invoke-Git $R rev-parse "$($p.Value)^{commit}")".Trim() } }
        foreach ($d in @($s.state.drop)) { if ($d) { $refs.Remove($d) } }
        $ctx = if ($s.state.context) { $s.state.context } else { @{} }
        $key = [BitConverter]::ToString($md5.ComputeHash($Utf8.GetBytes($path.ToLowerInvariant()))).Replace('-', '').Substring(0, 8)
        $st = [ordered]@{ refs = $refs; transcriptUtc = '2026-01-01T00:00:00.0000000Z'; wipHash = [string]$s.state.wipHash; context = $ctx }
        [IO.File]::WriteAllText("$T\annota\state\$($s.repo)-$key.json", ($st | ConvertTo-Json -Depth 5), $Utf8)
    }
    if ($s.files) { foreach ($p in $s.files.PSObject.Properties) { $f = Join-Path $R $p.Name; New-Item -ItemType Directory (Split-Path $f) -Force | Out-Null; [IO.File]::WriteAllText($f, $p.Value) } }

    $new = "$T\new\$($s.name).md"
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$T\annota\Invoke-Annota.ps1", '-RepoPath', $R, '-Trigger', $s.trigger, '-SavePayload', $new)
    if ($s.backfill) { $a += '-Backfill' }
    if ($s.testFlow) { $a += @('-TestFlow', $s.testFlow) }
    $up = $env:USERPROFILE; $env:USERPROFILE = "$T\prof"
    $log = & powershell.exe @a 2>&1
    $env:USERPROFILE = $up
    $want = Join-Path $golden "$($s.name).md"
    if ($s.expect -eq 'none') {
        $ok = -not (Test-Path $new) -and -not (Test-Path $want)
        if ($ok) { "OK   $($s.name) (no payload)" } else { $failed++; "FAIL $($s.name): a payload was written  <$log>" }
        continue
    }
    if (-not (Test-Path $new)) { $failed++; "FAIL $($s.name): no payload  <$log>"; continue }
    # The run date is the only value that changes from one day to the next.
    $text = ([regex]('"date":(\s+)"' + (Get-Date).ToString('yyyy-MM-dd') + '"')).Replace([IO.File]::ReadAllText($new, $Utf8), '"date":$1"<DATE>"', 1)
    if (-not $Check) { [IO.File]::WriteAllText($want, $text, $Utf8); "SAVE $($s.name) ($($text.Length) chars)"; continue }
    $old = if (Test-Path $want) { [IO.File]::ReadAllText($want, $Utf8) } else { '' }
    if ($old -ceq $text) { "OK   $($s.name)"; continue }
    $failed++
    $x = $old -split "`n"; $y = $text -split "`n"; $i = 0
    while ($i -lt $x.Count -and $i -lt $y.Count -and $x[$i] -ceq $y[$i]) { $i++ }
    "FAIL $($s.name): line $($i + 1)`n  saved: $(if ($i -lt $x.Count) { $x[$i] })`n  now:   $(if ($i -lt $y.Count) { $y[$i] })"
}
if ($failed) { "$failed case(s) failed"; exit 1 }
