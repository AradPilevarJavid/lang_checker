; Copyright 2026 Arad Pilevar
; SPDX-License-Identifier: Apache-2.0

#define AppName "Lang Checker"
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
AppPublisherURL=https://github.com/AradPilevarJavid/lang_checker
AppSupportURL=https://github.com/AradPilevarJavid/lang_checker
UninstallDisplayName={#AppName}
Uninstallable=yes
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
LicenseFile=..\LICENSE

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startup"; Description: "Start Lang Checker when I sign in to Windows"; GroupDescription: "Startup options:"; Flags: unchecked

[Files]
Source: "..\dist\LangChecker.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\PRIVACY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs
Source: "..\sbom\runtime.cdx.json"; DestDir: "{app}\sbom"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LangChecker"; ValueData: """{app}\{#AppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
