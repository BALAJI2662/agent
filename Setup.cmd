@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py.exe >nul 2>&1
if errorlevel 1 goto use_python
py -3.11 -c "import sys" >nul 2>&1
if errorlevel 1 goto use_python
py -3.11 -m venv .venv
if errorlevel 1 goto failed
goto install

:use_python
where python.exe >nul 2>&1
if errorlevel 1 goto no_python
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else 1)"
if errorlevel 1 goto no_python
python -m venv .venv
if errorlevel 1 goto failed

:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Read TRANSFER.md, then use Continue.cmd for a direct Pix run.
pause
exit /b 0

:no_python
echo Python 3.11 is required. Install it and run Setup.cmd again.
goto failed

:failed
echo Setup did not finish. See the error above.
pause
exit /b 1
