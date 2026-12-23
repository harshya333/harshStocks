# Copy the server's latest database + recorded data to this laptop (for research/backup). Overwrites the local copies.
# Only allowed in viewer mode, so the laptop never overwrites data it is still recording itself.
# Usage: .\deploy\pull_data.ps1
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not (Test-Path (Join-Path $Root "LAPTOP_VIEWER_MODE"))) { throw "Laptop is not in viewer mode (run upload_data.ps1 first)." }
& $SSH nifty-oracle "cd nifty && sqlite3 db/custom.db '.backup /tmp/custom.db' && tar -czf /tmp/nifty_pull.tgz -C /tmp custom.db -C ~/nifty data && rm /tmp/custom.db"
$tgz = Join-Path $env:TEMP "nifty_pull.tgz"
& $SCP "nifty-oracle:/tmp/nifty_pull.tgz" $tgz
& $SSH nifty-oracle "rm -f /tmp/nifty_pull.tgz"
Push-Location $Root
& $TAR -xzf $tgz data
& $TAR -xzf $tgz -C db custom.db
Pop-Location
Remove-Item $tgz
Write-Output "Local database and data updated from the server."
