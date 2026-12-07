"""SWING kuralları (Bölüm 4-6). Backtest ve canlı sistem AYNI fonksiyonları kullanır.

Girdi veri çerçevesi sütunları (günlük, temettü+bölünme düzeltilmiş):
    open, high, low, close, ham_kapanis (düzeltilmemiş kapanış), volume
"""
from __future__ import annotations

import math
import numbers
from dataclasses import dataclass, field

import pandas as pd

from . import gostergeler as g
from .risk import TanimsizDurum, adet_hesapla, bolum_limitine_sigar

RSI2 = "6A"
DONCHIAN = "6B"


def gostergeleri_ekle(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    s = cfg["swing"]
    r, d = s["rsi2"], s["donchian"]
    ev = cfg["evren"]
    df = df.copy()
    df["sma200"] = g.sma(df["close"], r["trend_sma"])
    df["sma5"] = g.sma(df["close"], r["cikis_sma"])
    df["rsi2"] = g.rsi_wilder(df["close"], r["rsi_periyot"])
    df["atr_rsi"] = g.atr_wilder(df["high"], df["low"], df["close"], r["atr_periyot"])
    df["atr_don"] = g.atr_wilder(df["high"], df["low"], df["close"], d["atr_periyot"])
    df["hh_giris"] = g.onceki_en_yuksek(df["high"], d["giris_gun"])
    df["ll_cikis"] = g.onceki_en_dusuk(df["low"], d["cikis_gun"])
    df["islem_degeri_ort"] = (df["ham_kapanis"] * df["volume"]).rolling(ev["ort_gun"], min_periods=ev["ort_gun"]).mean()
    return df


def _sayi(x) -> bool:
    return isinstance(x, numbers.Real) and not isinstance(x, bool) and math.isfinite(x)


def rejim(spy_satir: pd.Series, cfg: dict) -> str:
    """POZITIF: SPY kapanışı > SMA200. Veri eksikse TANIMSIZ."""
    if not (_sayi(spy_satir.get("close")) and _sayi(spy_satir.get("sma200"))):
        raise TanimsizDurum("SPY SMA200 hesaplanamadı")
    return "POZITIF" if spy_satir["close"] > spy_satir["sma200"] else "NEGATIF"


def evrene_uygun(satir: pd.Series, cfg: dict) -> tuple[bool, str]:
    ev = cfg["evren"]
    if not _sayi(satir.get("islem_degeri_ort")):
        return False, "veri yetersiz"
    if satir["ham_kapanis"] <= ev["min_fiyat"]:
        return False, f"fiyat {satir['ham_kapanis']:.2f} ≤ {ev['min_fiyat']}"
    if satir["islem_degeri_ort"] <= ev["min_ort_islem_degeri"]:
        return False, f"20g ort. işlem değeri {satir['islem_degeri_ort']/1e6:.0f}M$ ≤ 50M$"
    return True, ""


@dataclass
class Aday:
    sembol: str
    strateji: str
    siralama: float           # küçük olan önce
    atr: float
    stop_kat: float
    neden: str


def rsi2_giris(satir: pd.Series, cfg: dict) -> str | None:
    r = cfg["swing"]["rsi2"]
    if not all(_sayi(satir.get(k)) for k in ("close", "sma200", "rsi2", "atr_rsi")):
        return None
    if satir["close"] > satir["sma200"] and satir["rsi2"] < r["giris_esik"]:
        return (f"RSI(2)={satir['rsi2']:.1f} < {r['giris_esik']} ve kapanış {satir['close']:.2f} "
                f"> SMA200 {satir['sma200']:.2f}")
    return None


def donchian_giris(satir: pd.Series, cfg: dict) -> str | None:
    d = cfg["swing"]["donchian"]
    if not all(_sayi(satir.get(k)) for k in ("close", "hh_giris", "atr_don")):
        return None
    if satir["close"] > satir["hh_giris"]:
        return (f"Kapanış {satir['close']:.2f} > önceki {d['giris_gun']} gün en yüksek "
                f"{satir['hh_giris']:.2f}")
    return None


def rsi2_cikis(satir: pd.Series, gun_sayisi: int, cfg: dict) -> str | None:
    r = cfg["swing"]["rsi2"]
    if _sayi(satir.get("sma5")) and satir["close"] > satir["sma5"]:
        return f"Kapanış {satir['close']:.2f} > SMA(5) {satir['sma5']:.2f}"
    if gun_sayisi >= r["max_gun"]:
        return f"{r['max_gun']} işlem günü doldu"
    return None


def donchian_cikis(satir: pd.Series, cfg: dict) -> str | None:
    d = cfg["swing"]["donchian"]
    if _sayi(satir.get("ll_cikis")) and satir["close"] < satir["ll_cikis"]:
        return (f"Kapanış {satir['close']:.2f} < önceki {d['cikis_gun']} gün en düşük "
                f"{satir['ll_cikis']:.2f}")
    return None


@dataclass
class GunlukKarar:
    rejim: str
    cikislar: dict[str, str] = field(default_factory=dict)       # sembol -> neden
    adaylar: list[Aday] = field(default_factory=list)            # öncelik sırasıyla
    tanimsiz: list[str] = field(default_factory=list)


def kapanis_kararlari(satirlar: dict[str, pd.Series], acik: dict[str, tuple[str, int]],
                      cfg: dict, rejim_sembol: str = "SPY") -> GunlukKarar:
    """Kapanıştan sonra: çıkış sinyalleri + yarın açılışta girilecek adaylar.

    satirlar: sembol -> o günün gösterge satırı (o gün bar yoksa sembol hiç olmamalı)
    acik: sembol -> (strateji, kaç gündür açık; giriş günü kapanışında 1)
    """
    karar = GunlukKarar(rejim="TANIMSIZ")
    try:
        karar.rejim = rejim(satirlar[rejim_sembol], cfg)
    except (KeyError, TanimsizDurum) as e:
        karar.tanimsiz.append(f"Rejim hesaplanamadı: {e}")

    for sembol, (strateji, gun) in acik.items():
        satir = satirlar.get(sembol)
        if satir is None:
            karar.tanimsiz.append(f"{sembol}: bugün veri yok, çıkış kontrol edilemedi")
            continue
        neden = rsi2_cikis(satir, gun, cfg) if strateji == RSI2 else donchian_cikis(satir, cfg)
        if neden:
            karar.cikislar[sembol] = neden

    if karar.rejim != "POZITIF":
        return karar

    rsi_l, don_l = [], []
    acik_mi = cfg.get("strateji_acik", {})     # doğrulama kapısından geçemeyen stratejiye yeni giriş yok
    r, d = cfg["swing"]["rsi2"], cfg["swing"]["donchian"]
    for sembol, satir in satirlar.items():
        if sembol in acik:
            continue
        uygun, _ = evrene_uygun(satir, cfg)
        if not uygun:
            continue
        n = rsi2_giris(satir, cfg) if acik_mi.get(RSI2, True) else None
        if n:
            rsi_l.append(Aday(sembol, RSI2, satir["rsi2"], satir["atr_rsi"], r["stop_atr_kat"], n))
            continue  # aynı hisse iki stratejide tutulmaz; 6A önce değerlendirilir
        n = donchian_giris(satir, cfg) if acik_mi.get(DONCHIAN, True) else None
        if n:
            oran = satir["close"] / satir["hh_giris"]
            don_l.append(Aday(sembol, DONCHIAN, -oran, satir["atr_don"], d["stop_atr_kat"],
                              n + f" (oran {oran:.4f})"))
    rsi_l.sort(key=lambda a: (a.siralama, a.sembol))
    don_l.sort(key=lambda a: (a.siralama, a.sembol))
    karar.adaylar = rsi_l + don_l
    return karar


@dataclass
class GirisEmri:
    sembol: str
    strateji: str
    adet: int
    referans_fiyat: float
    stop: float
    atr: float
    stop_kat: float
    neden: str


def giris_emirlerini_planla(adaylar: list[Aday], fiyatlar: dict[str, float],
                            hesap_degeri: float, swing_mevcut_deger: float,
                            toplam_mevcut_deger: float,
                            acik_sayilari: dict[str, int], cfg: dict
                            ) -> tuple[list[GirisEmri], list[tuple[str, str]]]:
    """Açılışta (çıkışlardan SONRA) adayları sırayla emre çevirir.

    Bölüm limitine sığmayan aday küçültülmez, atlanır (karar #5).
    """
    rk = cfg["risk"]
    limitler = {RSI2: cfg["swing"]["rsi2"]["max_pozisyon"], DONCHIAN: cfg["swing"]["donchian"]["max_pozisyon"]}
    sayilar = dict(acik_sayilari)
    emirler, atlanan = [], []
    swing_deger, toplam_deger = swing_mevcut_deger, toplam_mevcut_deger
    for a in adaylar:
        if sayilar.get(a.strateji, 0) >= limitler[a.strateji]:
            atlanan.append((a.sembol, f"{a.strateji} en fazla {limitler[a.strateji]} pozisyon"))
            continue
        fiyat = fiyatlar.get(a.sembol)
        if not _sayi(fiyat) or fiyat <= 0:
            atlanan.append((a.sembol, "TANIMSIZ DURUM: açılış fiyatı yok"))
            continue
        stop = fiyat - a.stop_kat * a.atr
        try:
            sonuc = adet_hesapla(hesap_degeri, fiyat, stop, rk["islem_basina_risk"], rk["tek_pozisyon_max"])
        except TanimsizDurum as e:
            atlanan.append((a.sembol, f"TANIMSIZ DURUM: {e}"))
            continue
        if sonuc.adet < 1:
            atlanan.append((a.sembol, "adet 0 (tam sayı yuvarlama)"))
            continue
        if not bolum_limitine_sigar(swing_deger, sonuc.pozisyon_degeri, hesap_degeri, cfg["sermaye"]["swing_pay"]):
            atlanan.append((a.sembol, "swing bölüm limiti (%50) dolu"))
            continue
        if toplam_deger + sonuc.pozisyon_degeri > hesap_degeri:
            atlanan.append((a.sembol, "kaldıraç yasağı"))
            continue
        emirler.append(GirisEmri(a.sembol, a.strateji, sonuc.adet, fiyat, stop, a.atr, a.stop_kat, a.neden))
        sayilar[a.strateji] = sayilar.get(a.strateji, 0) + 1
        swing_deger += sonuc.pozisyon_degeri
        toplam_deger += sonuc.pozisyon_degeri
    return emirler, atlanan
