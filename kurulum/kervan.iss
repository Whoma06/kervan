; Kervan kurulum programı (Inno Setup 6). GitHub Actions'ta derlenir: .github/workflows/kurulum.yml
; Yönetici izni istemez; kullanıcının kendi klasörüne (%LOCALAPPDATA%\Kervan) kurar.
#ifndef SURUM
  #define SURUM "0.0"
#endif
#ifndef KAYNAK
  #define KAYNAK "..\paket\program"
#endif

[Setup]
AppId={{6B1F2C4E-8A73-4E0B-9C5D-4B6E2A9F1C37}
AppName=Kervan
AppVersion={#SURUM}
AppVerName=Kervan {#SURUM}
AppPublisher=Kervan
AppPublisherURL=https://github.com/Whoma06/kervan
AppSupportURL=https://github.com/Whoma06/kervan
DefaultDirName={localappdata}\Kervan
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=cikti
OutputBaseFilename=KervanKurulum
SetupIconFile={#KAYNAK}\kervan.ico
UninstallDisplayIcon={app}\kervan.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Files]
; kullanıcının ayar ve veri dosyalarına dokunulmaz; yalnız program dosyaları yazılır
Source: "{#KAYNAK}\*"; DestDir: "{app}"; Excludes: "*.bat,__pycache__"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userdesktop}\Kervan"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\kervan.ico"
Name: "{userdesktop}\Kervan Mini"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"" --mini"; WorkingDir: "{app}"; IconFilename: "{app}\kervan_mini.ico"
Name: "{userprograms}\Kervan"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\kervan.ico"
Name: "{userprograms}\Kervan Mini"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"" --mini"; WorkingDir: "{app}"; IconFilename: "{app}\kervan_mini.ico"

[Run]
; oyunun tarif ve eşya dosyaları (bir kez, ~60 MB)
Filename: "{code:Pyw}"; Parameters: """{app}\veri_indir.py"" --sessiz"; WorkingDir: "{app}"; StatusMsg: "Oyun verileri indiriliyor (~60 MB)..."; Flags: waituntilterminated
Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; Description: "Kervan'ı şimdi aç"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
var PywYolu: String;

function PythonBul(): String;
var Surumler: TArrayOfString; i: Integer; Yol: String; Kok: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{win}\pyw.exe')) then begin Result := ExpandConstant('{win}\pyw.exe'); exit; end;
  if FileExists(ExpandConstant('{localappdata}\Programs\Python\Launcher\pyw.exe')) then begin Result := ExpandConstant('{localappdata}\Programs\Python\Launcher\pyw.exe'); exit; end;
  for Kok := 0 to 1 do begin
    if Kok = 0 then begin
      if not RegGetSubkeyNames(HKCU, 'Software\Python\PythonCore', Surumler) then continue;
    end else begin
      if not RegGetSubkeyNames(HKLM, 'Software\Python\PythonCore', Surumler) then continue;
    end;
    for i := GetArrayLength(Surumler) - 1 downto 0 do begin
      if Kok = 0 then RegQueryStringValue(HKCU, 'Software\Python\PythonCore\' + Surumler[i] + '\InstallPath', 'WindowedExecutablePath', Yol)
      else RegQueryStringValue(HKLM, 'Software\Python\PythonCore\' + Surumler[i] + '\InstallPath', 'WindowedExecutablePath', Yol);
      if (Yol <> '') and FileExists(Yol) then begin Result := Yol; exit; end;
    end;
  end;
end;

function Pyw(Param: String): String;
begin
  Result := PywYolu;
end;

function InitializeSetup(): Boolean;
var Kod: Integer;
begin
  Result := True;
  PywYolu := PythonBul();
  if PywYolu = '' then begin
    if MsgBox('Kervan için Python 3 gerekiyor ve bu bilgisayarda bulunamadı.' + #13#10#13#10 +
              'Python''ın resmi indirme sayfasını açayım mı? Kurarken "Add python.exe to PATH" kutusunu işaretle, sonra bu kurulumu yeniden çalıştır.' + #13#10#13#10 +
              'Python 3 is required and was not found. Open the official download page?',
              mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://www.python.org/downloads/', '', '', SW_SHOWNORMAL, ewNoWait, Kod);
    Result := False;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var Kod: Integer;
begin
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\simge_ayarli4.txt'), 'kurulum', False);  // kısayolları kurulum yaptı
  if (CurStep = ssPostInstall) and not FileExists(ExpandConstant('{commonpf}\Albion Data Client\albiondata-client.exe')) then begin
    if MsgBox('Fiyatları kaydetmek için Albion Data Client da gerekiyor ve bulunamadı.' + #13#10 +
              'Resmi indirme sayfasını açayım mı? ("albiondata-client-amd64-installer.exe")' + #13#10#13#10 +
              'Albion Data Client was not found. Open its official download page?', mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://github.com/ao-data/albiondata-client/releases/latest', '', '', SW_SHOWNORMAL, ewNoWait, Kod);
  end;
end;
