<#
.SYNOPSIS
  Turns PyInstaller's dist\NebulaDesk into release\: the installer, the
  portable ZIP and SHA256SUMS.txt. The files themselves are left in payload\.
#>
param([Parameter(Mandatory)][string]$Version)
$ErrorActionPreference = 'Stop'
if (!(Test-Path 'dist/NebulaDesk/NebulaDesk.exe')) { throw 'PyInstaller output missing' }
if (Test-Path payload) { Remove-Item payload -Recurse -Force }
if (Test-Path release) { Remove-Item release -Recurse -Force }
Move-Item dist/NebulaDesk payload
$iscc = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (!(Test-Path $iscc)) {
  choco install innosetup --yes --no-progress
  if ($LASTEXITCODE -ne 0) { throw 'Inno Setup installation failed' }
}
New-Item -ItemType Directory -Path release -Force | Out-Null
& $iscc "/DAppVersion=$Version" 'installer/nebula.iss'
if ($LASTEXITCODE -ne 0 -or !(Test-Path 'release/NebulaDesk-Setup-x64.exe')) { throw 'Installer compilation failed' }
Compress-Archive -Path payload/* -DestinationPath release/NebulaDesk-Portable-x64.zip -CompressionLevel Optimal -Force
Get-ChildItem release -File | ForEach-Object {
  $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
  "$hash  $($_.Name)" | Out-File -FilePath release/SHA256SUMS.txt -Append -Encoding ascii
}
