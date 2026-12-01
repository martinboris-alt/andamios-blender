; Instalador de Windows de Andamios (Inno Setup 6)
;   ISCC packaging\windows\andamios.iss /DAppVersion=0.8.0 /DSourceDir=dist\Andamios /O dist
; Lo llama packaging\build_windows.ps1 después de PyInstaller.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Andamios"
#endif

#define AppName "Andamios"
#define AppExe "Andamios.exe"
#define AppPublisher "MechanicalPro"

[Setup]
AppId={{BB701BEB-C889-47EE-A837-69E323CEDB4D}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Por defecto se instala sólo para el usuario (no pide administrador);
; el diálogo permite elegir "para todos los usuarios".
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=Andamios-{#AppVersion}-Setup
SetupIconFile=..\..\andamios_app\resources\andamios.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
ChangesAssociations=yes
ShowLanguageDialog=auto

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "assoc"; Description: "Abrir los proyectos .andamio con Andamios"; GroupDescription: "Asociaciones:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Ejemplos de Andamios"; Filename: "{app}\_internal\samples"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Asociación de archivos .andamio (HKA = HKCU si instalación de usuario, HKLM si para todos)
Root: HKA; Subkey: "Software\Classes\.andamio"; ValueType: string; ValueName: ""; ValueData: "Andamios.Proyecto"; Flags: uninsdeletevalue uninsdeletekeyifempty; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\Andamios.Proyecto"; ValueType: string; ValueName: ""; ValueData: "Proyecto de andamio"; Flags: uninsdeletekey; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\Andamios.Proyecto\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\Andamios.Proyecto\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assoc

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
