import pytest

from trader import risk as r


def test_adet_risk_ile_sinirli():
    s = r.adet_hesapla(10000, 100, 94, 0.01, 0.25)
    assert s.adet == 16 and s.sinirlayan == "risk"   # 100$ / 6$ = 16,67 → 16
    assert s.risk_dolar == pytest.approx(96)
    assert s.risk_dolar <= 100


def test_adet_tek_pozisyon_tavani():
    s = r.adet_hesapla(10000, 100, 99, 0.01, 0.25)
    assert s.adet == 25 and s.sinirlayan == "tek_pozisyon"   # 100 yerine 2.500$/100$
    assert s.pozisyon_degeri <= 2500


def test_adet_tam_bolunen_deger_kayan_nokta():
    assert r.adet_hesapla(10000, 50, 49.5, 0.01, 1.0).adet == 200


def test_short_icin_de_mesafe_mutlak():
    assert r.adet_hesapla(10000, 100, 102, 0.01, 0.25).adet == 25
    assert r.adet_hesapla(10000, 100, 110, 0.01, 0.25).adet == 10


@pytest.mark.parametrize("giris,stop", [(100, 100), (0, 90), (100, -1), (float("nan"), 90)])
def test_tanimsiz_durum(giris, stop):
    with pytest.raises(r.TanimsizDurum):
        r.adet_hesapla(10000, giris, stop, 0.01, 0.25)


def test_bolum_limiti():
    assert r.bolum_limitine_sigar(4000, 1000, 10000, 0.5)
    assert not r.bolum_limitine_sigar(4000, 1000.01, 10000, 0.5)


def test_kaldirac():
    assert r.kaldirac_yok(9000, 1000, 10000)
    assert not r.kaldirac_yok(9000, 1001, 10000)


def test_gunluk_zarar_limiti():
    assert not r.gunluk_zarar_limiti_asildi(10000, 9801, 0.02)
    assert r.gunluk_zarar_limiti_asildi(10000, 9800, 0.02)
    assert r.gunluk_zarar_limiti_asildi(10000, 9500, 0.02)


def test_dusus_freni():
    assert not r.dusus_freni_tetiklendi(12000, 10801, 0.10)
    assert r.dusus_freni_tetiklendi(12000, 10800, 0.10)


def test_r_carpani():
    assert r.r_carpani(-96, 96) == -1
    with pytest.raises(r.TanimsizDurum):
        r.r_carpani(10, 0)
