; Windows installer for Very Rare Grabber (built by GitHub Actions with Inno Setup).
; Installs for the current user only (no admin prompt), so the in-app Update button can
; replace the app's files later.
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6E0B7C1A-3F5D-4B8E-9C2A-7D1F0E4A5B66}
AppName=Very Rare Grabber
AppVersion={#AppVersion}
AppPublisher=Very Rare Grabber
DefaultDirName={localappdata}\Programs\VeryRareGrabber
DefaultGroupName=Very Rare Grabber
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=VeryRareGrabber-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\VeryRareGrabber.exe
SetupIconFile=..\media_downloader\icon.ico
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\VeryRareGrabber\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Very Rare Grabber"; Filename: "{app}\VeryRareGrabber.exe"
Name: "{userdesktop}\Very Rare Grabber"; Filename: "{app}\VeryRareGrabber.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VeryRareGrabber.exe"; Description: "Start Very Rare Grabber"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
