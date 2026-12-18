# Kervan baslatici (gizli calisir).
# - Kayit programini (Python) ve Albion Data Client'i siyah pencere olmadan, gorev cubugunda gorunmeden acar.
# - Kervan penceresini acar ve kapanmasini bekler.
# - Kervan penceresi kapaninca programi ve Data Client'i (ve Kervan Mini'yi) kapatir.
$ErrorActionPreference = "SilentlyContinue"
$ProgressPreference = "SilentlyContinue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
$port = 8090
$url = "http://127.0.0.1:$port"
$appProf = Join-Path $env:LOCALAPPDATA "AlbionMarketUygulama"
$miniProf = Join-Path $env:LOCALAPPDATA "AlbionMarketMini"
Add-Type -AssemblyName System.Windows.Forms

function Say($msg) { [System.Windows.Forms.MessageBox]::Show($msg, "Kervan") | Out-Null }

function ServerUp {
  try { $r = Invoke-WebRequest -UseBasicParsing -Uri "$url/api/status" -TimeoutSec 2; return $r.StatusCode -eq 200 } catch { return $false }
}

function FindEdge {
  $c = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
         "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
         "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe")
  return $c | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}

function EdgePids($prof) {
  $key = Split-Path $prof -Leaf
  Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*$key*" } |
    ForEach-Object { $_.ProcessId }
}

function AppWindowOpen {
  $ids = @(EdgePids $appProf)
  if (-not $ids.Count) { return $false }
  $w = Get-Process -Id $ids | Where-Object { $_.MainWindowHandle -ne 0 }
  return [bool]$w
}

function OpenWindow {
  $edge = FindEdge
  if ($edge) {
    Start-Process $edge -ArgumentList @("--app=$url", "--user-data-dir=$appProf", "--window-size=1440,920",
      "--no-first-run", "--no-default-browser-check", "--disable-background-mode")
    return $true
  }
  Start-Process $url
  return $false
}

# conhost --headless: Windows Terminal varsayilan olsa bile pencere acmaz
$hl = Join-Path $env:SystemRoot "System32\conhost.exe"
function Hidden($exe, $argList) {
  if (Test-Path $hl) { return Start-Process $hl -ArgumentList (@("--headless", "`"$exe`"") + $argList) -WorkingDirectory $here -WindowStyle Hidden -PassThru }
  return Start-Process $exe -ArgumentList $argList -WorkingDirectory $here -WindowStyle Hidden -PassThru
}

# ---- Kervan zaten calisiyorsa sadece pencereyi ac (Data Client'i yeniden baslatma: konum kaybolur)
if (ServerUp) { OpenWindow | Out-Null; exit 0 }

# ---- Python
$py = $null; $pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $py = (Get-Command py).Source; $pyArgs = @("-3") }
elseif (Get-Command python -ErrorAction SilentlyContinue) { $py = (Get-Command python).Source }
if (-not $py) { Say "Python bulunamadi. Once '1 Kurulum.bat' dosyasini calistir.`n`nPython was not found. Run '1 Kurulum.bat' first."; exit 1 }

# ---- Albion Data Client
$adc = Join-Path $env:ProgramFiles "Albion Data Client\albiondata-client.exe"
if (-not (Test-Path $adc)) { $adc = Join-Path $here "albiondata-client.exe" }
if (-not (Test-Path $adc)) { Say "Albion Data Client bulunamadi. Once '1 Kurulum.bat' dosyasini calistir.`n`nAlbion Data Client was not found. Run '1 Kurulum.bat' first."; exit 1 }

# ---- Eski teshis dosyasi, kisayol simgeleri (bir kez)
Remove-Item (Join-Path $here "teshis.bat") -Force
if ((Test-Path (Join-Path $here "kervan.ico")) -and -not (Test-Path (Join-Path $here "simge_ayarli3.txt"))) {
  $k = Hidden "cmd.exe" @("/c", "`"$here\kisayol_olustur.bat`""); $k.WaitForExit()
  "ok" | Set-Content (Join-Path $here "simge_ayarli3.txt")
}

# ---- Arka planda varsayilan ayarla calisan client varsa kapat (o veriyi herkese gonderir)
Get-Process albiondata-client | Stop-Process -Force
Start-Sleep -Milliseconds 800

# ---- Kayit programi (gizli)
$srv = Hidden $py ($pyArgs + @("`"$here\albion_market.py`"", "--no-browser"))
for ($i = 0; $i -lt 40 -and -not (ServerUp); $i++) { Start-Sleep -Milliseconds 500 }
if (-not (ServerUp)) { Say "Kervan baslatilamadi. Ayrintilar: program\hatalar.log"; exit 1 }

# ---- Data Client (gizli, sadece bu bilgisayara gonderir); eski gunluk yedeklenir
$log = Join-Path $here "albiondata-client.log"
if (Test-Path $log) { Move-Item $log (Join-Path $here "albiondata-client.eski.log") -Force }
$dc = Hidden $adc @("-debug", "-i", $url, "-p", $url)

# ---- Pencereyi ac ve kapanmasini bekle
$edgeOk = OpenWindow
if ($edgeOk) {
  $seen = $false; $gone = 0
  for ($t = 0; ; $t++) {
    Start-Sleep -Seconds 2
    if (AppWindowOpen) { $seen = $true; $gone = 0 }
    elseif ($seen) { $gone++; if ($gone -ge 3) { break } }
    elseif ($t -gt 45) { break }   # pencere hic acilmadiysa 90 sn sonra vazgec
    if (-not (ServerUp) -and -not (Get-Process -Id $srv.Id)) {
      # Kervan guncellendiyse sadece programi yeniden baslat (Data Client ve pencere acik kalir)
      $flag = Join-Path $here "yeniden_baslat.flag"
      if (Test-Path $flag) {
        Remove-Item $flag -Force
        Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
          Where-Object { $_.CommandLine -like "*albion_market.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
        $srv = Hidden $py ($pyArgs + @("`"$here\albion_market.py`"", "--no-browser"))
        for ($i = 0; $i -lt 40 -and -not (ServerUp); $i++) { Start-Sleep -Milliseconds 500 }
        continue
      }
      break   # program baska yoldan kapandi
    }
  }
} else {
  # Edge yoksa: program kapanana kadar bekle
  while (Get-Process -Id $srv.Id) { Start-Sleep -Seconds 3 }
}

# ---- Kapanis: programi duzgun kapat, Data Client'i ve Mini'yi kapat
try { Invoke-WebRequest -UseBasicParsing -Uri "$url/api/shutdown" -TimeoutSec 3 | Out-Null } catch {}
for ($i = 0; $i -lt 20 -and (Get-Process -Id $srv.Id); $i++) { Start-Sleep -Milliseconds 500 }
Get-Process -Id $srv.Id | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
  Where-Object { $_.CommandLine -like "*albion_market.py*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Get-Process albiondata-client | Stop-Process -Force
EdgePids $miniProf | ForEach-Object { Stop-Process -Id $_ -Force }
