@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Kervan - Kurulum / Setup
echo.
echo  ===============================================================
echo   Kervan - Kurulum / Setup
echo  ===============================================================
echo.

rem ---------------------------------------------------------------- 1) Python
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY ( python --version >nul 2>nul && set "PY=python" )
if defined PY goto python_ok
echo  [1/4] Python bulunamadi.  /  Python was not found.
where winget >nul 2>nul
if errorlevel 1 goto python_manual
echo        Python winget ile kurulacak.  /  Installing Python with winget...
winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
echo.
echo        Python kuruldu. Bu pencereyi kapatip '1 Kurulum.bat'i TEKRAR calistir.
echo        Python is installed. Close this window and run '1 Kurulum.bat' AGAIN.
pause
exit /b 0
:python_manual
start "" "https://www.python.org/downloads/"
echo        python.org acildi. Kurarken "Add python.exe to PATH" kutusunu isaretle,
echo        sonra '1 Kurulum.bat'i tekrar calistir.
echo        python.org was opened. Tick "Add python.exe to PATH" while installing,
echo        then run '1 Kurulum.bat' again.
pause
exit /b 1
:python_ok
echo  [1/4] Python: tamam / OK  (%PY%)

rem ---------------------------------------------------------------- 2) Albion Data Client
set "ADC=%ProgramFiles%\Albion Data Client\albiondata-client.exe"
if exist "%ADC%" goto adc_ok
echo.
echo  [2/4] Albion Data Client bulunamadi.  /  Albion Data Client was not found.
echo        Acilan sayfadan "albiondata-client-amd64-installer.exe" dosyasini indirip kur.
echo        Kurulum Npcap isterse onu da kur. Sonra '1 Kurulum.bat'i tekrar calistir.
echo        Download and install "albiondata-client-amd64-installer.exe" from the page
echo        that opens. Install Npcap too if asked. Then run '1 Kurulum.bat' again.
start "" "https://github.com/ao-data/albiondata-client/releases/latest"
pause
exit /b 1
:adc_ok
echo  [2/4] Albion Data Client: tamam / OK

rem ---- Data Client Windows acilisinda kendi baslarsa veriyi herkese acik sunucuya gonderir.
set "STARTLNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Albion Data Client.lnk"
set "HASRUN="
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "Albion Data Client" >nul 2>nul && set "HASRUN=1"
if exist "%STARTLNK%" set "HASRUN=1"
if not defined HASRUN goto adc_auto_ok
echo.
echo        Data Client Windows acilisinda kendiliginden basliyor ve bu haliyle
echo        fiyatlari herkese acik sunucuya gonderiyor. Bunu kapatmami ister misin?
echo        Data Client starts with Windows and then uploads prices to the public
echo        server. Do you want me to turn that off?
choice /c EY /n /m "        [E]vet/Yes  [Y]ok/No : "
if errorlevel 2 goto adc_auto_ok
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "Albion Data Client" /f >nul 2>nul
if exist "%STARTLNK%" del "%STARTLNK%" >nul 2>nul
echo        Kapatildi. / Turned off.
:adc_auto_ok

rem ---------------------------------------------------------------- 3) Oyun verisi
echo.
echo  [3/4] Oyunun tarif ve esya dosyalari indiriliyor (bir kez, ~60 MB)...
echo        Downloading the game's recipe and item files (once, ~60 MB)...
%PY% "%~dp0veri_indir.py" --sessiz

rem ---------------------------------------------------------------- 4) Kisayollar
echo.
echo  [4/4] Masaustu kisayollari olusturuluyor...  /  Creating desktop shortcuts...
call "%~dp0kisayol_olustur.bat"

echo.
echo  ===============================================================
echo   Kurulum bitti!  /  Setup complete!
echo.
echo   Masaustundeki "Kervan" kisayoluyla programi ac, sonra oyuna gir.
echo   Open the app with the "Kervan" desktop shortcut, then start the game.
echo   "Kervan Mini": oyunun yaninda duran kucuk pencere / small always-on-top window.
echo  ===============================================================
echo.
pause
