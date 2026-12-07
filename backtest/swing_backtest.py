"""SWING bölümü backtest'i (Bölüm 4-6), 2010-2025, canlı sistemle aynı kural fonksiyonları.

Simülasyon akışı, her işlem günü:
  AÇILIŞ : bekleyen çıkışlar açılışta satılır → günlük zarar / düşüş freni kontrolü →
           bekleyen girişler açılış fiyatıyla planlanır (adet, %50 bölüm, max 4) ve alınır;
           stop = gerçekleşen giriş − k × ATR.
  GÜN İÇİ: düşük ≤ stop ise stop çalışır (boşlukla açılışta stop altındaysa açılıştan).
  KAPANIŞ: gün sayıları artar, hesap değeri işaretlenir, rejim + çıkış + giriş sinyalleri üretilir.
Kayma: her alış/satışta %0,05 aleyhte. Komisyon 0. Kesirli hisse yok.
Düşüş freni: tetiklenince yeni işlemler 5 işlem günü durur; sonra "onay verildi" varsayılıp
zirve sıfırlanır ve devam edilir (gerçekte yeniden başlatma senin onayınla). Kaç kez
tetiklendiği raporlanır.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trader import ayarlar, metrikler, swing  # noqa: E402
from trader.risk import dusus_freni_tetiklendi, gunluk_zarar_limiti_asildi  # noqa: E402
from veri_gunluk import indir  # noqa: E402

CIKTI = Path(__file__).resolve().parent / "sonuclar"
FREN_BEKLEME_GUN = 5


def calistir(baslangic="2010-01-04", bitis="2025-12-31", cfg=None, ham=None):
    """ham: önceden yüklenmiş günlük veri (doğrulama için); verilmezse önbellekten okunur."""
    cfg = cfg or ayarlar.yukle()
    kayma = cfg["maliyet"]["swing_kayma"]
    rk = cfg["risk"]
    veri = {s: swing.gostergeleri_ekle(d, cfg) for s, d in (ham if ham is not None else indir()).items()}
    takvim = veri["SPY"].loc[baslangic:bitis].index
    # hızlı erişim: tarih -> {sembol: satır}
    gunluk = {}
    for s, d in veri.items():
        for t, satir in d.loc[baslangic:bitis].iterrows():
            gunluk.setdefault(t, {})[s] = satir

    nakit = float(cfg["sermaye"]["sanal_baslangic"])
    poz = {}            # sembol -> dict
    son_kapanis = {}
    bekleyen_cikis, bekleyen_aday = {}, []
    islemler, degerler, olaylar, atlananlar = [], [], [], []
    zirve = nakit
    onceki_deger = nakit
    fren_kalan = 0

    def kapat(s, fiyat, t, neden):
        nonlocal nakit
        p = poz.pop(s)
        cikis = fiyat * (1 - kayma)
        nakit += p["adet"] * cikis
        kz = p["adet"] * (cikis - p["giris"])
        islemler.append(dict(sembol=s, strateji=p["strateji"], giris_tarihi=p["tarih"], cikis_tarihi=t,
                             adet=p["adet"], giris=p["giris"], stop=p["stop"], cikis=cikis,
                             kar_zarar=kz, r=kz / p["risk"], gun=p["gun"], giris_nedeni=p["neden"],
                             cikis_nedeni=neden))

    for t in takvim:
        bugun = gunluk.get(t, {})
        # ---- AÇILIŞ: çıkışlar
        for s, neden in list(bekleyen_cikis.items()):
            if s in poz and s in bugun:
                kapat(s, bugun[s]["open"], t, neden)
                del bekleyen_cikis[s]
        acilis_deger = nakit + sum(p["adet"] * (bugun[s]["open"] if s in bugun else son_kapanis[s])
                                   for s, p in poz.items())
        yeni_yok = None
        if fren_kalan > 0:
            fren_kalan -= 1
            yeni_yok = "düşüş freni"
            if fren_kalan == 0:
                zirve = onceki_deger          # "yeniden başlatma onayı": zirve sıfırlanır
        elif gunluk_zarar_limiti_asildi(onceki_deger, acilis_deger, rk["gunluk_zarar_limiti"]):
            yeni_yok = "günlük zarar limiti"
        elif dusus_freni_tetiklendi(zirve, acilis_deger, rk["max_dusus_freni"]):
            yeni_yok = "düşüş freni"
        # ---- AÇILIŞ: girişler
        if bekleyen_aday:
            if yeni_yok:
                atlananlar += [(t, a.sembol, yeni_yok) for a in bekleyen_aday]
            else:
                acik_sayi = {}
                for p in poz.values():
                    acik_sayi[p["strateji"]] = acik_sayi.get(p["strateji"], 0) + 1
                deger_poz = sum(p["adet"] * (bugun[s]["open"] if s in bugun else son_kapanis[s])
                                for s, p in poz.items())
                fiyatlar = {a.sembol: bugun[a.sembol]["open"] for a in bekleyen_aday if a.sembol in bugun}
                emirler, atl = swing.giris_emirlerini_planla(
                    bekleyen_aday, fiyatlar, onceki_deger, deger_poz, deger_poz, acik_sayi, cfg)
                atlananlar += [(t, s, n) for s, n in atl]
                for e in emirler:
                    giris = e.referans_fiyat * (1 + kayma)
                    stop = giris - e.stop_kat * e.atr
                    nakit -= e.adet * giris
                    poz[e.sembol] = dict(strateji=e.strateji, adet=e.adet, giris=giris, stop=stop,
                                         risk=e.adet * (giris - stop), tarih=t, gun=0, neden=e.neden)
        bekleyen_aday = []
        # ---- GÜN İÇİ: stoplar
        for s in list(poz):
            if s in bugun and bugun[s]["low"] <= poz[s]["stop"]:
                fiyat = min(bugun[s]["open"], poz[s]["stop"])
                bekleyen_cikis.pop(s, None)
                kapat(s, fiyat, t, f"Stop {poz[s]['stop']:.2f} çalıştı")
        # ---- KAPANIŞ
        for s, satir in bugun.items():
            son_kapanis[s] = satir["close"]
        for p in poz.values():
            p["gun"] += 1
        deger = nakit + sum(p["adet"] * son_kapanis[s] for s, p in poz.items())
        if fren_kalan == 0 and dusus_freni_tetiklendi(zirve, deger, rk["max_dusus_freni"]):
            olaylar.append((t, "düşüş freni", deger / zirve - 1))
            fren_kalan = FREN_BEKLEME_GUN
        zirve = max(zirve, deger)
        degerler.append((t, deger, sum(p["adet"] * son_kapanis[s] for s, p in poz.items())))
        onceki_deger = deger
        karar = swing.kapanis_kararlari(bugun, {s: (p["strateji"], p["gun"]) for s, p in poz.items()}, cfg)
        bekleyen_cikis.update(karar.cikislar)
        bekleyen_aday = karar.adaylar

    df_deger = pd.DataFrame(degerler, columns=["tarih", "deger", "pozisyon"]).set_index("tarih")
    return df_deger, pd.DataFrame(islemler), atlananlar, olaylar, veri


def rapor(df_deger, islemler, atlananlar, olaylar, veri, cfg):
    CIKTI.mkdir(exist_ok=True)
    spy = veri["SPY"]["close"].loc[df_deger.index]
    spy_deger = spy / spy.iloc[0] * df_deger["deger"].iloc[0]
    s = metrikler.ozet(df_deger["deger"])
    b = metrikler.ozet(spy_deger)
    tum = metrikler.islem_ozeti(islemler)
    strat = {k: metrikler.islem_ozeti(g) for k, g in islemler.groupby("strateji")}
    pen = metrikler.pencere_dagilimi(df_deger["deger"])
    pen_spy = metrikler.pencere_dagilimi(spy_deger)
    yillik = df_deger["deger"].resample("YE").last().pct_change()
    yillik.iloc[0] = df_deger["deger"].resample("YE").last().iloc[0] / df_deger["deger"].iloc[0] - 1
    yillik_spy = spy_deger.resample("YE").last().pct_change()
    yillik_spy.iloc[0] = spy_deger.resample("YE").last().iloc[0] / spy_deger.iloc[0] - 1
    kullanim = (df_deger["pozisyon"] / df_deger["deger"]).mean()
    sonuc = {"sistem": s, "spy": b, "islemler": tum, "strateji": strat,
             "pencere": {k: v for k, v in pen.items() if k != "seri"},
             "pencere_spy": {k: v for k, v in pen_spy.items() if k != "seri"},
             "yillik": {str(t.year): [yillik[t], yillik_spy[t]] for t in yillik.index},
             "ort_sermaye_kullanimi": kullanim, "dusus_freni_gun": len(olaylar),
             "dusus_freni_ilk": str(olaylar[0][0].date()) if olaylar else None,
             "atlanan_sayisi": len(atlananlar),
             "atlanan_nedenleri": pd.Series([n.split(":")[0] for _, _, n in atlananlar]).value_counts().to_dict()}
    islemler.to_csv(CIKTI / "swing_islemler.csv", index=False)
    pd.DataFrame({"sistem": df_deger["deger"], "spy": spy_deger}).to_csv(CIKTI / "swing_deger.csv")
    pd.DataFrame({"sistem": pen["seri"], "spy": pen_spy["seri"]}).to_csv(CIKTI / "swing_21gun.csv")
    (CIKTI / "swing_ozet.json").write_text(json.dumps(sonuc, indent=2, default=float, ensure_ascii=False),
                                          encoding="utf-8")
    return sonuc


if __name__ == "__main__":
    cfg = ayarlar.yukle()
    sonuc = rapor(*calistir(cfg=cfg), cfg)
    print(json.dumps(sonuc, indent=1, default=lambda x: round(float(x), 4), ensure_ascii=False))
