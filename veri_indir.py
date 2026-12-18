#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Oyunun veri dosyalarini (ao-bin-dumps) bu klasordeki "oyun_verisi" altina indirir."""
import os
import urllib.request

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oyun_verisi")
os.makedirs(BASE, exist_ok=True)
FILES = {
    "items.json": "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/items.json",
    "craftingmodifiers.json": "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/craftingmodifiers.json",
    "items_formatted.json": "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/formatted/items.json",
    "loot.json": "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/loot.json",
}
import sys
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
QUIET = "--sessiz" in sys.argv
if ARGS:
    FILES = {k: v for k, v in FILES.items() if k in ARGS}
else:
    FILES = {k: v for k, v in FILES.items() if not os.path.exists(os.path.join(BASE, k))}

for name, url in FILES.items():
    path = os.path.join(BASE, name)
    print("Indiriliyor:", name)
    try:
        with urllib.request.urlopen(url, timeout=300) as r, open(path, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        print("  tamam:", os.path.getsize(path), "bayt")
    except Exception as e:
        print("  HATA:", e)
with open(os.path.join(BASE, "BITTI.txt"), "w", encoding="utf-8") as f:
    f.write("ok")
if not FILES:
    print("  Dosyalar zaten var. / Files already present.")
if not QUIET:
    print("Bitti. Bu pencere 5 saniye sonra kapanir.")
    import time
    time.sleep(5)
