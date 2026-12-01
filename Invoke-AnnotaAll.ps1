# Hourly round over every module and the shared library.
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
$cfg = Get-Config
foreach ($r in (@(Get-ModuleRepos $cfg) + @($cfg.libPath | Where-Object { $_ }))) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Base 'Invoke-Annota.ps1') -RepoPath $r -Trigger hourly
}
