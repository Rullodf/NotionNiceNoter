# Shared helpers. ASCII only: Windows PowerShell 5.1 reads BOM-less files as ANSI.
$ErrorActionPreference = 'Stop'
$script:Base = $PSScriptRoot
$script:Utf8 = New-Object System.Text.UTF8Encoding $false
foreach ($d in 'state', 'out', 'logs') { [void][IO.Directory]::CreateDirectory((Join-Path $Base $d)) }

function Read-Json($path) { [IO.File]::ReadAllText($path, $Utf8) | ConvertFrom-Json }
function Write-Text($path, $text) {
    $tmp = "$path.tmp"
    [IO.File]::WriteAllText($tmp, $text, $Utf8)
    Move-Item -LiteralPath $tmp -Destination $path -Force
}
function Write-Log($message) {
    $file = Join-Path $Base ("logs\annota-{0:yyyy-MM}.log" -f (Get-Date))
    $line = "{0:yyyy-MM-dd HH:mm:ss} [{1}] {2}`r`n" -f (Get-Date), $PID, $message
    foreach ($i in 1..5) {
        try { [IO.File]::AppendAllText($file, $line, $Utf8); break } catch { Start-Sleep -Milliseconds 100 }
    }
    Write-Host $line.TrimEnd()
}
function Get-Config { Read-Json (Join-Path $Base 'config.json') }

function Invoke-Proc($exe, [string[]]$arguments, $cwd, $stdin = '', $timeoutSec = 120) {
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = (@($arguments) | ForEach-Object {
        if ($_ -match '[\s"]' -or $_ -eq '') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' '
    $psi.WorkingDirectory = $cwd
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = $Utf8
    $psi.StandardErrorEncoding = $Utf8
    $psi.EnvironmentVariables['GIT_TERMINAL_PROMPT'] = '0'
    $psi.EnvironmentVariables['GCM_INTERACTIVE'] = 'never'
    # Git must never take optional locks: the IDE works in the same repository.
    $psi.EnvironmentVariables['GIT_OPTIONAL_LOCKS'] = '0'
    # Claude must wait for the Notion connector: otherwise it may start without its tools.
    $psi.EnvironmentVariables['MCP_CONNECTION_NONBLOCKING'] = 'false'
    # .NET Framework writes the BOM of the console input encoding to the child's stdin: it would hide the slash command.
    try { [Console]::InputEncoding = $Utf8 } catch { }
    $p = [Diagnostics.Process]::Start($psi)
    $out = $p.StandardOutput.ReadToEndAsync()
    $err = $p.StandardError.ReadToEndAsync()
    try {
        $bytes = $Utf8.GetBytes([string]$stdin)
        $p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
    } catch [IO.IOException] { }
    try { $p.StandardInput.Close() } catch { }
    if (-not $p.WaitForExit($timeoutSec * 1000)) {
        & taskkill.exe /PID $p.Id /T /F | Out-Null
        throw "Timeout after ${timeoutSec}s: $exe"
    }
    [pscustomobject]@{ Code = $p.ExitCode; Out = $out.Result; Err = $err.Result }
}

# Runs git and returns stdout; throws on failure unless -Soft is given.
function Invoke-GitText([string]$repo, [string[]]$arguments, [switch]$Soft, [int]$TimeoutSec = 120) {
    $r = Invoke-Proc 'git.exe' (@('-c', 'core.quotepath=false') + $arguments) $repo '' $TimeoutSec
    if ($r.Code -ne 0) {
        if ($Soft) { return '' }
        throw "git $($arguments[0]) failed ($($r.Code)): $($r.Err.Trim())"
    }
    $r.Out
}
function Invoke-GitLines([string]$repo, [string[]]$arguments, [switch]$Soft) {
    $t = Invoke-GitText $repo $arguments -Soft:$Soft
    @($t -split "`r?`n" | Where-Object { $_ -ne '' })
}

# Module repositories: api-* folders below root that are git repositories.
function Get-ModuleRepos($cfg) {
    $found = New-Object Collections.Generic.List[string]
    $todo = New-Object Collections.Generic.Queue[object]
    $todo.Enqueue(@($cfg.root, 0))
    while ($todo.Count) {
        $dir, $depth = $todo.Dequeue()
        foreach ($d in @(Get-ChildItem -LiteralPath $dir -Directory -ErrorAction SilentlyContinue)) {
            $isRepo = Test-Path -LiteralPath (Join-Path $d.FullName '.git')
            if ($isRepo -and $d.Name -like $cfg.modulePattern) { $found.Add($d.FullName) }
            elseif (-not $isRepo -and $depth -lt 4) { $todo.Enqueue(@($d.FullName, ($depth + 1))) }
        }
    }
    $found.ToArray()
}
# Files of a ref in one git call. Sizes are in bytes, so each blob is decoded on its own.
function Read-GitBlobs([string]$repo, [string]$ref, [string[]]$files) {
    $res = @{}
    if (-not $files.Count) { return $res }
    $psi = New-Object Diagnostics.ProcessStartInfo 'git.exe', 'cat-file --batch'
    $psi.WorkingDirectory = $repo; $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables['GIT_OPTIONAL_LOCKS'] = '0'
    $p = [Diagnostics.Process]::Start($psi)
    $ms = New-Object IO.MemoryStream
    $copy = $p.StandardOutput.BaseStream.CopyToAsync($ms)
    $err = $p.StandardError.ReadToEndAsync()
    $w = New-Object IO.StreamWriter($p.StandardInput.BaseStream, $Utf8)
    foreach ($f in $files) { $w.Write("${ref}:$f`n") }
    $w.Close()
    $copy.Wait(); $p.WaitForExit(); [void]$err.Result
    $bytes = $ms.ToArray(); $pos = 0; $i = 0
    while ($pos -lt $bytes.Length -and $i -lt $files.Count) {
        $nl = [Array]::IndexOf($bytes, [byte]10, $pos)
        if ($nl -lt 0) { break }
        $head = ([Text.Encoding]::ASCII.GetString($bytes, $pos, $nl - $pos)) -split ' '
        $pos = $nl + 1
        if ($head[1] -eq 'blob') { $size = [int]$head[2]; $res[$files[$i]] = $Utf8.GetString($bytes, $pos, $size); $pos += $size + 1 }
        $i++
    }
    $res
}
function Limit-Text([string]$text, [int]$max, [switch]$KeepEnd) {
    if ($text.Length -le $max) { return $text }
    if ($KeepEnd) { return "[...truncated...]`n" + $text.Substring($text.Length - $max) }
    $text.Substring(0, $max) + "`n[...truncated...]"
}
