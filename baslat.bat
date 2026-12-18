@echo off
rem Kervan'i acar. Program ve Albion Data Client arka planda calisir (pencere acilmaz).
rem Kervan penceresini kapatinca ikisi de kapanir. Asil isi kervan_baslat.pyw yapar.
where pyw >nul 2>nul && (start "" pyw -3 "%~dp0kervan_baslat.pyw" %* & exit /b 0)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0kervan_baslat.pyw" %* & exit /b 0)
echo Python bulunamadi. Once '1 Kurulum.bat'i calistir.
echo Python was not found. Run '1 Kurulum.bat' first.
pause
