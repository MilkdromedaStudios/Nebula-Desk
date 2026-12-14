<#
.SYNOPSIS
  Fails if PyInstaller is about to use its stock Windows bootloader instead of
  one compiled on this machine (see PYINSTALLER_COMPILE_BOOTLOADER).
#>
$ErrorActionPreference = 'Stop'
$ver = (python -c "import PyInstaller; print(PyInstaller.__version__)").Trim()
$dir = (python -c "import os, PyInstaller; print(os.path.join(os.path.dirname(PyInstaller.__file__), 'bootloader', 'Windows-64bit-intel'))").Trim()
$mine = Join-Path $dir 'runw.exe'
if (!(Test-Path $mine)) { throw "No bootloader at $mine" }
$tmp = Join-Path ([IO.Path]::GetTempPath()) "pyinstaller-stock-$ver"
python -m pip download "pyinstaller==$ver" --no-deps --only-binary ':all:' --platform win_amd64 --dest $tmp --quiet
if ($LASTEXITCODE -ne 0) { throw "Couldn't download PyInstaller $ver's stock wheel to compare." }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$wheel = Get-ChildItem $tmp -Filter '*win_amd64.whl' | Select-Object -First 1
$stock = Join-Path $tmp 'runw-stock.exe'
$zip = [IO.Compression.ZipFile]::OpenRead($wheel.FullName)
try {
  $entry = $zip.GetEntry('PyInstaller/bootloader/Windows-64bit-intel/runw.exe')
  if (!$entry) { throw "The stock wheel has no runw.exe" }
  [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $stock, $true)
} finally { $zip.Dispose() }
$a = (Get-FileHash $mine -Algorithm SHA256).Hash
$b = (Get-FileHash $stock -Algorithm SHA256).Hash
Write-Host "PyInstaller $ver runw.exe: $a"
Write-Host "Stock runw.exe:          $b"
if ($a -eq $b) { throw "PyInstaller $ver is using its stock bootloader; it wasn't compiled here." }
Write-Host 'The bootloader was compiled here.'
