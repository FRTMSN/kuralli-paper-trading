"""MÜHÜRLÜ TEST VERİSİ (Ocak–Kasım 2026) indirici.

Bu veri geliştirme sırasında HİÇ kullanılmadı. Eleme eşikleri docs/varyant_kaydi.md'ye yazılıp commit
edildikten sonra backtest/dogrulama.py --muhur ile yalnızca BİR KEZ açılır. Bu dosya sadece indirir,
hiçbir sonuç hesaplamaz.
"""
from __future__ import annotations

import pickle
import sys
from datetime import datetime
from pathlib import Path

import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from trader import evren  # noqa: E402
from trader.ayarlar import KOK  # noqa: E402

GUNLUK = KOK / "data" / "cache" / "gunluk_2008_2026.pkl"
DAKIKA = KOK / "data" / "cache" / "dakika_2026"
MUHUR_BAS, MUHUR_BIT = "2026-01-01", "2026-11-30"


def gunluk():
    import veri_gunluk
    veri_gunluk.ONBELLEK = GUNLUK
    return veri_gunluk.indir("2008-06-01", "2026-12-01")


def dakika():
    import veri_dakika
    veri_dakika.main(klasor=DAKIKA, bas="2025-10-01", bit=MUHUR_BIT,
                     gunluk_aralik=(datetime(2025, 1, 1), datetime(2026, 12, 1)), dk_bas=MUHUR_BAS)


if __name__ == "__main__":
    print("günlük:", len(gunluk()), "sembol", flush=True)
    dakika()
