# Collects what is new in one repository and hands it to the annota skill.
param(
    [Parameter(Mandatory = $true)][string]$RepoPath,
    [ValidateSet('hourly', 'close', 'manual')][string]$Trigger = 'manual',
    [switch]$Backfill,
    [switch]$DryRun,
    # Real run limited to one flow: ignores dryRun in config and leaves the state untouched.
    [string]$TestFlow,
    # Like -DryRun, but writes the payload (without sessions) to this file: reference for the Python rewrite.
    [string]$SavePayload
)
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
. (Join-Path $PSScriptRoot 'Annota.Flux.ps1')
. (Join-Path $PSScriptRoot 'Annota.AppConfig.ps1')
$cfg = Get-Config
$dry = $DryRun -or $SavePayload -or ($cfg.dryRun -and -not $TestFlow)
$RepoPath = (Resolve-Path -LiteralPath $RepoPath).ProviderPath.TrimEnd('\')
$module = Split-Path $RepoPath -Leaf
$isLib = $RepoPath -ieq $cfg.libPath
if (-not $isLib -and $module -notlike $cfg.modulePattern) { Write-Log "${module}: not a module, skipped"; exit 0 }

function Get-Tips {
    # Ordered as for-each-ref lists them: the order reaches the payload.
    $tips = [ordered]@{}
    foreach ($l in (Invoke-GitLines $RepoPath @('for-each-ref', '--format=%(objectname) %(refname)', 'refs/heads', 'refs/remotes'))) {
        $sha, $ref = $l -split ' ', 2
        if ($ref -notmatch '^refs/remotes/[^/]+/HEAD$') { $tips[$ref] = $sha }
    }
    $tips
}
function Get-BranchName($ref) { $ref -replace '^refs/heads/', '' -replace '^refs/remotes/[^/]+/', '' }
function Test-Ancestor($a, $b) { (Invoke-Proc 'git.exe' @('merge-base', '--is-ancestor', $a, $b) $RepoPath).Code -eq 0 }

# Commit metadata for the given tips, without merges.
function Get-Commits([string[]]$include, [string[]]$exclude) {
    $revs = @($include) + @($exclude | Where-Object { $_ } | ForEach-Object { "^$_" })
    foreach ($l in (Invoke-GitLines $RepoPath (@('log', '--no-merges', '--format=%H%x1f%an%x1f%ae%x1f%aI%x1f%s') + $revs + '--'))) {
        $f = $l -split [char]0x1f
        [pscustomobject]@{ Sha = $f[0]; Author = $f[1]; Email = $f[2]; Date = $f[3]; Subject = $f[4]
            Mine = (($myMail -and $f[2] -ieq $myMail) -or ($myName -and $f[1] -ieq $myName)) }
    }
}
function Get-PathFlows([string[]]$files) {
    @(foreach ($flow in $flows) {
        $match = $false
        foreach ($file in $files) { foreach ($path in $flow.paths) { if ("/$file".Contains($path)) { $match = $true; break } }; if ($match) { break } }
        if ($match) { $flow.name }
    })
}
# Order: files of the flow, configuration keys it reads, flows.json, then the only flow of a working branch.
function Get-FlowNames([string[]]$files, [string]$branch, [string]$sha) {
    $hits = @(Get-PathFlows $files)
    if ($sha) {
        foreach ($file in @($files | Where-Object { $_ -match '^src/main/resources/[^/]*\.(properties|ya?ml)$' })) {
            foreach ($k in (Get-ConfigKeys $sha $file)) { $hits += @(Get-KeyFlows $k) }
        }
    }
    $hits = @($hits | Where-Object { $_ } | Select-Object -Unique)
    if (-not $hits.Count) { $hits = @($flows | Where-Object { $_.branches -contains $branch } | ForEach-Object { $_.name }) }
    if (-not $hits.Count -and $branch) {
        $only = @(Get-BranchFlows $branch)
        if ($only.Count -eq 1) { $hits = $only }
    }
    if ($hits.Count) { $hits } else { 'Da classificare' }
}
# Flows touched by the commits of a working branch that are not on a shared or ignored branch.
function Get-BranchFlows([string]$branch) {
    if ($branchFlowCache.Contains($branch)) { return $branchFlowCache[$branch] }
    $res = @()
    if ($sharedNames -notcontains $branch -and $cfg.ignoredBranches -notcontains $branch) {
        $ref = @("refs/heads/$branch", "refs/remotes/origin/$branch" | Where-Object { $tips[$_] })[0]
        if ($ref) {
            $base = @($tips.Keys | Where-Object { $b = Get-BranchName $_; $sharedNames -contains $b -or $cfg.ignoredBranches -contains $b } | ForEach-Object { "^$($tips[$_])" })
            $files = @(Invoke-GitLines $RepoPath (@('log', '--no-merges', '--name-only', '--format=', $tips[$ref]) + $base + '--') | Select-Object -Unique)
            $res = @(Get-PathFlows $files | Select-Object -Unique)
        }
    }
    $branchFlowCache[$branch] = $res
    $res
}
# Changed keys of a configuration file in a commit, as dotted paths.
function Get-YamlKey([string[]]$lines, [int]$n) {
    $stack = New-Object Collections.Generic.List[object]
    for ($i = 0; $i -le $n -and $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^(\s*)(?:-\s+)?([\w.\-]+)\s*:') {
            $indent = $Matches[1].Length; $key = $Matches[2]
            while ($stack.Count -and $stack[$stack.Count - 1].I -ge $indent) { $stack.RemoveAt($stack.Count - 1) }
            $stack.Add([pscustomobject]@{ I = $indent; K = $key })
        }
    }
    ($stack | ForEach-Object { $_.K }) -join '.'
}
function Get-ConfigKeys([string]$sha, [string]$file) {
    $id = "${sha}:$file"
    if ($keyCache.Contains($id)) { return $keyCache[$id] }
    $keys = New-Object Collections.Generic.List[string]
    $diff = @(Invoke-GitLines $RepoPath @('show', '-U0', '--format=', '--no-color', '--no-ext-diff', $sha, '--', $file) -Soft)
    if ($file -like '*.properties') {
        foreach ($l in $diff) { if ($l -match '^[+-](?![+-])\s*([A-Za-z0-9_.\-\[\]]+)\s*[=:]') { $keys.Add($Matches[1]) } }
    } else {
        $new = @((Invoke-GitText $RepoPath @('show', "${sha}:$file") -Soft) -split "`r?`n")
        $old = @((Invoke-GitText $RepoPath @('show', "${sha}^:$file") -Soft) -split "`r?`n")
        foreach ($l in $diff) {
            if ($l -notmatch '^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@') { continue }
            $os = [int]$Matches[1]; $oc = if ($Matches[2]) { [int]$Matches[2] } else { 1 }
            $ns = [int]$Matches[3]; $nc = if ($Matches[4]) { [int]$Matches[4] } else { 1 }
            for ($i = 0; $i -lt $oc; $i++) { $keys.Add((Get-YamlKey $old ($os - 1 + $i))) }
            for ($i = 0; $i -lt $nc; $i++) { $keys.Add((Get-YamlKey $new ($ns - 1 + $i))) }
        }
    }
    $res = @($keys | Where-Object { $_ } | Select-Object -Unique)
    $keyCache[$id] = $res
    $res
}
# Flows whose code reads a key, or its longest prefix with at least two parts (@Value, @ConfigurationProperties).
# Spring relaxed binding: case, dashes and underscores are ignored. A key read by many flows is infrastructure.
function Get-KeyFlows([string]$key) {
    $seg = @($key -split '\.')
    for ($n = $seg.Count; $n -ge 2; $n--) {
        $p = (($seg[0..($n - 1)]) -join '.').ToLowerInvariant() -replace '[-_]', ''
        $re = '["{]' + [regex]::Escape($p) + '["}.:]'
        $hits = @($flows | Where-Object { $_.text -and $_.text -match $re } | ForEach-Object { $_.name })
        if ($hits.Count) { if ($hits.Count -le $cfg.maxFlowsPerFile) { return $hits } else { return @() } }
    }
    @()
}
# Flow names come from the code: @LogFlow flowId (AKS) and @FunctionName (Azure Functions).
function Add-FlowsFromFile([string]$file, [string]$text, $ref, $found) {
    foreach ($m in [regex]::Matches($text, '@(LogFlow|FunctionName)\s*\(([^)]*)\)')) {
        $arg = $m.Groups[2].Value
        if ($m.Groups[1].Value -eq 'LogFlow' -and $arg -match 'flowId\s*=\s*([^,]+)') { $arg = $Matches[1] }
        $arg = $arg.Trim() -replace '^value\s*=\s*', ''
        $name = ''
        if ($arg -match '^"([^"]+)"') { $name = $Matches[1] }
        elseif ($arg -match '^(?:(\w+)\.)?(\w+)$') {
            # Constant: look in the named class, otherwise in this file.
            $cls = $Matches[1]; $const = $Matches[2]; $where = $text
            if ($cls) {
                $hit = @(Invoke-GitLines $RepoPath @('ls-tree', '-r', '--name-only', $ref) -Soft | Where-Object { $_ -like "*/$cls.java" })
                if ($hit.Count) { $where = Invoke-GitText $RepoPath @('show', "${ref}:$($hit[0])") -Soft }
            }
            if ($where -match "\b$const\s*=\s*""([^""]+)""") { $name = $Matches[1] }
        }
        if (-not $name -or $name -match '^(liveness|readiness|swaggerDocument)$') { continue }
        if ($m.Groups[1].Value -eq 'LogFlow') {
            # The same flow has one id per trigger.
            $name = $name -creplace '_(Manually|Scheduler)$', ''
            $path = if ("/$file" -match '(/flow/[^/]+/)') { $Matches[1] } else { '/' + [IO.Path]::GetFileName($file) }
        } else {
            $path = '/' + $(if ($name -match '^[A-Za-z]+_\d+_') { $Matches[0] } else { $name })
        }
        $platforms[$name] = if ($m.Groups[1].Value -eq 'LogFlow') { 'AKS' } else { 'Azure Functions' }
        if (-not $found.Contains($name)) { $found[$name] = New-Object Collections.Generic.List[string] }
        if (-not $found[$name].Contains($path)) { $found[$name].Add($path) }
        $name
    }
}
# My commits on a flow that a stage does not have yet (patch-equivalent ones do not count).
function Test-PendingWork($flow, [string]$stageRef, [string[]]$refs) {
    foreach ($r in $refs) {
        if ($tips[$r] -eq $tips[$stageRef]) { continue }
        $files = New-Object Collections.Generic.List[string]; $mine = $false
        foreach ($l in (Invoke-GitLines $RepoPath @('log', '--no-merges', '--cherry-pick', '--right-only', '--name-only', '--format=%x1f%an%x1f%ae', "$stageRef...$r", '--'))) {
            if ($l[0] -eq [char]0x1f) {
                $a = $l -split [char]0x1f
                $mine = ($myMail -and $a[2] -ieq $myMail) -or ($myName -and $a[1] -ieq $myName)
            } elseif ($mine -and $l -like 'src/main/*' -and @($flow.paths | Where-Object { "/$l".Contains($_) }).Count -and -not $files.Contains($l)) { $files.Add($l) }
        }
        # A squash merge has other commits: the work arrived if the stage ever had the same file content.
        foreach ($file in $files) {
            $blob = (Invoke-GitText $RepoPath @('rev-parse', '-q', '--verify', "${r}:$file") -Soft).Trim()
            $here = (Invoke-GitText $RepoPath @('rev-parse', '-q', '--verify', "${stageRef}:$file") -Soft).Trim()
            if ($blob -eq $here) { continue }
            # Deleted on the branch but still on the stage.
            if (-not $blob) { return $true }
            if (-not (Invoke-GitText $RepoPath @('log', '-1', '--format=%H', "--find-object=$blob", $stageRef, '--', $file) -Soft).Trim()) { return $true }
        }
    }
    $false
}
# My commits on any reachable branch, with their files: read once per run, shared by all flows.
function Get-MyCommits([string[]]$refs) {
    if ($null -ne $script:myCommits) { return $script:myCommits }
    $list = New-Object Collections.Generic.List[object]
    $revs = @($refs | ForEach-Object { $tips[$_] } | Where-Object { $_ } | Select-Object -Unique)
    if ($revs.Count) {
        $cur = $null
        foreach ($l in (Invoke-GitLines $RepoPath (@('log', '--no-merges', '--name-only', '--format=%x1f%H%x1f%aI%x1f%an%x1f%ae') + $revs + '--'))) {
            if ($l[0] -eq [char]0x1f) {
                $a = $l -split [char]0x1f
                $cur = $null
                if (($myMail -and $a[4] -ieq $myMail) -or ($myName -and $a[3] -ieq $myName)) {
                    $cur = [pscustomobject]@{ Sha = $a[1]; Day = $a[2].Substring(0, 10); Files = New-Object Collections.Generic.List[string] }
                    $list.Add($cur)
                }
            } elseif ($cur) { $cur.Files.Add($l) }
        }
    }
    $script:myCommits = $list
    $list
}
function Get-StageSet([string]$stage) {
    if (-not $stageSets.Contains($stage)) {
        $set = New-Object 'Collections.Generic.HashSet[string]'
        foreach ($r in $stageRefs[$stage]) { foreach ($h in (Invoke-GitLines $RepoPath @('rev-list', $tips[$r]))) { [void]$set.Add($h) } }
        $stageSets[$stage] = $set
    }
    $stageSets[$stage]
}
# A commit is on a stage when it is an ancestor, or when the stage ever had the content it produced (cherry-pick, squash).
function Test-InStage($commit, [string[]]$files, [string]$stage) {
    if ((Get-StageSet $stage).Contains($commit.Sha)) { return $true }
    foreach ($r in $stageRefs[$stage]) {
        $all = $true
        foreach ($f in $files) {
            $blob = (Invoke-GitText $RepoPath @('rev-parse', '-q', '--verify', "$($commit.Sha):$f") -Soft).Trim()
            if (-not $blob) {
                # Deleted by the commit: arrived if the stage no longer has the file.
                if ((Invoke-GitText $RepoPath @('rev-parse', '-q', '--verify', "$($tips[$r]):$f") -Soft).Trim()) { $all = $false; break }
            } elseif (-not (Invoke-GitText $RepoPath @('log', '-1', '--format=%H', "--find-object=$blob", $tips[$r], '--', $f) -Soft).Trim()) { $all = $false; break }
        }
        if ($all) { return $true }
    }
    $false
}
# How far my work on a flow got on each stage, by commit day: every day up to the returned one is there.
# One table per distinct day, so a table placed on a day also covers all older days.
function Get-MergeTables($flow, [string[]]$refs) {
    $mine = @(foreach ($c in (Get-MyCommits $refs)) {
        $files = @($c.Files | Where-Object { $f = "/$_"; @($flow.paths | Where-Object { $f.Contains($_) }).Count })
        if ($files.Count) { [pscustomobject]@{ Commit = $c; Files = $files } }
    })
    $days = @($mine | ForEach-Object { $_.Commit.Day } | Sort-Object -Unique)
    $reached = [ordered]@{}
    foreach ($stage in $stageRefs.Keys) {
        if (-not $stageRefs[$stage].Count) { continue }
        $last = ''
        foreach ($d in $days) {
            $missing = $false
            foreach ($m in @($mine | Where-Object { $_.Commit.Day -eq $d })) { if (-not (Test-InStage $m.Commit $m.Files $stage)) { $missing = $true; break } }
            if ($missing) { break }
            $last = $d
        }
        if ($last) { $reached[$stage] = $last }
    }
    $yes = 'S' + [char]0xEC
    @($reached.Values | Sort-Object -Unique -Descending | ForEach-Object {
        $d = $_
        $t = [ordered]@{ date = $d }
        foreach ($stage in $stageRefs.Keys) {
            $t[$stage] = if (-not $stageRefs[$stage].Count) { '-' } elseif ($reached.Contains($stage) -and $reached[$stage] -ge $d) { $yes } else { 'No' }
        }
        $t
    })
}
# Azure Functions: per stage, the base URL of the function app and the configuration, read from that stage's branch.
function Get-AzureStages {
    if ($null -ne $script:azureStages) { return $script:azureStages }
    $res = [ordered]@{}
    $names = @{ dev = 'dev'; preprod = 'preprod'; release = 'prod' }
    foreach ($stage in $stageRefs.Keys) {
        $ref = @($stageRefs[$stage])[0]
        $envName = if ($cfg.fluxOverlays.$stage) { @($cfg.fluxOverlays.$stage)[0] } else { $names[$stage] }
        $e = [ordered]@{ present = [bool]$ref; exposedBase = ''; values = [ordered]@{} }
        if ($ref) {
            $files = @(Invoke-GitLines $RepoPath @('ls-tree', '-r', '--name-only', $ref) -Soft)
            $appHost = ''
            $swagger = @($files | Where-Object { $_ -like "src/main/resources/swagger/$envName/*.y*ml" })[0]
            if ($swagger -and (Invoke-GitText $RepoPath @('show', "${ref}:$swagger") -Soft) -match '(?m)^\s*-\s*url:\s*(https?://\S+)') { $appHost = $Matches[1].TrimEnd('/') }
            elseif ((Invoke-GitText $RepoPath @('show', "${ref}:pom.xml") -Soft) -match '<functionAppName>([^<]+)</functionAppName>') {
                $appHost = 'https://' + ($Matches[1].Trim() -replace '\$\{env\}', $envName) + '.azurewebsites.net'
            }
            # host.json routePrefix, "api" when missing.
            $prefix = 'api'
            if ((Invoke-GitText $RepoPath @('show', "${ref}:host.json") -Soft) -match '"routePrefix"\s*:\s*"([^"]*)"') { $prefix = $Matches[1].Trim('/') }
            if ($appHost) { $e.exposedBase = (@($appHost, $prefix) | Where-Object { $_ }) -join '/' }
            foreach ($f in @('src/main/resources/application.properties', "src/main/resources/application-$envName.properties")) {
                if ($files -notcontains $f) { continue }
                foreach ($l in ((Invoke-GitText $RepoPath @('show', "${ref}:$f") -Soft) -split "`r?`n")) {
                    if ($l -match '^\s*([^#!\s=:][^=:\s]*)\s*[=:]\s*(.*)$') { $e.values[$Matches[1]] = $Matches[2].Trim() }
                }
            }
        }
        $res[$stage] = $e
    }
    $script:azureStages = $res
    $res
}
# Java sources of a ref ('' = working tree), read in one git call.
function Get-JavaSources([string]$ref) {
    $res = @{}
    if (-not $ref) {
        foreach ($f in (Invoke-GitLines $RepoPath @('ls-files', '-co', '--exclude-standard', '--', 'src/main/*.java') -Soft)) {
            $full = Join-Path $RepoPath $f
            if (Test-Path -LiteralPath $full -PathType Leaf) { $res[$f] = [IO.File]::ReadAllText($full, $Utf8) }
        }
        return $res
    }
    if ($sourceCache.Contains($ref)) { return $sourceCache[$ref] }
    $files = @(Invoke-GitLines $RepoPath @('ls-tree', '-r', '--name-only', $ref, '--', 'src/main') -Soft | Where-Object { $_ -like '*.java' })
    $res = Read-GitBlobs $RepoPath $ref $files
    $sourceCache[$ref] = $res
    $res
}
# Files of each flow: classes reachable from its entry point through the names they use, plus the
# implementations of the interfaces they reach. A file reached by too many flows is infrastructure:
# it belongs to none and is not crossed, so it cannot join unrelated flows.
function Get-FlowFiles($sources, $roots) {
    $byName = @{}
    foreach ($f in $sources.Keys) {
        $n = [IO.Path]::GetFileNameWithoutExtension($f)
        if (-not $byName.ContainsKey($n)) { $byName[$n] = New-Object Collections.Generic.List[string] }
        $byName[$n].Add($f)
    }
    $edges = @{}; $impl = @{}
    foreach ($f in $sources.Keys) {
        $t = $sources[$f] -replace '(?s)/\*.*?\*/', '' -replace '(?m)^\s*//.*$', '' -replace '(?m)^\s*import\s+static\s.*$', ''
        $set = New-Object 'Collections.Generic.HashSet[string]'
        foreach ($m in [regex]::Matches($t, '\b[A-Z]\w*\b')) {
            if ($byName.ContainsKey($m.Value)) { foreach ($q in $byName[$m.Value]) { if ($q -ne $f) { [void]$set.Add($q) } } }
        }
        $edges[$f] = $set
        foreach ($m in [regex]::Matches($t, '\b(?:implements|extends)\s+([\w\s,.<>?]+?)\s*\{')) {
            foreach ($n in [regex]::Matches($m.Groups[1].Value, '\b[A-Z]\w*\b')) {
                if (-not $impl.ContainsKey($n.Value)) { $impl[$n.Value] = New-Object Collections.Generic.List[string] }
                $impl[$n.Value].Add($f)
            }
        }
    }
    $rootFiles = New-Object 'Collections.Generic.HashSet[string]'
    foreach ($l in $roots.Values) { foreach ($f in $l) { [void]$rootFiles.Add($f) } }
    $hubs = New-Object 'Collections.Generic.HashSet[string]'
    for ($pass = 0; $pass -lt 2; $pass++) {
        $res = @{}; $count = @{}
        foreach ($name in $roots.Keys) {
            $seen = New-Object 'Collections.Generic.HashSet[string]'
            $queue = New-Object Collections.Generic.Queue[string]
            foreach ($f in $roots[$name]) { if ($seen.Add($f)) { $queue.Enqueue($f) } }
            while ($queue.Count) {
                $f = $queue.Dequeue()
                $next = @($edges[$f]) + @($impl[[IO.Path]::GetFileNameWithoutExtension($f)])
                foreach ($q in $next) {
                    # Another flow's entry point is not part of this flow.
                    if ($q -and -not $hubs.Contains($q) -and -not $rootFiles.Contains($q) -and $seen.Add($q)) { $queue.Enqueue($q) }
                }
            }
            $res[$name] = @($seen)
            foreach ($f in $seen) { $count[$f] = 1 + [int]$count[$f] }
        }
        foreach ($f in $count.Keys) { if ($count[$f] -gt $cfg.maxFlowsPerFile -and -not $rootFiles.Contains($f)) { [void]$hubs.Add($f) } }
        if (-not $hubs.Count) { break }
    }
    $res
}
function Find-Flows([string[]]$refs, [bool]$worktree, [switch]$NamesOnly) {
    $found = [ordered]@{}; $texts = @{}
    $pattern = '@(LogFlow|FunctionName)'
    $scans = New-Object Collections.Generic.List[object]
    foreach ($r in $refs) {
        $scans.Add(@($r, @(Invoke-GitLines $RepoPath @('grep', '-lE', $pattern, $r, '--', 'src/main/*.java') -Soft | ForEach-Object { $_.Substring($r.Length + 1) })))
    }
    if ($worktree) { $scans.Add(@('', @(Invoke-GitLines $RepoPath @('grep', '--untracked', '-lE', $pattern, '--', 'src/main/*.java') -Soft))) }
    foreach ($s in $scans) {
        $r = $s[0]; $roots = @{}
        $sources = if ($NamesOnly) { @{} } else { Get-JavaSources $r }
        foreach ($file in $s[1]) {
            $text = if ($sources.ContainsKey($file)) { $sources[$file] } elseif ($r) { Invoke-GitText $RepoPath @('show', "${r}:$file") -Soft } else { [IO.File]::ReadAllText((Join-Path $RepoPath $file), $Utf8) }
            foreach ($n in @(Add-FlowsFromFile $file $text $(if ($r) { $r } else { 'HEAD' }) $found)) {
                if (-not $roots.ContainsKey($n)) { $roots[$n] = New-Object Collections.Generic.List[string] }
                if (-not $roots[$n].Contains($file)) { $roots[$n].Add($file) }
            }
        }
        if ($NamesOnly -or -not $roots.Count) { continue }
        $graph = Get-FlowFiles $sources $roots
        foreach ($n in $graph.Keys) {
            foreach ($f in $graph[$n]) { if (-not $found[$n].Contains("/$f")) { $found[$n].Add("/$f") } }
            # Normalized like Get-KeyFlows, to find the configuration keys the flow reads.
            $texts[$n] = (@($graph[$n] | ForEach-Object { $sources[$_] }) -join "`n").ToLowerInvariant() -replace '[-_]', ''
        }
    }
    foreach ($n in $found.Keys) {
        # flows.json only adds branches to a flow found in the code.
        $extra = @($flowMap.$module.flows | Where-Object { $_.name -eq $n } | ForEach-Object { $_.branches } | Where-Object { $_ })
        [pscustomobject]@{ name = $n; paths = @($found[$n]); branches = $extra; text = $texts[$n] }
    }
}
function Get-Transcript([datetime]$since) {
    $dir = Join-Path $env:USERPROFILE ('.claude\projects\' + ($RepoPath -replace '[^A-Za-z0-9]', '-'))
    if (-not (Test-Path -LiteralPath $dir)) { return '' }
    $rows = New-Object Collections.Generic.List[object]
    foreach ($f in @(Get-ChildItem -LiteralPath $dir -Filter *.jsonl -File | Where-Object { $_.LastWriteTimeUtc -gt $since })) {
        # The session may still be writing: share the file.
        $fs = New-Object IO.FileStream($f.FullName, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]'ReadWrite,Delete')
        $sr = New-Object IO.StreamReader($fs, $Utf8)
        try {
            while ($null -ne ($line = $sr.ReadLine())) {
                if ($line -notmatch '"type":"(user|assistant)"') { continue }
                try { $d = $line | ConvertFrom-Json } catch { continue }
                if ($d.type -notin 'user', 'assistant' -or $d.isMeta -or $d.isSidechain -or -not $d.timestamp) { continue }
                $ts = ([datetimeoffset]$d.timestamp).UtcDateTime
                if ($ts -le $since -or $ts -gt $startedAt) { continue }
                $c = $d.message.content
                $text = if ($c -is [string]) { $c } else { (@($c) | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }) -join "`n" }
                $text = [regex]::Replace([string]$text, '(?s)<system-reminder>.*?</system-reminder>', '').Trim()
                if ($text) { $rows.Add([pscustomobject]@{ T = $ts; Text = "[$($d.type)] $text" }) }
            }
        } finally { $sr.Dispose() }
    }
    Limit-Text ((@($rows | Sort-Object T | ForEach-Object { $_.Text })) -join "`n`n") $cfg.maxTranscriptChars -KeepEnd
}

$md5 = [Security.Cryptography.MD5]::Create()
function Get-Hash([string]$text) { [BitConverter]::ToString($md5.ComputeHash($Utf8.GetBytes($text))).Replace('-', '') }
$key = (Get-Hash $RepoPath.ToLowerInvariant()).Substring(0, 8)
$stateFile = Join-Path $Base "state\$module-$key.json"
$mutex = New-Object Threading.Mutex($false, "Local\Annota-$key")
$owned = $false
try {
    try { $owned = $mutex.WaitOne([TimeSpan]::FromMinutes(20)) } catch [Threading.AbandonedMutexException] { $owned = $true }
    if (-not $owned) { throw 'another run holds the lock' }

    $startedAt = [datetime]::UtcNow
    $fetchFailed = $false
    try { [void](Invoke-GitText $RepoPath @('fetch', '--all', '--quiet') -TimeoutSec 120) }
    catch { $fetchFailed = $true; Write-Log "${module}: fetch failed, using local data: $($_.Exception.Message)" }

    $myName = (Invoke-GitText $RepoPath @('config', 'user.name') -Soft).Trim()
    $myMail = (Invoke-GitText $RepoPath @('config', 'user.email') -Soft).Trim()
    if (-not $myName -and -not $myMail) { throw 'git user.name and user.email are not set' }
    $flowMap = Read-Json (Join-Path $Base 'flows.json')
    $flows = @(); $platforms = @{}
    $sourceCache = @{}; $keyCache = @{}; $branchFlowCache = @{}
    if (-not $cfg.maxFlowsPerFile) { $cfg | Add-Member -NotePropertyName maxFlowsPerFile -NotePropertyValue 3 -Force }
    $template = ''
    $templateFile = Join-Path $Base 'template.md'
    if (Test-Path -LiteralPath $templateFile) { $template = [IO.File]::ReadAllText($templateFile, $Utf8).Trim() }
    if ($template -notmatch '(?m)^<h2[ >]|^## ') { throw 'template.md is missing or has no sections' }
    $tips = Get-Tips
    $current = (Invoke-GitText $RepoPath @('symbolic-ref', '--short', '-q', 'HEAD') -Soft).Trim()

    # Jira tickets given by the user in chat, stored by Set-Ticket.ps1.
    $tickets = [ordered]@{}
    $ticketFile = Join-Path $Base 'tickets.json'
    if (-not $isLib -and (Test-Path -LiteralPath $ticketFile)) {
        $map = (Read-Json $ticketFile).$module
        if ($map) { foreach ($p in $map.PSObject.Properties) { $tickets[$p.Name] = [string]$p.Value } }
    }

    $state = $null
    if (Test-Path -LiteralPath $stateFile) { $state = Read-Json $stateFile }
    if (-not $state -and -not $Backfill) {
        if ($SavePayload) { Write-Log "${module}: no state, nothing saved"; exit 0 }
        Write-Text $stateFile (@{ refs = $tips; transcriptUtc = $startedAt.ToString('o'); wipHash = '' ; context = @{} } | ConvertTo-Json -Depth 5)
        Write-Log "${module}: baseline recorded, nothing annotated"
        exit 0
    }
    $old = @{}; $since = [datetime]::MinValue; $oldWip = ''
    if ($state) {
        $oldWip = [string]$state.wipHash
        if (-not $Backfill) {
            foreach ($p in $state.refs.PSObject.Properties) {
                # A rewritten branch may have lost its old tip to gc.
                if (Invoke-GitText $RepoPath @('rev-parse', '-q', '--verify', "$($p.Value)^{commit}") -Soft) { $old[$p.Name] = $p.Value }
            }
            $since = ([datetimeoffset]$state.transcriptUtc).UtcDateTime
        }
    }
    $oldShas = @($old.Values | Select-Object -Unique)

    $sharedProps = @($cfg.sharedBranches.PSObject.Properties)
    $sharedNames = @($sharedProps | ForEach-Object { $_.Value })
    $sharedRefs = @($tips.Keys | Where-Object { $sharedNames -contains (Get-BranchName $_) })
    $ignoredShas = @($tips.Keys | Where-Object { $cfg.ignoredBranches -contains (Get-BranchName $_) } | ForEach-Object { $tips[$_] })
    # Shared branches as published on the remote, by stage (dev, preprod, release).
    $stageRefs = [ordered]@{}
    foreach ($p in $sharedProps) {
        $stageRefs[$p.Name] = @($sharedRefs | Where-Object { $_ -like 'refs/remotes/*' -and $p.Value -contains (Get-BranchName $_) })
    }

    $commits = [ordered]@{}
    function Add-Commit($c, $branch) {
        if (-not $commits.Contains($c.Sha)) {
            $c | Add-Member -NotePropertyName Branches -NotePropertyValue (New-Object Collections.Generic.List[string])
            $commits[$c.Sha] = $c
        }
        if (-not $commits[$c.Sha].Branches.Contains($branch)) { $commits[$c.Sha].Branches.Add($branch) }
    }
    if ($isLib) {
        foreach ($ref in $tips.Keys) {
            foreach ($c in @(Get-Commits @($tips[$ref]) $oldShas)) { if ($c.Mine) { Add-Commit $c (Get-BranchName $ref) } }
        }
    } else {
        # Shared branches: only my commits, compared with their own old tip so arrivals from a feature branch are seen.
        foreach ($ref in $sharedRefs) {
            $ex = if ($old[$ref]) { @($old[$ref]) } else { $oldShas }
            foreach ($c in @(Get-Commits @($tips[$ref]) $ex)) { if ($c.Mine) { Add-Commit $c (Get-BranchName $ref) } }
        }
        # Branches I touch: every commit not already on a shared or ignored branch.
        $touchedRefs = @()
        $baseShas = @($sharedRefs | ForEach-Object { $tips[$_] }) + $ignoredShas
        foreach ($ref in $tips.Keys) {
            $b = Get-BranchName $ref
            if ($sharedNames -contains $b -or $cfg.ignoredBranches -contains $b) { continue }
            $own = @(Get-Commits @($tips[$ref]) $baseShas)
            if ($b -ne $current -and -not @($own | Where-Object { $_.Mine }).Count) { continue }
            $touchedRefs += $ref
            $seen = if ($old[$ref]) { @($old[$ref]) } else { $oldShas }
            foreach ($c in @(Get-Commits @($tips[$ref]) (@($baseShas) + $seen))) { Add-Commit $c $b }
        }
    }

    # Work in progress: collected on close; cleared by any run once the tree is clean.
    $wip = ''; $newWip = $oldWip; $wipFiles = @(); $status = @()
    # On shared branches only commits count: uncommitted work there is never reported.
    $wipAllowed = $cfg.ignoredBranches -notcontains $current -and $sharedNames -notcontains $current
    $status = @(Invoke-GitLines $RepoPath @('status', '--porcelain', '-uall'))
    if (-not $status.Count) { $newWip = '' }
    elseif ($wipAllowed -and $Trigger -ne 'hourly') {
        $wipFiles = @($status | ForEach-Object { ($_.Substring(3) -replace '^.* -> ', '').Trim('"') })
        $wip = Invoke-GitText $RepoPath @('diff', 'HEAD', '--no-color', '--no-ext-diff') -Soft
        foreach ($s in @($status | Where-Object { $_.StartsWith('??') })) {
            $rel = $s.Substring(3).Trim('"'); $full = Join-Path $RepoPath $rel
            if ($rel -match '(\.(java|xml|yml|yaml|properties|json|md|sql|xsd|wsdl|bat|ps1|txt)|Dockerfile)$' -and
                (Test-Path -LiteralPath $full -PathType Leaf) -and (Get-Item -LiteralPath $full -Force).Length -lt 200KB) {
                $wip += "`n+++ new file: $rel`n" + [IO.File]::ReadAllText($full, $Utf8)
            }
        }
        $newWip = Get-Hash (($status -join "`n") + $wip)
    }
    $wipState = if ($newWip -eq $oldWip) { 'unchanged' } elseif ($newWip) { 'changed' } else { 'cleared' }

    # Data shown on each page that can change without commits: ticket, status, overlays.
    $pages = [ordered]@{}; $flux = $null; $script:myCommits = $null; $script:azureStages = $null; $stageSets = @{}; $context = @{}; $contextChanged = @()
    if ($state.context) { foreach ($p in $state.context.PSObject.Properties) { $context[$p.Name] = [string]$p.Value } }
    $dataOnly = -not $commits.Count -and $wipState -eq 'unchanged'
    if (-not $isLib -and (-not $dataOnly -or $context.Count)) {
        $flux = Get-FluxStages $cfg $module
        $appCfg = $null
        try { $appCfg = Get-AppConfig $cfg $module } catch { Write-Log "${module}: integration common data not read: $($_.Exception.Message)" }
        $flows = @(Find-Flows (@($touchedRefs) + $sharedRefs) ([bool]$wip))
        $inStage = @{}
        foreach ($stage in $stageRefs.Keys) { $inStage[$stage] = @($stageRefs[$stage] | ForEach-Object { Find-Flows @($_) $false -NamesOnly } | ForEach-Object { $_.name }) }
        $yes = 'S' + [char]0xEC
        foreach ($flow in $flows) {
            $stages = [ordered]@{}
            foreach ($stage in $stageRefs.Keys) {
                $stages[$stage] = if (-not $stageRefs[$stage].Count) {
                    if ($platforms[$flow.name] -eq 'AKS' -and -not $flux) { 'Da verificare' } elseif ($flux -and $flux[$stage].present) { "$yes (overlay)" } else { 'No' }
                } elseif ($inStage[$stage] -notcontains $flow.name) { 'No' }
                elseif (Test-PendingWork $flow $stageRefs[$stage][0] (@($touchedRefs) + $sharedRefs)) { 'Parziale' }
                else { $yes }
            }
            # Accept only plain keys: the file can be edited by hand.
            $links = @([regex]::Matches([string]$tickets[$flow.name], '\b[A-Z][A-Z0-9_]*-\d+\b') | ForEach-Object { if ($cfg.jiraBrowseUrl) { "[$($_.Value)]($($cfg.jiraBrowseUrl)$($_.Value))" } else { $_.Value } })
            $pages[$flow.name] = [ordered]@{ platform = $platforms[$flow.name]; ticket = $(if ($links.Count) { $links -join ', ' } else { 'UNKNOWN' }); status = $stages
                mergeTables = @(Get-MergeTables $flow (@($touchedRefs) + $sharedRefs)) }
            if ($appCfg) {
                # APP_CONFIGURATION keys this flow reads ("key." + the property name), with the same filter as the FluxCD values.
                $ac = [ordered]@{}
                foreach ($s in $appCfg.PSObject.Properties) {
                    $vals = [ordered]@{}
                    foreach ($p in $s.Value.PSObject.Properties) {
                        if ((Test-FluxValue $p.Name $p.Value) -and @(Get-KeyFlows ($p.Name -replace '^key\.', '')) -contains $flow.name) { $vals[$p.Name] = $p.Value }
                    }
                    $ac[$s.Name] = $vals
                }
                $pages[$flow.name].appConfig = $ac
            }
            if ($platforms[$flow.name] -eq 'Azure Functions') {
                # Only the addresses this flow's code reads, with the same filter as the FluxCD values.
                $azure = [ordered]@{}
                foreach ($s in (Get-AzureStages).GetEnumerator()) {
                    $vals = [ordered]@{}
                    foreach ($k in $s.Value.values.Keys) {
                        if ((Test-FluxValue $k $s.Value.values[$k]) -and @(Get-KeyFlows $k) -contains $flow.name) { $vals[$k] = $s.Value.values[$k] }
                    }
                    $azure[$s.Key] = [ordered]@{ present = $s.Value.present; exposedBase = $s.Value.exposedBase; values = $vals }
                }
                $pages[$flow.name].azure = $azure
            }
        }
        # Without fluxcd the comparison would be meaningless.
        # Configured but unreadable data must not look like a change.
        if ($flux -and ($appCfg -or -not $cfg.appConfigPath)) {
            $fluxJson = $flux | ConvertTo-Json -Depth 5 -Compress
            $hashes = @{}
            foreach ($n in $pages.Keys) { $hashes[$n] = Get-Hash (($pages[$n] | ConvertTo-Json -Depth 5 -Compress) + $fluxJson) }
            $contextChanged = @($context.Keys | Where-Object { $hashes[$_] -and $hashes[$_] -ne $context[$_] } | Sort-Object)
            foreach ($n in $contextChanged) { $context[$n] = $hashes[$n] }
        }
    }
    if ($dataOnly -and -not $contextChanged.Count) {
        Write-Log "${module}: nothing new ($Trigger)"
        # Keep tips fresh, so irrelevant commits are not re-read every hour.
        if ($state -and -not $dry -and -not $Backfill -and -not $TestFlow -and -not $fetchFailed) {
            $state.refs = [pscustomobject]$tips
            Write-Text $stateFile ($state | ConvertTo-Json -Depth 5)
        }
        exit 0
    }

    $sb = New-Object Text.StringBuilder
    $head = [ordered]@{ module = $module; kind = $(if ($isLib) { 'library' } else { 'module' }); trigger = $Trigger
        date = (Get-Date).ToString('yyyy-MM-dd'); currentBranch = $current; workInProgress = $wipState
        fetchFailed = $fetchFailed; notionParentPage = $cfg.notionParentPage
        knownFlows = @($flows | ForEach-Object { $_.name }); branchExists = [ordered]@{}; contextChanged = $contextChanged; pages = $pages; fluxcd = $flux }
    # A missing branch means "not foreseen", not "late".
    foreach ($stage in $stageRefs.Keys) { $head.branchExists[$stage] = ($stageRefs[$stage].Count -gt 0) }
    [void]$sb.AppendLine('## HEADER').AppendLine(($head | ConvertTo-Json -Depth 8)).AppendLine('## TEMPLATE').AppendLine($template)

    $touched = New-Object Collections.Generic.List[string]
    $diffText = New-Object Text.StringBuilder
    $sorted = @($commits.Values | Sort-Object { [datetimeoffset]$_.Date })
    [void]$sb.AppendLine('## COMMITS (context only, never list them in the notes)')
    foreach ($c in $sorted) {
        $files = @(Invoke-GitLines $RepoPath @('show', '--format=', '--name-only', $c.Sha))
        $names = @($c.Branches | ForEach-Object { Get-FlowNames $files $_ $c.Sha } | Select-Object -Unique)
        if ($TestFlow -and $names -notcontains $TestFlow) { continue }
        if ($TestFlow) { $names = @($TestFlow) }
        # A branch match beats the fallback.
        if ($names.Count -gt 1) { $names = @($names | Where-Object { $_ -ne 'Da classificare' }) }
        foreach ($n in $names) { if (-not $touched.Contains($n)) { $touched.Add($n) } }
        $in = @(foreach ($stage in $stageRefs.Keys) {
            foreach ($r in $stageRefs[$stage]) { if (Test-Ancestor $c.Sha $tips[$r]) { $stage; break } }
        })
        $isSeen = $false
        foreach ($o in $oldShas) { if (Test-Ancestor $c.Sha $o) { $isSeen = $true; break } }
        $body = (Invoke-GitText $RepoPath @('log', '-1', '--format=%b', $c.Sha)).Trim()
        [void]$sb.AppendLine(([ordered]@{ date = $c.Date; author = $(if ($c.Mine) { 'me' } else { $c.Author }); subject = $c.Subject; body = $body
            branches = @($c.Branches); presentIn = $in; flows = $names; alreadyAnnotated = $isSeen; files = $files } | ConvertTo-Json -Depth 5 -Compress))
        if (-not $isSeen -and $diffText.Length -lt $cfg.maxDiffChars) {
            [void]$diffText.AppendLine("### $($c.Date) $($c.Subject)").AppendLine((Invoke-GitText $RepoPath @('show', '--format=', '--no-color', '--no-ext-diff', $c.Sha)))
        }
    }
    [void]$sb.AppendLine('## DIFFS').AppendLine((Limit-Text $diffText.ToString() $cfg.maxDiffChars))
    if ($wip) {
        $wipFlows = @(Get-FlowNames $wipFiles $current)
        foreach ($n in $wipFlows) { if (-not $touched.Contains($n)) { $touched.Add($n) } }
        [void]$sb.AppendLine("## WORK IN PROGRESS (not committed) flows=$($wipFlows -join ', ')").AppendLine(($status -join "`n")).AppendLine((Limit-Text $wip $cfg.maxDiffChars))
    }

    # Current source of the touched flows, to explain how they work.
    $annotated = @($touched | Where-Object { $_ -ne 'Da classificare' })
    foreach ($n in $contextChanged) { if (-not $TestFlow -and -not $touched.Contains($n)) { $touched.Add($n) } }
    if (-not $isLib -and $touched.Count) {
        $refBranch = $current
        # With no work to describe, the most recent shared branch that has the flow is the reference.
        if ($dataOnly) { $ref0 = @($stageRefs.Values | ForEach-Object { $_ })[0]; if ($ref0) { $refBranch = Get-BranchName $ref0 } }
        if ($sorted.Count) { $refBranch = $sorted[-1].Branches[0] }
        $refNames = @("refs/heads/$refBranch", "refs/remotes/origin/$refBranch" | Where-Object { $tips[$_] })
        if ($refNames.Count) {
            # Prefer the side that contains the other.
            $ref = $refNames[0]
            if ($refNames.Count -eq 2 -and (Test-Ancestor $refNames[0] $refNames[1])) { $ref = $refNames[1] }
            $src = New-Object Text.StringBuilder
            $sel = @($flows | Where-Object { $touched -contains $_.name } | ForEach-Object { $_.paths })
            $files = @(Invoke-GitLines $RepoPath @('ls-tree', '-r', '--name-only', $ref) | Where-Object { $_ -like 'src/main/*' })
            $first = @($files | Where-Object { $f = "/$_"; @($sel | Where-Object { $f.Contains($_) }).Count })
            $rest = @($files | Where-Object { $_ -match '/shared/|application\.yml$' })
            foreach ($f in @(($first + $rest) | Where-Object { $_ -notmatch '\.gitkeep$|package-info\.java$' })) {
                if ($src.Length -ge $cfg.maxSourceChars) { break }
                [void]$src.AppendLine("### $f").AppendLine((Invoke-GitText $RepoPath @('show', "${ref}:$f") -Soft))
            }
            [void]$sb.AppendLine("## SOURCE ($refBranch)").AppendLine((Limit-Text $src.ToString() $cfg.maxSourceChars))
        }
    }
    # A data-only run must not consume the sessions: the next commit needs them.
    $talk = if ($dataOnly) { '' } else { Get-Transcript $since }
    [void]$sb.AppendLine('## SESSIONS (only to understand the reasons, never copy into the notes)').AppendLine($talk)
    $payload = $sb.ToString()

    if ($dry) {
        # Transcripts are only counted here: they must not be saved anywhere.
        $preview = if ($SavePayload) { $SavePayload } else { Join-Path $Base "out\$module-$Trigger.md" }
        $shown = $payload.Substring(0, $payload.Length - $talk.Length - [Environment]::NewLine.Length)
        Write-Text $preview ($shown + "[$($talk.Length) characters, not saved]")
        Write-Log "${module}: DRY RUN $Trigger commits=$($commits.Count) wip=$wipState flows=[$($touched -join ', ')] sessions=$($talk.Length) chars=$($payload.Length)"
        exit 0
    }

    if (-not (Test-Path -LiteralPath (Join-Path $env:USERPROFILE ".claude\skills\$($cfg.skill)\SKILL.md"))) { throw "skill '$($cfg.skill)' is missing" }
    # Claude starts outside this repository, so its CLAUDE.md is not loaded into every annotation.
    $runDir = Join-Path $env:LOCALAPPDATA 'Annota\run'
    [void][IO.Directory]::CreateDirectory($runDir)
    $claude = Join-Path $env:USERPROFILE '.local\bin\claude.exe'
    $tools = @('create-pages', 'update-page', 'fetch') | ForEach-Object { "mcp__claude_ai_Notion__notion-$_" }
    $r = Invoke-Proc $claude (@('-p', '--model', $cfg.model, '--permission-mode', 'dontAsk', '--no-session-persistence',
        '--tools', 'Skill,ToolSearch', '--allowedTools', "Skill($($cfg.skill))", 'ToolSearch') + $tools) $runDir "/$($cfg.skill)`n`n$payload" $cfg.claudeTimeoutSeconds
    # The skill must end its answer with ANNOTA_OK, only after re-reading what it wrote.
    if ($r.Code -ne 0 -or $r.Out.TrimEnd() -notmatch '(?m)^ANNOTA_OK\s*\z') {
        throw "claude failed (exit $($r.Code)): $(Limit-Text ($r.Out + $r.Err).Trim() 500)"
    }
    if ($flux -and $hashes) { foreach ($n in $annotated) { if ($hashes[$n]) { $context[$n] = $hashes[$n] } } }
    if ($TestFlow) {
        # The page now exists: follow its data from here on.
        if ($state) { $state | Add-Member -NotePropertyName context -NotePropertyValue $context -Force; Write-Text $stateFile ($state | ConvertTo-Json -Depth 5) }
        Write-Log "${module}: test annotation of $TestFlow written"; Write-Host $r.Out; exit 0
    }
    $talkUtc = if ($dataOnly -and $state) { ([datetimeoffset]$state.transcriptUtc).UtcDateTime.ToString('o') } else { $startedAt.ToString('o') }
    Write-Text $stateFile (@{ refs = $tips; transcriptUtc = $talkUtc; wipHash = $newWip; context = $context } | ConvertTo-Json -Depth 5)
    Write-Log "${module}: annotated ($Trigger)"
} catch {
    Write-Log "${module}: ERROR line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"
    exit 1
} finally {
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
