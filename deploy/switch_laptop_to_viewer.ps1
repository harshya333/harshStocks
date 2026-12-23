# Run on the MAIN laptop once the home server PC is running the app - AFTER market close (after 15:35), never during
# market hours, because restarting stops this laptop's recording for about a minute.
# Viewer mode: the laptop keeps its dashboard and code, but its ML server runs WITHOUT live jobs (no Angel stream, no
# recording, no paper trades), so the two machines never duplicate anything. Undo: delete LAPTOP_VIEWER_MODE and restart.
# Usage: powershell -ExecutionPolicy Bypass -File .\deploy\switch_laptop_to_viewer.ps1
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
New-Item -ItemType File -Force (Join-Path $Root "LAPTOP_VIEWER_MODE") | Out-Null
# Stop the watchdog FIRST (an old watchdog process may predate the viewer-mode code and would restart the server with
# live jobs), then the ML server, then start a fresh watchdog via start_stack.ps1 - it reads LAPTOP_VIEWER_MODE.
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*ml_server_watchdog.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false }
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*-m ml_pipeline.api_server*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false }
Start-Sleep -Seconds 3
& (Join-Path $Root "start_stack.ps1")
Write-Output "Viewer mode ON. The home server PC now runs recording, scalping and ATC paper trading."
