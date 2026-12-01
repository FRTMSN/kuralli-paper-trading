"""Sistemin KENDİ defteri (sanal 10.000 $). Alpaca ile her gün mutabakat yapılır.

data/durum.json    : anlık durum (nakit, pozisyonlar, bekleyen emirler, yapılan adımlar, zirve)
data/ledger.csv    : her dolum (emir fiyatı / gerçekleşen fiyat / kayma)
data/islemler.csv  : kapanan işlemler (kâr/zarar $, R, nedenler)
data/equity.csv    : günlük hesap değeri, Alpaca değeri, SPY kapanışı, rejim
data/signals.csv   : her gün üretilen sinyaller ve atlananlar (nedeniyle)
data/olaylar.csv   : sistem sağlığı (hata, gecikme, mutabakat farkı, TANIMSIZ DURUM)
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

ISARET = {"long": 1, "short": -1}

KOLONLAR = {
    "ledger.csv": ["zaman", "sembol", "strateji", "islem", "adet", "emir_fiyati", "fiyat", "kayma_yuzde", "emir_id", "neden"],
    "islemler.csv": ["giris_zamani", "cikis_zamani", "sembol", "strateji", "yon", "adet", "giris", "cikis", "stop",
                     "kar_zarar", "r", "gun", "giris_nedeni", "cikis_nedeni"],
    "equity.csv": ["tarih", "sanal_deger", "alpaca_deger", "gunluk_kz", "spy_kapanis", "rejim", "zirve", "dusus"],
    "signals.csv": ["tarih", "zaman", "strateji", "sembol", "tur", "aciklama"],
    "olaylar.csv": ["tarih", "zaman", "tur", "mesaj"],
}


@dataclass
class Kapanis:
    kar_zarar: float
    r: float


class Defter:
    def __init__(self, klasor: Path, cfg: dict):
        self.k = Path(klasor)
        self.k.mkdir(parents=True, exist_ok=True)
        self.cfg = cfg
        yol = self.k / "durum.json"
        if yol.exists():
            self.d = json.loads(yol.read_text(encoding="utf-8"))
        else:
            bas = float(cfg["sermaye"]["sanal_baslangic"])
            self.d = {"nakit": bas, "zirve": bas, "gun_basi_deger": bas, "pozisyonlar": {}, "bekleyen": {},
                      "adimlar": {}, "yarin": {}, "baslangic": None, "son_deger": bas}
        for ad, kol in KOLONLAR.items():
            p = self.k / ad
            if not p.exists():
                with open(p, "w", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerow(kol)

    # ------------- kalıcılık
    def kaydet(self):
        (self.k / "durum.json").write_text(json.dumps(self.d, indent=2, ensure_ascii=False), encoding="utf-8")

    def _ekle(self, ad, satir: dict):
        with open(self.k / ad, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([satir.get(c, "") for c in KOLONLAR[ad]])

    # ------------- adım kilidi (çift çalışmayı engeller)
    def yapildi(self, tarih: str, adim: str) -> bool:
        return adim in self.d["adimlar"].get(tarih, [])

    def isaretle(self, tarih: str, adim: str):
        self.d["adimlar"].setdefault(tarih, []).append(adim)
        # sadece son 30 günü tut
        for t in sorted(self.d["adimlar"])[:-30]:
            del self.d["adimlar"][t]
        self.kaydet()

    # ------------- kayıtlar
    def olay(self, tarih, zaman, tur, mesaj):
        self._ekle("olaylar.csv", dict(tarih=tarih, zaman=zaman, tur=tur, mesaj=mesaj))

    def sinyal(self, tarih, zaman, strateji, sembol, tur, aciklama):
        self._ekle("signals.csv", dict(tarih=tarih, zaman=zaman, strateji=strateji, sembol=sembol, tur=tur,
                                       aciklama=aciklama))

    def gun_sonu(self, satir: dict):
        self._ekle("equity.csv", satir)

    # ------------- pozisyonlar
    @staticmethod
    def kayma(islem_yonu: str, emir_fiyati, fiyat) -> float | None:
        """Aleyhte kayma %: alışta pahalı, satışta ucuz gerçekleşme pozitif."""
        if not emir_fiyati:
            return None
        k = (fiyat - emir_fiyati) / emir_fiyati
        return round(100 * (k if islem_yonu == "al" else -k), 4)

    def pozisyon_ac(self, sembol, strateji, yon, adet, fiyat, emir_fiyati, stop, stop_emir_id, zaman, neden,
                    emir_id="", ek=None):
        s = ISARET[yon]
        self.d["nakit"] -= s * adet * fiyat
        self.d["pozisyonlar"][sembol] = dict(strateji=strateji, yon=yon, adet=adet, giris=fiyat, stop=stop,
                                             stop_emir_id=stop_emir_id, giris_zamani=zaman, gun=0,
                                             risk=adet * abs(fiyat - stop), neden=neden, **(ek or {}))
        islem = "al" if yon == "long" else "sat"
        self._ekle("ledger.csv", dict(zaman=zaman, sembol=sembol, strateji=strateji, islem=f"{islem} (giriş)",
                                      adet=adet, emir_fiyati=emir_fiyati, fiyat=fiyat,
                                      kayma_yuzde=self.kayma(islem, emir_fiyati, fiyat), emir_id=emir_id, neden=neden))
        self.kaydet()

    def pozisyon_kapat(self, sembol, fiyat, emir_fiyati, zaman, neden, emir_id="", adet=None) -> Kapanis:
        p = self.d["pozisyonlar"][sembol]
        s = ISARET[p["yon"]]
        adet = adet or p["adet"]
        self.d["nakit"] += s * adet * fiyat
        kz = s * (fiyat - p["giris"]) * adet
        risk = p["risk"] * adet / p["adet"]
        r = kz / risk if risk > 0 else 0.0
        islem = "sat" if p["yon"] == "long" else "al"
        self._ekle("ledger.csv", dict(zaman=zaman, sembol=sembol, strateji=p["strateji"], islem=f"{islem} (çıkış)",
                                      adet=adet, emir_fiyati=emir_fiyati, fiyat=fiyat,
                                      kayma_yuzde=self.kayma(islem, emir_fiyati, fiyat), emir_id=emir_id, neden=neden))
        self._ekle("islemler.csv", dict(giris_zamani=p["giris_zamani"], cikis_zamani=zaman, sembol=sembol,
                                        strateji=p["strateji"], yon=p["yon"], adet=adet, giris=round(p["giris"], 4),
                                        cikis=round(fiyat, 4), stop=round(p["stop"], 2), kar_zarar=round(kz, 2),
                                        r=round(r, 3), gun=p["gun"], giris_nedeni=p["neden"], cikis_nedeni=neden))
        if adet >= p["adet"]:
            del self.d["pozisyonlar"][sembol]
        else:
            p["adet"] -= adet
            p["risk"] -= risk
        self.kaydet()
        return Kapanis(kz, r)

    def deger(self, fiyatlar: dict[str, float]) -> float:
        """Sanal hesap değeri = nakit + pozisyonların piyasa değeri (short negatif)."""
        top = self.d["nakit"]
        for s, p in self.d["pozisyonlar"].items():
            top += ISARET[p["yon"]] * p["adet"] * fiyatlar.get(s, p["giris"])
        return top

    def bolum_degeri(self, bolum: str, fiyatlar: dict[str, float]) -> float:
        """Bölümün brüt pozisyon değeri (long+short mutlak)."""
        on = "6" if bolum == "swing" else "7"
        return sum(p["adet"] * fiyatlar.get(s, p["giris"]) for s, p in self.d["pozisyonlar"].items()
                   if p["strateji"].startswith(on))

    def brut_deger(self, fiyatlar):
        return sum(p["adet"] * fiyatlar.get(s, p["giris"]) for s, p in self.d["pozisyonlar"].items())
