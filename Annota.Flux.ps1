# Reads a module's overlays from fluxcd. Read only: fetch, ls-tree, grep and show, never the working tree.
# ASCII only, like the other scripts.

function Get-FluxText($cfg, [string]$file) { Invoke-GitText $cfg.fluxPath @('show', "$($cfg.fluxRef):$file") }

# Only addresses and triggers may reach the notes: no credentials, databases or caches.
function Test-FluxValue([string]$key, [string]$value) {
    if (-not $value) { return $false }
    if ($key -notmatch 'URL|URI|HOST|PATH|ENDPOINT|SHARE|FILENAME|CRON|ENABLED|^APPLICATION_ENV$') { return $false }
    if ($key -match 'SQL|JDBC|DATASOURCE|REDIS|PASSW|SECRET|CREDENTIAL|CONNECTION|USER|_KEY|APIKEY|OCP|OTEL') { return $false }
    if ($key -match 'TOKEN' -and $key -notmatch '_(URL|URI|PATH)$') { return $false }
    if ($value -match '^jdbc:|AccountKey|SharedAccess|://[^/\s]*:[^/\s]*@|://[^/\s]*@|[?&;](sig|code|key|token|password|pwd|secret|subscription-key|api[_-]?key)=') { return $false }
    $true
}
function ConvertFrom-YamlScalar([string]$v) {
    $v = $v.Trim()
    if ($v -match '^"([^"]*)"') { return $Matches[1] }
    if ($v -match "^'([^']*)'") { return $Matches[1] }
    ($v -replace '\s+#.*$', '').Trim()
}
# Applies the values of one YAML file that belong to the module.
function Add-FluxValues([string]$text, [string]$deployment, [string[]]$maps, $values, [ref]$replicas) {
    foreach ($doc in [regex]::Split($text, '(?m)^---.*$')) {
        $lines = $doc -split "`r?`n"
        $name = ''; if ($doc -match '(?m)^metadata:\s*\r?\n(?:\s+.*\r?\n)*?\s{2}name:\s*(\S+)') { $name = $Matches[1].Trim('"') }
        if ($doc -match '(?m)^kind:\s*ConfigMap\s*$' -and $maps -contains $name) {
            $in = $false
            foreach ($l in $lines) {
                if ($l -match '^data:') { $in = $true } elseif ($l -match '^\S' -and $l -notmatch '^#') { $in = $false }
                elseif ($in -and $l -match '^  ([A-Za-z0-9_.-]+):(.*)$') { $values[$Matches[1]] = ConvertFrom-YamlScalar $Matches[2] }
            }
        } elseif ($doc -match '(?m)^kind:\s*Deployment\s*$' -and $name -eq $deployment) {
            if ($doc -match '(?m)^  replicas:\s*(\d+)') { $replicas.Value = [int]$Matches[1] }
            for ($i = 0; $i -lt $lines.Count - 1; $i++) {
                if ($lines[$i] -match '^\s+- name:\s*([A-Z][A-Z0-9_]*)\s*$') {
                    $k = $Matches[1]
                    if ($lines[$i + 1] -match '^\s+value:(.*)$') { $values[$k] = ConvertFrom-YamlScalar $Matches[1] }
                }
            }
        } elseif ($doc -match '(?m)^kind:\s*Kustomization\s*$') {
            $section = ''; $map = ''
            foreach ($l in $lines) {
                if ($l -match '^([A-Za-z]+):') { $section = $Matches[1]; $map = '' }
                elseif ($section -eq 'configMapGenerator') {
                    if ($l -match '^\s*- name:\s*(\S+)') { $map = $Matches[1] }
                    elseif ($l -match '^\s+name:\s*(\S+)') { $map = $Matches[1] }
                    elseif ($maps -contains $map -and $l -match '^\s+- "?([A-Za-z0-9_.-]+)=(.*?)"?\s*$') { $values[$Matches[1]] = $Matches[2] }
                }
            }
        }
    }
}
# Returns stage -> { present, tag, replicas, values }, or $null when fluxcd cannot be read.
function Get-FluxStages($cfg, [string]$module) {
    if (-not $cfg.fluxPath -or -not (Test-Path -LiteralPath (Join-Path $cfg.fluxPath '.git'))) { return $null }
    # Several modules run in a row: one fetch every ten minutes is enough.
    $fetched = Get-Item -LiteralPath (Join-Path $cfg.fluxPath '.git\FETCH_HEAD') -ErrorAction SilentlyContinue
    if (-not $fetched -or $fetched.LastWriteTimeUtc -lt [datetime]::UtcNow.AddMinutes(-10)) {
        try { [void](Invoke-GitText $cfg.fluxPath @('fetch', '--all', '--quiet') -TimeoutSec 120) }
        catch { Write-Log "${module}: fluxcd fetch failed, using local data: $($_.Exception.Message)" }
    }
    $all = @(Invoke-GitLines $cfg.fluxPath @('ls-tree', '-r', '--name-only', $cfg.fluxRef, '--', 'namespaces'))
    if (-not $all.Count) { throw "fluxcd: no namespaces in $($cfg.fluxRef)" }
    $res = [ordered]@{}
    foreach ($s in $cfg.fluxOverlays.PSObject.Properties) { $res[$s.Name] = [ordered]@{ present = $false; tag = '-'; values = [ordered]@{} } }
    $image = '/' + [regex]::Escape($module)
    $hits = @(Invoke-GitLines $cfg.fluxPath @('grep', '-lE', "image: .*$image(:|`$)", $cfg.fluxRef, '--', 'namespaces') -Soft | ForEach-Object { $_.Substring($cfg.fluxRef.Length + 1) })
    foreach ($file in $hits) {
        if ($file -notmatch '^(namespaces/[^/]+/workloads)/base/') { continue }
        $root = $Matches[1]
        $docs = @([regex]::Split((Get-FluxText $cfg $file), '(?m)^---.*$') | Where-Object { $_ -match "image:\s*\S*$image(:|\s)" -and $_ -match '(?m)^kind:\s*Deployment\s*$' })
        if (-not $docs.Count) { continue }
        if ($docs[0] -notmatch '(?m)^metadata:\s*\r?\n\s{2}name:\s*(\S+)') { continue }
        $deployment = $Matches[1]
        $maps = @([regex]::Matches($docs[0], 'configMapRef:\s*\r?\n\s*name:\s*(\S+)') | ForEach-Object { $_.Groups[1].Value })
        $baseText = @($all | Where-Object { $_ -like "$root/base/*.y*ml" } | ForEach-Object { Get-FluxText $cfg $_ })
        foreach ($s in $cfg.fluxOverlays.PSObject.Properties) {
            foreach ($overlay in $s.Value) {
                $kfile = "$root/overlays/$overlay/kustomization.yaml"
                if ($all -notcontains $kfile) { continue }
                $k = Get-FluxText $cfg $kfile
                # The tag in the overlay is the version of that environment.
                if ($k -notmatch "(?m)^\s*- name:\s*\S*$image\s*\r?\n(?:\s+newName:.*\r?\n)?\s+newTag:\s*(\S+)") { continue }
                $tag = $Matches[1].Trim('"', "'")
                $values = [ordered]@{}; $replicas = 1
                foreach ($t in $baseText) { Add-FluxValues $t $deployment $maps $values ([ref]$replicas) }
                Add-FluxValues $k $deployment $maps $values ([ref]$replicas)
                foreach ($f in @($all | Where-Object { $_ -like "$root/overlays/$overlay/*.y*ml" -and $_ -ne $kfile })) {
                    if ($k.Contains(($f -split '/')[-1])) { Add-FluxValues (Get-FluxText $cfg $f) $deployment $maps $values ([ref]$replicas) }
                }
                if ($replicas -lt 1) { continue }
                $e = $res[$s.Name]; $e.present = $true; $e.tag = $tag
                foreach ($key in @($values.Keys | Sort-Object)) { if (Test-FluxValue $key $values[$key]) { $e.values[$key] = $values[$key] } }
            }
        }
    }
    $res
}
