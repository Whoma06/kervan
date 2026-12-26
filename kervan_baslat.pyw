# -*- coding: utf-8 -*-
"""Kervan başlatıcı (pythonw ile pencere açmadan çalışır).

- Kayıt programını (albion_market.py) ve Albion Data Client'ı arka planda, pencere açmadan başlatır.
- Saat yanındaki sistem tepsisine bir Kervan simgesi koyar (çift tıkla pencereyi aç, sağ tıkla menü).
- Kervan penceresini açar. Pencere kapanınca program ve Albion Data Client ARKA PLANDA çalışmaya
  devam eder (tepsi simgesi durur, veri toplanmaya devam eder); her şeyi yalnız tepsideki "Çıkış" kapatır.
- Kervan güncellendiyse yalnızca programı yeniden başlatır (Data Client açık kalır).
- Tepsi simgesi bir sebeple kurulamazsa eski davranışa düşer: pencere kapanınca her şey kapanır.
Kullanım:  pythonw kervan_baslat.pyw          (ana pencere)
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
    """Masaüstüne "Kervan" kısayolunu yazar (pythonw ile, pencere açmadan başlar)."""
    buf = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) != 0:  # CSIDL_DESKTOPDIRECTORY
        return False
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    betik = os.path.join(HERE, "kervan_baslat.pyw")
    with open(os.path.join(buf.value, "Kervan.lnk"), "wb") as f:
        f.write(lnk_bayt(pyw, '"%s"' % betik, HERE, os.path.join(HERE, "kervan.ico")))
    return True


def mini_temizle():
    """1.38'de kaldırılan Kervan Mini'nin Kervan'ın koyduğu kısayolunu ve başlatma dosyalarını siler."""
    yollar = [os.path.join(HERE, "mini.bat"), os.path.join(HERE, "mini.ps1"), os.path.join(HERE, "kervan_mini.ico"),
              os.path.join(os.path.dirname(HERE), "3 Kervan Mini.bat")]
    for klasor in (0x10, 0x02):                 # masaüstü, başlat menüsü
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, klasor, None, 0, buf) == 0 and buf.value:
            yollar.append(os.path.join(buf.value, "Kervan Mini.lnk"))
    for y in yollar:
        try:
            if y.endswith(".lnk"):              # yalnız Kervan'ı gösteren kısayol
                with open(y, "rb") as f:
                    veri = f.read()
                if not any(a in veri for k in ("kervan_baslat.pyw", "kervan.vbs", "mini.ps1", "mini.bat")
                           for a in (k.encode("utf-16-le"), k.encode())):
                    continue
            os.remove(y)
        except OSError:
            pass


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


# Albion Data Client'i (veri toplayici) ayakta tut: olurse/kapanirsa en cok 60 sn'de bir yeniden baslat.
ADC_STATE = {"path": None, "proc": None, "next": 0.0}


def adc_start():
    """ADC'yi baslat: once varsa oldur, sonra gizli calistir, handle'i sakla. Asla istisna firlatmaz."""
    if not ADC_STATE.get("path"):
        return
    ADC_STATE["next"] = time.time() + 60
    try:
        kill_image("albiondata-client.exe")
        time.sleep(0.3)
        ADC_STATE["proc"] = run_hidden([ADC_STATE["path"], "-debug", "-i", URL, "-p", URL])
    except Exception:
        ADC_STATE["proc"] = None


def adc_watch():
    """ADC olmusse (ve sunucu ayaktaysa) yeniden baslat; en cok 60 sn'de bir denemeyle sinirli."""
    try:
        if not ADC_STATE.get("path"):
            return
        p = ADC_STATE.get("proc")
        if (p is None or p.poll() is not None) and time.time() >= ADC_STATE.get("next", 0) and server_up():
            adc_start()
    except Exception:
        pass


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
    return t.startswith("Kervan") and not is_mini(t)


def is_mini(t):                # eski sürümden açık kalmış olabilir: yalnız kapatmak için
    return t.startswith("Kervan Mini")


def open_window():
    edge = find_edge()
    if not edge:
        os.startfile(URL)
        return False
    args = [edge, "--app=" + URL, "--user-data-dir=" + APP_PROF, "--window-size=1440,920"]
    subprocess.Popen(args + ["--no-first-run", "--no-default-browser-check", "--disable-background-mode"])
    return True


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


# ------------------------------------------------------------------ Sistem tepsisi (saat yanı) simgesi
# Kervan arka planda çalışırken saat yanında küçük bir simge durur. Pencere kapansa da program ve
# Albion Data Client çalışmaya devam eder; yalnız tepsideki "Çıkış" hepsini kapatır.
# Yalnız ctypes/Win32 (PowerShell/COM yok). Kurulum başarısız olursa run_legacy ile eski davranışa düşülür.
shell32 = ctypes.windll.shell32

WM_DESTROY = 0x0002
WM_COMMAND = 0x0111
WM_TIMER = 0x0113
WM_CLOSE = 0x0010
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_TRAY = 0x8000 + 1          # WM_APP + 1 (tepsi geri çağırma mesajı)
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
IMAGE_ICON = 1
LR_LOADFROMFILE, LR_DEFAULTSIZE = 0x10, 0x40
MF_STRING, MF_SEPARATOR = 0x0000, 0x0800
TPM_RIGHTBUTTON = 0x0002
IDI_APPLICATION = 32512
TIMER_ID = 1
CMD_OPEN, CMD_QUIT = 1, 3

WNDPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD), ("guidItem", GUID), ("hBalloonIcon", wintypes.HANDLE),
    ]


class WNDCLASS(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
    ]


# İmza/boyut ayarları (64-bit'te tutamaç kırpılmasını önler)
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
user32.DefWindowProcW.restype = wintypes.LPARAM
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.LoadIconW.restype = wintypes.HICON
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID]
user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]

HOST = {}   # host örneğinin durumu (srv, hwnd, nid, wndproc, cls, bitti)


def _host_cleanup():
    """Her şeyi düzgün kapat: program (/api/shutdown sonra kill), Data Client, tepsi simgesi."""
    if HOST.get("bitti"):
        return
    HOST["bitti"] = True
    try:
        urllib.request.urlopen(URL + "/api/shutdown", timeout=3).read()
    except Exception:
        pass
    srv = HOST.get("srv")
    for _ in range(20):
        if srv is None or srv.poll() is not None:
            break
        time.sleep(0.5)
    if srv is not None and srv.poll() is None:
        srv.kill()
    kill_image("albiondata-client.exe")
    for h in edge_windows(is_mini):
        user32.PostMessageW(h, WM_CLOSE, 0, 0)
    nid = HOST.get("nid")
    if nid is not None:
        try:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        except Exception:
            pass


def _host_tick():
    """2 sn'de bir: program beklenmedik kapandıysa — güncelleme ise yeniden başlat, değilse temiz çık."""
    srv = HOST.get("srv")
    if srv is None:
        return
    if srv.poll() is not None and not server_up():
        if os.path.exists(FLAG):          # güncellendi: yalnız programı yeniden başlat (Data Client açık kalır)
            try:
                os.remove(FLAG)
            except OSError:
                pass
            HOST["srv"] = start_server()
        else:                              # program başka yoldan kapandı: tepsiyi kaldır ve çık
            _host_cleanup()
            user32.PostQuitMessage(0)
            return
    adc_watch()                            # veri toplayıcı ölmüşse (güncelleme-restart sonrası dahil) geri getir


def _show_menu(hwnd):
    menu = user32.CreatePopupMenu()
    user32.AppendMenuW(menu, MF_STRING, CMD_OPEN, "Kervan'ı aç")
    user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
    user32.AppendMenuW(menu, MF_STRING, CMD_QUIT, "Çıkış (Data Client dahil)")
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    user32.SetForegroundWindow(hwnd)                       # menü odak dışına çıkınca kapansın (KB135788)
    user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON, pt.x, pt.y, 0, hwnd, None)
    user32.PostMessageW(hwnd, 0, 0, 0)                     # WM_NULL: menünün düzgün kapanması için
    user32.DestroyMenu(menu)


def _wndproc(hwnd, msg, wparam, lparam):
    try:
        if msg == WM_TRAY:
            low = lparam & 0xFFFF
            if low == WM_LBUTTONDBLCLK:
                open_window()
            elif low == WM_RBUTTONUP:
                _show_menu(hwnd)
            return 0
        if msg == WM_COMMAND:
            cmd = wparam & 0xFFFF
            if cmd == CMD_OPEN:
                open_window()
            elif cmd == CMD_QUIT:
                _host_cleanup()
                user32.PostQuitMessage(0)
            return 0
        if msg == WM_TIMER:
            _host_tick()
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
    except Exception:
        pass
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def run_host(srv):
    """Tepsi simgesini kur, Kervan penceresini aç, Win32 mesaj döngüsünü çalıştır.
    Kervan penceresi kapanınca KAPANMAZ; yalnız tepsideki 'Çıkış' kapatır. Kurulum hatasında yükseltir."""
    HOST["srv"] = srv
    HOST["bitti"] = False
    hinst = kernel32.GetModuleHandleW(None)
    wndproc = WNDPROC(_wndproc)
    cls = WNDCLASS()
    cls.lpfnWndProc = wndproc
    cls.hInstance = hinst
    cls.lpszClassName = "KervanTepsiPenceresi"
    HOST["wndproc"], HOST["cls"] = wndproc, cls              # GC'den koru
    if not user32.RegisterClassW(ctypes.byref(cls)):
        raise ctypes.WinError()
    hwnd = user32.CreateWindowExW(0, cls.lpszClassName, "Kervan", 0, 0, 0, 0, 0, None, None, hinst, None)
    if not hwnd:                                             # görünmez yardımcı pencere (hiç gösterilmez)
        raise ctypes.WinError()
    HOST["hwnd"] = hwnd
    hicon = user32.LoadImageW(None, os.path.join(HERE, "kervan.ico"), IMAGE_ICON, 0, 0,
                              LR_LOADFROMFILE | LR_DEFAULTSIZE)
    if not hicon:
        hicon = user32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))
    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = hicon
    nid.szTip = "Kervan çalışıyor — Albion Data Client açık"
    if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
        raise ctypes.WinError()
    HOST["nid"] = nid
    open_window()
    user32.SetTimer(hwnd, TIMER_ID, 2000, None)
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    _host_cleanup()


def run_legacy(srv):
    """Tepsi kurulamazsa eski davranış: pencereyi aç, kapanınca program + Data Client kapanır."""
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
            adc_watch()                   # veri toplayıcı ölmüşse geri getir
    else:
        srv.wait()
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
        user32.PostMessageW(h, WM_CLOSE, 0, 0)


def main():
    os.chdir(HERE)
    mini_temizle()
    for h in edge_windows(is_mini):
        user32.PostMessageW(h, WM_CLOSE, 0, 0)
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
    ADC_STATE["path"] = adc
    adc_start()

    # Tepsi simgesi + pencere. Pencere kapanınca program ve Data Client arka planda çalışmaya devam eder;
    # yalnız tepsideki "Çıkış" hepsini kapatır. Tepsi kurulamazsa eski davranışa düşülür.
    try:
        run_host(srv)
    except Exception:
        run_legacy(srv)


if __name__ == "__main__":
    try:
        if "--kisayol" in sys.argv:
            kisayollari_olustur()
        elif "--mini" in sys.argv:
            mini_temizle()      # eski kısayol: Mini kaldırıldı, kısayolu da sil
            say("Kervan Mini kaldırıldı. Her şey Kervan'ın kendi penceresinde.\n\n"
                "Kervan Mini has been removed. Everything is in the main Kervan window.")
        else:
            main()
    except Exception as e:  # pythonw'da hata görünmez; kullanıcıya göster
        say("Kervan başlatıcıda hata: %s" % e)
