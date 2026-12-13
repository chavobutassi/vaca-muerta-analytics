@echo off
rem Doble clic para programar la actualizacion diaria de datos.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0programar_tarea.ps1"
pause
