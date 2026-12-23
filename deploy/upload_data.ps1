# ONE-TIME switch-over: move this laptop's history (database, recorded order flow, ATC model data) to the server,
# then put the laptop in VIEWER MODE (no live jobs here, so no duplicate paper trades or recordings).
# Run outside market hours (before 09:00 or after 15:45 on weekdays, or any time on weekends).
# Usage: .\deploy\upload_data.ps1            (add -Force to skip the time check)
param([switch]$Force)
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$now = Get-Date
$hm = [int]$now.ToString("HHmm")
if (-not $Force -and $now.DayOfWeek -ne "Saturday" -and $now.DayOfWeek -ne "Sunday" -and $hm -ge 900 -and $hm -le 1545) {
    throw "Market hours - run this before 09:00 or after 15:45 (or use -Force)."
}

# 1. Viewer mode: the watchdog restarts the local ML server with all live jobs disabled
New-Item -ItemType File -Force (Join-Path $Root "LAPTOP_VIEWER_MODE") | Out-Null
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*-m ml_pipeline.api_server*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false }
Start-Sleep -Seconds 5

# 2. Pack and send (database + recorded data + ATC model data that is not in git)
$tgz = Join-Path $env:TEMP "nifty_data.tgz"
$items = @("db/custom.db", "data", "ml_pipeline/models/option_edge_slots.pkl", "ml_pipeline/models/option_edge_slots_pessimistic.pkl") |
    Where-Object { Test-Path (Join-Path $Root $_) }
Push-Location $Root
& $TAR -czf $tgz @items
Pop-Location
Write-Output ("Uploading {0:N0} MB ..." -f ((Get-Item $tgz).Length / 1MB))
& $SCP $tgz "nifty-oracle:nifty_data.tgz"
& $SSH nifty-oracle "sudo systemctl stop nifty-ml && tar -xzf nifty_data.tgz -C nifty && rm nifty_data.tgz && sudo systemctl start nifty-ml && echo 'Server restarted with the uploaded data'"
Remove-Item $tgz
Write-Output "Done. The server now runs all live jobs; this laptop is in viewer mode (delete LAPTOP_VIEWER_MODE to undo)."
