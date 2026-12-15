#define AppName "Nebula Desk"
#ifndef AppVersion
  #define AppVersion "0.13.0"
#endif
[Setup]
AppId={{8A7DCA0E-678C-4D88-ACD7-AE837E30A22A}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Milkdromeda Studios
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoCopyright=Copyright (c) 2026 Milkdromeda Studios
AppPublisher=Milkdromeda Studios
AppPublisherURL=https://github.com/MilkdromedaStudios/Nebula-Desk
DefaultDirName={localappdata}\Programs\Nebula Desk
DefaultGroupName=Nebula Desk
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=NebulaDesk-Setup-x64
SetupIconFile=..\assets\nebula.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\NebulaDesk.exe
UninstallDisplayName={#AppName}
CloseApplications=yes
RestartApplications=no
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "startup"; Description: "Start Nebula Desk when I sign in"; GroupDescription: "Startup:"; Flags: unchecked
[Files]
Source: "..\payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Nebula Desk"; Filename: "{app}\NebulaDesk.exe"; AppUserModelID: "MilkdromedaStudios.NebulaDesk"
Name: "{autodesktop}\Nebula Desk"; Filename: "{app}\NebulaDesk.exe"; Tasks: desktopicon; AppUserModelID: "MilkdromedaStudios.NebulaDesk"
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "NebulaDesk"; ValueData: """{app}\NebulaDesk.exe"""; Tasks: startup; Flags: uninsdeletevalue
[Run]
Filename: "{app}\NebulaDesk.exe"; Description: "Launch Nebula Desk"; Flags: nowait postinstall skipifsilent
; Silent installs come from the in-app updater: relaunch Nebula afterwards.
Filename: "{app}\NebulaDesk.exe"; Flags: nowait; Check: WizardSilent
[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM NebulaDesk.exe /F"; Flags: runhidden; RunOnceId: "StopNebula"
