# Open the SERVER's dashboard securely through an SSH tunnel (nothing is exposed to the internet).
# Usage: .\deploy\open_dashboard.ps1     -> browser opens http://localhost:3100 . Close the black window to disconnect.
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
Start-Process $SSH -ArgumentList "-N -L 3100:127.0.0.1:3000 nifty-oracle"
Start-Sleep -Seconds 3
Start-Process "http://localhost:3100"
