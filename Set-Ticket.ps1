# Links a Jira ticket to a flow; several tickets are separated by commas. Replaces the previous value.
param(
    [Parameter(Mandatory = $true)][string]$Module,
    [Parameter(Mandatory = $true)][string]$Flow,
    [Parameter(Mandatory = $true)][string]$Ticket
)
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
$cfg = Get-Config
if ($Module -notlike $cfg.modulePattern) { throw "'$Module' is not a module ($($cfg.modulePattern))" }
$Flow = $Flow.Trim() -creplace '_(Manually|Scheduler)$', ''
if (-not $Flow) { throw 'empty flow name' }
# Accepts keys and Jira links, stores only the keys.
$keys = @(foreach ($t in ($Ticket -split '[,\s]+' | Where-Object { $_ })) {
    if ($t -notmatch '^(?:https?://\S+/browse/)?([A-Za-z][A-Za-z0-9_]*-\d+)(?:[?#/]\S*)?$') { throw "'$t' is not a Jira ticket" }
    $Matches[1].ToUpperInvariant()
}) | Select-Object -Unique
if (-not $keys) { throw 'no ticket given' }

$file = Join-Path $Base 'tickets.json'
$mutex = New-Object Threading.Mutex($false, 'Local\Annota-Tickets')
$owned = $false
try {
    try { $owned = $mutex.WaitOne(10000) } catch [Threading.AbandonedMutexException] { $owned = $true }
    if (-not $owned) { throw 'tickets.json is locked' }
    $all = if (Test-Path -LiteralPath $file) { Read-Json $file } else { New-Object psobject }
    if (-not $all.PSObject.Properties[$Module]) { $all | Add-Member -NotePropertyName $Module -NotePropertyValue (New-Object psobject) }
    $all.$Module | Add-Member -NotePropertyName $Flow -NotePropertyValue ($keys -join ', ') -Force
    Write-Text $file ($all | ConvertTo-Json -Depth 5)
} finally {
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
Write-Host "$Module / ${Flow}: $($keys -join ', ')"
