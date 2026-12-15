<#
.SYNOPSIS
  Checks Nebula Desk's files with Microsoft Defender the way a Windows 10/11 PC
  would, and fails if anything is flagged.
.DESCRIPTION
  GitHub's Windows runners exclude their drives from Defender and turn most of
  its protection off. This script removes the exclusions and turns cloud
  protection on (samples are never sent), updates the signatures, and makes
  sure Defender really catches the EICAR test file. Then it scans every path
  given. With -Installer it also does a silent install into a temporary
  folder, scans everything that was installed, and checks Nebula starts.
  Real-time protection stays off: on these runners it quarantines GitHub's own
  job process (provjobd.exe) and the runner drops the job. An on-demand scan
  uses the same engine, signatures and cloud lookups. The runner's exclusions
  are put back at the end.
#>
param(
  [string[]]$Path = @(),
  [string]$Installer = ''
)
$ErrorActionPreference = 'Stop'
$started = Get-Date
$mp = Join-Path $env:ProgramFiles 'Windows Defender\MpCmdRun.exe'
if (!(Test-Path $mp)) { throw 'Microsoft Defender is not installed on this machine.' }
$temp = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$flagged = [Collections.Generic.List[string]]::new()

function Set-Pref([hashtable]$Pref) {
  try { Set-MpPreference @Pref } catch { Write-Warning "Set-MpPreference $($Pref.Keys -join ', '): $_" }
}

Write-Host '== Restoring home-PC Defender settings'
$policy = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows Defender'
if (Test-Path $policy) {
  Get-ChildItem $policy -Recurse -ErrorAction SilentlyContinue | Out-Host
  Remove-Item $policy -Recurse -Force -ErrorAction SilentlyContinue
}
$pref = Get-MpPreference
$excluded = @{}
foreach ($name in 'ExclusionPath', 'ExclusionProcess', 'ExclusionExtension') {
  $items = [string[]]@(@($pref.$name) | Where-Object { $_ })
  if ($items.Count) {
    Write-Host "Removing $name exclusions: $($items -join ', ')"
    $remove = @{}; $remove[$name] = $items
    try { Remove-MpPreference @remove; $excluded[$name] = $items } catch { Write-Warning "Remove-MpPreference ${name}: $_" }
  }
}
try {
Set-Pref @{ DisableRealtimeMonitoring = $true }
Set-Pref @{ DisableArchiveScanning = $false }
Set-Pref @{ DisableBlockAtFirstSeen = $false; MAPSReporting = 'Advanced'; SubmitSamplesConsent = 'NeverSend' }
Set-Pref @{ PUAProtection = 'Enabled' }
# The runner image caps scans at a few percent of the CPU; let them use it all.
Set-Pref @{ ScanAvgCPULoadFactor = 100; DisableCpuThrottleOnIdleScans = $true }

Write-Host '== Updating signatures'
& $mp -SignatureUpdate | Out-Host
Write-Host '== Cloud protection'
& $mp -ValidateMapsConnection | Out-Host
Get-MpComputerStatus | Select-Object AMServiceEnabled, AntivirusEnabled, AMEngineVersion, AMProductVersion, AntivirusSignatureVersion, AntivirusSignatureLastUpdated | Format-List | Out-Host

Write-Host '== Making sure Defender detects the EICAR test file'
$probe = Join-Path $temp 'defender-probe.com'
$eicar = 'WDVPIVAlQEFQWzRcUFpYNTQoUF4pN0NDKTd9JEVJQ0FSLVNUQU5EQVJELUFOVElWSVJVUy1URVNULUZJTEUhJEgrSCo='
[IO.File]::WriteAllBytes($probe, [Convert]::FromBase64String($eicar))
& $mp -Scan -ScanType 3 -File $probe -DisableRemediation | Out-Host
$probeExit = $LASTEXITCODE
Remove-Item $probe -Force -ErrorAction SilentlyContinue
if ($probeExit -ne 2) { throw "Defender didn't flag the EICAR test file (exit $probeExit), so its verdicts here can't be trusted." }

foreach ($item in $Path) {
  $full = (Resolve-Path $item).Path
  Write-Host "== Scanning $full"
  & $mp -Scan -ScanType 3 -File $full -DisableRemediation | Out-Host
  if ($LASTEXITCODE -eq 2) { $flagged.Add($full) }
  elseif ($LASTEXITCODE -ne 0) { throw "Scanning $full failed (exit $LASTEXITCODE)." }
}

if ($Installer) {
  Write-Host '== Installing, then scanning what was installed'
  $setup = (Resolve-Path $Installer).Path
  $dir = Join-Path $temp 'nebula-install-test'
  $log = Join-Path $temp 'nebula-install.log'
  try {
    # Not Start-Process -Wait: that also waits for Nebula, which the installer launches and which keeps running.
    $proc = Start-Process -FilePath $setup -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', "/DIR=`"$dir`"", "/LOG=`"$log`""
    if (!$proc.WaitForExit(600000)) { $proc | Stop-Process -Force; throw 'the installer did not finish within 10 minutes' }
    if (Test-Path $log) { Get-Content $log -Tail 12 | Out-Host }
    if ($proc.ExitCode -ne 0 -or !(Test-Path (Join-Path $dir 'NebulaDesk.exe'))) {
      $flagged.Add("$setup (install exit code $($proc.ExitCode))")
    } else {
      Start-Sleep -Seconds 20
      $app = Get-Process NebulaDesk -ErrorAction SilentlyContinue
      Write-Host "Installed. Nebula Desk running 20 s later: $([bool]$app)"
      $app | Stop-Process -Force -ErrorAction SilentlyContinue
      Start-Sleep -Seconds 2
      & $mp -Scan -ScanType 3 -File $dir -DisableRemediation | Out-Host
      if ($LASTEXITCODE -eq 2) { $flagged.Add($dir) }
      elseif ($LASTEXITCODE -ne 0) { throw "Scanning $dir failed (exit $LASTEXITCODE)." }
    }
  } catch {
    $flagged.Add("$setup ($($_.Exception.Message))")
  }
}

Write-Host '== Defender detections during this check'
$events = Get-WinEvent -LogName 'Microsoft-Windows-Windows Defender/Operational' -ErrorAction SilentlyContinue |
  Where-Object { $_.TimeCreated -ge $started -and $_.Id -in 1006, 1007, 1008, 1015, 1116, 1117, 1118, 1119 }
$ours = @($Path | ForEach-Object { (Resolve-Path $_).Path })
if ($Installer) { $ours += (Resolve-Path $Installer).Path; $ours += $dir }
foreach ($e in $events) {
  $where = if ($e.Message -match '(?m)^\s*Path:\s*(.+)$') { $Matches[1].Trim() } else { '' }
  $mine = $where -match 'NebulaDesk|nebula-install-test|\\is-[A-Z0-9]+\.tmp\\' -or @($ours | Where-Object { $where -like "*$_*" }).Count
  if ($e.Id -eq 1116 -and $where -and !$mine) { Write-Host "--- $($e.TimeCreated): ignoring a detection outside Nebula's files: $where"; continue }
  Write-Host "--- $($e.TimeCreated) event $($e.Id)"
  $e.Message | Out-Host
  if ($e.Id -eq 1116 -and $mine) { $flagged.Add("$where (event 1116)") }
}

if ($flagged.Count) {
  throw "Microsoft Defender flagged: $($flagged -join '; ')"
}
Write-Host 'Microsoft Defender found nothing.'
} finally {
  foreach ($name in $excluded.Keys) {
    $add = @{}; $add[$name] = $excluded[$name]
    try { Add-MpPreference @add } catch { Write-Warning "Add-MpPreference ${name}: $_" }
  }
}
