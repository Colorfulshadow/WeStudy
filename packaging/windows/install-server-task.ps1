#Requires -RunAsAdministrator
<#
Run WeStudy as an always-on server on this Windows PC (see DESIGN.md 4.8):

  * a scheduled task starts "westudy-cli serve" at boot - nobody has to log in - and
    starts it again within 3 minutes if it ever stops;
  * optionally, a firewall rule lets a reverse proxy reach it, but only through one
    network interface (for example a WireGuard tunnel).

Run it once from an elevated PowerShell ("Run as administrator"), signed in as the
Windows user who installed WeStudy:

  powershell -ExecutionPolicy Bypass -File install-server-task.ps1 -Interface "<interface name>"

("Get-NetAdapter" lists the interface names; for a WireGuard tunnel it is the tunnel's name.)

Undo everything:   ... -File install-server-task.ps1 -Remove
Pause the server:  Disable-ScheduledTask "WeStudy Server"; Stop-ScheduledTask "WeStudy Server"

Messages are in English on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts
that have no byte-order mark.
#>
param(
    # Accept connections only when they arrive on this network interface. Empty: no firewall rule.
    [string]$Interface = "",
    [int]$Port = 9378,
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\WeStudy"),
    # The account the server runs as (its data folder setting and local models are per user).
    [string]$User = [Security.Principal.WindowsIdentity]::GetCurrent().Name,
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$taskName = "WeStudy Server"
$ruleName = "WeStudy reverse proxy"

if ($Remove) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Write-Host "Removed the '$taskName' task and the '$ruleName' firewall rule (if they existed)."
    exit 0
}

$cli = Join-Path $InstallDir "westudy-cli.exe"
if (-not (Test-Path $cli)) { throw "WeStudy is not installed in $InstallDir (westudy-cli.exe not found)." }

# 1. Firewall: the reverse proxy may connect, and only through the given interface.
if ($Interface) {
    if (-not (Get-NetAdapter -Name $Interface -ErrorAction SilentlyContinue)) {
        throw "There is no network interface named '$Interface'. See: Get-NetAdapter"
    }
    Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP `
        -LocalPort $Port -InterfaceAlias $Interface -Profile Any | Out-Null
    Write-Host "Firewall: TCP $Port is allowed in through '$Interface' only."
}

# 2. The task: at boot and every 3 minutes; a second copy is never started while one is running.
$action = New-ScheduledTaskAction -Execute $cli -Argument "serve" -WorkingDirectory $InstallDir
$atBoot = New-ScheduledTaskTrigger -AtStartup
$keepAlive = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 3)
# S4U: runs whether or not the user is logged on, and no password is stored.
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $atBoot, $keepAlive `
    -Principal $principal -Settings $settings -Force `
    -Description "WeStudy server: starts at boot and is started again if it stops." | Out-Null
Write-Host "Task '$taskName' registered for $User."

# 3. Hand over from the tray app (it holds the same port) to the task, and check.
$tray = Get-Process -Name WeStudy -ErrorAction SilentlyContinue
if ($tray) {
    Write-Host "Stopping the WeStudy tray app; the task takes its place."
    $tray | Stop-Process -Force
    Start-Sleep -Seconds 3
}
Start-ScheduledTask -TaskName $taskName
$healthy = $false
foreach ($attempt in 1..60) {
    Start-Sleep -Seconds 1
    try {
        Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2 | Out-Null
        $healthy = $true
        break
    } catch { }
}
if ($healthy) {
    Write-Host "WeStudy is running as a background server on port $Port."
    Write-Host "The tray app is no longer needed on this PC: started again, it only opens the browser."
} else {
    Write-Warning "The task was started but WeStudy did not answer on port $Port within a minute."
    Write-Warning "Look at the logs folder inside the data folder, and at: Get-ScheduledTaskInfo '$taskName'"
}
