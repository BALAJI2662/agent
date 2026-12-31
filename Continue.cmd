@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup.cmd first.
  pause
  exit /b 1
)
if exist "%~dp0tools\scrcpy-win64-v5.1\adb.exe" set "PATH=%~dp0tools\scrcpy-win64-v5.1;%PATH%"
".venv\Scripts\python.exe" -X utf8 continue_pix.py --apply %*
set "DAILYMATTR_EXIT=%ERRORLEVEL%"
pause
exit /b %DAILYMATTR_EXIT%
