# ONE-TIME setup of the spare home PC as the always-on NIFTY server (Windows). Safe to re-run.
# Run in PowerShell **as Administrator**, inside the project folder:
#   powershell -ExecutionPolicy Bypass -File .\deploy\setup_home_server.ps1
# What it does: checks Python 3.11 + the copied packages + .env + Node, sets India time, never-sleep power settings,
# registers a scheduled task that starts the app at every power-on (even before anyone logs in), starts it now, verifies.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
function Ok($m) { Write-Host "[OK]  $m" -ForegroundColor Green }
function Bad($m) { Write-Host "[!!]  $m" -ForegroundColor Red; exit 1 }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Bad "Run PowerShell as Administrator (right-click > Run as administrator)." }

# 1. Python 3.11 (the copied ml_env packages are built for 3.11)
$py = $null
try { $py = (& py -3.11 -c "import sys; print(sys.executable)" 2>$null).Trim() } catch { }
if (-not $py) {
    foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python311\python.exe", "C:\Program Files\Python311\python.exe")) {
        if (Test-Path $c) { $py = $c; break }
    }
}
if (-not $py -or -not (Test-Path $py)) { Bad "Python 3.11 not found. Install it from python.org (3.11.x, tick 'Add python.exe to PATH') and re-run." }
Set-Content -Path (Join-Path $Root "local_python.txt") -Value $py -Encoding ascii
Ok "Python 3.11: $py"

# 2. Copied packages work
$env:PYTHONPATH = Join-Path $Root "ml_env\Lib\site-packages"
Push-Location $Root
$chk = & $py -c "import pandas, numpy, lightgbm, sklearn, fastapi, uvicorn, websocket, pyotp; print('ok')" 2>&1
Pop-Location
if ("$chk" -notmatch "ok") { Bad "Python packages in ml_env do not load: $chk" }
Ok "Python packages load"

# 3. .env (names only - values are never printed)
$envFile = Join-Path $Root ".env"
if (-not (Test-Path $envFile)) { Bad ".env missing - copy it from the main laptop's project folder." }
$names = Get-Content $envFile | ForEach-Object { ($_ -split "=", 2)[0].Trim() }
foreach ($k in @("API_KEY", "CLIENT_CODE", "PASSWORD", "TOTP_SECRET")) { if ($names -notcontains $k) { Bad ".env has no $k" } }
Ok ".env has the Angel keys"

# 4. Node (bundled next to the project)
$node = Join-Path (Split-Path -Parent $Root) "tools\nodejs\node.exe"
if (-not (Test-Path $node)) { Bad "Node not found at $node - copy the 'tools' folder that sits next to the project folder." }
if (-not (Test-Path (Join-Path $Root "node_modules"))) { Bad "node_modules missing - copy it too (or run npm install)." }
Ok "Node + dashboard packages present"

# 5. This PC is the SERVER: never in viewer mode
Remove-Item (Join-Path $Root "LAPTOP_VIEWER_MODE") -ErrorAction SilentlyContinue

# 6. India time zone
tzutil /s "India Standard Time"
Ok "Time zone: India Standard Time"

# 7. Never sleep / hibernate; closing the lid does nothing
powercfg /change standby-timeout-ac 0
powercfg /change standby-timeout-dc 0
powercfg /change hibernate-timeout-ac 0
powercfg /change hibernate-timeout-dc 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setdcvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
powercfg /hibernate off
Ok "Power: never sleeps, lid close does nothing, hibernation off"

# 8. Start at every power-on (as SYSTEM, no login needed) + a daily 08:40 safety start
$stack = Join-Path $Root "start_stack.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$stack`"" -WorkingDirectory $Root
$t1 = New-ScheduledTaskTrigger -AtStartup
$t1.Delay = "PT1M"
$t2 = New-ScheduledTaskTrigger -Daily -At "08:40"
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 0)
Register-ScheduledTask -TaskName "NIFTY-Trading-Stack" -Action $action -Trigger @($t1, $t2) -Settings $set -User "SYSTEM" -RunLevel Highest -Force | Out-Null
Ok "Scheduled task 'NIFTY-Trading-Stack' (power-on + daily 08:40)"

# 9. Start now and verify
Start-ScheduledTask -TaskName "NIFTY-Trading-Stack"
Write-Host "Starting... (about 40 seconds)"
Start-Sleep -Seconds 40
try {
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:3001/data/flow-status" -TimeoutSec 15
    Ok "Backend running (recorder errors: $($r.errors))"
} catch { Write-Host "[..]  Backend not answering yet - check watchdog.log / ml_server.log in $Root" -ForegroundColor Yellow }
Write-Host ""
Write-Host "Done. Keep this PC plugged in and on Wi-Fi. Dashboard on this PC: http://localhost:3000"
Write-Host "On the MAIN laptop, run deploy\switch_laptop_to_viewer.ps1 so the two never record or paper-trade together."
