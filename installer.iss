#define AppName "VoiceFlow"
#define AppVersion "1.0"
#define AppExe "VoiceFlow.exe"

[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=VoiceFlow
AppPublisherURL=https://console.groq.com
DefaultDirName={localappdata}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=output
OutputBaseFilename=VoiceFlow_Setup
Compression=lzma2/ultra64
SolidCompression=yes
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=icon.ico
WizardStyle=modern
WizardSmallImageFile=icon.ico
DisableWelcomePage=no
DisableDirPage=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
russian.WelcomeLabel2=VoiceFlow -- голосовой ввод для Windows.%n%nЗажми Ctrl+Space, говори, отпусти -- текст вставится куда угодно.%n%nИспользует Groq API (бесплатно, ключ запросится при первом запуске).

[Tasks]
Name: "startup";     Description: "Запускать автоматически при входе в Windows"; Flags: checkedonce
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе";              Flags: unchecked

[Files]
Source: "dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}";           Filename: "{app}\{#AppExe}"
Name: "{group}\Удалить {#AppName}";   Filename: "{uninstallexe}"
Name: "{commondesktop}\{#AppName}";   Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
  ValueType: string; ValueName: "{#AppName}"; \
  ValueData: """{app}\{#AppExe}"""; \
  Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; \
  Description: "Запустить {#AppName} сейчас"; \
  Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden
