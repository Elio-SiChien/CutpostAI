@echo off
rem CutPost launcher: uses .venv made by the installer, else the python on PATH
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0scripts\run.py" %*
) else (
  python "%~dp0scripts\run.py" %*
)
