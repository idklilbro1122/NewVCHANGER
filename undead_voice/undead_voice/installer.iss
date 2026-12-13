[Setup]
AppName=Undead Voice Engine
AppVersion=0.1
DefaultDirName={autopf}\UndeadVoiceEngine
OutputBaseFilename=UndeadVoiceEngine-Setup
[Files]
Source: "dist\UndeadVoiceEngine\*"; DestDir: "{app}"; Flags: recursesubdirs
[Icons]
Name: "{autodesktop}\Undead Voice Engine"; Filename: "{app}\UndeadVoiceEngine.exe"
Name: "{group}\Undead Voice Engine"; Filename: "{app}\UndeadVoiceEngine.exe"
[Run]
Filename: "https://vb-audio.com/Cable/"; Description: "Open VB-CABLE download (needed for the virtual microphone)"; Flags: shellexec postinstall skipifsilent
