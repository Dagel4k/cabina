; Instalador de Cabina para Windows (Inno Setup 6).
; Requiere haber construido antes:  dist\Cabina\  (ver packaging\cabina.spec)
; Compilar:  ISCC.exe installer\cabina.iss   ->  installer\Output\Cabina-Setup-<versión>.exe

#define AppName "Cabina"
#define AppVersion "0.1.0"
#define AppPublisher "Daniel Pereda"
#define AppURL "https://cabina.daniel-pereda.dev"

[Setup]
AppId={{B5C3A7E2-6F0D-4E1A-9C3B-2D7F8E1A4C55}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
; Sin administrador: se instala en la carpeta de programas del usuario (sin aviso de UAC).
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=Cabina-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
InfoAfterFile=despues.txt
UninstallDisplayName={#AppName}

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Cabina\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[INI]
Filename: "{group}\Cómo conectar la cámara.url"; Section: "InternetShortcut"; Key: "URL"; String: "{#AppURL}/es/#instalacion"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Cabina.exe"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Cabina.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Cabina.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{group}\Cómo conectar la cámara.url"
