[Setup]
AppName=Uzbek Latin Helper
AppVersion=2.0.1
DefaultDirName={autopf}\Uzbek Latin Helper
DefaultGroupName=Uzbek Latin Helper
SetupIconFile=assets\favicon.ico
UninstallDisplayIcon={app}\UzbekLatinHelper.exe
Compression=lzma2
SolidCompression=yes
OutputBaseFilename=UzbekLatinHelper_Setup_v2.0.1

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startup"; Description: "Launch Uzbek Latin Helper automatically on Windows startup"; GroupDescription: "Autostart:"

[Files]
Source: "dist\UzbekLatinHelper.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Uzbek Latin Helper"; Filename: "{app}\UzbekLatinHelper.exe"
Name: "{commondesktop}\Uzbek Latin Helper"; Filename: "{app}\UzbekLatinHelper.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "UzbekLatinHelper"; ValueData: """{app}\UzbekLatinHelper.exe"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\UzbekLatinHelper.exe"; Description: "Launch Uzbek Latin Helper ver. 2.0.1"; Flags: nowait postinstall skipifsilent
