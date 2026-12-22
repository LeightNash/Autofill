@echo off
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0installation\installer.ps1" %*
if errorlevel 1 goto fin
rem Lance par Autofill, qui vient de se rouvrir : rien a lire ici.
if "%~1"=="-Relancer" exit /b
:fin
echo.
pause
