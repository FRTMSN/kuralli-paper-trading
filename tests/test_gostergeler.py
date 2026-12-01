import numpy as np
import pandas as pd
import pytest

from trader import gostergeler as g


def test_rsi2_elle_hesaplanan_degerler():
    c = pd.Series([10, 11, 10.5, 12, 11], dtype=float)
    rsi = g.rsi_wilder(c, 2)
    assert np.isnan(rsi[0]) and np.isnan(rsi[1])
    assert rsi[2] == pytest.approx(66.6667, abs=1e-3)   # ort.kazanç 0,5 / ort.kayıp 0,25
    assert rsi[3] == pytest.approx(88.8889, abs=1e-3)   # 1,0 / 0,125
    assert rsi[4] == pytest.approx(47.0588, abs=1e-3)   # 0,5 / 0,5625


def test_rsi_hic_kayip_yoksa_100_hic_hareket_yoksa_50():
    assert g.rsi_wilder(pd.Series([1, 2, 3, 4.0]), 2).iloc[-1] == 100
    assert g.rsi_wilder(pd.Series([5, 5, 5, 5.0]), 2).iloc[-1] == 50


def test_rsi_sinirlar_icinde():
    rng = np.random.default_rng(0)
    c = pd.Series(100 + rng.normal(0, 1, 500).cumsum())
    r = g.rsi_wilder(c, 2).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_atr_wilder_elle():
    h = pd.Series([10, 11, 12, 11.5])
    l = pd.Series([8, 9, 10.5, 9])
    c = pd.Series([9, 10, 11, 9.5])
    tr = g.gercek_aralik(h, l, c)
    assert list(tr) == [2, 2, 2, 2.5]
    atr = g.atr_wilder(h, l, c, 3)
    assert np.isnan(atr[1])
    assert atr[2] == pytest.approx(2.0)
    assert atr[3] == pytest.approx((2 * 2 + 2.5) / 3)


def test_donchian_bugunu_haric_tutar():
    h = pd.Series([1, 5, 3, 4, 2.0])
    hh = g.onceki_en_yuksek(h, 3)
    assert np.isnan(hh[2])
    assert hh[3] == 5 and hh[4] == 5
    l = pd.Series([5, 1, 3, 2, 4.0])
    ll = g.onceki_en_dusuk(l, 3)
    assert ll[3] == 1 and ll[4] == 1


def test_sma():
    s = g.sma(pd.Series([1, 2, 3, 4, 5.0]), 5)
    assert s.iloc[-1] == 3 and s.isna().sum() == 4
