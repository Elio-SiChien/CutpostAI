@echo off
rem Double-click to install CutPost (Windows). Runs scripts\install_windows.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install_windows.ps1" %*
pause
