; Inno Setup 6 script for ViAuTu Studio. Built by packaging/build.py:
;   ISCC /DAppVersion=3.0.0 /DArch=x64 /DSourceDir=<pyinstaller folder> /DOutputDir=<dist> viautu.iss
; Arch is x64 (Intel/AMD, also runs emulated on ARM) or arm64 (native for Windows on ARM: Snapdragon, Surface).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\pyinstaller\ViAuTu Studio"
#endif
#ifndef Arch
  #define Arch "x64"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif
#define AppName "ViAuTu Studio"
#define AppExe "ViAuTu Studio.exe"

[Setup]
AppId={{6B1F3C2A-8E4D-4F7A-9C55-2D7E1A0B9F31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Tropdilee
AppComments=Make speech in videos intelligible
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\..\LICENSE
SetupIconFile=..\icons\viautu-studio.ico
OutputDir={#OutputDir}
OutputBaseFilename=ViAuTu-Studio-{#AppVersion}-Windows-{#Arch}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
#if Arch == "arm64"
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
#else
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
MinVersion=10.0
; Install for all users (admin) or only for the current user, chosen in the wizard
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"

[CustomMessages]
english.ContextMenu=Add "Open with ViAuTu Studio" to the right-click menu of video files
dutch.ContextMenu="Openen met ViAuTu Studio" toevoegen aan het rechtsklikmenu van video's
english.OpenWith=Open with ViAuTu Studio
dutch.OpenWith=Openen met ViAuTu Studio
english.LowMemory=This computer has %1 GB of memory. ViAuTu Studio works best with 4 GB or more: the AI quality score and AI tuning use up to 1 GB, and long videos need more. You can switch those off with light mode (View menu).%n%nInstall anyway?
dutch.LowMemory=Deze computer heeft %1 GB geheugen. ViAuTu Studio werkt het best met 4 GB of meer: de AI-kwaliteitsmeting en AI-afstemming gebruiken tot 1 GB, en lange video's meer. Met de lichte modus (menu Beeld) zet je die uit.%n%nToch installeren?
english.UseArm64=This PC has an ARM processor (for example Snapdragon). There is a native ARM64 version of ViAuTu Studio that runs faster: ViAuTu-Studio-{#AppVersion}-Windows-arm64-Setup.exe.%n%nInstall this x64 version anyway? It works through Windows' emulation, but slower.
dutch.UseArm64=Deze pc heeft een ARM-processor (bijvoorbeeld Snapdragon). Er is een eigen ARM64-versie van ViAuTu Studio die sneller is: ViAuTu-Studio-{#AppVersion}-Windows-arm64-Setup.exe.%n%nToch deze x64-versie installeren? Die werkt via de emulatie van Windows, maar trager.
english.FewCores=This computer has %1 processor core(s). Processing and cutting will be slow.%n%nInstall anyway?
dutch.FewCores=Deze computer heeft %1 processorkern(en). Verwerken en knippen gaan traag.%n%nToch installeren?

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "contextmenu"; Description: "{cm:ContextMenu}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Right-click menu for every file Windows perceives as video
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\video\shell\ViAuTuStudio"; ValueType: string; ValueName: ""; ValueData: "{cm:OpenWith}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\video\shell\ViAuTuStudio"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\video\shell\ViAuTuStudio\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
{ System check before installing: warns about low memory or few cores, never blocks. }
type
  TMemoryStatusEx = record
    dwLength: DWORD;
    dwMemoryLoad: DWORD;
    ullTotalPhys: Int64;
    ullAvailPhys: Int64;
    ullTotalPageFile: Int64;
    ullAvailPageFile: Int64;
    ullTotalVirtual: Int64;
    ullAvailVirtual: Int64;
    ullAvailExtendedVirtual: Int64;
  end;

function GlobalMemoryStatusEx(var lpBuffer: TMemoryStatusEx): BOOL;
  external 'GlobalMemoryStatusEx@kernel32.dll stdcall';

function InitializeSetup(): Boolean;
var
  Mem: TMemoryStatusEx;
  GB, Cores: Integer;
begin
  Result := True;
  if WizardSilent() then
    Exit;
#if Arch == "x64"
  if IsArm64() then
    if MsgBox(CustomMessage('UseArm64'), mbConfirmation, MB_YESNO) = IDNO then
    begin
      Result := False;
      Exit;
    end;
#endif
  Mem.dwLength := SizeOf(Mem);
  if GlobalMemoryStatusEx(Mem) then
  begin
    GB := Round(Mem.ullTotalPhys / 1073741824.0);
    if GB < 4 then
      Result := MsgBox(FmtMessage(CustomMessage('LowMemory'), [IntToStr(GB)]), mbConfirmation, MB_YESNO) = IDYES;
  end;
  Cores := StrToIntDef(GetEnv('NUMBER_OF_PROCESSORS'), 4);
  if Result and (Cores < 4) then
    Result := MsgBox(FmtMessage(CustomMessage('FewCores'), [IntToStr(Cores)]), mbConfirmation, MB_YESNO) = IDYES;
end;
