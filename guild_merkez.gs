/**
 * Kervan – Guild merkezi
 *
 * Bütün Kervan kullanıcılarının guild sayfası bu tek kodla çalışır. Her guild yalnızca kendi
 * satırlarını görür ve değiştirir. Üyelik Albion'un resmi oyuncu arama servisiyle kontrol edilir:
 * istekte gelen karakter gerçekten o guild'de değilse hiçbir şey gösterilmez.
 * Guild isterse bir şifre koyabilir; o zaman şifreyi bilmeyen üye de göremez.
 *
 * KURULUM (bir kez, sadece Kervan'ı dağıtan kişi):
 * 1) script.google.com > Yeni proje (ya da bir E-Tablo'da Uzantılar > Apps Script).
 * 2) Düzenleyicideki her şeyi silip bu dosyayı yapıştır, KAYDET (Ctrl+S).
 *    Bağımsız projede liste için "Kervan Guild Merkezi" adlı E-Tablo Drive'ında kendiliğinden oluşur.
 * 3) Üstteki fonksiyon listesinden "kurulum"u seç, ▶ Çalıştır'a bas, izinleri onayla
 *    (Gelişmiş > ... (güvenli değil) git > İzin ver). Altta "Kurulum tamam" yazmalı.
 * 4) Dağıt > Yeni dağıtım > ⚙️ > Web uygulaması. "Şu kullanıcı olarak çalıştır: Ben",
 *    "Erişimi olanlar: Herkes". Dağıt, Web uygulaması URL'sini kopyala.
 * 5) URL'yi tarayıcıda aç: "Kervan Guild Merkezi çalışıyor" yazmalı. Sonra URL'yi Kervan'a yapıştır.
 * Kodu değiştirirsen: Dağıt > Dağıtımları yönet > düzenle > Sürüm: Yeni sürüm > Dağıt (URL aynı kalır).
 */

var SUTUNLAR = ['guild', 'id', 'grup', 'sira', 'rol', 'oyuncu', 'build', 'silah', 'yan', 'kafa', 'zirh', 'ayak',
                'pelerin', 'yemek', 'iksir', 'not', 'guncelleyen', 'zaman'];
var API = { europe: 'https://gameinfo-ams.albiononline.com', americas: 'https://gameinfo.albiononline.com',
            asia: 'https://gameinfo-sgp.albiononline.com' };

/** E-Tabloya bağlı script'te o tabloyu, bağımsız script'te kendi oluşturduğu "Kervan Guild Merkezi" tablosunu kullanır. */
function tablo_() {
  var ss = null;
  try { ss = SpreadsheetApp.getActiveSpreadsheet(); } catch (e) {}
  if (ss) return ss;
  var props = PropertiesService.getScriptProperties(), id = props.getProperty('TABLO_ID');
  if (id) { try { return SpreadsheetApp.openById(id); } catch (e) {} }
  ss = SpreadsheetApp.create('Kervan Guild Merkezi');
  props.setProperty('TABLO_ID', ss.getId());
  return ss;
}

function sayfa_(ad, basliklar) {
  var ss = tablo_();
  var sh = ss.getSheetByName(ad);
  if (!sh) {
    sh = ss.insertSheet(ad);
    sh.getRange(1, 1, 1, basliklar.length).setValues([basliklar]).setFontWeight('bold');
    sh.setFrozenRows(1);
  }
  return sh;
}
function kadroSayfa_() { return sayfa_('Kadro', SUTUNLAR); }
function uyeSayfa_() { return sayfa_('Uyeler', ['guild', 'ad', 'son', 'ittifak']); }
function guildSayfa_() { return sayfa_('Gildler', ['guild', 'sifre', 'koyan', 'zaman']); }

function cevap_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function ozet_(s) { return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, 'kervan|' + s)); }
function anahtar_(s) { return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, s)); }

/** Karakter gerçekten bu guild'de mi? Albion resmi servisi; sonuç 6 saat önbellekte. */
function uyeMi_(ad, guild, bolge) {
  var cache = CacheService.getScriptCache();
  var k = 'u' + anahtar_(bolge + '|' + ad.toLowerCase());
  var g = cache.get(k);
  if (g === null) {
    var host = API[bolge] || API.europe;
    try {
      var r = UrlFetchApp.fetch(host + '/api/gameinfo/search?q=' + encodeURIComponent(ad), { muteHttpExceptions: true });
      if (r.getResponseCode() !== 200) return null;          // servis cevap vermedi
      var d = JSON.parse(r.getContentText());
      g = '';
      (d.players || []).forEach(function (p) { if (String(p.Name).toLowerCase() === ad.toLowerCase()) g = p.GuildName || ''; });
      cache.put(k, g, 21600);
    } catch (e) { return null; }
  }
  return g === guild;
}

function guildSifresi_(guild) {
  var sh = guildSayfa_(), n = sh.getLastRow() - 1;
  if (n < 1) return null;
  var v = sh.getRange(2, 1, n, 4).getValues();
  for (var i = 0; i < v.length; i++) if (v[i][0] === guild) return { satir: i + 2, sifre: String(v[i][1] || '') };
  return null;
}

function satirlar_(guild) {
  var cache = CacheService.getScriptCache(), ck = 'k' + anahtar_(guild);
  var c = cache.get(ck);
  if (c) return JSON.parse(c);
  var sh = kadroSayfa_(), n = sh.getLastRow() - 1, out = [];
  if (n > 0) {
    var v = sh.getRange(2, 1, n, SUTUNLAR.length).getDisplayValues();
    for (var i = 0; i < v.length; i++) {
      if (v[i][0] !== guild) continue;
      var r = {};
      for (var j = 1; j < SUTUNLAR.length; j++) r[SUTUNLAR[j]] = v[i][j];
      out.push(r);
    }
  }
  try { cache.put(ck, JSON.stringify(out), 30); } catch (e) {}
  return out;
}

function uyeler_(guild, ad, ittifak) {
  var cache = CacheService.getScriptCache(), now = new Date().getTime();
  var sh = uyeSayfa_();
  var pk = 'p' + anahtar_(guild + '|' + ad);
  if (!cache.get(pk)) {                         // dakikada bir "son görülme" yaz
    cache.put(pk, '1', 60);
    var n = sh.getLastRow() - 1, bulundu = false;
    if (n > 0) {
      var v = sh.getRange(2, 1, n, 2).getValues();
      for (var i = 0; i < v.length; i++) if (v[i][0] === guild && v[i][1] === ad) {
        sh.getRange(i + 2, 3, 1, 2).setValues([[now, ittifak || '']]); bulundu = true; break;
      }
    }
    if (!bulundu) sh.appendRow([guild, ad, now, ittifak || '']);
    cache.remove('m' + anahtar_(guild));
  }
  var mk = 'm' + anahtar_(guild), m = cache.get(mk);
  if (m) return JSON.parse(m);
  var out = [], n2 = sh.getLastRow() - 1;
  if (n2 > 0) {
    var w = sh.getRange(2, 1, n2, 3).getValues();
    for (var j = 0; j < w.length; j++) if (w[j][0] === guild) out.push({ ad: w[j][1], son: Number(w[j][2]) || 0 });
  }
  try { cache.put(mk, JSON.stringify(out), 20); } catch (e) {}
  return out;
}

function kontrol_(p) {
  var ad = String(p.ad || '').trim(), guild = String(p.guild || '').trim(), bolge = String(p.bolge || 'europe');
  if (!ad) return { ok: false, hata: 'karakter' };
  if (!guild) return { ok: false, hata: 'guildyok' };
  var u = uyeMi_(ad, guild, bolge);
  if (u === null) return { ok: false, hata: 'servis' };
  if (!u) return { ok: false, hata: 'uyedegil' };
  var gs = guildSifresi_(guild);
  if (gs && gs.sifre && gs.sifre !== ozet_(String(p.sifre || ''))) return { ok: false, hata: 'sifre', sifreli: true };
  return { ok: true, ad: ad, guild: guild, sifreli: !!(gs && gs.sifre) };
}

/** Dağıtmadan önce bir kez çalıştır: sayfaları oluşturur ve gereken izinleri ister. */
function kurulum() {
  kadroSayfa_(); uyeSayfa_(); guildSayfa_();
  var r = UrlFetchApp.fetch(API.europe + '/api/gameinfo/search?q=albion', { muteHttpExceptions: true });
  CacheService.getScriptCache().put('kurulum', '1', 60);
  Logger.log('Kurulum tamam. Liste tablosu: ' + tablo_().getUrl() + ' · Albion servisi: ' + r.getResponseCode() +
             '. Şimdi Dağıt > Yeni dağıtım > Web uygulaması.');
}

function doGet(e) {
  var p = (e && e.parameter) || {};
  if (!p.ad && !p.guild) return cevap_({ ok: true, merkez: 'Kervan Guild Merkezi çalışıyor', surum: 2 });
  var k = kontrol_(p);
  if (!k.ok) return cevap_(k);
  return cevap_({ ok: true, guild: k.guild, sifreli: k.sifreli, rows: satirlar_(k.guild),
                  uyeler: uyeler_(k.guild, k.ad, p.ittifak), zaman: new Date().getTime() });
}

function doPost(e) {
  var b = {};
  try { b = JSON.parse(e.postData.contents); } catch (x) { return cevap_({ ok: false, hata: 'istek' }); }
  var k = kontrol_(b);
  if (!k.ok) return cevap_(k);
  var lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    var guild = k.guild, simdi = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd.MM HH:mm');
    if (b.islem === 'sifre') {                      // guild şifresi koy / değiştir / kaldır
      var gs = guildSifresi_(guild), yeni = String(b.yeni || '');
      var deger = yeni ? ozet_(yeni) : '';
      if (gs) guildSayfa_().getRange(gs.satir, 2, 1, 3).setValues([[deger, k.ad, simdi]]);
      else guildSayfa_().appendRow([guild, deger, k.ad, simdi]);
    } else {
      var sh = kadroSayfa_(), n = sh.getLastRow() - 1, satir = -1, id = '';
      if (b.islem === 'kaydet') id = (b.satir && b.satir.id) || Utilities.getUuid().slice(0, 8);
      else if (b.islem === 'sil') id = String(b.id || '');
      else return cevap_({ ok: false, hata: 'islem' });
      if (n > 0) {
        var v = sh.getRange(2, 1, n, 2).getValues();
        for (var i = 0; i < v.length; i++) if (v[i][0] === guild && v[i][1] === id) { satir = i + 2; break; }
      }
      if (b.islem === 'sil') {
        if (satir > 0) sh.deleteRow(satir);
      } else {
        var d = b.satir || {};
        var vals = SUTUNLAR.map(function (c) {
          if (c === 'guild') return guild;
          if (c === 'id') return id;
          if (c === 'guncelleyen') return k.ad;
          if (c === 'zaman') return simdi;
          var s = d[c] == null ? '' : String(d[c]);
          if (/^[=+\-@]/.test(s)) s = "'" + s;
          return s.slice(0, 300);
        });
        if (satir > 0) sh.getRange(satir, 1, 1, SUTUNLAR.length).setValues([vals]);
        else sh.appendRow(vals);
      }
      CacheService.getScriptCache().remove('k' + anahtar_(guild));
    }
  } finally {
    lock.releaseLock();
  }
  var gs2 = guildSifresi_(k.guild);
  return cevap_({ ok: true, guild: k.guild, sifreli: !!(gs2 && gs2.sifre), rows: satirlar_(k.guild),
                  uyeler: uyeler_(k.guild, k.ad, b.ittifak), zaman: new Date().getTime() });
}
