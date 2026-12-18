@echo off
rem Masaustune "Kervan" ve "Kervan Mini" kisayollarini olusturur (pencere acmadan baslar)
set "PYW="
for /f "delims=" %%i in ('py -3 -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do set "PYW=%%i"
if not defined PYW for /f "delims=" %%i in ('python -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))" 2^>nul') do set "PYW=%%i"
if not defined PYW (
  echo Python bulunamadi. / Python was not found.
  exit /b 1
)
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Desktop'); $ws=New-Object -ComObject WScript.Shell; $s=$ws.CreateShortcut((Join-Path $d 'Kervan.lnk')); $s.TargetPath='%PYW%'; $s.Arguments='\"%~dp0kervan_baslat.pyw\"'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0kervan.ico,0'; $s.Save(); $m=$ws.CreateShortcut((Join-Path $d 'Kervan Mini.lnk')); $m.TargetPath='%PYW%'; $m.Arguments='\"%~dp0kervan_baslat.pyw\" --mini'; $m.WorkingDirectory='%~dp0'; $m.IconLocation='%~dp0kervan_mini.ico,0'; $m.Save()"
