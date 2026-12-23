# Deploy the latest COMMITTED code to the Oracle server (it rebuilds what changed and restarts itself).
# Usage: .\deploy\push_to_oracle.ps1
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
$dirty = git status --porcelain --untracked-files=no
if ($dirty) { Write-Warning "These uncommitted changes are NOT deployed (only committed code goes to the server):"; $dirty }
git push oracle HEAD:refs/heads/main
