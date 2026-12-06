@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir --name NebulaDesk --icon assets\nebula.ico --collect-all rapidocr_onnxruntime --collect-all onnxruntime --collect-all uiautomation --hidden-import keyring.backends.Windows main.py
if errorlevel 1 exit /b 1
echo Built dist\NebulaDesk\NebulaDesk.exe. Keep the folder together.
