"""Skor hesapları. Eksik girdide sonuç None döner; kurallar Excel formuyla aynıdır."""
import math

AMPUL_MG = 20      # 1 ampul Lasix
SURE_SAAT = 2      # idrar ve furosemid ölçüm süresi
DOZ_REF_MG = 40    # idrar yanıtı bu furosemid dozuna göre verilir


def _yuv(x, n=0):
    """Excel gibi yarımı yukarı yuvarlar."""
    k = 10 ** n
    return math.copysign(math.floor(abs(x) * k + 0.5 + 1e-9) / k, x)


def _tablo(x, satirlar):
    """satirlar: (alt sınır, puan), küçükten büyüğe."""
    puan = satirlar[0][1]
    for alt, p in satirlar:
        if x >= alt:
            puan = p
    return puan


H_NABIZ = [(0, 0), (121, 1)]
H_PH = [(0, 4), (7.25, 3), (7.30, 2), (7.35, 0)]
H_GKS = [(0, 10), (11, 5), (13, 2), (15, 0)]
H_PF = [(0, 6), (101, 5), (126, 4), (151, 3), (176, 2), (201, 0)]
H_SS = [(0, 0), (31, 1), (36, 2), (41, 3), (46, 4)]

M_SABIT = -5.399
M_TABLO = {
    "barthel": [(0, 1.383), (25, 0.848), (50, 0.420), (75, 0)],
    "sbp_v": [(0, 1.108), (95, 0.923), (110, 0.943), (125, 0.722), (140, 0.421), (155, 0)],
    "yas": [(0, 0), (75, 0.462), (80, 0.554), (85, 0.544), (90, 0.963)],
    "ntprobnp": [(0, 0), (8000, 0.495), (16000, 0.714), (24000, 0.951)],
    "potasyum": [(0, 0.390), (3.5, 0), (5, 0.303), (5.51, 0.736)],
    "ss_v": [(0, 0), (25, 0.297), (30, 0.523)],
    "spo2_v": [(0, 0.512), (85, 0.296), (90, 0.171), (95, 0)],
    "kreatinin": [(0, 0), (1.5, 0.241), (2.5, 0.376)],
    "nyha": [(0, 0), (4, 0.491)],
    "troponin_poz": [(0, 0), (1, 0.557)],
    "dusuk_debi": [(0, 0), (1, 0.390)],
    "aks": [(0, 0), (1, 0.704)],
    "lvh": [(0, 0), (1, 0.464)],
}
M_AD = {"yas": "Yaş", "barthel": "Barthel", "sbp_v": "Varış sistolik TA", "ss_v": "Varış solunum sayısı",
        "spo2_v": "Varış SpO2", "nyha": "NYHA", "dusuk_debi": "Düşük debi", "aks": "AKS", "lvh": "EKG hipertrofi",
        "ntprobnp": "NT-proBNP", "troponin_poz": "Troponin pozitif (0/1)", "kreatinin": "Kreatinin", "potasyum": "Potasyum"}
B_MADDE = ["b_beslenme", "b_banyo", "b_bakim", "b_giyinme", "b_barsak", "b_mesane", "b_tuvalet", "b_transfer",
           "b_mobilite", "b_merdiven"]


def hesapla(d):
    """d: {alan kodu: değer}. Hesaplanan bütün sütunları sözlük olarak verir."""
    g = d.get
    s = {}
    var = lambda *x: all(v is not None for v in x)

    # Barthel
    m = [g(k) for k in B_MADDE]
    s["barthel"] = g("barthel_elle") if g("barthel_elle") is not None else (sum(m) if var(*m) else None)

    # CFS (yalnız 65 yaş ve üstü)
    yas = g("yas")
    oto = None
    if yas is not None and yas >= 65 and g("cfs_badl") is not None:
        badl, iadl = g("cfs_badl"), g("cfs_iadl")
        dort = [g(k) for k in ("cfs_kronik", "cfs_saglik", "cfs_efor", "cfs_aktivite")]
        if g("cfs_terminal") == 1:
            oto = 8 if badl >= 3 else 9
        elif badl >= 3:
            oto = 7
        elif iadl is None:
            oto = None
        elif badl >= 1 or iadl >= 5:
            oto = 6
        elif iadl >= 1:
            oto = 5
        elif var(*dort):
            oto = 4 if dort[0] >= 10 or dort[1] == 3 or dort[2] == 2 else 3 - dort[3]
    s["cfs_oto"] = oto
    cfs = None
    if yas is not None and yas >= 65:
        cfs = g("cfs_klinisyen") if g("cfs_klinisyen") is not None else oto
    s["cfs"] = cfs
    if yas is None:
        durum = "Eksik: Yaş"
    elif yas < 65:
        durum = "65 yaş altı: CFS hesaplanmaz"
    elif cfs is not None:
        durum = "Hesaplandı"
    elif g("cfs_badl") is None:
        durum = "Eksik: Temel GYA sayısı (veya klinisyen puanı)"
    elif g("cfs_iadl") is None:
        durum = "Eksik: Enstrümantal GYA sayısı"
    else:
        durum = "Eksik: " + ", ".join(ad for k, ad in (("cfs_kronik", "Kronik hastalık sayısı"), ("cfs_saglik", "Sağlık algısı"),
                                                       ("cfs_efor", "Çaba sorusu"), ("cfs_aktivite", "Fiziksel aktivite")) if g(k) is None)
    s["cfs_durum"] = durum
    s["cfs_kirilgan"] = None if cfs is None else int(cfs >= 5)

    # MEESSI-AHF
    girdi = {k: (s["barthel"] if k == "barthel" else g(k)) for k in M_AD}
    eksik = [M_AD[k] for k in M_AD if girdi[k] is None]
    s["meessi"] = None if eksik else M_SABIT + sum(_tablo(girdi[k], t) for k, t in M_TABLO.items())
    s["meessi_durum"] = "Eksik: " + ", ".join(eksik) if eksik else "Hesaplandı"
    s["meessi_risk"] = None if eksik else 100 / (1 + math.exp(-s["meessi"]))

    # 0. ve 120. dakika
    for t in ("0", "120"):
        q = lambda k: g(f"{k}_{t}")
        fio2 = q("fio2") if q("fio2") is not None else (min(100, 21 + 4 * q("o2akim")) if q("o2akim") is not None else None)
        pf = q("pao2") / (fio2 / 100) if var(q("pao2"), fio2) else None
        s[f"fio2k_{t}"], s[f"pf_{t}"] = fio2, pf
        s[f"rox_{t}"] = q("spo2") / (fio2 / 100) / q("ss") if var(q("spo2"), fio2, q("ss")) else None
        s[f"si_{t}"] = q("nabiz") / q("sbp") if var(q("nabiz"), q("sbp")) else None
        p = {
            "nabiz": None if q("nabiz") is None else _tablo(q("nabiz"), H_NABIZ),
            "ph": None if q("ph") is None else _tablo(_yuv(q("ph"), 2), H_PH),
            "gks": None if q("gks") is None else _tablo(q("gks"), H_GKS),
            "pf": None if pf is None else _tablo(_yuv(pf), H_PF),
            "ss": None if q("ss") is None else _tablo(q("ss"), H_SS),
        }
        for k, v in p.items():
            s[f"h_{k}_{t}"] = v
        h = sum(p.values()) if var(*p.values()) else None
        s[f"hacor_{t}"] = h
        ek = [g(k) for k in ("sofa2", "pnomoni", "pulm_ards", "immun", "septik_sok")]
        # -4: kardiyojenik ödem; çalışmadaki bütün hastalarda vardır
        u = h + 0.5 * ek[0] + 2.5 * ek[1] - 4 + 3 * ek[2] + 1.5 * ek[3] + 2.5 * ek[4] if var(h, *ek) else None
        s[f"uhacor_{t}"] = u
        s[f"uhacor_grup_{t}"] = None if u is None else 1 if u <= 7 else 2 if u <= 10.5 else 3 if u <= 14 else 4

    # Diürez
    amp, cc = g("furo_ampul"), g("idrar_cc")
    s["furo_mg"] = None if amp is None else amp * AMPUL_MG
    s["furo_mg_saat"] = None if amp is None else s["furo_mg"] / SURE_SAAT
    s["idrar_saat"] = None if cc is None else cc / SURE_SAAT
    s["idrar_kg_saat"] = s["idrar_saat"] / g("kilo") if var(cc, g("kilo")) else None
    s["idrar_40mg"] = s["idrar_saat"] / (s["furo_mg"] / DOZ_REF_MG) if cc is not None and amp else None

    fark = lambda a, b: (a - b).total_seconds() / 3600 if var(a, b) else None  # saat
    nimv = g("nimv_bas")
    x = fark(g("furo_bas"), nimv)
    s["furo_nimv_dk"] = None if x is None else _yuv(x * 60)

    ef = g("ef")
    s["ef_grup"] = None if ef is None else 1 if ef <= 40 else 2 if ef < 50 else 3

    # Değişimler: 120. dk - 0. dk
    for k in ("hacor", "rox", "laktat", "si", "pi", "pf", "ph", "paco2", "ss", "nabiz", "sbp"):
        a, b = s.get(f"{k}_0", g(f"{k}_0")), s.get(f"{k}_120", g(f"{k}_120"))
        s[f"d_{k}"] = b - a if var(a, b) else None
    a, b = g("laktat_0"), g("laktat_120")
    s["laktat_klirens"] = 100 * (a - b) / a if var(a, b) and a != 0 else None

    # Sonlanımlar
    ent = g("entubasyon")
    x = fark(g("entub_zaman"), nimv) if ent == 1 else None
    s["entub_saat"] = None if x is None else _yuv(x, 2)
    es = s["entub_saat"]
    s["nimv_basarisiz"] = None if ent is None else 0 if ent == 0 else None if es is None or es < 0 else int(es <= 24)
    olum, d30 = g("olum_zaman"), g("durum30")
    x = fark(olum, nimv)
    if olum is not None:
        s["olum24"] = None if x is None or x < 0 else int(_yuv(x, 2) <= 24)
        s["olum30"] = None if x is None or x < 0 else int(x <= 720)
    else:
        s["olum24"] = 0 if d30 == 0 else None
        s["olum30"] = d30
    a, b = s["nimv_basarisiz"], s["olum24"]
    s["bilesik24"] = 1 if 1 in (a, b) else 0 if (a, b) == (0, 0) else None
    x = fark(g("nimv_bitis"), nimv)
    s["nimv_sure"] = None if x is None else _yuv(x, 2)
    x = fark(g("hastane_cikis"), g("basvuru_zamani"))
    s["yatis_gun"] = None if x is None else _yuv(x / 24, 2)

    # Kontrol
    e = []
    ekle = lambda kosul, ad: e.append(ad) if kosul else None
    ekle(s["barthel"] is None, "Barthel")
    ekle(yas is None, "Yaş")
    ekle(yas is not None and yas >= 65 and cfs is None, "CFS")
    for k, ad in (("meessi", "MEESSI"), ("hacor_0", "HACOR-0"), ("uhacor_0", "Updated HACOR-0"), ("rox_0", "ROX-0")):
        ekle(s[k] is None, ad)
    if g("olcum120") in (None, 0):
        ekle(s["hacor_120"] is None, "HACOR-120")
        ekle(s["rox_120"] is None, "ROX-120")
    ekle(s["idrar_40mg"] is None, "İdrar yanıtı")
    ekle(ef is None, "EF")
    ekle(s["nimv_basarisiz"] is None, "24 saat sonlanımı")
    ekle(s["olum30"] is None, "30 gün ölüm")
    s["eksik"] = "".join(x + "; " for x in e)
    e = []
    ekle(s["furo_nimv_dk"] is not None and abs(s["furo_nimv_dk"]) > 30, "Furosemid-NIMV farkı >30 dk")
    ekle(es is not None and es < 0, "Entübasyon NIMV'den önce")
    ekle(var(olum, nimv) and olum < nimv, "Ölüm tarihi NIMV'den önce")
    ekle(s["nimv_sure"] is not None and s["nimv_sure"] < 0, "NIMV bitişi başlangıçtan önce")
    ekle(s["yatis_gun"] is not None and s["yatis_gun"] < 0, "Çıkış başvurudan önce")
    ekle(g("spo2_v_o2") == 1, "MEESSI SpO2 oksijenle ölçülmüş")
    ekle(g("olcum120") == 0 and s["hacor_120"] is None, "120. dk verisi eksik")
    ekle(var(g("cfs_klinisyen"), oto) and yas >= 65 and g("cfs_klinisyen") != oto, "CFS klinisyen ve öneri farklı")
    ekle(g("hastane_olum") == 1 and olum is None, "Ölüm tarihi yok")
    s["uyari"] = "".join(x + "; " for x in e)
    return s
