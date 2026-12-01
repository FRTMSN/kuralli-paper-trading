"""Teknik göstergeler. Hepsi deterministik; NaN = yeterli veri yok."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(seri: pd.Series, n: int) -> pd.Series:
    return seri.rolling(n, min_periods=n).mean()


def wilder_yumusatma(degerler: np.ndarray, n: int) -> np.ndarray:
    """Wilder yumuşatması.

    İlk değer: ilk n geçerli değerin basit ortalaması.
    Sonrası: (önceki × (n−1) + yeni) / n.
    Başlangıçtaki NaN'lar atlanır; ortadaki NaN'da önceki değer korunur.
    """
    degerler = np.asarray(degerler, dtype=float)
    cikti = np.full(len(degerler), np.nan)
    gecerli = np.flatnonzero(~np.isnan(degerler))
    if len(gecerli) < n:
        return cikti
    ilk = gecerli[0]
    # ilk n ardışık geçerli değer
    bas = ilk + n - 1
    if np.isnan(degerler[ilk:bas + 1]).any():
        raise ValueError("Wilder başlangıç penceresinde boşluk var")
    cikti[bas] = degerler[ilk:bas + 1].mean()
    for i in range(bas + 1, len(degerler)):
        v = degerler[i]
        cikti[i] = cikti[i - 1] if np.isnan(v) else (cikti[i - 1] * (n - 1) + v) / n
    return cikti


def rsi_wilder(kapanis: pd.Series, n: int = 2) -> pd.Series:
    """Wilder RSI. Kayıp ortalaması 0 ise RSI=100 (kazanç da 0 ise 50)."""
    c = kapanis.to_numpy(dtype=float)
    fark = np.diff(c, prepend=np.nan)
    kazanc = np.where(fark > 0, fark, 0.0)
    kayip = np.where(fark < 0, -fark, 0.0)
    kazanc[np.isnan(fark)] = np.nan
    kayip[np.isnan(fark)] = np.nan
    ok = wilder_yumusatma(kazanc, n)
    ol = wilder_yumusatma(kayip, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rsi = 100.0 - 100.0 / (1.0 + ok / ol)
    rsi = np.where(ol == 0, np.where(ok == 0, 50.0, 100.0), rsi)
    rsi = np.where(np.isnan(ok) | np.isnan(ol), np.nan, rsi)
    return pd.Series(rsi, index=kapanis.index)


def gercek_aralik(yuksek: pd.Series, dusuk: pd.Series, kapanis: pd.Series) -> pd.Series:
    """True Range. İlk satırda önceki kapanış olmadığı için yüksek − düşük."""
    onceki = kapanis.shift(1)
    tr = pd.concat([yuksek - dusuk, (yuksek - onceki).abs(), (dusuk - onceki).abs()], axis=1)
    return tr.max(axis=1, skipna=True)


def atr_wilder(yuksek: pd.Series, dusuk: pd.Series, kapanis: pd.Series, n: int = 14) -> pd.Series:
    tr = gercek_aralik(yuksek, dusuk, kapanis).to_numpy(dtype=float)
    return pd.Series(wilder_yumusatma(tr, n), index=kapanis.index)


def onceki_en_yuksek(yuksek: pd.Series, n: int) -> pd.Series:
    """Bugün HARİÇ önceki n günün en yükseği (Donchian giriş)."""
    return yuksek.shift(1).rolling(n, min_periods=n).max()


def onceki_en_dusuk(dusuk: pd.Series, n: int) -> pd.Series:
    """Bugün HARİÇ önceki n günün en düşüğü (Donchian çıkış)."""
    return dusuk.shift(1).rolling(n, min_periods=n).min()
