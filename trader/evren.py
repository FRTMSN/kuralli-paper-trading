"""İşlem evreni: S&P 100 + SPY, QQQ. Deneme başında dondurulup data/universe.csv'ye yazılır."""
from __future__ import annotations

import io
from datetime import date

import pandas as pd
import requests

from .ayarlar import KOK

WIKI = "https://en.wikipedia.org/wiki/S%26P_100"
DOSYA = KOK / "data" / "universe.csv"


def wikipedia_cek() -> list[str]:
    html = requests.get(WIKI, headers={"User-Agent": "paper-trading-research/1.0"}, timeout=30).text
    for t in pd.read_html(io.StringIO(html)):
        if "Symbol" in t.columns and len(t) >= 95:
            return sorted(t["Symbol"].astype(str).str.strip().tolist())
    raise RuntimeError("S&P 100 tablosu bulunamadı")


def dondur(ekler: list[str]) -> pd.DataFrame:
    semboller = wikipedia_cek()
    df = pd.DataFrame({"sembol": semboller + [e for e in ekler if e not in semboller]})
    df["kaynak"] = ["S&P100"] * len(semboller) + ["ek"] * (len(df) - len(semboller))
    df["dondurma_tarihi"] = date.today().isoformat()
    DOSYA.parent.mkdir(exist_ok=True)
    df.to_csv(DOSYA, index=False)
    return df


def oku() -> list[str]:
    return pd.read_csv(DOSYA)["sembol"].tolist()


def yahoo_sembol(s: str) -> str:
    return s.replace(".", "-")
