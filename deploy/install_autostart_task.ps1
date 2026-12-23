# Laptop auto-start of the recorder (22 Dec 2026). Run again at any time: it replaces the same scheduled task.
#   - at log-on
#   - each time the laptop wakes / the lid is opened (Kernel-Power 507 = leaves Modern Standby; Power-Troubleshooter 1)
#   - every 5 minutes from 08:55 to 15:40: starts whatever is missing, does nothing when all is running
# It runs start_stack.ps1 without a window. No admin rights needed. Undo: import the XML saved in logs\ (see below).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Name = "NIFTY-Trading-Stack-AutoStart"
$User = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$Sid  = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$old = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
if ($old) {
    New-Item -ItemType Directory -Force (Join-Path $Root "logs") | Out-Null
    $bak = Join-Path $Root ("logs\autostart_task_before_{0:yyyyMMdd-HHmmss}.xml" -f (Get-Date))
    Export-ScheduledTask -TaskName $Name | Out-File $bak -Encoding unicode
    Write-Output "Old task saved: $bak"
}
function Event-Trigger($provider, $id) {
    $q = "<QueryList><Query Id=`"0`" Path=`"System`"><Select Path=`"System`">*[System[Provider[@Name='$provider'] and EventID=$id]]</Select></Query></QueryList>"
    return "<EventTrigger><Delay>PT5S</Delay><Subscription>$([Security.SecurityElement]::Escape($q))</Subscription></EventTrigger>"
}
$script = Join-Path $Root "start_stack.ps1"
$xmlArgs = [Security.SecurityElement]::Escape("--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`"")
$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Starts the NIFTY app and its recorder when the laptop opens; checks every 5 minutes 08:55-15:40.</Description></RegistrationInfo>
  <Triggers>
    <LogonTrigger><Delay>PT5S</Delay><UserId>$User</UserId></LogonTrigger>
    <CalendarTrigger>
      <Repetition><Interval>PT5M</Interval><Duration>PT6H45M</Duration></Repetition>
      <StartBoundary>2026-12-21T08:55:00</StartBoundary>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
    $(Event-Trigger 'Microsoft-Windows-Kernel-Power' 507)
    $(Event-Trigger 'Microsoft-Windows-Power-Troubleshooter' 1)
  </Triggers>
  <Principals><Principal id="Author"><UserId>$Sid</UserId><LogonType>InteractiveToken</LogonType></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <ExecutionTimeLimit>PT10M</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>conhost.exe</Command><Arguments>$xmlArgs</Arguments><WorkingDirectory>$([Security.SecurityElement]::Escape($Root))</WorkingDirectory></Exec></Actions>
</Task>
"@
Register-ScheduledTask -TaskName $Name -Xml $xml -Force | Out-Null
$i = Get-ScheduledTaskInfo -TaskName $Name
Write-Output "Task ready. Next run: $($i.NextRunTime)"
