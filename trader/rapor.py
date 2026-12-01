"""Günlük rapor: Telegram kısa mesajı + GitHub Pages paneli (docs/index.html)."""
from __future__ import annotations

import html
import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .defter import ISARET

AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
STRAT = {"6A": "6A RSI(2)", "6B": "6B Donchian", "7A": "7A ORB", "7B": "7B SPY mom."}


def tr_tarih(g: date) -> str:
    return f"{g.day} {AYLAR[g.month - 1]} {g.year}"


def para(x, isaret=False) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (("+" if x >= 0 else "−") if isaret else ("−" if x < 0 else "")) + s + " $"


def yuzde(x, d=2) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    if round(abs(x) * 100, d) == 0:
        return "%" + f"{0:.{d}f}".replace(".", ",")
    return ("+" if x >= 0 else "−") + "%" + f"{abs(x) * 100:.{d}f}".replace(".", ",")


def _oku(k: Path, ad: str) -> pd.DataFrame:
    p = k / ad
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def strateji_tablosu(isl: pd.DataFrame) -> list[dict]:
    satir = []
    for k in ["6A", "6B", "7A", "7B"]:
        g = isl[isl.strateji == k] if len(isl) else isl
        n = len(g)
        if n == 0:
            satir.append(dict(s=STRAT[k], n=0, win=None, kaz=None, kay=None, top=0.0, ev=None))
            continue
        w = g.kar_zarar > 0
        kaz = g.r[w].mean() if w.any() else 0.0
        kay = g.r[~w].mean() if (~w).any() else 0.0
        satir.append(dict(s=STRAT[k], n=n, win=float(w.mean()), kaz=float(kaz), kay=float(kay),
                          top=float(g.kar_zarar.sum()), ev=float(w.mean() * kaz + (1 - w.mean()) * kay)))
    return satir


def uret(klasor: Path, cfg: dict, d: dict, kapanis: dict, gun: date, parmak: str, panel_yolu: Path) -> dict:
    eq = _oku(klasor, "equity.csv")
    isl = _oku(klasor, "islemler.csv")
    led = _oku(klasor, "ledger.csv")
    sig = _oku(klasor, "signals.csv")
    ola = _oku(klasor, "olaylar.csv")
    t = gun.isoformat()
    bas = float(cfg["sermaye"]["sanal_baslangic"])

    son = eq.iloc[-1] if len(eq) else None
    deger = float(son.sanal_deger) if son is not None else bas
    gkz = float(son.gunluk_kz) if son is not None else 0.0
    onceki = deger - gkz
    spy0 = d.get("spy_baslangic")
    spy_get = (kapanis.get("SPY") / spy0 - 1) if spy0 and kapanis.get("SPY") else None
    dusus = float(son.dusus) if son is not None else 0.0
    rejim = d.get("yarin", {}).get("rejim", "TANIMSIZ")

    bugun_kapanan = isl[isl.cikis_zamani.astype(str).str[:10] == t] if len(isl) else isl
    bugun_acilan = led[(led.zaman.astype(str).str[:10] == t) & led.islem.str.contains("giriş")] if len(led) else led
    islem_satir = []
    for r in bugun_kapanan.itertuples():
        islem_satir.append(dict(saat=str(r.cikis_zamani)[11:16], sembol=r.sembol, strateji=r.strateji, yon=r.yon,
                                adet=r.adet, giris=r.giris, cikis=r.cikis, stop=r.stop, kz=r.kar_zarar, r=r.r,
                                neden=f"Açılış: {r.giris_nedeni} · Kapanış: {r.cikis_nedeni}"))
    kapanan_anahtar = {(r.sembol, str(r.giris_zamani)) for r in bugun_kapanan.itertuples()}
    for s, p in d["pozisyonlar"].items():
        if str(p["giris_zamani"])[:10] == t and (s, str(p["giris_zamani"])) not in kapanan_anahtar:
            islem_satir.append(dict(saat=str(p["giris_zamani"])[11:16], sembol=s, strateji=p["strateji"], yon=p["yon"],
                                    adet=p["adet"], giris=p["giris"], cikis=None, stop=p["stop"], kz=None, r=None,
                                    neden=f"Açılış: {p['neden']} · (açık)"))
    islem_satir.sort(key=lambda x: x["saat"])

    acik = []
    for s, p in d["pozisyonlar"].items():
        f = kapanis.get(s, p["giris"])
        acik.append(dict(sembol=s, strateji=p["strateji"], yon=p["yon"], adet=p["adet"], giris=p["giris"], fiyat=f,
                         stop=p["stop"], kz=ISARET[p["yon"]] * (f - p["giris"]) * p["adet"], gun=p["gun"]))

    yarin = d.get("yarin", {})
    yarin_satir = [dict(tur="Çıkış (açılışta sat)", sembol=s, neden=n) for s, n in yarin.get("cikislar", {}).items()]
    yarin_satir += [dict(tur=f"Giriş adayı {a['strateji']}", sembol=a["sembol"], neden=a["neden"])
                    for a in yarin.get("adaylar", [])]

    bugun_sig = sig[(sig.tarih == t) & (sig.tur.isin(["atlandı", "tetiklenmedi", "işlem yok"]))] if len(sig) else sig
    atlanan = [dict(saat=r.zaman[:5], strateji=r.strateji, sembol=r.sembol, tur=r.tur, neden=r.aciklama)
               for r in bugun_sig.itertuples()]
    emir_sig = sig[(sig.tarih == t) & (sig.tur.isin(["giriş emri", "çıkış emri"]))] if len(sig) else sig
    emirler = [dict(saat=r.zaman[:5], strateji=r.strateji, sembol=r.sembol, tur=r.tur, neden=r.aciklama)
               for r in emir_sig.itertuples()]
    bugun_olay = ola[ola.tarih == t] if len(ola) else ola
    olaylar = [dict(saat=str(r.zaman)[:5], tur=r.tur, mesaj=r.mesaj) for r in bugun_olay.itertuples()]

    kayma = {}
    if len(led) and led.kayma_yuzde.notna().any():
        led2 = led.dropna(subset=["kayma_yuzde"])
        for bolum, on, var in (("Swing", "6", cfg["maliyet"]["swing_kayma"]), ("Gün içi", "7", cfg["maliyet"]["gun_ici_kayma"])):
            g = led2[led2.strateji.astype(str).str.startswith(on)]
            gb = g[g.zaman.astype(str).str[:10] == t]
            kayma[bolum] = dict(bugun=float(gb.kayma_yuzde.mean()) if len(gb) else None,
                                toplam=float(g.kayma_yuzde.mean()) if len(g) else None, n=len(g), varsayim=var * 100)

    # haftalık
    hafta = []
    if len(eq):
        e2 = eq.copy()
        e2["tarih"] = pd.to_datetime(e2.tarih)
        for k, g in e2.groupby(e2.tarih.dt.to_period("W-FRI")):
            ilk = g.sanal_deger.iloc[0] - g.gunluk_kz.iloc[0]
            hafta.append(dict(hafta=f"{g.tarih.iloc[0]:%d.%m}–{g.tarih.iloc[-1]:%d.%m}",
                              kz=float(g.sanal_deger.iloc[-1] - ilk), getiri=float(g.sanal_deger.iloc[-1] / ilk - 1)))
    metrik = {}
    if len(eq) >= 2:
        s = eq.sanal_deger.astype(float)
        r = s.pct_change().dropna()
        metrik = dict(gun=len(eq), getiri=float(s.iloc[-1] / bas - 1), maks_dusus=float(eq.dusus.min()),
                      sharpe=float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else None,
                      kazanan_gun=float((eq.gunluk_kz > 0).mean()))

    veri = dict(
        tarih=tr_tarih(gun), deger=deger, gkz=gkz, gkz_y=gkz / onceki if onceki else 0, top=deger - bas,
        top_y=deger / bas - 1, spy=spy_get, dusus=dusus, rejim=rejim, mod=cfg["mode"], parmak=parmak,
        spy_sma=None, islemler=islem_satir, acik=acik, yarin=yarin_satir, strateji=strateji_tablosu(isl),
        atlanan=atlanan, emirler=emirler, olaylar=olaylar, kuru="kuru" in str(panel_yolu), kayma=kayma, hafta=hafta, metrik=metrik,
        durdu=(Path(klasor).parent / "durdur.txt").exists(),
        egri=dict(t=eq.tarih.tolist() if len(eq) else [],
                  s=eq.sanal_deger.astype(float).round(2).tolist() if len(eq) else [],
                  spy=((eq.spy_kapanis.astype(float) / float(spy0) * bas).round(2).tolist()
                       if len(eq) and spy0 else []),
                  kz=eq.gunluk_kz.astype(float).round(2).tolist() if len(eq) else []),
    )
    spy_satir = None
    if yarin.get("rejim"):
        spy_satir = rejim
    panel_yolu.parent.mkdir(parents=True, exist_ok=True)
    sablon = (Path(__file__).parent / "panel_sablon.html").read_text(encoding="utf-8")
    panel_yolu.write_text(sablon.replace("/*VERI*/null", json.dumps(veri, ensure_ascii=False, default=float)),
                          encoding="utf-8")

    # ---- Telegram
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    url = f"https://{repo.split('/')[0]}.github.io/{repo.split('/')[1]}/" if "/" in repo else "(panel adresi kurulumdan sonra)"
    sorun = [o for o in olaylar if o["tur"] in ("HATA", "MUTABAKAT", "TANIMSIZ DURUM", "FREN", "UYARI", "GECİKME")]
    h = html.escape
    satirlar = [
        f"📊 <b>Günlük rapor — {tr_tarih(gun)}</b>" + (" (KURU ÇALIŞTIRMA)" if panel_yolu.name == "index.html" and "kuru" in str(panel_yolu) else ""),
        f"Hesap: <b>{para(deger)}</b> (gün {para(gkz, True)} / {yuzde(veri['gkz_y'])})",
        f"Başlangıçtan: {para(deger - bas, True)} ({yuzde(deger / bas - 1)}) · SPY: {yuzde(spy_get)}",
        f"Zirveden düşüş: {yuzde(dusus)} · Rejim: <b>{h(rejim)}</b>",
        f"Bugün kapanan: {len(bugun_kapanan)} işlem ({para(float(bugun_kapanan.kar_zarar.sum()) if len(bugun_kapanan) else 0.0, True)})",
        f"Açık pozisyon: {len(acik)} · Yarın: {len(yarin.get('cikislar', {}))} çıkış, {len(yarin.get('adaylar', []))} giriş adayı",
    ]
    for x in islem_satir[:8]:
        kz = "" if x["kz"] is None else f" {para(x['kz'], True)} ({x['r']:+.2f}R)"
        satirlar.append(f"• {x['saat']} {h(x['sembol'])} {x['strateji']} {x['yon']}{kz}")
    if veri["durdu"]:
        satirlar.append("🚨 DÜŞÜŞ FRENİ AKTİF — yeni işlem açılmıyor")
    satirlar.append("Sağlık: ✅ sorun yok" if not sorun else f"Sağlık: ⚠️ {len(sorun)} uyarı — panele bak")
    if gun.weekday() == 4 and hafta:
        w = hafta[-1]
        satirlar.append(f"📅 Hafta ({w['hafta']}): {para(w['kz'], True)} ({yuzde(w['getiri'])})")
    satirlar.append(f"Panel: {url}")
    return {"telegram": "\n".join(satirlar), "veri": veri}
