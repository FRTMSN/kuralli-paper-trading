import pytest

from trader import ayarlar, gun_ici as gi
from trader.risk import TanimsizDurum

CFG = ayarlar.yukle()


def mum(a, y, d, k, h):
    return gi.AcilisMumu(a, y, d, k, h)


def test_orb_secim_rvol_atr_ve_yon():
    v = {
        "A": (mum(100, 101, 99.5, 100.8, 3000), 1000, 2.0),   # RVOL 3, yeşil
        "B": (mum(50, 50.2, 49, 49.3, 2000), 1000, 1.0),      # RVOL 2, kırmızı
        "C": (mum(80, 80.5, 79.5, 80, 5000), 1000, 1.5),      # RVOL 5, doji
        "D": (mum(30, 31, 29, 30.5, 9000), 1000, 0.40),       # ATR ≤ 0,50
        "E": (mum(20, 21, 19, 20.5, 900), 1000, 1.0),         # RVOL < 1
        "F": (mum(90, 91, 89, 90.5, 8000), 1000, 3.0),        # swing'de
    }
    adaylar, atlanan = gi.orb_adaylari(v, CFG, haric={"F"})
    assert [(a.sembol, a.yon) for a in adaylar] == [("A", "long"), ("B", "short")]
    assert ("C" in dict(atlanan)) and "doji" in dict(atlanan)["C"]
    assert "çakışma" in dict(atlanan)["F"]


def test_orb_en_fazla_5():
    v = {f"S{i}": (mum(100, 101, 99, 100.5, 1000 * (i + 2)), 1000, 2.0) for i in range(8)}
    adaylar, _ = gi.orb_adaylari(v, CFG)
    assert [a.sembol for a in adaylar] == ["S7", "S6", "S5", "S4", "S3"]


def test_orb_emri_long_short_ve_yuzde6_tavan():
    a = gi.OrbAday("A", 3, "long", mum(100, 101, 99.5, 100.8, 3000), 2.0, "")
    e = gi.orb_emri(a, 10000, CFG)
    assert e.giris == 101 and e.stop == pytest.approx(100.8)
    # risk: 100$/0,20$ = 500 adet; tavan %6 → 600$/101 = 5 adet
    assert e.adet == 5 and e.adet * e.giris <= 600
    s = gi.OrbAday("B", 2, "short", mum(50, 50.2, 49, 49.3, 2000), 1.0, "")
    e = gi.orb_emri(s, 10000, CFG)
    assert e.giris == 49 and e.stop == pytest.approx(49.1) and e.adet == 12


def test_spy_momentum():
    e, _ = gi.spy_momentum_emri(501, 500, 502, 10000, CFG)        # r1 = +0,2%
    assert e.yon == "long" and e.adet == 3 and e.stop == pytest.approx(502 * 0.995, abs=0.01)
    e, _ = gi.spy_momentum_emri(499, 500, 498, 10000, CFG)
    assert e.yon == "short" and e.stop == pytest.approx(498 * 1.005, abs=0.01)
    e, neden = gi.spy_momentum_emri(500.2, 500, 501, 10000, CFG)  # r1 = +0,04% < 0,05%
    assert e is None and "işlem yok" in neden
    with pytest.raises(TanimsizDurum):
        gi.spy_momentum_emri(float("nan"), 500, 501, 10000, CFG)
