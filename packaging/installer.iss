#define AppName "Persian Wrong-Layout Corrector"
#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#define AppPublisher "Lang Checker"
#define AppExeName "LangChecker.exe"

[Setup]
AppId={{B7E1E4D3-9B4B-4C5E-8E0B-4C5E0A4F5D31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\LangChecker
DefaultGroupName={#AppName}
OutputDir=..\dist\installer
OutputBaseFilename=LangChecker-{#AppVersion}-setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExeName}
CloseApplications=yes
RestartApplications=yes

[Tasks]
Name: "startup"; Description: "Start Lang Checker when I sign in to Windows"; GroupDescription: "Startup options:"

[Files]
Source: "..\dist\LangChecker\LangChecker.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
