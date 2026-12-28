"""DKKY – NIMV çalışması veri formu (Streamlit + Google Sheets)."""
import datetime as dt
import hmac
import time

import streamlit as st

from alanlar import BOLUMLER
from depo import Depo, anahtar, hata_acikla, servis_bilgisi, simdi, tablo_kimligi, tc_gecerli
from hesap import hesapla

st.set_page_config(page_title="DKKY – NIMV veri formu", page_icon="🫀", layout="centered")
S = st.session_state
ADLAR = [ad for ad, _ in BOLUMLER]
OTURUM_DK = 60
GOSTER = {  # bölüm: [(kod, kısa ad, ondalık)]
    "Barthel (varıştaki durum)": [("barthel", "Barthel", 0)],
    "CFS (yalnız 65 yaş ve üstü; 2 hafta önceki durum)": [("cfs_oto", "Otomatik öneri", 0), ("cfs", "Kullanılan CFS", 0)],
    "MEESSI-AHF (acile varış)": [("meessi", "MEESSI-AHF", 3), ("meessi_risk", "30 gün ölüm riski (%)", 1)],
    "Updated HACOR ek bilgileri": [("uhacor_0", "Updated HACOR 0. dk", 1), ("uhacor_120", "Updated HACOR 120. dk", 1)],
    "0. dakika (NIMV'den hemen önce)": [("hacor_0", "HACOR", 0), ("uhacor_0", "Updated HACOR", 1), ("rox_0", "ROX", 2), ("si_0", "Şok indeksi", 2)],
    "120. dakika (NIMV altında)": [("hacor_120", "HACOR", 0), ("uhacor_120", "Updated HACOR", 1), ("rox_120", "ROX", 2), ("d_rox", "Δ ROX", 2), ("d_hacor", "Δ HACOR", 0), ("laktat_klirens", "Laktat klirensi (%)", 1)],
    "Diürez (ilk furosemid – 120. dk)": [("furo_mg", "Furosemid (mg)", 0), ("furo_mg_saat", "Furosemid (mg/saat)", 1), ("idrar_saat", "İdrar (cc/saat)", 0), ("idrar_40mg", "cc/saat, 40 mg başına", 1)],
    "EKO": [("ef_grup", "EF grubu", 0)],
    "Sonlanımlar": [("entub_saat", "Entübasyona süre (saat)", 1), ("nimv_basarisiz", "NIMV başarısızlığı", 0), ("olum30", "30 günlük ölüm", 0), ("yatis_gun", "Kalış (gün)", 1)],
}


# ---------- ayarlar ve bağlantı ----------
def ayar(ad):
    try:
        return st.secrets[ad]
    except (KeyError, FileNotFoundError):
        return None


def sifresiz():
    """Şifre ekranı yalnız Secrets'ta açıkça istenirse kalkar; uygulama Streamlit'te 'Only specific people' olmalıdır."""
    return ayar("sifresiz_giris") is True


def ayarlari_denetle():
    eksik = [a for a in ("tablo_id", "kimlik_sifresi", "servis_hesabi") + (() if sifresiz() else ("kullanicilar",)) if not ayar(a)]
    if eksik:
        st.error("Uygulama ayarları eksik: " + ", ".join(eksik) + ". README'deki 'Secrets' adımını tamamlayın.")
        st.stop()
    if len(ayar("kimlik_sifresi")) < 32 or "DEGISTIR" in ayar("kimlik_sifresi") or (not sifresiz() and any("DEGISTIR" in str(p) for p in ayar("kullanicilar").values())):
        st.error("Secrets içindeki örnek şifreler değiştirilmemiş. 'kimlik_sifresi' en az 32 karakter olmalı.")
        st.stop()


@st.cache_resource(show_spinner="Google Sheets'e bağlanılıyor…")
def depo():
    return Depo(ayar("servis_hesabi"), ayar("tablo_id"))


def acikla(e):
    try:
        eposta = servis_bilgisi(ayar("servis_hesabi")).get("client_email", "")
    except Exception:
        eposta = ""
    return hata_acikla(e, eposta)


def baglanti_testi():
    try:
        depo.clear()
        d = depo()
        d.sina()
        n = len(d.hastalar())
    except Exception as e:
        ne, ham = acikla(e)
        st.error("Tabloya yazılamadı. " + ne)
        st.code(ham, wrap_lines=True)
    else:
        st.success(f"Tabloya yazıldı ve geri okundu. 'Veri' sekmesinde {n} hasta var.")
        st.link_button("Yazılan tabloyu aç", f"https://docs.google.com/spreadsheets/d/{tablo_kimligi(ayar('tablo_id'))}/edit#gid={d.veri.id}")
        st.caption("Hastalar tablonun altındaki 'Veri' sekmesindedir; ilk açılan 'Sayfa1' boş kalır.")


@st.cache_resource
def denemeler():
    return {}


def giris():
    st.title("DKKY – NIMV veri formu")
    with st.form("giris"):
        ad = st.text_input("Kullanıcı adı").strip()
        sifre = st.text_input("Şifre", type="password")
        if st.form_submit_button("Giriş", type="primary"):
            sayac = denemeler()
            hata, son = sayac.get(ad, (0, 0))
            if hata >= 5 and time.time() - son < 300:
                st.error("Çok fazla hatalı deneme. 5 dakika sonra yeniden deneyin.")
                return
            dogru = ayar("kullanicilar").get(ad)
            if dogru is not None and hmac.compare_digest(str(dogru).encode(), sifre.encode()):
                sayac.pop(ad, None)
                S.kullanici, S.son_islem = ad, time.time()
                st.rerun()
            sayac[ad] = ((0 if hata >= 5 else hata) + 1, time.time())
            st.error("Kullanıcı adı veya şifre hatalı.")


# ---------- hasta ----------
def hasta_yukle(sistem, veri):
    hasta_kapat()
    S.hasta, S.kayitli, S.taslak = sistem, dict(veri), dict(veri)
    S.bolum = sistem["son_bolum"] if sistem["son_bolum"] in ADLAR else ADLAR[0]


def hasta_kapat():
    for k in [k for k in S if k.startswith("w_")] + ["hasta", "kayitli", "taslak", "bolum", "yarim", "yeni_anahtar", "yeni_no"]:
        S.pop(k, None)


def topla(bolum):
    """Ekrandaki değerleri taslağa alır; tarihi olup saati olmayan (veya tersi) alanları S.yarim'a yazar."""
    yarim = []
    for kod, etiket, tur, *_ in dict(BOLUMLER)[bolum]:
        if tur == "zaman":
            if f"w_{kod}_t" in S:
                t, s = S[f"w_{kod}_t"], S[f"w_{kod}_s"]
                if (t is None) != (s is None):
                    yarim.append(etiket)
                else:
                    S.taslak[kod] = dt.datetime.combine(t, s).replace(second=0, microsecond=0) if t else None
        elif f"w_{kod}" in S:
            S.taslak[kod] = S[f"w_{kod}"]
    S.yarim = yarim


def degisenler():
    return {k: v for k, v in S.taslak.items() if v != S.kayitli.get(k)}


def kaydet(bolum=None):
    """Değişiklikleri Google Sheets'e yazar. Başarısızsa taslak ekranda kalır."""
    topla(S.bolum)
    if S.yarim:
        S.mesaj = ("error", "Tarih ve saati birlikte girin: " + ", ".join(S.yarim))
        return False
    d = degisenler()
    try:
        if d:
            S.kayitli = depo().kaydet(S.hasta["hasta_anahtar"], d, bolum or S.bolum, S.kullanici)
            S.taslak = dict(S.kayitli)
            S.mesaj = ("success", f"Kaydedildi ({len(d)} alan, {simdi():%H:%M}).")
    except Exception as e:  # ağ, kota, yetki
        S.mesaj = ("error", "KAYDEDİLEMEDİ, veriler yalnız ekranda duruyor. " + "\n\nAyrıntı: ".join(acikla(e)))
        return False
    return True


def bolume_git(yeni):
    if kaydet(yeni):
        S.bolum = yeni
        for k in [k for k in S if k.startswith("w_")]:
            S.pop(k)


def kaydet_kapat():
    if kaydet():
        hasta_kapat()


def simdi_yaz(kod):
    z = simdi()
    S[f"w_{kod}_t"], S[f"w_{kod}_s"] = z.date(), z.time()


def hasta_sec():
    st.title("Hasta seçimi")
    st.caption("Kimlik numarasını yazın. Hasta kayıtlıysa form kaldığı yerden açılır, değilse yeni kayıt oluşturursunuz.")
    tur = st.radio("Kimlik türü", ["T.C. kimlik no", "Diğer (pasaport / protokol no)"], horizontal=True)
    tc = tur.startswith("T.C.")
    with st.form("ara"):
        no = st.text_input("Kimlik numarası", max_chars=11 if tc else 30, autocomplete="off").strip().upper()
        ara = st.form_submit_button("Hastayı aç", type="primary")
    if ara:
        S.pop("yeni_anahtar", None)
        if tc and not tc_gecerli(no):
            st.error("Geçerli bir T.C. kimlik numarası değil. 11 haneyi kontrol edin.")
        elif len(no) < 4:
            st.error("Numara en az 4 karakter olmalı.")
        else:
            a = anahtar("TC" if tc else "DIGER", no, ayar("kimlik_sifresi"))
            if h := depo().ac("hasta_anahtar", a):
                if not h[0]["kimlik_no"]:
                    depo().kimlik_ekle(a, no)
                hasta_yukle(*h)
                st.rerun()
            S.yeni_anahtar, S.yeni_no = a, no
    if S.get("yeni_anahtar"):
        st.warning("Bu numarayla kayıtlı hasta yok.")
        if st.button("Yeni hasta kaydı oluştur"):
            depo().yeni(S.yeni_anahtar, S.yeni_no, S.kullanici)
            hasta_yukle(*depo().ac("hasta_anahtar", S.yeni_anahtar))
            st.rerun()

    st.divider()
    if st.toggle("Kayıtlı hastaları göster"):
        liste = depo().hastalar()
        if not liste:
            st.info("Henüz hasta yok.")
            return
        bugun = simdi()

        def gun30(s):
            try:
                n = dt.datetime.strptime(str(s.get("nimv_bas"))[:16], "%Y-%m-%d %H:%M")
            except ValueError:
                return ""
            if s.get("olum30") not in ("", None):
                return "Tamam"
            kalan = (n + dt.timedelta(days=30) - bugun).days
            return "Aranmalı" if kalan < 0 else f"{kalan} gün sonra"

        st.dataframe([{"Çalışma no": s["calisma_no"], "NIMV başlangıcı": s.get("nimv_bas", ""), "30. gün": gun30(s),
                       "Eksik": s.get("eksik", ""), "Uyarı": s.get("uyari", "")} for s in liste], hide_index=True)
        sec = st.selectbox("Çalışma numarasıyla aç", [s["calisma_no"] for s in liste], index=None, placeholder="Seçin")
        if sec and st.button("Aç"):
            hasta_yukle(*depo().ac("calisma_no", sec))
            st.rerun()


# ---------- form ----------
def alan_ciz(a):
    kod, etiket, tur, lo, hi, aciklama, sec = a
    k, v, yardim = f"w_{kod}", S.taslak.get(kod), aciklama or None
    if tur == "zaman":
        S.setdefault(k + "_t", v.date() if v else None)
        S.setdefault(k + "_s", v.time() if v else None)
        st.markdown(f"**{etiket}**", help=yardim)
        c = st.columns([3, 2, 2], vertical_alignment="bottom")
        c[0].date_input("Tarih", value=None, key=k + "_t", format="DD.MM.YYYY", min_value=dt.date(2024, 1, 1), max_value=dt.date(2040, 12, 31))
        c[1].time_input("Saat", value=None, key=k + "_s", step=60)
        c[2].button("Şimdi", key="b_" + kod, on_click=simdi_yaz, args=(kod,), width="stretch")
    else:
        S.setdefault(k, v)
        if tur == "secim":
            st.pills(etiket, list(sec), key=k, format_func=sec.get, help=yardim)
        elif tur == "tam":
            st.number_input(etiket, lo, hi, value=None, step=1, key=k, help=yardim, placeholder=f"{lo}–{hi}")
        else:
            st.number_input(etiket, float(lo), float(hi), value=None, step=0.01 if kod.startswith("ph_") else 0.1 if hi <= 100 else 1.0,
                            format="%.2f" if kod.startswith("ph_") else "%g", key=k, help=yardim, placeholder=f"{lo:g}–{hi:g}")


def dolu(bolum):
    a = [x[0] for x in dict(BOLUMLER)[bolum]]
    return sum(S.taslak.get(k) is not None for k in a), len(a)


def form():
    bolum, i = S.bolum, ADLAR.index(S.bolum)
    with st.sidebar:
        st.subheader(S.hasta["calisma_no"])
        for n, ad in enumerate(ADLAR, 1):
            d, t = dolu(ad)
            st.button(f"{n}. {ad.split(' (')[0]} · {d}/{t}", key=f"n_{n}", on_click=bolume_git, args=(ad,), width="stretch",
                      type="primary" if ad == bolum else "secondary")
        st.button("Kaydet ve hastayı kapat", on_click=kaydet_kapat, width="stretch")

    st.caption(f"{S.hasta['calisma_no']} · Bölüm {i + 1}/{len(ADLAR)}")
    st.progress((i + 1) / len(ADLAR))
    st.header(bolum)
    if m := S.pop("mesaj", None):
        getattr(st, m[0])(m[1])
    if bolum.startswith("CFS") and (S.taslak.get("yas") or 0) < 65:
        st.info("Yaş girilmemiş." if S.taslak.get("yas") is None else "Hasta 65 yaşın altında: CFS alınmaz, bu bölümü geçin.")
    else:
        kisa = [a for a in dict(BOLUMLER)[bolum]]
        if bolum == "Sonlanımlar" and S.get("w_entubasyon", S.taslak.get("entubasyon")) != 1:
            kisa = [a for a in kisa if a[0] != "entub_zaman"]
        kol, n = None, 0
        for a in kisa:
            if a[2] == "zaman":
                alan_ciz(a)
                n = 0
            else:
                if n % 2 == 0:
                    kol = st.columns(2)
                with kol[n % 2]:
                    alan_ciz(a)
                n += 1
    topla(bolum)
    if S.yarim:
        st.warning("Tarih ve saat birlikte girilmeli: " + ", ".join(S.yarim))

    s = hesapla(S.taslak)
    if ayar("skorlari_goster") is not False and bolum in GOSTER:
        st.subheader("Hesaplanan")
        g = GOSTER[bolum]
        for b in range(0, len(g), 4):
            for c, (kod, ad, nd) in zip(st.columns(min(4, len(g))), g[b:b + 4]):
                c.metric(ad, "–" if s[kod] is None else f"{s[kod]:.{nd}f}".replace(".", ","))
        for on, kod in (("MEESSI", "meessi_durum"), ("CFS", "cfs_durum")):
            if bolum.startswith(on) and s[kod].startswith("Eksik"):
                st.info(s[kod])
    if s["uyari"]:
        st.warning(s["uyari"].rstrip("; "))

    st.divider()
    d = len(degisenler())
    st.caption(f"Kaydedilmemiş {d} değişiklik var." if d else "Bütün değişiklikler kaydedildi.")
    c = st.columns(3)
    if i:
        c[0].button("← Geri", on_click=bolume_git, args=(ADLAR[i - 1],), width="stretch")
    c[1].button("Kaydet", on_click=kaydet, width="stretch")
    if i < len(ADLAR) - 1:
        c[2].button("Kaydet ve ilerle →", on_click=bolume_git, args=(ADLAR[i + 1],), type="primary", width="stretch")
    else:
        c[2].button("Kaydet ve bitir", on_click=kaydet_kapat, type="primary", width="stretch")


# ---------- akış ----------
ayarlari_denetle()
if "kullanici" in S and time.time() - S.son_islem > OTURUM_DK * 60:
    if "hasta" in S:
        kaydet()
    S.clear()
    st.info("Uzun süre işlem yapılmadığı için oturum kapandı.")
if "kullanici" not in S and sifresiz():
    S.kullanici = "ekip"
if "kullanici" not in S:
    giris()
    st.stop()
S.son_islem = time.time()
try:
    if "hasta" in S:
        form()
    else:
        hasta_sec()
except Exception as e:
    if type(e).__module__.startswith("streamlit"):
        raise
    ne, ham = acikla(e)
    st.error(ne)
    st.code(ham, wrap_lines=True)
with st.sidebar:
    st.caption(f"Kullanıcı: {S.get('kullanici', '')}")
    test = "hasta" not in S and st.button("Google tablosu bağlantı testi")
    if "hasta" not in S and not sifresiz() and st.button("Çıkış"):
        S.clear()
        st.rerun()
if test:
    baglanti_testi()
