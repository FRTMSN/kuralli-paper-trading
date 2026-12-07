"""Gün içi backtest verisi (Alpaca, 2019-2025).

1) Günlük SIP mumları (bölünme düzeltilmiş) → ATR(14), önceki kapanış
2) Her işlem günü: tüm evrenin ilk 5 dk mumu (IEX) → RVOL
3) Her işlem günü: RVOL'u en yüksek 8 aday + SPY için 1 dakikalık mumlar (IEX)
Canlı sistemle aynı kaynak: gün içi IEX, günlük SIP.
"""
from __future__ import annotations

import os
import pickle
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from araclar.alpaca_kontrol import env_yukle  # noqa: E402
from trader import ayarlar, evren  # noqa: E402
from trader.ayarlar import KOK  # noqa: E402

KLASOR = KOK / "data" / "cache" / "dakika"
BAS, BIT = "2018-11-01", "2025-12-31"
ADAY_SAYISI = 8


def istemciler():
    env_yukle()
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.trading.client import TradingClient
    k, s = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
    return StockHistoricalDataClient(k, s), TradingClient(k, s, paper=True)


def _bars(veri, semboller, tf, bas, bit, feed):
    from alpaca.data.enums import Adjustment
    from alpaca.data.requests import StockBarsRequest
    for deneme in range(5):
        try:
            df = veri.get_stock_bars(StockBarsRequest(symbol_or_symbols=semboller, timeframe=tf, start=bas,
                                                      end=bit, feed=feed, adjustment=Adjustment.SPLIT)).df
            return df
        except Exception as e:  # noqa: BLE001
            print("tekrar:", type(e).__name__, e, flush=True)
            time.sleep(10 * (deneme + 1))
    raise RuntimeError("veri alınamadı")


def takvim(trading, bas=BAS, bit=BIT):
    from alpaca.trading.requests import GetCalendarRequest
    gunler = trading.get_calendar(GetCalendarRequest(start=pd.Timestamp(bas).date(), end=pd.Timestamp(bit).date()))
    ny = "America/New_York"
    def zaman(x):
        x = pd.Timestamp(x)
        return x.tz_localize(ny) if x.tzinfo is None else x.tz_convert(ny)
    return pd.DataFrame([{"tarih": pd.Timestamp(g.date), "acilis": zaman(g.open), "kapanis": zaman(g.close)}
                         for g in gunler]).set_index("tarih")


def main(klasor=KLASOR, bas=BAS, bit=BIT, gunluk_aralik=(datetime(2018, 1, 1), datetime(2026, 1, 1)),
         dk_bas="2019-01-01"):
    """Varsayılan: geliştirme verisi 2019-2025. Mühürlü 2026 verisi için backtest/veri_2026.py."""
    from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
    cfg = ayarlar.yukle()
    KLASOR = klasor
    KLASOR.mkdir(parents=True, exist_ok=True)
    veri, trading = istemciler()
    semboller = evren.oku()

    tk_yol = KLASOR / "takvim.pkl"
    if not tk_yol.exists():
        tk_yol.write_bytes(pickle.dumps(takvim(trading, bas, bit)))
    tk = pickle.loads(tk_yol.read_bytes())

    gunluk_yol = KLASOR / "gunluk_sip.pkl"
    if not gunluk_yol.exists():
        df = _bars(veri, semboller, TimeFrame.Day, *gunluk_aralik, "sip")
        gunluk_yol.write_bytes(pickle.dumps(df))
        print("günlük SIP:", len(df), flush=True)

    # 2) ilk 5 dk mumları
    ilk_yol = KLASOR / "ilk5.pkl"
    ilk = pickle.loads(ilk_yol.read_bytes()) if ilk_yol.exists() else {}
    bes = TimeFrame(5, TimeFrameUnit.Minute)
    for i, (t, r) in enumerate(tk.iterrows()):
        if t in ilk:
            continue
        df = _bars(veri, semboller, bes, r.acilis.to_pydatetime(), (r.acilis + timedelta(minutes=4)).to_pydatetime(), "iex")
        ilk[t] = df.reset_index(level=1, drop=True) if len(df) else pd.DataFrame()
        if i % 50 == 0:
            ilk_yol.write_bytes(pickle.dumps(ilk))
            print("ilk5", t.date(), flush=True)
    ilk_yol.write_bytes(pickle.dumps(ilk))

    # RVOL sıralaması → 1 dk indirilecek adaylar
    hacim = pd.DataFrame({t: d["volume"] for t, d in ilk.items() if len(d)}).T.sort_index()
    ort = hacim.shift(1).rolling(cfg["gun_ici"]["orb"]["rvol_gun"], min_periods=cfg["gun_ici"]["orb"]["rvol_gun"]).mean()
    rvol = hacim / ort

    # 3) 1 dk mumlar
    dk_yol = KLASOR / "dakika1.pkl"
    dk = pickle.loads(dk_yol.read_bytes()) if dk_yol.exists() else {}
    for i, (t, r) in enumerate(tk.loc[dk_bas:].iterrows()):
        if t in dk:
            continue
        adaylar = rvol.loc[t].dropna().sort_values(ascending=False).index[:ADAY_SAYISI].tolist() if t in rvol.index else []
        sem = sorted(set(adaylar) | {"SPY"})
        df = _bars(veri, sem, TimeFrame.Minute, r.acilis.to_pydatetime(), r.kapanis.to_pydatetime(), "iex")
        dk[t] = df.astype("float32")
        if i % 50 == 0:
            dk_yol.write_bytes(pickle.dumps(dk))
            print("1dk", t.date(), flush=True)
    dk_yol.write_bytes(pickle.dumps(dk))
    print("BİTTİ", flush=True)


if __name__ == "__main__":
    main()
