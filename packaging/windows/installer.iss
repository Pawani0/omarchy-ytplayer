; Inno Setup script: per-user install (no admin needed), Start-menu shortcut, uninstaller.
; Built by .github/workflows/windows.yml:  iscc /DAppVersion=... installer.iss
#ifndef AppVersion
  #define AppVersion "dev"
#endif
[Setup]
AppName=YT Player
AppVersion={#AppVersion}
AppPublisher=Pawani0
DefaultDirName={autopf}\YT Player
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=YT-Player-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\YT-Player.exe
CloseApplications=yes

[Files]
Source: "..\..\dist\YT-Player\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\YT Player"; Filename: "{app}\YT-Player.exe"

[Run]
Filename: "{app}\YT-Player.exe"; Description: "Open YT Player"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\YT-Player.exe"; Parameters: "--quit"; Flags: runhidden skipifdoesntexist
