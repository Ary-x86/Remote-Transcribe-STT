; Remote Transcribe installer for Windows.
;
; Packs the PyInstaller build (build\dist\RemoteTranscribe: the app, its own
; Python and ffmpeg) into one Setup .exe. Nothing is downloaded during
; install. API keys are not asked for here: the app asks for them in the
; browser the first time it opens, and keeps them per user in
; %LOCALAPPDATA%\RemoteTranscribe\settings.env.
;
; Build (Inno Setup 6.1+), after the PyInstaller step, from the repo root:
;   iscc /DAppVersion=0.7.0 windows\installer.iss
; Output: build\installer\RemoteTranscribe-Setup-<version>.exe

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Never change this: upgrades find the previous install through it.
AppId={{7A8B9C2D-3E4F-5A6B-7C8D-9E0F1A2B3C4D}
AppName=Remote Transcribe
AppVersion={#AppVersion}
AppVerName=Remote Transcribe {#AppVersion}
AppPublisher=Remote Transcribe
DefaultDirName={autopf}\RemoteTranscribe
DefaultGroupName=Remote Transcribe
DisableProgramGroupPage=yes
; Per-user install by default, so no admin prompt.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\build\installer
OutputBaseFilename=RemoteTranscribe-Setup-{#AppVersion}
SetupIconFile=..\packaging\icon.ico
UninstallDisplayIcon={app}\RemoteTranscribe.exe
UninstallDisplayName=Remote Transcribe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UsePreviousAppDir=yes
UsePreviousTasks=yes
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Remote Transcribe
VersionInfoProductVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[InstallDelete]
; Files of the previous version, so nothing stale is left behind on upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\dist\RemoteTranscribe\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Remote Transcribe"; Filename: "{app}\RemoteTranscribe.exe"; \
    Comment: "Start Remote Transcribe and open it in the browser"
Name: "{group}\Uninstall Remote Transcribe"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Remote Transcribe"; Filename: "{app}\RemoteTranscribe.exe"; \
    Comment: "Start Remote Transcribe and open it in the browser"; Tasks: desktopicon

[Run]
Filename: "{app}\RemoteTranscribe.exe"; Description: "Start Remote Transcribe now"; \
    Flags: nowait postinstall skipifsilent

[UninstallRun]
; A running copy would keep its files locked.
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM RemoteTranscribe.exe"; \
    Flags: runhidden; RunOnceId: "StopRemoteTranscribe"

; Settings and history in %LOCALAPPDATA%\RemoteTranscribe are left in place
; on uninstall, so reinstalling picks them up again.
