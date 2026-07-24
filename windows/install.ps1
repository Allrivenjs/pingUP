#Requires -RunAsAdministrator
param(
    [int]$DelayMs = 150,
    [int]$JitterMs = 50,
    [string]$Target = "8.8.8.8",
    [int]$IfIndex = -1,
    [int]$AutoHideSeconds = 10
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$repoRoot = Split-Path $root -Parent
$venv = Join-Path $root ".venv"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python no encontrado en PATH. Instalalo desde https://www.python.org/downloads/ y reintenta."
    exit 1
}

if ($IfIndex -lt 0) {
    $adapters = Get-NetAdapter | Where-Object { $_.Status -eq "Up" } | Sort-Object ifIndex
    if (-not $adapters) {
        Write-Error "No se encontraron interfaces de red activas."
        exit 1
    }
    Write-Host "Interfaces disponibles:"
    for ($i = 0; $i -lt $adapters.Count; $i++) {
        Write-Host ("  {0}) {1} (ifIndex={2})" -f ($i + 1), $adapters[$i].Name, $adapters[$i].ifIndex)
    }
    $choice = Read-Host "Elegi interfaz (numero)"
    $idx = [int]$choice - 1
    if ($idx -lt 0 -or $idx -ge $adapters.Count) {
        Write-Error "Opcion invalida."
        exit 1
    }
    $IfIndex = $adapters[$idx].ifIndex
}

if (-not (Test-Path $venv)) {
    python -m venv $venv
}

& "$venv\Scripts\pip.exe" install --quiet keyboard pydivert psutil

[Environment]::SetEnvironmentVariable("PINGUP_DELAY_MS", "$DelayMs", "User")
[Environment]::SetEnvironmentVariable("PINGUP_JITTER_MS", "$JitterMs", "User")
[Environment]::SetEnvironmentVariable("PINGUP_TARGET", "$Target", "User")
[Environment]::SetEnvironmentVariable("PINGUP_IFIDX", "$IfIndex", "User")
[Environment]::SetEnvironmentVariable("PINGUP_AUTOHIDE_S", "$AutoHideSeconds", "User")

$pythonw = Join-Path $venv "Scripts\pythonw.exe"
$hotkeyScript = Join-Path $root "key_ping_windows.py"
$overlayScript = Join-Path $repoRoot "common\ping_overlay.py"

$hotkeyTask = "PingUpKeyPing"
$overlayTask = "PingUpOverlay"

$trigger = New-ScheduledTaskTrigger -AtLogOn

$hotkeyAction = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$hotkeyScript`""
$hotkeyPrincipal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Highest -LogonType Interactive

Unregister-ScheduledTask -TaskName $hotkeyTask -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $hotkeyTask -Action $hotkeyAction -Trigger $trigger -Principal $hotkeyPrincipal -Force | Out-Null

$overlayAction = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$overlayScript`""
$overlayPrincipal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Limited -LogonType Interactive

Unregister-ScheduledTask -TaskName $overlayTask -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $overlayTask -Action $overlayAction -Trigger $trigger -Principal $overlayPrincipal -Force | Out-Null

Write-Host "Tarea '$hotkeyTask' creada (delay ${DelayMs}ms +/- ${JitterMs}ms, ifIndex=${IfIndex}). Requiere admin, se ejecuta al iniciar sesion."
Write-Host "Tarea '$overlayTask' creada (ping hacia ${Target}, autohide ${AutoHideSeconds}s). No requiere admin. Ctrl+Alt+O muestra/oculta."
Write-Host "Para iniciarlas ahora sin reiniciar sesion:"
Write-Host "  Start-ScheduledTask -TaskName $hotkeyTask"
Write-Host "  Start-ScheduledTask -TaskName $overlayTask"
Write-Host "Para desinstalar:"
Write-Host "  Unregister-ScheduledTask -TaskName $hotkeyTask -Confirm:`$false"
Write-Host "  Unregister-ScheduledTask -TaskName $overlayTask -Confirm:`$false"
