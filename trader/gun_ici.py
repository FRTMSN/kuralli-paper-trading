"""GÜN İÇİ kuralları (Bölüm 7). Backtest ve canlı sistem AYNI fonksiyonları kullanır."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .risk import TanimsizDurum, adet_hesapla

ORB = "7A"
SPY_MOM = "7B"


@dataclass(frozen=True)
class AcilisMumu:
    acilis: float
    yuksek: float
    dusuk: float
    kapanis: float
    hacim: float


@dataclass
class OrbAday:
    sembol: str
    rvol: float
    yon: str            # "long" | "short"
    mum: AcilisMumu
    atr: float
    neden: str


@dataclass
class GunIciEmir:
    sembol: str
    strateji: str
    yon: str
    adet: int
    giris: float        # ORB: tetik (stop-giriş) fiyatı; 7B: referans fiyat
    stop: float
    neden: str


def _gecerli(*x) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in x)


def orb_adaylari(veriler: dict[str, tuple[AcilisMumu, float, float]], cfg: dict,
                 haric: set[str] = frozenset()) -> tuple[list[OrbAday], list[tuple[str, str]]]:
    """veriler: sembol -> (ilk 5 dk mumu, son 14 günün aynı 5 dk ort. hacmi, günlük ATR(14)).

    RVOL ≥ 1 ve ATR > 0,50 $ olanlardan en yüksek RVOL'lu 5 hisse; doji olan seçilir ama işlem yapılmaz.
    """
    o = cfg["gun_ici"]["orb"]
    uygun, atlanan = [], []
    for s, (mum, ort_hacim, atr) in veriler.items():
        if s in haric:
            atlanan.append((s, "swing'de tutuluyor (çakışma)"))
            continue
        if not _gecerli(mum.acilis, mum.kapanis, mum.hacim, ort_hacim, atr) or ort_hacim <= 0:
            continue
        rvol = mum.hacim / ort_hacim
        if rvol >= o["min_rvol"] and atr > o["min_atr"]:
            uygun.append((rvol, s, mum, atr))
    uygun.sort(key=lambda x: (-x[0], x[1]))
    adaylar = []
    for rvol, s, mum, atr in uygun[: o["hisse_sayisi"]]:
        if mum.kapanis > mum.acilis:
            yon = "long"
        elif mum.kapanis < mum.acilis:
            yon = "short"
        else:
            atlanan.append((s, f"doji (RVOL {rvol:.2f}) — işlem yok"))
            continue
        renk = "yeşil" if yon == "long" else "kırmızı"
        adaylar.append(OrbAday(s, rvol, yon, mum, atr,
                               f"RVOL {rvol:.2f}, ilk 5 dk {renk}, ATR {atr:.2f}"))
    return adaylar, atlanan


def orb_emri(aday: OrbAday, hesap_degeri: float, cfg: dict) -> GunIciEmir:
    o, rk = cfg["gun_ici"]["orb"], cfg["risk"]
    mesafe = o["stop_atr_orani"] * aday.atr
    if aday.yon == "long":
        giris, stop = aday.mum.yuksek, aday.mum.yuksek - mesafe
    else:
        giris, stop = aday.mum.dusuk, aday.mum.dusuk + mesafe
    tavan = min(rk["tek_pozisyon_max"], o["pozisyon_max"])
    s = adet_hesapla(hesap_degeri, giris, stop, rk["islem_basina_risk"], tavan)
    yer = "üstüne buy-stop" if aday.yon == "long" else "altına sell-stop"
    return GunIciEmir(aday.sembol, ORB, aday.yon, s.adet, round(giris, 2), round(stop, 2),
                      f"{aday.neden}; açılış mumu {yer} {giris:.2f}")


def spy_momentum_emri(fiyat_1000: float, onceki_kapanis: float, giris_fiyati: float,
                      hesap_degeri: float, cfg: dict) -> tuple[GunIciEmir | None, str]:
    m = cfg["gun_ici"]["spy_momentum"]
    if not _gecerli(fiyat_1000, onceki_kapanis, giris_fiyati) or onceki_kapanis <= 0 or giris_fiyati <= 0:
        raise TanimsizDurum("SPY fiyat verisi eksik")
    r1 = fiyat_1000 / onceki_kapanis - 1
    if abs(r1) < m["esik"]:
        return None, f"|r1| = {r1:+.3%} < {m['esik']:.2%} → işlem yok"
    yon = "long" if r1 > 0 else "short"
    adet = int(math.floor(hesap_degeri * m["pozisyon_orani"] / giris_fiyati + 1e-9))
    stop = giris_fiyati * (1 - m["stop_orani"]) if yon == "long" else giris_fiyati * (1 + m["stop_orani"])
    neden = f"r1 = {r1:+.3%} (10:00 {fiyat_1000:.2f} / önceki kapanış {onceki_kapanis:.2f})"
    return GunIciEmir(m["sembol"], SPY_MOM, yon, adet, giris_fiyati, round(stop, 2), neden), neden
