"""Performans metrikleri (backtest ve canlı raporlar ortak)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def ozet(deger: pd.Series) -> dict:
    """deger: günlük hesap değeri serisi (tarih indeksli)."""
    g = deger.pct_change().dropna()
    yil = (deger.index[-1] - deger.index[0]).days / 365.25
    toplam = deger.iloc[-1] / deger.iloc[0] - 1
    zirve = deger.cummax()
    dusus = deger / zirve - 1
    aylik = deger.resample("ME").last().pct_change().dropna()
    return {
        "toplam_getiri": toplam,
        "yillik_getiri": (1 + toplam) ** (1 / yil) - 1 if yil > 0 else np.nan,
        "max_dusus": dusus.min(),
        "sharpe": g.mean() / g.std() * np.sqrt(252) if g.std() > 0 else np.nan,
        "en_kotu_ay": aylik.min(),
        "en_kotu_ay_tarih": aylik.idxmin().strftime("%Y-%m") if len(aylik) else "",
        "en_iyi_ay": aylik.max(),
    }


def islem_ozeti(islemler: pd.DataFrame) -> dict:
    if islemler.empty:
        return {"islem_sayisi": 0}
    k = islemler["kar_zarar"] > 0
    ort_kaz = islemler.loc[k, "r"].mean() if k.any() else 0.0
    ort_kay = islemler.loc[~k, "r"].mean() if (~k).any() else 0.0
    oran = k.mean()
    return {
        "islem_sayisi": len(islemler),
        "kazanma_orani": oran,
        "ort_r": islemler["r"].mean(),
        "ort_kazanc_r": ort_kaz,
        "ort_kayip_r": ort_kay,
        "toplam_kar_zarar": islemler["kar_zarar"].sum(),
        "beklenen_deger_r": oran * ort_kaz + (1 - oran) * ort_kay,
        "ort_gun": islemler["gun"].mean() if "gun" in islemler else np.nan,
    }


def pencere_dagilimi(deger: pd.Series, gun: int = 21) -> dict:
    """Tüm (örtüşen) 21 işlem günlük dönemlerin getiri dağılımı."""
    r = (deger.shift(-gun) / deger - 1).dropna()
    yuzdelik = {f"p{p}": r.quantile(p / 100) for p in (5, 10, 25, 50, 75, 90, 95)}
    return {"pencere_sayisi": len(r), "pozitif_oran": (r > 0).mean(), **yuzdelik, "seri": r}
