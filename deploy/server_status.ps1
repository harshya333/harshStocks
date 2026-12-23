# Quick health check of the server: services, clock, recorder, latest scalping decision.
# Usage: .\deploy\server_status.ps1
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
& $SSH nifty-oracle "date; systemctl is-active nifty-ml nifty-web; curl -s -m 10 localhost:3001/data/flow-status | head -c 600; echo; curl -s -m 10 localhost:3001/scalp/signal | head -c 300; echo; df -h ~ | tail -1"
