; Windows installer for Very Rare Grabber (built by GitHub Actions with Inno Setup).
; Installs for the current user only (no admin prompt), so the in-app Update button can
; replace the app's files later.
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{6E0B7C1A-3F5D-4B8E-9C2A-7D1F0E4A5B66}
AppName=Very Rare Grabber
AppVersion={#AppVersion}
AppPublisher=Very Rare
AppPublisherURL=https://github.com/1600miai-cmyk/very-rare-grabber
AppSupportURL=https://github.com/1600miai-cmyk/very-rare-grabber
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Very Rare
VersionInfoDescription=Very Rare Grabber Setup
VersionInfoProductName=Very Rare Grabber
VersionInfoCopyright=Very Rare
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
CloseApplications=force
; tells Windows to refresh its icons at the end, so a new app icon shows after an update
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\VeryRareGrabber\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Very Rare Grabber"; Filename: "{app}\VeryRareGrabber.exe"
Name: "{userdesktop}\Very Rare Grabber"; Filename: "{app}\VeryRareGrabber.exe"; Tasks: desktopicon; Check: FirstInstall

[Run]
; Windows keeps old icons in a cache keyed by the file path: rebuild it so the shortcuts,
; Start menu and taskbar pick up the new icon right away (also during silent updates)
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden nowait skipifdoesntexist
Filename: "{app}\VeryRareGrabber.exe"; Description: "Start Very Rare Grabber"; Flags: nowait postinstall skipifsilent runasoriginaluser
; the in-app Update runs this Setup silently with /FROMAPP=1: open the updated app at the end
Filename: "{app}\VeryRareGrabber.exe"; Flags: nowait runasoriginaluser; Check: FromApp

[UninstallRun]
; ACTIVE USERS: this computer stops counting (does nothing when offline)
Filename: "{app}\VeryRareGrabber.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; RunOnceId: "Unregister"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  AlreadyThere: Boolean;

// An update must not bring back a desktop shortcut the user deleted.
function InitializeSetup(): Boolean;
begin
  AlreadyThere := FileExists(ExpandConstant('{localappdata}\Programs\VeryRareGrabber\VeryRareGrabber.exe'));
  Result := True;
end;

function FirstInstall(): Boolean;
begin
  Result := not AlreadyThere;
end;

// Started by the app itself (Update / Uninstall buttons): the app is closing on its own,
// so give it a moment (it holds the VeryRareGrabberRunning mutex while open).
function FromApp(): Boolean;
begin
  Result := ExpandConstant('{param:FROMAPP|0}') = '1';
end;

// A copy of the app that is still open (or a leftover hidden one) would lock its files
// and Setup would stop with "file is already open": close it quietly first.
procedure CloseRunningApp();
var
  Code, I: Integer;
begin
  if FromApp() then
  begin
    I := 0;
    while CheckForMutexes('VeryRareGrabberRunning') and (I < 150) do
    begin
      Sleep(100);
      I := I + 1;
    end;
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM VeryRareGrabber.exe', '',
       SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseRunningApp();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  CloseRunningApp();
  Result := True;
end;
