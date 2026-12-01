"""Swing + gün içi birleşik sonuç (2019-2025, ortak dönem).

Yaklaşım: iki bölüm ayrı simüle edildi; birleşik değer = 10.000 × swing getiri endeksi
+ gün içi kümülatif kâr/zarar. (Adet hesapları her bölümün kendi eğrisine göre yapıldı.)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trader import metrikler  # noqa: E402

C = Path(__file__).resolve().parent / "sonuclar"


def main():
    sw = pd.read_csv(C / "swing_deger.csv", index_col=0, parse_dates=True)
    gi = pd.read_csv(C / "gun_ici_deger.csv", index_col=0, parse_dates=True)["deger"]
    ortak = sw.index.intersection(gi.index)
    sw = sw.loc[ortak]
    bas = 10000.0
    birlesik = bas * sw["sistem"] / sw["sistem"].iloc[0] + (gi.loc[ortak] - bas)
    spy = bas * sw["spy"] / sw["spy"].iloc[0]
    swing = bas * sw["sistem"] / sw["sistem"].iloc[0]
    df = pd.DataFrame({"birlesik": birlesik, "swing": swing, "gun_ici": gi.loc[ortak], "spy": spy})
    df.to_csv(C / "birlesik_deger.csv")
    sonuc = {}
    for k in df:
        p = metrikler.pencere_dagilimi(df[k])
        sonuc[k] = {**metrikler.ozet(df[k]), **{f"21g_{a}": b for a, b in p.items() if a != "seri"}}
    (C / "birlesik_ozet.json").write_text(json.dumps(sonuc, indent=2, default=float, ensure_ascii=False), encoding="utf-8")
    print(pd.DataFrame(sonuc).T[["yillik_getiri", "max_dusus", "sharpe", "en_kotu_ay", "21g_pozitif_oran",
                                 "21g_p10", "21g_p50", "21g_p90"]].astype(float).round(4).to_string())


if __name__ == "__main__":
    main()
