#Requires -RunAsAdministrator
param(
    [int]$DelayMs = 150,
    [int]$JitterMs = 50
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$venv = Join-Path $root ".venv"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python no encontrado en PATH. Instalalo desde https://www.python.org/downloads/ y reintenta."
    exit 1
}

if (-not (Test-Path $venv)) {
    python -m venv $venv
}

& "$venv\Scripts\pip.exe" install --quiet keyboard pydivert

[Environment]::SetEnvironmentVariable("PINGUP_DELAY_MS", "$DelayMs", "User")
[Environment]::SetEnvironmentVariable("PINGUP_JITTER_MS", "$JitterMs", "User")

$pythonw = Join-Path $venv "Scripts\pythonw.exe"
$script = Join-Path $root "key_ping_windows.py"
$taskName = "PingUpKeyPing"

$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$script`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Highest -LogonType Interactive

Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null

Write-Host "Tarea '$taskName' creada (delay ${DelayMs}ms +/- ${JitterMs}ms). Se ejecuta al iniciar sesion."
Write-Host "Para iniciarla ahora sin reiniciar sesion:"
Write-Host "  Start-ScheduledTask -TaskName $taskName"
Write-Host "Para desinstalar:"
Write-Host "  Unregister-ScheduledTask -TaskName $taskName -Confirm:`$false"
