; Makes Roxxe-Windows-Setup.exe (Inno Setup). Installs for one person, so no administrator password is needed.
;   iscc /DVersion=1.37.0 packaging\windows\Roxxe.iss
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6F0B5C1E-3B0E-4C57-9D43-7C1B6C0E9A21}
AppName=Roxxe
AppVersion={#Version}
AppPublisher=Roxxe
AppPublisherURL=https://roxxe.online
DefaultDirName={localappdata}\Programs\Roxxe
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 11, or Windows 10 22H2: what Ollama (Roxxe's AI) needs
MinVersion=10.0.19045
OutputDir=..\..\dist
OutputBaseFilename=Roxxe-Windows-Setup
SetupIconFile=..\Roxxe.ico
UninstallDisplayIcon={app}\Roxxe.exe
UninstallDisplayName=Roxxe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Files]
Source: "..\..\dist\Roxxe\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; an update starts clean, so no file of an older version is left behind (your chats and memory live elsewhere)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{userprograms}\Roxxe"; Filename: "{app}\Roxxe.exe"
Name: "{userdesktop}\Roxxe"; Filename: "{app}\Roxxe.exe"; Tasks: desktop

[Tasks]
Name: "desktop"; Description: "Put Roxxe on the desktop"

[UninstallRun]
; close Roxxe first, or Windows can't delete the files it's using (not /T: Roxxe itself may have started this uninstaller)
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Roxxe.exe"; Flags: runhidden; RunOnceId: "CloseRoxxe"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\Roxxe-setup"

[Code]
// "Remove Roxxe from this computer" in setup: what it saved goes too (companion/removal.py leaves the mark)
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and FileExists(ExpandConstant('{userappdata}\Roxxe\remove-my-data')) then
    DelTree(ExpandConstant('{userappdata}\Roxxe'), True, True, True);
end;

[Run]
Filename: "{app}\Roxxe.exe"; Description: "Open Roxxe"; Flags: nowait postinstall skipifsilent
