# Last 100 lines of the backend log on the server.  Usage: .\deploy\server_logs.ps1
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
& $SSH nifty-oracle "journalctl -u nifty-ml -n 100 --no-pager"
