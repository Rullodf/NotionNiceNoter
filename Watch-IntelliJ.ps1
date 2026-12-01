# Detects IntelliJ projects that get closed or replaced, across all windows.
. (Join-Path $PSScriptRoot 'Annota.Common.ps1')
$cfg = Get-Config
$mutex = New-Object Threading.Mutex($false, 'Local\Annota-Watcher')
try { $owned = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $owned = $true }
if (-not $owned) { Write-Log 'watcher: already running'; exit 0 }

Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class AnnotaWin {
  delegate bool Cb(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(Cb cb, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  public static string[] Titles(int[] pids) {
    var set = new HashSet<int>(pids); var res = new List<string>();
    EnumWindows((h, p) => {
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (set.Contains((int)pid) && IsWindowVisible(h)) {
        var s = new StringBuilder(512); GetWindowText(h, s, 512);
        if (s.Length > 0) res.Add(s.ToString());
      }
      return true;
    }, IntPtr.Zero);
    return res.ToArray();
  }
}
'@
$dash = [string][char]0x2013
$openFile = Join-Path $Base 'state\open-projects.json'
# path -> consecutive misses. Reloaded at start, so a project open at shutdown still gets its close.
$open = @{}
if (Test-Path -LiteralPath $openFile) { try { foreach ($p in (Read-Json $openFile)) { if ($p) { $open[$p] = 0 } } } catch { } }
$byName = @{}; $refreshed = [datetime]::MinValue
Write-Log 'watcher: started'
while ($true) {
    try {
        if (([datetime]::Now - $refreshed).TotalSeconds -gt 60) {
            $byName = @{}
            foreach ($r in (@(Get-ModuleRepos $cfg) + @($cfg.libPath | Where-Object { $_ }))) {
                $n = Split-Path $r -Leaf
                $custom = Join-Path $r '.idea\.name'
                if (Test-Path -LiteralPath $custom) { $n = [IO.File]::ReadAllText($custom, $Utf8).Trim() }
                $byName[$n] = $r
            }
            $refreshed = [datetime]::Now
        }
        $pids = @(Get-Process idea64 -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
        $seen = @{}
        if ($pids.Count) {
            foreach ($t in [AnnotaWin]::Titles([int[]]$pids)) {
                $name = (($t -split " $dash ", 2)[0] -replace '\s+\[[^\]]*\]$', '').Trim()
                if ($byName.ContainsKey($name)) { $seen[$byName[$name]] = $true }
            }
        }
        $changed = $false
        foreach ($p in @($seen.Keys)) {
            if (-not $open.ContainsKey($p)) { $changed = $true; Write-Log "watcher: opened $p" }
            $open[$p] = 0
        }
        foreach ($p in @($open.Keys)) {
            if ($seen.ContainsKey($p)) { continue }
            $open[$p]++
            if ($open[$p] -lt $cfg.missesBeforeClose) { continue }
            $open.Remove($p); $changed = $true
            Write-Log "watcher: closed $p"
            if (Test-Path -LiteralPath $p) {
                # Starts the run without a window.
                $psi = New-Object Diagnostics.ProcessStartInfo 'powershell.exe', "-NoProfile -ExecutionPolicy Bypass -File `"$Base\Invoke-Annota.ps1`" -RepoPath `"$p`" -Trigger close"
                $psi.UseShellExecute = $false
                $psi.CreateNoWindow = $true
                [void][Diagnostics.Process]::Start($psi)
            }
        }
        if ($changed) { Write-Text $openFile (ConvertTo-Json -InputObject @($open.Keys)) }
    } catch { Write-Log "watcher: ERROR $($_.Exception.Message)" }
    Start-Sleep -Seconds $cfg.pollSeconds
}
