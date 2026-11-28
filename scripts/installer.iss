; Built by scripts/build_windows.ps1; all payload files are tracked by Inno.
#ifndef AppVersion
  #error AppVersion is required
#endif
#ifndef PayloadDir
  #error PayloadDir must point to the validated onedir build
#endif
#ifndef OutputPath
  #error OutputPath is required
#endif
#ifndef SetupName
  #error SetupName is required
#endif
[Setup]
AppId={{10B4D660-1508-49FA-9100-3D00F622E25D}
AppName=Sync Player
AppVersion={#AppVersion}
AppPublisher=Sync Player
DefaultDirName={localappdata}\Programs\SyncPlayer
DefaultGroupName=Sync Player
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir={#OutputPath}
OutputBaseFilename={#SetupName}
VersionInfoProductName=Sync Player
VersionInfoDescription=Sync Player Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\SyncPlayer.exe
UninstallFilesDir={app}\uninstall
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
LicenseFile=..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sync Player"; Filename: "{app}\SyncPlayer.exe"
Name: "{autodesktop}\Sync Player"; Filename: "{app}\SyncPlayer.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SyncPlayer.exe"; Description: "Launch Sync Player"; Flags: nowait postinstall skipifsilent

; No wildcard UninstallDelete: remove exactly the installed files and shortcuts.
; User media, independent portable copies, preferences and logs are not payload.
