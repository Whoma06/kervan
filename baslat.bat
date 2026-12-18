@echo off
rem Kervan'i acar. Kayit programi ve Albion Data Client gizli calisir (pencere acilmaz).
rem Kervan penceresini kapatinca ikisi de kapanir. Asil isi kervan.ps1 yapar.
start "" wscript.exe "%~dp0kervan.vbs" kervan.ps1
exit /b 0
