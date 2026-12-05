@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0
:fail
echo Setup failed. Install Python 3.12 x64 and check the errors.
pause
exit /b 1
