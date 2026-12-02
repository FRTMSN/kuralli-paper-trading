"""Canlı (paper) işler. Her iş bulutta (GitHub Actions) planlanan saatten önce başlar,
Alpaca saatine göre tam zamana kadar bekler. Her adım günde bir kez yapılır (adım kilidi).

  sabah          (08:50 ET başlar): 09:10 swing çıkışları (OPG) → 09:30:05 swing girişleri → 09:36 ORB
  ogleden_sonra  (15:00 ET başlar): 15:30 SPY momentum → 15:49 MOC → 15:50 gün içi kapatma → 16:20 akşam
  erken_kapanis  (12:20 ET başlar): sadece erken kapanış günlerinde gün içi kapatma + akşam
"""
from __future__ import annotations

import time
from dataclasses import asdict
from datetime import date, datetime, timedelta

import pandas as pd

from . import evren, gostergeler, swing, telegram
from . import gun_ici as gi
from .ayarlar import KOK, parmak_izi
from .broker import Broker
from .defter import ISARET, Defter
from .risk import TanimsizDurum, bolum_limitine_sigar, dusus_freni_tetiklendi, gunluk_zarar_limiti_asildi
from .zaman import Saat

DURDUR = KOK / "durdur.txt"


class Isler:
    def __init__(self, cfg: dict, kuru: bool = False, tarih: date | None = None):
        self.cfg, self.kuru = cfg, kuru
        self.klasor = KOK / ("kuru" if kuru else "data")
        self.defter = Defter(self.klasor, cfg)
        self.loglar: list[str] = []
        self.br = Broker(cfg, kuru, gunluk=self.log)
        self.saat = Saat(self.br)
        self.bugun = tarih or self.saat.simdi().date()
        self.t = self.bugun.isoformat()
        self.gun = self.br.gun(self.bugun)

    # ------------------------------------------------------------ yardımcılar
    def log(self, m):
        satir = f"{datetime.now().strftime('%H:%M:%S')} {m}"
        self.loglar.append(satir)
        print(satir, flush=True)

    def z(self):
        return self.saat.simdi().strftime("%H:%M:%S")

    def olay(self, tur, mesaj):
        self.log(f"[{tur}] {mesaj}")
        self.defter.olay(self.t, self.z(), tur, mesaj)

    def sinyal(self, strateji, sembol, tur, aciklama):
        self.defter.sinyal(self.t, self.z(), strateji, sembol, tur, aciklama)

    @property
    def d(self):
        return self.defter.d

    def bekle(self, hedef: datetime, ad: str):
        gec = self.saat.bekle(hedef, self.kuru)
        if gec > 120 and not self.kuru:
            self.olay("GECİKME", f"{ad} planlanan {hedef:%H:%M:%S} yerine {gec/60:.0f} dk geç çalıştı")

    def poz_fiyatlari(self) -> dict[str, float]:
        try:
            return self.br.son_fiyatlar(list(self.d["pozisyonlar"]))
        except Exception as e:  # noqa: BLE001
            self.olay("HATA", f"fiyat alınamadı: {e}")
            return {}

    def yeni_islem_izni(self) -> tuple[bool, str]:
        rk = self.cfg["risk"]
        if DURDUR.exists():
            return False, "düşüş freni aktif (durdur.txt) — yeniden başlatma onayı bekleniyor"
        deger = self.defter.deger(self.poz_fiyatlari())
        if gunluk_zarar_limiti_asildi(self.d["gun_basi_deger"], deger, rk["gunluk_zarar_limiti"]):
            return False, f"günlük zarar limiti (−%{rk['gunluk_zarar_limiti']*100:.0f}) doldu"
        if dusus_freni_tetiklendi(self.d["zirve"], deger, rk["max_dusus_freni"]):
            self.fren_tetikle(deger)
            return False, "düşüş freni tetiklendi"
        return True, ""

    def fren_tetikle(self, deger):
        if DURDUR.exists():
            return
        msg = (f"🚨 ACİL: Zirveden düşüş −%{self.cfg['risk']['max_dusus_freni']*100:.0f} sınırına ulaştı.\n"
               f"Zirve {self.d['zirve']:,.0f} $ → şimdi {deger:,.0f} $.\n"
               "Tüm YENİ işlemler durduruldu; açık swing pozisyonları kendi stoplarıyla yönetiliyor.\n"
               "Yeniden başlatmak için repodaki durdur.txt dosyasını sil (KURULUM.md → Sorun giderme).")
        if not self.kuru:
            DURDUR.write_text(f"{self.t} {deger:.2f}\n", encoding="utf-8")
        self.olay("FREN", msg.replace("\n", " "))
        telegram.gonder(msg, self.kuru)

    # ------------------------------------------------------------ mutabakat / dolumlar
    def senkronize(self):
        """Bekleyen emirlerin ve sunucudaki stopların dolumlarını deftere işler (tekrar çalıştırılabilir)."""
        bek = self.d["bekleyen"]
        for oid, m in list(bek.items()):
            e = self.br.emir(oid)
            if e is None:
                continue
            dolu = e["durum"] == "filled" or (e["durum"] in ("canceled", "expired") and e["dolan_adet"] > 0)
            if dolu:
                fiyat, adet, zmn = e["ort_fiyat"], int(e["dolan_adet"]), e["dolum_zamani"]
                if m["tip"] == "giris":
                    self._giris_doldu(oid, m, e, fiyat, adet, zmn)
                elif m["sembol"] in self.d["pozisyonlar"]:
                    self.defter.pozisyon_kapat(m["sembol"], fiyat, m.get("referans"), zmn, m["neden"], oid, adet)
                del bek[oid]
            elif e["durum"] in ("canceled", "expired", "rejected"):
                if m["tip"] == "giris":
                    self.sinyal(m["strateji"], m["sembol"], "tetiklenmedi",
                                f"giriş emri {e['durum']} (dolmadı)")
                else:
                    self.olay("HATA", f"{m['sembol']} çıkış emri {e['durum']} — pozisyon açık kaldı")
                    p = self.d["pozisyonlar"].get(m["sembol"])
                    if p:
                        p.pop("cikis_bekliyor", None)
                        self._stop_yeniden_koy(m["sembol"], p)
                del bek[oid]
        for s, p in list(self.d["pozisyonlar"].items()):
            sid = p.get("stop_emir_id")
            if not sid or str(sid).startswith("KURU"):
                continue
            e = self.br.emir(sid)
            if e and e["durum"] == "filled":
                self.defter.pozisyon_kapat(s, e["ort_fiyat"], p["stop"], e["dolum_zamani"],
                                           f"Stop {p['stop']:.2f} çalıştı", sid)
        self.defter.kaydet()

    def _giris_doldu(self, oid, m, e, fiyat, adet, zmn):
        yon = m["yon"]
        stop = m["stop"]
        if m.get("stop_kat"):          # swing: stop = gerçekleşen giriş − k × ATR
            stop = fiyat - m["stop_kat"] * m["atr"]
        elif m.get("stop_oran"):       # 7B: giriş fiyatından %0,5
            stop = fiyat * (1 - m["stop_oran"]) if yon == "long" else fiyat * (1 + m["stop_oran"])
        sid = e["bacaklar"][0] if e["bacaklar"] else None
        if sid and abs(round(stop, 2) - round(m["stop"], 2)) >= 0.01:
            try:
                sid = self.br.stop_guncelle(sid, stop)
            except Exception as ex:  # noqa: BLE001
                self.olay("UYARI", f"{m['sembol']} stop güncellenemedi ({ex}); eski stop {m['stop']:.2f} geçerli")
                stop = m["stop"]
        self.defter.pozisyon_ac(m["sembol"], m["strateji"], yon, adet, fiyat, m.get("referans"), stop, sid, zmn,
                                m["neden"], oid)
        if not sid:
            self.olay("UYARI", f"{m['sembol']} stopsuz açıldı — stop emri ayrıca giriliyor")
            self._stop_yeniden_koy(m["sembol"], self.d["pozisyonlar"][m["sembol"]])

    def _stop_yeniden_koy(self, s, p):
        tif = "gtc" if p["strateji"].startswith("6") else "day"
        yon = "sell" if p["yon"] == "long" else "buy"
        oid, _ = self.br.stop_emri(s, p["adet"], yon, p["stop"], tif)
        p["stop_emir_id"] = oid
        self.defter.kaydet()

    # ------------------------------------------------------------ SABAH
    def sabah(self):
        if not self.gun:
            return self.log("Bugün piyasa kapalı — iş bitti.")
        acilis, kapanis = self.gun
        if self.saat.simdi() < acilis - timedelta(hours=4) and not self.kuru:
            return self.log("Yaz/kış saati için yedek cron; asıl iş daha sonra çalışacak.")
        self.senkronize()
        sw, gic = self.cfg["bolumler"]["swing"], self.cfg["bolumler"]["gun_ici"]

        if sw and not self.defter.yapildi(self.t, "swing_cikis"):
            self.bekle(acilis - timedelta(minutes=20), "swing çıkış")
            self.swing_cikislari(acilis)
            self.defter.isaretle(self.t, "swing_cikis")

        if sw and not self.defter.yapildi(self.t, "swing_giris"):
            self.bekle(acilis + timedelta(seconds=5), "swing giriş")
            if not self.kuru:
                time.sleep(5)
            self.senkronize()
            self.swing_girisleri()
            self.defter.isaretle(self.t, "swing_giris")

        if gic and not self.defter.yapildi(self.t, "orb"):
            self.bekle(acilis + timedelta(minutes=6), "ORB")
            if self.saat.simdi() > acilis + timedelta(minutes=16) and not self.kuru:
                self.sinyal(gi.ORB, "-", "atlandı", "iş 10 dk'dan fazla gecikti — ORB bugün yapılmadı")
            else:
                self.orb(acilis)
            self.defter.isaretle(self.t, "orb")
            self.senkronize()
            self.cikis_kontrol()
            self.sabah_ozeti()

    def sabah_ozeti(self):
        """Sabah adımları bitince Telegram'a kısa özet."""
        import html
        yol = self.klasor / "signals.csv"
        sig = pd.read_csv(yol) if yol.exists() else pd.DataFrame(columns=["tarih", "tur"])
        sig = sig[sig.tarih == self.t]
        emir = sig[sig.tur.isin(["giriş emri", "çıkış emri"])]
        atl = sig[sig.tur == "atlandı"]
        ola = pd.read_csv(self.klasor / "olaylar.csv")
        ola = ola[(ola.tarih == self.t) & ola.tur.isin(["HATA", "GECİKME", "TANIMSIZ DURUM", "UYARI", "MUTABAKAT"])]
        s = [f"🌅 <b>Sabah özeti — {self.t}</b>"]
        if len(emir):
            s += [f"• {r.strateji} {html.escape(str(r.sembol))}: {html.escape(r.tur)} — "
                  f"{html.escape(str(r.aciklama))[:110]}" for r in emir.itertuples()]
        else:
            s.append("Bugün sabah emri yok.")
        if len(atl):
            s.append(f"Atlanan sinyal: {len(atl)} (ayrıntı akşam raporunda)")
        s.append("Sağlık: ✅" if not len(ola) else
                 "Sağlık: ⚠️ " + "; ".join(html.escape(str(m))[:90] for m in ola.mesaj.head(3)))
        telegram.gonder("\n".join(s), self.kuru)

    def swing_cikislari(self, acilis):
        cikislar = self.d.get("yarin", {}).get("cikislar", {})
        gec = self.saat.simdi() > acilis - timedelta(minutes=2)
        if gec and not self.kuru:
            self.olay("GECİKME", "OPG süresi (09:28) geçti; çıkışlar açılıştan sonra piyasa emriyle")
            self.saat.bekle(acilis + timedelta(seconds=5))
        for s, neden in cikislar.items():
            p = self.d["pozisyonlar"].get(s)
            if not p or p.get("cikis_bekliyor"):
                continue
            if p.get("stop_emir_id"):
                self.br.iptal(p["stop_emir_id"])
                p["stop_emir_id"] = None
            yon = "sell" if p["yon"] == "long" else "buy"
            oid, _ = self.br.piyasa_emri(s, p["adet"], yon, "day" if gec else "opg",
                                         aciklama=f"{s} swing çıkış ({neden})")
            self.d["bekleyen"][oid] = dict(tip="cikis", sembol=s, strateji=p["strateji"], referans=None,
                                           neden=neden + " → açılışta satıldı")
            p["cikis_bekliyor"] = oid
            self.sinyal(p["strateji"], s, "çıkış emri", neden)
        self.defter.kaydet()

    def cikis_kontrol(self):
        """Açılıştan sonra hâlâ dolmamış çıkış varsa: stop yeniden konur, TANIMSIZ bildirilir."""
        if self.kuru:
            return
        for oid, m in self.d["bekleyen"].items():
            if m["tip"] == "cikis" and m["strateji"].startswith("6"):
                e = self.br.emir(oid)
                if e and e["durum"] not in ("filled", "partially_filled", "new", "accepted", "pending_new"):
                    self.olay("TANIMSIZ DURUM", f"{m['sembol']} açılış çıkışı dolmadı ({e['durum']})")

    def swing_girisleri(self):
        adaylar = [swing.Aday(**a) for a in self.d.get("yarin", {}).get("adaylar", [])]
        if not adaylar:
            return self.log("Swing: bugün giriş adayı yok.")
        izin, neden = self.yeni_islem_izni()
        if not izin:
            for a in adaylar:
                self.sinyal(a.strateji, a.sembol, "atlandı", neden)
            return
        fiyat = self.br.son_fiyatlar([a.sembol for a in adaylar])
        pf = self.poz_fiyatlari()
        acik = {}
        for p in self.d["pozisyonlar"].values():
            if p["strateji"].startswith("6"):
                acik[p["strateji"]] = acik.get(p["strateji"], 0) + 1
        emirler, atlanan = swing.giris_emirlerini_planla(
            adaylar, fiyat, self.d["gun_basi_deger"], self.defter.bolum_degeri("swing", pf),
            self.defter.brut_deger(pf), acik, self.cfg)
        for s, n in atlanan:
            strat = next(a.strateji for a in adaylar if a.sembol == s)
            self.sinyal(strat, s, "atlandı", n)
        for e in emirler:
            oid, _ = self.br.piyasa_emri(e.sembol, e.adet, "buy", "gtc", stop=e.stop,
                                         aciklama=f"{e.sembol} {e.strateji} giriş {e.adet} adet, stop {e.stop:.2f}")
            self.d["bekleyen"][oid] = dict(tip="giris", sembol=e.sembol, strateji=e.strateji, yon="long", adet=e.adet,
                                           referans=e.referans_fiyat, stop=e.stop, stop_kat=e.stop_kat, atr=e.atr,
                                           neden=e.neden)
            self.sinyal(e.strateji, e.sembol, "giriş emri",
                        f"{e.adet} adet @~{e.referans_fiyat:.2f}, stop {e.stop:.2f}; {e.neden}")
        self.defter.kaydet()
        if not self.kuru and emirler:
            time.sleep(10)
            self.senkronize()

    def ilk5_kaydet(self, ilk: pd.DataFrame):
        yol = self.klasor / "ilk5_hacim.csv"
        eski = pd.read_csv(yol) if yol.exists() else pd.DataFrame(columns=["tarih", "sembol", "hacim"])
        yeni = pd.DataFrame({"tarih": self.t, "sembol": ilk.index, "hacim": ilk["volume"].values})
        pd.concat([eski[eski.tarih != self.t], yeni]).to_csv(yol, index=False)

    def ilk5_doldur(self, gun_sayisi=20):
        """RVOL geçmişi yoksa son N işlem gününün ilk 5 dk hacimlerini doldurur (kurulumda bir kez)."""
        yol = self.klasor / "ilk5_hacim.csv"
        mevcut = set(pd.read_csv(yol).tarih) if yol.exists() else set()
        semboller = evren.oku()
        for g in self.br.onceki_islem_gunleri(self.bugun, gun_sayisi):
            if g.isoformat() in mevcut:
                continue
            ac = self.br.gun(g)[0]
            df = self.br.dakika_bars(semboller, ac, ac + timedelta(minutes=4), dakika=5)
            if len(df):
                ilk = df.reset_index(level=1, drop=True)
                eski = pd.read_csv(yol) if yol.exists() else pd.DataFrame(columns=["tarih", "sembol", "hacim"])
                pd.concat([eski, pd.DataFrame({"tarih": g.isoformat(), "sembol": ilk.index,
                                               "hacim": ilk["volume"].values})]).to_csv(yol, index=False)
            self.log(f"ilk 5 dk hacmi kaydedildi: {g}")

    def orb(self, acilis):
        o = self.cfg["gun_ici"]["orb"]
        semboller = evren.oku()
        try:
            self.ilk5_doldur(o["rvol_gun"] + 1)   # eksik gün varsa tamamla (iş atlandıysa)
        except Exception as e:  # noqa: BLE001
            self.olay("UYARI", f"RVOL geçmişi tamamlanamadı: {e}")
        df = self.br.dakika_bars(semboller, acilis, acilis + timedelta(minutes=4), dakika=5)
        if not len(df):
            return self.olay("TANIMSIZ DURUM", "ORB: açılış mumu verisi gelmedi — işlem yok")
        ilk = df.reset_index(level=1, drop=True)
        yol = self.klasor / "ilk5_hacim.csv"
        gecmis = pd.read_csv(yol) if yol.exists() else pd.DataFrame(columns=["tarih", "sembol", "hacim"])
        gecmis = gecmis[gecmis.tarih < self.t]
        son_gunler = sorted(gecmis.tarih.unique())[-o["rvol_gun"]:]
        if len(son_gunler) < o["rvol_gun"]:
            self.olay("TANIMSIZ DURUM", f"ORB: RVOL için {o['rvol_gun']} günlük geçmiş yok ({len(son_gunler)})")
            self.ilk5_kaydet(ilk)
            return
        ort = gecmis[gecmis.tarih.isin(son_gunler)].groupby("sembol").hacim.mean()
        gunluk = self.br.gunluk_bars(semboller, acilis - timedelta(minutes=1), gun_sayisi=45, adj="split")
        veriler = {}
        for s, b in ilk.iterrows():
            g = gunluk.get(s)
            if g is None or s not in ort:
                continue
            g = g[g.index < pd.Timestamp(self.bugun)]
            atr = gostergeler.atr_wilder(g["high"], g["low"], g["close"], o["atr_periyot"]).iloc[-1]
            veriler[s] = (gi.AcilisMumu(float(b.open), float(b.high), float(b.low), float(b.close), float(b.volume)),
                          float(ort[s]), float(atr))
        self.ilk5_kaydet(ilk)
        haric = {s for s, p in self.d["pozisyonlar"].items() if p["strateji"].startswith("6")}
        adaylar, atlanan = gi.orb_adaylari(veriler, self.cfg, haric)
        for s, n in atlanan:
            if "çakışma" in n or "doji" in n:
                self.sinyal(gi.ORB, s, "atlandı", n)
        if not adaylar:
            return self.log("ORB: uygun hisse yok.")
        izin, neden = self.yeni_islem_izni()
        if not izin:
            for a in adaylar:
                self.sinyal(gi.ORB, a.sembol, "atlandı", neden)
            return
        hesap = self.d["gun_basi_deger"]
        gun_ici_deger = self.defter.bolum_degeri("gun_ici", self.poz_fiyatlari())
        for a in adaylar:
            if a.yon == "short" and o.get("kolay_odunc_sart", True):
                v = self.br.varlik(a.sembol)
                if not (v.shortable and v.easy_to_borrow):
                    self.sinyal(gi.ORB, a.sembol, "atlandı", "açığa satış: kolay ödünç alınamıyor")
                    continue
            try:
                e = gi.orb_emri(a, hesap, self.cfg)
            except TanimsizDurum as ex:
                self.sinyal(gi.ORB, a.sembol, "atlandı", f"TANIMSIZ DURUM: {ex}")
                continue
            if e.adet < 1:
                self.sinyal(gi.ORB, a.sembol, "atlandı", "adet 0 (fiyat > %6 tavanı)")
                continue
            if not bolum_limitine_sigar(gun_ici_deger, e.adet * e.giris, hesap, self.cfg["sermaye"]["gun_ici_pay"]):
                self.sinyal(gi.ORB, a.sembol, "atlandı", "gün içi bölüm limiti (%50)")
                continue
            gun_ici_deger += e.adet * e.giris
            yon = "buy" if e.yon == "long" else "sell"
            oid, _ = self.br.stop_giris_emri(e.sembol, e.adet, yon, e.giris, e.stop,
                                             aciklama=f"{e.sembol} ORB {e.yon} {e.adet} @ {e.giris:.2f}, stop {e.stop:.2f}")
            self.d["bekleyen"][oid] = dict(tip="giris", sembol=e.sembol, strateji=gi.ORB, yon=e.yon, adet=e.adet,
                                           referans=e.giris, stop=e.stop, neden=e.neden)
            self.sinyal(gi.ORB, e.sembol, "giriş emri", f"{e.yon} {e.adet} adet, tetik {e.giris:.2f}, stop {e.stop:.2f}; {e.neden}")
        self.defter.kaydet()

    # ------------------------------------------------------------ ÖĞLEDEN SONRA
    def ogleden_sonra(self):
        if not self.gun:
            return self.log("Bugün piyasa kapalı — iş bitti.")
        acilis, kapanis = self.gun
        erken = kapanis.hour < 16
        if self.saat.simdi() < kapanis - timedelta(hours=4) and not self.kuru:
            return self.log("Yaz/kış saati için yedek cron; asıl iş daha sonra çalışacak.")
        self.senkronize()
        gic = self.cfg["bolumler"]["gun_ici"]
        if gic and not erken and not self.defter.yapildi(self.t, "spy_mom"):
            self.bekle(kapanis - timedelta(minutes=30), "SPY momentum")
            if self.saat.simdi() > kapanis - timedelta(minutes=25) and not self.kuru:
                self.sinyal(gi.SPY_MOM, "SPY", "atlandı", "iş 5 dk'dan fazla gecikti — 7B bugün yapılmadı")
            else:
                self.spy_momentum(acilis)
            self.defter.isaretle(self.t, "spy_mom")
        if gic and not self.defter.yapildi(self.t, "gun_ici_kapat"):
            self.gun_ici_kapat(kapanis)
            self.defter.isaretle(self.t, "gun_ici_kapat")
        if not self.defter.yapildi(self.t, "aksam"):
            self.bekle(kapanis + timedelta(minutes=20), "akşam")
            if not self.kuru:
                self.senkronize()
            self.aksam()
            self.defter.isaretle(self.t, "aksam")

    def erken_kapanis(self):
        if not self.gun:
            return self.log("Bugün piyasa kapalı.")
        acilis, kapanis = self.gun
        if kapanis.hour >= 16:
            return self.log("Bugün normal kapanış günü — öğleden sonra işi çalışacak.")
        self.sinyal(gi.SPY_MOM, "SPY", "atlandı", "erken kapanış günü — 7B çalışmaz (kural)")
        self.ogleden_sonra()

    def spy_momentum(self, acilis):
        m = self.cfg["gun_ici"]["spy_momentum"]
        if "SPY" in self.d["pozisyonlar"]:
            p = self.d["pozisyonlar"]["SPY"]
            return self.sinyal(gi.SPY_MOM, "SPY", "atlandı", f"SPY {p['strateji']}'da tutuluyor (çakışma)")
        if any(m["sembol"] == "SPY" for m in self.d["bekleyen"].values()):
            return self.sinyal(gi.SPY_MOM, "SPY", "atlandı", "SPY için bekleyen başka emir var (çakışma)")
        olcum = datetime.combine(self.bugun, datetime.strptime(m["olcum_saati"], "%H:%M").time(), acilis.tzinfo)
        bars = self.br.dakika_bars(["SPY"], olcum, olcum, dakika=1)
        gunluk = self.br.gunluk_bars(["SPY"], acilis - timedelta(minutes=1), gun_sayisi=10, adj="split")["SPY"]
        onceki = gunluk[gunluk.index < pd.Timestamp(self.bugun)]["close"]
        if not len(bars) or not len(onceki):
            return self.olay("TANIMSIZ DURUM", "7B: 09:59 mumu veya önceki kapanış yok — işlem yok")
        fiyat = self.br.son_fiyatlar(["SPY"])["SPY"]
        try:
            e, neden = gi.spy_momentum_emri(float(bars["close"].iloc[-1]), float(onceki.iloc[-1]), fiyat,
                                            self.d["gun_basi_deger"], self.cfg)
        except TanimsizDurum as ex:
            return self.olay("TANIMSIZ DURUM", f"7B: {ex}")
        if e is None:
            return self.sinyal(gi.SPY_MOM, "SPY", "işlem yok", neden)
        izin, sebep = self.yeni_islem_izni()
        if not izin:
            return self.sinyal(gi.SPY_MOM, "SPY", "atlandı", sebep)
        hesap = self.d["gun_basi_deger"]
        if not bolum_limitine_sigar(self.defter.bolum_degeri("gun_ici", self.poz_fiyatlari()), e.adet * fiyat,
                                    hesap, self.cfg["sermaye"]["gun_ici_pay"]):
            return self.sinyal(gi.SPY_MOM, "SPY", "atlandı", "gün içi bölüm limiti (%50)")
        yon = "buy" if e.yon == "long" else "sell"
        oid, _ = self.br.piyasa_emri("SPY", e.adet, yon, "day", stop=e.stop,
                                     aciklama=f"SPY 7B {e.yon} {e.adet} adet, stop {e.stop:.2f}")
        self.d["bekleyen"][oid] = dict(tip="giris", sembol="SPY", strateji=gi.SPY_MOM, yon=e.yon, adet=e.adet,
                                       referans=fiyat, stop=e.stop, stop_oran=m["stop_orani"], neden=e.neden)
        self.sinyal(gi.SPY_MOM, "SPY", "giriş emri", f"{e.yon} {e.adet} adet @~{fiyat:.2f}; {e.neden}")
        self.defter.kaydet()
        if not self.kuru:
            time.sleep(8)
            self.senkronize()

    def gun_ici_kapat(self, kapanis):
        dk = self.cfg["gun_ici"]["kapanis_oncesi_dk"]
        # 7B: kapanış emri (MOC) en geç 15:50'de girilebilir → 1 dk önce
        if not self.defter.yapildi(self.t, "spy_moc"):
            self.bekle(kapanis - timedelta(minutes=dk + 1), "7B kapanış emri")
            self.senkronize()
            for s, p in list(self.d["pozisyonlar"].items()):
                if p["strateji"] == gi.SPY_MOM:
                    if p.get("stop_emir_id"):
                        self.br.iptal(p["stop_emir_id"])
                        p["stop_emir_id"] = None
                    yon = "sell" if p["yon"] == "long" else "buy"
                    oid, _ = self.br.piyasa_emri(s, p["adet"], yon, "cls", aciklama=f"{s} 7B kapanış emri (MOC)")
                    self.d["bekleyen"][oid] = dict(tip="cikis", sembol=s, strateji=p["strateji"], referans=None,
                                                   neden="Kapanış emri (MOC)")
            self.defter.isaretle(self.t, "spy_moc")
        self.bekle(kapanis - timedelta(minutes=dk), "gün içi kapatma")
        for oid, m in list(self.d["bekleyen"].items()):
            if m["tip"] == "giris" and m["strateji"] == gi.ORB:
                self.br.iptal(oid)
        if not self.kuru:
            time.sleep(3)
        self.senkronize()
        acik = [s for s, p in self.d["pozisyonlar"].items() if p["strateji"] == gi.ORB]
        fiyat = self.br.son_fiyatlar(acik) if acik else {}
        for s in acik:
            p = self.d["pozisyonlar"][s]
            if p.get("stop_emir_id"):
                self.br.iptal(p["stop_emir_id"])
                p["stop_emir_id"] = None
            yon = "sell" if p["yon"] == "long" else "buy"
            oid, _ = self.br.piyasa_emri(s, p["adet"], yon, "day", aciklama=f"{s} ORB gün sonu kapatma")
            self.d["bekleyen"][oid] = dict(tip="cikis", sembol=s, strateji=gi.ORB, referans=fiyat.get(s),
                                           neden=f"Gün sonu kapatma ({(kapanis - timedelta(minutes=dk)):%H:%M})")
        self.defter.kaydet()
        if not self.kuru:
            time.sleep(10)
            self.senkronize()

    # ------------------------------------------------------------ AKŞAM
    def swing_verisi(self, bit: datetime, sinyal_gunu: date):
        semboller = evren.oku()
        adj = self.br.gunluk_bars(semboller, bit, gun_sayisi=420, adj="all")
        ham = self.br.gunluk_bars(semboller, bit, gun_sayisi=45, adj="raw")
        satirlar, kapanis_ham = {}, {}
        for s, d in adj.items():
            if s not in ham:
                continue
            d = d[d.index <= pd.Timestamp(sinyal_gunu)]
            h = ham[s][ham[s].index <= pd.Timestamp(sinyal_gunu)]
            df = d[["open", "high", "low", "close"]].copy()
            df["ham_kapanis"] = h["close"].reindex(df.index)
            df["volume"] = h["volume"].reindex(df.index)
            df = swing.gostergeleri_ekle(df, self.cfg)
            if len(df) and df.index[-1] == pd.Timestamp(sinyal_gunu):
                satirlar[s] = df.iloc[-1]
                kapanis_ham[s] = float(h["close"].iloc[-1])
        return satirlar, kapanis_ham

    def aksam(self, sinyal_gunu: date | None = None):
        sinyal_gunu = sinyal_gunu or self.bugun
        bit = self.saat.simdi()
        satirlar, kapanis = self.swing_verisi(bit, sinyal_gunu)
        if "SPY" not in satirlar:
            self.olay("TANIMSIZ DURUM", f"{sinyal_gunu} günlük verisi gelmedi — sinyal üretilmedi")
            return self.rapor_gonder(None, kapanis, sinyal_gunu)
        for p in self.d["pozisyonlar"].values():
            if p["strateji"].startswith("6"):
                p["gun"] += 1
        acik = {s: (p["strateji"], p["gun"]) for s, p in self.d["pozisyonlar"].items() if p["strateji"].startswith("6")}
        karar = swing.kapanis_kararlari(satirlar, acik, self.cfg)
        for m in karar.tanimsiz:
            self.olay("TANIMSIZ DURUM", m)
        self.d["yarin"] = {"sinyal_gunu": sinyal_gunu.isoformat(), "rejim": karar.rejim,
                           "cikislar": karar.cikislar, "adaylar": [asdict(a) for a in karar.adaylar]}
        for s, n in karar.cikislar.items():
            self.sinyal(acik[s][0], s, "yarın çıkış", n)
        for a in karar.adaylar:
            self.sinyal(a.strateji, a.sembol, "yarın giriş adayı", a.neden)
        self.defter.kaydet()
        return self.rapor_gonder(karar, kapanis, sinyal_gunu)

    def rapor_gonder(self, karar, kapanis, sinyal_gunu):
        from . import rapor
        fiyat = {s: kapanis.get(s, p["giris"]) for s, p in self.d["pozisyonlar"].items()}
        sanal = self.defter.deger(fiyat)
        try:
            alp = float(self.br.hesap().equity)
            alp_poz = self.br.pozisyonlar()
        except Exception as e:  # noqa: BLE001
            alp, alp_poz = float("nan"), {}
            self.olay("HATA", f"Alpaca hesap bilgisi alınamadı: {e}")
        # mutabakat
        if not self.kuru:
            bizim = {s: ISARET[p["yon"]] * p["adet"] for s, p in self.d["pozisyonlar"].items()}
            for s in set(bizim) | set(alp_poz):
                if abs(bizim.get(s, 0) - alp_poz.get(s, 0)) > 1e-6:
                    self.olay("MUTABAKAT", f"{s}: defter {bizim.get(s, 0)} / Alpaca {alp_poz.get(s, 0)} adet")
            beklenen = sanal + self.cfg["sermaye"]["alpaca_paper_bakiye"] - self.cfg["sermaye"]["sanal_baslangic"]
            if self.d.get("baslangic") and abs(alp - beklenen) > 1.0:
                self.olay("MUTABAKAT", f"Hesap değeri farkı: Alpaca {alp:,.2f} $ − beklenen {beklenen:,.2f} $ "
                                       f"= {alp - beklenen:+,.2f} $")
        if not self.d.get("baslangic"):
            self.d["baslangic"] = sinyal_gunu.isoformat()
            self.d["spy_baslangic"] = kapanis.get("SPY")
        gunluk_kz = sanal - self.d["gun_basi_deger"]
        self.d["zirve"] = max(self.d["zirve"], sanal)
        dusus = sanal / self.d["zirve"] - 1
        if dusus_freni_tetiklendi(self.d["zirve"], sanal, self.cfg["risk"]["max_dusus_freni"]):
            self.fren_tetikle(sanal)
        self.defter.gun_sonu(dict(tarih=sinyal_gunu.isoformat(), sanal_deger=round(sanal, 2),
                                  alpaca_deger=round(alp, 2), gunluk_kz=round(gunluk_kz, 2),
                                  spy_kapanis=kapanis.get("SPY"), rejim=karar.rejim if karar else "TANIMSIZ",
                                  zirve=round(self.d["zirve"], 2), dusus=round(dusus, 5)))
        self.d["gun_basi_deger"] = sanal
        self.d["son_deger"] = sanal
        self.defter.kaydet()
        cikti = rapor.uret(self.klasor, self.cfg, self.d, kapanis, sinyal_gunu, parmak_izi(),
                           panel_yolu=(self.klasor / "index.html") if self.kuru else KOK / "docs" / "index.html")
        telegram.gonder(cikti["telegram"], self.kuru)
        return cikti
