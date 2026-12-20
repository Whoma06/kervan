; Kervan kurulum programı (Inno Setup 6). GitHub Actions'ta derlenir: .github/workflows/kurulum.yml
; - Yönetici izni istemez.
; - Bilgisayarda eski bir Kervan (zip'ten kurulmuş) varsa onun klasörüne kurar: program dosyaları yenilenir,
;   kullanıcının ayarları, fiyat veritabanı, karakter/anahtar dosyaları olduğu gibi kalır; kısayollar yeni yere bakar.
; - Python yoksa önce winget ile, olmazsa python.org'daki resmi kurulum dosyasıyla kurar.
; - Albion Data Client yoksa resmi GitHub sürümünden indirip kurulumunu başlatır.
; - Çalışan eski Kervan'ı kapatır, eski sürümün artık dosyalarını temizler.
#ifndef SURUM
  #define SURUM "0.0"
#endif
#ifndef KAYNAK
  #define KAYNAK "..\paket\program"
#endif
#define PY_URL "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
#define ADC_URL "https://github.com/ao-data/albiondata-client/releases/latest/download/albiondata-client-amd64-installer.exe"

[Setup]
AppId={{6B1F2C4E-8A73-4E0B-9C5D-4B6E2A9F1C37}
AppName=Kervan
AppVersion={#SURUM}
AppVerName=Kervan {#SURUM}
AppPublisher=Kervan
AppPublisherURL=https://github.com/Whoma06/kervan
AppSupportURL=https://github.com/Whoma06/kervan
DefaultDirName={code:HedefKlasor}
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

[Tasks]
Name: "temiz"; Description: "Temiz kurulum: eski Kervan'ı tamamen sil (ayarlar, fiyat kayıtları ve karakter bilgisi dahil), sonra sıfırdan kur"; Flags: unchecked

[InstallDelete]
; her kurulumda eski program dosyaları silinip yenileri yazılır (kullanıcı verisine dokunulmaz)
Type: files; Name: "{app}\albion_market.py"
Type: files; Name: "{app}\arayuz.html"
Type: files; Name: "{app}\kervan_baslat.pyw"
Type: files; Name: "{app}\veri_indir.py"
Type: files; Name: "{app}\skilldata.json"
Type: files; Name: "{app}\*.gs"
Type: files; Name: "{app}\*.ico"
Type: files; Name: "{app}\*.bat"
Type: files; Name: "{app}\simge_ayarli*.txt"
Type: files; Name: "{app}\kervan.vbs"
Type: files; Name: "{app}\kervan.ps1"
Type: files; Name: "{app}\mini.ps1"
Type: files; Name: "{app}\teshis.bat"
Type: files; Name: "{app}\*.yeni"
Type: files; Name: "{app}\*.tmp"
Type: filesandordirs; Name: "{app}\__pycache__"

[Files]
; yalnız program dosyaları yazılır (her zaman üzerine); ayar ve veri dosyaları pakette yok, dokunulmaz
Source: "{#KAYNAK}\*"; DestDir: "{app}"; Excludes: "*.bat,__pycache__"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userdesktop}\Kervan"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\kervan.ico"
Name: "{userdesktop}\Kervan Mini"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"" --mini"; WorkingDir: "{app}"; IconFilename: "{app}\kervan_mini.ico"
Name: "{userprograms}\Kervan"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\kervan.ico"
Name: "{userprograms}\Kervan Mini"; Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"" --mini"; WorkingDir: "{app}"; IconFilename: "{app}\kervan_mini.ico"

[Run]
Filename: "{code:Pyw}"; Parameters: """{app}\veri_indir.py"" --sessiz"; WorkingDir: "{app}"; StatusMsg: "Oyun verileri indiriliyor (~60 MB)..."; Flags: waituntilterminated
Filename: "{code:Pyw}"; Parameters: """{app}\kervan_baslat.pyw"""; WorkingDir: "{app}"; Description: "Kervan'ı şimdi aç"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
var
  PywYolu, EskiKlasor: String;
  IndirmeSayfasi: TDownloadWizardPage;

function PythonBul(): String;
var Surumler: TArrayOfString; i, Kok: Integer; Yol: String; Anahtar: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{win}\pyw.exe')) then begin Result := ExpandConstant('{win}\pyw.exe'); exit; end;
  if FileExists(ExpandConstant('{localappdata}\Programs\Python\Launcher\pyw.exe')) then begin Result := ExpandConstant('{localappdata}\Programs\Python\Launcher\pyw.exe'); exit; end;
  for Kok := 0 to 1 do begin
    if Kok = 0 then Anahtar := HKCU else Anahtar := HKLM;
    if RegGetSubkeyNames(Anahtar, 'Software\Python\PythonCore', Surumler) then
      for i := GetArrayLength(Surumler) - 1 downto 0 do begin
        Yol := '';
        RegQueryStringValue(Anahtar, 'Software\Python\PythonCore\' + Surumler[i] + '\InstallPath', 'WindowedExecutablePath', Yol);
        if (Yol <> '') and FileExists(Yol) then begin Result := Yol; exit; end;
      end;
  end;
end;

function Pyw(Param: String): String;
begin
  Result := PywYolu;
end;

function KervanKlasoruMu(K: String): Boolean;
begin
  Result := (K <> '') and FileExists(AddBackslash(K) + 'albion_market.py') and FileExists(AddBackslash(K) + 'kervan_baslat.pyw');
end;

{ Eski (zip'ten kurulmuş) Kervan'ı bul: önce masaüstü kısayolunun gösterdiği yer, sonra bilinen klasörler }
function EskiKervanBul(): String;
var Kabuk, Kisa: Variant; Arg, K: String; i: Integer; Adaylar: TArrayOfString;
begin
  Result := '';
  if FileExists(ExpandConstant('{userdesktop}\Kervan.lnk')) then begin
    try
      Kabuk := CreateOleObject('WScript.Shell');
      Kisa := Kabuk.CreateShortcut(ExpandConstant('{userdesktop}\Kervan.lnk'));
      K := Kisa.WorkingDirectory;
      if KervanKlasoruMu(K) then begin Result := RemoveBackslash(K); exit; end;
      Arg := Kisa.Arguments;
      StringChangeEx(Arg, '"', '', True);
      K := ExtractFileDir(Trim(Arg));
      if KervanKlasoruMu(K) then begin Result := RemoveBackslash(K); exit; end;
    except
    end;
  end;
  SetArrayLength(Adaylar, 8);
  Adaylar[0] := 'C:\Kervan\program';
  Adaylar[1] := 'C:\Kervan\Kervan\program';
  Adaylar[2] := ExpandConstant('{userdesktop}\Kervan\program');
  Adaylar[3] := ExpandConstant('{userdocs}\Kervan\program');
  Adaylar[4] := ExpandConstant('{%USERPROFILE}\Downloads\Kervan\program');
  Adaylar[5] := ExpandConstant('{%USERPROFILE}\Downloads\Kervan\Kervan\program');
  Adaylar[6] := ExpandConstant('{userdesktop}\Kervan\Kervan\program');
  Adaylar[7] := 'D:\Kervan\program';
  for i := 0 to GetArrayLength(Adaylar) - 1 do
    if KervanKlasoruMu(Adaylar[i]) then begin Result := Adaylar[i]; exit; end;
end;

function HedefKlasor(Param: String): String;
begin
  if EskiKlasor <> '' then Result := EskiKlasor
  else Result := ExpandConstant('{localappdata}\Kervan');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  PywYolu := PythonBul();
  EskiKlasor := EskiKervanBul();
end;

procedure InitializeWizard();
begin
  IndirmeSayfasi := CreateDownloadPage(SetupMessage(msgWizardPreparing), 'Gerekenler indiriliyor...', nil);
end;

function KomutCalistir(Komut: String): Integer;
begin
  if not Exec(ExpandConstant('{cmd}'), '/c ' + Komut, '', SW_HIDE, ewWaitUntilTerminated, Result) then Result := -1;
end;

function PythonKur(): Boolean;
var Kod: Integer;
begin
  { 1) winget (Microsoft'un paket yöneticisi; Python.org paketini doğrulayarak kurar) }
  WizardForm.StatusLabel.Caption := 'Python kuruluyor (winget)...';
  KomutCalistir('winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements');
  PywYolu := PythonBul();
  if PywYolu <> '' then begin Result := True; exit; end;
  { 2) python.org'daki resmi kurulum dosyası }
  IndirmeSayfasi.Clear;
  IndirmeSayfasi.Add('{#PY_URL}', 'python-kurulum.exe', '');
  IndirmeSayfasi.Show;
  try
    try
      IndirmeSayfasi.Download;
      Exec(ExpandConstant('{tmp}\python-kurulum.exe'), '/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0',
           '', SW_SHOW, ewWaitUntilTerminated, Kod);
    except
    end;
  finally
    IndirmeSayfasi.Hide;
  end;
  PywYolu := PythonBul();
  Result := PywYolu <> '';
end;

procedure DataClientKur();
var Kod: Integer;
begin
  if FileExists(ExpandConstant('{commonpf}\Albion Data Client\albiondata-client.exe')) then exit;
  if MsgBox('Fiyatları kaydetmek için Albion Data Client gerekiyor ve bu bilgisayarda yok.' + #13#10 +
            'Resmi sürümünü (github.com/ao-data) indirip kurulumunu başlatayım mı? Kurulum Npcap isterse onu da kur.' + #13#10#13#10 +
            'Albion Data Client is required. Download the official installer and start it?', mbConfirmation, MB_YESNO) <> IDYES then exit;
  IndirmeSayfasi.Clear;
  IndirmeSayfasi.Add('{#ADC_URL}', 'albiondata-client-kurulum.exe', '');
  IndirmeSayfasi.Show;
  try
    try
      IndirmeSayfasi.Download;
      ShellExec('', ExpandConstant('{tmp}\albiondata-client-kurulum.exe'), '', '', SW_SHOW, ewWaitUntilTerminated, Kod);
    except
      MsgBox('Albion Data Client indirilemedi. Sonra şu sayfadan kurabilirsin: https://github.com/ao-data/albiondata-client/releases/latest', mbInformation, MB_OK);
    end;
  finally
    IndirmeSayfasi.Hide;
  end;
end;

{ Çalışan eski Kervan'ı kapat (dosyalar değişirken açık kalmasın) }
procedure KervaniKapat();
var Istek: Variant;
begin
  try
    Istek := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    Istek.Open('POST', 'http://127.0.0.1:8090/api/shutdown', False);
    Istek.SetTimeouts(2000, 2000, 2000, 2000);
    Istek.Send('{}');
    Sleep(2500);
  except
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpReady then begin
    if PywYolu = '' then
      if not PythonKur() then begin
        MsgBox('Python kurulamadı. https://www.python.org/downloads/ adresinden Python 3''ü kur ("Add python.exe to PATH" işaretli), sonra bu kurulumu tekrar çalıştır.' + #13#10#13#10 +
               'Python could not be installed. Install Python 3 from python.org and run this setup again.', mbError, MB_OK);
        Result := False;
        exit;
      end;
    DataClientKur();
    KervaniKapat();
  end;
end;

{ Temiz kurulum: yalnız gerçekten Kervan klasörü olan yerleri sil }
procedure KlasoruTemizle(K: String);
begin
  K := RemoveBackslash(K);
  if (K = '') or (Length(K) < 8) then exit;
  if KervanKlasoruMu(K) or (CompareText(K, ExpandConstant('{localappdata}\Kervan')) = 0) then
    DelTree(K + '\*', False, True, True);   { klasör kalır, içi silinir }
end;

procedure EskiKisayollariSil();
begin
  DeleteFile(ExpandConstant('{userdesktop}\Kervan.lnk'));
  DeleteFile(ExpandConstant('{userdesktop}\Kervan Mini.lnk'));
  DeleteFile(ExpandConstant('{userstartup}\Kervan.lnk'));
  DeleteFile(ExpandConstant('{userprograms}\Kervan.lnk'));
  DeleteFile(ExpandConstant('{userprograms}\Kervan Mini.lnk'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var Adaylar: TArrayOfString; i: Integer;
begin
  if CurStep = ssInstall then begin
    EskiKisayollariSil();
    if WizardIsTaskSelected('temiz') then begin
      SetArrayLength(Adaylar, 9);
      Adaylar[0] := ExpandConstant('{app}');
      Adaylar[1] := 'C:\Kervan\Kervan\program';
      Adaylar[2] := ExpandConstant('{userdesktop}\Kervan\program');
      Adaylar[3] := ExpandConstant('{userdocs}\Kervan\program');
      Adaylar[4] := ExpandConstant('{%USERPROFILE}\Downloads\Kervan\program');
      Adaylar[5] := ExpandConstant('{%USERPROFILE}\Downloads\Kervan\Kervan\program');
      Adaylar[6] := ExpandConstant('{userdesktop}\Kervan\Kervan\program');
      Adaylar[7] := ExpandConstant('{localappdata}\Kervan');
      Adaylar[8] := EskiKlasor;
      for i := 0 to GetArrayLength(Adaylar) - 1 do
        KlasoruTemizle(Adaylar[i]);
    end;
  end;
  if CurStep = ssPostInstall then begin
    SaveStringToFile(ExpandConstant('{app}\simge_ayarli4.txt'), 'kurulum', False);  { kısayolları kurulum yaptı }
    Sleep(1500);
    if not FileExists(ExpandConstant('{app}\arayuz.html')) or not FileExists(ExpandConstant('{app}\albion_market.py')) then
      MsgBox('Kurulum dosyaları yazdı ama bazıları hemen silindi. Bunu genelde antivirüs yapar.' + #13#10#13#10 +
             'Windows Güvenliği → Virüs ve tehdit koruması → Koruma geçmişi''ne bak; Kervan dosyası oradaysa yanlış alarmdır.' + #13#10 +
             'Kervan yine de açılır: arayüz dosyası eksikse kendisini Kervan sitesinde (kervan.kervan.workers.dev) açar.',
             mbInformation, MB_OK);
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if EskiKlasor <> '' then
    Result := 'Bilgisayarındaki eski Kervan güncellenecek:' + NewLine + Space + EskiKlasor + NewLine +
              Space + '(ayarların, fiyat kayıtların ve karakter bilgin olduğu gibi kalır)' + NewLine + NewLine
  else
    Result := 'Kurulacağı yer:' + NewLine + Space + ExpandConstant('{localappdata}\Kervan') + NewLine + NewLine;
  if PywYolu = '' then Result := Result + 'Python bulunamadı: önce Python kurulacak.' + NewLine;
  if not FileExists(ExpandConstant('{commonpf}\Albion Data Client\albiondata-client.exe')) then
    Result := Result + 'Albion Data Client bulunamadı: indirilip kurulumu başlatılacak.' + NewLine;
end;
