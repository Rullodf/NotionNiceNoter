# Removes the scheduled tasks. Scripts, state and logs stay on disk.
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
foreach ($n in 'Annota-Hourly', 'Annota-Watcher') {
    Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
}
$watcher = (Join-Path $Base 'Watch-IntelliJ.ps1')
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains("-File `"$watcher`"") } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Log 'uninstalled'
