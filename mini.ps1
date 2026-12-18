# Kervan Mini: oyunun yaninda her zaman ustte duran kucuk pencere.
# Oyuna hicbir sey cizmez; normal bir Windows penceresidir. Oyun "Pencereli tam ekran" modunda olmali.
$url = "http://127.0.0.1:8090/?mini=1"
$cands = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
           "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
           "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe")
$edge = $cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $edge) { Write-Host "Microsoft Edge bulunamadi."; Start-Sleep 5; exit 1 }
$prof = Join-Path $env:LOCALAPPDATA "AlbionMarketMini"
Add-Type -AssemblyName System.Windows.Forms
$scr = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$x = $scr.Right - 400
Start-Process $edge -ArgumentList @("--app=$url", "--user-data-dir=$prof", "--window-size=380,660", "--window-position=$x,60", "--no-first-run", "--no-default-browser-check")

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
}
"@
for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep -Milliseconds 500
  $p = Get-Process msedge -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like "*Kervan Mini*" } | Select-Object -First 1
  if ($p) { [W]::SetWindowPos($p.MainWindowHandle, [IntPtr](-1), 0, 0, 0, 0, 3) | Out-Null; break }
}
