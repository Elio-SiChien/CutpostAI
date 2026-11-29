@echo off
rem Drag an audio file onto this .bat: cuts it into <audio folder>\<audio name>_cutpost
if "%~1"=="" (
  echo Drag a recording onto this file, or run: cutpost.bat cut ^<recording^> ^<episode folder^>
  pause
  exit /b 1
)
call "%~dp0cutpost.bat" cut "%~1" "%~dpn1_cutpost"
pause
