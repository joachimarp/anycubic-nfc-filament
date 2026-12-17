; Inno Setup script: builds AnycubicNFC-Setup.exe
; Installs for the current user only (no admin rights needed), creates desktop + start menu icons.

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

#define MyAppName "Anycubic NFC"
#define MyAppExe "AnycubicNFCApp.exe"

[Setup]
AppId={{9FBF7370-9210-4F0D-9A03-FF67F8363FF6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Anycubic NFC App (Molodos, community build)
AppPublisherURL=https://github.com/Molodos/anycubic-nfc-filament
DefaultDirName={autopf}\Anycubic NFC
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=AnycubicNFC-Setup
SetupIconFile=..\anycubic_nfc_app\static\images\favicon\favicon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\{#MyAppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{#MyAppName} (im Browser)"; Filename: "{app}\{#MyAppExe}"; Parameters: "--browser"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
