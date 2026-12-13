; Inno Setup script for ClaudeUsageBar.
; Built by  .\packaging\build.ps1 -Installer , which passes AppVersion and SourceDir and
; writes dist\ClaudeUsageBar-<version>-setup.exe. Don't hard-code the version here.

#ifndef AppVersion
  #error AppVersion not defined: build with packaging\build.ps1 -Installer
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\ClaudeUsageBar"
#endif

#define AppName     "ClaudeUsageBar"
#define AppExeName  "ClaudeUsageBar.exe"

[Setup]
; Never change the AppId: it is how an installed copy is recognised and upgraded.
AppId={{21CB5208-6BBD-4CB8-8175-6250994DA562}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Dan Couchman
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputBaseFilename={#AppName}-{#AppVersion}-setup
SetupIconFile=..\src\claudeusagebar\resources\claudeusagebar.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/ultra
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "startupentry"; Description: "Start {#AppName} with Windows"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}";           Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
  ValueType: string; ValueName: "{#AppName}"; \
  ValueData: """{app}\{#AppExeName}"""; \
  Flags: uninsdeletevalue; Tasks: startupentry

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; \
  Flags: nowait postinstall skipifsilent
