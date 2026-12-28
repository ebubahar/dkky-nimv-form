"""Google Sheets kayıt katmanı. Her hasta 'Veri' sekmesinde tek satırdır."""
import datetime as dt
import hashlib
import hmac
import json
import re
import threading
from zoneinfo import ZoneInfo

import gspread
from gspread.utils import ValueInputOption, ValueRenderOption, rowcol_to_a1

from alanlar import BOLUMLER, HESAPLANAN
from hesap import hesapla

TZ = ZoneInfo("Europe/Istanbul")
SISTEM = [("calisma_no", "Çalışma no"), ("kimlik_no", "T.C. kimlik no / protokol no"), ("hasta_anahtar", "Hasta anahtarı (şifreli kimlik)"), ("son_bolum", "Son açılan bölüm"),
          ("ilk_kayit", "İlk kayıt"), ("son_kayit", "Son kayıt"), ("son_kaydeden", "Son kaydeden")]
ALAN = {a[0]: a for _, alanlar in BOLUMLER for a in alanlar}
SUTUNLAR = [k for k, _ in SISTEM] + list(ALAN) + [k for k, _ in HESAPLANAN]
BICIM = "%Y-%m-%d %H:%M"


def simdi():
    return dt.datetime.now(TZ).replace(tzinfo=None, second=0, microsecond=0)


def tc_gecerli(no):
    """T.C. kimlik numarasının kontrol hanelerini doğrular."""
    if not re.fullmatch(r"[1-9][0-9]{10}", no):
        return False
    r = [int(c) for c in no]
    return (sum(r[0:9:2]) * 7 - sum(r[1:8:2])) % 10 == r[9] and sum(r[:10]) % 10 == r[10]


def anahtar(tur, no, gizli):
    """Hastayı bulmak için kimlik numarasından üretilen anahtar."""
    return hmac.new(gizli.encode(), f"{tur}:{no.strip().upper()}".encode(), hashlib.sha256).hexdigest()


def _yaz(v):
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.strftime(BICIM)
    if isinstance(v, float):
        v = round(v, 6)
        return int(v) if v.is_integer() else v
    return v


def _oku(kod, v):
    if v == "" or v is None:
        return None
    tur = ALAN[kod][2]
    try:
        if tur == "zaman":
            return dt.datetime.strptime(str(v)[:16], BICIM)
        x = float(str(v).replace(",", "."))
        return x if tur == "ondalik" else int(x)
    except ValueError:
        return None


def hata_acikla(e, eposta=""):
    """Bağlantı veya yazma hatasını kullanıcının yapacağı işe çevirir."""
    zincir, x = [], e
    while x is not None and len(zincir) < 5:
        zincir.append(x)
        x = x.__cause__ or x.__context__
    ham = " | ".join(f"{type(x).__name__}: {x}" for x in zincir)
    kucuk = ham.lower()
    paylas = f"Google tablosunda Paylaş deyip şu adresi Düzenleyici yapın: {eposta or 'JSON dosyasındaki client_email'}"
    if "jsondecodeerror" in kucuk or "malformederror" in kucuk or "pem" in kucuk:
        ne = "Secrets'taki servis_hesabi eksik veya bozuk. JSON dosyasının tamamını, { ile } dahil, üç tek tırnağın arasına yeniden yapıştırın."
    elif "not supported for this document" in kucuk:
        ne = "Bağlanan dosya Google E-Tablo değil, Drive'a yüklenmiş bir Excel dosyası. sheets.google.com'da boş bir tablo açın, onu paylaşın ve tablo_id'yi onunkiyle değiştirin."
    elif "has not been used" in kucuk or "is disabled" in kucuk or "service_disabled" in kucuk:
        ne = "Google Sheets API açık değil. Google Cloud'da servis hesabının bulunduğu projede Google Sheets API için Enable deyin, 5 dakika bekleyin."
    elif "invalid_grant" in kucuk:
        ne = "Google anahtarı kabul etmedi. Servis hesabında yeni bir JSON anahtarı oluşturup Secrets'a onu yapıştırın."
    elif "spreadsheetnotfound" in kucuk or "404" in kucuk:
        ne = "Tablo bulunamadı: tablo_id yanlış. Tablo adresinde /d/ ile /edit arasındaki kodu Secrets'a yazın."
    elif "protected" in kucuk:
        ne = "Tabloda korumalı alan var. Korumayı kaldırın."
    elif "permissionerror" in kucuk or "403" in kucuk or "permission" in kucuk:
        ne = "Uygulamanın tabloya yazma izni yok. " + paylas
    elif "429" in kucuk or "quota" in kucuk:
        ne = "Kısa sürede çok istek gönderildi. 1 dakika bekleyip yeniden deneyin."
    else:
        ne = "Beklenmeyen hata. Aşağıdaki ayrıntıyı bildirin."
    return ne, ham[:600]


def servis_bilgisi(deger):
    # strict=False: JSON çift tırnaklı TOML metnine yapıştırıldıysa oluşan gerçek satır sonlarını da kabul eder
    return json.loads(deger, strict=False) if isinstance(deger, str) else dict(deger)


def tablo_kimligi(deger):
    """Kimlik yerine tablo adresinin tamamı yazıldıysa kimliği ayıklar."""
    m = re.search(r"/d/([A-Za-z0-9_-]+)", deger)
    return m.group(1) if m else deger.strip()


class Depo:
    def __init__(self, servis_json, tablo_id):
        self.kitap = gspread.service_account_from_dict(servis_bilgisi(servis_json)).open_by_key(tablo_kimligi(tablo_id))
        self.kilit = threading.Lock()
        self.veri = self._sekme("Veri", len(SUTUNLAR) + 5)
        self.gunluk = self._sekme("Günlük", 5)
        self._basliklari_hazirla()

    def _sekme(self, ad, sutun):
        try:
            return self.kitap.worksheet(ad)
        except gspread.WorksheetNotFound:
            return self.kitap.add_worksheet(title=ad, rows=1000, cols=sutun)

    def _basliklari_hazirla(self):
        mevcut = self.veri.row_values(1)
        yeni = [k for k in SUTUNLAR if k not in mevcut]
        if yeni:  # var olan sütunların yeri korunur, eksikler sona eklenir
            bas = mevcut + yeni
            if self.veri.col_count < len(bas):
                self.veri.resize(cols=len(bas))
            self.veri.update([bas], "A1", value_input_option=ValueInputOption.raw)
            self.veri.freeze(rows=1, cols=1)
        if not self.gunluk.row_values(1):
            self.gunluk.update([["zaman", "kullanici", "calisma_no", "islem", "degisen_alanlar"]], "A1", value_input_option=ValueInputOption.raw)
        try:
            self.kitap.worksheet("Sözlük")
        except gspread.WorksheetNotFound:
            satir = [["kod", "etiket", "bölüm", "değerler"]] + [[k, e, "Sistem", ""] for k, e in SISTEM]
            for ad, alanlar in BOLUMLER:
                for k, e, _, lo, hi, _, sec in alanlar:
                    satir.append([k, e, ad, ", ".join(f"{a}={b}" for a, b in sec.items()) if sec else "" if lo is None else f"{lo}–{hi}"])
            satir += [[k, e, "Hesaplanan", ""] for k, e in HESAPLANAN]
            self.kitap.add_worksheet(title="Sözlük", rows=len(satir) + 10, cols=4).update(satir, "A1", value_input_option=ValueInputOption.raw)

    def sina(self):
        """Günlük sekmesine bir satır yazıp geri okur."""
        damga = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S.%f")
        self.gunluk.append_row([damga, "", "", "bağlantı testi", ""], value_input_option=ValueInputOption.raw)
        if damga not in self.gunluk.col_values(1):
            raise RuntimeError("Yazılan satır tabloda geri okunamadı.")

    def _tablo(self):
        t = self.veri.get_all_values(value_render_option=ValueRenderOption.unformatted)
        bas = t[0]
        return bas, [dict(zip(bas, s + [""] * (len(bas) - len(s)))) for s in t[1:]]

    def hastalar(self):
        return [s for s in self._tablo()[1] if s.get("calisma_no")]

    def ac(self, kosul_kod, deger):
        """Hastayı bulur. (sistem bilgisi, form verisi) ya da None döner."""
        for s in self.hastalar():
            if str(s.get(kosul_kod)) == str(deger):
                return {k: s.get(k, "") for k, _ in SISTEM}, {k: _oku(k, s.get(k)) for k in ALAN}
        return None

    def yeni(self, hasta_anahtar, kimlik_no, kullanici):
        with self.kilit:
            bas, satirlar = self._tablo()
            if any(s.get("hasta_anahtar") == hasta_anahtar for s in satirlar):
                raise ValueError("Bu hasta zaten kayıtlı.")
            nolar = [int(m.group(1)) for s in satirlar if (m := re.fullmatch(r"DKKY-(\d+)", str(s.get("calisma_no"))))]
            no = f"DKKY-{max(nolar, default=0) + 1:03d}"
            z = _yaz(simdi())
            s = {"calisma_no": no, "kimlik_no": kimlik_no, "hasta_anahtar": hasta_anahtar, "ilk_kayit": z, "son_kayit": z, "son_kaydeden": kullanici,
                 "son_bolum": BOLUMLER[0][0]}
            self._satir_yaz(len(satirlar) + 2, [s.get(k, "") for k in bas])
            self._gunluk(kullanici, no, "yeni hasta", "")
        return no

    def kimlik_ekle(self, hasta_anahtar, kimlik_no):
        """Kimlik sütunu eklenmeden önce açılmış hastanın numarasını tamamlar."""
        with self.kilit:
            bas, satirlar = self._tablo()
            for i, s in enumerate(satirlar):
                if s.get("hasta_anahtar") == hasta_anahtar:
                    s["kimlik_no"] = kimlik_no
                    self._satir_yaz(i + 2, [s.get(k, "") for k in bas])

    def kaydet(self, hasta_anahtar, degisen, bolum, kullanici):
        """Yalnız değişen alanları günceller, skorları yeniden hesaplar. Güncel form verisini döner."""
        with self.kilit:
            bas, satirlar = self._tablo()
            for i, s in enumerate(satirlar):
                if s.get("hasta_anahtar") == hasta_anahtar:
                    break
            else:
                raise ValueError("Hasta satırı tabloda bulunamadı.")
            veri = {k: _oku(k, s.get(k)) for k in ALAN} | degisen
            s |= {k: _yaz(v) for k, v in degisen.items()}
            s |= {k: _yaz(v) for k, v in hesapla(veri).items()}
            s |= {"son_bolum": bolum, "son_kayit": _yaz(simdi()), "son_kaydeden": kullanici}
            self._satir_yaz(i + 2, [s.get(k, "") for k in bas])
            self._gunluk(kullanici, s["calisma_no"], "kayıt", ", ".join(degisen))
        return veri

    def _satir_yaz(self, no, degerler):
        if no > self.veri.row_count:
            self.veri.add_rows(500)
        self.veri.update([degerler], f"A{no}:{rowcol_to_a1(no, len(degerler))}", value_input_option=ValueInputOption.raw)

    def _gunluk(self, kullanici, no, islem, alanlar):
        self.gunluk.append_row([simdi().strftime(BICIM), kullanici, no, islem, alanlar], value_input_option=ValueInputOption.raw)
