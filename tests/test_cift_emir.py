"""Çift emir koruması, mutabakat düzeltmesi ve kapanışı doğrulayarak yeniden deneme testleri (sahte Alpaca)."""
from datetime import date, datetime

import pytest

from trader import ayarlar, isler
from trader.defter import Defter
from trader.zaman import NY


class SahteAlpaca:
    def __init__(self, poz, acik=()):
        self.poz = dict(poz)
        self.acik = list(acik)
        self.emirler = {}          # id -> dict(durum, dolan_adet, ort_fiyat, ...)
        self.gonderilen = []
        self.iptaller = []
        self.doldurma_sirasi = []  # her piyasa emri için doldurulacak adet (sırayla)
        self.kuru = False

    def pozisyonlar(self):
        return {s: q for s, q in self.poz.items() if q}

    def acik_emirler(self):
        return list(self.acik)

    def sembol_durumu(self, s):
        return self.poz.get(s, 0.0), sum(1 for o in self.acik if o["sembol"] == s)

    def iptal(self, oid):
        self.iptaller.append(oid)
        self.acik = [o for o in self.acik if o["id"] != oid]
        e = self.emirler.get(oid)
        if e and e["durum"] in ("new", "partially_filled"):
            e["durum"] = "canceled"

    def iptal_bekle(self, idler, sure=30):
        for i in idler:
            if i:
                self.iptal(i)

    def son_fiyatlar(self, semboller, max_yas_sn=None):
        return {s: 100.0 for s in semboller}

    def piyasa_emri(self, s, adet, yon, tif="day", stop=None, aciklama="", anahtar=None):
        oid = f"E{len(self.gonderilen) + 1}"
        self.gonderilen.append((s, adet, yon, anahtar))
        dolan = self.doldurma_sirasi.pop(0) if self.doldurma_sirasi else adet
        isaret = 1 if yon == "buy" else -1
        self.poz[s] = self.poz.get(s, 0.0) + isaret * dolan
        self.emirler[oid] = dict(durum="filled" if dolan == adet else ("new" if dolan == 0 else "partially_filled"),
                                 dolan_adet=dolan, ort_fiyat=100.0 if dolan else None,
                                 dolum_zamani="2026-12-07T09:31:00-05:00" if dolan else None, bacaklar=[])
        return oid, []

    def stop_emri(self, s, adet, yon, stop, tif="gtc", aciklama=""):
        oid = f"S{len(self.emirler) + 1}"
        self.emirler[oid] = dict(durum="new", dolan_adet=0, ort_fiyat=None, dolum_zamani=None, bacaklar=[])
        return oid, []

    def emir(self, oid):
        e = self.emirler.get(oid)
        if e and e["durum"] == "partially_filled":
            return dict(e)
        return dict(e) if e else dict(durum="new", dolan_adet=0, ort_fiyat=None, dolum_zamani=None, bacaklar=[])


class SahteSaat:
    def simdi(self):
        return datetime(2026, 12, 7, 9, 31, tzinfo=NY)


def kur(tmp_path, alp, monkeypatch):
    monkeypatch.setattr(isler.time, "sleep", lambda *_: None)
    i = object.__new__(isler.Isler)
    i.cfg = ayarlar.yukle()
    i.kuru = False
    i.klasor = tmp_path
    i.defter = Defter(tmp_path, i.cfg)
    i.loglar = []
    i.br = alp
    i.saat = SahteSaat()
    i.bugun = date(2026, 12, 7)
    i.t = i.bugun.isoformat()
    return i


def test_mutabakat_fazla_hisse_ve_fazla_stop_temizlenir(tmp_path, monkeypatch):
    alp = SahteAlpaca({"UPS": 38.0}, [dict(id="s1", sembol="UPS", yon="sell", adet=19, tip="stop", ust=None),
                                      dict(id="s2", sembol="UPS", yon="sell", adet=19, tip="stop", ust=None)])
    alp.emirler["s1"] = dict(durum="new", dolan_adet=0, ort_fiyat=None, dolum_zamani=None, bacaklar=[])
    i = kur(tmp_path, alp, monkeypatch)
    i.defter.pozisyon_ac("UPS", "6B", "long", 19, 117.75, 117.0, 112.69, "s1", "2026-12-03T09:31:00-05:00", "test", "g1")
    i.mutabakat_duzelt()
    assert alp.iptaller == ["s2"]                       # defterdeki stop (s1) korunur
    assert alp.gonderilen == [("UPS", 19, "sell", "2026-12-07-duzeltme-UPS")]
    assert alp.poz["UPS"] == 19
    assert i.d["pozisyonlar"]["UPS"]["adet"] == 19


def test_cift_emir_korumasi(tmp_path, monkeypatch):
    alp = SahteAlpaca({"GILD": 7.0})
    i = kur(tmp_path, alp, monkeypatch)
    assert "zaten" in i.alpacada_var("GILD")
    assert i.alpacada_var("MSFT") is None


def test_kapanis_dolmazsa_yeniden_denenir(tmp_path, monkeypatch):
    alp = SahteAlpaca({"SPY": -1.0})
    alp.doldurma_sirasi = [0, 1]          # 1. emir hiç dolmaz (ör. süresi doldu), 2. emir dolar
    i = kur(tmp_path, alp, monkeypatch)
    i.defter.pozisyon_ac("SPY", "7B", "short", 1, 738.44, 738.0, 742.13, None, "2026-12-03T15:30:00-05:00", "t", "g")
    assert i.kapat_dogrula(["SPY"], "test kapanış", "devreden")
    assert [g[2] for g in alp.gonderilen] == ["buy", "buy"]
    assert "SPY" not in i.d["pozisyonlar"]
    assert alp.poz["SPY"] == 0


def test_kismi_dolumda_kalan_kapatilir(tmp_path, monkeypatch):
    alp = SahteAlpaca({"SPY": -2.0})
    alp.doldurma_sirasi = [1, 1]          # MOC'taki gibi: 2 adetin 1'i dolar, kalan 1 yeniden denenir
    i = kur(tmp_path, alp, monkeypatch)
    i.defter.pozisyon_ac("SPY", "7B", "short", 2, 738.44, 738.0, 742.13, None, "2026-12-07T15:30:00-05:00", "t", "g")
    assert i.kapat_dogrula(["SPY"], "test kapanış", "gunsonu")
    assert [g[1] for g in alp.gonderilen] == [2, 1]
    assert "SPY" not in i.d["pozisyonlar"]


def test_stopsuz_pozisyon_varken_fazla_stoplar_yine_iptal_edilir(tmp_path, monkeypatch):
    """7 Aralık hatası: stopu None olan pozisyon (SPY) yüzünden fazla stoplar 'bilinen' sayılıyordu."""
    alp = SahteAlpaca({"UPS": 38.0, "SPY": -1.0},
                      [dict(id="s1", sembol="UPS", yon="sell", adet=19, tip="stop", ust=None),
                       dict(id="s2", sembol="UPS", yon="sell", adet=19, tip="stop", ust=None)])
    i = kur(tmp_path, alp, monkeypatch)
    i.defter.pozisyon_ac("UPS", "6B", "long", 19, 117.75, 117.0, 112.69, "s1", "2026-12-03T09:31:00-05:00", "t", "g1")
    i.defter.pozisyon_ac("SPY", "7B", "short", 1, 738.44, 738.0, 742.13, None, "2026-12-03T15:30:00-05:00", "t", "g2")
    i.mutabakat_duzelt()
    assert alp.iptaller == ["s2"]
    assert ("UPS", 19, "sell", "2026-12-07-duzeltme-UPS") in alp.gonderilen
