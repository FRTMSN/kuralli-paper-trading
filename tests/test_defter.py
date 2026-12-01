import pytest

from trader import ayarlar
from trader.defter import Defter

CFG = ayarlar.yukle()


def test_long_ac_kapat(tmp_path):
    d = Defter(tmp_path, CFG)
    d.pozisyon_ac("AAA", "6A", "long", 10, 100.0, 99.9, 94.0, "s1", "t1", "RSI")
    assert d.d["nakit"] == pytest.approx(9000)
    assert d.deger({"AAA": 105}) == pytest.approx(10050)
    k = d.pozisyon_kapat("AAA", 103.0, 103.1, "t2", "SMA5")
    assert k.kar_zarar == pytest.approx(30) and k.r == pytest.approx(0.5)
    assert d.d["nakit"] == pytest.approx(10030) and d.d["pozisyonlar"] == {}


def test_short_muhasebe(tmp_path):
    d = Defter(tmp_path, CFG)
    d.pozisyon_ac("BBB", "7A", "short", 5, 50.0, 50.0, 50.5, "s", "t", "ORB")
    assert d.deger({"BBB": 49}) == pytest.approx(10005)
    k = d.pozisyon_kapat("BBB", 50.5, 50.4, "t2", "stop")
    assert k.kar_zarar == pytest.approx(-2.5) and k.r == pytest.approx(-1)
    assert d.d["nakit"] == pytest.approx(9997.5)


def test_kayma_isareti():
    assert Defter.kayma("al", 100, 100.1) == pytest.approx(0.1)
    assert Defter.kayma("sat", 100, 99.9) == pytest.approx(0.1)
    assert Defter.kayma("sat", 100, 100.2) == pytest.approx(-0.2)


def test_adim_kilidi_kalici(tmp_path):
    d = Defter(tmp_path, CFG)
    d.isaretle("2027-01-04", "sabah_cikis")
    assert Defter(tmp_path, CFG).yapildi("2027-01-04", "sabah_cikis")
    assert not d.yapildi("2027-01-05", "sabah_cikis")
