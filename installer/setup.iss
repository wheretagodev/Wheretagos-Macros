; Inno Setup script: builds one shareable WheretagoMacros-Setup-<version>.exe
; Built by tools\release.ps1 (which passes the version).
;
; - Installs per user into %LOCALAPPDATA%\Programs: no admin prompt, and the app can write its
;   data\ and libs\ folders next to itself.
; - Installs Microsoft's WebView2 runtime first if this PC doesn't have it (some Windows 10 PCs).
; - Start menu + optional desktop shortcut, a normal uninstaller in Settings > Apps.
; - Running a newer Setup on a PC that already has the app UPDATES it in place: same folder and
;   shortcuts; macros, settings and downloaded pack libraries kept; the open app is closed first.
;   One "Update" click. (Setup.exe /SILENT updates with no clicks at all and reopens the app.)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Wheretago's Macros"
#define AppExe "WheretagoMacro.exe"
#define AppNameQ StringChange(AppName, "'", "''")

[Setup]
AppId={{7C1F4E7A-2B9D-4C55-9A1E-5E3B8D0F6A21}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Wheretago
VersionInfoVersion={#AppVersion}
VersionInfoCompany=Wheretago
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\Programs\Wheretago's Macros
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
UsePreviousTasks=yes
PrivilegesRequired=lowest
ChangesAssociations=yes
OutputDir=..\releases
OutputBaseFilename=WheretagoMacros-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; the open app is closed by [Code] below (AppMutex would only refuse to continue)
CloseApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; program files are replaced cleanly on update so nothing stale from the old version lingers;
; data\ (macros, settings) and libs\ (downloaded pack libraries) are left alone
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\WheretagoMacro\*"; DestDir: "{app}"; Excludes: "data\*,libs\*"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "redist\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView2

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; .wmacro files get the app's icon and open (import) in the app on double-click
Root: HKCU; Subkey: "Software\Classes\.wmacro"; ValueType: string; ValueData: "WheretagoMacros.wmacro"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\WheretagoMacros.wmacro"; ValueType: string; ValueData: "Wheretago macro"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\WheretagoMacros.wmacro\DefaultIcon"; ValueType: string; ValueData: "{app}\{#AppExe},0"
Root: HKCU; Subkey: "Software\Classes\WheretagoMacros.wmacro\shell\open\command"; ValueType: string; ValueData: """{app}\{#AppExe}"" ""%1"""

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Installing Microsoft WebView2 (the engine the app draws with)..."; Check: NeedsWebView2; Flags: waituntilterminated
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent
; a silent update reopens the app if it had to close it
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ReopenAfterSilent

[UninstallDelete]
; libraries DLC packs downloaded later; your macros in data\ are kept
Type: filesandordirs; Name: "{app}\libs"

[Code]
const
  WV2 = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  UNINST = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7C1F4E7A-2B9D-4C55-9A1E-5E3B8D0F6A21}_is1';

var
  OldVersion: String;
  WasOpen: Boolean;

function HasWebView2Key(Root: Integer; Key: String): Boolean;
var v: String;
begin
  Result := RegQueryStringValue(Root, Key, 'pv', v) and (v <> '') and (v <> '0.0.0.0');
end;

function NeedsWebView2: Boolean;
begin
  Result := not (HasWebView2Key(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\' + WV2) or
                 HasWebView2Key(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\' + WV2) or
                 HasWebView2Key(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\' + WV2));
end;

function IsUpdate: Boolean;
begin
  Result := OldVersion <> '';
end;

function ReopenAfterSilent: Boolean;
begin
  Result := WasOpen and WizardSilent;
end;

function AppRunning: Boolean;
var code: Integer;
begin
  { findstr exits 0 only when the exe is in tasklist's output }
  Result := Exec(ExpandConstant('{cmd}'), '/C tasklist /FI "IMAGENAME eq {#AppExe}" /NH | findstr /I "{#AppExe}" >nul',
                 '', SW_HIDE, ewWaitUntilTerminated, code) and (code = 0);
end;

procedure CloseApp;
var code, i: Integer;
begin
  if not AppRunning then exit;
  WasOpen := True;
  { ask it to close first (it saves as it goes), then make sure }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, code);
  for i := 1 to 20 do begin
    if not AppRunning then exit;
    Sleep(150);
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, code);
  Sleep(500);
end;

function InitializeSetup: Boolean;
begin
  OldVersion := '';
  if not RegQueryStringValue(HKCU, UNINST, 'DisplayVersion', OldVersion) then
    RegQueryStringValue(HKLM, UNINST, 'DisplayVersion', OldVersion);
  Result := True;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { an update keeps the folder and shortcut choices from last time }
  Result := IsUpdate and ((PageID = wpSelectDir) or (PageID = wpSelectTasks) or (PageID = wpSelectProgramGroup));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if not IsUpdate then exit;
  if CurPageID = wpReady then begin
    WizardForm.PageNameLabel.Caption := 'Update {#AppNameQ}';
    WizardForm.PageDescriptionLabel.Caption := 'Version ' + OldVersion + ' is installed. This updates it to {#AppVersion}.';
    WizardForm.ReadyMemo.Visible := False;
    WizardForm.ReadyLabel.Caption := 'Your macros, settings and downloaded packs are kept.' + #13#10#13#10 +
      'If the app is open, it will be closed for a moment.' + #13#10#13#10 + 'Click Update to continue.';
    WizardForm.NextButton.Caption := 'Update';
  end;
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption := '{#AppNameQ} was updated to {#AppVersion}. Your macros are where you left them.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseApp;
  Result := '';
end;

function InitializeUninstall: Boolean;
begin
  CloseApp;
  Result := True;
end;
