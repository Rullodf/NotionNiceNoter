# Reads the APP_CONFIGURATION table as the Liquibase repository builds it, environment by environment:
# its changesets are replayed in memory, in include order. Read only: fetch, ls-tree and cat-file.
# Unsupported SQL is skipped and counted, never guessed. ASCII only, like the other scripts.

$script:SqlToken = [regex]"N?'(?:[^']|'')*'|\[[^\]]*\]|[A-Za-z_][\w.\-]*|-?\d+(?:\.\d+)?|<>|!=|[(),=;*<>]"

function ConvertFrom-SqlValue([string]$t) {
    if ($t -match "^N?'(.*)'$") { return $Matches[1] -replace "''", "'" }
    if ($t -ieq 'NULL') { return $null }
    $t
}
function Test-SqlLiteral([string]$t) { $t -match "^N?'" -or $t -match '^-?\d' -or $t -ieq 'NULL' }
function Get-SqlName([string]$t) { $t.Trim('[', ']').ToLowerInvariant() }

# Parses "a = 'x' AND b = 'y'" from $i; returns the conditions and where the statement ends, or $null if unsupported.
function Read-SqlWhere([string[]]$tok, [int]$i) {
    $conds = @{}
    while ($i -lt $tok.Count -and $tok[$i] -ne ';' -and $tok[$i] -notmatch '^(?i:INSERT|UPDATE|DELETE|GO)$') {
        if ($tok[$i] -ieq 'AND') { $i++; continue }
        if ($i + 2 -ge $tok.Count -or $tok[$i + 1] -ne '=' -or -not (Test-SqlLiteral $tok[$i + 2])) { return $null }
        $conds[(Get-SqlName $tok[$i])] = ConvertFrom-SqlValue $tok[$i + 2]
        $i += 3
    }
    @{ Conds = $conds; Next = $i }
}
function Test-SqlRow($row, $conds) {
    foreach ($c in $conds.Keys) { if ([string]$row[$c] -ine [string]$conds[$c]) { return $false } }
    $true
}
function Skip-SqlStatement([string[]]$tok, [int]$i) {
    $i++
    while ($i -lt $tok.Count -and $tok[$i] -ne ';' -and $tok[$i] -notmatch '^(?i:INSERT|UPDATE|DELETE)$') { $i++ }
    $i
}

# Applies the APP_CONFIGURATION statements of one SQL block to $rows.
function Invoke-AppConfigSql([string]$sql, [Collections.Generic.List[object]]$rows, $stats) {
    $sql = $sql -replace '(?m)--[^\r\n]*$', ''
    # The table may carry the database name: [sqldb-datacommon-dev] DATA_COMMON.APP_CONFIGURATION.
    $sql = $sql -replace '\[[^\]]*\]\s*\.?\s*(?=DATA_COMMON\.APP_CONFIGURATION)', ''
    $tok = @([regex]::Matches($sql, $SqlToken) | ForEach-Object { $_.Value })
    $i = 0
    while ($i -lt $tok.Count) {
        $w = $tok[$i].ToUpperInvariant()
        if ($w -eq 'INSERT' -and $tok[$i + 1] -ieq 'INTO' -and $tok[$i + 2] -match '(?i)APP_CONFIGURATION\]?$') {
            $i += 3; $cols = New-Object Collections.Generic.List[string]
            if ($tok[$i] -eq '(') { $i++; while ($i -lt $tok.Count -and $tok[$i] -ne ')') { if ($tok[$i] -ne ',') { $cols.Add((Get-SqlName $tok[$i])) }; $i++ }; $i++ }
            if ($tok[$i] -ine 'VALUES' -or -not $cols.Count) { $stats.skipped++; $i = Skip-SqlStatement $tok $i; continue }
            $i++
            while ($tok[$i] -eq '(') {
                $i++; $vals = New-Object Collections.Generic.List[object]; $ok = $true
                while ($i -lt $tok.Count -and $tok[$i] -ne ')') {
                    if ($tok[$i] -ne ',') { if (Test-SqlLiteral $tok[$i]) { $vals.Add((ConvertFrom-SqlValue $tok[$i])) } else { $ok = $false } }
                    $i++
                }
                $i++
                if ($ok -and $vals.Count -eq $cols.Count) {
                    $row = @{}; for ($c = 0; $c -lt $cols.Count; $c++) { $row[$cols[$c]] = $vals[$c] }
                    $rows.Add($row); $stats.applied++
                } else { $stats.skipped++ }
                if ($tok[$i] -eq ',') { $i++ }
            }
        } elseif ($w -eq 'UPDATE' -and $tok[$i + 1] -match '(?i)APP_CONFIGURATION\]?$' -and $tok[$i + 2] -ieq 'SET') {
            $start = $i; $i += 3; $set = @{}; $ok = $true
            while ($i -lt $tok.Count -and $tok[$i] -ine 'WHERE' -and $tok[$i] -ne ';' -and $tok[$i] -notmatch '^(?i:INSERT|UPDATE|DELETE)$') {
                if ($tok[$i] -eq ',') { $i++; continue }
                if ($tok[$i + 1] -ne '=' -or -not (Test-SqlLiteral $tok[$i + 2])) { $ok = $false; break }
                $set[(Get-SqlName $tok[$i])] = ConvertFrom-SqlValue $tok[$i + 2]; $i += 3
            }
            $where = @{ Conds = @{}; Next = $i }
            if ($ok -and $tok[$i] -ieq 'WHERE') { $where = Read-SqlWhere $tok ($i + 1) }
            if (-not $ok -or -not $where -or -not $set.Count) { $stats.skipped++; $i = Skip-SqlStatement $tok $start; continue }
            foreach ($row in $rows) { if (Test-SqlRow $row $where.Conds) { foreach ($k in $set.Keys) { $row[$k] = $set[$k] } } }
            $stats.applied++; $i = $where.Next
        } elseif ($w -eq 'DELETE' -and ($tok[$i + 1] -ieq 'FROM' -and $tok[$i + 2] -match '(?i)APP_CONFIGURATION\]?$')) {
            $start = $i; $i += 3
            $where = if ($tok[$i] -ieq 'WHERE') { Read-SqlWhere $tok ($i + 1) } else { $null }
            # A DELETE without WHERE would empty the table: treat it as unsupported.
            if (-not $where -or -not $where.Conds.Count) { $stats.skipped++; $i = Skip-SqlStatement $tok $start; continue }
            [void]$rows.RemoveAll([Predicate[object]] { param($r) Test-SqlRow $r $where.Conds })
            $stats.applied++; $i = $where.Next
        } elseif ($w -match '^(INSERT|UPDATE|DELETE)$' -and ($tok[($i + 1)..($i + 3)] -join ' ') -match '(?i)APP_CONFIGURATION') {
            $stats.skipped++; $i = Skip-SqlStatement $tok $i
        } else { $i++ }
    }
}

function Test-LiquibaseContext([string]$attrs, [string]$envName) {
    if ($attrs -match '\bignore\s*=\s*"true"') { return $false }
    if ($attrs -notmatch '\bcontext\s*=\s*"([^"]*)"') { return $true }
    $ctx = $Matches[1].Trim()
    if (-not $ctx) { return $true }
    # Simple forms only: "dev", "dev, preprod", "!prod".
    foreach ($c in ($ctx -split '\s*(?:,|\bor\b)\s*')) {
        if ($c -match '^!(\S+)$') { if ($Matches[1] -ine $envName) { return $true } }
        elseif ($c -ieq $envName) { return $true }
    }
    $false
}

# Rows of APP_CONFIGURATION for one environment, after replaying its changelogs.
function Get-AppConfigRows($cfg, [string]$envName, $blobs, $stats) {
    $rows = New-Object Collections.Generic.List[object]
    $base = 'src/main/resources'
    $visited = New-Object 'Collections.Generic.HashSet[string]'
    $master = "$base/database/changelog/changelog-master.xml"
    if (-not $blobs.ContainsKey($master)) { throw "integration common data: $master not found" }
    # Depth first, in include order: changesets run in the order Liquibase would run them.
    function Add-Changelog([string]$file) {
        if (-not $visited.Add($file) -or -not $blobs.ContainsKey($file)) { return }
        $xml = $blobs[$file] -replace '(?s)<!--.*?-->', ''
        foreach ($m in [regex]::Matches($xml, '(?s)<include\b([^>]*)/?>|<changeSet\b([^>]*)>(.*?)</changeSet>')) {
            if ($m.Groups[1].Success) {
                $a = $m.Groups[1].Value
                if ($a -notmatch '\bfile\s*=\s*"([^"]+)"') { continue }
                if (-not (Test-LiquibaseContext $a $envName)) { continue }
                $inc = $Matches[1].TrimStart('/')
                $path = if ($a -match '\brelativeToChangelogFile\s*=\s*"true"') { ((Split-Path $file) -replace '\\', '/') + '/' + $inc } else { "$base/$inc" }
                Add-Changelog $path
            } elseif (Test-LiquibaseContext $m.Groups[2].Value $envName) {
                foreach ($s in [regex]::Matches($m.Groups[3].Value, '(?s)<sql\b[^>]*>(.*?)</sql>')) {
                    $sql = $s.Groups[1].Value -replace '(?s)<!\[CDATA\[(.*?)\]\]>', '$1'
                    $sql = $sql.Replace('&lt;', '<').Replace('&gt;', '>').Replace('&quot;', '"').Replace('&apos;', "'").Replace('&amp;', '&')
                    Invoke-AppConfigSql $sql $rows $stats
                }
            }
        }
    }
    Add-Changelog $master
    $rows
}

# For one module: stage -> { key -> value }, values of several consumers joined as "consumer: value".
# Cached on disk by commit, so the SQL is replayed only when the repository changes. $null when not configured or unreadable.
function Get-AppConfig($cfg, [string]$module) {
    if (-not $cfg.appConfigPath -or -not (Test-Path -LiteralPath (Join-Path $cfg.appConfigPath '.git'))) { return $null }
    $ref = if ($cfg.appConfigRef) { $cfg.appConfigRef } else { 'origin/main' }
    $fetched = Get-Item -LiteralPath (Join-Path $cfg.appConfigPath '.git\FETCH_HEAD') -ErrorAction SilentlyContinue
    if (-not $fetched -or $fetched.LastWriteTimeUtc -lt [datetime]::UtcNow.AddMinutes(-10)) {
        try { [void](Invoke-GitText $cfg.appConfigPath @('fetch', '--all', '--quiet') -TimeoutSec 120) }
        catch { Write-Log "${module}: integration common data fetch failed, using local data: $($_.Exception.Message)" }
    }
    $sha = (Invoke-GitText $cfg.appConfigPath @('rev-parse', '-q', '--verify', "$ref^{commit}") -Soft).Trim()
    if (-not $sha) { Write-Log "${module}: integration common data has no $ref"; return $null }
    $cacheFile = Join-Path $Base 'state\appconfig.json'
    $cache = $null
    if (Test-Path -LiteralPath $cacheFile) { try { $cache = Read-Json $cacheFile } catch { $cache = $null } }
    if ($cache -and $cache.sha -eq $sha) { $m = $cache.modules.PSObject.Properties[$module.ToLowerInvariant()]; if ($m) { return $m.Value }; $e = [ordered]@{}; foreach ($s in $cfg.sharedBranches.PSObject.Properties.Name) { $e[$s] = [pscustomobject]@{} }; return [pscustomobject]$e }

    $files = @(Invoke-GitLines $cfg.appConfigPath @('ls-tree', '-r', '--name-only', $sha, '--', 'src/main/resources/database') | Where-Object { $_ -like '*.xml' })
    $blobs = Read-GitBlobs $cfg.appConfigPath $sha $files
    # One replay serves every module: all of them are cached for this commit.
    $all = @{}
    $names = @{ dev = 'dev'; preprod = 'preprod'; release = 'prod' }
    foreach ($stage in $cfg.sharedBranches.PSObject.Properties.Name) {
        $envName = if ($cfg.fluxOverlays.$stage) { @($cfg.fluxOverlays.$stage)[0] } else { $names[$stage] }
        $stats = @{ applied = 0; skipped = 0 }
        foreach ($row in (Get-AppConfigRows $cfg $envName $blobs $stats)) {
            $m = ([string]$row['module']).ToLowerInvariant()
            if (-not $m -or -not $row['key']) { continue }
            if (-not $all.ContainsKey($m)) { $all[$m] = [ordered]@{} }
            if (-not $all[$m].Contains($stage)) { $all[$m][$stage] = [ordered]@{} }
            $k = [string]$row['key']; $v = [string]$row['value']; $consumer = [string]$row['consumer-source']
            $item = if ($consumer -and $consumer -ne 'default') { "${consumer}: $v" } else { $v }
            $values = $all[$m][$stage]
            $values[$k] = if ($values.Contains($k)) { "$($values[$k]); $item" } else { $item }
        }
        if ($stats.skipped) { Write-Log "integration common data ${envName}: $($stats.skipped) statements not understood" }
    }
    $modules = [pscustomobject]@{}
    foreach ($m in $all.Keys) {
        $entry = [ordered]@{}
        foreach ($stage in $cfg.sharedBranches.PSObject.Properties.Name) { $entry[$stage] = if ($all[$m].Contains($stage)) { $all[$m][$stage] } else { [ordered]@{} } }
        $modules | Add-Member -NotePropertyName $m -NotePropertyValue $entry
    }
    Write-Text $cacheFile ([pscustomobject]@{ sha = $sha; modules = $modules } | ConvertTo-Json -Depth 6)
    $empty = [ordered]@{}
    foreach ($stage in $cfg.sharedBranches.PSObject.Properties.Name) { $empty[$stage] = [pscustomobject]@{} }
    if ($modules.PSObject.Properties[$module.ToLowerInvariant()]) { (Read-Json $cacheFile).modules.($module.ToLowerInvariant()) } else { [pscustomobject]$empty }
}
