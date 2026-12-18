/**
 * Kervan – ortak Kadro (build ve rol listesi)
 *
 * Bu kod, Google E-Tablo'daki "Kadro" sayfasını Kervan'a bağlar.
 * Kervan kullanan herkes aynı listeyi görür; biri değiştirince birkaç saniyede herkeste değişir.
 * E-Tablo'da elle yapılan değişiklikler de Kervan'a gelir.
 *
 * KURULUM (bir kez, ~3 dakika):
 * 1) Google E-Tablo'da yeni bir tablo aç (sheets.new).
 * 2) Uzantılar > Apps Script. Açılan sayfadaki kodu tamamen silip bu dosyanın içeriğini yapıştır.
 * 3) Aşağıdaki TAKIM_SIFRESI'ni değiştir (takımına vereceğin şifre). Kaydet (Ctrl+S).
 * 4) Dağıt > Yeni dağıtım > tür: Web uygulaması.
 *      Şu kullanıcı olarak çalıştır: Ben
 *      Erişimi olanlar: Herkes
 *    Dağıt'a bas, Google'ın izin ekranını onayla, çıkan "Web uygulaması URL'si"ni kopyala.
 * 5) Kervan > Kadro > Ayarlar'a bu adresi ve takım şifresini yapıştır.
 *    Takımındakilere de aynı adresi ve şifreyi ver.
 *
 * Güvenlik: Adresi ve şifreyi bilen herkes listeyi değiştirebilir; sadece takımınla paylaş.
 * Bu kod yalnızca bu tablodaki "Kadro" sayfasını okur ve yazar; başka hiçbir şeye dokunmaz.
 */

var TAKIM_SIFRESI = 'buraya-takim-sifresi';
var SAYFA = 'Kadro';
var SUTUNLAR = ['id', 'grup', 'sira', 'rol', 'oyuncu', 'build', 'silah', 'yan', 'kafa', 'zirh', 'ayak',
                'pelerin', 'yemek', 'iksir', 'not', 'guncelleyen', 'zaman'];
var BASLIKLAR = ['id', 'Grup / etkinlik', 'Sıra', 'Rol', 'Oyuncu', 'Build adı', 'Silah', 'Yan el', 'Kafa', 'Zırh',
                 'Ayakkabı', 'Pelerin', 'Yemek', 'İksir', 'Not', 'Son değiştiren', 'Zaman'];

function sayfa_() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SAYFA);
  if (!sh) {
    sh = ss.insertSheet(SAYFA);
  }
  if (sh.getLastRow() < 1) {
    sh.getRange(1, 1, 1, BASLIKLAR.length).setValues([BASLIKLAR]).setFontWeight('bold');
    sh.setFrozenRows(1);
    sh.hideColumns(1);
  }
  return sh;
}

function oku_() {
  var sh = sayfa_();
  var n = sh.getLastRow() - 1;
  var rows = [];
  if (n > 0) {
    var vals = sh.getRange(2, 1, n, SUTUNLAR.length).getDisplayValues();
    for (var i = 0; i < vals.length; i++) {
      var r = {};
      var bos = true;
      for (var c = 0; c < SUTUNLAR.length; c++) {
        r[SUTUNLAR[c]] = vals[i][c];
        if (c > 0 && c < 15 && vals[i][c] !== '') bos = false;
      }
      if (bos) continue;
      if (!r.id) {                       // E-Tablo'da elle eklenen satıra kimlik ver
        r.id = Utilities.getUuid().slice(0, 8);
        sh.getRange(i + 2, 1).setValue(r.id);
      }
      r._satir = i + 2;
      rows.push(r);
    }
  }
  return rows;
}

function cevap_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  var p = (e && e.parameter) || {};
  if (p.key !== TAKIM_SIFRESI) return cevap_({ ok: false, hata: 'sifre' });
  var rows = oku_().map(function (r) { delete r._satir; return r; });
  return cevap_({ ok: true, rows: rows, zaman: new Date().getTime() });
}

function doPost(e) {
  var b = {};
  try { b = JSON.parse(e.postData.contents); } catch (x) { return cevap_({ ok: false, hata: 'istek' }); }
  if (b.key !== TAKIM_SIFRESI) return cevap_({ ok: false, hata: 'sifre' });
  var lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    var sh = sayfa_();
    var rows = oku_();
    var bul = function (id) { for (var i = 0; i < rows.length; i++) if (rows[i].id === id) return rows[i]; return null; };
    var kim = String(b.kim || '').slice(0, 40);
    var simdi = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd.MM HH:mm');
    if (b.islem === 'sil') {
      var r = bul(b.id);
      if (r) sh.deleteRow(r._satir);
    } else if (b.islem === 'kaydet') {
      var d = b.satir || {};
      var id = d.id || Utilities.getUuid().slice(0, 8);
      var vals = SUTUNLAR.map(function (k) {
        if (k === 'id') return id;
        if (k === 'guncelleyen') return kim;
        if (k === 'zaman') return simdi;
        var v = d[k] == null ? '' : String(d[k]);
        if (/^[=+\-@]/.test(v)) v = "'" + v;       // formül olarak çalışmasın
        return v.slice(0, 300);
      });
      var mevcut = bul(id);
      if (mevcut) sh.getRange(mevcut._satir, 1, 1, SUTUNLAR.length).setValues([vals]);
      else sh.appendRow(vals);
    }
  } finally {
    lock.releaseLock();
  }
  var son = oku_().map(function (r) { delete r._satir; return r; });
  return cevap_({ ok: true, rows: son, zaman: new Date().getTime() });
}
