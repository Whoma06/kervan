@echo off
rem Masaustune "Kervan" ve "Kervan Mini" kisayollarini olusturur (Python ile).
py -3 "%~dp0kervan_baslat.pyw" --kisayol 2>nul && exit /b 0
python "%~dp0kervan_baslat.pyw" --kisayol 2>nul && exit /b 0
echo Python bulunamadi. / Python was not found.
exit /b 1
