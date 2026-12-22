@echo off
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0installation\sauvegarde.ps1" -Restaurer
pause
