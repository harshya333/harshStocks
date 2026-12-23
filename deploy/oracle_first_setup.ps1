# One-time: connect this laptop to your Oracle server and deploy the app to it.
# Usage (PowerShell, in the project folder):
#   .\deploy\oracle_first_setup.ps1 -ServerIP 1.2.3.4 -KeyPath "C:\Users\HarshadP\Downloads\ssh-key-2026-11-25.key"
param(
    [Parameter(Mandatory = $true)][string]$ServerIP,
    [Parameter(Mandatory = $true)][string]$KeyPath,
    [string]$User = "ubuntu"
)
$SSH = Join-Path $env:SystemRoot "System32\OpenSSH\ssh.exe"
$SCP = Join-Path $env:SystemRoot "System32\OpenSSH\scp.exe"
$TAR = Join-Path $env:SystemRoot "System32	ar.exe"
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

# 1. Private key: keep a copy in ~/.ssh readable only by you (ssh refuses keys others can read)
$sshDir = Join-Path $env:USERPROFILE ".ssh"
New-Item -ItemType Directory -Force $sshDir | Out-Null
$key = Join-Path $sshDir "oracle_nifty.key"
Copy-Item $KeyPath $key -Force
icacls $key /inheritance:r /grant:r "$($env:USERNAME):R" | Out-Null

# 2. SSH shortcut name "nifty-oracle" (used by all deploy scripts)
$cfg = Join-Path $sshDir "config"
$keyFwd = $key -replace '\', '/'
if ((Test-Path $cfg) -and (Select-String -Path $cfg -Pattern "^Host nifty-oracle" -Quiet)) {
    Write-Warning "~/.ssh/config already has 'Host nifty-oracle' - left unchanged. Edit it if the IP changed."
} else {
    $block = "`nHost nifty-oracle`n    HostName $ServerIP`n    User $User`n    IdentityFile $keyFwd`n    StrictHostKeyChecking accept-new`n    ServerAliveInterval 30`n"
    [System.IO.File]::AppendAllText($cfg, $block)          # LF line endings: read by both Windows and Git ssh
}

# 3. Prepare the server (time zone, Python, Node, push-to-deploy repo)
& $SCP "$Root\deploy\setup_server.sh" "nifty-oracle:setup_server.sh"
& $SSH nifty-oracle "sed -i 's/\r$//' setup_server.sh && bash setup_server.sh"

# 4. Git remote + first deploy (builds everything on the server; takes ~10-15 minutes the first time)
Set-Location $Root
if (-not ((git remote) -contains "oracle")) { git remote add oracle "nifty-oracle:nifty.git" }
git push oracle HEAD:refs/heads/main
Write-Output "First deploy done. Next: copy your .env (docs/ORACLE_DEPLOY.md step 5), then upload the data (step 6)."
