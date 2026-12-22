@echo off
chcp 65001 >nul
title Installation d'Autofill
if not exist "%~dp0fichiers\installation\installer.ps1" (
  echo.
  echo   Extrais d'abord le fichier zip : clic droit, puis Extraire tout.
  echo   Ensuite, double-clique sur INSTALLER.bat dans le dossier extrait.
  echo   Extract the zip file first: right-click, then Extract All.
  echo.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0fichiers\installation\installer.ps1" %*
echo.
pause
