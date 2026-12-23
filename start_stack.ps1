# Starts the NIFTY trading stack in the background (safe to run repeatedly):
#   1. ML server watchdog  -> keeps the FastAPI ML server alive on port 3001
#   2. Next.js dashboard   -> http://localhost:3000
# Logs: watchdog.log, ml_server.log, next_dev.log (in this folder)
# Also launched automatically: main laptop = Startup folder (NIFTY-Trading-Stack.cmd);
# home server PC = scheduled task NIFTY-Trading-Stack at power-on (deploy\setup_home_server.ps1).

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
# Several triggers (Startup folder, scheduled task at logon / wake / 09:00) may fire together: one run at a time,
# so two watchdogs are never started side by side. The mutex is released when this script's process exits.
$mutex = New-Object System.Threading.Mutex($false, "Local\NIFTY-Trading-Stack-Start")
if (-not $mutex.WaitOne(0)) { Write-Output "Another start_stack run is in progress - nothing to do"; exit 0 }
# Task Scheduler starts tasks at BelowNormal priority and every child inherits it. Under load (Windows/Store updates,
# Defender) the recorder and ML server were then starved: 14-34 s recording gaps and 10 s API replies (1 Dec 2026).
# Run at Normal so the watchdog, the ML server it restarts and the dashboard all inherit Normal.
try { [System.Diagnostics.Process]::GetCurrentProcess().PriorityClass = 'Normal' } catch { }
# Python 3.11: local_python.txt (written by deploy\setup_home_server.ps1) > this user's default install > "py -3.11"
$Python = $null
$lp = Join-Path $Root "local_python.txt"
if (Test-Path $lp) { $Python = (Get-Content $lp -TotalCount 1).Trim() }
if (-not $Python -or -not (Test-Path $Python)) {
    $cand = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
    if (Test-Path $cand) { $Python = $cand }
    else { try { $Python = (& py -3.11 -c "import sys; print(sys.executable)").Trim() } catch { } }
}
if (-not $Python -or -not (Test-Path $Python)) { Write-Output "Python 3.11 not found - run deploy\setup_home_server.ps1"; exit 1 }
$Node = Join-Path (Split-Path -Parent $Root) "tools\nodejs\node.exe"
$NpmCli = Join-Path (Split-Path -Parent $Root) "tools\nodejs\node_modules\npm\bin\npm-cli.js"

# npm scripts call plain "node" — put the bundled Node on PATH for child processes
$env:Path = (Split-Path -Parent $Node) + ";" + $env:Path

function Test-Port($port) {
    return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

# 1. Watchdog (it starts the ML server itself)
$wd = Get-CimInstance Win32_Process -Filter "name='python.exe'" |
      Where-Object { $_.CommandLine -like "*ml_server_watchdog.py*" }
if (-not $wd) {
    Start-Process -FilePath $Python -ArgumentList "ml_server_watchdog.py" -WorkingDirectory $Root -WindowStyle Hidden
    Write-Output "Started ML watchdog"
} else {
    Write-Output "ML watchdog already running (PID $($wd[0].ProcessId))"
}

# 2. Next.js dashboard
if (-not (Test-Port 3000)) {
    Start-Process -FilePath $Node -ArgumentList "`"$NpmCli`" run dev" -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Root "next_dev.log") -RedirectStandardError (Join-Path $Root "next_dev.err.log")
    Write-Output "Started Next.js dashboard on port 3000"
} else {
    Write-Output "Next.js already listening on port 3000"
}

$mutex.ReleaseMutex()
