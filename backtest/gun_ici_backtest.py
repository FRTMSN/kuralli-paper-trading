"""GÜN İÇİ backtest (Bölüm 7), 2019-2025, 1 dakikalık IEX mumları, canlıyla aynı kural fonksiyonları.

7A ORB : 09:36'da emirler girilir (açılış mumu 09:30-09:35). 09:36'dan itibaren tetik; fiyat zaten
         tetiği geçmişse ilk dakikanın açılışından dolum. Tetik dakikasında stop da görüldüyse
         stop çalışmış sayılır (en kötü varsayım). Kapanıştan 10 dk önce piyasa emriyle çıkış.
7B SPY : r1 = 09:59 mum kapanışı / önceki gün kapanışı − 1. 15:30 mum açılışından giriş,
         15:50'ye kadar %0,5 stop, sonra kapanış fiyatından (MOC) çıkış. Erken kapanış günü yok.
Kayma: her alış/satışta %0,10 aleyhte. Swing'de tutulan hisseye gün içi işlem açılmaz.
Varsayım: S&P 100 hisseleri açığa satış için kolay ödünç alınabilir (canlıda her gün kontrol edilir).
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trader import ayarlar, gostergeler, metrikler  # noqa: E402
from trader import gun_ici as gi  # noqa: E402
from trader.risk import TanimsizDurum  # noqa: E402

KLASOR = Path(__file__).resolve().parent.parent / "data" / "cache" / "dakika"
CIKTI = Path(__file__).resolve().parent / "sonuclar"
NY = "America/New_York"


def yukle():
    oku = lambda ad: pickle.loads((KLASOR / ad).read_bytes())  # noqa: E731
    return oku("takvim.pkl"), oku("gunluk_sip.pkl"), oku("ilk5.pkl"), oku("dakika1.pkl")


def gunluk_hazirla(gunluk: pd.DataFrame, cfg):
    atr, kapanis = {}, {}
    n = cfg["gun_ici"]["orb"]["atr_periyot"]
    for s, d in gunluk.groupby(level=0):
        d = d.droplevel(0)
        d.index = d.index.tz_convert(NY).normalize().tz_localize(None)
        atr[s] = gostergeler.atr_wilder(d["high"], d["low"], d["close"], n).shift(1)   # dünkü kapanışta bilinen
        kapanis[s] = d["close"]
    return pd.DataFrame(atr), pd.DataFrame(kapanis)


def swing_tutulanlar():
    yol = CIKTI / "swing_islemler.csv"
    if not yol.exists():
        return {}
    t = pd.read_csv(yol, parse_dates=["giris_tarihi", "cikis_tarihi"])
    tut = {}
    for r in t.itertuples():
        for g in pd.bdate_range(r.giris_tarihi, r.cikis_tarihi):
            tut.setdefault(g, set()).add(r.sembol)
    return tut


def orb_simule(emir: gi.GunIciEmir, mum: pd.DataFrame, bas, son, kayma):
    """mum: o sembolün 1 dk mumları (NY saat indeksli). Dönüş: (giriş, çıkış, saat, neden) ya da None."""
    pencere = mum[(mum.index >= bas) & (mum.index < son)]
    long = emir.yon == "long"
    giris = None
    for zaman, b in pencere.iterrows():
        if giris is None:
            tetik = b.high >= emir.giris if long else b.low <= emir.giris
            if not tetik:
                continue
            ham = max(emir.giris, b.open) if long else min(emir.giris, b.open)
            giris = ham * (1 + kayma) if long else ham * (1 - kayma)
            giris_saat = zaman
            if (b.low <= emir.stop) if long else (b.high >= emir.stop):
                return giris, emir.stop * ((1 - kayma) if long else (1 + kayma)), giris_saat, "Stop (tetik dakikasında)"
            continue
        if (b.low <= emir.stop) if long else (b.high >= emir.stop):
            ham = min(b.open, emir.stop) if long else max(b.open, emir.stop)
            return giris, ham * ((1 - kayma) if long else (1 + kayma)), giris_saat, f"Stop {emir.stop:.2f} çalıştı"
    if giris is None:
        return None
    kap = mum[mum.index >= son]
    ham = kap.iloc[0].open if len(kap) else pencere.iloc[-1].close
    return giris, ham * ((1 - kayma) if long else (1 + kayma)), giris_saat, "Gün sonu kapatma (15:50)"


def calistir(cfg=None, veri=None, bas="2019-01-01", bit="2025-12-31", tutulan=None, yon_fonk=None):
    """veri: (takvim, gunluk, ilk5, dakika1) önceden yüklenmiş (doğrulama için).
    yon_fonk: kontrol testi için yön değiştirici (aday/yon -> yon); None = gerçek kural."""
    cfg = cfg or ayarlar.yukle()
    kayma = cfg["maliyet"]["gun_ici_kayma"]
    o = cfg["gun_ici"]["orb"]
    tk, gunluk, ilk, dk = veri if veri is not None else yukle()
    atr, kapanis = gunluk_hazirla(gunluk, cfg)
    hacim = pd.DataFrame({t: d["volume"] for t, d in ilk.items() if len(d)}).T.sort_index()
    ort = hacim.shift(1).rolling(o["rvol_gun"], min_periods=o["rvol_gun"]).mean()
    tutulan = swing_tutulanlar() if tutulan is None else tutulan

    hesap = float(cfg["sermaye"]["sanal_baslangic"])
    islemler, degerler, notlar = [], [], {"veri_yok": 0, "atlanan": {}}
    for t, r in tk.loc[bas:bit].iterrows():
        if t not in dk or t not in ilk or not len(ilk[t]):
            notlar["veri_yok"] += 1
            continue
        erken = r.kapanis.hour < 16
        son = r.kapanis - pd.Timedelta(minutes=cfg["gun_ici"]["kapanis_oncesi_dk"])
        m = dk[t]
        m_sem = {s: d.droplevel(0).tz_convert(NY) for s, d in m.groupby(level=0)} if len(m) else {}
        haric = tutulan.get(t, set())
        gun_kz = 0.0

        # ---- 7A ORB
        veriler = {}
        for s, b in ilk[t].iterrows():
            if t in ort.index and s in ort.columns and s in atr.columns and t in atr.index:
                veriler[s] = (gi.AcilisMumu(b.open, b.high, b.low, b.close, b.volume), ort.at[t, s], atr.at[t, s])
        adaylar, atl = gi.orb_adaylari(veriler, cfg, haric)
        if yon_fonk is not None:          # kontrol testi: yön kuralı yerine rastgele yön
            for a in adaylar:
                a.yon = yon_fonk(a.yon)
        for _, n in atl:
            k = n.split(" ")[0]
            notlar["atlanan"][k] = notlar["atlanan"].get(k, 0) + 1
        for a in adaylar:
            try:
                e = gi.orb_emri(a, hesap, cfg)
            except TanimsizDurum:
                continue
            if e.adet < 1:
                continue
            if a.sembol not in m_sem:
                notlar["veri_yok"] += 1
                continue
            sonuc = orb_simule(e, m_sem[a.sembol], r.acilis + pd.Timedelta(minutes=6), son, kayma)
            if sonuc is None:
                continue
            giris, cikis, saat, neden = sonuc
            kz = (cikis - giris) * e.adet * (1 if e.yon == "long" else -1)
            gun_kz += kz
            islemler.append(dict(tarih=t, saat=saat.strftime("%H:%M"), sembol=e.sembol, strateji=gi.ORB, yon=e.yon,
                                 adet=e.adet, giris=giris, stop=e.stop, cikis=cikis, kar_zarar=kz,
                                 r=kz / (e.adet * abs(e.giris - e.stop)), giris_nedeni=e.neden, cikis_nedeni=neden))

        # ---- 7B SPY momentum
        spy = m_sem.get("SPY")
        onceki = kapanis["SPY"].loc[:t - pd.Timedelta(days=1)]
        if erken:
            notlar["atlanan"]["erken_kapanis_7B"] = notlar["atlanan"].get("erken_kapanis_7B", 0) + 1
        elif "SPY" in haric:
            notlar["atlanan"]["cakisma_7B"] = notlar["atlanan"].get("cakisma_7B", 0) + 1
        elif spy is not None and len(onceki) and t in kapanis.index:
            olcum = spy[spy.index <= r.acilis.normalize() + pd.Timedelta(hours=9, minutes=59)]
            g_bar = spy[spy.index >= r.acilis.normalize() + pd.Timedelta(hours=15, minutes=30)]
            if len(olcum) and olcum.index[-1].hour == 9 and len(g_bar):
                try:
                    e, _ = gi.spy_momentum_emri(float(olcum.iloc[-1].close), float(onceki.iloc[-1]),
                                                float(g_bar.iloc[0].open), hesap, cfg)
                except TanimsizDurum:
                    e = None
                if e and yon_fonk is not None:     # kontrol testi: rastgele yön, aynı stop mesafesi
                    yeni = yon_fonk(e.yon)
                    if yeni != e.yon:
                        so = cfg["gun_ici"]["spy_momentum"]["stop_orani"]
                        e.yon = yeni
                        e.stop = round(e.giris * (1 - so) if yeni == "long" else e.giris * (1 + so), 2)
                if e:
                    long = e.yon == "long"
                    giris = e.giris * (1 + kayma if long else 1 - kayma)
                    stop_p = g_bar[g_bar.index < son]
                    vurdu = (stop_p.low <= e.stop) if long else (stop_p.high >= e.stop)
                    if vurdu.any():
                        b = stop_p[vurdu].iloc[0]
                        ham = min(b.open, e.stop) if long else max(b.open, e.stop)
                        neden = f"Stop {e.stop:.2f} çalıştı"
                    else:
                        ham, neden = float(kapanis.at[t, "SPY"]), "Kapanış (MOC)"
                    cikis = ham * (1 - kayma if long else 1 + kayma)
                    kz = (cikis - giris) * e.adet * (1 if long else -1)
                    gun_kz += kz
                    islemler.append(dict(tarih=t, saat="15:30", sembol="SPY", strateji=gi.SPY_MOM, yon=e.yon,
                                         adet=e.adet, giris=giris, stop=e.stop, cikis=cikis, kar_zarar=kz,
                                         r=kz / (e.adet * abs(e.giris - e.stop)), giris_nedeni=e.neden,
                                         cikis_nedeni=neden))
        hesap += gun_kz
        degerler.append((t, hesap))
    return pd.Series(dict(degerler)), pd.DataFrame(islemler), notlar


def rapor(deger, islemler, notlar):
    CIKTI.mkdir(exist_ok=True)
    islemler.to_csv(CIKTI / "gun_ici_islemler.csv", index=False)
    deger.to_csv(CIKTI / "gun_ici_deger.csv", header=["deger"])
    sonuc = {"sistem": metrikler.ozet(deger), "islemler": metrikler.islem_ozeti(islemler),
             "strateji": {k: metrikler.islem_ozeti(g) for k, g in islemler.groupby("strateji")},
             "pencere": {k: v for k, v in metrikler.pencere_dagilimi(deger).items() if k != "seri"},
             "yillik": {str(t.year): v for t, v in deger.resample("YE").last().pct_change().items()},
             "notlar": notlar}
    if len(islemler):
        brut = islemler.copy()
        sonuc["kayma_maliyeti_toplam"] = float((islemler["giris"] * islemler["adet"]).sum() * 0.002)
        sonuc["strateji_cikis"] = {k: g["cikis_nedeni"].str.split(" ").str[0].value_counts().to_dict()
                                   for k, g in brut.groupby("strateji")}
    (CIKTI / "gun_ici_ozet.json").write_text(json.dumps(sonuc, indent=2, default=float, ensure_ascii=False),
                                            encoding="utf-8")
    return sonuc


if __name__ == "__main__":
    d, i, n = calistir()
    print(json.dumps(rapor(d, i, n), indent=1, default=lambda x: round(float(x), 4), ensure_ascii=False))
