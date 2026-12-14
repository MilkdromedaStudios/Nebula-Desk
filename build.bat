@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
rem PyInstaller's stock bootloader is often flagged by antivirus, so compile our own.
rem That needs Visual Studio's C++ build tools; without them the stock one is used.
set PYINSTALLER_COMPILE_BOOTLOADER=1
".venv\Scripts\python.exe" -m pip install --no-binary pyinstaller --no-cache-dir --force-reinstall pyinstaller
if errorlevel 1 (
  set PYINSTALLER_COMPILE_BOOTLOADER=
  echo.
  echo Couldn't compile PyInstaller's bootloader. Install Visual Studio's "Desktop development with C++" to fix that.
  echo Using the stock bootloader for now, so antivirus may flag this build.
  echo.
  ".venv\Scripts\python.exe" -m pip install --force-reinstall pyinstaller
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" tools\version_info.py build\version_info.txt
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir --noupx --name NebulaDesk --icon assets\nebula.ico --version-file build\version_info.txt --collect-all rapidocr_onnxruntime --collect-all onnxruntime --collect-all uiautomation --hidden-import keyring.backends.Windows main.py
if errorlevel 1 exit /b 1
echo Built dist\NebulaDesk\NebulaDesk.exe. Keep the folder together.
