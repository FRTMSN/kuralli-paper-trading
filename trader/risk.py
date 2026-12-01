"""Sermaye ve risk kuralları (Bölüm 3). Bu kurallar her şeyin üstündedir."""
from __future__ import annotations

import math
from dataclasses import dataclass

EPS = 1e-9


class TanimsizDurum(Exception):
    """Kurallarda tanımlı olmayan durum: işlem yapılmaz, raporda bildirilir."""


@dataclass(frozen=True)
class AdetSonucu:
    adet: int
    sinirlayan: str          # "risk" | "tek_pozisyon"
    risk_dolar: float        # adet × |giriş − stop|
    pozisyon_degeri: float   # adet × giriş


def adet_hesapla(hesap_degeri: float, giris: float, stop: float,
                 risk_orani: float, tek_pozisyon_max: float) -> AdetSonucu:
    """Adet = (hesap × risk) ÷ |giriş − stop|, aşağı yuvarla; tek pozisyon ≤ hesap × tavan."""
    for ad, v in (("hesap_degeri", hesap_degeri), ("giris", giris), ("stop", stop)):
        if v is None or not math.isfinite(v) or v <= 0:
            raise TanimsizDurum(f"{ad} geçersiz: {v}")
    mesafe = abs(giris - stop)
    if mesafe < EPS:
        raise TanimsizDurum("giriş ile stop aynı")
    risk_adet = hesap_degeri * risk_orani / mesafe
    tavan_adet = hesap_degeri * tek_pozisyon_max / giris
    if risk_adet <= tavan_adet:
        ham, sinirlayan = risk_adet, "risk"
    else:
        ham, sinirlayan = tavan_adet, "tek_pozisyon"
    adet = int(math.floor(ham + EPS))
    return AdetSonucu(adet, sinirlayan, adet * mesafe, adet * giris)


def bolum_limitine_sigar(mevcut_bolum_degeri: float, yeni_deger: float,
                         hesap_degeri: float, pay: float) -> bool:
    """Bölüm (swing/gün içi) toplamı hesap × pay'ı aşamaz."""
    return mevcut_bolum_degeri + yeni_deger <= hesap_degeri * pay + EPS


def kaldirac_yok(toplam_pozisyon_degeri: float, yeni_deger: float, hesap_degeri: float) -> bool:
    """Toplam pozisyon değeri hiçbir an hesap değerini aşamaz."""
    return toplam_pozisyon_degeri + yeni_deger <= hesap_degeri + EPS


def gunluk_zarar_limiti_asildi(gun_basi_deger: float, guncel_deger: float, limit: float) -> bool:
    """Gerçekleşen + açık zarar −limit'e ULAŞTIYSA True."""
    return guncel_deger / gun_basi_deger - 1.0 <= -limit + EPS


def dusus_freni_tetiklendi(zirve: float, guncel_deger: float, limit: float) -> bool:
    """Zirveden −limit kadar düşüldüyse True."""
    return guncel_deger <= zirve * (1.0 - limit) + EPS


def r_carpani(kar_zarar: float, baslangic_risk_dolar: float) -> float:
    if baslangic_risk_dolar <= 0:
        raise TanimsizDurum("başlangıç riski sıfır")
    return kar_zarar / baslangic_risk_dolar
