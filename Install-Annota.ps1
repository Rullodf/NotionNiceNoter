# Registers the scheduled tasks for the current user, without admin rights.
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
function New-AnnotaAction($file) {
    New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Base\$file`""
}
$triggers = 9..18 | ForEach-Object { New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At ([datetime]::Today.AddHours($_)) }
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName 'Annota-Hourly' -Action (New-AnnotaAction 'Invoke-AnnotaAll.ps1') -Trigger $triggers -Settings $s -Principal $principal -Force | Out-Null
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'Annota-Watcher' -Action (New-AnnotaAction 'Watch-IntelliJ.ps1') -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $user) -Settings $s -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName 'Annota-Watcher'
Write-Log 'installed'
