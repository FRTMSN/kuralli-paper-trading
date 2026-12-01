"""Backtest için günlük veri (Yahoo Finance). 2010 öncesi 200 günlük ısınma payı dahil.

Sinyaller temettü+bölünme düzeltilmiş OHLC ile; fiyat filtresi ve işlem değeri ham kapanışla.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import pandas as pd
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trader import evren  # noqa: E402
from trader.ayarlar import KOK  # noqa: E402

ONBELLEK = KOK / "data" / "cache" / "gunluk_2008_2025.pkl"


def indir(baslangic="2008-06-01", bitis="2026-01-01") -> dict[str, pd.DataFrame]:
    if ONBELLEK.exists():
        return pickle.loads(ONBELLEK.read_bytes())
    semboller = evren.oku()
    ham = yf.download([evren.yahoo_sembol(s) for s in semboller], start=baslangic, end=bitis,
                      auto_adjust=False, group_by="ticker", progress=False, threads=True)
    sonuc = {}
    for s in semboller:
        y = evren.yahoo_sembol(s)
        if y not in ham.columns.get_level_values(0):
            continue
        d = ham[y].dropna(subset=["Open", "High", "Low", "Close", "Adj Close"])
        d = d[d["Volume"] > 0]
        if d.empty:
            continue
        k = d["Adj Close"] / d["Close"]
        sonuc[s] = pd.DataFrame({
            "open": d["Open"] * k, "high": d["High"] * k, "low": d["Low"] * k,
            "close": d["Adj Close"], "ham_kapanis": d["Close"], "volume": d["Volume"],
        })
    ONBELLEK.parent.mkdir(parents=True, exist_ok=True)
    ONBELLEK.write_bytes(pickle.dumps(sonuc))
    return sonuc


if __name__ == "__main__":
    v = indir()
    print(len(v), "sembol")
    for s, d in sorted(v.items(), key=lambda x: x[1].index[0])[-15:]:
        print(s, d.index[0].date(), len(d))
