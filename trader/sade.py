"""Telegram için sade, herkesin anlayacağı dilde mesajlar (akşam raporu + sabah özeti).

Teknik terim yok: strateji kodları, RSI, ATR, R çarpanı gibi ifadeler günlük dile çevrilir.
Ayrıntılar panelde kalır; Telegram sadece "ne oldu, ne olacak, bir şey yapmam gerekiyor mu" der.
"""
from __future__ import annotations

import html
from datetime import date

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık"]

STRATEJI = {
    "6A": "uzun vadeli · düşüşte alım",
    "6B": "uzun vadeli · zirve kırılımı",
    "7A": "gün içi · açılış kırılımı",
    "7B": "gün içi · SPY",
}

h = html.escape


def tarih_yaz(g: date) -> str:
    return f"{g.day} {AYLAR[g.month - 1]} {GUNLER[g.weekday()]}"


def dolar(x: float, isaret: bool = False) -> str:
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isaret:
        return ("+" if x >= 0 else "−") + s + " $"
    return ("−" if x < 0 else "") + s + " $"


def yuzde(x: float | None) -> str:
    if x is None:
        return "—"
    if round(abs(x) * 100, 2) == 0:
        return "%0"
    return ("+" if x >= 0 else "−") + "%" + f"{abs(x) * 100:.2f}".replace(".", ",")


def renk(x: float) -> str:
    return "🟢" if x > 0.005 else ("🔴" if x < -0.005 else "⚪")


def strateji_adi(kod: str) -> str:
    return STRATEJI.get(str(kod), str(kod))


def yon_adi(yon: str) -> str:
    return "yükselişe oynadı" if yon == "long" else "düşüşe oynadı"


def cikis_nedeni(metin: str) -> str:
    """Kuralın teknik çıkış gerekçesini günlük dile çevirir."""
    m = str(metin)
    if "SMA(5)" in m:
        return "fiyat toparlandı, kâr alma kuralı çalıştı"
    if "işlem günü doldu" in m:
        return "en fazla bekleme süresi (5 gün) doldu"
    if "en düşük" in m:
        return "yükseliş bitti, fiyat son 20 günün dibine indi"
    if "stop" in m.lower() or "zarar" in m.lower():
        return "zarar-durdur seviyesine geldi"
    if "Önceki günden kalan" in m:
        return "önceki günden kalmıştı, açılışta kapatıldı"
    if "MOC" in m or "Gün sonu" in m or "kapatma" in m.lower():
        return "gün içi işlem, gün sonunda kapatıldı"
    return m


def atlama_nedeni(metin: str) -> str:
    m = str(metin)
    if "kovalanmadı" in m or "tetiği çoktan" in m:
        return "fiyat emirden önce kaçmıştı, kovalanmadı"
    if "bölüm limiti" in m:
        return "ayrılan para dolu"
    if "çakışma" in m:
        return "aynı hisse zaten elimizde"
    if "%6" in m or "sığmıyor" in m or "0 adet" in m:
        return "hisse fiyatı bütçeye sığmadı"
    if "fren" in m.lower() or "limit" in m.lower():
        return "risk freni devrede"
    return m


def sorunlari_cevir(olaylar: list[dict]) -> tuple[list[str], bool]:
    """Olay listesini sade cümlelere çevirir. Dönüş: (cümleler, kullanıcı bir şey yapmalı mı)."""
    cumle, aksiyon = [], False
    gecikme = [o for o in olaylar if o["tur"] == "GECİKME"]
    if gecikme:
        cumle.append(f"GitHub işi geç başlattı, {len(gecikme)} adım gecikmeli yapıldı (sistem kendini idare etti).")
    for o in olaylar:
        t, m = o["tur"], str(o["mesaj"])
        if t == "HATA" and "stop price must be" in m:
            cumle.append("Bir gün içi emri, fiyat çok hızlı hareket ettiği için verilemedi (zararsız, işlem atlandı).")
        elif t == "HATA" and "kapatılamadı" in m:
            cumle.append(f"Bir pozisyon gün sonunda kapatılamadı; stopu kondu, yarın açılışta tekrar denenecek. ({h(m[:60])})")
        elif t == "HATA" and "expired" in m:
            cumle.append(f"Bir kapanış emri gerçekleşmedi, pozisyon açık kaldı. ({h(m[:80])})")
            aksiyon = True
        elif t == "HATA":
            cumle.append(f"Bir adım hata verdi: {h(m[:90])}")
            aksiyon = True
        elif t == "TANIMSIZ DURUM" and "yarın açılışta kapatılacak" in m:
            cumle.append("GitHub işi kapanıştan sonra başlattı; gün içi pozisyon yarın açılışta kapatılacak (stopu duruyor).")
        elif t == "TANIMSIZ DURUM":
            cumle.append(f"Kurallarda tanımlı olmayan bir durum oluştu, işlem yapılmadı: {h(m[:90])}")
            aksiyon = True
        elif t == "FREN":
            cumle.append("🚨 Hesap zirveden %10 düştü, sistem yeni işlem açmayı DURDURDU.")
            aksiyon = True
    duz = [o for o in olaylar if o["tur"] == "DÜZELTME"]
    if duz:
        cumle.append(f"Sistem defteri ile Alpaca arasındaki {len(duz)} farkı kendisi düzeltti (fazla emir/hisse temizlendi).")
    mut = [o for o in olaylar if o["tur"] == "MUTABAKAT"]
    if mut:
        adet = [o for o in mut if "adet" in str(o["mesaj"])]
        if adet:
            cumle.append(f"Sistemin defteri ile Alpaca hesabı {len(adet)} hissede farklı adet gösteriyor.")
            aksiyon = True
        elif any("Hesap değeri" in str(o["mesaj"]) for o in mut):
            cumle.append("Defter ile Alpaca hesap değeri arasında küçük fark var (genelde fiyat farkı, önemsiz).")
    # aynı cümle iki kez yazılmasın
    goruldu, tekil = set(), []
    for c in cumle:
        if c not in goruldu:
            goruldu.add(c)
            tekil.append(c)
    return tekil, aksiyon


def _saglik(olaylar: list[dict], durdu: bool) -> list[str]:
    cumle, aksiyon = sorunlari_cevir(olaylar)
    if durdu and not any("DURDURDU" in c for c in cumle):
        cumle.insert(0, "🚨 Risk freni açık: sistem yeni işlem açmıyor.")
        aksiyon = True
    if not cumle:
        return ["✅ <b>Her şey yolunda.</b> Senin bir şey yapmana gerek yok."]
    s = ["⚠️ <b>Dikkat</b>"] + [f"• {c}" for c in cumle[:5]]
    s.append("👉 Claude'a haber ver." if aksiyon else "👉 Senin bir şey yapmana gerek yok.")
    return s


def performans_uyarilari(v: dict) -> list[str]:
    """Kâr gelmiyorsa ya da kayıp birikiyorsa kullanıcıyı uyaran sade cümleler."""
    kz = [float(x) for x in v.get("egri", {}).get("kz", [])]
    u = []
    seri = 0
    for x in reversed(kz):
        if x < -0.5:
            seri += 1
        else:
            break
    if seri >= 3:
        u.append(f"{seri} gündür üst üste zarar ediyoruz.")
    if len(kz) >= 5 and sum(kz[-5:]) <= 0:
        u.append(f"Son 5 işlem gününde toplam kâr yok ({dolar(sum(kz[-5:]), True)}).")
    if v.get("dusus", 0) <= -0.05:
        u.append(f"Hesap en yüksek seviyesinden {yuzde(v['dusus'])} aşağıda (sistem %10'da otomatik durur).")
    if len(kz) >= 10 and v.get("spy") is not None and v["top_y"] < v["spy"] - 0.02:
        u.append("Borsanın (SPY) %2'den fazla gerisindeyiz.")
    return u


def aksam_mesaji(v: dict, gun: date, url: str, hafta_sonu: dict | None, kuru: bool) -> str:
    """v: rapor.uret içindeki 'veri' sözlüğü."""
    s = [f"📊 <b>Akşam raporu · {tarih_yaz(gun)}</b>" + (" (DENEME)" if kuru else ""), ""]

    s.append(f"💰 Hesap değeri: <b>{dolar(v['deger'])}</b>")
    s.append(f"{renk(v['gkz'])} Bugün: <b>{dolar(v['gkz'], True)}</b> ({yuzde(v['gkz_y'])})")
    s.append(f"{renk(v['top'])} Başlangıçtan beri: {dolar(v['top'], True)} ({yuzde(v['top_y'])})")
    if v.get("spy") is not None:
        fark = "önündeyiz 👍" if v["top_y"] >= v["spy"] else "gerisindeyiz"
        s.append(f"📈 Aynı sürede borsa (SPY): {yuzde(v['spy'])} → borsanın {fark}")

    kapanan = [x for x in v["islemler"] if x["kz"] is not None]
    if kapanan:
        s += ["", "✅ <b>Bugün kapanan işlemler</b>"]
        for x in kapanan:
            sonuc = "kâr" if x["kz"] >= 0 else "zarar"
            s.append(f"{renk(x['kz'])} {h(x['sembol'])}: <b>{dolar(x['kz'], True)}</b> {sonuc}")
            s.append(f"    {strateji_adi(x['strateji'])}; {cikis_nedeni(x['neden'].split('Kapanış: ')[-1])}")

    if v["acik"]:
        s += ["", f"📂 <b>Elimizdeki hisseler ({len(v['acik'])})</b>"]
        for p in v["acik"]:
            s.append(f"{renk(p['kz'])} {h(p['sembol'])}: {p['adet']} adet, şu an {dolar(p['kz'], True)}")
            koruma = "altına" if p["yon"] == "long" else "üstüne"
            s.append(f"    {strateji_adi(p['strateji'])}; fiyat {dolar(p['stop'])} {koruma} giderse otomatik kapanır")
    else:
        s += ["", "📂 Elimizde açık hisse yok."]

    s += ["", "🔜 <b>Yarın sabah</b>"]
    yarin = v["yarin"]
    cik = [y for y in yarin if y["tur"].startswith("Çıkış")]
    gir = [y for y in yarin if not y["tur"].startswith("Çıkış")]
    for y in cik:
        s.append(f"• {h(y['sembol'])} satılacak ({cikis_nedeni(y['neden'])})")
    if gir:
        adlar = ", ".join(h(y["sembol"]) for y in gir[:8])
        s.append(f"• Alım adayları: {adlar}" + (f" ve {len(gir) - 8} hisse daha" if len(gir) > 8 else ""))
    if v.get("yeni_giris_kapali"):
        s.append("• Yeni alım yapılmıyor: stratejiler doğrulama testinden geçemedi. Eldeki hisseler kendi kuralıyla satılır.")
    elif not cik and not gir:
        s.append("• Uzun vadeli tarafta yapılacak işlem yok.")
    if v["rejim"] == "NEGATIF":
        s.append("• Borsanın genel havası zayıf; kurala göre yeni uzun vadeli alım yapılmaz.")
    if v.get("gun_ici_acik", True):
        s.append("• Gün içi işlemler sabah fırsat çıkarsa açılır, aynı gün kapanır.")

    s += [""] + _saglik(v["olaylar"], v.get("durdu", False))

    pu = performans_uyarilari(v)
    if pu:
        s += ["", "📉 <b>Performans uyarısı</b>"] + [f"• {x}" for x in pu]
        s.append("👉 İstersen Claude'a \"performansı analiz et\" yaz.")

    if hafta_sonu:
        s += ["", f"📅 <b>Bu hafta</b>: {dolar(hafta_sonu['kz'], True)} ({yuzde(hafta_sonu['getiri'])})"]
    s += ["", f"🔎 Ayrıntılar: {url}"]
    return "\n".join(s)


def sabah_mesaji(gun: date, emirler: list[dict], atlanan: list[dict], pozisyonlar: dict, bekleyen: dict,
                 kapananlar: list[dict], olaylar: list[dict]) -> str:
    """emirler/atlanan: bugünkü signals.csv satırları (sözlük). pozisyonlar/bekleyen: durum.json'dan."""
    s = [f"🌅 <b>Sabah özeti · {tarih_yaz(gun)}</b>", ""]
    bugun = gun.isoformat()
    satilan, alinan, bekliyor = [], [], []
    bekleyen_sembol = {m["sembol"]: m for m in bekleyen.values() if m.get("tip") == "giris"}
    for k in kapananlar:      # bu sabah kapanan her işlem (kural çıkışı, stop, önceki günden kalan)
        satilan.append(f"{renk(k['kar_zarar'])} {h(str(k['sembol']))} kapatıldı: <b>{dolar(k['kar_zarar'], True)}</b>"
                       f" ({cikis_nedeni(k.get('cikis_nedeni', ''))})")
    kapanan_sembol = {str(k["sembol"]) for k in kapananlar}
    for e in emirler:
        sem, st = str(e["sembol"]), str(e["strateji"])
        if e["tur"] == "çıkış emri":
            if sem not in kapanan_sembol:
                satilan.append(f"⏳ {h(sem)}: satış emri verildi, henüz gerçekleşmedi")
        elif sem in pozisyonlar and str(pozisyonlar[sem]["giris_zamani"])[:10] == bugun \
                and pozisyonlar[sem]["strateji"] == st:
            p = pozisyonlar[sem]
            alinan.append(f"🟢 {h(sem)}: {p['adet']} adet, {dolar(p['giris'])} fiyattan "
                          f"{'alındı' if p['yon'] == 'long' else 'açığa satıldı'} ({strateji_adi(st)})")
        elif sem in bekleyen_sembol:
            m = bekleyen_sembol[sem]
            kosul = "üstüne çıkarsa alınacak" if m.get("yon") == "long" else "altına inerse açığa satılacak"
            bekliyor.append(f"⏳ {h(sem)}: fiyat {dolar(float(m['referans']))} {kosul}")
        else:
            bekliyor.append(f"• {h(sem)}: emir verildi ({strateji_adi(st)})")
    if satilan:
        s += ["<b>Kapanan işlemler</b>"] + satilan + [""]
    if alinan:
        s += ["<b>Alınanlar</b>"] + alinan + [""]
    if bekliyor:
        s += ["<b>Gün içi bekleyen emirler</b> (tetiklenmezse gün sonunda iptal)"] + bekliyor + [""]
    if not (satilan or alinan or bekliyor):
        s += ["Bu sabah kurallara uyan işlem çıkmadı, emir verilmedi.", ""]
    if atlanan:
        nedenler: dict[str, int] = {}
        for a in atlanan:
            n = atlama_nedeni(a["aciklama"])
            nedenler[n] = nedenler.get(n, 0) + 1
        s.append("Atlanan fırsat: " + ", ".join(f"{n} hisse ({h(k)})" for k, n in nedenler.items()))
        s.append("")
    s += _saglik(olaylar, False)
    s += ["", "Akşam raporu Türkiye saatiyle ~00:30'da gelecek."]
    return "\n".join(s)
