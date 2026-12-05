#define AppName "Nebula Desk"
#define AppVersion "0.3.0"
[Setup]
AppId={{8A7DCA0E-678C-4D88-ACD7-AE837E30A22A}
AppName={#AppName}
AppVersion={#AppVersion}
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
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\NebulaDesk.exe
CloseApplications=yes
RestartApplications=no
[Files]
Source: "..\payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Nebula Desk"; Filename: "{app}\NebulaDesk.exe"
[Run]
Filename: "{app}\NebulaDesk.exe"; Description: "Launch Nebula Desk"; Flags: nowait postinstall skipifsilent
