from datetime import date

from trader import sade


def test_cikis_nedeni_sade():
    assert "kâr alma" in sade.cikis_nedeni("Kapanış 174.92 > SMA(5) 174.07")
    assert "5 gün" in sade.cikis_nedeni("5 işlem günü doldu")


def test_sorunlar_ve_aksiyon():
    c, aksiyon = sade.sorunlari_cevir([dict(tur="GECİKME", mesaj="x"), dict(tur="GECİKME", mesaj="y")])
    assert len(c) == 1 and not aksiyon
    c, aksiyon = sade.sorunlari_cevir([dict(tur="MUTABAKAT", mesaj="UPS: defter 19 / Alpaca 38.0 adet")])
    assert aksiyon


def test_sabah_bos():
    m = sade.sabah_mesaji(date(2026, 12, 7), [], [], {}, {}, [], [])
    assert "emir verilmedi" in m and "Her şey yolunda" in m
