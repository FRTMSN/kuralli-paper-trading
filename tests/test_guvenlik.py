"""trade-bot-starter güvenlik/doğrulama maddeleri için testler."""
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK / "backtest"))

from araclar import acil_durdur  # noqa: E402
from trader.broker import Broker  # noqa: E402
from trader.zaman import NY  # noqa: E402


class SahteBroker:
    def __init__(self):
        self.poz = {"AAA": 10.0, "BBB": -3.0}
        self.emirler = [{"id": "s1"}, {"id": "s2"}]
        self.iptaller = []
        self.kapatildi = False
        self.t = SimpleNamespace(close_all_positions=self._kapat)

    def _kapat(self, cancel_orders=True):
        self.kapatildi = True
        self.poz = {}

    def acik_emirler(self):
        return list(self.emirler)

    def pozisyonlar(self):
        return dict(self.poz)

    def iptal_bekle(self, idler, sure=30):
        self.iptaller += list(idler)


def test_acil_durdur_deneme_modu_hicbir_sey_yapmaz(tmp_path, monkeypatch):
    monkeypatch.setattr(acil_durdur, "DURDUR", tmp_path / "durdur.txt")
    br = SahteBroker()
    s = acil_durdur.durdur(br, evet=False, yaz=lambda m: None)
    assert not s["yapildi"] and not br.iptaller and not br.kapatildi
    assert not (tmp_path / "durdur.txt").exists()


def test_acil_durdur_emirleri_iptal_eder_pozisyonlari_kapatir(tmp_path, monkeypatch):
    monkeypatch.setattr(acil_durdur, "DURDUR", tmp_path / "durdur.txt")
    monkeypatch.setattr(acil_durdur.time, "sleep", lambda s: None)
    br = SahteBroker()
    s = acil_durdur.durdur(br, evet=True, yaz=lambda m: None)
    assert br.iptaller == ["s1", "s2"] and br.kapatildi and s["kalan"] == {}
    assert (tmp_path / "durdur.txt").exists()


def test_bayat_fiyat_reddedilir():
    br = object.__new__(Broker)
    br.cfg = {"veri": {"canli_feed": "iex"}}
    simdi = datetime(2026, 12, 8, 9, 30, 5, tzinfo=NY)
    br.sunucu_saati = lambda: simdi
    br.v = SimpleNamespace(get_stock_latest_trade=lambda istek: {
        "TAZE": SimpleNamespace(price=10.0, timestamp=simdi - timedelta(seconds=20)),
        "BAYAT": SimpleNamespace(price=20.0, timestamp=simdi - timedelta(hours=14)),
    })
    assert br.son_fiyatlar(["TAZE", "BAYAT"], max_yas_sn=900) == {"TAZE": 10.0}
    assert br.son_fiyatlar(["TAZE", "BAYAT"]) == {"TAZE": 10.0, "BAYAT": 20.0}


@pytest.mark.parametrize("ad", [".env", ".env.local", ".env.production", "secrets/x.txt", "anahtar.pem", "a.key"])
def test_gizli_dosyalar_gitignore_kapsaminda(ad):
    r = subprocess.run(["git", "check-ignore", "-q", ad], cwd=KOK)
    assert r.returncode == 0, f"{ad} .gitignore kapsamında değil"


def test_env_ornek_dosyasi_dislanmaz():
    assert subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=KOK).returncode == 1


def test_env_hic_takip_edilmiyor():
    izli = subprocess.run(["git", "ls-files"], cwd=KOK, capture_output=True, text=True).stdout.split()
    assert not [f for f in izli if Path(f).name.startswith(".env") and f != ".env.example"]


def test_karar_kurali_tum_kriterler_gecmeli():
    import dogrulama as d
    temel = {"tum_donem": {"beklenen_r": 0.1, "bootstrap95": [0.01, 0.2], "maliyet": {"kat2": 0.05},
                           "en_iyi_haric_r": 0.09},
             "walk_forward": {"oos_beklenen_r": 0.05}, "plato_orani": 0.8, "deflated_sharpe": {"dsr": 0.97}}
    gel = {"strateji": {
        "6A": {**temel, "kriter": {"1_tum_donem": True, "2_walk_forward": True, "4_plato": True, "5_kontrol": True}},
        "7A": {**temel, "kriter": {"1_tum_donem": True, "2_walk_forward": False, "4_plato": True, "5_kontrol": True}},
    }}
    muh = {"strateji": {"6A": {"kriter_3": None, "ist": {"beklenen_r": 0.2}},
                        "7A": {"kriter_3": True, "ist": {"beklenen_r": 0.2}}}}
    k = d.karar(gel, muh)
    assert k["6A"]["gecti"] is True          # yetersiz örneklem (None) karara katılmaz
    assert k["7A"]["gecti"] is False and "walk-forward" in k["7A"]["nedenler"][0]
    muh["strateji"]["6A"]["kriter_3"] = False
    assert d.karar(gel, muh)["6A"]["gecti"] is False


def test_bootstrap_ve_maliyet():
    import numpy as np
    import pandas as pd
    import dogrulama as d
    lo, hi = d.bootstrap(np.r_[np.full(50, 1.0), np.full(50, -0.5)])
    assert lo < 0.25 < hi
    isl = pd.DataFrame({"adet": [10, 10], "giris": [100.0, 100.0], "cikis": [101.0, 99.0], "stop": [99.0, 99.0],
                        "kar_zarar": [10.0, -10.0], "r": [1.0, -1.0]})
    m = d.maliyet_analizi(isl, 0.001)
    assert m["kat2"] < 0 < m["sifir_maliyet"]
