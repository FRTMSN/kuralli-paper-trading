"""DOĞRULAMA KAPISI — trade-bot-starter "Doğrulama kontrol listesi"nin her maddesi, strateji strateji.

Eşikler ve grid docs/varyant_kaydi.md'de ÖNCEDEN kaydedildi (sonuçlara bakmadan). Kullanım:

    python backtest/dogrulama.py gelistirme   # 2010-2025 / 2019-2025: kriter 1, 2, 4, 5 + tüm analizler
    python backtest/dogrulama.py muhur        # 2026 mühürlü veri: kriter 3 (yalnızca BİR KEZ çalışır)
    python backtest/dogrulama.py rapor        # rapor/dogrulama_raporu.html + karar tablosu

Backtest = canlı kod: stratejiler trader/swing.py ve trader/gun_ici.py fonksiyonlarıyla, mevcut
backtest/swing_backtest.py ve backtest/gun_ici_backtest.py simülatörleri üzerinden çalışır.
"""
from __future__ import annotations

import copy
import itertools
import json
import math
import pickle
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "backtest"))
from trader import ayarlar, gostergeler, swing  # noqa: E402

SONUC = KOK / "backtest" / "sonuclar"
GEL_JSON = SONUC / "dogrulama_gelistirme.json"
MUHUR_JSON = SONUC / "dogrulama_muhur.json"
RAPOR = KOK / "rapor" / "dogrulama_raporu.html"
N_DENEME = 80                     # docs/varyant_kaydi.md → deneme sayacı
KONTROL_SAYISI = 10
BOOT = 10000
MC = 5000
ISCI = 6

DONEM = {
    "swing": {"gel": ("2010-01-04", "2025-12-31"), "muhur": ("2026-01-01", "2026-11-30"),
              "is": (2010, 2017), "oos": (2018, 2025), "wf_test": range(2014, 2026), "wf_egitim": 4},
    "gun_ici": {"gel": ("2019-01-01", "2025-12-31"), "muhur": ("2026-01-01", "2026-11-30"),
                "is": (2019, 2022), "oos": (2023, 2025), "wf_test": range(2021, 2026), "wf_egitim": 2},
}
BOLUM = {"6A": "swing", "6B": "swing", "7A": "gun_ici", "7B": "gun_ici"}
AD = {"6A": "RSI(2) düşüşte alım", "6B": "Donchian zirve kırılımı", "7A": "ORB açılış kırılımı",
      "7B": "SPY gün içi momentum"}
GRID = {
    "6A": {("swing", "rsi2", "giris_esik"): [5, 10, 15], ("swing", "rsi2", "cikis_sma"): [3, 5, 7],
           ("swing", "rsi2", "stop_atr_kat"): [2, 3, 4]},
    "6B": {("swing", "donchian", "giris_gun"): [40, 55, 70], ("swing", "donchian", "cikis_gun"): [10, 20, 30],
           ("swing", "donchian", "stop_atr_kat"): [1.5, 2, 3]},
    "7A": {("gun_ici", "orb", "stop_atr_orani"): [0.05, 0.10, 0.20, 0.50],
           ("gun_ici", "orb", "min_rvol"): [1.0, 1.5, 2.0]},
    "7B": {("gun_ici", "spy_momentum", "esik"): [0.0005, 0.001, 0.002],
           ("gun_ici", "spy_momentum", "stop_orani"): [0.0025, 0.005, 0.01]},
}

if __import__("os").environ.get("DOGRULAMA_DUMAN"):       # sadece kod denemesi: kısa dönem, küçük grid
    DONEM["swing"].update(gel=("2014-01-02", "2016-12-31"), wf_test=range(2016, 2017), wf_egitim=2,
                          **{"is": (2014, 2015), "oos": (2016, 2016)})
    DONEM["gun_ici"].update(gel=("2023-01-01", "2023-04-30"), wf_test=range(2023, 2024), wf_egitim=1,
                            **{"is": (2023, 2023), "oos": (2023, 2023)})
    GRID = {k: dict(list(v.items())[:1]) for k, v in GRID.items()}
    KONTROL_SAYISI = 2
    SONUC = SONUC / "duman"
    SONUC.mkdir(exist_ok=True)
    GEL_JSON, MUHUR_JSON = SONUC / "gel.json", SONUC / "muhur.json"
    # duman testinde mühürlü 2026 verisine DOKUNULMAZ: "muhur" aşaması geliştirme verisinin bir dilimiyle denenir
    DONEM["swing"]["muhur"] = ("2016-01-01", "2016-11-30")
    DONEM["gun_ici"]["muhur"] = ("2023-05-01", "2023-06-30")
    MUHUR_VERI = "gel"
else:
    MUHUR_VERI = "muhur"

# ---------------------------------------------------------------- veri (işçi süreç başına bir kez)
_V: dict = {}


def _gunluk(donem):
    donem = "gel" if donem == "gel" or MUHUR_VERI == "gel" else donem
    yol = KOK / "data" / "cache" / ("gunluk_2008_2025.pkl" if donem == "gel" else "gunluk_2008_2026.pkl")
    if yol not in _V:
        _V[yol] = pickle.loads(yol.read_bytes())
    return _V[yol]


def _dakika(donem):
    donem = "gel" if donem == "gel" or MUHUR_VERI == "gel" else donem
    klasor = KOK / "data" / "cache" / ("dakika" if donem == "gel" else "dakika_2026")
    if klasor not in _V:
        oku = lambda ad: pickle.loads((klasor / ad).read_bytes())  # noqa: E731
        _V[klasor] = (oku("takvim.pkl"), oku("gunluk_sip.pkl"), oku("ilk5.pkl"), oku("dakika1.pkl"))
    return _V[klasor]


def karistir(ham: dict, tohum: int) -> dict:
    """Kontrol verisi: her hissenin günlük getirileri karıştırılır (yön/örüntü bilgisi yok olur,
    oynaklık kalır). Likidite filtresi için ham kapanış ve hacim aynen kalır."""
    rng = np.random.default_rng(tohum)
    yeni = {}
    for s, d in ham.items():
        c = d["close"]
        onceki = c.shift(1)
        parca = pd.DataFrame({"rc": c / onceki, "ro": d["open"] / onceki, "rh": d["high"] / c,
                              "rl": d["low"] / c}).iloc[1:]
        if len(parca) < 2:
            continue
        p = parca.iloc[rng.permutation(len(parca))].to_numpy()
        kap = np.concatenate([[c.iloc[0]], c.iloc[0] * np.cumprod(p[:, 0])])
        ac = np.concatenate([[d["open"].iloc[0]], kap[:-1] * p[:, 1]])
        yu = np.concatenate([[d["high"].iloc[0]], kap[1:] * p[:, 2]])
        du = np.concatenate([[d["low"].iloc[0]], kap[1:] * p[:, 3]])
        yu = np.maximum.reduce([yu, ac, kap])
        du = np.minimum.reduce([du, ac, kap])
        yeni[s] = pd.DataFrame({"open": ac, "high": yu, "low": du, "close": kap,
                                "ham_kapanis": d["ham_kapanis"].to_numpy(), "volume": d["volume"].to_numpy()},
                               index=d.index)
    return yeni


# ---------------------------------------------------------------- tek çalıştırma
def _ayar(strateji, param, cfg0):
    cfg = copy.deepcopy(cfg0)
    cfg["strateji_acik"] = {}           # doğrulama kuralın KENDİSİNİ ölçer (canlıdaki kapı kararından bağımsız)
    for yol, deger in (param or {}).items():
        cfg[yol[0]][yol[1]][yol[2]] = deger
    if strateji == "6A":
        cfg["swing"]["donchian"]["max_pozisyon"] = 0
    elif strateji == "6B":
        cfg["swing"]["rsi2"]["max_pozisyon"] = 0
    elif strateji == "7A":
        cfg["gun_ici"]["spy_momentum"]["esik"] = 99.0        # 7B hiç tetiklenmez
    elif strateji == "7B":
        cfg["gun_ici"]["orb"]["hisse_sayisi"] = 0            # ORB adayı yok
    elif strateji == "SWING_TAM":                            # karar sonrası: tüm sermaye swing'de
        cfg["sermaye"]["swing_pay"] = 1.0
        cfg["sermaye"]["gun_ici_pay"] = 0.0
    return cfg


def _normal(isl: pd.DataFrame) -> pd.DataFrame:
    if isl.empty:
        return pd.DataFrame(columns=["tarih", "sembol", "strateji", "adet", "giris", "cikis", "stop",
                                     "kar_zarar", "r"])
    isl = isl.copy()
    isl["tarih"] = pd.to_datetime(isl["giris_tarihi"] if "giris_tarihi" in isl else isl["tarih"])
    return isl[["tarih", "sembol", "strateji", "adet", "giris", "cikis", "stop", "kar_zarar", "r"]]


def calis(is_):
    """is_: dict(strateji, param, donem, kontrol). Dönüş: (anahtar, işlemler, değer serisi)."""
    import gun_ici_backtest as gb
    import swing_backtest as sb
    st, donem, kontrol = is_["strateji"], is_["donem"], is_.get("kontrol")
    cfg = _ayar(st, is_.get("param"), ayarlar.yukle())
    bol = "swing" if st in ("6A", "6B", "SWING_TAM") else "gun_ici"
    bas, bit = DONEM[bol][donem]
    if bol == "swing":
        ham = _gunluk(donem)
        if kontrol is not None:
            ham = karistir(ham, kontrol)
        deger, isl, *_ = sb.calistir(bas, bit, cfg=cfg, ham=ham)
        deger = deger["deger"]
    else:
        yon = None
        if kontrol is not None:
            rng = np.random.default_rng(kontrol)
            yon = lambda _y: "long" if rng.random() < 0.5 else "short"  # noqa: E731
        deger, isl, _ = gb.calistir(cfg=cfg, veri=_dakika(donem), bas=bas, bit=bit, tutulan={}, yon_fonk=yon)
    if st in ("6A", "6B", "7A", "7B") and len(isl):
        isl = isl[isl["strateji"] == st]
    return is_["anahtar"], _normal(isl), deger


def _anahtar(st, param, donem, kontrol=None):
    p = ",".join(f"{k[-1]}={v}" for k, v in sorted((param or {}).items()))
    return f"{st}|{donem}|{p}|k{kontrol}"


def isleri_calistir(isler):
    sonuc = {}
    with ProcessPoolExecutor(max_workers=ISCI) as ex:
        for i, (k, isl, deg) in enumerate(ex.map(calis, isler)):
            sonuc[k] = (isl, deg)
            print(f"  {i + 1}/{len(isler)} {k}  işlem={len(isl)}", flush=True)
    return sonuc


# ---------------------------------------------------------------- istatistik
def beklenen(r) -> float:
    r = np.asarray(r, dtype=float)
    return float(r.mean()) if len(r) else float("nan")


def bootstrap(r, n=BOOT, tohum=1):
    r = np.asarray(r, dtype=float)
    if len(r) < 2:
        return [float("nan"), float("nan")]
    rng = np.random.default_rng(tohum)
    ort = r[rng.integers(0, len(r), (n, len(r)))].mean(axis=1)
    return [float(np.quantile(ort, 0.025)), float(np.quantile(ort, 0.975))]


def _risk(isl):
    risk = (isl["adet"] * (isl["giris"] - isl["stop"]).abs()).astype(float)
    ok = isl["r"].abs() > 1e-9
    risk[ok] = (isl.loc[ok, "kar_zarar"] / isl.loc[ok, "r"]).abs()
    return risk.replace(0, np.nan)


def maliyet_analizi(isl, kayma):
    """Maliyet stresi: her yönde kayma k katına çıkarsa R. Başabaş kayma: beklenen R'yi 0 yapan kayma."""
    if isl.empty:
        return {}
    birim = (isl["adet"] * (isl["giris"] + isl["cikis"]) / _risk(isl)).fillna(0)   # 1 birim kayma kaç R
    r = isl["r"]
    sonuc = {f"kat{k}": float((r - (k - 1) * kayma * birim).mean()) for k in (2, 3)}
    sonuc["sifir_maliyet"] = float((r + kayma * birim).mean())
    sonuc["basabas_kayma"] = float(kayma + r.mean() / birim.mean()) if birim.mean() > 0 else float("nan")
    sonuc["maliyet_r_islem_basi"] = float(2 * kayma * birim.mean())     # gidiş-dönüş maliyet, R cinsinden
    sonuc["varsayilan_kayma"] = kayma
    return sonuc


def mc_dusus(isl, deger, n=MC, tohum=2):
    """Monte Carlo karıştırma: işlem getirileri (giriş günündeki hesap değerine oranla) karıştırılır."""
    if len(isl) < 5:
        return {}
    d = deger.copy()
    d.index = pd.to_datetime(d.index)
    taban = d.reindex(pd.to_datetime(isl["tarih"]), method="ffill").to_numpy()   # giriş günü: sadece geçmiş
    taban = np.where(np.isnan(taban), d.iloc[0], taban)
    g = (isl["kar_zarar"].to_numpy() / taban)

    def dd(seri):
        e = np.cumprod(1 + seri)
        return (e / np.maximum.accumulate(np.concatenate([[1.0], e]))[1:] - 1).min()

    rng = np.random.default_rng(tohum)
    mc = np.array([dd(g[rng.permutation(len(g))]) for _ in range(n)])
    return {"gercek_sira": float(dd(g)), "medyan": float(np.median(mc)), "p95_kotu": float(np.quantile(mc, 0.05)),
            "p99_kotu": float(np.quantile(mc, 0.01))}


def deflated_sharpe(deger, grid_sharpe, n=N_DENEME):
    """Bailey & López de Prado (2014). Günlük Sharpe; beklenen en yüksek Sharpe N deneme ve grid varyansıyla."""
    g = deger.pct_change().dropna()
    g = g[g != 0] if (g != 0).sum() > 30 else g
    if len(g) < 30 or g.std() == 0:
        return {}
    sr = g.mean() / g.std()
    nd = NormalDist()
    v = float(np.var(grid_sharpe)) if len(grid_sharpe) > 1 else 0.0
    gamma = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - gamma) * nd.inv_cdf(1 - 1 / n) + gamma * nd.inv_cdf(1 - 1 / (n * math.e)))
    ca, ku = float(g.skew()), float(g.kurt() + 3)
    pay = math.sqrt(max(1e-12, 1 - ca * sr + (ku - 1) / 4 * sr ** 2))
    return {"sharpe_gunluk": float(sr), "sharpe_yillik": float(sr * math.sqrt(252)), "sr0_gunluk": sr0,
            "dsr": float(nd.cdf((sr - sr0) * math.sqrt(len(g) - 1) / pay)), "n_deneme": n}


def _sharpe(deger):
    g = deger.pct_change().dropna()
    return float(g.mean() / g.std()) if len(g) > 1 and g.std() > 0 else 0.0


def ozet_istatistik(isl, deger, kayma):
    r = isl["r"].astype(float)
    k = isl["kar_zarar"] > 0
    en_iyi = r.drop(r.idxmax()) if len(r) > 1 else r
    yillar = isl.groupby(isl["tarih"].dt.year)["r"].agg(["mean", "count"])
    sem = isl.groupby("sembol")["r"].agg(["sum", "count"])
    loo = [(r.sum() - sem.at[s, "sum"]) / (len(r) - sem.at[s, "count"]) for s in sem.index
           if len(r) - sem.at[s, "count"] > 0]
    bant = pd.qcut(isl["giris"], 3, labels=["düşük", "orta", "yüksek"], duplicates="drop") if len(isl) >= 9 else None
    d = deger.copy()
    d.index = pd.to_datetime(d.index)
    yil = (d.index[-1] - d.index[0]).days / 365.25 if len(d) > 1 else 0
    return {
        "islem": int(len(r)), "kazanma_orani": float(k.mean()) if len(r) else float("nan"),
        "ort_kazanc_r": float(r[k].mean()) if k.any() else 0.0, "ort_kayip_r": float(r[~k].mean()) if (~k).any() else 0.0,
        "beklenen_r": beklenen(r), "bootstrap95": bootstrap(r), "en_iyi_haric_r": beklenen(en_iyi),
        "toplam_kz": float(isl["kar_zarar"].sum()),
        "yillara_gore": {str(y): [float(v["mean"]), int(v["count"])] for y, v in yillar.iterrows()},
        "pozitif_yil_orani": float((yillar["mean"] > 0).mean()) if len(yillar) else float("nan"),
        "loo_min": float(min(loo)) if loo else float("nan"), "loo_max": float(max(loo)) if loo else float("nan"),
        "fiyat_bandi": ({str(b): float(v) for b, v in isl.groupby(bant, observed=True)["r"].mean().items()}
                        if bant is not None else {}),
        "maliyet": maliyet_analizi(isl, kayma),
        "mc_dusus": mc_dusus(isl, deger),
        "hesap": {"yillik_getiri": float((d.iloc[-1] / d.iloc[0]) ** (1 / yil) - 1) if yil > 0 else float("nan"),
                  "max_dusus": float((d / d.cummax() - 1).min()) if len(d) else float("nan"),
                  "sharpe_yillik": _sharpe(d) * math.sqrt(252)},
    }


def _yil_suz(isl, y1, y2):
    return isl[(isl["tarih"].dt.year >= y1) & (isl["tarih"].dt.year <= y2)]


def walk_forward(st, grid_sonuc):
    """grid_sonuc: [(param, işlemler)]. Her test yılı için eğitim yıllarında en iyi R'li nokta seçilir."""
    bol = DONEM[BOLUM[st]]
    dilimler, oos = [], []
    for y in bol["wf_test"]:
        en_iyi, en_iyi_r = None, -1e9
        for param, isl in grid_sonuc:
            egit = _yil_suz(isl, y - bol["wf_egitim"], y - 1)
            if len(egit) >= 30 and egit["r"].mean() > en_iyi_r:
                en_iyi, en_iyi_r = (param, isl), egit["r"].mean()
        if en_iyi is None:
            continue
        test = _yil_suz(en_iyi[1], y, y)
        oos.append(test)
        dilimler.append({"yil": y, "secilen": {k[-1]: v for k, v in en_iyi[0].items()},
                         "egitim_r": float(en_iyi_r), "test_r": beklenen(test["r"]), "test_islem": int(len(test))})
    birlesik = pd.concat(oos) if oos else pd.DataFrame(columns=["r"])
    return {"dilimler": dilimler, "oos_beklenen_r": beklenen(birlesik["r"]), "oos_islem": int(len(birlesik)),
            "oos_bootstrap95": bootstrap(birlesik["r"])}


# ---------------------------------------------------------------- geleceği görme taraması
def gelecek_taramasi():
    """Kesme testi: göstergeler sadece o güne kadarki veriyle hesaplandığında tam veriyle aynı çıkmalı."""
    cfg = ayarlar.yukle()
    ham = _gunluk("gel")
    rng = np.random.default_rng(3)
    semboller = sorted(ham)
    fark, kontrol = [], 0
    kolonlar = ["sma200", "sma5", "rsi2", "atr_rsi", "atr_don", "hh_giris", "ll_cikis", "islem_degeri_ort"]
    for s in rng.choice(semboller, 15, replace=False):
        tam = swing.gostergeleri_ekle(ham[s], cfg)
        for t in rng.choice(tam.index[400:], 4, replace=False):
            kes = swing.gostergeleri_ekle(ham[s].loc[:t], cfg).iloc[-1]
            for c in kolonlar:
                a, b = tam.at[t, c], kes[c]
                kontrol += 1
                if not ((np.isnan(a) and np.isnan(b)) or abs(a - b) <= 1e-9 * max(1, abs(a))):
                    fark.append(f"{s} {t.date()} {c}")
    # gün içi: ATR dünkü kapanışla (shift 1) — o güne kadarki veriyle yeniden hesaplanıp karşılaştırılır
    import gun_ici_backtest as gb
    _tk, gunluk, _ilk, _dk = _dakika("gel")
    atr, _k = gb.gunluk_hazirla(gunluk, cfg)
    n = cfg["gun_ici"]["orb"]["atr_periyot"]
    for s in rng.choice(list(atr.columns), 10, replace=False):
        d = gunluk.xs(s, level=0)
        d.index = d.index.tz_convert("America/New_York").normalize().tz_localize(None)
        for t in rng.choice(atr.index[100:], 5, replace=False):
            once = d[d.index < t]                          # sadece dünkü kapanışa kadarki veri
            if len(once) < n + 1:
                continue
            b = gostergeler.atr_wilder(once["high"], once["low"], once["close"], n).iloc[-1]
            a = atr.at[t, s]
            kontrol += 1
            if not ((np.isnan(a) and np.isnan(b)) or abs(a - b) <= 1e-9 * max(1, abs(a))):
                fark.append(f"ATR {s} {t.date()}")
    kod = subprocess.run(["git", "grep", "-nE", r"bfill|backfill|interpolate|shift\(-", "--", "trader", "backtest"],
                         cwd=KOK, capture_output=True, text=True, encoding="utf-8").stdout.strip().splitlines()
    kod = [k for k in kod if "dogrulama.py" not in k]
    return {"kontrol_sayisi": kontrol, "fark": fark[:20], "fark_sayisi": len(fark),
            "kod_taramasi": kod,
            "not": "metrikler.py'deki shift(-21) sadece 21 günlük getiri dağılımı raporu içindir; sinyal üretmez."}


# ---------------------------------------------------------------- aşamalar
def grid_noktalari(st):
    g = GRID[st]
    return [dict(zip(g.keys(), v)) for v in itertools.product(*g.values())]


def gelistirme():
    cfg = ayarlar.yukle()
    isler = []
    for st in ("6A", "6B", "7A", "7B"):
        for p in grid_noktalari(st):
            isler.append({"strateji": st, "param": p, "donem": "gel", "anahtar": _anahtar(st, p, "gel")})
        for k in range(KONTROL_SAYISI):
            isler.append({"strateji": st, "param": None, "donem": "gel", "kontrol": 100 + k,
                          "anahtar": _anahtar(st, None, "gel", 100 + k)})
    isler.append({"strateji": "SWING_TAM", "param": None, "donem": "gel", "anahtar": _anahtar("SWING_TAM", None, "gel")})
    # en uzun süren gün içi işleri önce
    isler.sort(key=lambda i: 0 if BOLUM.get(i["strateji"]) == "gun_ici" else 1)
    print(f"{len(isler)} çalıştırma başlıyor ({datetime.now():%H:%M})", flush=True)
    sonuc = isleri_calistir(isler)

    cikti = {"tarih": datetime.now().isoformat(timespec="seconds"), "config_hash": ayarlar.parmak_izi(),
             "strateji": {}, "gelecek_taramasi": gelecek_taramasi()}
    for st in ("6A", "6B", "7A", "7B"):
        bol = BOLUM[st]
        kayma = cfg["maliyet"]["swing_kayma" if bol == "swing" else "gun_ici_kayma"]
        temel_param = {yol: cfg[yol[0]][yol[1]][yol[2]] for yol in GRID[st]}
        isl, deg = sonuc[_anahtar(st, temel_param, "gel")]
        grid = [(p, sonuc[_anahtar(st, p, "gel")][0]) for p in grid_noktalari(st)]
        grid_tablo = [{"param": {k[-1]: v for k, v in p.items()}, "beklenen_r": beklenen(i["r"]), "islem": int(len(i)),
                       "temel": p == temel_param} for p, i in grid]
        grid_sh = [_sharpe(sonuc[_anahtar(st, p, "gel")][1]) for p in grid_noktalari(st)]
        kontrol = [beklenen(sonuc[_anahtar(st, None, "gel", 100 + k)][0]["r"]) for k in range(KONTROL_SAYISI)]
        y = DONEM[bol]
        ist = ozet_istatistik(isl, deg, kayma)
        wf = walk_forward(st, grid)
        plato = float(np.mean([g["beklenen_r"] > 0 for g in grid_tablo]))
        cikti["strateji"][st] = {
            "ad": AD[st], "bolum": bol, "temel_param": {k[-1]: v for k, v in temel_param.items()},
            "tum_donem": ist,
            "is": {"yillar": y["is"], "beklenen_r": beklenen(_yil_suz(isl, *y["is"])["r"]),
                   "islem": int(len(_yil_suz(isl, *y["is"])))},
            "oos": {"yillar": y["oos"], "beklenen_r": beklenen(_yil_suz(isl, *y["oos"])["r"]),
                    "islem": int(len(_yil_suz(isl, *y["oos"]))), "bootstrap95": bootstrap(_yil_suz(isl, *y["oos"])["r"])},
            "walk_forward": wf, "grid": grid_tablo, "plato_orani": plato,
            "kontrol_r": kontrol, "deflated_sharpe": deflated_sharpe(deg, grid_sh),
            "kriter": {"1_tum_donem": ist["beklenen_r"] > 0, "2_walk_forward": wf["oos_beklenen_r"] > 0,
                       "4_plato": plato >= 0.60, "5_kontrol": ist["beklenen_r"] > max(kontrol)},
        }
    isl, deg = sonuc[_anahtar("SWING_TAM", None, "gel")]
    cikti["swing_tam"] = ozet_istatistik(isl, deg, cfg["maliyet"]["swing_kayma"])
    spy = _gunluk("gel")["SPY"]["close"].loc[DONEM["swing"]["gel"][0]:DONEM["swing"]["gel"][1]]
    cikti["spy"] = {"yillik_getiri": float((spy.iloc[-1] / spy.iloc[0]) ** (365.25 / (spy.index[-1] - spy.index[0]).days) - 1),
                    "max_dusus": float((spy / spy.cummax() - 1).min())}
    GEL_JSON.write_text(json.dumps(cikti, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print("yazıldı:", GEL_JSON)


def muhur():
    if MUHUR_JSON.exists():
        sys.exit("Mühürlü veri zaten açıldı (tek kullanım). Sonuç: " + str(MUHUR_JSON))
    if not GEL_JSON.exists():
        sys.exit("Önce geliştirme aşaması çalışmalı.")
    durum = "" if MUHUR_VERI == "gel" else subprocess.run(["git", "status", "--porcelain", "docs/varyant_kaydi.md"], cwd=KOK,
                           capture_output=True, text=True).stdout.strip()
    if durum:
        sys.exit("docs/varyant_kaydi.md commit edilmemiş değişiklik içeriyor — eşikler kilitli olmalı.")
    cfg = ayarlar.yukle()
    isler = [{"strateji": st, "param": None, "donem": "muhur", "anahtar": _anahtar(st, None, "muhur")}
             for st in ("6A", "6B", "7A", "7B", "SWING_TAM")]
    sonuc = isleri_calistir(isler)
    cikti = {"tarih": datetime.now().isoformat(timespec="seconds"), "donem": DONEM["swing"]["muhur"],
             "config_hash": ayarlar.parmak_izi(), "strateji": {}}
    for st in ("6A", "6B", "7A", "7B"):
        isl, deg = sonuc[_anahtar(st, None, "muhur")]
        kayma = cfg["maliyet"]["swing_kayma" if BOLUM[st] == "swing" else "gun_ici_kayma"]
        ist = ozet_istatistik(isl, deg, kayma) if len(isl) else {"islem": 0, "beklenen_r": float("nan")}
        yeterli = ist["islem"] >= 10
        cikti["strateji"][st] = {"ist": ist, "yeterli_ornek": yeterli,
                                 "kriter_3": (ist["beklenen_r"] > 0) if yeterli else None}
    isl, deg = sonuc[_anahtar("SWING_TAM", None, "muhur")]
    cikti["swing_tam"] = ozet_istatistik(isl, deg, cfg["maliyet"]["swing_kayma"])
    spy = _gunluk("muhur")["SPY"]["close"].loc[DONEM["swing"]["muhur"][0]:DONEM["swing"]["muhur"][1]]
    cikti["spy"] = {"getiri": float(spy.iloc[-1] / spy.iloc[0] - 1), "max_dusus": float((spy / spy.cummax() - 1).min())}
    MUHUR_JSON.write_text(json.dumps(cikti, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print("yazıldı:", MUHUR_JSON)


def karar(gel, muh):
    """Önceden kaydedilen kural: kriterlerin HEPSİ geçmeli (yetersiz örneklemli kriter 3 hariç)."""
    tablo = {}
    for st, v in gel["strateji"].items():
        k = dict(v["kriter"])
        k3 = (muh or {}).get("strateji", {}).get(st, {}).get("kriter_3") if muh else None
        k["3_muhur"] = k3
        gecti = all(x for x in k.values() if x is not None)
        nedenler = []
        if not k["1_tum_donem"]:
            nedenler.append(f"tüm dönem beklenen R {v['tum_donem']['beklenen_r']:+.3f} ≤ 0")
        if not k["2_walk_forward"]:
            nedenler.append(f"örneklem dışı (walk-forward) R {v['walk_forward']['oos_beklenen_r']:+.3f} ≤ 0")
        if k3 is False:
            nedenler.append(f"mühürlü 2026 R {muh['strateji'][st]['ist']['beklenen_r']:+.3f} ≤ 0")
        if not k["4_plato"]:
            nedenler.append(f"ayar komşularının yalnız %{v['plato_orani']*100:.0f}'i kârlı (<%60)")
        if not k["5_kontrol"]:
            nedenler.append("rastgele kontrol sinyalinden iyi değil")
        zayif = []
        t = v["tum_donem"]
        if t["bootstrap95"][0] <= 0:
            zayif.append("bootstrap alt sınırı ≤ 0")
        if v["deflated_sharpe"].get("dsr", 1) < 0.95:
            zayif.append(f"deflated Sharpe olasılığı %{v['deflated_sharpe'].get('dsr', 0)*100:.0f}")
        if t["maliyet"].get("kat2", 1) <= 0:
            zayif.append("maliyet 2 katında zarar")
        if t["en_iyi_haric_r"] <= 0:
            zayif.append("en iyi işlem hariç zarar")
        tablo[st] = {"kriter": k, "gecti": gecti, "nedenler": nedenler, "zayif": zayif}
    return tablo


if __name__ == "__main__":
    komut = sys.argv[1] if len(sys.argv) > 1 else "gelistirme"
    if komut == "gelistirme":
        gelistirme()
    elif komut == "muhur":
        muhur()
    elif komut == "rapor":
        import dogrulama_rapor
        dogrulama_rapor.yaz()
    else:
        sys.exit(__doc__)
