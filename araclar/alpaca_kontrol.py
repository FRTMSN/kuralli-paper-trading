"""Alpaca anahtarlarını dener; anahtarları EKRANA YAZMAZ. Hesap bakiyesini ve veri erişimini kontrol eder."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent


def env_yukle():
    for satir in (KOK / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in satir and not satir.strip().startswith("#"):
            k, v = satir.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main():
    env_yukle()
    key, sec = os.environ.get("ALPACA_API_KEY", ""), os.environ.get("ALPACA_SECRET_KEY", "")
    if not key or "BURAYA" in key or not sec or "BURAYA" in sec:
        sys.exit("HATA: .env dosyasına anahtarlar yapıştırılmamış.")
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.trading.client import TradingClient

    try:
        hesap = TradingClient(key, sec, paper=True).get_account()
    except Exception as e:  # noqa: BLE001
        sys.exit(f"HATA: Alpaca bağlantısı başarısız ({type(e).__name__}). Anahtarlar PAPER hesabına ait mi?")
    print(f"Bağlantı OK — hesap durumu: {hesap.status}")
    print(f"Hesap değeri: {float(hesap.equity):,.2f} $  (beklenen 30.000 $)")
    print(f"Açığa satış: {'açık' if hesap.shorting_enabled else 'KAPALI'}")
    print(f"PDT işareti: {hesap.pattern_day_trader}")
    veri = StockHistoricalDataClient(key, sec)
    bas = datetime(2024, 3, 1)
    bars = veri.get_stock_bars(StockBarsRequest(symbol_or_symbols="SPY", timeframe=TimeFrame.Minute,
                                                start=bas, end=bas + timedelta(days=1), feed="iex")).df
    print(f"Dakikalık veri erişimi OK ({len(bars)} mum)")


if __name__ == "__main__":
    main()
