import pandas as pd
import pytest

from trader import ayarlar, swing
from trader.risk import TanimsizDurum

CFG = ayarlar.yukle()
CFG["strateji_acik"] = {}      # kural testleri: doğrulama kapısı kararından bağımsız


def satir(**kw):
    taban = dict(close=100.0, ham_kapanis=100.0, sma200=90.0, sma5=101.0, rsi2=50.0,
                 atr_rsi=2.0, atr_don=2.0, hh_giris=105.0, ll_cikis=95.0,
                 islem_degeri_ort=1e9)
    taban.update(kw)
    return pd.Series(taban)


def test_rejim():
    assert swing.rejim(pd.Series(dict(close=500, sma200=450)), CFG) == "POZITIF"
    assert swing.rejim(pd.Series(dict(close=450, sma200=450)), CFG) == "NEGATIF"
    with pytest.raises(TanimsizDurum):
        swing.rejim(pd.Series(dict(close=500, sma200=float("nan"))), CFG)


def test_rsi2_giris_kosullari():
    assert swing.rsi2_giris(satir(rsi2=6.3), CFG)
    assert not swing.rsi2_giris(satir(rsi2=10.0), CFG)            # < 10 olmalı
    assert not swing.rsi2_giris(satir(rsi2=5, sma200=110), CFG)   # SMA200 altında


def test_rsi2_cikis():
    assert swing.rsi2_cikis(satir(close=102, sma5=101), 1, CFG)
    assert not swing.rsi2_cikis(satir(close=100, sma5=101), 4, CFG)
    assert "5 işlem günü" in swing.rsi2_cikis(satir(close=100, sma5=101), 5, CFG)


def test_donchian():
    assert swing.donchian_giris(satir(close=106, hh_giris=105), CFG)
    assert not swing.donchian_giris(satir(close=105, hh_giris=105), CFG)
    assert swing.donchian_cikis(satir(close=94, ll_cikis=95), CFG)
    assert not swing.donchian_cikis(satir(close=95, ll_cikis=95), CFG)


def test_negatif_rejimde_giris_yok_ama_cikis_var():
    satirlar = {"SPY": satir(close=400, sma200=450), "AAA": satir(rsi2=3), "BBB": satir(close=100, sma5=99)}
    k = swing.kapanis_kararlari(satirlar, {"BBB": (swing.RSI2, 2)}, CFG)
    assert k.rejim == "NEGATIF" and k.adaylar == [] and "BBB" in k.cikislar


def test_siralama_ve_ayni_hisse_tek_strateji():
    satirlar = {"SPY": satir(), "AAA": satir(rsi2=8), "BBB": satir(rsi2=3),
                "CCC": satir(close=110, hh_giris=100), "DDD": satir(close=120, hh_giris=100),
                "EEE": satir(rsi2=2, close=120, hh_giris=100), "FFF": satir(rsi2=1, ham_kapanis=9)}
    k = swing.kapanis_kararlari(satirlar, {}, CFG)
    assert [(a.sembol, a.strateji) for a in k.adaylar] == [
        ("EEE", "6A"), ("BBB", "6A"), ("AAA", "6A"), ("DDD", "6B"), ("CCC", "6B")]
    # FFF fiyat filtresine (≤10$) takıldı


def test_planlama_limitler():
    adaylar = [swing.Aday(s, swing.RSI2, i, 2.0, 3, "") for i, s in enumerate("ABCDE")]
    fiyat = {s: 100.0 for s in "ABCDE"}
    emirler, atlanan = swing.giris_emirlerini_planla(adaylar, fiyat, 10000, 0, 0, {}, CFG)
    # stop mesafesi 6$ → 16 adet × 100$ = 1.600$; %50 = 5.000$ → 3 pozisyon sığar
    assert [e.sembol for e in emirler] == ["A", "B", "C"]
    assert all(e.adet == 16 and e.stop == 94 for e in emirler)
    assert atlanan[0] == ("D", "swing bölüm limiti (%50) dolu")


def test_planlama_strateji_basina_max():
    adaylar = [swing.Aday("Z", swing.RSI2, 0, 50.0, 3, "")]
    emirler, atlanan = swing.giris_emirlerini_planla(adaylar, {"Z": 100.0}, 10000, 0, 0, {swing.RSI2: 4}, CFG)
    assert emirler == [] and "en fazla 4" in atlanan[0][1]


def test_kapidan_gecemeyen_stratejiye_yeni_giris_yok():
    import copy
    cfg = copy.deepcopy(CFG)
    cfg["strateji_acik"] = {"6A": False, "6B": True}
    satirlar = {"SPY": satir(), "AAA": satir(rsi2=3), "CCC": satir(close=110, hh_giris=100)}
    k = swing.kapanis_kararlari(satirlar, {"AAA": ("6A", 6)}, cfg)
    assert [a.sembol for a in k.adaylar] == ["CCC"]        # 6A adayı yok, 6B var
    cfg["strateji_acik"] = {"6A": False, "6B": False}
    k = swing.kapanis_kararlari(satirlar, {"ZZZ": ("6A", 6)}, cfg)
    assert k.adaylar == []
