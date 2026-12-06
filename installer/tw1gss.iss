; Tw1gss DPI/Setup — Inno Setup 6 script.
; Produces Tw1gss-Setup-<version>.exe, the small Windows installer that also
; updates an existing installation in place.
;
; The release workflow calls this file with:
;   ISCC.exe /DVersion=0.0.6 /DAppFile=..\dist\Tw1gssDPI.exe installer\tw1gss.iss
;
; Everything the app stores (settings, Twigs data, server catalog) lives in
; %APPDATA%\Tw1gssDPI, so an update never touches user data.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef AppFile
  #define AppFile "..\dist\Tw1gssDPI.exe"
#endif
; OutputDir may be overridden from the command line (/DOutDir=<absolute path>)
; so the installer always lands where the workflow expects it.
#ifdef OutDir
  #define OutputDirValue OutDir
#else
  #define OutputDirValue "..\dist"
#endif
#define AppName "Tw1gss"
#define AppPublisher "Poncho435 (AresCraftX) and Tw1gs (LumenDread)"
#define AppUrl "https://github.com/olgasakun72-bot/Tw1gssVPN"

[Setup]
AppId={{9C1A4F3E-6F1B-4C0E-9D15-7C2A0B5E21A0}
AppName={#AppName}
AppVersion={#Version}
AppVerName={#AppName} {#Version}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
DefaultDirName={localappdata}\Programs\Tw1gss
DefaultGroupName=Tw1gss
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=2
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
WizardStyle=modern
UninstallDisplayIcon={app}\Tw1gssDPI.exe
OutputDir={#OutputDirValue}
OutputBaseFilename=Tw1gss-Setup-{#Version}
; Unsigned build: smart-screen warnings are expected and documented.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#AppFile}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\VERSION"; DestDir: "{app}"; DestName: "VERSION"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\assets\logo.png"; DestDir: "{app}\assets"; Flags: ignoreversion
Source: "..\ui\*"; DestDir: "{app}\ui"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\Установить-компоненты.bat"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Tw1gss"; Filename: "{app}\Tw1gssDPI.exe"
Name: "{group}\Tw1gss — руководство"; Filename: "{app}\README.md"
Name: "{group}\Удалить Tw1gss"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Tw1gss"; Filename: "{app}\Tw1gssDPI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Tw1gssDPI.exe"; Description: "{cm:LaunchProgram,Tw1gss}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Only the installed program files are removed; user data in %APPDATA% stays
; unless the user deletes it explicitly (see README).
Type: filesandordirs; Name: "{app}"
