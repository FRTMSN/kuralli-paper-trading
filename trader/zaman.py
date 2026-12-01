"""Zaman: tüm saatler America/New_York. Bekleme Alpaca sunucu saatine göre yapılır."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


class Saat:
    """Alpaca saatiyle yerel saat arasındaki farkı bir kez ölçer, sonra yerel saati düzeltir."""

    def __init__(self, broker=None):
        self.fark = timedelta(0)
        if broker is not None:
            try:
                sunucu = broker.sunucu_saati()
                self.fark = sunucu - datetime.now(NY)
            except Exception:  # noqa: BLE001 — saat alınamazsa yerel saat kullanılır
                pass

    def simdi(self) -> datetime:
        return datetime.now(NY) + self.fark

    def bekle(self, hedef: datetime, kuru: bool = False) -> float:
        """Hedef saate kadar bekler; kuru modda beklemez. Gecikmeyi (sn) döndürür (hedef geçmişse > 0)."""
        kalan = (hedef - self.simdi()).total_seconds()
        if kalan <= 0:
            return -kalan
        if kuru:
            return 0.0
        while kalan > 0:
            time.sleep(min(kalan, 20))
            kalan = (hedef - self.simdi()).total_seconds()
        return 0.0


def saat_kur(gun: date, hhmm: str) -> datetime:
    parca = [int(x) for x in hhmm.split(":")]
    while len(parca) < 3:
        parca.append(0)
    return datetime(gun.year, gun.month, gun.day, *parca, tzinfo=NY)
