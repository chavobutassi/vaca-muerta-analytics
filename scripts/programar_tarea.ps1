# Programa en Windows la actualización de datos de Vaca Muerta.
# Se ejecuta una sola vez, desde un clon del repositorio en la rama main.
# Crea la tarea "Vaca Muerta - actualizar datos": todos los días a las 11:00,
# despierta la PC si está suspendida y, si estaba apagada, corre al encenderla.
# El script actualizar_local.py no hace nada si hubo datos en los últimos 4 días.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

function Fallar($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fallar 'No se encontró Git.' }
$rama = git rev-parse --abbrev-ref HEAD
if ($rama -ne 'main') { Fallar "El repositorio está en la rama '$rama'. Cambiar a main antes de programar." }

$python = @(
    (Get-Command python -All -ErrorAction SilentlyContinue | ForEach-Object Source)
    "$env:ProgramFiles\Python313\python.exe"
    "$env:ProgramFiles\Python312\python.exe"
    "$env:ProgramFiles\Python311\python.exe"
) | Where-Object { $_ -and $_ -notlike '*WindowsApps*' -and (Test-Path $_) } | Select-Object -First 1
if (-not $python) { Fallar 'No se encontró Python 3.11 o superior.' }

Write-Host "Instalando dependencias..."
& $python -m pip install --quiet pandas requests tqdm openpyxl scipy
if ($LASTEXITCODE -ne 0) { Fallar 'No se pudieron instalar las dependencias.' }

Write-Host "Comprobando que Git pueda subir cambios..."
git push --dry-run --quiet
if ($LASTEXITCODE -ne 0) { Fallar 'Git no puede subir al repositorio. Iniciar sesión en GitHub y reintentar.' }

$accion = New-ScheduledTaskAction -Execute $python -Argument 'scripts\actualizar_local.py' -WorkingDirectory $repo
$horario = New-ScheduledTaskTrigger -Daily -At '11:00'
$opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName 'Vaca Muerta - actualizar datos' -Action $accion -Trigger $horario `
    -Settings $opciones -Force | Out-Null

# Permite los temporizadores que despiertan la PC (solo enchufada).
powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP RTCWAKE 1
if ($LASTEXITCODE -eq 0) { powercfg /SETACTIVE SCHEME_CURRENT }
else { Write-Host 'AVISO: no se pudo activar el despertar automático; la tarea correrá al encender la PC.' -ForegroundColor Yellow }

Write-Host "Listo. Registro de cada corrida: $repo\output\actualizar_local.log" -ForegroundColor Green
