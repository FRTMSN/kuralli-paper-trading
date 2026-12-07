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
BAYAT_SN = 15 * 60      # giriş emrinde kullanılan son fiyat bundan eskiyse emir verilmez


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

    def alpacada_var(self, sembol) -> str | None:
        """Çift emir koruması: Alpaca'da bu hissede pozisyon ya da açık emir varsa nedenini döndürür."""
        try:
            poz, acik = self.br.sembol_durumu(sembol)
        except Exception as e:  # noqa: BLE001
            return f"Alpaca kontrolü yapılamadı ({e}); güvenlik için emir verilmedi"
        if poz:
            return f"Alpaca'da bu hissede zaten {poz:g} adet var (çift emir koruması)"
        if acik:
            return f"Alpaca'da bu hissede zaten {acik} açık emir var (çift emir koruması)"
        return None

    def guvenli_emir(self, fonk, *a, **kw):
        """Emri gönderir; Alpaca reddederse işi çökertmez, olay yazar ve (None, []) döndürür."""
        try:
            return fonk(*a, **kw)
        except Exception as e:  # noqa: BLE001
            self.olay("HATA", f"emir verilemedi ({kw.get('aciklama', '')}): {e}")
            return None, []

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
                    p = self.d["pozisyonlar"].get(m["sembol"])
                    if p and e["durum"] != "filled" and not m.get("iptal_edildi"):
                        self.olay("UYARI", f"{m['sembol']} çıkış emri kısmen doldu ({adet} adet); kalan "
                                           f"{p['adet']} adet açık, stop yeniden konuyor")
                        p.pop("cikis_bekliyor", None)
                        self._stop_yeniden_koy(m["sembol"], p)
                del bek[oid]
            elif e["durum"] in ("canceled", "expired", "rejected"):
                if m.get("iptal_edildi"):      # bizim iptal ettiğimiz (yeniden denenecek) çıkış emri
                    p = self.d["pozisyonlar"].get(m["sembol"])
                    if p:
                        p.pop("cikis_bekliyor", None)
                elif m["tip"] == "giris":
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
            self.bekle(acilis + timedelta(seconds=5), "swing çıkış")
            self.swing_cikislari(acilis)
            self.defter.isaretle(self.t, "swing_cikis")

        if not self.defter.yapildi(self.t, "devreden_kapat"):
            self.bekle(acilis + timedelta(seconds=5), "açılış kontrolleri")
            devreden = [s for s, p in self.d["pozisyonlar"].items()
                        if p["strateji"].startswith("7") and str(p["giris_zamani"])[:10] < self.t]
            if devreden:
                self.olay("UYARI", f"Önceki günden kalan gün içi pozisyon: {', '.join(devreden)} — açılışta kapatılıyor")
                self.kapat_dogrula(devreden, "Önceki günden kalan gün içi pozisyon — açılışta kapatıldı", "devreden")
            self.defter.isaretle(self.t, "devreden_kapat")

        if not self.defter.yapildi(self.t, "mutabakat_duzelt"):
            self.mutabakat_duzelt()
            self.defter.isaretle(self.t, "mutabakat_duzelt")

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

        if not self.defter.yapildi(self.t, "sabah_ozeti"):   # gün içi bölüm kapalı olsa da sabah özeti gider
            self.senkronize()
            self.cikis_kontrol()
            self.sabah_ozeti()
            self.defter.isaretle(self.t, "sabah_ozeti")

    def sabah_ozeti(self):
        """Sabah adımları bitince Telegram'a sade özet."""
        from . import sade
        yol = self.klasor / "signals.csv"
        sig = pd.read_csv(yol) if yol.exists() else pd.DataFrame(columns=["tarih", "tur"])
        sig = sig[sig.tarih == self.t]
        emir = sig[sig.tur.isin(["giriş emri", "çıkış emri"])].to_dict("records")
        atl = sig[sig.tur == "atlandı"].to_dict("records")
        oy = self.klasor / "olaylar.csv"
        ola = pd.read_csv(oy) if oy.exists() else pd.DataFrame(columns=["tarih", "zaman", "tur", "mesaj"])
        ola = ola[ola.tarih == self.t]
        olaylar = [dict(tur=r.tur, mesaj=r.mesaj) for r in ola.itertuples()]
        iy = self.klasor / "islemler.csv"
        isl = pd.read_csv(iy) if iy.exists() else pd.DataFrame(columns=["cikis_zamani"])
        kapanan = isl[isl.cikis_zamani.astype(str).str[:10] == self.t].to_dict("records")
        metin = sade.sabah_mesaji(date.fromisoformat(self.t), emir, atl, self.d["pozisyonlar"],
                                  self.d["bekleyen"], kapanan, olaylar)
        telegram.gonder(metin, self.kuru)

    def swing_cikislari(self, acilis):
        """Swing çıkışları açılıştan 5 sn sonra piyasa emriyle verilir ve dolduğu doğrulanır.
        Not: Önceden OPG (açılış emri) kullanılıyordu; Alpaca paper 7 Aralık'ta OPG emrini doldurmadan
        süresini doldurdu. Bu yüzden MOC'ta olduğu gibi doğrulamalı piyasa emrine geçildi."""
        cikislar = self.d.get("yarin", {}).get("cikislar", {})
        semboller = [s for s in cikislar if s in self.d["pozisyonlar"]]
        if not semboller:
            return
        for s in semboller:
            self.sinyal(self.d["pozisyonlar"][s]["strateji"], s, "çıkış emri", cikislar[s])
        self.kapat_dogrula(semboller, {s: cikislar[s] + " → açılışta satıldı" for s in semboller}, "swingcikis")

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
        fiyat = self.br.son_fiyatlar([a.sembol for a in adaylar], max_yas_sn=BAYAT_SN)
        for a in adaylar:
            if a.sembol not in fiyat:
                self.olay("UYARI", f"{a.sembol}: son fiyat {BAYAT_SN // 60} dakikadan eski (bayat veri) — giriş yapılmadı")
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
            engel = self.alpacada_var(e.sembol)
            if engel:
                self.sinyal(e.strateji, e.sembol, "atlandı", engel)
                continue
            oid, _ = self.guvenli_emir(self.br.piyasa_emri, e.sembol, e.adet, "buy", "gtc", stop=e.stop,
                                       aciklama=f"{e.sembol} {e.strateji} giriş {e.adet} adet, stop {e.stop:.2f}",
                                       anahtar=f"{self.t}-{e.strateji}-{e.sembol}-giris")
            if not oid:
                continue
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
            engel = self.alpacada_var(e.sembol)
            if engel:
                self.sinyal(gi.ORB, e.sembol, "atlandı", engel)
                continue
            try:
                anlik = self.br.son_fiyatlar([e.sembol], max_yas_sn=BAYAT_SN).get(e.sembol) if not self.kuru else None
            except Exception:  # noqa: BLE001
                anlik = None
            if anlik and ((e.yon == "long" and anlik >= e.giris) or (e.yon == "short" and anlik <= e.giris)):
                self.sinyal(gi.ORB, e.sembol, "atlandı",
                            f"emir anında fiyat ({anlik:.2f}) tetiği ({e.giris:.2f}) çoktan geçmişti — kovalanmadı")
                continue
            yon = "buy" if e.yon == "long" else "sell"
            oid, _ = self.guvenli_emir(self.br.stop_giris_emri, e.sembol, e.adet, yon, e.giris, e.stop,
                                       aciklama=f"{e.sembol} ORB {e.yon} {e.adet} @ {e.giris:.2f}, stop {e.stop:.2f}",
                                       anahtar=f"{self.t}-{gi.ORB}-{e.sembol}-giris")
            if not oid:
                self.sinyal(gi.ORB, e.sembol, "atlandı", "Alpaca emri kabul etmedi (fiyat tetiği çoktan geçmiş olabilir)")
                continue
            gun_ici_deger += e.adet * e.giris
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
        fiyat = self.br.son_fiyatlar(["SPY"], max_yas_sn=BAYAT_SN).get("SPY")
        if fiyat is None:
            return self.olay("TANIMSIZ DURUM", "7B: SPY son fiyatı bayat ya da yok — işlem yok")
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
        engel = self.alpacada_var("SPY")
        if engel:
            return self.sinyal(gi.SPY_MOM, "SPY", "atlandı", engel)
        yon = "buy" if e.yon == "long" else "sell"
        oid, _ = self.guvenli_emir(self.br.piyasa_emri, "SPY", e.adet, yon, "day", stop=e.stop,
                                   aciklama=f"SPY 7B {e.yon} {e.adet} adet, stop {e.stop:.2f}",
                                   anahtar=f"{self.t}-{gi.SPY_MOM}-SPY-giris")
        if not oid:
            return
        self.d["bekleyen"][oid] = dict(tip="giris", sembol="SPY", strateji=gi.SPY_MOM, yon=e.yon, adet=e.adet,
                                       referans=fiyat, stop=e.stop, stop_oran=m["stop_orani"], neden=e.neden)
        self.sinyal(gi.SPY_MOM, "SPY", "giriş emri", f"{e.yon} {e.adet} adet @~{fiyat:.2f}; {e.neden}")
        self.defter.kaydet()
        if not self.kuru:
            time.sleep(8)
            self.senkronize()

    def gun_ici_kapat(self, kapanis):
        """Gün içi (7A ORB + 7B SPY) pozisyonları kapanıştan 10 dk önce piyasa emriyle kapatır, dolduğunu doğrular.

        Not: 7B önce MOC (kapanış emri) ile kapatılıyordu; Alpaca paper MOC emirlerini 3 ve 4 Aralık'ta
        kısmen / hiç doldurmadı. Bu yüzden 7B de ORB gibi 15:50'de piyasa emriyle kapatılır ve doğrulanır.
        """
        dk = self.cfg["gun_ici"]["kapanis_oncesi_dk"]
        self.bekle(kapanis - timedelta(minutes=dk), "gün içi kapatma")
        if self.saat.simdi() > kapanis - timedelta(minutes=1) and not self.kuru:
            acik = [s for s, p in self.d["pozisyonlar"].items() if p["strateji"].startswith("7")]
            if acik:
                self.olay("TANIMSIZ DURUM", f"İş kapanıştan sonra çalıştı; gün içi pozisyon(lar) {', '.join(acik)} "
                                            "yarın açılışta kapatılacak (stopları sunucuda)")
            return
        for oid, m in list(self.d["bekleyen"].items()):
            if m["tip"] == "giris" and str(m["strateji"]).startswith("7"):
                self.br.iptal(oid)
        if not self.kuru:
            time.sleep(3)
        self.senkronize()
        acik = [s for s, p in self.d["pozisyonlar"].items() if p["strateji"].startswith("7")]
        if acik:
            self.kapat_dogrula(acik, f"Gün sonu kapatma ({(kapanis - timedelta(minutes=dk)):%H:%M})", "gunsonu",
                               son_an=kapanis - timedelta(minutes=1))

    def kapat_dogrula(self, semboller, neden, etiket, son_an=None, deneme_sayisi=3) -> bool:
        """Pozisyonları piyasa emriyle kapatır. Dolmayan ya da kısmen dolan kısım için emri iptal edip
        kalan adetle yeniden dener (en fazla 3 kez). Kapanmayan kalırsa stopu yeniden koyar ve bildirir."""
        for deneme in range(1, deneme_sayisi + 1):
            kalan = [s for s in semboller if s in self.d["pozisyonlar"]]
            if not kalan:
                return True
            if son_an and self.saat.simdi() > son_an and not self.kuru:
                break
            # bu hisselerdeki eski çıkış emirlerini ve stopları kaldır; Alpaca iptali bitirene kadar bekle
            iptaller = []
            for oid, m in list(self.d["bekleyen"].items()):
                if m["tip"] == "cikis" and m["sembol"] in kalan:
                    m["iptal_edildi"] = True
                    iptaller.append(oid)
            iptaller += [self.d["pozisyonlar"][s].get("stop_emir_id") for s in kalan]
            self.br.iptal_bekle(iptaller)
            if not self.kuru:
                self.senkronize()        # iptal sırasında dolan stop/kısmi dolum varsa deftere işle
            for s in kalan:
                if s in self.d["pozisyonlar"]:
                    self.d["pozisyonlar"][s]["stop_emir_id"] = None
            kalan = [s for s in kalan if s in self.d["pozisyonlar"]]
            try:
                alp = self.br.pozisyonlar() if not self.kuru else {}
                fiyat = self.br.son_fiyatlar(kalan) if kalan else {}
            except Exception as e:  # noqa: BLE001
                self.olay("HATA", f"Alpaca pozisyon/fiyat bilgisi alınamadı: {e}")
                alp, fiyat = None, {}
            for s in kalan:
                p = self.d["pozisyonlar"][s]
                adet = p["adet"]
                if alp is not None and not self.kuru:
                    a = alp.get(s, 0.0) * ISARET[p["yon"]]
                    if a <= 0:
                        self.olay("TANIMSIZ DURUM", f"{s}: defterde {adet} adet var ama Alpaca'da pozisyon yok — emir verilmedi")
                        continue
                    adet = int(min(adet, a))
                yon = "sell" if p["yon"] == "long" else "buy"
                oid, _ = self.guvenli_emir(self.br.piyasa_emri, s, adet, yon, "day",
                                           aciklama=f"{s} {p['strateji']} kapatma ({etiket}, deneme {deneme})",
                                           anahtar=f"{self.t}-{etiket}-{s}-cikis-{deneme}")
                if oid:
                    self.d["bekleyen"][oid] = dict(tip="cikis", sembol=s, strateji=p["strateji"],
                                                   referans=fiyat.get(s), neden=self._neden(neden, s), adet=adet)
                    p["cikis_bekliyor"] = oid
            self.defter.kaydet()
            if self.kuru:
                return True
            # dolumu bekle (açılışta paper hesapta piyasa emri 15-30 sn gecikebiliyor)
            for _ in range(12):
                time.sleep(5)
                self.senkronize()
                if not any(s in self.d["pozisyonlar"] for s in kalan):
                    break
        kalan = [s for s in semboller if s in self.d["pozisyonlar"]]
        for s in kalan:
            p = self.d["pozisyonlar"][s]
            iptaller = []
            for oid, m in list(self.d["bekleyen"].items()):
                if m["tip"] == "cikis" and m["sembol"] == s:
                    m["iptal_edildi"] = True
                    iptaller.append(oid)
            self.br.iptal_bekle(iptaller)
            self.senkronize()
            if s in self.d["pozisyonlar"]:
                p.pop("cikis_bekliyor", None)
                self.olay("HATA", f"{s} kapatılamadı ({self._neden(neden, s)}) — stop yeniden kondu, "
                                  "yarın açılışta tekrar denenecek")
                if not p.get("stop_emir_id"):
                    try:
                        self._stop_yeniden_koy(s, p)
                    except Exception as e:  # noqa: BLE001
                        self.olay("HATA", f"{s} stop yeniden konamadı: {e}")
        self.defter.kaydet()
        return not kalan

    @staticmethod
    def _neden(neden, s):
        return neden.get(s, "") if isinstance(neden, dict) else neden

    def mutabakat_duzelt(self):
        """Her sabah: defter (asıl kayıt) ile Alpaca'yı eşitler.
        - Defterde olmayan açık emirleri (ör. iş iki kez çalıştıysa fazladan stoplar) iptal eder.
        - Alpaca'da defterden FAZLA hisse varsa fazlasını piyasa emriyle kapatır.
        - Alpaca'da defterden AZ hisse varsa dokunmaz, TANIMSIZ DURUM bildirir."""
        if self.kuru:
            return
        self.senkronize()
        bilinen = set(self.d["bekleyen"]) | {p.get("stop_emir_id") for p in self.d["pozisyonlar"].values()}
        bilinen.discard(None)   # stopu olmayan pozisyon "None" eklerdi → üst emri olmayan her emir bilinen sayılırdı
        try:
            acik = self.br.acik_emirler()
        except Exception as e:  # noqa: BLE001
            return self.olay("HATA", f"Alpaca açık emirleri okunamadı: {e}")
        for o in acik:
            if o["ust"] in bilinen:
                bilinen.add(o["id"])
        iptal = [o for o in acik if o["id"] not in bilinen and o["ust"] not in bilinen]
        self.br.iptal_bekle([o["id"] for o in iptal])
        for o in iptal:
            self.olay("DÜZELTME", f"{o['sembol']}: defterde olmayan fazla emir iptal edildi "
                                  f"({o['tip']} {o['yon']} {o['adet']:g} adet)")
        alp = self.br.pozisyonlar()
        bizim = {s: ISARET[p["yon"]] * p["adet"] for s, p in self.d["pozisyonlar"].items()}
        bekleyen_sembol = {m["sembol"] for m in self.d["bekleyen"].values()}
        for s in sorted(set(alp) | set(bizim)):
            a, b = alp.get(s, 0.0), bizim.get(s, 0)
            fark = a - b
            if abs(fark) < 1e-6:
                continue
            if s in bekleyen_sembol:
                self.olay("UYARI", f"{s}: Alpaca {a:g} / defter {b:g} — bekleyen emir var, bugün düzeltilmedi")
                continue
            if b == 0 or (a * b > 0 and abs(a) > abs(b)):
                yon = "sell" if fark > 0 else "buy"
                oid, _ = self.guvenli_emir(self.br.piyasa_emri, s, int(abs(fark)), yon, "day",
                                           aciklama=f"{s} mutabakat düzeltmesi {abs(fark):g} adet",
                                           anahtar=f"{self.t}-duzeltme-{s}")
                if oid:
                    self.olay("DÜZELTME", f"{s}: Alpaca {a:g} / defter {b:g} adet → fazla {abs(fark):g} adet "
                                          f"{'satıldı' if yon == 'sell' else 'geri alındı'}")
                    self.d["fark_baz_sifirla"] = True
            else:
                self.olay("TANIMSIZ DURUM", f"{s}: Alpaca {a:g} / defter {b:g} adet — otomatik düzeltilmedi")
        self.defter.kaydet()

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
            if self.d.pop("fark_baz_sifirla", False):
                # Düzeltme günü: fazladan alınıp satılan hisselerin kâr/zararı defterde yok → yeni taban
                self.d["hesap_farki_baz"] = round(alp - beklenen, 2)
            beklenen += self.d.get("hesap_farki_baz", 0.0)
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
