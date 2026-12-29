#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kervan - Albion piyasa ve uretim asistani
-------------------
Albion Data Client'in yakaladigi market verisini SADECE bu bilgisayarda toplar,
hepsini SQLite veritabanina kaydeder ve tarayicida karsilastirma ekrani gosterir.

Calistirma:  py albion_market.py            (tarayici kendiliginden acilir)
             py albion_market.py --no-browser
Data Client: albiondata-client.exe -i http://127.0.0.1:8090 -p http://127.0.0.1:8090

Sadece Python'un kendi kutuphanelerini kullanir, ek kurulum gerekmez.
"""
import csv
import gzip
import io
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.request
import urllib.error
import subprocess
import webbrowser
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse, urlencode, urljoin
import hashlib
import html
import shutil

KERVAN_VER = "1.42"

# ---------------------------------------------------------------- ayarlar
PORT = 8090
# Data Client fiyatlari oyunun ic biriminde (silver x 10000) gonderir.
# Ekrandaki fiyatlar oyundakinin 10.000 kati ya da 10.000'de biri cikarsa bunu degistir.
PRICE_DIVISOR = 10000
BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "albion_market.db")
ITEMS_PATH = os.path.join(BASE, "items.txt")
ITEMS_URL = "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/formatted/items.txt"
DUMPS = "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/"
ITEMDATA_URL = DUMPS + "items.json"
ITEMDATA_PATH = os.path.join(BASE, "esya_verisi_v7.json")
RAW_DIR = os.path.join(BASE, "oyun_verisi")
BACKUP_DIR = os.path.join(BASE, "yedek")
CLUSTER_CITY = {"0000": "Thetford", "1000": "Lymhurst", "2000": "Bridgewatch", "3004": "Martlock",
                "4000": "Fort Sterling", "3003": "Caerleon", "5000": "Brecilien", "4300": "Arthur's Rest",
                "1012": "Merlyn's Rest", "0008": "Morgana's Rest"}
FESTIVALS = {"events": [], "ts": 0}
BANDIT = {"time": 0, "phase": None, "ts": 0}
EXT = {"want": set(), "last": {}, "hlast": {}, "glast": 0, "region": "europe", "enabled": True, "error": None}
STOK_PATH = os.path.join(BASE, "stok.json")
ITEMDATA = {"items": {}, "ready": False, "error": None}

LOCATIONS = {
    "7": "Thetford", "1002": "Lymhurst", "2004": "Bridgewatch", "3008": "Martlock",
    "4002": "Fort Sterling", "3005": "Caerleon", "3013": "Caerleon", "3003": "Black Market",
    "5003": "Brecilien", "301": "Thetford Portal", "1301": "Lymhurst Portal",
    "2301": "Bridgewatch Portal", "3301": "Martlock Portal", "4301": "Fort Sterling Portal",
    "4300": "Arthur's Rest", "1012": "Merlyn's Rest", "8": "Morgana's Rest",
    # sehrin kendi bolgesi ve bankasi (oyun bazen marketi bu numarayla bildiriyor)
    "0": "Thetford", "6": "Thetford", "1000": "Lymhurst", "1001": "Lymhurst",
    "2000": "Bridgewatch", "2003": "Bridgewatch", "3004": "Martlock", "3007": "Martlock",
    "4000": "Fort Sterling", "4001": "Fort Sterling", "3006": "Caerleon",
    "5000": "Brecilien", "5001": "Brecilien", "5002": "Brecilien",
}
# Portal şehrinin marketi asıl şehirle ortak (aynı emir numaraları iki yerde de görünüyor): piyasa kayıtları asıl şehre yazılır
PORTAL_ASIL = {v: v[:-len(" Portal")] for v in LOCATIONS.values() if v.endswith(" Portal")}
# Açık dünya bölgeleri (ao-bin-dumps world.json): yalnız gösterim için; market kayıtlarındaki yer adları LOCATIONS'tan gelir
ZONES = dict(x.split(":", 1) for x in (
    "0004:Swamp Cross;4206:Tharcal Fissure;4209:Cairn Darg;4210:Gwan Gorge;4215:Malag Crevasse;4216:Creag Morr;"
    "4213:Cairn Camain;4212:Cairn Glascore;4207:Pen Gent;4201:Pen Garn;4203:Crose Gorge;3201:Birken Fell;"
    "3204:Eldon Hill;3203:Lewsdon Hill;3207:Blackthorn Quarry;3206:Haytor;3209:Brent Knoll;3210:Mase Knoll;"
    "3212:Croker Hill;3215:Goffers Knoll;3213:Vixen Tor;2215:Prospector's Hope;2213:Steelhide Meadow;2212:Longmarch Meadow;"
    "2209:Lazygrass Plain;2210:Snapshaft Trough;2207:Drywater Meadow;2206:Parchthroat Plain;2204:Deadvein Gully;2203:Roastcorpse Steppe;"
    "2201:Kindlegrass Steppe;1215:Ferndell;1213:Wyre Forest;1212:Stagbourne;1210:Murkweald;1209:Longtimber Glen;"
    "1207:Birchcopse;1206:Willow Wood;1204:Oakcopse;1203:Rowanwood;1201:Larchroad;4204:Pen Kerrig;"
    "0214:Slimehag;0212:Bonepool Marsh;0211:Spectral Sump;0203:Willowsigh Marsh;0208:Stumprot Swamp;0206:Dusklight Fen;"
    "0209:Dewleaf Fen;0205:Stinkhag;0202:Chillhag;2208:Slowtree Plain;2211:Smoothfloor Cleft;3205:Gutras Hill;"
    "3202:Mardale;0210:Wispwhisper Marsh;0213:Curlew Fen;3211:Saddle Tor;0204:Windripple Fen;4208:Mawar Gorge;"
    "1202:Russerdell;4202:Bryn Gorge;4205:Cairn Gorm;3208:Bowscale Fell;4214:Cairn Fidair;4211:Creag Garr;"
    "0207:Nightcreak Marsh;2214:Fractured Ground;2202:Cracked Earth;1208:Redlake;1211:Yew Wood;1205:Highbole Glen;"
    "1214:Hornbeam Wood;2002:Steppe Cross;3002:Highland Cross;3214:Haldon Tor;3004:Martlock;4000:Fort Sterling;"
    "1006:Forest Cross;4006:Mountain Cross;0000:Thetford;0201:Sleetwater Basin;1000:Lymhurst;0005:Camlann;"
    "2009:Astolat;2000:Bridgewatch;3003:Caerleon;3245:Runnel Sink;1007:Inis Mon;1246:Cedarcopse;"
    "3249:Bellever Tor;4249:Pen Uchaf;2205:Shiftshadow Expanse;3005:Caerleon Market;3006:Bank of Caerleon;0006:Bank of Thetford;"
    "0007:Thetford Market;1001:Bank of Lymhurst;1002:Lymhurst Market;2003:Bank of Bridgewatch;2004:Bridgewatch Market;3007:Bank of Martlock;"
    "3008:Martlock Market;4001:Bank of Fort Sterling;4002:Fort Sterling Market;1008:The Lighthouse;1009:Forgotten Woods;1010:Mountain Fort;"
    "1011:The Cove;2305:Northstrand Dunes;2326:Northstrand Beach;0324:Scuttlesink Mouth;1306:Deepwood Dell;4308:Whitebank Stream;"
    "4309:Whitebank Shore;4311:Whitebank Cross;4326:Whitebank Wall;0307:Meltwater Bog;4305:Whitebank Descent;4338:Whitebank Ridge;"
    "1326:Timberslope Dell;1340:Deepwood Pines;4306:Frostpeak Vista;4324:Frostpeak Ascent;4327:Floatshoal Fissure;4339:Floatshoal Bight;"
    "0325:Meltwater Delta;0338:Meltwater Sump;2307:Skysand Plateau;4307:Everwinter Crossing;4323:Everwinter Plain;4325:Everwinter Gorge;"
    "0353:Scuttlesink Marsh;1305:Brambleshore Hinterlands;3338:Shaleheath Steep;4321:Everwinter Reach;4322:Everwinter Peak;4337:Everwinter Passage;"
    "4340:Everwinter Expanse;4353:Everwinter Incline;0306:Scuttlesink Pools;1325:Timbertop Dale;1338:Timbertop Wood;1353:Timbertop Escarp;"
    "3326:Shaleheath Hills;4310:Everwinter Shores;0305:Wetgrave Bog;0339:Wetgrave Swale;0342:Wetgrave Marsh;1339:Timberslope Grove;"
    "1354:Timberslope Bridge;2306:Swiftsands Plain;2308:Drybasin Riverbed;2339:Swiftsands Basin;2354:Swiftsands Chaparral;3327:Skylake Bridge;"
    "1355:Greenshore Bay;3305:Flatrock Cliffs;0315:Skullmarsh Lower;0343:Skullmarsh Upper;1307:Greenshore Peninsula;1308:Giantweald Dale;"
    "1311:Watchwood Precipice;1315:Watchwood Grove;1328:Giantweald Woods;1329:Watchwood Lakeside;1330:Watchwood Bluffs;1341:Giantweald Edge;"
    "2309:Slakesands Canyon;2341:Drybasin Oasis;2342:Slakesands Mesa;3328:Flatrock Plateau;4315:Munten Rise;4331:Munten Tundra;"
    "4345:Munten Fell;1313:Hightree Steep;1316:Hightree Lake;1317:Hightree Dale;1319:Hightree Strand;1320:Hightree Glade;"
    "1322:Hightree Enclave;1332:Hightree Pass;1335:Hightree Levee;1336:Hightree Cliffs;1345:Hightree Isle;1347:Hightree Hillock;"
    "4332:Glacierbreak Summit;0308:Drownfield Course;0309:Widemoor Shore;0312:Widemoor Pool;0314:Willowshade Wetlands;0316:Widemoor Estuary;"
    "0327:Widemoor Hills;0328:Drownfield Wetland;0330:Widemoor End;0331:Willowshade Pools;0333:Widemoor Woods;0344:Willowshade Hills;"
    "1309:Timberscar Dell;1342:Timberscar Copse;2327:Drytop Riverbed;2328:Drytop Pillars;0310:Drownfield Mire;0313:Drownfield Fen;"
    "0329:Drownfield Slough;0332:Drownfield Rut;0340:Drownfield Quag;0354:Meltwater Channel;0355:Drownfield Sink;1312:Deadpine Forest;"
    "2340:Skysand Ridge;2355:Citadel of Ash;4312:Glacierfall Passage;4317:Whitepeak Ascent;4329:Glacierfall Canyon;4341:Everwinter Gap;"
    "4343:Glacierfall Cross;4344:Glacierfall Valley;4348:Whitepeak Spring;4355:Glacierfall Pass;4357:Whitepeak Tundra;0321:Springsump Basin;"
    "0335:Springsump Wetland;0351:Springsump Melt;1314:Southgrove Escarp;1337:Southgrove Copse;1350:Southgrove Thicket;2315:Dryvein Cross;"
    "2316:Sunstrand Shoal;2317:Sunstrand Delta;2319:Dryvein Plain;2320:Farshore Esker;2334:Dryvein Oasis;2335:Sunstrand Dunes;"
    "2336:Farshore Heath;2348:Sunstrand Quicksands;3317:Battlebrae Peaks;3325:Stonelake Fields;3336:Stonelake Hillock;3358:Stonemouth Southbluff;"
    "4336:Frostspring Passage;4351:Frostspring Volcano;4352:Whitewall Ridge;4359:Whitewall Pass;0311:Runnelvein Slough;0326:Runnelvein Bog;"
    "0341:Runnelvein Sink;1310:Giantweald Copse;1327:Deepwood Gorge;1331:Giantweald Roots;1343:Deepwood Copse;1344:Giantweald Glade;"
    "1356:Eye of the Forest;1357:Eldersleep;3339:Skylake Hinterlands;3353:Thunderrock Draw;4313:Floatshoal Floe;4318:Iceburn Firth;"
    "4319:Flammog Fork;4328:Iceburn Peaks;4330:Flammog Valley;4342:Iceburn Cliffs;4346:Iceburn Tundra;4354:Flammog Desolation;"
    "4356:Glacierfall Fissure;0317:Widemoor Delta;0318:Willowshade Mire;0319:Willowshade Lake;0320:Willowshade Icemarsh;0334:Widemoor Flats;"
    "0345:Willowshade Sink;0348:Widemoor Fen;0350:Twinchannel Narrows;0357:Unhallowed Cloister;1323:Westweald Thicket;1334:Driftwood Glen;"
    "1351:Westweald Shore;2312:Sandmount Strand;2314:Bleachskull Steppe;2318:Sandmount Esker;2321:Sandrift Steppe;2322:Sandrift Prairie;"
    "2323:Sandrift Coast;2324:Sandrift Shore;2325:Farshore Bay;2333:Bleachskull Desert;2337:Sandrift Expanse;2338:Farshore Lagoon;"
    "2349:Sandmount Desert;2350:Sandrift Dunes;2351:Farshore Drylands;2352:Sandrift Fringe;2353:Farshore Cape;2358:Sandmount Ascent;"
    "3309:Braemore Upland;3318:Windgrass Border;3320:Windgrass Gully;3321:Windgrass Rill;3322:Windgrass Precipice;3331:Braemore Lowland;"
    "3333:Windgrass Fields;3334:Windgrass Coast;3346:Highstone Mound;4314:Avalanche Ravine;4316:Frostbite Chasm;4320:Frostseep Ravine;"
    "4335:Frostbite Mountain;4347:Frostseep Crevasse;0322:Longfen Marsh;0323:Mudfoot Sump;0337:Mudfoot Mounds;0352:Longfen Veins;"
    "0359:Deathreach Priory;1324:Greenhollow Vale;1352:Greenhollow Copse;3315:Highstone Plains;3316:Battlebrae Flatland;3319:Highstone Grassland;"
    "3323:Gravemound Brim;3324:Gravemound Hills;3337:Gravemound Slope;3349:Battlebrae Meadow;3350:Windgrass Terrace;3351:Gravemound Knoll;"
    "3352:Gravemound Cliffs;3357:Highstone Loch;3359:Redtree Enclave;0346:Deathwisp Sink;0347:Deathwisp Bog;0349:Sunkenbough Woods;"
    "0356:Black Monastery;0358:Sunkenbough Spring;1318:Rivercopse Crossing;1321:Driftwood Vale;1333:Hightree Borderlands;1346:Rivercopse Curve;"
    "1348:Driftwood Hollow;1349:Rivercopse Path;1358:Darkbough Snag;1359:Rivercopse Fount;2310:Sunfang Ravine;2330:Sunfang Approach;"
    "2331:Parchsand Cliffs;2343:Sunfang Cliffs;2344:Sunfang Wasteland;2356:Wailing Bulwark;2357:Sunfang Dawn;2359:Parchsand Drought;"
    "3306:Murdergulch Cross;3307:Murdergulch Gap;3308:Razorrock Passage;3310:Razorrock Valley;3311:Highstone Meadow;3312:Battlebrae Plain;"
    "3313:Battlebrae Lake;3314:Stonemouth Northbluff;3329:Thunderrock Rapids;3330:Razorrock Ravine;3332:Razorrock Edge;3335:Stonemouth Bay;"
    "3340:Thunderrock Ascent;3341:Thunderrock Upland;3342:Murdergulch Trail;3343:Razorrock Chasm;3344:Razorrock Verge;3345:Razorrock Bank;"
    "3347:Highstone Plateau;3348:Battlebrae Grassland;3354:Murdergulch Divide;3355:Murdergulch Ravine;3356:Razorrock Gulch;4333:Firesink Caldera;"
    "4334:Whitecliff Peak;4349:Firesink Trench;4350:Whitecliff Expanse;4358:Avalanche Incline;0336:Longfen Arms;2311:Thirstwater Steppe;"
    "2313:Dryvein Riverbed;2329:Thirstwater Waste;2332:Dryvein Steppe;2345:Dryvein End;2346:Thirstwater Gully;2347:Dryvein Confluence;"
    "2360:Daemonium Keep;4300:Arthur's Rest;1012:Merlyn's Rest;0008:Morgana's Rest;0215:Murky Fen;0216:Fog Fen;"
    "0217:Drownhorse Basin;0218:Slithertail Marsh;0219:Wanderlure Basin;0220:Falsestep Marsh;0221:Darkground Swamp;0222:Anklesnag Mire;"
    "0223:Dusktree Swamp;1216:Flynsdell;1217:Pinecopse;1218:Deeproot Wood;1220:Aspenwood;1221:Spindlewood;"
    "1222:Owlsong Glen;1223:Nightbloom Forest;2216:Dryfield Meadow;2217:Sandgust Cleft;2218:Longshadow Plain;2219:Flatriver Trough;"
    "2220:Redstone Plain;2221:Flimmerair Steppe;2222:Goldshimmer Plain;3216:Kilmar Tor;3217:Carns Hill;3218:Brons Hill;"
    "3219:Felniks Hill;3220:Adrens Hill;3221:Garrow Fell;3222:Broken Fell;4217:Pen Fenair;4218:Cairn Drain;"
    "4219:Caulder Fissure;4220:Cairn Cloch;4221:Creag Dhor;4222:Creag Meagir;4223:Domhain Chasm;0301:Thetford Portal;"
    "1301:Lymhurst Portal;2301:Bridgewatch Portal;3301:Martlock Portal;4301:Fort Sterling Portal;0302:0302;0303:0303;"
    "0304:0304;1302:1302;1303:1303;1304:1304;2302:2302;2303:2303;"
    "2304:2304;3302:3302;3303:3303;3304:3304;4302:4302;4303:4303;"
    "4304:4304;5000:Brecilien;5001:Brecilien;5002:Brecilien Bank;5003:Brecilien Market;5100:Brecilien Weald;"
    "5101:Brecilien Copse;5102:Brecilien Grove;5103:Brecilien Thicket;3010:3010;"
).split(";") if x)
CITY_ORDER = ["Thetford", "Fort Sterling", "Lymhurst", "Bridgewatch", "Martlock",
              "Caerleon", "Brecilien", "Black Market"]

ITEM_NAMES = {}      # "T4_BAG" -> "Adept's Bag"
INDEX_TO_ID = {}     # 1234 -> "T4_BAG"  (market gecmisi icin)

CAPTURES = deque(maxlen=60)   # son yakalamalar
RAW_LAST = deque(maxlen=3)    # son ham veriler (hata ayiklama)
STATS = {"posts": 0, "unknown": 0, "errors": 0, "last_post": 0, "gold": None, "gold_ts": 0}

db_lock = threading.Lock()
SERVER = None
conn = sqlite3.connect(DB_PATH, check_same_thread=False)


# ---------------------------------------------------------------- veritabani
def fix_unknown_locations():
    """Eskiden 'Konum 3004' gibi kaydedilen sehir bolgelerini sehir adina cevir."""
    try:
        with db_lock:
            for t in ("orders", "price_log", "histories", "ext_prices", "ext_hist"):
                for (loc,) in conn.execute("SELECT DISTINCT location FROM %s WHERE location LIKE 'Konum %%'" % t).fetchall():
                    name = loc_name(loc[6:])
                    if not name.startswith("Konum"):
                        conn.execute("UPDATE OR IGNORE %s SET location=? WHERE location=?" % t, (name, loc))
                        conn.execute("DELETE FROM %s WHERE location=?" % t, (loc,))
            conn.commit()
    except Exception as e:
        log_error("konum-duzelt", e)


def portal_birlestir():
    """Eskiden 'X Portal' adıyla yazılmış piyasa kayıtlarını asıl şehre taşı. Aynı kayıt iki yerde de varsa:
    açık veri fiyatında taze olan taraf, satış geçmişinde daha dolu olan kalır. Defter ve savaş kayıtlarına dokunmaz."""
    with db_lock:
        try:
            for portal, sehir in PORTAL_ASIL.items():
                for t in ("orders", "price_log"):
                    conn.execute("UPDATE %s SET location=? WHERE location=?" % t, (sehir, portal))
                conn.execute("""INSERT INTO histories SELECT item, ?, quality, timescale, ts, amount, silver
                    FROM histories WHERE location=?
                    ON CONFLICT(item, location, quality, timescale, ts) DO UPDATE SET amount=excluded.amount, silver=excluded.silver
                        WHERE excluded.amount > histories.amount""", (sehir, portal))
                ext_yaz([(i, q, sehir, s, st, b, bt, f) for i, q, s, st, b, bt, f in conn.execute(
                    "SELECT item, quality, sell, sell_ts, buy, buy_ts, fetched FROM ext_prices WHERE location=?", (portal,)).fetchall()],
                        eskiyle=True)
                conn.execute("""INSERT INTO ext_hist SELECT item, quality, ?, day, count, avg FROM ext_hist WHERE location=?
                    ON CONFLICT(item, quality, location, day) DO UPDATE SET count=excluded.count, avg=excluded.avg
                        WHERE excluded.count > ext_hist.count""", (sehir, portal))
                for t in ("histories", "ext_prices", "ext_hist"):
                    conn.execute("DELETE FROM %s WHERE location=?" % t, (portal,))
            conn.commit()
        except Exception as e:
            conn.rollback()
            log_error("portal-birlestir", e)


def ext_yaz(rows, eskiyle=False):
    """Açık veri fiyatlarını yaz (db_lock içinde çağrılır). Portal satırı asıl şehirle birleşir: satış ve alış için ayrı ayrı taze olan kalır.
    eskiyle=True: veritabanındaki satırla da karşılaştır (yoksa yeni çekilen veri eskisinin yerine geçer)."""
    son = {}
    for i, q, loc, s, st, b, bt, f in rows:
        k = (i, q, PORTAL_ASIL.get(loc, loc))
        e = son.get(k)
        if e is None and eskiyle:
            e = conn.execute("SELECT sell, sell_ts, buy, buy_ts, fetched FROM ext_prices WHERE item=? AND quality=? AND location=?", k).fetchone()
        if e:
            if not s or (e[0] and (e[1] or 0) >= (st or 0)):
                s, st = e[0], e[1]
            if not b or (e[2] and (e[3] or 0) >= (bt or 0)):
                b, bt = e[2], e[3]
            f = max(f or 0, e[4] or 0)
        son[k] = (s, st, b, bt, f)
    conn.executemany("INSERT OR REPLACE INTO ext_prices VALUES(?,?,?,?,?,?,?,?)", [k + v for k, v in son.items()])


def init_db():
    with db_lock:
        conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY, item TEXT, quality INT, location TEXT, location_raw TEXT,
            type TEXT, price REAL, amount INT, expires_ts INT,
            first_seen INT, last_seen INT, gone INT DEFAULT 0);
        CREATE INDEX IF NOT EXISTS ix_orders_grp ON orders(item, quality, location, type);
        CREATE INDEX IF NOT EXISTS ix_orders_seen ON orders(last_seen);
        CREATE TABLE IF NOT EXISTS price_log(
            ts INT, item TEXT, quality INT, location TEXT, type TEXT,
            best REAL, best_amount INT, n_orders INT);
        CREATE INDEX IF NOT EXISTS ix_plog ON price_log(item, quality, ts);
        CREATE TABLE IF NOT EXISTS histories(
            item TEXT, location TEXT, quality INT, timescale INT, ts INT,
            amount INT, silver REAL, PRIMARY KEY(item, location, quality, timescale, ts));
        CREATE TABLE IF NOT EXISTS gold(ts INT PRIMARY KEY, price REAL);
        CREATE TABLE IF NOT EXISTS ext_prices(
            item TEXT, quality INT, location TEXT, sell REAL, sell_ts INT, buy REAL, buy_ts INT, fetched INT,
            PRIMARY KEY(item, quality, location));
        CREATE TABLE IF NOT EXISTS ext_hist(
            item TEXT, quality INT, location TEXT, day INT, count INT, avg REAL,
            PRIMARY KEY(item, quality, location, day));
        CREATE TABLE IF NOT EXISTS fights(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INT, name TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS est(item TEXT PRIMARY KEY, v REAL, ts INT);
        CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, start INT, end INT, note TEXT);
        CREATE TABLE IF NOT EXISTS ledger(
            id INTEGER PRIMARY KEY AUTOINCREMENT, mail_id INT UNIQUE, ts INT, kind TEXT,
            item TEXT, quality INT, location TEXT, amount INT, price REAL, note TEXT);
        CREATE TABLE IF NOT EXISTS posta(id INTEGER PRIMARY KEY, typ TEXT, loc TEXT, ts INT);
        """)
        conn.commit()


# ---------------------------------------------------------------- yardimcilar
def json_yaz(path, obj, **kw):
    """JSON dosyasını yarım kalmayacak biçimde yaz: önce geçici dosya, sonra tek adımda yer değiştir.
    (Yazma sırasında kapanma ya da disk hatası eski dosyayı bozmaz.)"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, **kw)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def low(d):
    return {str(k).lower(): v for k, v in d.items()} if isinstance(d, dict) else {}


def to_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return default


def loc_name(raw):
    s = str(raw).strip() if raw is not None else ""
    if not s or s.lower() == "none":
        return "?"
    base, suffix = (s.split("-", 1) + [""])[:2] if "-" in s else (s, "")
    key = base.lstrip("0") or "0"
    name = LOCATIONS.get(key)
    if name is None and s.startswith("@"):
        kind = s.strip("@").split("@")[0].upper()
        return {"ISLAND": "Ada", "HIDEOUT": "Sığınak (hideout)", "MISTS": "Mists", "MISTSDUNGEON": "Mists",
                "PLAYERISLAND": "Ada", "GUILDISLAND": "Lonca adası"}.get(kind, kind.title())
    if name is None:
        return "Konum " + s
    return name + (" (" + suffix + ")" if suffix else "")


def market_loc(raw):
    """Piyasa kaydının yeri: portal şehri asıl şehir sayılır."""
    ad = loc_name(raw)
    return PORTAL_ASIL.get(ad, ad)


def zone_name(ad):
    """'Konum 3325' -> 'Stonelake Fields'. Bilinmeyen numara olduğu gibi kalır."""
    if isinstance(ad, str) and ad.startswith("Konum "):
        return ZONES.get(ad[6:].strip().lstrip("0") or "0", ad)
    return ad


def parse_expires(v):
    if not v:
        return 0
    s = str(v).strip().replace("Z", "+00:00")
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return 0


def ticks_to_unix(t):
    t = to_int(t)
    if t > 10**15:  # C# ticks
        return (t - 621355968000000000) // 10000000
    return t


def display_name(item):
    m = re.match(r"T(\d)_", item)
    ench = item.split("@", 1)[1] if "@" in item else "0"
    name = ITEM_NAMES.get(item) or ITEM_NAMES.get(item.split("@")[0]) or item
    return ("T%s.%s %s" % (m.group(1), ench, name)) if m else name


def load_items():
    if not os.path.exists(ITEMS_PATH):
        return 0
    names, idx = {}, {}
    rx = re.compile(r"^\s*(\d+):\s*(\S+)\s*(?::\s*(.*?))?\s*$")
    with open(ITEMS_PATH, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = rx.match(line)
            if not m:
                continue
            i, iid, nm = int(m.group(1)), m.group(2), (m.group(3) or "").strip()
            idx[i] = iid
            if nm:
                names[iid] = nm
    ITEM_NAMES.clear(); ITEM_NAMES.update(names)
    INDEX_TO_ID.clear(); INDEX_TO_ID.update(idx)
    return len(names)


def items_background():
    if not os.path.exists(ITEMS_PATH):
        try:
            print("Esya isim listesi indiriliyor (bir kerelik)...")
            with urllib.request.urlopen(ITEMS_URL, timeout=30) as r:
                data = r.read()
            with open(ITEMS_PATH, "wb") as f:
                f.write(data)
        except Exception as e:  # internet yoksa sadece kodlar gorunur
            print("Esya isimleri indirilemedi (%s). Esyalar kod olarak gorunecek." % e)
            return
    n = load_items()
    print("Esya isimleri yuklendi: %d" % n)


# ---------------------------------------------------------------- oyunun esya verisi (agirlik, tarif)
def _arr(x):
    return x if isinstance(x, list) else ([x] if x else [])


def _mid(name, ench):
    ench = to_int(ench)
    return name + ("@%d" % ench if ench > 0 else "")


_TRADE_TOKEN = re.compile(r"^T1_FACTION_[A-Z]+_TOKEN_1$")  # sehir kalpleri: markette alinip satilir


def _recipe(reqs, food=False):
    """Jetonsuz ilk tarif; yoksa sadece markette satilan sehir kalbi (yemekte Avalon enerjisi) iceren tarif.
    {'a': adet, 'f': focus, 's': silver, 'in': [[id, adet, geri_donmez], ...]}"""
    reqs = _arr(reqs)
    ok = lambda r, allow: _arr(r.get("craftresource")) and all(
        "TOKEN" not in x.get("@uniquename", "") or (allow and (_TRADE_TOKEN.match(x.get("@uniquename", ""))
                                                                 or (food and x.get("@uniquename") == "QUESTITEM_TOKEN_AVALON")))
        for x in _arr(r.get("craftresource")))
    pick = [r for r in reqs if ok(r, False)] or [r for r in reqs if ok(r, True)]
    for r in pick[:1]:
        res = _arr(r.get("craftresource"))
        return {"a": to_int(r.get("@amountcrafted"), 1) or 1, "f": to_int(r.get("@craftingfocus")),
                "s": to_int(r.get("@silver")),
                "in": [[_mid(x["@uniquename"], x.get("@enchantmentlevel")), to_int(x.get("@count"), 1),
                        1 if str(x.get("@maxreturnamount", "")) == "0" else 0] for x in res]}
    return None


def _loot_avg(loot, name):
    for it in _arr((loot.get(name) or {}).get("Item")):
        if float(it.get("@chance") or 0) >= 1:
            a = str(it.get("@amount") or "1").split("-")
            lo, hi = float(a[0]), float(a[-1])
            return it.get("@type"), (lo + hi) / 2
    return None, 0


def build_itemdata(raw, loot=None, mods=None, formatted=None):
    items, farm, journals = {}, {"plants": {}, "animals": {}}, {}
    loot_by = {}
    if loot:
        for x in _arr(((loot.get("LootDefinition") or {}).get("Lootlist"))):
            loot_by[x.get("@name")] = x
    for key, lst in raw.get("items", {}).items():
        if key.startswith("@") or key == "shopcategories":
            continue
        for it in _arr(lst):
            if not isinstance(it, dict) or "@uniquename" not in it:
                continue
            base = it["@uniquename"]
            mid = _mid(base, it.get("@enchantmentlevel"))
            cat = it.get("@craftingcategory", "")
            if not cat and it.get("@shopcategory") == "capes" and not base.startswith("UNIQUE_"):
                cat = "cape"  # sehir ve fraksiyon pelerinleri pelerin grubunda
            d = {"w": float(it.get("@weight") or 0), "c": cat,
                 "s": [it.get("@shopcategory", ""), it.get("@shopsubcategory1", ""), it.get("@shopsubcategory2", "")]}
            if it.get("@itemvalue") is not None:
                d["v"] = float(it["@itemvalue"])
            if it.get("@destinyandjournalcraftfamefactor"):
                d["jf"] = float(it["@destinyandjournalcraftfamefactor"])
            if it.get("@nutrition"):
                d["nu"] = float(it["@nutrition"])
            rc = _recipe(it.get("craftingrequirements"), cat == "food")
            if rc:
                d["f"] = rc["f"]
                d["r"] = rc
            items[mid] = d
            for en in _arr((it.get("enchantments") or {}).get("enchantment")):
                lvl = to_int(en.get("@enchantmentlevel"))
                if lvl <= 0:
                    continue
                e = {k: v for k, v in d.items() if k not in ("r", "f")}
                rc = _recipe(en.get("craftingrequirements"), cat == "food")
                if rc:
                    e["f"] = rc["f"]
                    e["r"] = rc
                # yükseltme malzemesi (.1 rün, .2 ruh, .3 kalıntı); yemek ve iksirdeki sos/özüt yolu alınmaz, .4'te yükseltme yok
                for u in _arr((en.get("upgraderequirements") or {}).get("upgraderesource"))[:1]:
                    if re.match(r"^T\d_(RUNE|SOUL|RELIC)$", u.get("@uniquename", "")) and to_int(u.get("@count")) > 0:
                        e["u"] = [u["@uniquename"], to_int(u.get("@count"))]
                items[base + "@%d" % lvl] = e
            # ciftlik
            if key == "farmableitem":
                hv = it.get("harvest")
                if hv:
                    crop, avg = _loot_avg(loot_by, hv.get("@lootlist"))
                    seed = hv.get("seed") or {}
                    farm["plants"][base] = {"crop": crop, "avg": avg, "grow": to_int(hv.get("@growtime")),
                                            "seed": float(seed.get("@chance") or 0),
                                            "bonus": float(it.get("@activefarmbonus") or 0)}
                gi = it.get("grownitem")
                if gi:
                    food = ((it.get("consumption") or {}).get("food") or {})
                    acc = food.get("acceptedfood") or {}
                    farm["animals"][base] = {"grown": gi.get("@uniquename"), "grow": to_int(gi.get("@growtime")),
                                             "off": float((gi.get("offspring") or {}).get("@chance") or 0),
                                             "bonus": float(it.get("@activefarmbonus") or 0),
                                             "nutr": float(food.get("@nutritionmax") or 0),
                                             "fav": acc.get("@favorite"), "favb": float(acc.get("@favoritebonus") or 0)}
                pr = (it.get("products") or {}).get("product")
                if pr and isinstance(pr, dict):
                    prod, avg = _loot_avg(loot_by, pr.get("@lootlist"))
                    food = ((it.get("consumption") or {}).get("food") or {})
                    farm["animals"].setdefault("_products", {})[base] = {
                        "prod": prod, "avg": avg, "time": to_int(pr.get("@productiontime")),
                        "nutr": float(food.get("@nutritionmax") or 0),
                        "fav": (food.get("acceptedfood") or {}).get("@favorite"),
                        "favb": float((food.get("acceptedfood") or {}).get("@favoritebonus") or 0)}
            # journal
            if key == "journalitem":
                cf = ((it.get("famefillingmissions") or {}).get("craftitemfame"))
                if cf:
                    for v in _arr(cf.get("validitem")):
                        journals[v.get("@id")] = {"j": base, "fame": float(cf.get("@value") or 0),
                                                  "max": float(it.get("@maxfame") or 0)}
    # kesim (grown -> et) tarifleri zaten "r" icinde: T6_MEAT r.in = [[T6_FARM_SHEEP_GROWN,1,1]]
    bonus = {}
    if mods:
        for loc in _arr((mods.get("craftingmodifiers") or {}).get("craftinglocation")):
            city = CLUSTER_CITY.get(str(loc.get("@clusterid")))
            if not city:
                continue
            bonus[city] = {"ref": float((loc.get("refiningbonus") or {}).get("@value") or 0) * 100,
                           "craft": float((loc.get("craftingbonus") or {}).get("@value") or 0) * 100,
                           "mods": {m.get("@name"): float(m.get("@value") or 0) * 100
                                    for m in _arr(loc.get("craftingmodifier"))}}
    tr, en = {}, {}
    if formatted:
        for x in formatted:
            ln = x.get("LocalizedNames") or {}
            u = x.get("UniqueName")
            if not u:
                continue
            if ln.get("TR-TR"):
                tr[u] = ln["TR-TR"]
            if ln.get("EN-US"):
                en[u] = ln["EN-US"]
    return {"items": items, "farm": farm, "journals": journals, "bonus": bonus, "tr": tr, "en": en, "v": 5}


def _fetch_json(name, url):
    """Once oyun_verisi klasorune bak, yoksa indir."""
    path = os.path.join(RAW_DIR, name)
    fresh = os.path.exists(path) and time.time() - os.path.getmtime(path) < 14 * 86400
    if not fresh:
        os.makedirs(RAW_DIR, exist_ok=True)
        print("Indiriliyor: %s" % name)
        with urllib.request.urlopen(url, timeout=300) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def itemdata_background():
    try:
        fresh = os.path.exists(ITEMDATA_PATH) and time.time() - os.path.getmtime(ITEMDATA_PATH) < 14 * 86400
        if not fresh:
            print("Oyunun esya verisi hazirlaniyor (tarifler, agirliklar, bonuslar, Turkce isimler)...")
            raw = _fetch_json("items.json", ITEMDATA_URL)
            loot = mods = formatted = None
            try:
                loot = _fetch_json("loot.json", DUMPS + "loot.json")
            except Exception as e:
                print("loot.json alinamadi:", e)
            try:
                mods = _fetch_json("craftingmodifiers.json", DUMPS + "craftingmodifiers.json")
            except Exception as e:
                print("craftingmodifiers.json alinamadi:", e)
            try:
                formatted = _fetch_json("items_formatted.json", DUMPS + "formatted/items.json")
            except Exception as e:
                print("Turkce isimler alinamadi:", e)
            data = build_itemdata(raw, loot, mods, formatted)
            with open(ITEMDATA_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        with open(ITEMDATA_PATH, encoding="utf-8") as f:
            data = json.load(f)
        ITEMDATA.update(data)
        ITEMDATA["ready"] = True
        print("Esya verisi hazir: %d esya, %d Turkce isim" % (len(data["items"]), len(data.get("tr", {}))))
    except Exception as e:
        ITEMDATA["error"] = str(e)
        print("Esya verisi alinamadi (%s). Bazi hesaplar eksik kalir." % e)


# ---------------------------------------------------------------- veri alma
def handle_payload(path, body):
    STATS["posts"] += 1
    STATS["last_post"] = int(time.time())
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    text = body.decode("utf-8", errors="replace")
    RAW_LAST.appendleft({"ts": int(time.time()), "path": path, "body": text[:4000]})
    data = json.loads(text)
    d = low(data)
    p = path.lower()
    if "orders" in d:
        return ingest_orders(d["orders"] or [])
    if isinstance(data, list) and "marketorder" in p:
        return ingest_orders(data)
    if "prices" in d and "timestamps" in d:
        return ingest_gold(d)
    if "markethistories" in d:
        return ingest_history(d)
    if "notificationtype" in d:
        return ingest_notification(d)
    if "events" in d:
        FESTIVALS["events"] = [low(e) for e in (d.get("events") or [])]
        FESTIVALS["ts"] = int(time.time())
        try:
            with open(os.path.join(BASE, "etkinlikler.json"), "w", encoding="utf-8") as f:
                json.dump(FESTIVALS, f)
        except OSError:
            pass
        return len(FESTIVALS["events"])
    if "eventtime" in d and "phase" in d:  # Bandit Assault
        BANDIT["time"] = ticks_to_unix(d.get("eventtime"))
        BANDIT["phase"] = d.get("phase")
        BANDIT["ts"] = int(time.time())
        return 1
    if "zoneid" in d and "buildingtype" in d:  # harita bina bilgisi (kullanılmıyor)
        return 0
    STATS["unknown"] += 1
    with open(os.path.join(BASE, "bilinmeyen_veri.log"), "a", encoding="utf-8") as f:
        f.write("%s %s %s\n" % (datetime.now().isoformat(timespec="seconds"), path, text[:2000]))
    return 0


def clean(lst, typ, key=lambda x: x[0]):
    """Sacma emirleri at: satista medyanin 10 kati ustu, alista onda biri alti."""
    if len(lst) < 3:
        return lst
    ps = sorted(key(x) for x in lst)
    med = ps[len(ps) // 2]
    if med <= 0:
        return lst
    if typ == "offer":  # cok ucuz satis gercek bir firsat olabilir, sadece ust ucu at
        return [x for x in lst if key(x) <= med * 10]
    return [x for x in lst if med / 10 <= key(x) <= med * 10]


def ingest_orders(orders, sayfa=True):
    now = int(time.time())
    groups = {}
    rows = []
    for o in orders:
        lo = low(o)
        oid = to_int(lo.get("id"), None)
        item = str(lo.get("itemtypeid") or lo.get("itemid") or "")
        if oid is None or not item:
            continue
        ench = to_int(lo.get("enchantmentlevel"))
        if ench > 0 and "@" not in item:
            item += "@%d" % ench
        quality = to_int(lo.get("qualitylevel"), 1) or 1
        raw_loc = lo.get("locationid")
        loc = market_loc(raw_loc)
        price = to_int(lo.get("unitpricesilver")) / PRICE_DIVISOR
        amount = to_int(lo.get("amount"))
        typ = str(lo.get("auctiontype") or "").lower()
        typ = "offer" if typ.startswith("offer") else ("request" if typ.startswith("request") else typ)
        rows.append((oid, item, quality, loc, str(raw_loc), typ, price, amount,
                     parse_expires(lo.get("expires")), now, now))
        g = groups.setdefault((item, quality, loc, typ), [])
        g.append((price, amount))
    if not rows:
        return 0
    with db_lock:
        yid = {x[0] for x in rows}
        benim = not sayfa or any(yid <= b for b in BENIM_LISTE)   # kendi emir listem market sayfası değildir: rakipleri gizleme
        gizlenen, kayit = [], []
        conn.executemany("""
            INSERT INTO orders(id,item,quality,location,location_raw,type,price,amount,expires_ts,first_seen,last_seen,gone)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,0)
            ON CONFLICT(id) DO UPDATE SET price=excluded.price, amount=excluded.amount,
                expires_ts=excluded.expires_ts, last_seen=excluded.last_seen,
                location=excluded.location, gone=0""", rows)
        for (item, q, loc, typ), lst in groups.items():
            if benim:
                continue
            lst = clean(lst, typ) or lst
            prices = [p for p, _ in lst]
            # Market ucuzdan pahaliya (alis emirlerinde tersine) siralar. Sayfada gorunmeyen,
            # sayfadakinden daha iyi fiyatli eski emir artik yok demektir (satilmis/iptal).
            # Sayfa fiyata gore sirali geldigi icin sayfanin fiyat araligindaki (en kotu fiyat haric)
            # ama bu bakista gorunmeyen eski emirler de artik yok demektir.
            if typ == "offer":
                best, edge = min(prices), max(prices)
                kosul = "item=? AND quality=? AND location=? AND type='offer' AND gone=0 AND price<? AND last_seen<?"
                deg = (item, q, loc, edge if edge > best else best, now - 120)
            else:
                best, edge = max(prices), min(prices)
                kosul = "item=? AND quality=? AND location=? AND type='request' AND gone=0 AND price>? AND last_seen<?"
                deg = (item, q, loc, edge if edge < best else best, now - 120)
            gizlenen += [x[0] for x in conn.execute("SELECT id FROM orders WHERE " + kosul, deg)]
            conn.execute("UPDATE orders SET gone=1 WHERE " + kosul, deg)
            best_amt = sum(a for p, a in lst if p == best)
            kayit.append(conn.execute("INSERT INTO price_log VALUES(?,?,?,?,?,?,?,?)",
                                      (now, item, q, loc, typ, best, best_amt, len(lst))).lastrowid)
        if not benim:
            SON_YUKLER.append((yid, gizlenen, kayit))
        conn.commit()
    locs = sorted({k[2] for k in groups})
    items = sorted({display_name(k[0]) for k in groups})
    CAPTURES.appendleft({"ts": now, "locs": locs, "n": len(rows),
                         "items": items[:6], "more": max(0, len(items) - 6)})
    print("[%s] %s: %d emir - %s%s" % (datetime.now().strftime("%H:%M:%S"), ", ".join(locs),
          len(rows), ", ".join(items[:3]), " ..." if len(items) > 3 else ""))
    return len(rows)


def ingest_notification(d):
    """Dolan satis emri postasi (oyunda posta acilinca gelir). Fiyat zaten silver."""
    if str(d.get("notificationtype", "")).lower() != "salesnotification":
        return 0
    n = low(d.get("notification") or {})
    item = str(n.get("itemtypeid") or "")
    amount = to_int(n.get("amount"))
    price = float(n.get("unitpricesilver") or 0)
    if not item or amount <= 0:
        return 0
    with db_lock:
        cur = conn.execute("""INSERT OR IGNORE INTO ledger(mail_id, ts, kind, item, quality, location, amount, price, note)
            VALUES(?,?,?,?,?,?,?,?,?)""", (to_int(n.get("id"), None), int(time.time()), "sell", item, 0,
                                          loc_name(n.get("locationid")), amount, price, "posta"))
        conn.commit()
    if not cur.rowcount:
        return 0
    print("[%s] Satis kaydedildi: %d x %s @ %s" % (datetime.now().strftime("%H:%M:%S"), amount, display_name(item), price))
    return 1



# ---------------------------------------------------------------- posta okuyucu (client gunlugunden)
# Client 0.1.61 posta listesini tanimadigi icin ("Mail Info is not valid") satislari kendisi gondermiyor.
# Client -debug ile calisinca her paketi albiondata-client.log'a yaziyor; postalari oradan okuyoruz.
CLIENT_LOG = os.path.join(BASE, "albiondata-client.log")
MAILINFO = {}
MAILPEND = {}
MAILSTAT = {"read": 0, "added": 0, "pos": 0, "error": None}
STATS["mail"] = MAILSTAT
_RE_IDS = re.compile(r" 3:\[([\d ]+)\]")
_RE_LOCS = re.compile(r" 7:\[(.*?)\] 8:")
_RE_TYPES = re.compile(r" 11:\[(.*?)\] 12:")
_RE_TIMES = re.compile(r" 12:\[([\d ]+)\]")
_RE_READ = re.compile(r'opReadMail - 0:(\d+) 1:"([^"]*)"')


def _mail_loc(x):
    x = str(x or "").strip('"')
    if "BLACK_MARKET" in x:
        return "Black Market"
    if x.isdigit():
        return loc_name(str(int(x)))
    return x


def _posta_bilgi(mid):
    """Posta listesi oturumda bir kez gelir; Kervan sonradan açıldıysa kayıtlı bilgiyi kullan."""
    with db_lock:
        r = conn.execute("SELECT typ, loc, ts FROM posta WHERE id=?", (mid,)).fetchone()
    return tuple(r) if r else None


def _mail_save(mid, body):
    info = MAILINFO.get(mid) or _posta_bilgi(mid)
    if not info:
        MAILPEND[mid] = body
        return 0
    typ, loc, ts = info
    if "SELLORDER_FINISHED" in typ:
        kind = "sell"
    elif "BUYORDER_FINISHED" in typ:
        kind = "buy"
    else:
        return 0
    parts = body.split("|")
    if len(parts) < 4:
        return 0
    amount, item = to_int(parts[0]), parts[1]
    total = to_int(parts[2]) / 10000.0
    price = total / amount if amount else to_int(parts[3]) / 10000.0
    if not item or amount <= 0:
        return 0
    with db_lock:
        cur = conn.execute("""INSERT OR IGNORE INTO ledger(mail_id, ts, kind, item, quality, location, amount, price, note)
            VALUES(?,?,?,?,?,?,?,?,?)""", (mid, ts or int(time.time()), kind, item, 0, loc, amount, price, "posta"))
        conn.commit()
    if cur.rowcount:
        MAILSTAT["added"] += 1
        print("[%s] %s kaydedildi: %d x %s @ %s (%s)" % (datetime.now().strftime("%H:%M:%S"),
              "Satis" if kind == "sell" else "Alis", amount, display_name(item), round(price), loc))
        return 1
    return 0


def _mail_line(line):
    if "opGetMailInfos - 0" in line:
        a, b, c, d = _RE_IDS.search(line), _RE_LOCS.search(line), _RE_TYPES.search(line), _RE_TIMES.search(line)
        if not (a and b and c):
            return
        ids = [int(x) for x in a.group(1).split()]
        locs = re.findall(r'"([^"]*)"', b.group(1))
        types = re.findall(r'"([^"]*)"', c.group(1))
        times = [int(x) for x in d.group(1).split()] if d else []
        yeni = []
        for i, mid in enumerate(ids):
            MAILINFO[mid] = (types[i] if i < len(types) else "",
                             _mail_loc(locs[i]) if i < len(locs) else "",
                             ticks_to_unix(times[i]) if i < len(times) else 0)
            if "ORDER_FINISHED" in MAILINFO[mid][0]:
                yeni.append((mid,) + MAILINFO[mid])
            if mid in MAILPEND:
                _mail_save(mid, MAILPEND.pop(mid))
        if yeni:
            with db_lock:
                conn.executemany("INSERT OR IGNORE INTO posta(id, typ, loc, ts) VALUES(?,?,?,?)", yeni)
                conn.commit()
    elif "opReadMail - 0:" in line:
        m = _RE_READ.search(line)
        if m:
            MAILSTAT["read"] += 1
            _mail_save(int(m.group(1)), m.group(2))



# ---------------------------------------------------------------- markette anında alım-satım
# Oyun bunun için posta göndermez. İstekte emrin numarası ve adet var; hangi alanın adet olduğuna güvenilmez:
# kayıt ancak hemen ardından gelen silver değişimi emrin fiyatı × adet ile birebir tutuyorsa yazılır.
ANLIK = {"para": None, "bekle": []}
ANLIK_ALIS, ANLIK_SURE = "opAuctionBuyOffer", 15


def anlik_ilgili(raw):
    return b"]evUpdateMoney" in raw or (b"OperationRequest" in raw and (b"]opAuctionBuyOffer" in raw or b"]opAuctionSell" in raw))


def anlik_satir(line):
    m = _RE_EVNAME.search(line)
    if not m:
        return
    p, ts = _params(line), _log_ts(line)
    if m.group(1) != "evUpdateMoney":
        s = {to_int(v) for k, v in p.items() if k < 250 and re.fullmatch(r"\d+", str(v))}
        with db_lock:
            for oid in s:
                r = conn.execute("SELECT item, quality, location, price, amount, type FROM orders WHERE id=?", (oid,)).fetchone() if oid > 1000 else None
                alis = m.group(1) == ANLIK_ALIS
                if r and r[5] == ("offer" if alis else "request"):
                    ANLIK["bekle"].append((ts, oid, alis, r, sorted(a for a in s if a != oid and 0 < a <= max(1, r[4])) or [1]))
        return
    if COMBAT["me_id"] is None or p.get(0) != COMBAT["me_id"]:
        return
    v = _num(p.get(1), None)
    if v is None:
        return
    v, eski = v / 10000.0, ANLIK["para"]
    ANLIK["para"] = v
    ANLIK["bekle"] = [b for b in ANLIK["bekle"] if abs(ts - b[0]) <= ANLIK_SURE]
    if eski is None:
        return
    for b in ANLIK["bekle"]:
        _, oid, alis, r, adetler = b
        for a in adetler:
            for carpan in ((-1.0,) if alis else (0.96, 0.92)):
                if abs((v - eski) - a * r[3] * carpan) <= max(1.0, a * 0.5):
                    ANLIK["bekle"].remove(b)
                    kim = -int(hashlib.md5(("%s|%s|%s" % (ts, oid, a)).encode()).hexdigest()[:14], 16)
                    with db_lock:
                        conn.execute("""INSERT OR IGNORE INTO ledger(mail_id, ts, kind, item, quality, location, amount, price, note)
                            VALUES(?,?,?,?,?,?,?,?,?)""", (kim, ts, "buy" if alis else "sell", r[0], r[1], r[2], a, r[3], "anında"))
                        conn.commit()
                    return


# ---------------------------------------------------------------- savas: DPS, iyilestirme, fame, loot (client gunlugunden)
_RE_PARAM = re.compile(r'(\d+):(\[\]byte\(len=\d+\) \S+|"(?:[^"\\]|\\.)*"|\[[^\]]*\]|\{[^}]*\}|\S+)')
_RE_EVNAME = re.compile(r"\[\d+\]((?:ev|op)[A-Za-z]+) - ")
_RE_LOGTS = re.compile(r"\[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)")
COMBAT_KEYS = (b"evHealthUpdate", b"GrabbedLoot", b"evTakeSilver", b"evNewCharacter", b"opJoin - 0", b"Fame", b"Party",
               b"evDied", b"evUpdateMoney", b"evCharacterEquipmentChanged", b"evCraftItemFinished", b"Harvest",
               b"Might", b"Favor", b"ReSpec", b"Respec", b"Currency", b"FactionPoint", b"Fishing",
               b"EstimatedMarketValueUpdate", b"evCastSpell", b"evEnergyUpdate", b"evDuelStarted")
SAMPLES_PATH = os.path.join(BASE, "olay_ornekleri.log")
ENC_GAP = 15          # varsayılan: bu kadar saniye savaş olmazsa karşılaşma biter (Savaş sayfasından değişir)
ACT_GAP = 5           # iki vuruş arası bundan uzunsa aradaki süre "savaşta" sayılmaz
COMBAT = {"me_id": None, "me": None, "chars": {}, "guild": {}, "start": int(time.time()), "players": {},
          "fame": 0.0, "fame_total": None, "silver": 0.0, "loot": [], "samples": {}, "party": set(), "live": False,
          "deaths": [], "tl": {}, "enc": None, "encs": deque(maxlen=100), "money0": None, "money": None,
          "autosave": False, "fame_ts": [], "eq": {}, "hp": {}, "fsrc": {}, "last": {}, "kills": 0, "fame_log": [],
          "might": None, "favor": None, "respec": 0.0, "inc": {}, "recaps": deque(maxlen=60), "duel": None,
          # parti: üyeler oyunun kimlik numarasıyla (guid) tutulur; pn = guid -> ad, pid = parti no, ptam = tam liste görüldü mü
          # ft = oturumdaki ortak savaş süresi (sn), ft_last = son vuruş/iyileştirme zamanı
          "ft": 0, "ft_last": 0,
          "pg": set(), "pn": {}, "pid": None, "ptam": False, "me_g": None, "log_ts": 0}
PARTI_BAYAT = 30 * 60   # günlükteki son olay bundan eskiyse oradan okunan parti geçersiz sayılır
SESSION_PATH = os.path.join(BASE, "savas_oturum.json")
RECAP_SEC = 15        # ölüm özeti: ölmeden önceki bu kadar saniye
SKIP_SPELL = ("MOUNT", "DYNAMIC_EVENT", "PORTAL_", "UNIQUE_AVATAR", "SILVERBAG", "LOOTBAG", "PASSIVE_", "EMOTE",
              "VANITY", "HALFMOUNTED", "TRACKING", "GATHER", "FISHING", "RESPAWN", "TELEPORT", "REVIVE_SICKNESS",
              "_REMOVE", "REBIRTH")
ITEM_INDEX = {}
SPELLS = []           # skill index -> uniquename (oyunun spells.xml sırası)


def load_item_index():
    try:
        with open(os.path.join(RAW_DIR, "items_formatted.json"), encoding="utf-8") as f:
            for x in json.load(f):
                if x.get("Index") and x.get("UniqueName"):
                    ITEM_INDEX[int(x["Index"])] = x["UniqueName"]
    except (OSError, ValueError):
        pass


def spells_background():
    """Skill adları için oyunun spells.xml dosyası (bir kez indirilir, 14 günde bir yenilenir)."""
    try:
        import xml.etree.ElementTree as ET
        path = os.path.join(RAW_DIR, "spells.xml")
        fresh = os.path.exists(path) and time.time() - os.path.getmtime(path) < 14 * 86400
        if not fresh:
            os.makedirs(RAW_DIR, exist_ok=True)
            with urllib.request.urlopen(DUMPS + "spells.xml", timeout=300) as r:
                data = r.read()
            with open(path, "wb") as f:
                f.write(data)
        root = ET.parse(path).getroot()
        out = []
        for el in root:
            if el.tag in ("passivespell", "activespell", "togglespell"):
                out.append(el.get("uniquename") or "")
        SPELLS[:] = out
    except Exception as e:
        print("Skill listesi alinamadi:", e)


def spell_name(idx):
    try:
        i = int(idx)
    except (TypeError, ValueError):
        return "?"
    if i < 0:
        return "Normal saldırı / etki"
    if i < len(SPELLS) and SPELLS[i]:
        n = SPELLS[i]
        for pre in ("PASSIVE_", "ACTIVE_"):
            if n.startswith(pre):
                n = n[len(pre):]
        return n.replace("_", " ").title()
    return "#%d" % i


def _params(line):
    i = line.find(" - ")
    out = {}
    for k, v in _RE_PARAM.findall(line[i + 3:] if i >= 0 else line):
        if v.startswith('"'):
            v = v[1:-1]
        elif v.startswith("[") and not v.startswith("[]byte"):
            v = [x.strip('"') for x in re.findall(r'"[^"]*"|\S+', v[1:-1])]
        out[int(k)] = v
    return out


def _num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _sample(name, line):
    n = COMBAT["samples"].get(name, 0)
    if n >= 40:
        return
    COMBAT["samples"][name] = n + 1
    try:
        with open(SAMPLES_PATH, "a", encoding="utf-8") as f:
            f.write(line[:1500] + "\n")
    except OSError:
        pass


def _blank():
    return {"dmg": 0.0, "heal": 0.0, "eheal": 0.0, "over": 0.0, "taken": 0.0, "first": 0, "last": 0, "hits": 0, "act": 0,
            "deaths": 0, "kills": 0, "sp": {}, "hsp": {}, "big": 0.0, "bigsp": None, "b5": 0.0, "b10": 0.0,
            "win": deque(), "tgt": {}, "typ": {}, "casts": {}, "mana": 0.0, "cons": {}, "src": {}, "insp": {},
            "hin": {}, "ncast": 0}


def _pl(name):
    p = COMBAT["players"].get(name)
    if not p:
        p = COMBAT["players"][name] = _blank()
    return p


def _active(p, ts):
    """Sadece savaşta geçen süre: iki olay arası ACT_GAP'ten kısaysa aradaki süre eklenir."""
    if p["last"] and 0 <= ts - p["last"] <= ACT_GAP:
        p["act"] += ts - p["last"]
    elif not p["last"] or ts != p["last"]:
        p["act"] += 1
    p["first"] = p["first"] or ts
    p["last"] = ts


FT_GAP = 15           # ortak savaş saati: iki olay arası bundan uzunsa ara savaş sayılmaz


def _saat(ts):
    """Herkesin DPS'i aynı süreye bölünsün: ekranda savaş olan saniyeleri bir kez say."""
    son = COMBAT["ft_last"]
    if son and ts <= son:
        return
    COMBAT["ft"] += ts - son if son and ts - son <= FT_GAP else 1
    COMBAT["ft_last"] = ts


DIS = "Parti dışı oyuncular"   # sen ve partin dışındaki oyuncular adsız tek satırda toplanır


def _birlestir(L, izin, n=8):
    """[[ad, sayı]] listesinde parti dışı adları tek satırda topla. '@12' = parti dışı hedef, '#12' = yaratık."""
    t = {}
    for ad, v in L or []:
        a = ad if ad in izin or ad == "Yaratık" or str(ad).startswith("#") else DIS
        t[a] = t.get(a, 0) + v
    return sorted(([a, round(v)] for a, v in t.items()), key=lambda z: -z[1])[:n]


def _duzelt(k, sure, izin=None):
    """Eski kayıt (karşılaşma ya da kaydedilmiş savaş): DPS'i ortak süreyle yeniden hesapla, parti dışındakileri çıkar."""
    sure = max(sure, 1)
    k["players"] = ps = [x for x in k.get("players") or [] if x.get("me") or x.get("party")]
    izin = {x.get("name") for x in ps} | set(izin or ())
    for x in ps:
        x["dps"] = round((x.get("dmg") or 0) / sure, 1)
        x["hps"] = round((x.get("heal") or 0) / sure, 1)
        for a in ("tgt", "src", "hin"):
            if x.get(a):
                x[a] = _birlestir(x[a], izin)
    ad = lambda n: n if not n or n in izin or n in ("Yaratık", "?") else DIS
    ol = []
    for d in k.get("deaths") or []:
        if d.get("victim") in izin or d.get("killer") in izin:
            for a, g in (("victim", "vguild"), ("killer", "kguild")):
                if ad(d.get(a)) != d.get(a):
                    d[a], d[g] = DIS, ""
            ol.append(d)
    k["deaths"] = ol
    k["recaps"] = [_recap_gizle(y, ad) for y in k.get("recaps") or [] if y.get("victim") in izin]
    if str(k.get("label") or "").startswith("Düello: ") and k["label"][8:] not in izin:
        k["label"] = "Düello"
    return k


def _recap_gizle(y, ad):
    y["killer"] = ad(y.get("killer"))
    y["hits"] = [[h[0], ad(h[1])] + list(h[2:]) for h in y.get("hits") or []]
    t = {}
    for n, v in y.get("by") or []:
        t[ad(n)] = t.get(ad(n), 0) + v
    y["by"] = sorted(([n, v] for n, v in t.items()), key=lambda z: -z[1])
    return y


def _ours(name):
    return bool(name) and (name == COMBAT["me"] or name in COMBAT["party"])


def _enc_close(force_ts=None):
    e = COMBAT["enc"]
    if not e:
        return
    COMBAT["enc"] = None
    dur = max(e["last"] - e["start"], 1)
    tot = sum(p["dmg"] for p in e["players"].values())
    if tot <= 0 or dur < 3:
        return
    ps = [x for x in _ps_out(e["players"], True, dur) if x["dmg"] > 0 or x["heal"] > 0]
    ps.sort(key=lambda x: -x["dmg"])
    enc = {"start": e["start"], "end": e["last"], "dur": dur, "players": ps, "deaths": e["deaths"],
           "fame": round(COMBAT["fame"] - e["fame0"]), "silver": round(COMBAT["silver"] - e["silver0"]),
           "label": e.get("label", ""), "zone": e.get("zone", ""),
           "recaps": [r for r in COMBAT["recaps"] if e["start"] <= r["ts"] <= e["last"] + 2]}
    COMBAT["encs"].appendleft(enc)
    if COMBAT["autosave"] and any(p["me"] or p["party"] for p in ps):
        try:
            snap = {"me": COMBAT["me"], "start": e["start"], "now": e["last"], "players": ps, "fame": enc["fame"],
                    "silver": enc["silver"], "loot": [l for l in COMBAT["loot"] if e["start"] <= l["ts"] <= e["last"] + 5],
                    "party": sorted(COMBAT["party"]), "deaths": e["deaths"], "auto": True,
                    "label": enc["label"], "zone": enc["zone"], "recaps": enc["recaps"]}
            name = (enc["label"] or ("Otomatik" + (" · " + enc["zone"] if enc["zone"] else ""))) + " " + \
                datetime.fromtimestamp(e["start"]).strftime("%H:%M")
            with db_lock:
                conn.execute("INSERT INTO fights(ts, name, data) VALUES(?,?,?)", (int(time.time()), name, json.dumps(snap)))
                conn.commit()
        except Exception as ex:
            log_error("autosave", ex)


def _enc_touch(ts):
    e = COMBAT["enc"]
    if e and ts - e["last"] > _gap():
        _enc_close()
        e = None
    if not e:
        du = COMBAT.get("duel")
        label = ("Düello: " + du["opp"] if _ours(du["opp"]) else "Düello") if du and ts - du["ts"] <= 120 else ""
        zone = MAILSTAT.get("loc") if "MAILSTAT" in globals() else None
        e = COMBAT["enc"] = {"start": ts, "last": ts, "players": {}, "deaths": [], "fame0": COMBAT["fame"],
                             "silver0": COMBAT["silver"], "label": label, "zone": zone or ""}
    e["last"] = max(e["last"], ts)
    return e


def _encp(e, name):
    p = e["players"].get(name)
    if not p:
        p = e["players"][name] = _blank()
    return p


def _health(target, delta, causer, spell, ts, newhp=None, etype=None):
    chars, me = COMBAT["chars"], COMBAT["me_id"]
    cname = COMBAT["me"] if causer == me else chars.get(causer)
    tname = COMBAT["me"] if target == me else chars.get(target)
    vuran, vurulan = _ours(cname), _ours(tname)   # yalnız sen ve partin ölçülür
    mine = vuran or vurulan
    if mine:
        COMBAT["last"]["fight"] = ts
    e = _enc_touch(ts) if mine else None
    sp = str(spell if spell not in (None, "") else -1)
    prev = COMBAT["hp"].get(target)
    if newhp is not None:
        COMBAT["hp"][target] = newhp
        if len(COMBAT["hp"]) > 5000:
            COMBAT["hp"].clear()
    if delta < 0:
        dmg = -delta
        if vuran and causer != target:
            _saat(ts)
            typ = {"1": "fiz", "2": "buyu"}.get(str(etype), "diger")
            for p in ([_pl(cname)] + ([_encp(e, cname)] if e else [])):
                p["dmg"] += dmg
                p["hits"] += 1
                p["sp"][sp] = p["sp"].get(sp, 0) + dmg
                p["typ"][typ] = p["typ"].get(typ, 0) + dmg
                tk = tname if vurulan else ("@%s" if tname else "#%s") % target
                p["tgt"][tk] = p["tgt"].get(tk, 0) + dmg
                if len(p["tgt"]) > 300:
                    for k in sorted(p["tgt"], key=p["tgt"].get)[:100]:
                        p["tgt"].pop(k, None)
                if dmg > p["big"]:
                    p["big"], p["bigsp"] = dmg, sp
                w = p["win"]
                w.append((ts, dmg))
                while w and ts - w[0][0] >= 10:
                    w.popleft()
                s10 = sum(x[1] for x in w)
                s5 = sum(x[1] for x in w if ts - x[0] < 5)
                p["b10"] = max(p["b10"], s10)
                p["b5"] = max(p["b5"], s5)
                if newhp is not None and newhp <= 0 and (prev is None or prev > 0):
                    p["kills"] += 1
                _active(p, ts)
            if newhp is not None and newhp <= 0 and (prev is None or prev > 0) and vuran:
                COMBAT["kills"] += 1
            b = ts - ts % 5
            row = COMBAT["tl"].setdefault(b, {})
            row[cname] = row.get(cname, 0) + dmg
            if len(COMBAT["tl"]) > 1500:
                for k in sorted(COMBAT["tl"])[:300]:
                    COMBAT["tl"].pop(k, None)
        if vurulan and cname != tname:
            who = cname if vuran else DIS if cname else "Yaratık"
            for p in ([_pl(tname)] + ([_encp(e, tname)] if e else [])):
                p["taken"] += dmg
                p["src"][who] = p["src"].get(who, 0) + dmg
                p["insp"][sp] = p["insp"].get(sp, 0) + dmg
                if len(p["src"]) > 200:
                    for k in sorted(p["src"], key=p["src"].get)[:80]:
                        p["src"].pop(k, None)
            _recap_add(tname, ts, who, sp, -dmg, newhp)
            if newhp is not None and newhp <= 0 and (prev is None or prev > 0):
                _recap_close(tname, ts, who)
    elif delta > 0 and cname:
        eff = delta
        if prev is not None and newhp is not None:
            eff = max(0.0, min(delta, newhp - prev))
        if vuran:
            _saat(ts)
        for p in ([_pl(cname)] + ([_encp(e, cname)] if e else [])) if vuran else []:
            p["heal"] += delta
            p["eheal"] += eff
            p["over"] += delta - eff
            p["hsp"][sp] = p["hsp"].get(sp, 0) + delta
            _active(p, ts)
        if vurulan and eff > 0:
            kim = cname if vuran else DIS
            for p in ([_pl(tname)] + ([_encp(e, tname)] if e else [])):
                p["hin"][kim] = p["hin"].get(kim, 0) + eff
            _recap_add(tname, ts, kim, sp, eff, newhp)


def _recap_add(name, ts, who, sp, amt, hp):
    q = COMBAT["inc"].setdefault(name, deque(maxlen=120))
    q.append((ts, who, sp, round(amt), None if hp is None else round(hp)))
    while q and ts - q[0][0] > RECAP_SEC:
        q.popleft()


def _recap_close(name, ts, killer):
    q = COMBAT["inc"].get(name)
    if not q:
        return
    last = COMBAT["recaps"][0] if COMBAT["recaps"] else None
    if last and last["victim"] == name and ts - last["ts"] <= 3:
        return
    hits = [[t, w, spell_name(s), _spname(s), a, h] for t, w, s, a, h in q if ts - t <= RECAP_SEC]
    dmg = {}
    for t, w, s, a, h in q:
        if a < 0:
            dmg[w] = dmg.get(w, 0) - a
    COMBAT["recaps"].appendleft({"ts": ts, "victim": name, "killer": killer, "hits": hits[-40:],
                                 "by": sorted(([k, round(v)] for k, v in dmg.items()), key=lambda z: -z[1])[:6],
                                 "taken": round(sum(dmg.values())),
                                 "healed": round(sum(a for _, _, _, a, _ in q if a > 0))})
    q.clear()


def _spell_kind(idx):
    """skill / iksir-yemek / yoksay"""
    u = _spname(idx) or ""
    if not u:
        return "skill"
    if any(k in u for k in SKIP_SPELL):
        return None
    if "POTION" in u or "FOOD" in u or "MEAL" in u or "FISHSAUCE" in u:
        return "cons"
    return "skill"


def _cast(caster, spell, ts):
    name = COMBAT["me"] if caster == COMBAT["me_id"] else COMBAT["chars"].get(caster)
    if not _ours(name):
        return
    kind = _spell_kind(spell)
    if not kind:
        return
    sp = str(spell)
    e = COMBAT["enc"]
    e = e if e and ts - e["last"] <= _gap() else None
    for p in ([_pl(name)] + ([_encp(e, name)] if e else [])):
        if kind == "cons":
            p["cons"][sp] = p["cons"].get(sp, 0) + 1
        else:
            p["casts"][sp] = p["casts"].get(sp, 0) + 1
            p["ncast"] += 1
            p["cfirst"] = p.get("cfirst") or ts
            p["clast"] = ts


def _energy(target, delta, causer):
    if delta >= 0 or target != causer:
        return
    name = COMBAT["me"] if target == COMBAT["me_id"] else COMBAT["chars"].get(target)
    if not _ours(name):
        return
    e = COMBAT["enc"]
    for p in ([_pl(name)] + ([_encp(e, name)] if e else [])):
        p["mana"] += -delta


def _est_update(p, line):
    """Oyunun 'Est. Market Value' değerleri (eşya numarası listesi + değer x10000)."""
    ids, vals = p.get(0), p.get(1)
    if not isinstance(ids, list) or not isinstance(vals, list):
        return
    tm = _RE_LOGTS.search(line)
    ts = int(datetime.fromisoformat(tm.group(1)).timestamp()) if tm else int(time.time())
    rows = []
    for i, v in zip(ids, vals):
        u = ITEM_INDEX.get(int(_num(i, -1)))
        val = _num(v, None)
        if u and val and val > 0:
            rows.append((u, val / 10000.0, ts))
    if rows:
        with db_lock:
            conn.executemany("INSERT INTO est(item, v, ts) VALUES(?,?,?) ON CONFLICT(item) DO UPDATE SET v=excluded.v, ts=excluded.ts "
                             "WHERE excluded.ts >= est.ts", rows)
            conn.commit()


def api_est():
    with db_lock:
        rows = conn.execute("SELECT item, v, ts FROM est").fetchall()
    return {"rows": {i: [round(v, 2), t] for i, v, t in rows}}


def _hex_ac(t, n):
    """Data Client'ın kısalttığı bayt dizisini açar: 'XX×N' son baytın N kez tekrarıdır. N'nin kaç haneli olduğu
    yazıda belli değil; toplam uzunluk n'yi tutturan ayrım seçilir. Açılamazsa None."""
    def ac(i, out):
        while i < len(t):
            if t[i] != "×":
                if not re.match(r"[0-9a-f]{2}", t[i:i + 2]):
                    return None
                out = out + [t[i:i + 2]]
                i += 2
                continue
            k = i + 1
            while k < len(t) and t[k].isdigit():
                k += 1
                tekrar = int(t[i + 1:k])
                if not out or len(out) + tekrar - 1 > n:
                    break
                r = ac(k, out + [out[-1]] * (tekrar - 1))
                if r is not None:
                    return r
            return None
        return out if len(out) == n else None
    r = ac(0, [])
    return "".join(r) if r is not None else None


def _guidler(v):
    """'[]byte(len=48) e99d…' alanındaki 16 baytlık oyuncu kimlikleri."""
    m = re.match(r"\[\]byte\(len=(\d+)\) (\S+)$", v) if isinstance(v, str) else None
    n = int(m.group(1)) if m else 0
    if not n or n % 16:
        return []
    h = _hex_ac(m.group(2), n) or ""
    return [h[i:i + 32] for i in range(0, len(h), 32)]


def _party_guncelle():
    """Adı bilinen üyelerden parti adlarını yeniden kur (sen hariç)."""
    ad = {COMBAT["pn"][g] for g in COMBAT["pg"] if g in COMBAT["pn"]}
    ad.discard(COMBAT["me"])
    COMBAT["party"] = ad


def _party_bos(pid=None):
    COMBAT.update({"pg": set(), "pid": pid, "ptam": False})
    _party_guncelle()


def _party_bayat():
    if time.time() - COMBAT["log_ts"] > PARTI_BAYAT:
        _party_bos()


def _party_event(name, p):
    """Oyun, ayrılanları ve aynı haritadakileri adla değil kimlik numarasıyla (guid) bildirir."""
    pid = p.get(0)
    if name == "evPartyJoined":
        g, ad = _guidler(p.get(8)), p.get(9)
        if isinstance(ad, list) and len(g) == len(ad):
            COMBAT["pn"].update({k: v for k, v in zip(g, ad) if v})
        elif isinstance(ad, list):   # kimlikler okunamadı: adları anahtar yap
            g = ["ad:" + x for x in ad if x]
            COMBAT["pn"].update({k: k[3:] for k in g})
        if g:
            COMBAT.update({"pg": set(g), "pid": pid, "ptam": True})
    elif name == "evPartyChangedOrder":
        g = _guidler(p.get(1))
        if g:
            COMBAT.update({"pg": set(g), "pid": pid, "ptam": True})
    elif name == "evPartyPlayerJoined":
        if COMBAT["pid"] not in (None, pid):
            _party_bos()
        COMBAT["pid"] = pid
        ad = p.get(2)
        g = (_guidler(p.get(1)) or ["ad:%s" % ad if ad else None])[0]
        if g:
            COMBAT["pg"].add(g)
            if ad:
                COMBAT["pn"][g] = ad
    elif name == "evPartyPlayerLeft":
        # iki parti birleşirken eski partinin "ayrıldı" olayları yeni partiye katıldıktan sonra gelebilir
        if COMBAT["pid"] in (None, pid):
            for g in _guidler(p.get(1)):
                if g == COMBAT["me_g"] or (COMBAT["me"] and COMBAT["pn"].get(g) == COMBAT["me"]):
                    _party_bos()
                    return
                COMBAT["pg"].discard(g)
                COMBAT["pg"].discard("ad:%s" % COMBAT["pn"].get(g))
    elif name == "evPartyDisbanded":
        if COMBAT["pid"] in (None, p.get(1)):
            _party_bos()
    elif name == "evPartyOnClusterPartyJoined":
        # her harita girişinde, aynı haritadaki parti üyeleri: Kervan parti kurulduktan sonra açıldıysa liste buradan tamamlanır
        g = _guidler(p.get(0))
        if len(g) > 1:
            COMBAT["pg"].update(g)
    elif name == "evPartyReadyCheckUpdate" and not COMBAT["ptam"]:
        g = _guidler(p.get(2))       # bütün parti
        if len(g) > 1:
            COMBAT["pg"].update(g)
            COMBAT["ptam"] = True
    _party_guncelle()


def combat_line(line, live):
    m = _RE_EVNAME.search(line)
    if not m:
        return
    if live:
        OYUN["son_olay"] = time.time()
    name = m.group(1)
    p = _params(line)
    tl = _RE_LOGTS.search(line)
    if tl:
        COMBAT["log_ts"] = int(datetime.fromisoformat(tl.group(1)).timestamp())
    if name == "opJoin":
        if COMBAT["me"] and p.get(2) and p.get(2) != COMBAT["me"]:
            _party_bos()             # başka karaktere geçildi
        COMBAT["me_id"], COMBAT["me"] = p.get(0), p.get(2)
        COMBAT["me_g"] = (_guidler(p.get(1)) or [None])[0]
        _party_guncelle()
        _ben_guncelle(p.get(2), p.get(58), p.get(79))
        return
    if name == "evNewCharacter":
        if p.get(0) and p.get(1):
            COMBAT["chars"][p[0]] = p[1]
            for g in _guidler(p.get(7))[:1]:
                if COMBAT["pn"].get(g) != p[1]:
                    COMBAT["pn"][g] = p[1]
                    if g in COMBAT["pg"]:
                        _party_guncelle()
            if p.get(8):
                COMBAT["guild"][p[1]] = p[8]
            eq = p.get(40)
            if isinstance(eq, list) and len(eq) >= 2:
                COMBAT["eq"][p[1]] = [ITEM_INDEX.get(int(_num(x, 0))) if _num(x, 0) > 0 else None for x in eq]
        return
    if "Party" in name:
        _sample(name, line)
        _party_event(name, p)
        return
    if name == "evEstimatedMarketValueUpdate":
        _est_update(p, line)
        return
    if not live:
        return
    tm = _RE_LOGTS.search(line)
    ts = int(datetime.fromisoformat(tm.group(1)).timestamp()) if tm else int(time.time())
    rs, ds = COMBAT.get("reset_ts"), COMBAT.get("dps_reset_ts")
    if rs and ts <= int(rs) and (name in DPS_OLAYLARI or name in ("evDied", "evTakeSilver", "evOtherGrabbedLoot", "evGrabbedLoot")
                                 or "Fame" in name or "Respec" in name or "ReSpec" in name):
        if "Fame" in name:   # toplam fame taban değeri güncel kalsın; aradaki fark sonradan sayaca "geri dolmasın"
            tot = _num(p.get(1), None)
            if tot is not None and tot > 0:
                COMBAT["fame_total"] = tot
        return   # oturum sıfırlamasından önceki olay: sayaçlara eklenmez
    if ds and ts <= int(ds) and name in DPS_OLAYLARI:
        return   # DPS sıfırlamasından önceki vuruş/büyü: DPS'e eklenmez
    if name == "evHealthUpdate":
        _health(p.get(0), _num(p.get(2)), p.get(6), p.get(7), ts, _num(p.get(3), 0.0), p.get(4))
    elif name == "evHealthUpdates":
        ds, cs, ss, hs = p.get(2) or [], p.get(6) or [], p.get(7) or [], p.get(3) or []
        ty = p.get(4) or ""
        tys = re.findall(r"..", ty.split(" ")[-1]) if isinstance(ty, str) and "byte" in ty else []
        for i, d in enumerate(ds):
            _health(p.get(0), _num(d), cs[i] if i < len(cs) else None, ss[i] if i < len(ss) else None, ts,
                    _num(hs[i], 0.0) if i < len(hs) else None, str(int(tys[i], 16)) if i < len(tys) and re.match(r"^[0-9a-f]{2}$", tys[i]) else None)
    elif name == "evCastSpell":
        # alan 6 = oyuncunun tuş basış sırası; 0 ise skill'in yan etkisidir (basış değil)
        if p.get(0) is not None and p.get(3) is not None and p.get(6) not in (None, "0"):
            _cast(p.get(0), p.get(3), ts)
    elif name == "evEnergyUpdate":
        _energy(p.get(0), _num(p.get(2)), p.get(5))
    elif name == "evDuelStarted":
        me = COMBAT["me_id"]
        if me in (p.get(0), p.get(1)):
            other = p.get(1) if p.get(0) == me else p.get(0)
            COMBAT["duel"] = {"opp": COMBAT["chars"].get(other, "?"), "ts": ts}
    elif name == "evCharacterEquipmentChanged":
        who = COMBAT["me"] if p.get(0) == COMBAT["me_id"] else COMBAT["chars"].get(p.get(0))
        if who and isinstance(p.get(2), list):
            COMBAT["eq"][who] = [ITEM_INDEX.get(int(_num(x, 0))) if _num(x, 0) > 0 else None for x in p[2]]
    elif name == "evCraftItemFinished":
        COMBAT["last"]["craft"] = ts
    elif "Harvest" in name or "Fishing" in name:
        COMBAT["last"]["gather"] = ts
        _sample(name, line)
    elif any(k in name for k in ("Might", "Favor", "ReSpec", "Respec", "Currency", "FactionPoint")):
        _sample(name, line)
        if "Respec" in name or "ReSpec" in name:
            g = _num(p.get(2), None)
            if g is not None and g > 0:
                COMBAT["respec"] += g / 10000.0
    elif name == "evDied":
        victim, vg, killer, kg = p.get(2) or "?", p.get(3) or "", p.get(10) or "", p.get(11) or ""
        o, v = _ours(killer), _ours(victim)
        d = {"ts": ts, "victim": victim if v else DIS, "vguild": vg if v else "",
             "killer": "" if killer in ("", victim) else killer if o else DIS, "kguild": kg if o else ""}
        if v or o:
            COMBAT["deaths"].append(d)
            del COMBAT["deaths"][:-300]
            if v:
                _pl(victim)["deaths"] += 1
            if o and d["killer"]:
                _pl(killer)["kills"] += 1
            if v:
                _recap_close(victim, ts, d["killer"] or "?")
            e = COMBAT["enc"]
            if e and ts - e["last"] <= _gap():
                e["deaths"].append(d)
                if v:
                    _encp(e, victim)["deaths"] += 1
    elif name == "evUpdateMoney":
        if p.get(0) == COMBAT["me_id"]:
            v = _num(p.get(1), None)
            if v is not None:
                v /= 10000.0
                if COMBAT["money0"] is None:
                    COMBAT["money0"] = v
                COMBAT["money"] = v
    elif name == "evTakeSilver":
        if p.get(0) == COMBAT["me_id"]:
            COMBAT["silver"] += _num(p.get(3)) / 10000.0
    elif name in ("evOtherGrabbedLoot", "evGrabbedLoot"):
        _sample(name + ("_esya" if p.get(3) != "true" else "_silver"), line)
        who = p.get(2) or (COMBAT["me"] if name == "evGrabbedLoot" else "?")
        if p.get(3) == "true":
            COMBAT["loot"].append({"ts": ts, "who": who, "item": "SILVER", "qty": _num(p.get(5)) / 10000.0,
                                   "mine": who == COMBAT["me"]})
        else:
            idx = int(_num(p.get(4), -1))
            COMBAT["loot"].append({"ts": ts, "who": who, "item": ITEM_INDEX.get(idx, "#%d" % idx), "qty": _num(p.get(5), 1),
                                   "mine": who == COMBAT["me"]})
        del COMBAT["loot"][:-2000]
    elif "Fame" in name:
        _sample(name, line)
        gain = _num(p.get(2), None)
        tot = _num(p.get(1), None)
        if gain is not None and gain > 0:
            g = gain / 10000.0
            COMBAT["fame"] += g
            L = COMBAT["last"]
            src = "savas" if ts - L.get("fight", 0) <= 15 else "craft" if ts - L.get("craft", 0) <= 15 else \
                "toplama" if ts - L.get("gather", 0) <= 15 else "diger"
            COMBAT["fsrc"][src] = COMBAT["fsrc"].get(src, 0) + g
            b = ts - ts % 60
            fl = COMBAT["fame_log"]
            if fl and fl[-1][0] == b:
                fl[-1][1] += g
            else:
                fl.append([b, g])
                del fl[:-600]
        elif tot is not None and tot > 0 and COMBAT["fame_total"] is not None and tot >= COMBAT["fame_total"]:
            COMBAT["fame"] += (tot - COMBAT["fame_total"]) / 10000.0
        if tot is not None and tot > 0:
            COMBAT["fame_total"] = tot


def _role(eq):
    w = (eq or [None])[0] or ""
    o = (eq or [None, None])[1] or "" if eq and len(eq) > 1 else ""
    if any(k in w for k in ("HOLYSTAFF", "NATURESTAFF", "_2H_DIVINESTAFF", "_MAIN_HOLYSTAFF")):
        return "heal"
    if "SHIELD" in o or any(k in w for k in ("_MACE", "_HAMMER", "_2H_RAM")):
        return "tank"
    return "dps" if w else ""


def _spname(k):
    try:
        i = int(k)
    except (TypeError, ValueError):
        return None
    return SPELLS[i] if 0 <= i < len(SPELLS) else None


def _ps_out(players, with_spells=False, sure=None):
    """sure = herkes için ortak savaş süresi (sn). Kişinin kendi vuruş süresine (act) bölmek, az vuranı üstte gösteriyordu.
    Listede yalnız sen ve partin vardır (başkası hiç kaydedilmez); partiden sonradan ayrılan da o oturumda kalır."""
    ps = []
    for n, p in players.items():
        d = max(sure or p["act"], 1)
        eq = COMBAT["eq"].get(n)
        x = {"name": n, "guild": COMBAT["guild"].get(n, "") or ((BEN.get("guild") or "") if n == COMBAT["me"] else ""), "me": n == COMBAT["me"], "party": n != COMBAT["me"],
             "dmg": round(p["dmg"]), "heal": round(p["heal"]), "eheal": round(p.get("eheal", 0)), "over": round(p.get("over", 0)),
             "taken": round(p["taken"]), "dps": round(p["dmg"] / d, 1), "hps": round(p["heal"] / d, 1), "dur": max(p["act"], 1),
             "last": p["last"], "span": max(p["last"] - p["first"], 1) if p["first"] else 0, "hits": p["hits"],
             "deaths": p["deaths"], "kills": p["kills"], "big": round(p.get("big", 0)), "b5": round(p.get("b5", 0)),
             "b10": round(p.get("b10", 0)), "tgtn": len(p.get("tgt", {})), "eq": eq, "role": _role(eq),
             "bigsp": spell_name(p.get("bigsp")) if p.get("bigsp") is not None else None,
             "ncast": p.get("ncast", 0), "cpm": round(p.get("ncast", 0) / (max(p["act"], (p.get("clast") or 0) - (p.get("cfirst") or 0) + 1, 20) / 60.0), 1)
             if p.get("ncast") else 0,
             "mana": round(p.get("mana", 0)), "ncons": sum(p.get("cons", {}).values())}
        if with_spells:
            x["sp"] = sorted(([spell_name(k), round(v), _spname(k)] for k, v in p["sp"].items()), key=lambda z: -z[1])[:15]
            x["hsp"] = sorted(([spell_name(k), round(v), _spname(k)] for k, v in p["hsp"].items()), key=lambda z: -z[1])[:10]
            x["typ"] = {k: round(v) for k, v in p.get("typ", {}).items()}
            izin = set(players) | COMBAT["party"]
            x["tgt"] = _birlestir(p.get("tgt", {}).items(), izin)
            x["casts"] = sorted(([spell_name(k), v, _spname(k)] for k, v in p.get("casts", {}).items()), key=lambda z: -z[1])[:12]
            x["cons"] = sorted(([spell_name(k), v, _spname(k)] for k, v in p.get("cons", {}).items()), key=lambda z: -z[1])[:8]
            x["src"] = _birlestir(p.get("src", {}).items(), izin)
            x["insp"] = sorted(([spell_name(k), round(v), _spname(k)] for k, v in p.get("insp", {}).items()), key=lambda z: -z[1])[:8]
            x["hin"] = _birlestir(p.get("hin", {}).items(), izin, 6)
        ps.append(x)
    ps.sort(key=lambda x: -x["dmg"])
    return ps


def api_savas():
    now = int(time.time())
    e = COMBAT["enc"]
    if e and now - e["last"] > _gap():
        _enc_close()
    # partideki herkes (20 kişiye kadar) listede olsun: henüz vurmamış ya da uzaktaki üye 0 hasarla görünür
    oyn = dict(COMBAT["players"])
    if COMBAT["party"]:
        for n in COMBAT["party"] | ({COMBAT["me"]} if COMBAT["me"] else set()):
            oyn.setdefault(n, _blank())
    ps = _ps_out(oyn, True, COMBAT["ft"])
    keep = {p["name"] for p in ps[:8]} | {p["name"] for p in ps if p["me"] or p["party"]}
    tl = [[b, {n: round(v) for n, v in row.items() if n in keep}] for b, row in sorted(COMBAT["tl"].items()) if b >= COMBAT["start"]]
    cur = None
    if COMBAT["enc"]:
        ce = COMBAT["enc"]
        csure = max(ce["last"] - ce["start"], 1)
        cur = {"start": ce["start"], "end": ce["last"], "dur": csure, "players": _ps_out(ce["players"], False, csure)}
    m0, m1 = COMBAT["money0"], COMBAT["money"]
    return {"me": COMBAT["me"], "start": COMBAT["start"], "dps_start": max(COMBAT.get("dps_start") or 0, COMBAT["start"]), "now": now, "ft": COMBAT["ft"], "players": ps, "fame": round(COMBAT["fame"]),
            "silver": round(COMBAT["silver"]), "loot": COMBAT["loot"][-500:], "party": sorted(COMBAT["party"]),
            "party_adsiz": sum(1 for g in COMBAT["pg"] if g not in COMBAT["pn"] and g != COMBAT["me_g"]),
            "deaths": COMBAT["deaths"][-100:], "tl": tl[-720:], "encs": list(COMBAT["encs"])[:40], "enc": cur,
            "wallet": (round(m1 - m0) if m0 is not None and m1 is not None else None), "autosave": COMBAT["autosave"],
            "samples": COMBAT["samples"], "spells": len(SPELLS), "fsrc": {k: round(v) for k, v in COMBAT["fsrc"].items()},
            "fame_log": [x for x in COMBAT["fame_log"] if x[0] >= COMBAT["start"] - 60], "kills": COMBAT["kills"],
            "respec": round(COMBAT["respec"]), "my_eq": COMBAT["eq"].get(COMBAT["me"]),
            "recaps": [r for r in COMBAT["recaps"] if r["ts"] >= COMBAT["start"]][:30],
            "duel": COMBAT.get("duel"), "zone": MAILSTAT.get("loc"), "gap": _gap()}


def savas_save(body):
    """Su anki sayaclari bir bolum olarak kaydet (istege bagli: sonra sifirla)."""
    data = json.loads(body.decode("utf-8") or "{}")
    snap = api_savas()
    snap["loot"] = [l for l in snap["loot"] if l["ts"] >= snap["start"]]
    for k in ("samples", "tl", "encs", "enc", "spells", "fame_log", "duel"):
        snap.pop(k, None)
    for k in ("lootValue", "myLoot", "kind", "tier", "repair", "cons"):
        if data.get(k) is not None:
            snap[k] = data.get(k)
    name = (data.get("name") or "").strip()[:60]
    with db_lock:
        if not name:
            n = conn.execute("SELECT COUNT(*) FROM fights").fetchone()[0] + 1
            name = "Bolum %d" % n
        conn.execute("INSERT INTO fights(ts, name, data) VALUES(?,?,?)", (int(time.time()), name, json.dumps(snap)))
        conn.commit()
    if data.get("reset"):
        savas_reset()
    return {"ok": True, "name": name}


def api_fights():
    with db_lock:
        rows = conn.execute("SELECT id, ts, name, data FROM fights ORDER BY id DESC LIMIT 300").fetchall()
    out = []
    for i, t, n, d in rows:
        f = json.loads(d)
        # 1.35 öncesi kayıtlar kişinin kendi süresine bölünmüştü: gösterirken ortak süreyle düzelt (veritabanı değişmez).
        # Elle kaydedilen eski oturumda savaş süresi yazmıyor; en uzun kişisel savaş süresi alınır.
        sure = f.get("ft") or (f.get("now", 0) - f.get("start", 0) if f.get("auto")
                               else max([p.get("dur") or 0 for p in f.get("players") or []] or [0]))
        _duzelt(f, sure, [f.get("me")])
        f["ft"] = max(int(sure), 1)
        if f.get("zone"):
            f["zone"] = zone_name(f["zone"])
        n = re.sub(r"Konum \d+", lambda m: zone_name(m.group(0)), n or "")
        out.append({"id": i, "ts": t, "name": n, **f})
    return {"rows": out}


def fights_post(body):
    data = json.loads(body.decode("utf-8") or "{}")
    with db_lock:
        if data.get("action") == "delete":
            conn.execute("DELETE FROM fights WHERE id=?", (to_int(data.get("id")),))
        elif data.get("action") == "rename":
            conn.execute("UPDATE fights SET name=? WHERE id=?", ((data.get("name") or "")[:60], to_int(data.get("id"))))
        elif data.get("action") == "add":
            snap = data.get("data") or {}
            if isinstance(snap, dict) and snap.get("players") is not None:
                conn.execute("INSERT INTO fights(ts, name, data) VALUES(?,?,?)",
                             (int(time.time()), (data.get("name") or "Karşılaşma")[:60], json.dumps(snap)))
        elif data.get("action") == "edit":
            row = conn.execute("SELECT data FROM fights WHERE id=?", (to_int(data.get("id")),)).fetchone()
            if row:
                d = json.loads(row[0])
                for k in ("kind", "tier", "repair", "cons", "lootValue", "myLoot"):
                    if k in data:
                        d[k] = data[k]
                conn.execute("UPDATE fights SET data=? WHERE id=?", (json.dumps(d), to_int(data.get("id"))))
        conn.commit()
    return {"ok": True, **api_fights()}


def _gap():
    return COMBAT.get("gap") or ENC_GAP


def savas_auto(body):
    data = json.loads(body.decode("utf-8") or "{}")
    if "on" in data:
        COMBAT["autosave"] = bool(data.get("on"))
    if data.get("gap") is not None:
        COMBAT["gap"] = max(3, min(1800, int(_num(data.get("gap"), ENC_GAP))))
    return {"ok": True, "autosave": COMBAT["autosave"], "gap": _gap()}


def savas_enc_sil(body):
    """Karşılaşma geçmişinden tek bir karşılaşmayı (başlangıç+bitiş ile) ya da hepsini siler. Açık karşılaşmaya ve
    kaydedilmiş savaşlara (fights) dokunmaz."""
    data = json.loads(body.decode("utf-8") or "{}")
    if data.get("hepsi"):
        n = len(COMBAT["encs"])
        COMBAT["encs"].clear()
        session_save()
        return {"ok": True, "silinen": n}
    try:
        bas, bit = int(data.get("start")), int(data.get("end"))
    except (TypeError, ValueError):
        return {"ok": False, "mesaj": "Karşılaşma belirtilmedi."}
    kalan = [e for e in COMBAT["encs"] if not (int(e.get("start", -1)) == bas and int(e.get("end", -1)) == bit)]
    n = len(COMBAT["encs"]) - len(kalan)
    if not n:
        return {"ok": False, "mesaj": "Karşılaşma bulunamadı (zaten silinmiş olabilir)."}
    COMBAT["encs"].clear()
    COMBAT["encs"].extend(kalan)
    session_save()
    return {"ok": True, "silinen": n}


DPS_OLAYLARI = ("evHealthUpdate", "evHealthUpdates", "evCastSpell", "evEnergyUpdate")


def savas_reset(kapsam="hepsi"):
    """Canlı ölçümü sıfırla. Kaydedilmiş savaşlar (fights tablosu) ve geçmiş karşılaşma özetleri iki durumda da silinmez.
    kapsam="dps"  (Savaş sayfası "Yalnız DPS'i sıfırla"): yalnız DPS ölçümü — oyuncuların hasar/iyileştirme/DPS tabloları, DPS zaman çizelgesi, açık
                  karşılaşma (geçmişe yazılır) ve DPS süresi baştan başlar. Fame, silver, loot, ölümler, öldürmeler ve
                  oturum süresi korunur.
    kapsam="hepsi" (Savaş sayfası "Sıfırla" ve "Kaydet + yeni bölüm"): oturum sayaçlarının tamamı sıfırlanır.
    Sıfırlama anındaki ve önceki saniyeye ait zaman damgalı olaylar (günlükte gecikmeli okunanlar) yok sayılır;
    sayaçlar geri dolmaz. Günlük zamanı saniye çözünürlüklü olduğundan sıfırlamayla aynı saniyedeki olaylar da atlanır."""
    _enc_close()
    now = time.time()
    if kapsam == "dps":
        COMBAT.update({"players": {}, "tl": {}, "enc": None, "ft": 0, "ft_last": 0, "dps_start": int(now), "dps_reset_ts": now})
    else:
        kapsam = "hepsi"
        COMBAT.update({"start": int(now), "players": {}, "fame": 0.0, "silver": 0.0, "loot": [], "deaths": [],
                       "tl": {}, "money0": COMBAT["money"], "fsrc": {}, "fame_log": [], "kills": 0, "respec": 0.0,
                       "inc": {}, "enc": None, "last": {}, "hp": {}, "duel": None, "reset_ts": now, "ft": 0, "ft_last": 0,
                       "dps_start": int(now), "dps_reset_ts": now})
    session_save()
    return {"ok": True, "kapsam": kapsam, "reset_ts": int(now)}


SESSION_KEYS = ("start", "fame", "silver", "loot", "deaths", "fame_log", "fsrc", "kills", "respec", "money0", "autosave", "gap", "ft", "ft_last", "dps_start")


def session_save():
    """Savaş sayaçlarını diske yaz: Kervan yeniden açılınca kaldığı yerden devam etsin."""
    try:
        snap = {k: COMBAT.get(k) for k in SESSION_KEYS}
        snap["saved"] = int(time.time())
        snap["players"] = {n: {k: v for k, v in p.items() if k != "win"} for n, p in COMBAT["players"].items()}
        snap["biz"] = sorted(set(COMBAT["players"]) | COMBAT["party"])
        snap["tl"] = [[b, row] for b, row in COMBAT["tl"].items()]
        snap["encs"] = list(COMBAT["encs"])
        snap["recaps"] = list(COMBAT["recaps"])
        tmp = SESSION_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snap, f)
        os.replace(tmp, SESSION_PATH)
    except Exception as e:
        log_error("oturum-kaydet", e)


def session_load(max_age=3 * 3600):
    try:
        with open(SESSION_PATH, encoding="utf-8") as f:
            snap = json.load(f)
    except (OSError, ValueError):
        return
    if time.time() - snap.get("saved", 0) > max_age:
        return
    try:
        for k in SESSION_KEYS:
            if k in snap and snap[k] is not None:
                COMBAT[k] = snap[k]
        # 1.37 öncesi oturumda parti dışındakiler de kayıtlıydı: yalnız sen ve o oturumda partinde olanlar alınır
        biz = {BEN.get("ad")} | set(snap.get("biz") or []) | {p.get("name") for e in snap.get("encs") or [] for p in e.get("players") or []
                                            if p.get("me") or p.get("party")}
        COMBAT["tl"] = {int(b): {n: v for n, v in row.items() if n in biz} for b, row in snap.get("tl") or []}
        for n, p in (snap.get("players") or {}).items():
            if n not in biz:
                continue
            b = _blank()
            b.update(p)
            b["win"] = deque()
            COMBAT["players"][n] = b
        for e in snap.get("encs") or []:
            _duzelt(e, e.get("dur") or 1)
            if not e["players"]:
                continue
            e["zone"] = zone_name(e.get("zone") or "")
            COMBAT["encs"].append(e)
        if not snap.get("ft"):   # 1.35 öncesi oturum: ortak süreyi karşılaşmalardan çıkar
            COMBAT["ft"] = max([sum(e.get("dur") or 0 for e in COMBAT["encs"] if e.get("start", 0) >= COMBAT["start"])] +
                               [p["act"] for p in COMBAT["players"].values()])
        gec = _duzelt({"recaps": snap.get("recaps"), "deaths": COMBAT["deaths"]}, 1, biz)
        COMBAT["recaps"].extend(gec["recaps"])
        COMBAT["deaths"] = gec["deaths"]
    except Exception as e:
        log_error("oturum-yukle", e)


def _shortcut_migrate():
    """Eski (VBScript/PowerShell) başlatıcıdan yeni Python başlatıcıya geçişte masaüstü kısayollarını bir kez yenile."""
    try:
        mark = os.path.join(BASE, "simge_ayarli4.txt")
        bat = os.path.join(BASE, "kisayol_olustur.bat")
        if os.name == "nt" and not os.path.exists(mark) and os.path.exists(bat) and \
                os.path.exists(os.path.join(BASE, "kervan_baslat.pyw")):
            subprocess.call(["cmd", "/c", bat], cwd=BASE, creationflags=0x08000000,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            with open(mark, "w") as f:
                f.write("ok")
    except Exception as e:
        log_error("kisayol", e)


def session_loop():
    while True:
        time.sleep(30)
        session_save()


ADC = {"ver": None, "latest": None, "url": None, "checked": 0, "err": None}
STATS["adc"] = ADC
ADC_RELEASES = "https://github.com/ao-data/albiondata-client/releases"


def _vtuple(v):
    try:
        return tuple(int(x) for x in str(v).lstrip("v").split(".") if x.isdigit())
    except ValueError:
        return ()


def adc_update_loop():
    """Albion Data Client'in yeni surumu var mi? GitHub'daki resmi sayfaya 12 saatte bir bakar.
    Sadece surum bilgisini okur; hicbir sey indirmez."""
    time.sleep(20)
    while True:
        try:
            req = urllib.request.Request(
                "https://api.github.com/repos/ao-data/albiondata-client/releases/latest",
                headers={"User-Agent": "Kervan/1.0", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.loads(r.read().decode("utf-8"))
            ADC["latest"] = str(d.get("tag_name") or "").lstrip("v") or None
            ADC["url"] = d.get("html_url") or ADC_RELEASES
            ADC["err"] = None
        except Exception as e:
            ADC["err"] = str(e)[:120]
        ADC["checked"] = int(time.time())
        ADC["update"] = bool(ADC["ver"] and ADC["latest"] and _vtuple(ADC["latest"]) > _vtuple(ADC["ver"]))
        time.sleep(12 * 3600)


# ---------------------------------------------------------------- Kadro: Google E-Tablo (Apps Script) ile ortak liste
KADRO = {"cache": {}, "err": None}
KADRO_PREFIX = "https://script.google.com/macros/s/"


def _kadro_url(u):
    u = (u or "").strip()
    if not u.startswith(KADRO_PREFIX) or not u.rstrip("/").endswith("/exec"):
        raise ValueError("Adres 'https://script.google.com/macros/s/.../exec' biçiminde olmalı.")
    return u


def _kadro_fetch(req):
    with urllib.request.urlopen(req, timeout=20) as r:
        txt = r.read().decode("utf-8", "replace")
    try:
        d = json.loads(txt)
    except ValueError:
        raise ValueError("Apps Script JSON döndürmedi. Dağıtımda 'Erişimi olanlar: Herkes' seçili mi?")
    if not d.get("ok"):
        raise ValueError("Takım şifresi yanlış." if d.get("hata") == "sifre" else "Apps Script hata verdi: %s" % d.get("hata"))
    return d


def api_kadro(qs):
    try:
        u = _kadro_url(qs.get("u", [""])[0])
        k = qs.get("k", [""])[0]
        key = (u, k)
        c = KADRO["cache"].get(key)
        if c and time.time() - c[0] < 3 and not qs.get("taze"):
            return c[1]
        req = urllib.request.Request(u + "?" + urlencode({"key": k}), headers={"User-Agent": "Kervan/" + KERVAN_VER})
        d = _kadro_fetch(req)
        KADRO["cache"][key] = (time.time(), d)
        return d
    except Exception as e:
        return {"ok": False, "hata": str(e)[:200]}


def kadro_post(body):
    try:
        b = json.loads(body.decode("utf-8") or "{}")
        u = _kadro_url(b.pop("u", ""))
        b["key"] = b.pop("k", "")
        if b.get("islem") not in ("kaydet", "sil"):
            raise ValueError("bilinmeyen işlem")
        req = urllib.request.Request(u, data=json.dumps(b).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "text/plain;charset=utf-8", "User-Agent": "Kervan/" + KERVAN_VER})
        d = _kadro_fetch(req)
        KADRO["cache"][(u, b["key"])] = (time.time(), d)
        return d
    except Exception as e:
        return {"ok": False, "hata": str(e)[:200]}


# ---------------------------------------------------------------- Guild: karakter + guild oyundan, ortak guild sayfası
BEN_PATH = os.path.join(BASE, "karakter.json")
BEN = {"ad": None, "guild": None, "ittifak": None, "ts": 0}
GUILD_URL_PATH = os.path.join(BASE, "guild_merkez_adresi.txt")
ANAHTAR_PATH = os.path.join(BASE, "guild_anahtar.json")   # karakter başına cihaz anahtarı (bu bilgisayara özel)
_anahtar_lock = threading.Lock()


def _anahtarlar():
    try:
        with open(ANAHTAR_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _anahtar(ad, yeni=None):
    """Karakterin anahtarı; yoksa üretir. yeni verilirse (başka cihazdan getirilen) onu kaydeder."""
    if not ad:
        return ""
    import secrets
    with _anahtar_lock:
        d = _anahtarlar()
        k = ad.lower()
        if yeni is not None:
            d[k] = yeni
        elif not d.get(k):
            d[k] = secrets.token_urlsafe(24)
        else:
            return d[k]
        try:
            json_yaz(ANAHTAR_PATH, d)
        except OSError:
            pass
        return d[k]
GUILD_URL_DEFAULT = "https://kervan-api.kervan.workers.dev/api/guild"   # Kervan guild API'si (Cloudflare)


def _ben_yukle():
    try:
        with open(BEN_PATH, encoding="utf-8") as f:
            BEN.update(json.load(f))
    except (OSError, ValueError):
        pass


def _ben_guncelle(ad, guild, ittifak):
    if not ad:
        return
    yeni = {"ad": ad, "guild": guild or "", "ittifak": ittifak or "", "ts": int(time.time())}
    degisti = (BEN.get("ad"), BEN.get("guild"), BEN.get("ittifak")) != (yeni["ad"], yeni["guild"], yeni["ittifak"])
    BEN.update(yeni)
    if degisti:
        try:
            json_yaz(BEN_PATH, BEN, ensure_ascii=False)
        except OSError:
            pass


# ---- guild çevrimiçi durumu: oyun açık mı, guild merkezine sürekli bildir
OYUN = {"son_olay": 0.0, "proc_gordu": False, "gonderilen": None, "gonderim": 0.0}
NABIZ_ARALIK = 20  # oyundayken kaç saniyede bir "hâlâ oyundayım" denir


def _oyun_proc():
    """Albion oyunu açık mı? True/False; kontrol edilemezse None."""
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             creationflags=0x08000000, timeout=10).stdout
    except Exception:
        return None
    for line in out.splitlines():
        n = line.split(",")[0].strip().strip('"').lower()
        if (n.startswith("albion-online") or n.startswith("albiononline")) and "launcher" not in n:
            return True
    return False


def oyunda_mi():
    p = _oyun_proc()
    if p:
        OYUN["proc_gordu"] = True
        return True
    if p is False and OYUN["proc_gordu"]:
        return False  # oyun kapandı
    return time.time() - OYUN["son_olay"] < 120  # süreç bulunamazsa: son 2 dakikada oyun verisi geldi mi


def _nabiz(on, timeout=8):
    u = _guild_url()
    if not u or not BEN.get("ad") or not BEN.get("guild"):
        return False
    q = _guild_ortak({"nabiz": "1", "oyunda": "1" if on else "0"})
    req = urllib.request.Request(u + "?" + urlencode(q), headers={"User-Agent": "Kervan/" + KERVAN_VER})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return bool(json.loads(r.read().decode("utf-8")).get("ok"))
    except Exception:
        return False


def nabiz_loop():
    """Oyuna girince/çıkınca hemen, oyundayken 20 saniyede bir guild merkezine bildirir."""
    while True:
        try:
            on = oyunda_mi()
            durum = (BEN.get("ad"), on)
            now = time.time()
            if durum != OYUN["gonderilen"] or (on and now - OYUN["gonderim"] >= NABIZ_ARALIK):
                if _nabiz(on):
                    OYUN["gonderilen"], OYUN["gonderim"] = durum, now
        except Exception as e:
            log_error("nabiz", e)
        time.sleep(5)


def _guild_url():
    """Öncelik: guild_merkez_adresi.txt (Worker: https://.../api/guild) > varsayılan."""
    try:
        with open(GUILD_URL_PATH, encoding="utf-8") as f:
            u = f.read().strip()
            if u.startswith("https://"):
                return u
    except OSError:
        pass
    return GUILD_URL_DEFAULT


def _guild_ortak(extra):
    d = {"ad": BEN.get("ad") or "", "guild": BEN.get("guild") or "", "ittifak": BEN.get("ittifak") or "",
         "bolge": EXT.get("region") or "europe", "anahtar": _anahtar(BEN.get("ad") or "")}
    d.update(extra)
    return d


GUILD_HATA = {"karakter": "Karakterin henüz bilinmiyor. Oyuna gir (ya da bölge değiştir), Kervan adını ve guild'ini kendisi alır.",
              "guildyok": "Karakterin bir guild'de değil.",
              "uyedegil": "Albion'un oyuncu servisine göre bu karakter bu guild'de görünmüyor. Guild değiştirdiysen Kervan bunu 10 dakikada bir yeniden kontrol eder; Albion'un servisi güncellenince kendiliğinden açılır.",
              "servis": "Albion'un oyuncu servisine şu an ulaşılamadı; biraz sonra tekrar dene.",
              "sifre": "Bu guild'in sayfası şifreli. Guild şifresini yaz.",
              "anahtar": "Bu karakter başka bir cihazda giriş anahtarı almış. O cihazdaki anahtarı buraya yapıştır ya da guild şifresini bilen bir üyeye anahtarını sıfırlat.", "islem": "Bilinmeyen işlem.", "istek": "İstek okunamadı."}


def _guild_cevap(d):
    if not d.get("ok") and not d.get("mesaj"):
        d["mesaj"] = GUILD_HATA.get(d.get("hata"), "Guild merkezi hata verdi: %s" % d.get("hata"))
    kim = {k: BEN.get(k) for k in ("ad", "guild", "ittifak")}
    d["kimlik"] = kim
    if "ben" not in d:  # content cevabındaki "ben" (katılım durumu) ezilmez
        d["ben"] = kim
    return d


def _guild_fetch(req):
    """Merkeze istek; Google'ın HTML hata sayfasını anlaşılır mesaja çevirir."""
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            txt = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
    try:
        return json.loads(txt)
    except ValueError:
        if "doGet" in txt or "doPost" in txt or "işlevi bulunamadı" in txt or "function not found" in txt.lower():
            m = ("Merkezin yayındaki sürümünde kod yok. Apps Script'te kodu kaydet (Ctrl+S), sonra "
                 "Dağıt > Dağıtımları yönet > ✏️ > Sürüm: Yeni sürüm > Dağıt.")
        elif "accounts.google.com" in txt or "ServiceLogin" in txt:
            m = "Merkez giriş istiyor. Dağıtımda 'Erişimi olanlar: Herkes' seçilmeli (Google hesabı olan herkes değil)."
        else:
            t = re.sub(r"<[^>]+>", " ", txt)
            m = "Merkez beklenmeyen cevap verdi: " + " ".join(t.split())[:160]
        return {"ok": False, "hata": "merkez", "mesaj": m}


def api_guild(qs):
    u = _guild_url()
    if not u:
        return {"ok": False, "hata": "merkezyok", "ben": {k: BEN.get(k) for k in ("ad", "guild", "ittifak")},
                "mesaj": "Guild merkezi henüz kurulmadı."}
    if not BEN.get("ad"):
        return _guild_cevap({"ok": False, "hata": "karakter"})
    try:
        q = _guild_ortak({"sifre": qs.get("sifre", [""])[0]})
        for k, v in qs.items():  # Content / Build / org okuma parametreleri (kimlik alanları her zaman bu bilgisayardan)
            if k not in ("ad", "guild", "ittifak", "bolge", "anahtar", "sifre") and v:
                q[k] = v[0][:200]
        req = urllib.request.Request(u + "?" + urlencode(q), headers={"User-Agent": "Kervan/" + KERVAN_VER})
        return _guild_cevap(_guild_fetch(req))
    except Exception as e:
        return _guild_cevap({"ok": False, "hata": "baglanti", "mesaj": "Guild merkezine ulaşılamadı: %s" % str(e)[:120]})


def guild_post(body):
    u = _guild_url()
    if not u:
        return {"ok": False, "hata": "merkezyok", "mesaj": "Guild merkezi henüz kurulmadı."}
    try:
        b = json.loads(body.decode("utf-8") or "{}")
        islem = b.get("islem")
        if islem not in ("kaydet", "sil", "sifre", "anahtar_sifirla") and not (isinstance(islem, str) and islem.startswith(("icerik_", "build_", "org_", "hd_"))):
            return _guild_cevap({"ok": False, "hata": "islem"})
        if islem.startswith(("icerik_", "build_", "org_", "hd_")):
            # Content işlemleri: kimlik her zaman oyundan (BEN) gelir, gövdedeki ad/guild yok sayılır
            q = _guild_ortak({k: v for k, v in b.items() if k not in ("ad", "guild", "ittifak", "bolge", "anahtar")})
        else:
            q = _guild_ortak({k: b.get(k) for k in ("islem", "satir", "id", "sifre", "yeni", "hedef") if k in b})
        req = urllib.request.Request(u, data=json.dumps(q).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "text/plain;charset=utf-8", "User-Agent": "Kervan/" + KERVAN_VER})
        return _guild_cevap(_guild_fetch(req))
    except Exception as e:
        return _guild_cevap({"ok": False, "hata": "baglanti", "mesaj": "Guild merkezine ulaşılamadı: %s" % str(e)[:120]})


def guild_merkez_post(body):
    b = json.loads(body.decode("utf-8") or "{}")
    u = (b.get("url") or "").strip()
    try:
        if u and not u.startswith("https://"):
            raise ValueError("Adres https:// ile başlamalı.")
        with open(GUILD_URL_PATH, "w", encoding="utf-8") as f:
            f.write(u)
        return {"ok": True, "url": _guild_url()}
    except Exception as e:
        return {"ok": False, "mesaj": str(e)}


# ---------------------------------------------------------------- Kervan güncellemesi (yayın adresinden, onaylı)
UPD_PATH = os.path.join(BASE, "guncelleme_adresi.txt")
UPD_FILES = ("arayuz.html", "albion_market.py", "kervan_baslat.pyw", "baslat.bat",
             "kisayol_olustur.bat", "veri_indir.py", "kurulum.bat", "kadro_apps_script.gs", "guild_merkez.gs",
             "skilldata.json",   # yetenek paneli verisi (arayüz /api/skilldata ile okur)
             "harita.jpg", "harita_k2.jpg")   # Map sekmesindeki dünya haritası (büyük ve küçük)
UPD = {"ver": KERVAN_VER, "url": "", "latest": None, "notes": "", "files": {}, "err": None, "checked": 0,
       "state": "", "update": False}
RESTART_FLAG = os.path.join(BASE, "yeniden_baslat.flag")


UPD_DEFAULT = "https://raw.githubusercontent.com/Whoma06/kervan/main/surum.json"


def _upd_url():
    """guncelleme_adresi.txt varsa o (boşsa güncelleme kapalı), yoksa resmi Kervan deposu."""
    try:
        with open(UPD_PATH, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return UPD_DEFAULT


def upd_check():
    u = _upd_url()
    UPD["url"] = u
    if not u:
        UPD.update(latest=None, update=False, err=None)
        return
    try:
        if not u.startswith("https://"):
            raise ValueError("Güncelleme adresi https:// ile başlamalı.")
        req = urllib.request.Request(u + ("&" if "?" in u else "?") + "t=%d" % int(time.time()),
                                     headers={"User-Agent": "Kervan/" + KERVAN_VER, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8"))
        files = {}
        for name, x in (d.get("dosyalar") or {}).items():
            if name in UPD_FILES and isinstance(x, dict) and re.fullmatch(r"[0-9a-f]{64}", str(x.get("sha256", ""))):
                files[name] = {"url": urljoin(u, x.get("url") or name), "sha256": x["sha256"]}
        UPD.update(latest=str(d.get("surum") or ""), notes=str(d.get("notlar") or "")[:2000], files=files, err=None)
        UPD["update"] = bool(UPD["latest"] and files and _vtuple(UPD["latest"]) > _vtuple(KERVAN_VER))
    except Exception as e:
        UPD["err"] = str(e)[:200]
    UPD["checked"] = int(time.time())


UPD_BEKLE = 5
EKSIK_INDIR = {}


def eksik_dosya_indir(ad):
    """Program dosyası eksikse (zip klasöre çıkarılmadan açılmış, antivirüs silmiş ya da 1.5'ten güncellenmiş olabilir)
    güncelleme listesindeki adresten indirir; sha256 tutmazsa yazmaz. Her dosya için 10 dakikada en çok bir deneme."""
    hedef = os.path.join(BASE, ad)
    if os.path.exists(hedef) or time.time() - EKSIK_INDIR.get(ad, 0) < 120:
        return os.path.exists(hedef)
    EKSIK_INDIR[ad] = time.time()
    try:
        if not UPD.get("files"):
            upd_check()
        x = (UPD.get("files") or {}).get(ad)
        if not x or not x["url"].startswith("https://"):
            log_error("eksik-" + ad, "listede yok / güncelleme adresine ulaşılamadı: %s" % (UPD.get("err") or "-"))
            return False
        req = urllib.request.Request(x["url"] + "?t=%d" % int(time.time()),
                                     headers={"User-Agent": "Kervan/" + KERVAN_VER, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != x["sha256"]:
            log_error("eksik-" + ad, "sha256 tutmadı (%d bayt)" % len(data))
            return False
        tmp = hedef + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, hedef)
        time.sleep(1.5)
        if not os.path.exists(hedef):
            log_error("eksik-" + ad, "yazıldıktan hemen sonra silindi (antivirüs?)")
            return False
        return True
    except Exception as e:
        log_error("eksik-" + ad, e)
        return False


def skilldata_indir():
    return eksik_dosya_indir("skilldata.json")


def upd_loop():
    time.sleep(15)
    while True:
        upd_check()
        time.sleep(6 * 3600)


_upd_kilit = threading.Lock()


def _upd_indir():
    """Listedeki bütün dosyaları indirip parmak iziyle doğrular; biri tutmazsa ValueError."""
    got = {}
    for name, x in UPD["files"].items():
        req = urllib.request.Request(x["url"] + ("&" if "?" in x["url"] else "?") + "t=%d" % int(time.time()),
                                     headers={"User-Agent": "Kervan/" + KERVAN_VER, "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != x["sha256"]:
            raise ValueError("%s doğrulanamadı (sha256 tutmuyor); hiçbir dosya değiştirilmedi." % name)
        got[name] = data
    return got


def upd_post(body):
    with _upd_kilit:
        return _upd_post(body)


def _upd_post(body):
    b = json.loads(body.decode("utf-8") or "{}")
    if b.get("islem") == "adres":
        u = (b.get("url") or "").strip()
        if u and not u.startswith("https://"):
            return {"ok": False, "hata": "Adres https:// ile başlamalı."}
        with open(UPD_PATH, "w", encoding="utf-8") as f:
            f.write(u)
        upd_check()
        return {"ok": True, **UPD}
    if b.get("islem") == "kontrol":
        upd_check()
        return {"ok": True, **UPD}
    if b.get("islem") == "uygula":
        if UPD["state"] == "yuklendi":
            return {"ok": False, "hata": "Güncelleme zaten yüklendi; Kervan yeniden başlıyor."}
        upd_check()   # eldeki liste 6 saat eski olabilir: her zaman yayındaki son listeyi kullan
        if UPD.get("err"):
            return {"ok": False, "hata": "Güncelleme listesi alınamadı: " + UPD["err"]}
        if not UPD.get("update"):
            return {"ok": False, "hata": "Uygulanacak güncelleme yok."}
        try:
            try:
                got = _upd_indir()
            except ValueError:   # yayın tam o sırada değişmiş olabilir: listeyi bir kez daha alıp dene
                time.sleep(UPD_BEKLE)
                upd_check()
                if UPD.get("err"):
                    raise
                got = _upd_indir()
            bak = os.path.join(BASE, "yedek", "surum_" + KERVAN_VER + "_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
            os.makedirs(bak, exist_ok=True)
            for name in got:   # önce hepsinin yedeği, sonra değiştirme
                dst = os.path.join(BASE, name)
                if os.path.exists(dst):
                    shutil.copy2(dst, os.path.join(bak, name))
            degisen = []
            try:
                for name, data in got.items():
                    dst = os.path.join(BASE, name)
                    vardi = os.path.exists(dst)
                    with open(dst + ".yeni", "wb") as f:
                        f.write(data)
                    os.replace(dst + ".yeni", dst)
                    degisen.append((name, vardi))
            except Exception:
                # yarım kalan güncelleme: değişen dosyaları yedekten geri koy, yeni eklenenleri kaldır (karışık sürüm kalmasın)
                for name, vardi in degisen:
                    dst = os.path.join(BASE, name)
                    try:
                        if vardi:
                            shutil.copy2(os.path.join(bak, name), dst)
                        else:
                            os.remove(dst)
                    except OSError:
                        pass
                for name in got:
                    try:
                        os.remove(os.path.join(BASE, name) + ".yeni")
                    except OSError:
                        pass
                raise
        except Exception as e:
            return {"ok": False, "hata": str(e)[:300]}
        UPD["state"] = "yuklendi"
        if b.get("yeniden"):
            with open(RESTART_FLAG, "w") as f:
                f.write(UPD["latest"] or "")
            threading.Thread(target=lambda: (time.sleep(1), session_save(), SERVER.shutdown()), daemon=True).start()
        return {"ok": True, "surum": UPD["latest"], "yedek": bak, "dosyalar": sorted(got), "yeniden": bool(b.get("yeniden"))}
    return {"ok": False, "hata": "bilinmeyen işlem"}


# ---------------------------------------------------------------- Oyundan kendiliğinden okunanlar: uzmanlık, focus, açık emirler
# Hepsi Data Client'ın -debug günlüğünden gelir; oyuna ya da başka yere hiçbir şey gönderilmez.
KRK_PATH = os.path.join(BASE, "karakter_verisi.json")
KRK = {"k": {}, "kirli": False, "yazildi": 0}
ACH = {"ad": [], "gear": {}}     # ad = oyundaki sıra -> uzmanlık adı; gear = eşya hattı -> [(uzmanlık adı, FCE/seviye)]
UZ_BEKLE = {}                    # çözülmeyi bekleyen uzmanlık listesi
EMIR_OFS = {"1": 0, "2": 0}
SON_YUKLER = deque(maxlen=12)    # son market yükleri: (emir id'leri, gizlenen emirler, price_log satırları)
BENIM_LISTE = deque(maxlen=12)   # oyunun "Emirlerim" listelerindeki id kümeleri
_RE_EMIR = re.compile(r'\\"Id\\":(\d+),\\"UnitPriceSilver\\":(\d+),.*?\\"Amount\\":(\d+),.*?\\"AuctionType\\":\\"(\w+)')
_RE_KEND = re.compile(r' 2:([12]) 253:81\b')


def krk_yukle():
    try:
        with open(KRK_PATH, encoding="utf-8") as f:
            KRK["k"] = json.load(f).get("k") or {}
    except (OSError, ValueError, AttributeError):
        pass


def krk_kaydet(zorla=False):
    if not KRK["kirli"] or (not zorla and time.time() - KRK["yazildi"] < 10):
        return
    try:
        json_yaz(KRK_PATH, {"k": KRK["k"]}, ensure_ascii=False)
        KRK["kirli"] = False
    except OSError as e:
        log_error("karakter-verisi", e)
    KRK["yazildi"] = time.time()


def _krk(ad):
    return KRK["k"].setdefault(ad, {})


def _log_ts(line):
    m = _RE_LOGTS.search(line)
    return int(datetime.fromisoformat(m.group(1)).timestamp()) if m else int(time.time())


def ach_yukle(path):
    """achievements.xml: uzmanlıkların oyundaki sırası ve ekipman craft'ında seviye başına focus verimi (FCE)."""
    import fnmatch
    import xml.etree.ElementTree as ET
    els = [c for c in ET.parse(path).getroot() if c.tag != "template"]
    ad = [c.get("id") or "" for c in els]
    hatlar = {}
    for u in set(ITEM_INDEX.values()):
        m = re.match(r"T([4-8])_([A-Z0-9_]+)$", u)
        if m and not m.group(2).endswith(("_BP", "_QUESTITEM")):
            hatlar.setdefault(m.group(2), u)
    gear = {}
    for c in els:
        if not (c.get("id") or "").startswith("CRAFT_") or "_REFINE" in c.get("id"):
            continue
        for b in c.findall("./baserewards/bonus"):
            if b.get("type") != "craftingfocuscostreduction":
                continue
            ps = [x.get("pattern") or "" for x in b.findall("itempattern")]
            rx = re.compile("|".join(fnmatch.translate(p) for p in ps)) if ps else None
            for h, u in hatlar.items():
                if rx and rx.match(u):
                    gear.setdefault(h, []).append((c.get("id"), float(b.get("bonus")) * 100))
    if len(ad) < 500 or "CRAFT_REFINE_HIDE_T6" not in ad:
        raise ValueError("beklenmeyen uzmanlık dosyası")
    ACH["gear"], ACH["ad"] = gear, ad


def ach_background():
    try:
        path = os.path.join(RAW_DIR, "achievements.xml")
        if not (os.path.exists(path) and time.time() - os.path.getmtime(path) < 7 * 86400):
            os.makedirs(RAW_DIR, exist_ok=True)
            try:
                with urllib.request.urlopen(DUMPS + "achievements.xml", timeout=120) as r:
                    data = r.read()
                with open(path + ".tmp", "wb") as f:
                    f.write(data)
                os.replace(path + ".tmp", path)
            except Exception:
                if not os.path.exists(path):
                    raise
        for _ in range(60):          # eşya listesi günlük okuyucusunda yükleniyor
            if ITEM_INDEX:
                break
            time.sleep(1)
        ach_yukle(path)
    except Exception as e:
        log_error("uzmanlik-listesi", e)


def _sayilar(v):
    """'[1 2 3]' listesi ya da '[]byte(len=3) 010203' -> sayılar; kısaltılmışsa None."""
    if isinstance(v, list):
        return [int(x) for x in v] if all(re.match(r"^\d+$", x) for x in v) else None
    m = re.match(r"^\[\]byte\(len=(\d+)\) ([0-9a-f]+)$", v or "")
    if not m or len(m.group(2)) != 2 * int(m.group(1)):
        return None
    return list(bytes.fromhex(m.group(2)))


def seviye_coz(ids, v, ipucu):
    """Seviye baytları günlükte '32×4' gibi kısaltılıyor; '500×45' birden çok biçimde okunabildiği için uzunluk ve
    ilerleme satırlarındaki bilinen seviyelerle (ipucu) eşleştirilir. Kesin olmayan uzmanlıklar sonuca konmaz."""
    d = _sayilar(v)
    if d is not None:
        return dict(zip(ids, d)) if len(d) == len(ids) else {}
    m = re.match(r"^\[\]byte\(len=(\d+)\) ([0-9a-f×]+)$", v or "")
    if not m or int(m.group(1)) != len(ids):
        return {}
    h, n, NEG = m.group(2), len(ids), -10 ** 9
    puan = lambda q, x: 0 if ids[q] not in ipucu else (1 if ipucu[ids[q]] == x else -3)

    def adimlar(i, j):
        if not re.match(r"[0-9a-f]{2}", h[i:i + 2]):
            return
        x = int(h[i:i + 2], 16)
        if h[i + 2:i + 3] == "×":
            e = i + 3
            while e < len(h) and h[e].isdigit() and e - i - 3 < 3:
                e += 1
                c = int(h[i + 3:e])
                if c >= 2 and j + c <= n:
                    yield e, j + c, x, sum(puan(q, x) for q in range(j, j + c))
        elif j < n:
            yield i + 2, j + 1, x, puan(j, x)
    # erişilebilen durumlar, sonra sondan başa en iyi puan
    durum, sira = {(0, 0)}, [(0, 0)]
    for s in sira:
        for e, j, _, _ in adimlar(*s):
            if (e, j) not in durum:
                durum.add((e, j))
                sira.append((e, j))
    iyi = {}
    for i, j in sorted(durum, reverse=True):
        iyi[(i, j)] = (0 if j == n else NEG) if i >= len(h) else \
            max([p + iyi[(e, k)] for e, k, _, p in adimlar(i, j) if iyi[(e, k)] > NEG // 2] or [NEG])
    if iyi[(0, 0)] <= NEG // 2:
        return {}
    # en iyi yolların hepsini gez: bir uzmanlık hepsinde aynı değerdeyse kesindir
    aday, kuyruk, gor = [set() for _ in ids], [(0, 0)], {(0, 0)}
    for i, j in kuyruk:
        for e, k, x, p in adimlar(i, j):
            if iyi[(e, k)] > NEG // 2 and p + iyi[(e, k)] == iyi[(i, j)]:
                for q in range(j, k):
                    aday[q].add(x)
                if (e, k) not in gor:
                    gor.add((e, k))
                    kuyruk.append((e, k))
    return {ids[q]: next(iter(a)) for q, a in enumerate(aday) if len(a) == 1}


def _uz_isle(zorla=False):
    """Toplanan uzmanlık olayını, hangi karakterin olduğu belli olunca çöz ve sakla."""
    b = UZ_BEKLE
    if not b or not ACH["ad"]:
        return
    if not (zorla or b["n"] >= 3 or time.time() - b["geldi"] > 2):
        return
    if b["p"].get(0) != COMBAT["me_id"] or not COMBAT["me"]:
        if time.time() - b["geldi"] > 30:
            b.clear()
        return
    p, ipucu, ts = b["p"], b["ipucu"], b["ts"]
    b.clear()
    tam, ids = _sayilar(p.get(1)) or [], _sayilar(p.get(2))
    if not ids or max(ids + tam) >= len(ACH["ad"]):
        return
    lv = seviye_coz(ids, p.get(3), ipucu)
    lv.update({i: 100 for i in tam})
    yeni = {ACH["ad"][i]: s for i, s in lv.items() if ACH["ad"][i].startswith(("CRAFT_", "FARM_"))}
    k = _krk(COMBAT["me"])
    eski = k.get("uz") or {}
    if ts < k.get("uz_ts", 0) or not yeni:
        return
    # Seviye düşmez. Birden çok düşüş görülürse oyun güncellenmiş, sıra kaymış olabilir: eski doğru değerleri koru.
    dusen = [a for a, s in yeni.items() if s < eski.get(a, 0)]
    if len(dusen) >= 3:
        log_error("uzmanlik", "seviye listesi öncekiyle uyuşmuyor (%d düşüş); eski değerler korundu" % len(dusen))
        return
    k["uz"] = {**eski, **yeni}
    k["uz_ts"] = ts
    KRK["kirli"] = True


def emir_listesi(line):
    """Oyundaki 'Emirlerim' sekmesinin yanıtı (2:1 satış, 2:2 alış). O şehirdeki açık emirlerin tamamıdır."""
    m = _RE_KEND.search(line[-60:])
    ad = COMBAT["me"] or BEN.get("ad")
    if not m or not ad:
        return
    L = [[int(a), int(b) / PRICE_DIVISOR, int(c)] for a, b, c, _ in _RE_EMIR.findall(line)]
    ids = {x[0] for x in L}
    ts, ofs = _log_ts(line), EMIR_OFS.get(m.group(1), 0)
    sehir = MAILSTAT.get("loc")
    with db_lock:
        if L:
            BENIM_LISTE.append(ids)
            for y in list(SON_YUKLER):    # bu liste market sayfası sanıldıysa gizlediği rakip emirleri geri getir
                if y[0] == ids:
                    conn.executemany("UPDATE orders SET gone=0 WHERE id=?", [(i,) for i in y[1]])
                    conn.executemany("DELETE FROM price_log WHERE rowid=?", [(i,) for i in y[2]])
                    SON_YUKLER.remove(y)
            conn.commit()
        if not sehir and L:
            r = conn.execute("SELECT location FROM orders WHERE id IN (%s) LIMIT 1" % ",".join(map(str, ids))).fetchone()
            sehir = r[0] if r else None
    if not sehir:
        return
    sehir = PORTAL_ASIL.get(sehir, sehir)
    e = _krk(ad).setdefault("emir", {}).setdefault(sehir, {})
    yon = "sell" if m.group(1) == "1" else "buy"
    if ts < (e.get(yon) or {}).get("ts", 0):
        return
    if ofs and e.get(yon):
        L = [x for x in e[yon]["l"] if x[0] not in ids] + L
    e[yon] = {"ts": ts, "l": L}
    KRK["kirli"] = True


def karakter_satir(line):
    m = _RE_EVNAME.search(line)
    if not m:
        return
    ad = m.group(1)
    if ad == "opAuctionGetMyOpenAuctions":
        p = _params(line)
        EMIR_OFS[p.get(9) or "1"] = int(_num(p.get(10), 0))
    elif ad == "opAuctionGetOffers":
        emir_listesi(line)
    elif ad == "evFullAchievementInfo":
        UZ_BEKLE.clear()
        UZ_BEKLE.update(p=_params(line), ipucu={}, n=0, ts=_log_ts(line), geldi=time.time())
    elif ad == "evFullAchievementProgressInfo" and UZ_BEKLE:
        p = _params(line)
        a, b = _sayilar(p.get(1)), _sayilar(p.get(2))
        UZ_BEKLE["n"] += 1
        if a and b and len(a) == len(b):
            UZ_BEKLE["ipucu"].update(zip(a, b))
    elif ad == "evAchievementProgressInfo":
        p = _params(line)
        i, s, k = int(_num(p.get(1), -1)), int(_num(p.get(2), -1)), KRK["k"].get(COMBAT["me"] or "")
        if k and k.get("uz") and p.get(0) == COMBAT["me_id"] and 0 <= i < len(ACH["ad"]):
            a = ACH["ad"][i]
            if a.startswith(("CRAFT_", "FARM_")) and 0 < s - k["uz"].get(a, 0) <= 5:
                k["uz"][a] = s
                k["uz_ts"] = max(k.get("uz_ts", 0), _log_ts(line))
                KRK["kirli"] = True
    elif ad == "evCraftingFocusUpdate":
        p = _params(line)
        f, ts = _num(p.get(3), None), _log_ts(line)
        if f is not None and COMBAT["me"] and p.get(0) == COMBAT["me_id"]:
            k = _krk(COMBAT["me"])
            if ts >= (k.get("focus") or [0, 0])[1]:
                k["focus"] = [round(f), ts]
                KRK["kirli"] = True
    elif ad == "opJoin":
        p = _params(line)
        if p.get(2) and p.get(28):   # 28 = focus tavanı, 30 = saniyede dolan (premium yoksa gelmez)
            _krk(p[2])["dolum"] = [_num(p.get(28), 30000), _num(p.get(30), 0.0)]
        if p.get(2):                 # 27 = şimdiki focus, 33 = eldeki silver (x10000); her bölge değişiminde gelir
            k, ts = _krk(p[2]), _log_ts(line)
            for ad2, v in (("focus", _num(p.get(27), None)), ("silver", _num(p.get(33), None))):
                if v is not None and ts >= (k.get(ad2) or [0, 0])[1]:
                    k[ad2] = [round(v / 10000) if ad2 == "silver" else round(v), ts]
                    KRK["kirli"] = True


KRK_KEYS = (b"]opAuctionGetMyOpenAuctions", b"]evFullAchievement", b"]evAchievementProgressInfo", b"]evCraftingFocusUpdate")


def krk_ilgili(raw):
    return any(k in raw for k in KRK_KEYS) or (b"]opAuctionGetOffers" in raw and b"OperationResponse" in raw and b" 2:" in raw[-60:])


COOK_AD = {"MEAT": "butcher", "PRODUCTS": "ingredients", "OMELETTE": "omelettes", "PIE": "pies", "ROAST": "roasts",
           "SALAD": "salads", "SANDWICH": "sandwiches", "SOUP": "soups", "STEW": "stews"}


def api_karakter():
    now, out = int(time.time()), {}
    for ad, k in list(KRK["k"].items()):
        x = {}
        uz = k.get("uz")
        if uz:
            x["uz_ts"] = k.get("uz_ts", 0)
            x["ref"] = {f: [uz.get("CRAFT_REFINE_%s_T%d" % (f, t), 0) for t in range(4, 9)]
                        for f in ("ORE", "HIDE", "FIBER", "WOOD", "ROCK")}
            x["cook"] = {v: uz.get("FARM_COOK_" + n, 0) for n, v in COOK_AD.items()}
            if "FARM_COOK" in uz:
                x["cook"]["ana"] = uz["FARM_COOK"]
            g = {}
            for hat, bs in ACH["gear"].items():
                fce = sum(uz.get(a, 0) * v for a, v in bs)
                if fce:
                    oz = [a for a, v in bs if v >= 200]
                    ana = [a for a, v in bs if v < 200 and any(o.startswith(a + "_") for o in oz)]
                    g[hat] = [max([uz.get(a, 0) for a in oz] or [0]), max([uz.get(a, 0) for a in ana] or [0]), round(fce)]
            x["gear"] = g
        if k.get("focus"):
            f, ts = k["focus"]
            tavan, hiz = k.get("dolum") or [30000, 0.0]
            x["focus"] = {"v": f, "ts": ts, "simdi": int(max(f, min(tavan, f + max(0, now - ts) * hiz))), "tavan": int(tavan)}
        if k.get("env"):
            x["env"] = k["env"]
        if k.get("silver"):
            x["silver"] = {"v": k["silver"][0], "ts": k["silver"][1]}
        ids = [i[0] for e in (k.get("emir") or {}).values() for y in e.values() for i in y["l"]]
        if k.get("emir"):
            with db_lock:
                bil = {r[0]: r[1:] for n in range(0, len(ids), 400) for r in conn.execute(
                    "SELECT id, item, quality, expires_ts FROM orders WHERE id IN (%s)" % ",".join(map(str, ids[n:n + 400])))}
            x["emir"] = [{"oid": i, "id": bil[i][0], "q": bil[i][1], "city": c, "side": yon, "price": f, "qty": a, "ts": y["ts"], "kim": ad}
                         for c, e in k["emir"].items() for yon, y in e.items() for i, f, a in y["l"]
                         if i in bil and not (bil[i][2] and bil[i][2] < now)]
            x["emir_ts"] = {c: max(y["ts"] for y in e.values()) for c, e in k["emir"].items() if e}
        if x:
            out[ad] = x
    return {"k": out, "ben": BEN.get("ad"), "now": now}


# ---------------------------------------------------------------- banka: oyunda açılan kendi bankan ve guild sandığı
# Oyun önce eşyaları (evNew…Item), sonra sekmenin içindekileri (evAttachItemContainer) yollar. evBankVaultInfo kendi bankan
# (k: karakter -> yer), evGuildVaultInfo guild sandığı (g: yer). İkisi ayrı tutulur; loot sandığı gibi başka kutular kaydedilmez.
# Bu bilgi yalnız bu bilgisayarda durur, guild sunucusuna gönderilmez.
BANKA_PATH = os.path.join(BASE, "banka.json")
BANKA = {"k": None, "g": {}, "ts": 0, "kirli": False, "esya": {}, "no": None, "acik": {}, "ada": {}, "guild": ""}
banka_lock = threading.Lock()
BANKA_KEYS = (b"]evNewSimpleItem - ", b"]evNewEquipmentItem - ", b"]evNewFurnitureItem - ", b"]evNewJournalItem - ",
              b"]evBankVaultInfo - ", b"]evGuildVaultInfo - ", b"]evAttachItemContainer - ", b'opChangeCluster - 0:"@ISLAND@',
              b"]evInventoryPutItem - ", b"]evInventoryDeleteItem - ", b"]opInventoryMove", b"]opInventoryDropAll - ")


def banka_yukle():
    if BANKA["k"] is None:
        try:
            with open(BANKA_PATH, encoding="utf-8") as f:
                d = json.load(f)
            BANKA["k"], BANKA["g"], BANKA["ts"] = dict(d["k"]), dict(d.get("g") or {}), int(d.get("ts") or 0)
        except (OSError, ValueError, KeyError, TypeError):
            BANKA["k"], BANKA["g"] = {}, {}


def banka_kaydet():
    with banka_lock:
        if not BANKA["kirli"]:
            return
        try:
            json_yaz(BANKA_PATH, {"k": BANKA["k"], "g": BANKA["g"], "ts": BANKA["ts"]}, ensure_ascii=False)
            BANKA["kirli"] = False
        except OSError as e:
            log_error("banka", e)


def _banka_degisti():
    BANKA.update(kirli=True, ts=max(BANKA["ts"] + 1, int(time.time())))


def banka_ilgili(raw):
    return any(k in raw for k in BANKA_KEYS)


def _hex(v):
    """'[]byte(len=80) 9b4e…' -> '9b4e…'. Günlük tekrar eden baytı '00×99' diye kısaltır ve ardına ayraç koymaz
    ('00×160b' = 16 sıfır + 0b); doğru bölünme toplam uzunluktan bulunur. Tek çözüm yoksa boş döner."""
    m = re.match(r"\[\]byte\(len=(\d+)\) ([0-9a-f×]+)$", str(v or ""))
    if not m:
        return ""
    n, sonuc = int(m.group(1)), []

    def coz(x, bas):
        if len(sonuc) > 1 or len(bas) > 2 * n:
            return
        a, isaret, b = x.partition("×")
        if not isaret:
            if len(bas) + len(a) == 2 * n:
                sonuc.append(bas + a)
            return
        if len(a) < 2 or len(a) % 2:
            return
        for k in range(1, len(re.match(r"\d*", b).group(0)) + 1):
            if int(b[:k]) <= n:
                coz(b[k:], bas + a[:-2] + a[-2:] * int(b[:k]))
    coz(m.group(2), "")
    return sonuc[0] if len(sonuc) == 1 else ""


def _banka_kutular(v, n):
    """Sekmedeki dolu kutuların eşya numaraları. Liste yarım gelmişse None (eski kayıt bozulmasın)."""
    if isinstance(v, list):
        ids, top = [], 0
        for x in v:
            m = re.match(r"…?\((\d+)×(\d+)\)$", x)
            if m:
                k, no = int(m.group(1)), m.group(2)
            elif x.isdigit():
                k, no = 1, x
            else:
                return None
            top += k
            if no != "0":
                ids.append(no)
    else:
        h = _hex(v)
        top = len(h) // 2
        ids = [str(int(h[i:i + 2], 16)) for i in range(0, len(h), 2) if h[i:i + 2] != "00"]
    return ids if top and top == n else None


def _banka_ac(p, line, guild):
    """Banka penceresi açıldı: sekmelerin kimliklerini ve adlarını kaydet."""
    if p.get(0) != BANKA["no"]:
        BANKA["no"], BANKA["acik"] = p.get(0), {}
    BANKA["acik"] = {g: b for g, b in BANKA["acik"].items() if b["guild"] != guild}
    # kendi bankan: "bina@yer", guild sandığı: "guild@bina@yer"; yer "0006" ya da "@ISLAND@…"
    x = str(p.get(1) or "").split("@", 2 if guild else 1)
    yer = x[-1] if len(x) == (3 if guild else 2) else ""
    h = _hex(p.get(2))
    gs = [h[i:i + 32] for i in range(0, len(h), 32)]
    x2 = re.search(r' 3:\[("(?:[^"\\]|\\.)*"(?: "(?:[^"\\]|\\.)*")*)\]', line)
    adlar = [re.sub(r"\\(.)", r"\1", a) for a in re.findall(r'"((?:[^"\\]|\\.)*)"', x2.group(1))] if x2 else []
    if not (COMBAT["me"] and yer and gs and len(adlar) == len(gs)):
        return
    ada = BANKA["ada"].get(yer) or {}
    with banka_lock:
        banka_yukle()
        kap = BANKA["g"] if guild else BANKA["k"].setdefault(COMBAT["me"], {})
        b = kap.setdefault(x[0] + "@" + yer if guild else yer, {})
        eski = {s["g"]: s for s in b.get("sekme", [])}
        yeni = dict(b, yer=yer, sekme=[dict(eski.get(g) or {"ts": 0, "l": []}, g=g, ad="" if a.startswith("@") else a.strip())
                                       for g, a in zip(gs, adlar)])
        if ada:
            yeni.update(ada)
        if guild:
            yeni["guild"] = ada.get("sahip") or b.get("guild") or BANKA["guild"]
        if yeni != b:
            b.clear()
            b.update(yeni)
            _banka_degisti()
        for g in gs:
            BANKA["acik"][g] = {"guild": guild, "b": b}


def _envanter(p, ts):
    """opJoin: 54 = envanterin kimliği, 55 = 48 gözdeki eşya numaraları; eşyalar hemen önceki evNew… satırlarındadır.
    Her bölge değişiminde tam gelir. Bilinmeyen eşya varsa eski kayıt korunur."""
    ad, ids = p.get(2), _banka_kutular(p.get(55), 48)
    BANKA["env"] = None
    if not ad or ids is None or any(i not in BANKA["esya"] for i in ids):
        return
    BANKA["env"] = (ad, _hex(p.get(54)), set(ids))
    k = _krk(ad)
    if ts < (k.get("env") or {}).get("ts", 0):
        return
    top = {}
    for i in ids:
        e = BANKA["esya"][i]
        o = top.setdefault((e[0], e[1]), [e[0], e[1], 0])
        o[2] += e[2]
    k["env"] = {"ts": ts, "l": list(top.values()), "deg": 0}
    KRK["kirli"] = True


def _envanter_deg(ad, p, line):
    """Envantere bir şey girdi ya da çıktı: içindekiler bir sonraki bölge değişimine kadar kesin değildir."""
    e = BANKA.get("env")
    if not e or not e[1]:
        return
    if (p.get(0) in e[2]) if ad == "evInventoryDeleteItem" else (e[1] in line):
        k = _krk(e[0]).get("env")
        ts = _log_ts(line)
        if k and ts >= k["ts"] and k.get("deg", 0) < ts:
            k["deg"] = ts
            KRK["kirli"] = True


def banka_satir(line):
    m = _RE_EVNAME.search(line)
    if not m:
        return
    ad, p = m.group(1), _params(line)
    if ad == "opChangeCluster":          # adanın türü ve sahibi yalnız burada yazıyor
        if "OperationResponse" in line and str(p.get(1) or "").startswith("ISLAND-"):
            BANKA["ada"][p[0]] = {"tur": "guild" if p[1].startswith("ISLAND-GUILD") else "ada", "sahip": str(p.get(2) or "")}
    elif ad.startswith(("evInventory", "opInventory")):
        _envanter_deg(ad, p, line)
    elif ad == "opJoin":                 # eşya numaraları her bölgede yeniden verilir
        _envanter(p, _log_ts(line))
        BANKA["esya"], BANKA["no"], BANKA["acik"] = {}, None, {}
        BANKA["guild"] = str(p.get(58) or "")
        if str(p.get(8) or "").startswith("@ISLAND@"):   # 81 = adanın bağlı olduğu şehir
            sehir = loc_name(str(p.get(81) or "").rpartition("@")[2])
            if sehir in CLUSTER_CITY.values():
                BANKA["ada"].setdefault(p[8], {})["sehir"] = sehir
    elif ad.startswith("evNew"):
        i = to_int(p.get(1))
        BANKA["esya"][str(p.get(0))] = [ITEM_INDEX.get(i) or "ITEM_%d" % i, to_int(p.get(7), 1) if ad == "evNewEquipmentItem" else 1,
                                        max(1, to_int(p.get(2), 1)), int(_num(p.get(4), 0) // 10000)]
    elif ad in ("evBankVaultInfo", "evGuildVaultInfo"):
        _banka_ac(p, line, ad == "evGuildVaultInfo")
    elif ad == "evAttachItemContainer":
        g = _hex(p.get(2))
        a = BANKA["acik"].get(g) if p.get(0) == BANKA["no"] else None
        ids, ts = _banka_kutular(p.get(3), to_int(p.get(5))) if a else None, _log_ts(line)
        if ids is None:
            return
        top, eksik = {}, 0
        for i in ids:
            e = BANKA["esya"].get(i)
            if not e:
                eksik += 1
                continue
            o = top.setdefault((e[0], e[1]), [e[0], e[1], 0, 0])
            o[2] += e[2]
            o[3] += e[2] * e[3]
        with banka_lock:
            for s in a["b"]["sekme"]:
                if s["g"] == g and ts >= s["ts"]:
                    yeni = dict(s, ts=ts, eksik=eksik, l=list(top.values()))
                    if yeni != s:
                        s.update(yeni)
                        _banka_degisti()


def _banka_yer(b):
    """(görünen ad, fiyatlarda kullanılan şehir)"""
    yer = b.get("yer") or ""
    if yer.startswith("@ISLAND@"):
        return "Guild adası" if b.get("tur") == "guild" else "Ada", b.get("sehir") or ""
    if yer.upper().startswith("@HIDEOUT@"):
        return "Hideout (%s)" % zone_name(loc_name(yer.split("@")[2])), ""
    ad = loc_name(yer)
    sehir = PORTAL_ASIL.get(ad, ad)
    return zone_name(ad), sehir if sehir in CLUSTER_CITY.values() else ""


def api_banka():
    """[{id, tur: ben|guild, kim, yer, sehir, sekme: [{ad, ts, eksik, l: [[eşya, kalite, adet, oyundaki toplam değer]]}]}]"""
    out = []
    with banka_lock:
        banka_yukle()
        hepsi = [("ben", kim, kim + "|" + k, b) for kim, ys in BANKA["k"].items() for k, b in ys.items()]
        hepsi += [("guild", b.get("guild") or "", "g|" + k, b) for k, b in BANKA["g"].items()]
        for tur, kim, bid, b in hepsi:
            ad, sehir = _banka_yer(b)
            out.append({"id": bid, "tur": tur, "kim": kim, "yer": ad, "sehir": sehir, "sekme": [
                {"ad": s["ad"], "ts": s["ts"], "eksik": s.get("eksik", 0), "l": [list(x) for x in s["l"]]} for s in b.get("sekme", [])]})
    return out


# ---------------------------------------------------------------- Loadout'u marketten alma ekranı: her eşyanın en ucuz satışı tek yanıtta
LOADOUT = {"oku": {}, "istek": "", "son": None}
LO_KEYS = (b"]opLoadoutRead - ", b"]opAuctionGetLoadoutOffers - ")
_RE_LO_PARCA = re.compile(r'"((?:[^"\\]|\\.)*)"(…\(len=(\d+)\))?|[\[\]]')
_RE_LO_EMIR = re.compile(rb'\{"Id":(\d+),"UnitPriceSilver":(\d+),"DistanceFee":\d+,"TotalPriceSilver":(\d+),"Amount":(\d+),"Tier":(\d+),"IsFinished":false,"AuctionType":"offer"')
_RE_LO_ESYA = re.compile(rb'"ItemTypeId":"([A-Z0-9_]+(?:@\d)?)","ItemGroupTypeId":"[A-Z0-9_]+","EnchantmentLevel":(\d),"QualityLevel":(\d)')
_LO_KACIS = {"a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11, "\\": 92, '"': 34}
_LO_KALITELI = re.compile(r"^T\d_(2H|MAIN|OFF|HEAD|ARMOR|SHOES|BAG|CAPE|CAPEITEM|MOUNT)")
LO_PAZAR = {}
for _k, _v in LOCATIONS.items():
    if _v in CLUSTER_CITY.values():
        LO_PAZAR.setdefault(_v, _k)


def loadout_ilgili(raw):
    return any(k in raw for k in LO_KEYS) or (b"UnitPriceSilver" in raw and b"]opPing - " in raw and b"OperationResponse" in raw)


def _lo_bayt(t):
    """Günlükteki tırnaklı yazının (Go %q) gerçek baytları."""
    out, i = bytearray(), 0
    while i < len(t):
        if t[i] != "\\":
            out += t[i].encode("utf-8")
            i += 1
            continue
        e = t[i + 1]
        if e in "xuU":
            n = {"x": 2, "u": 4, "U": 8}[e]
            x = int(t[i + 2:i + 2 + n], 16)
            out += bytes([x]) if e == "x" else chr(x).encode("utf-8", "replace")
            i += 2 + n
        else:
            out.append(_LO_KACIS.get(e, 63))
            i += 2
    return bytes(out)


def _lo_say(n):
    return bytes([n]) if n < 128 else bytes([n & 127 | 128, n >> 7])


def loadout_coz(line, sira=None, bilgi=None):
    """Yanıtı Data Client tanımıyor ve parçalıyor: parçalar arasında kaybolan bayt sonraki parçanın uzunluğu, köşeli bölümler
    arasında kaybolan bayt da sonraki bölümün parça sayısıdır; ikisi de geri konur. 240 bayttan uzun parçanın sonu günlükte
    kesiktir: o emrin eşyası, diğerleri loadout sırasıyla birebir uyuşuyorsa sıradan bulunur. Toplam = fiyat × adet tutmayan emir atılır.
    O şehirde satılmayan eşya için oyun boş (G 00) gönderir; sayısı bilgi['yok'] olur."""
    i = line.find(" 1:[[")
    B = []                                     # bölümler: [(yazı, gerçek uzunluk, kesik mi)]
    for m in _RE_LO_PARCA.finditer(line, i + 4 if i >= 0 else len(line)):
        if m.group(0) == "[":
            B.append([])
        elif B and m.group(0) != "]":
            try:
                x = _lo_bayt(m.group(1))
            except (ValueError, IndexError):
                break
            B[-1].append((x, int(m.group(3)) if m.group(2) else len(x), bool(m.group(2))))
    if not B or not B[0]:
        return []
    buf = b""
    for L in B[1:]:
        buf += _lo_say(len(L))
        for x, u, kesik in L:
            buf += _lo_say(u) + x + (b"\xff" if kesik else b"")
    P = buf.split(b'{"Id":')
    ham, yer, bos = [B[0][0][0]] + [b'{"Id":' + x for x in P[1:]], [], 0
    for q in range(len(ham)):                   # yer: emrin loadout'taki sırası (aradaki boşlar sayılarak)
        yer.append(q + bos)
        ara = P[0] if q == 0 else re.split(rb'"LocationId":null\}|\xff', P[q], maxsplit=1)[-1]
        bos += len(re.match(rb"(?:G\x00)*", ara).group(0)) // 2
    if bilgi is not None:
        bilgi["yok"] = bos
    out, yarim, uyumlu = [], [], bool(sira) and len(sira) == len(ham) + bos
    for q, x in enumerate(ham):
        m = _RE_LO_EMIR.match(x)
        if not m:
            continue
        f, top, n, tier = (int(m.group(k)) for k in (2, 3, 4, 5))
        if f <= 0 or n <= 0 or f * n != top:
            continue
        o = {"Id": int(m.group(1)), "UnitPriceSilver": f, "Amount": n, "AuctionType": "offer"}
        e = _RE_LO_ESYA.search(x)
        if not e:
            yarim.append((q, tier, o))
            continue
        o["ItemTypeId"] = e.group(1).decode()
        o["EnchantmentLevel"], o["QualityLevel"] = int(e.group(2)), int(e.group(3))
        uyumlu = uyumlu and sira[yer[q]] == o["ItemTypeId"]
        out.append(o)
    for q, tier, o in yarim if uyumlu else []:
        it = sira[yer[q]]
        if it and not _LO_KALITELI.match(it) and (not re.match(r"T\d_", it) or it.startswith("T%d_" % tier)):
            out.append({**o, "ItemTypeId": it, "QualityLevel": 1, "EnchantmentLevel": int(it.split("@")[1]) if "@" in it else 0})
    return out


def loadout_satir(line):
    """Bozuk tek satır günlük okumasını durdurmasın."""
    try:
        _loadout_satir(line)
    except (ValueError, IndexError, KeyError, TypeError) as e:
        log_error("loadout", e)


def _loadout_satir(line):
    if "opLoadoutRead - " in line:
        if "OperationResponse" in line:
            p = _params(line)
            esya = [x for x in (p.get(6) or [])] + [x for x in (p.get(15) or [])] if isinstance(p.get(6), list) else []
            LOADOUT["oku"] = {p.get(1): (esya, list(bytes.fromhex(_hex(p.get(17)))))}
        return
    if "UnitPriceSilver" not in line:
        if "OperationRequest" in line:
            LOADOUT["istek"] = _params(line).get(2) or ""
        return
    ts = _log_ts(line)
    if time.time() - ts > 120:       # açılışta eski günlük baştan okunur; eski fiyat yeni gibi yazılmasın
        return
    esya, adet = LOADOUT["oku"].get(LOADOUT["istek"]) or ([], [])
    m = re.search(r" - 0:(\[\]byte\(len=\d+\) \S+) 1:", line)
    yer = list(bytes.fromhex(_hex(m.group(1)))) if m else []
    sira = [esya[i] for i in yer] if yer and max(yer) < len(esya) else None
    bilgi = {}
    L = [o for o in loadout_coz(line, sira, bilgi) if not esya or o["ItemTypeId"] in esya]
    sehir = MAILSTAT.get("loc") or ""
    sehir = re.sub(r"^Bank of | Market$", "", PORTAL_ASIL.get(sehir, sehir))
    toplam = sum(1 for x in esya if x) or len(yer)
    if not L or sehir not in LO_PAZAR:
        LOADOUT["son"] = {"ts": ts, "n": 0, "toplam": toplam, "sehir": ""}
        return
    # Birden çok adet istenen eşyada gelen emir en ucuzu olmayabilir: o zaman yalnız emir yazılır, ucuz emirler gizlenmez
    cok = {esya[10 + i] for i, n in enumerate(adet) if n != 1 and 10 + i < len(esya)}
    for o in L:
        o["LocationId"] = LO_PAZAR[sehir]
    ingest_orders([o for o in L if o["ItemTypeId"] not in cok])
    ingest_orders([o for o in L if o["ItemTypeId"] in cok], sayfa=False)
    STATS["last_post"] = int(time.time())
    LOADOUT["son"] = {"ts": ts, "n": len({o["ItemTypeId"] for o in L}), "toplam": toplam, "sehir": sehir, "yok": bilgi.get("yok", 0)}


def mail_log_loop():
    pos, ino = 0, None
    load_item_index()
    try:  # önceki oturumun günlüğündeki Est. değerlerini de al
        old = CLIENT_LOG[:-4] + ".eski.log"
        if os.path.exists(old):
            with open(old, "rb") as f:
                for raw in f:
                    # Est. değerleri + parti (Kervan parti ortasında yeniden açılırsa üyeler kaybolmasın)
                    if b"EstimatedMarketValueUpdate" in raw or b"]evParty" in raw or b"]evNewCharacter" in raw or b"]opJoin - 0" in raw:
                        combat_line(raw.decode("utf-8", "replace"), False)
                    if b"]opJoin - 0" in raw:
                        karakter_satir(raw.decode("utf-8", "replace"))   # son focus ve silver
                    if b"]opJoin - 0" in raw or banka_ilgili(raw):
                        banka_satir(raw.decode("utf-8", "replace"))
                    if b"MailInfos - 0" in raw or b"opReadMail - 0:" in raw:
                        _mail_line(raw.decode("utf-8", "replace"))   # aynı posta ikinci kez yazılmaz
            _party_bayat()
    except Exception as e:
        log_error("est-eski", e)
    first = True
    while True:
        try:
            if os.path.exists(CLIENT_LOG):
                st = os.stat(CLIENT_LOG)
                if st.st_size < pos or (ino is not None and getattr(st, "st_ctime", 0) != ino and st.st_size < pos):
                    pos = 0
                if st.st_size > pos:
                    with open(CLIENT_LOG, "rb") as f:
                        f.seek(pos)
                        data = f.read()
                    cut = data.rfind(b"\n")
                    if cut >= 0:
                        for raw in data[:cut].split(b"\n"):
                            if anlik_ilgili(raw):
                                anlik_satir(raw.decode("utf-8", "replace"))
                            if b"MailInfos - 0" in raw or b"opReadMail - 0:" in raw:
                                _mail_line(raw.decode("utf-8", "replace"))
                            elif b"Starting Albion Data Client, version:" in raw:
                                m = re.search(rb"version:\s*v?([0-9][0-9.]*)", raw)
                                if m:
                                    ADC["ver"] = m.group(1).decode()
                            elif b"Updating player location to" in raw:
                                m = re.search(rb"location to (\S+?)\.?\s*$", raw.strip())
                                if m:
                                    MAILSTAT["loc"] = zone_name(loc_name(m.group(1).decode()))
                                    MAILSTAT["loc_ts"] = int(time.time())
                                    MAILSTAT["noloc_ts"] = 0
                                    MAILSTAT["dustu_ts"] = 0
                            elif raw.startswith(b"FATA["):
                                # Data Client kapandı (ör. guild penceresindeki bölge listesi): başlatıcı yeniden açar,
                                # ama bölge değişene kadar konumu bilmez ve fiyat göndermez
                                if not first:
                                    MAILSTAT["dustu_ts"] = int(time.time())
                            elif b"not yet been set" in raw:
                                MAILSTAT["noloc_ts"] = int(time.time())
                            elif banka_ilgili(raw):
                                banka_satir(raw.decode("utf-8", "replace"))
                            elif loadout_ilgili(raw):
                                loadout_satir(raw.decode("utf-8", "replace"))
                            elif krk_ilgili(raw):
                                karakter_satir(raw.decode("utf-8", "replace"))
                            elif any(k in raw for k in COMBAT_KEYS):
                                line = raw.decode("utf-8", "replace")
                                if b"]opJoin - 0" in raw:
                                    karakter_satir(line)
                                    banka_satir(line)
                                combat_line(line, not first)
                                if b"]opJoin - 0" in raw:
                                    _uz_isle()
                            if UZ_BEKLE and UZ_BEKLE["n"] >= 3:
                                _uz_isle()
                        pos += cut + 1
                        if first:
                            _party_bayat()
                _uz_isle()
                krk_kaydet()
                banka_kaydet()
                MAILSTAT["pos"] = pos
                MAILSTAT["log_ts"] = int(st.st_mtime)
            first = False
            MAILSTAT["error"] = None
        except Exception as e:
            MAILSTAT["error"] = str(e)
        time.sleep(1)



def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(p):
                return p
    return None


def open_app(url):
    """Windows'ta siteyi kendi penceresinde (sekmesiz, adres cubugu yok) ac; olmazsa normal tarayici."""
    edge = find_edge() if os.name == "nt" else None
    if edge:
        try:
            prof = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "AlbionMarketUygulama")
            subprocess.Popen([edge, "--app=" + url, "--user-data-dir=" + prof, "--window-size=1440,920",
                              "--no-first-run", "--no-default-browser-check"])
            return
        except OSError:
            pass
    webbrowser.open(url)

def api_ledger(qs):
    days = float(qs.get("days", ["30"])[0] or 30)
    with db_lock:
        rows = conn.execute("""SELECT id, ts, kind, item, quality, location, amount, price, note FROM ledger
            WHERE ts>=? ORDER BY ts DESC""", (int(time.time() - days * 86400),)).fetchall()
        kapali = conn.execute("""SELECT ts, typ FROM posta WHERE ts>=? AND id NOT IN
            (SELECT mail_id FROM ledger WHERE mail_id IS NOT NULL) ORDER BY ts""", (int(time.time() - days * 86400),)).fetchall()
    out = []
    for r in rows:
        d = dict(zip(["id", "ts", "kind", "item", "q", "loc", "amount", "price", "note"], r))
        d.update(item_meta(d["item"]))
        out.append(d)
    return {"rows": out, "acilmamis": [[t, "buy" if "BUYORDER" in y else "sell"] for t, y in kapali]}


def ledger_post(path, body):
    data = json.loads(body.decode("utf-8") or "{}")
    with db_lock:
        if path.endswith("/delete"):
            conn.execute("DELETE FROM ledger WHERE id=?", (to_int(data.get("id")),))
        else:
            conn.execute("""INSERT INTO ledger(ts, kind, item, quality, location, amount, price, note)
                VALUES(?,?,?,?,?,?,?,?)""", (to_int(data.get("ts"), int(time.time())) or int(time.time()),
                                            data.get("kind", "buy"), data.get("item", ""), to_int(data.get("q"), 1),
                                            data.get("loc", ""), to_int(data.get("amount")), float(data.get("price") or 0),
                                            data.get("note", "")))
        conn.commit()
    return {"ok": True}


def stok_get():
    try:
        with open(STOK_PATH, encoding="utf-8") as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {"rows": []}
    except (OSError, ValueError):
        d = {"rows": []}
    return dict(d, banka=api_banka(), banka_ts=BANKA["ts"])


def stok_post(body):
    data = json.loads(body.decode("utf-8") or "{}")
    rows = [r for r in data.get("rows", []) if isinstance(r, dict) and r.get("item")]
    json_yaz(STOK_PATH, {"rows": rows, "ts": int(time.time())}, ensure_ascii=False)
    return {"ok": True, "n": len(rows)}


def api_itemdata():
    items = ITEMDATA.get("items", {})
    ids = set()
    for k, d in items.items():
        if "r" in d:
            ids.add(k)
            ids.update(x[0] for x in d["r"]["in"])
        if "u" in d:
            ids.update((k, k.split("@")[0], d["u"][0]))
    for p in (ITEMDATA.get("farm", {}).get("plants", {}) or {}).values():
        ids.add(p.get("crop") or "")
    names = {i: display_name(i) for i in ids if i}
    return {"ready": ITEMDATA["ready"], "error": ITEMDATA["error"], "items": items, "names": names,
            "farm": ITEMDATA.get("farm", {}), "journals": ITEMDATA.get("journals", {}),
            "bonus": ITEMDATA.get("bonus", {}), "tr": ITEMDATA.get("tr", {}), "en": ITEMDATA.get("en", {})}


def api_festivals():
    now = time.time()
    act = []
    for e in FESTIVALS.get("events", []):
        st, en = ticks_to_unix(e.get("starttime")), ticks_to_unix(e.get("endtime"))
        act.append({"name": e.get("uniquename"), "cat": e.get("category"), "kind": e.get("kind"),
                    "start": st, "end": en, "active": st <= now <= en})
    return {"events": act, "ts": FESTIVALS.get("ts", 0)}


def api_gold(qs):
    days = float(qs.get("days", ["30"])[0] or 30)
    with db_lock:
        rows = conn.execute("SELECT ts, price FROM gold WHERE ts>=? ORDER BY ts", (int(time.time() - days * 86400),)).fetchall()
    return {"rows": rows}


SETTINGS_PATH = os.path.join(BASE, "ayarlar.json")


_ayar_kilit = threading.Lock()


def api_settings():
    try:
        with _ayar_kilit, open(SETTINGS_PATH, encoding="utf-8") as f:
            return {"s": json.load(f)}
    except (OSError, ValueError):
        return {"s": None}


def settings_post(body):
    data = json.loads(body.decode("utf-8") or "{}")
    metin = json.dumps(data.get("s") or {}, ensure_ascii=False)
    tmp = SETTINGS_PATH + ".tmp"
    # Birden çok pencere aynı anda kaydedebilir: sıraya al. Antivirüs dosyayı kısa süre tutarsa birkaç kez dene.
    with _ayar_kilit:
        for i in range(8):
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(metin)
                os.replace(tmp, SETTINGS_PATH)
                break
            except PermissionError:
                if i == 7:
                    raise
                time.sleep(0.05 * (i + 1))
    return {"ok": True}


def api_session():
    with db_lock:
        rows = conn.execute("SELECT id, start, end, note FROM sessions ORDER BY id DESC LIMIT 30").fetchall()
    return {"rows": [dict(zip(["id", "start", "end", "note"], r)) for r in rows]}


def session_post(body):
    data = json.loads(body.decode("utf-8") or "{}")
    now = int(time.time())
    with db_lock:
        if data.get("action") == "start":
            conn.execute("UPDATE sessions SET end=? WHERE end IS NULL", (now,))
            conn.execute("INSERT INTO sessions(start, end, note) VALUES(?, NULL, ?)", (now, data.get("note", "")))
        elif data.get("action") == "end":
            conn.execute("UPDATE sessions SET end=? WHERE end IS NULL", (now,))
        conn.commit()
    return api_session()


# ---------------------------------------------------------------- disaridan eksik fiyat (sadece okuma)
EXT_HOSTS = {"europe": "https://europe.albion-online-data.com", "west": "https://west.albion-online-data.com",
             "east": "https://east.albion-online-data.com"}
EXT_CITIES = ["Thetford", "Fort Sterling", "Lymhurst", "Bridgewatch", "Martlock", "Caerleon", "Brecilien", "Black Market"]


def ext_post(body):
    data = json.loads(body.decode("utf-8") or "{}")
    if "enabled" in data:
        EXT["enabled"] = bool(data["enabled"])
    if data.get("region") in EXT_HOSTS:
        EXT["region"] = data["region"]
    for i in (data.get("want") or [])[:3000]:
        if isinstance(i, str) and re.match(r"^T\d_[A-Z0-9_]+(@\d)?$", i):
            EXT["want"].add(i)
            if data.get("add"):
                EXT.setdefault("prio", []).insert(0, i)
    return {"ok": True, "want": len(EXT["want"])}


def _iso_ts(v):
    try:
        t = int(datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=timezone.utc).timestamp())
        return t if t > 1600000000 else 0
    except ValueError:
        return 0


def _ext_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Kervan/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))


def ext_loop():
    while True:
        try:
            if EXT["enabled"] and (EXT["want"] or EXT.get("prio")):
                now = time.time()
                prio = EXT.pop("prio", [])
                due = [i for i in prio if now - EXT["last"].get(i, 0) > 600]
                due += [i for i in EXT["want"] if i not in due and now - EXT["last"].get(i, 0) > 1800]
                due = due[:80]
                for k in range(0, len(due), 40):
                    chunk = due[k:k + 40]
                    url = "%s/api/v2/stats/prices/%s.json?locations=%s" % (
                        EXT_HOSTS[EXT["region"]], ",".join(chunk), ",".join(c.replace(" ", "%20") for c in EXT_CITIES))
                    req = urllib.request.Request(url, headers={"User-Agent": "Kervan/1.0", "Accept-Encoding": "gzip"})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        raw = r.read()
                        if raw[:2] == b"\x1f\x8b":
                            raw = gzip.decompress(raw)
                    rows = []
                    for x in json.loads(raw.decode("utf-8")):
                        def ts(v):
                            try:
                                t = int(datetime.fromisoformat(str(v).replace("Z", "")).replace(tzinfo=timezone.utc).timestamp())
                                return t if t > 1600000000 else 0
                            except ValueError:
                                return 0
                        rows.append((x.get("item_id"), to_int(x.get("quality"), 1), x.get("city"),
                                     x.get("sell_price_min") or None, ts(x.get("sell_price_min_date")),
                                     x.get("buy_price_max") or None, ts(x.get("buy_price_max_date")), int(now)))
                    with db_lock:
                        ext_yaz(rows)
                        conn.commit()
                    for i in chunk:
                        EXT["last"][i] = now
                    EXT["error"] = None
                    time.sleep(3)
                # gunluk satis gecmisi (6 saatte bir)
                due = [i for i in prio if now - EXT["hlast"].get(i, 0) > 3600]
                due += [i for i in EXT["want"] if i not in due and now - EXT["hlast"].get(i, 0) > 6 * 3600]
                due = due[:40]
                for k in range(0, len(due), 20):
                    chunk = due[k:k + 20]
                    url = "%s/api/v2/stats/history/%s.json?time-scale=24&locations=%s" % (
                        EXT_HOSTS[EXT["region"]], ",".join(chunk), ",".join(c.replace(" ", "%20") for c in EXT_CITIES))
                    rows = []
                    for x in _ext_get(url):
                        yer = PORTAL_ASIL.get(x.get("location"), x.get("location"))
                        for d in x.get("data") or []:
                            day = _iso_ts(d.get("timestamp"))
                            if day:
                                rows.append((x.get("item_id"), to_int(x.get("quality"), 1), yer,
                                             day, to_int(d.get("item_count")), float(d.get("avg_price") or 0)))
                    rows.sort(key=lambda r: r[4])     # aynı gün iki kez gelirse (portal + şehir) dolu olan kalsın
                    with db_lock:
                        conn.executemany("INSERT OR REPLACE INTO ext_hist VALUES(?,?,?,?,?,?)", rows)
                        conn.commit()
                    for i in chunk:
                        EXT["hlast"][i] = now
                    time.sleep(3)
                # gold (saatte bir)
                if now - EXT.get("glast", 0) > 3600:
                    rows = [(_iso_ts(g.get("timestamp")), float(g.get("price") or 0))
                            for g in _ext_get("%s/api/v2/stats/gold.json?count=720" % EXT_HOSTS[EXT["region"]])]
                    with db_lock:
                        conn.executemany("INSERT OR IGNORE INTO gold VALUES(?,?)", [r for r in rows if r[0] and r[1]])
                        conn.commit()
                    EXT["glast"] = now
        except Exception as e:
            EXT["error"] = str(e)
        time.sleep(20)


# ---------------------------------------------------------------- gunluk yedek
def backup_loop():
    while True:
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            name = os.path.join(BACKUP_DIR, "albion_market_%s.db" % datetime.now().strftime("%Y%m%d"))
            if not os.path.exists(name):
                dst = sqlite3.connect(name)
                with db_lock:
                    conn.backup(dst)
                dst.close()
                olds = sorted(f for f in os.listdir(BACKUP_DIR) if f.startswith("albion_market_") and f.endswith(".db"))
                for f in olds[:-7]:
                    os.remove(os.path.join(BACKUP_DIR, f))
                print("Yedek alindi: %s" % name)
        except Exception as e:
            print("Yedek alinamadi:", e)
        time.sleep(3600)


def ingest_gold(d):
    prices, stamps = d.get("prices") or [], d.get("timestamps") or []
    rows = [(ticks_to_unix(t), to_int(p) / PRICE_DIVISOR) for p, t in zip(prices, stamps)]
    if rows:
        with db_lock:
            conn.executemany("INSERT OR REPLACE INTO gold VALUES(?,?)", rows)
            conn.commit()
        last = max(rows)
        STATS["gold"], STATS["gold_ts"] = last[1], last[0]
    return len(rows)


def ingest_history(d):
    item = d.get("albionidstring") or d.get("itemtypeid")
    if not item:
        aid = to_int(d.get("albionid"), -1)
        item = INDEX_TO_ID.get(aid) or "#%s" % aid
    loc = market_loc(d.get("locationid"))
    q = to_int(d.get("qualitylevel"), 1) or 1
    scale = to_int(d.get("timescale"))
    rows = []
    for h in d.get("markethistories") or []:
        lh = low(h)
        rows.append((item, loc, q, scale, ticks_to_unix(lh.get("timestamp")),
                     to_int(lh.get("itemamount")), to_int(lh.get("silveramount")) / PRICE_DIVISOR))
    if rows:
        with db_lock:
            conn.executemany("INSERT OR REPLACE INTO histories VALUES(?,?,?,?,?,?,?)", rows)
            conn.commit()
        print("[%s] %s: %s satis gecmisi (%d kayit)" % (datetime.now().strftime("%H:%M:%S"),
              loc, display_name(item), len(rows)))
    return len(rows)


# ---------------------------------------------------------------- hesaplar
def build_book(hours):
    """(item, quality) -> {sehir: {sell, sell_amt, sell_ts, buy, buy_amt, buy_ts}}"""
    now = int(time.time())
    with db_lock:
        cur = conn.execute("""SELECT item, quality, location, type, price, amount, last_seen
            FROM orders WHERE gone=0 AND last_seen>=? AND (expires_ts=0 OR expires_ts>?)""",
                           (now - int(hours * 3600), now))
        data = cur.fetchall()
    groups = {}
    for item, q, loc, typ, price, amount, seen in data:
        groups.setdefault((item, q, loc, typ), []).append((price, amount, seen))
    book = {}
    for (item, q, loc, typ), lst in groups.items():
        lst = clean(lst, typ)
        c = book.setdefault((item, q), {}).setdefault(loc, {})
        if typ == "offer":
            best = min(p for p, _, _ in lst)
            sel = [x for x in lst if x[0] == best]
            c.update(sell=best, sell_amt=sum(x[1] for x in sel), sell_ts=max(x[2] for x in sel))
        elif typ == "request":
            best = max(p for p, _, _ in lst)
            sel = [x for x in lst if x[0] == best]
            c.update(buy=best, buy_amt=sum(x[1] for x in sel), buy_ts=max(x[2] for x in sel))
    return book


RAW = {"ORE": "METALBAR", "HIDE": "LEATHER", "FIBER": "CLOTH", "WOOD": "PLANKS", "ROCK": "STONEBLOCK"}
REFINED = {v: k for k, v in RAW.items()}
EQUIP = ("_HEAD_", "_ARMOR_", "_SHOES_", "_MAIN_", "_2H_", "_OFF_")


def item_meta(item):
    """kategori, aile, tier, enchant"""
    base = item.split("@")[0]
    m = re.match(r"T(\d)_(.*)", base)
    t = int(m.group(1)) if m else 0
    rest = m.group(2) if m else base
    e = int(item.split("@")[1]) if "@" in item and item.split("@")[1].isdigit() else 0
    word = re.sub(r"_LEVEL\d$", "", rest)
    if word in RAW:
        cat, fam = "ham", word
    elif word in REFINED:
        cat, fam = "rafine", REFINED[word]
    elif word.startswith("BAG") or word.startswith("CAPE") or "CAPEITEM" in word:
        cat, fam = "canta", ("BAG" if word.startswith("BAG") else "CAPE")
    elif "MEAL" in word or word.startswith("FARM") or word.startswith("FISH") or "_FISH" in word:
        cat, fam = "yemek", ""
    elif "POTION" in word or "ALCHEMY" in word:
        cat, fam = "iksir", ""
    elif any(x in "_" + rest + "_" for x in EQUIP):
        cat, fam = "ekipman", ""
    elif "MOUNT" in word:
        cat, fam = "binek", ""
    else:
        cat, fam = "diger", ""
    return {"n": display_name(item), "t": t, "e": e, "cat": cat, "fam": fam}


def ordered_cities(names):
    known = [c for c in CITY_ORDER if c in names]
    return known + sorted(n for n in names if n not in known)


def volumes(src="mine"):
    """(item, quality, sehir) -> [son 24 saat adet, 7 gun gunluk ort. adet, 7 gun ort. fiyat]"""
    now = int(time.time())
    with db_lock:
        rows = conn.execute("""SELECT item, quality, location, timescale,
                SUM(CASE WHEN ts>=? THEN amount ELSE 0 END),
                SUM(CASE WHEN ts>=? THEN amount ELSE 0 END),
                SUM(CASE WHEN ts>=? THEN silver ELSE 0 END)
            FROM histories GROUP BY item, quality, location, timescale""",
                            (now - 86400, now - 7 * 86400, now - 7 * 86400)).fetchall()
    out = {}
    for item, q, loc, scale, a1, a7, s7 in rows:
        key = (item, q, loc)
        if key in out and out[key][1] * 7 >= (a7 or 0):
            continue
        out[key] = [a1 or 0, round((a7 or 0) / 7, 1), round(s7 / a7) if a7 else None]
    if src != "mine":
        with db_lock:
            ext = conn.execute("""SELECT item, quality, location, MAX(day),
                    SUM(CASE WHEN day>=? THEN count ELSE 0 END), SUM(CASE WHEN day>=? THEN count*avg ELSE 0 END)
                FROM ext_hist WHERE day>=? GROUP BY item, quality, location""",
                               (now - 8 * 86400, now - 8 * 86400, now - 9 * 86400)).fetchall()
            lastday = dict(((r[0], r[1], r[2], r[3]), r[4]) for r in conn.execute(
                "SELECT item, quality, location, day, count FROM ext_hist WHERE day>=?", (now - 3 * 86400,)))
        for item, q, loc, md, c7, s7 in ext:
            key = (item, q, loc)
            if key in out and out[key][1] > 0:
                continue
            out[key] = [lastday.get((item, q, loc, md), 0), round((c7 or 0) / 7, 1), round(s7 / c7) if c7 else None, 1]
    return out


def prev_prices():
    """(item, q, sehir, tur) -> onceki oturumdaki en iyi fiyat (son gorulmeden en az 10 dk once)"""
    now = int(time.time())
    with db_lock:
        rows = conn.execute("""SELECT item, quality, location, type, best, ts FROM price_log
            WHERE ts>=? ORDER BY ts""", (now - 7 * 86400,)).fetchall()
    series = {}
    for item, q, loc, typ, best, ts in rows:
        series.setdefault((item, q, loc, typ), []).append((ts, best))
    out = {}
    for key, pts in series.items():
        last = pts[-1][0]
        older = [p for p in pts if p[0] < last - 600]
        if not older:
            continue
        ref = older[-1][0]
        sess = [b for t, b in older if t >= ref - 600]
        out[key] = min(sess) if key[3] == "offer" else max(sess)
    return out


def bm_sifirla():
    """Piyasa → Black Market: kayıtlı tüm Black Market fiyatlarını (kendi kayıtların ve açık veri) siler.
    Diğer şehirlerin verisine dokunmaz. Black Market'e yeniden baktıkça liste baştan dolar."""
    say = {}
    with db_lock:
        for t in ("orders", "price_log", "histories", "ext_prices", "ext_hist"):
            say[t] = conn.execute("DELETE FROM %s WHERE location='Black Market'" % t).rowcount
        conn.commit()
    return {"ok": True, "silinen": sum(say.values()), "tablolar": say}


def api_book(qs):
    hours = float(qs.get("hours", ["24"])[0] or 24)
    book = build_book(hours)
    vol = {}
    for (i, q, loc), v in volumes(qs.get("src", ["all"])[0] or "all").items():
        vol.setdefault((i, q), {})[loc] = v
    prev = prev_prices()
    src = (qs.get("src", ["all"])[0] or "all")
    ext = {}
    if EXT["enabled"] and src != "mine":
        with db_lock:
            for item, q, loc, sp, st, bp, bt, fe in conn.execute("SELECT * FROM ext_prices"):
                ext.setdefault((item, q), {})[loc] = (sp, st, bp, bt)
    rows, cities = [], set(CITY_ORDER)
    keys = set(book) | set(vol) | set(ext)
    for item, q in keys:
        cs = book.get((item, q), {})
        c = {}
        for loc, v in cs.items():
            c[loc] = {"s": v.get("sell"), "sa": v.get("sell_amt"), "st": v.get("sell_ts"),
                      "b": v.get("buy"), "ba": v.get("buy_amt"), "bt": v.get("buy_ts"),
                      "ps": prev.get((item, q, loc, "offer")), "pb": prev.get((item, q, loc, "request"))}
        for loc, (sp, st, bp, bt) in ext.get((item, q), {}).items():
            cur = c.setdefault(loc, {"s": None, "sa": None, "st": None, "b": None, "ba": None, "bt": None})
            lim = time.time() - 7 * 86400
            if sp and st > lim and cur.get("s"):
                cur["es"] = sp
            if bp and bt > lim and cur.get("b"):
                cur["eb"] = bp
            # Acik veri: bizde yoksa ya da bizimki ondan 1 saatten daha eskiyse onu kullan
            if sp and st > lim and (not cur.get("s") or (cur.get("st") or 0) < st - 3600):
                cur.update(s=sp, sa=0, st=st, xs=1)
            if bp and bt > lim and (not cur.get("b") or (cur.get("bt") or 0) < bt - 3600):
                cur.update(b=bp, ba=0, bt=bt, xb=1)
            if not cur.get("s") and not cur.get("b"):
                del c[loc]
        vv = vol.get((item, q), {})
        cities.update(c)
        cities.update(vv)
        last = max([max(x["st"] or 0, x["bt"] or 0) for x in c.values()] or [0])
        rows.append({"i": item, "q": q, "c": c, "v": vv, "last": last, **item_meta(item)})
    return {"now": int(time.time()), "hours": hours, "rows": rows, "cities": ordered_cities(cities)}


def api_detail(qs):
    item = qs.get("item", [""])[0]
    q = to_int(qs.get("quality", ["1"])[0], 1)
    hours = float(qs.get("hours", ["24"])[0] or 24)
    now = int(time.time())
    with db_lock:
        orders = conn.execute("""SELECT location, type, price, amount, last_seen FROM orders
            WHERE item=? AND quality=? AND gone=0 AND last_seen>=? AND (expires_ts=0 OR expires_ts>?)
            ORDER BY price""", (item, q, now - int(hours * 3600), now)).fetchall()
        snaps = conn.execute("""SELECT ts, location, type, best, best_amount FROM price_log
            WHERE item=? AND quality=? ORDER BY ts DESC LIMIT 2000""", (item, q)).fetchall()
        hist = conn.execute("""SELECT location, timescale, ts, amount, silver FROM histories
            WHERE item=? AND quality=? ORDER BY ts""", (item, q)).fetchall()
        quals = [r[0] for r in conn.execute(
            "SELECT DISTINCT quality FROM orders WHERE item=? ORDER BY 1", (item,))]
    book = {}
    for loc, typ, price, amount, seen in orders:
        side = book.setdefault(loc, {"offer": [], "request": []}).setdefault(typ, [])
        side.append([price, amount, seen])
    for loc in book:
        book[loc]["offer"] = clean(book[loc]["offer"], "offer")
        book[loc]["request"] = sorted(clean(book[loc]["request"], "request"), key=lambda r: -r[0])
    # her sehir icin en sik kaydedilen zaman olcegini kullan
    best_scale = {}
    for loc, scale, ts, a, s in hist:
        best_scale.setdefault(loc, {}).setdefault(scale, 0)
        best_scale[loc][scale] += 1
    hist = [h for h in hist if best_scale[h[0]] and h[1] == max(best_scale[h[0]], key=best_scale[h[0]].get)]
    out_hist = [[h[0], h[2], h[3], h[4]] for h in hist]
    xlocs = []
    if (qs.get("src", ["all"])[0] or "all") != "mine":
        own = {h[0] for h in out_hist if h[1] >= now - 3 * 86400}
        with db_lock:
            ex = conn.execute("SELECT location, day, count, avg FROM ext_hist WHERE item=? AND quality=? AND day>=? ORDER BY day",
                              (item, q, now - 31 * 86400)).fetchall()
        for loc, day, c, a in ex:
            if loc not in own:
                out_hist.append([loc, day, c, c * a])
                if loc not in xlocs:
                    xlocs.append(loc)
    return {"item": item, "q": q, "quals": quals, "meta": item_meta(item), "book": book,
            "snaps": snaps, "hist": out_hist, "xhist": xlocs}


def api_status():
    with db_lock:
        n_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        n_items = conn.execute("SELECT COUNT(DISTINCT item) FROM orders").fetchone()[0]
        n_log = conn.execute("SELECT COUNT(*) FROM price_log").fetchone()[0]
        n_hist = conn.execute("SELECT COUNT(*) FROM histories").fetchone()[0]
    ADC["update"] = bool(ADC["ver"] and ADC["latest"] and _vtuple(ADC["latest"]) > _vtuple(ADC["ver"]))
    return {"orders": n_orders, "items": n_items, "price_log": n_log, "histories": n_hist,
            "captures": list(CAPTURES), "raw": list(RAW_LAST), "names": len(ITEM_NAMES),
            "divisor": PRICE_DIVISOR, "db": DB_PATH, "now": int(time.time()), "bandit": BANDIT, **STATS,
            "kervan": KERVAN_VER, "banka_ts": BANKA["ts"], "loadout": LOADOUT["son"], "upd": {k: v for k, v in UPD.items() if k != "files"},
            "ben": {k: BEN.get(k) for k in ("ad", "guild", "ittifak")}}


def export_csv(qs):
    hours = float(qs.get("hours", ["24"])[0] or 24)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["esya", "kod", "kalite", "sehir", "en_ucuz_satis", "satis_adet",
                "en_yuksek_alis", "alis_adet", "son_gorulme"])
    for (item, q), cs in sorted(build_book(hours).items()):
        for loc, v in cs.items():
            ts = max(v.get("sell_ts", 0), v.get("buy_ts", 0))
            # Silver fiyatları tamsayıdır; "12345.0" Türkçe Excel'de sayı olarak okunmaz (nokta binlik ayırıcıdır)
            tam = lambda x: int(round(x)) if isinstance(x, (int, float)) else ""
            w.writerow([display_name(item), item, q, loc, tam(v.get("sell")), tam(v.get("sell_amt")),
                        tam(v.get("buy")), tam(v.get("buy_amt")),
                        datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def log_error(where, e):
    """Hatanın ayrıntısını hatalar.log'a yazar (dosya 1 MB'ı geçince baştan başlar)."""
    try:
        import traceback
        path = os.path.join(BASE, "hatalar.log")
        mode = "w" if os.path.exists(path) and os.path.getsize(path) > 1_000_000 else "a"
        with open(path, mode, encoding="utf-8") as f:
            f.write("%s %s %s\n%s\n" % (datetime.now().isoformat(timespec="seconds"), where, e, traceback.format_exc()))
    except OSError:
        pass


# ---------------------------------------------------------------- web sunucu
class Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR iki programin ayni portu acmasina izin veriyor; kapat.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


SITE_ORIGINS_PATH = os.path.join(BASE, "site_adresi.txt")
SITE_ORIGINS_DEFAULT = ("https://kervan.kervan.workers.dev",)   # Kervan sitesi
LOCAL_ORIGINS = ("http://127.0.0.1:%d" % PORT, "http://localhost:%d" % PORT)
# Siteden (başka adresten) gelen isteklerde bile yapılamayacak işler
SITE_BLOCKED = ("/api/guncelle", "/api/guild/merkez", "/api/guild/anahtar", "/api/shutdown", "/api/settings/reset")


def site_origins():
    out = list(SITE_ORIGINS_DEFAULT)
    try:
        with open(SITE_ORIGINS_PATH, encoding="utf-8") as f:
            out += [x.strip().rstrip("/") for x in f.read().split() if x.strip().startswith("https://")]
    except OSError:
        pass
    return out


class Handler(BaseHTTPRequestHandler):
    def _origin_ok(self):
        """Kendi penceremiz ya da Kervan sitesi dışındaki sayfaların Kervan'a komut göndermesini engelle."""
        o = (self.headers.get("Origin") or "").rstrip("/")
        if not o:
            ref = self.headers.get("Referer") or ""
            if not ref:
                return "yerel"           # tarayıcı dışı (Data Client, başlatıcı) ya da adres çubuğu
            o = "/".join(ref.split("/")[:3])
        if o in LOCAL_ORIGINS:
            return "yerel"
        if o in site_origins():
            return "site"
        return None

    def _cors(self):
        o = (self.headers.get("Origin") or "").rstrip("/")
        if o and o in site_origins():
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        o = (self.headers.get("Origin") or "").rstrip("/")
        self.send_response(204 if o in site_origins() else 403)
        if o in site_origins():
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _guard(self):
        kim = self._origin_ok()
        if kim is None or (kim == "site" and any(self.path.startswith(x) for x in SITE_BLOCKED)):
            self.send(403, {"ok": False, "hata": "izin", "mesaj": "Bu istek Kervan'a izinli bir sayfadan gelmiyor."})
            return False
        return True

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not (extra and "Cache-Control" in extra):
            self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self._guard():
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            if self.path.startswith("/api/savas/save"):
                return self.send(200, savas_save(body))
            if self.path.startswith("/api/fights"):
                return self.send(200, fights_post(body))
            if self.path.startswith("/api/savas/enc"):
                return self.send(200, savas_enc_sil(body))
            if self.path.startswith("/api/savas/auto"):
                return self.send(200, savas_auto(body))
            if self.path.startswith("/api/kadro"):
                return self.send(200, kadro_post(body))
            if self.path.startswith("/api/guild/merkez"):
                return self.send(200, guild_merkez_post(body))
            if self.path.startswith("/api/guild/anahtar"):
                b = json.loads(body.decode("utf-8") or "{}")
                key = str(b.get("anahtar") or "").strip()
                if not (20 <= len(key) <= 100) or not BEN.get("ad"):
                    return self.send(200, {"ok": False, "mesaj": "Anahtar geçersiz."})
                _anahtar(BEN.get("ad"), key)
                return self.send(200, {"ok": True})
            if self.path.startswith("/api/guild"):
                return self.send(200, guild_post(body))
            if self.path.startswith("/api/guncelle"):
                return self.send(200, upd_post(body))
            if self.path.startswith("/api/savas/reset"):
                kapsam = (json.loads(body.decode("utf-8") or "{}") if body else {}).get("kapsam")
                return self.send(200, savas_reset("dps" if kapsam == "dps" else "hepsi"))
            if self.path.startswith("/api/settings"):
                return self.send(200, settings_post(body))
            if self.path.startswith("/api/ledger"):
                return self.send(200, ledger_post(self.path, body))
            if self.path.startswith("/api/stok"):
                return self.send(200, stok_post(body))
            if self.path.startswith("/api/session"):
                return self.send(200, session_post(body))
            if self.path.startswith("/api/bm/sifirla"):
                return self.send(200, bm_sifirla())
            if self.path.startswith("/api/ext"):
                return self.send(200, ext_post(body))
            if self.path.startswith("/api/"):   # bilinmeyen arayüz işlemi: Data Client verisi sanılıp "OK" denmesin
                return self.send(404, {"ok": False, "hata": "yok", "mesaj": "Bilinmeyen işlem."})
            handle_payload(self.path, body)
            self.send(200, "OK", "text/plain")
        except Exception as e:
            STATS["errors"] += 1
            print("Veri islenemedi:", e)
            log_error(self.path, e)
            if self.path.startswith("/api/"):   # arayüz işlemleri: hata gerçek hata olarak dönsün, "başarılı" sanılmasın
                return self.send(500, {"ok": False, "hata": "sunucu", "mesaj": str(e)[:200]})
            self.send(200, "OK", "text/plain")  # Data Client'i yormamak icin yine OK

    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        if u.path.startswith("/api/") and not self._guard():
            return
        try:
            if u.path.startswith("/icon/"):
                from urllib.parse import unquote
                name = unquote(u.path[6:])
                if name.endswith(".png"):
                    name = name[:-4]
                size = 128 if qs.get("s", ["64"])[0] == "128" else 64
                try:
                    q = min(5, max(1, int(qs.get("q", ["1"])[0])))
                except ValueError:
                    q = 1
                data = get_icon(name, size, q)
                if data is None:
                    return self.send(404, b"", "text/plain")
                return self.send(200, data, "image/png", {"Cache-Control": "max-age=2592000"})
            if u.path in ("/", "/index.html"):
                if "mini" in urllib.parse.parse_qs(u.query, keep_blank_values=True):   # 1.38: oyunun üstünde duran pencere kaldırıldı
                    return self.send(200, MINI_YOK, "text/html; charset=utf-8")
                return self.send(200, load_page(), "text/html; charset=utf-8")
            if u.path == "/api/book":
                return self.send(200, api_book(qs))
            if u.path == "/api/detail":
                return self.send(200, api_detail(qs))
            if u.path == "/api/shutdown" and self.client_address[0] == "127.0.0.1":
                self.send(200, {"ok": True})
                threading.Thread(target=SERVER.shutdown, daemon=True).start()
                return
            if u.path == "/api/itemdata":
                return self.send(200, api_itemdata())
            if u.path == "/api/skilldata":
                # Yetenek veritabanı (ao-bin-dumps'tan derlenmiş); program klasöründeki skilldata.json
                try:
                    with open(os.path.join(BASE, "skilldata.json"), "rb") as f:
                        return self.send(200, f.read(), "application/json; charset=utf-8", {"Cache-Control": "max-age=3600"})
                except OSError:
                    if skilldata_indir():
                        with open(os.path.join(BASE, "skilldata.json"), "rb") as f:
                            return self.send(200, f.read(), "application/json; charset=utf-8", {"Cache-Control": "max-age=3600"})
                    return self.send(404, {"ok": False, "hata": "skilldata.json bulunamadı"})
            if u.path in ("/harita.jpg", "/harita_k2.jpg"):
                ad = u.path[1:]
                yol = os.path.join(BASE, ad)
                if not os.path.exists(yol):
                    eksik_dosya_indir(ad)
                try:
                    with open(yol, "rb") as f:
                        return self.send(200, f.read(), "image/jpeg", {"Cache-Control": "max-age=86400"})
                except OSError:
                    return self.send(404, b"", "text/plain")
            if u.path == "/api/festivals":
                return self.send(200, api_festivals())
            if u.path == "/api/gold":
                return self.send(200, api_gold(qs))
            if u.path == "/api/session":
                return self.send(200, api_session())
            if u.path == "/api/fights":
                return self.send(200, api_fights())
            if u.path == "/api/est":
                return self.send(200, api_est())
            if u.path == "/api/kadro":
                return self.send(200, api_kadro(qs))
            if u.path == "/api/guild":
                return self.send(200, api_guild(qs))
            if u.path == "/api/guild/merkez":
                return self.send(200, {"url": _guild_url()})
            if u.path == "/api/guild/anahtar":
                return self.send(200, {"ad": BEN.get("ad") or "", "anahtar": _anahtar(BEN.get("ad") or "")})
            if u.path in ("/api/kadro/kod", "/api/guild/kod"):
                with open(os.path.join(BASE, "guild_merkez.gs" if "guild" in u.path else "kadro_apps_script.gs"), encoding="utf-8") as f:
                    return self.send(200, f.read(), "text/plain; charset=utf-8")
            if u.path == "/api/guncelle":
                return self.send(200, dict({k: v for k, v in UPD.items() if k != "files"}, n=len(UPD["files"])))
            if u.path == "/api/karakter":
                return self.send(200, api_karakter())
            if u.path == "/api/savas":
                return self.send(200, api_savas())
            if u.path == "/api/settings":
                return self.send(200, api_settings())
            if u.path == "/api/ext":
                return self.send(200, {"enabled": EXT["enabled"], "region": EXT["region"], "error": EXT["error"],
                                       "want": len(EXT["want"]), "have": len(EXT["last"])})
            if u.path == "/api/ledger":
                return self.send(200, api_ledger(qs))
            if u.path == "/api/stok":
                return self.send(200, stok_get())
            if u.path == "/api/status":
                return self.send(200, api_status())
            if u.path == "/api/export.csv":
                name = "albion_fiyatlar_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M")
                return self.send(200, export_csv(qs), "text/csv; charset=utf-8",
                                 {"Content-Disposition": 'attachment; filename="%s"' % name})
            self.send(404, {"error": "yok"})
        except Exception as e:
            self.send(500, {"error": str(e)})


PAGE_PATH = os.path.join(BASE, "arayuz.html")
ICON_DIR = os.path.join(BASE, "resimler")
ICON_SEM = threading.Semaphore(8)
ICON_RE = re.compile(r"[A-Za-z0-9_@]{1,90}")


def get_icon(name, size, quality):
    """Esya resmi: once yerel klasor, yoksa Albion'un resmi resim sunucusundan bir kez indirip kaydet.
    Disari sadece esya kodu gider."""
    if not ICON_RE.fullmatch(name):
        return None
    fn = os.path.join(ICON_DIR, "%s_%d_%d.png" % (name.replace("@", "-"), size, quality))
    try:
        with open(fn, "rb") as f:
            return f.read()
    except OSError:
        pass
    url = "https://render.albiononline.com/v1/item/%s.png?size=%d&quality=%d" % (name, size, quality)
    with ICON_SEM:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Kervan/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read()
        except Exception:
            return None
    if not data.startswith(b"\x89PNG"):
        return None
    try:
        os.makedirs(ICON_DIR, exist_ok=True)
        tmp = fn + ".tmp%d" % threading.get_ident()
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, fn)
    except OSError:
        pass
    return data


MINI_YOK = """<!doctype html><meta charset="utf-8"><title>Kervan</title>
<body style="background:#0f1218;color:#e8ebf2;font:15px system-ui;padding:24px;line-height:1.6">
<h3>Kervan Mini kaldırıldı</h3><p>Oyunun üstünde duran küçük pencere artık yok. Her şey Kervan'ın kendi penceresinde.<br>
Bu pencereyi kapatabilirsin.</p><p style="opacity:.7">Kervan Mini has been removed. Everything is in the main Kervan window; you can close this one.</p>"""


def load_page():
    # Arayuz ayri dosyada: degisince programi yeniden baslatmak gerekmez.
    try:
        with open(PAGE_PATH, encoding="utf-8") as f:
            return f.read()
    except OSError:
        pass
    if eksik_dosya_indir("arayuz.html"):
        try:
            with open(PAGE_PATH, encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
    site = (site_origins() or [""])[0]
    yonlen = ("<meta http-equiv='refresh' content='6;url=%s'>" % html.escape(site)) if site else ""
    return ("<meta charset='utf-8'>" + yonlen + "<body style='font-family:sans-serif;max-width:680px;margin:40px auto'>"
            "<h2>Kervan'ın arayüz dosyası (arayuz.html) bu bilgisayarda yok</h2>"
            + (("<p style='font-size:1.15em'>Kervan çalışıyor. Arayüz birkaç saniye içinde <b>Kervan sitesinde</b> açılacak; "
                "fiyatların, DPS meter ve ayarların orada da aynı. Açılmazsa: <a href='%s'>%s</a></p>") % (html.escape(site), html.escape(site))
               if site else "")
            + "<p>Klasör: <code>%s</code></p><ul>"
            "<li>Dosya kurulumdan sonra kaybolduysa büyük olasılıkla <b>antivirüs</b> kaldırdı: Windows Güvenliği → "
            "Virüs ve tehdit koruması → Koruma geçmişi'ne bak. Kervan oradaysa yanlış alarm olarak bildirebilirsin.</li>"
            "<li>Zip'i açmadan içinden çalıştırdıysan: zip'e sağ tıkla → <b>Tümünü ayıkla</b>.</li>"
            "<li>Kurulum programını tekrar çalıştırıp <b>Temiz kurulum</b>'u seçebilirsin: "
            "https://github.com/Whoma06/kervan/releases/latest/download/KervanKurulum.exe</li></ul>"
            % html.escape(BASE))


# ---------------------------------------------------------------- baslat
def main():
    init_db()
    fix_unknown_locations()
    portal_birlestir()
    load_items()
    threading.Thread(target=items_background, daemon=True).start()
    threading.Thread(target=itemdata_background, daemon=True).start()
    threading.Thread(target=ext_loop, daemon=True).start()
    threading.Thread(target=backup_loop, daemon=True).start()
    threading.Thread(target=mail_log_loop, daemon=True).start()
    threading.Thread(target=spells_background, daemon=True).start()
    krk_yukle()
    threading.Thread(target=ach_background, daemon=True).start()
    threading.Thread(target=adc_update_loop, daemon=True).start()
    session_load()
    _ben_yukle()
    threading.Thread(target=session_loop, daemon=True).start()
    _shortcut_migrate()
    threading.Thread(target=upd_loop, daemon=True).start()
    threading.Thread(target=nabiz_loop, daemon=True).start()
    try:
        with open(os.path.join(BASE, "etkinlikler.json"), encoding="utf-8") as f:
            FESTIVALS.update(json.load(f))
    except (OSError, ValueError):
        pass
    global SERVER
    srv = None
    for attempt in range(2):
        try:
            srv = Server(("127.0.0.1", PORT), Handler)
            break
        except OSError:
            if attempt == 0:  # eski surum aciksa kapatmayi dene
                try:
                    urllib.request.urlopen("http://127.0.0.1:%d/api/shutdown" % PORT, timeout=3).read()
                    time.sleep(1.5)
                except Exception:
                    pass
    if srv is None:
        print("Port %d dolu. Eski kayit penceresi acik olabilir; onu kapatip tekrar dene." % PORT)
        input("Kapatmak icin Enter...")
        return
    SERVER = srv
    url = "http://127.0.0.1:%d" % PORT
    print("=" * 60)
    print(" Kervan calisiyor:  " + url)
    print(" Veriler: " + DB_PATH)
    print(" Bu pencereyi KAPATMA. Kapatinca kayit durur.")
    print("=" * 60)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: open_app(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    session_save()
    if OYUN["gonderilen"] and OYUN["gonderilen"][1]:
        _nabiz(False, timeout=3)  # Kervan kapanıyor: guild'de oyunda görünme
    # veritabanini duzgun kapat (WAL dosyasini ana dosyaya yaz)
    try:
        with db_lock:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
