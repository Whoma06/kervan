# -*- coding: utf-8 -*-
"""Kervan başlatıcı (pythonw ile pencere açmadan çalışır).

- Kayıt programını (albion_market.py) ve Albion Data Client'ı arka planda, pencere açmadan başlatır.
- Kervan penceresini açar ve kapanmasını bekler.
- Kervan penceresi kapanınca programı, Data Client'ı ve Kervan Mini'yi kapatır.
- Kervan güncellendiyse yalnızca programı yeniden başlatır (Data Client açık kalır).
Kullanım:  pythonw kervan_baslat.pyw          (ana pencere)
           pythonw kervan_baslat.pyw --mini   (Kervan Mini penceresi)
"""
import ctypes
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8090
URL = "http://127.0.0.1:%d" % PORT
LOCAL = os.environ.get("LOCALAPPDATA", HERE)
APP_PROF = os.path.join(LOCAL, "AlbionMarketUygulama")
MINI_PROF = os.path.join(LOCAL, "AlbionMarketMini")
FLAG = os.path.join(HERE, "yeniden_baslat.flag")
NOWIN = 0x08000000  # CREATE_NO_WINDOW

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def lnk_bayt(hedef, argumanlar="", calisma="", simge="", simge_no=0):
    """Windows kısayol (.lnk) dosyasının baytları (MS-SHLLINK; LinkInfo ile yerel yol). PowerShell/COM kullanılmaz."""
    import struct
    flags = 0x02 | 0x80  # HasLinkInfo | IsUnicode
    if calisma:
        flags |= 0x10
    if argumanlar:
        flags |= 0x20
    if simge:
        flags |= 0x40
    clsid = bytes.fromhex("0114020000000000c000000000000046")
    head = struct.pack("<I16sIIQQQIIIHHII", 0x4C, clsid, flags, 0x20, 0, 0, 0, 0, simge_no, 1, 0, 0, 0, 0)
    vol = struct.pack("<IIII", 17, 3, 0, 0x10) + b"\0"
    ansi = hedef.encode("mbcs" if os.name == "nt" else "latin-1", "replace") + b"\0"
    uni = hedef.encode("utf-16-le") + b"\0\0"
    hs = 0x24
    o_vol = hs
    o_base = o_vol + len(vol)
    o_suf = o_base + len(ansi)
    o_ubase = o_suf + 1
    o_usuf = o_ubase + len(uni)
    toplam = o_usuf + 2
    info = struct.pack("<IIIIIIIII", toplam, hs, 1, o_vol, o_base, 0, o_suf, o_ubase, o_usuf) + vol + ansi + b"\0" + uni + b"\0\0"
    def sd(t):
        return struct.pack("<H", len(t)) + t.encode("utf-16-le")
    veri = (sd(calisma) if calisma else b"") + (sd(argumanlar) if argumanlar else b"") + (sd(simge) if simge else b"")
    return head + info + veri + b"\0\0\0\0"


def kisayollari_olustur():
    """Masaüstüne "Kervan" ve "Kervan Mini" kısayollarını yazar (pythonw ile, pencere açmadan başlar)."""
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) != 0:  # CSIDL_DESKTOPDIRECTORY
        return False
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    betik = os.path.join(HERE, "kervan_baslat.pyw")
    for ad, ek, ico in (("Kervan", "", "kervan.ico"), ("Kervan Mini", " --mini", "kervan_mini.ico")):
        with open(os.path.join(buf.value, ad + ".lnk"), "wb") as f:
            f.write(lnk_bayt(pyw, '"%s"%s' % (betik, ek), HERE, os.path.join(HERE, ico)))
    return True


def say(msg):
    user32.MessageBoxW(None, msg, "Kervan", 0x40)


def server_up():
    try:
        with urllib.request.urlopen(URL + "/api/status", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), LOCAL):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


def python_exe():
    """Konsol penceresi açmayan değil, normal python.exe (CREATE_NO_WINDOW ile gizlenir)."""
    d = os.path.dirname(sys.executable)
    p = os.path.join(d, "python.exe")
    return p if os.path.exists(p) else sys.executable


def find_adc():
    for p in (os.path.join(os.environ.get("ProgramFiles", ""), "Albion Data Client", "albiondata-client.exe"),
              os.path.join(HERE, "albiondata-client.exe")):
        if os.path.exists(p):
            return p
    return None


def run_hidden(args):
    return subprocess.Popen(args, cwd=HERE, creationflags=NOWIN, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kill_image(name):
    subprocess.call(["taskkill", "/im", name, "/f"], creationflags=NOWIN,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---- pencereleri başlığa göre bul (yalnız Edge pencereleri)
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _proc_name(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def edge_windows(match):
    out = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value
        if match(title):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if _proc_name(pid.value) == "msedge.exe":
                out.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def is_main(t):
    return t.startswith("Kervan") and not t.startswith("Kervan Mini")


def is_mini(t):
    return t.startswith("Kervan Mini")


def open_window(mini=False):
    edge = find_edge()
    if not edge:
        os.startfile(URL + ("/?mini=1" if mini else ""))
        return False
    if mini:
        x = user32.GetSystemMetrics(0) - 400
        args = [edge, "--app=%s/?mini=1" % URL, "--user-data-dir=" + MINI_PROF, "--window-size=380,660",
                "--window-position=%d,60" % max(0, x)]
    else:
        args = [edge, "--app=" + URL, "--user-data-dir=" + APP_PROF, "--window-size=1440,920"]
    subprocess.Popen(args + ["--no-first-run", "--no-default-browser-check", "--disable-background-mode"])
    return True


def mini_main():
    if not server_up():
        say("Önce Kervan'ı aç, sonra Kervan Mini'yi.\n\nOpen Kervan first, then Kervan Mini.")
        return
    open_window(mini=True)
    for _ in range(40):  # her zaman üstte
        time.sleep(0.5)
        ws = edge_windows(is_mini)
        if ws:
            for h in ws:
                user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002)
            return


SRV_LOG = os.path.join(HERE, "baslatma.log")


def start_server():
    """Programı gizli başlat; çıktısını baslatma.log'a yaz (açılmazsa sebebi orada görünür)."""
    try:
        out = open(SRV_LOG, "w", encoding="utf-8", errors="replace")
    except OSError:
        out = subprocess.DEVNULL
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    return subprocess.Popen([python_exe(), os.path.join(HERE, "albion_market.py"), "--no-browser"],
                            cwd=HERE, creationflags=NOWIN, stdin=subprocess.DEVNULL,
                            stdout=out, stderr=subprocess.STDOUT, env=env)


def port_owner():
    """8090 portunu dinleyen işlemin numarası (yoksa None)."""
    try:
        txt = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                             creationflags=NOWIN, timeout=10).stdout
    except Exception:
        return None
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(":%d" % PORT) and parts[2] in ("0.0.0.0:0", "[::]:0"):
            try:
                return int(parts[4])
            except ValueError:
                pass
    return None


def free_port():
    """Port takılı kalmış eski bir Kervan'da duruyorsa (cevap vermiyorsa) onu kapat."""
    pid = port_owner()
    if pid and pid != os.getpid():
        subprocess.call(["taskkill", "/pid", str(pid), "/f"], creationflags=NOWIN,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)


def last_lines(n=6):
    try:
        with open(SRV_LOG, encoding="utf-8", errors="replace") as f:
            lines = [l.rstrip() for l in f if l.strip()]
        return "\n".join(lines[-n:])
    except OSError:
        return ""


def main():
    os.chdir(HERE)
    # Kervan zaten çalışıyorsa yalnızca pencereyi aç (Data Client'ı yeniden başlatma: konum kaybolur)
    if server_up():
        time.sleep(1.5)  # kapanmakta olan eski Kervan olabilir: tekrar bak
        if server_up():
            open_window()
            return
        for _ in range(10):
            time.sleep(0.5)
            if not server_up():
                break
    adc = find_adc()
    if not adc:
        say("Albion Data Client bulunamadı. Önce '1 Kurulum.bat' dosyasını çalıştır.\n\n"
            "Albion Data Client was not found. Run '1 Kurulum.bat' first.")
        return
    try:
        os.remove(os.path.join(HERE, "teshis.bat"))
    except OSError:
        pass
    if os.path.exists(os.path.join(HERE, "kervan.ico")) and not os.path.exists(os.path.join(HERE, "simge_ayarli4.txt")):
        try:
            kisayollari_olustur()
            with open(os.path.join(HERE, "simge_ayarli4.txt"), "w") as f:
                f.write("ok")
        except Exception:   # kısayol yazılamazsa Kervan yine açılır
            pass
    # varsayılan ayarla (herkese açık sunucuya gönderen) çalışan client'ı kapat
    kill_image("albiondata-client.exe")
    time.sleep(0.8)
    free_port()
    srv = start_server()
    for _ in range(60):
        if server_up():
            break
        if srv.poll() is not None:
            break
        time.sleep(0.5)
    if not server_up():
        if srv.poll() is None:
            srv.kill()
        say("Kervan başlatılamadı.\n\n" + (last_lines() or "Ayrıntı yok.") +
            "\n\nAyrıntılar: program\\baslatma.log")
        return
    log = os.path.join(HERE, "albiondata-client.log")
    if os.path.exists(log):
        try:
            os.replace(log, os.path.join(HERE, "albiondata-client.eski.log"))
        except OSError:
            pass
    run_hidden([adc, "-debug", "-i", URL, "-p", URL])

    if open_window():
        seen, gone, t = False, 0, 0
        while True:
            time.sleep(2)
            t += 1
            if edge_windows(is_main):
                seen, gone = True, 0
            elif seen:
                gone += 1
                if gone >= 3:
                    break
            elif t > 45:  # pencere hiç açılmadı
                break
            if srv.poll() is not None and not server_up():
                if os.path.exists(FLAG):  # güncellendi: sadece programı yeniden başlat
                    try:
                        os.remove(FLAG)
                    except OSError:
                        pass
                    srv = start_server()
                    for _ in range(40):
                        if server_up():
                            break
                        time.sleep(0.5)
                    continue
                break  # program başka yoldan kapandı
    else:
        srv.wait()

    # kapanış: programı düzgün kapat, Data Client'ı ve Mini'yi kapat
    try:
        urllib.request.urlopen(URL + "/api/shutdown", timeout=3).read()
    except Exception:
        pass
    for _ in range(20):
        if srv.poll() is not None:
            break
        time.sleep(0.5)
    if srv.poll() is None:
        srv.kill()
    kill_image("albiondata-client.exe")
    for h in edge_windows(is_mini):
        user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE


if __name__ == "__main__":
    try:
        if "--kisayol" in sys.argv:
            kisayollari_olustur()
        elif "--mini" in sys.argv:
            mini_main()
        else:
            main()
    except Exception as e:  # pythonw'da hata görünmez; kullanıcıya göster
        say("Kervan başlatıcıda hata: %s" % e)
