"""Alpaca bağlantısı. Kuru modda (dry-run) hiçbir emir gönderilmez; sadece günlüğe yazılır.

mode: paper  → paper-api.alpaca.markets, PAPER anahtarları
mode: live   → sadece config'de live_onayi: true ve ALPACA_LIVE_* anahtarlarıyla
"""
from __future__ import annotations

import os
import time
import uuid
from datetime import date, datetime, timedelta

import pandas as pd

from .zaman import NY


def env_yukle(kok):
    yol = kok / ".env"
    if yol.exists():
        for satir in yol.read_text(encoding="utf-8").splitlines():
            if "=" in satir and not satir.strip().startswith("#"):
                k, v = satir.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


class CanliOnayYok(Exception):
    pass


class Broker:
    def __init__(self, cfg: dict, kuru: bool = False, gunluk=None):
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.trading.client import TradingClient

        self.cfg, self.kuru = cfg, kuru
        self.gunluk = gunluk or (lambda m: print(m, flush=True))
        canli = cfg["mode"] == "live"
        if canli and not cfg.get("live_onayi"):
            raise CanliOnayYok("mode: live ama live_onayi: false — canlı mod kilitli")
        on = "ALPACA_LIVE_" if canli else "ALPACA_"
        k, s = os.environ[on + "API_KEY"], os.environ[on + "SECRET_KEY"]
        self.t = TradingClient(k, s, paper=not canli)
        self.v = StockHistoricalDataClient(k, s)
        self.kuru_emirler: list[dict] = []

    # ---------------- hesap / saat / takvim
    def sunucu_saati(self) -> datetime:
        return self.t.get_clock().timestamp.astimezone(NY)

    def gun(self, tarih: date):
        """(açılış, kapanış) NY saatiyle; piyasa kapalıysa None."""
        from alpaca.trading.requests import GetCalendarRequest
        g = self.t.get_calendar(GetCalendarRequest(start=tarih, end=tarih))
        if not g or g[0].date != tarih:
            return None
        zaman = lambda x: (pd.Timestamp(x).tz_localize(NY) if pd.Timestamp(x).tzinfo is None  # noqa: E731
                           else pd.Timestamp(x).tz_convert(NY)).to_pydatetime()
        return zaman(g[0].open), zaman(g[0].close)

    def onceki_islem_gunleri(self, tarih: date, n: int) -> list[date]:
        from alpaca.trading.requests import GetCalendarRequest
        g = self.t.get_calendar(GetCalendarRequest(start=tarih - timedelta(days=n * 2 + 10), end=tarih - timedelta(days=1)))
        return [x.date for x in g][-n:]

    def hesap(self):
        return self.t.get_account()

    def pozisyonlar(self) -> dict[str, float]:
        return {p.symbol: float(p.qty) for p in self.t.get_all_positions()}

    def varlik(self, sembol):
        return self.t.get_asset(sembol)

    # ---------------- veri
    def _bars(self, semboller, tf, bas, bit, feed, adj="all"):
        from alpaca.data.enums import Adjustment
        from alpaca.data.requests import StockBarsRequest
        df = self.v.get_stock_bars(StockBarsRequest(symbol_or_symbols=semboller, timeframe=tf, start=bas, end=bit,
                                                    feed=feed, adjustment=Adjustment(adj))).df
        return df

    def gunluk_bars(self, semboller, bit: datetime, gun_sayisi=420, adj="all") -> dict[str, pd.DataFrame]:
        """SIP günlük mumlar (son 15 dk hariç — ücretsiz plan sınırı)."""
        from alpaca.data.timeframe import TimeFrame
        bit = min(bit, datetime.now(NY) - timedelta(minutes=16))
        df = self._bars(semboller, TimeFrame.Day, bit - timedelta(days=gun_sayisi), bit, "sip", adj)
        sonuc = {}
        for s, d in df.groupby(level=0):
            d = d.droplevel(0)
            d.index = d.index.tz_convert(NY).normalize().tz_localize(None)
            sonuc[s] = d
        return sonuc

    def ham_kapanislar(self, semboller, bit: datetime) -> dict[str, pd.DataFrame]:
        return self.gunluk_bars(semboller, bit, gun_sayisi=45, adj="raw")

    def dakika_bars(self, semboller, bas: datetime, bit: datetime, dakika=1) -> pd.DataFrame:
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
        return self._bars(semboller, TimeFrame(dakika, TimeFrameUnit.Minute), bas, bit, self.cfg["veri"]["canli_feed"], "split")

    def son_fiyatlar(self, semboller, max_yas_sn: float | None = None) -> dict[str, float]:
        """Son işlem fiyatları. max_yas_sn verilirse bundan eski (bayat) fiyatlar DÖNMEZ — giriş emirleri
        bayat fiyatla boyutlanmasın (trade-bot-starter saha notu: "bayat veriyi reddet")."""
        from alpaca.data.requests import StockLatestTradeRequest
        if not semboller:
            return {}
        r = self.v.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=list(semboller),
                                                                  feed=self.cfg["veri"]["canli_feed"]))
        if max_yas_sn is None:
            return {s: float(t.price) for s, t in r.items()}
        simdi = self.sunucu_saati()
        return {s: float(t.price) for s, t in r.items()
                if t.timestamp is not None and (simdi - t.timestamp).total_seconds() <= max_yas_sn}

    # ---------------- emirler
    def _gonder(self, istek, aciklama: str):
        if self.kuru:
            sahte = "KURU-" + uuid.uuid4().hex[:8]
            self.kuru_emirler.append({"id": sahte, "aciklama": aciklama})
            self.gunluk(f"[KURU] emir gönderilmedi: {aciklama}")
            return sahte, []
        try:
            o = self.t.submit_order(istek)
        except Exception as e:  # noqa: BLE001
            # Aynı anahtarlı emir daha önce gönderilmişse (iş iki kez çalıştıysa) yenisini açma, eskisini döndür.
            if getattr(istek, "client_order_id", None) and "client_order_id" in str(e) and "unique" in str(e):
                o = self.t.get_order_by_client_id(istek.client_order_id)
                self.gunluk(f"Emir zaten gönderilmiş (tekrar gönderilmedi): {aciklama} → {o.id}")
                return str(o.id), [str(b.id) for b in (o.legs or [])]
            raise
        self.gunluk(f"Emir gönderildi: {aciklama} → {o.id}")
        bacaklar = [str(b.id) for b in (o.legs or [])]
        return str(o.id), bacaklar

    def piyasa_emri(self, sembol, adet, yon, tif="day", stop=None, aciklama="", anahtar=None):
        """yon: 'buy'|'sell'. stop verilirse OTO ile sunucuya stop emri bağlanır."""
        from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest, StopLossRequest
        kw = dict(symbol=sembol, qty=adet, side=OrderSide(yon), time_in_force=TimeInForce(tif))
        if anahtar:
            kw["client_order_id"] = anahtar[:120]
        if stop is not None:
            kw.update(order_class=OrderClass.OTO, stop_loss=StopLossRequest(stop_price=round(stop, 2)))
        return self._gonder(MarketOrderRequest(**kw), aciklama or f"{yon} {adet} {sembol} piyasa ({tif})")

    def stop_giris_emri(self, sembol, adet, yon, tetik, stop, aciklama="", anahtar=None):
        """ORB: tetik fiyatında stop-giriş + OTO stop-zarar, gün sonunda geçersiz."""
        from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
        from alpaca.trading.requests import StopLossRequest, StopOrderRequest
        istek = StopOrderRequest(symbol=sembol, qty=adet, side=OrderSide(yon), time_in_force=TimeInForce.DAY,
                                 stop_price=round(tetik, 2), order_class=OrderClass.OTO,
                                 stop_loss=StopLossRequest(stop_price=round(stop, 2)),
                                 client_order_id=anahtar[:120] if anahtar else None)
        return self._gonder(istek, aciklama or f"{yon} {adet} {sembol} stop-giriş {tetik:.2f} / stop {stop:.2f}")

    def stop_emri(self, sembol, adet, yon, stop, tif="gtc", aciklama=""):
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import StopOrderRequest
        istek = StopOrderRequest(symbol=sembol, qty=adet, side=OrderSide(yon), time_in_force=TimeInForce(tif),
                                 stop_price=round(stop, 2))
        return self._gonder(istek, aciklama or f"{yon} {adet} {sembol} stop {stop:.2f} ({tif})")

    def stop_guncelle(self, emir_id, yeni_stop) -> str:
        from alpaca.trading.requests import ReplaceOrderRequest
        if self.kuru or str(emir_id).startswith("KURU"):
            self.gunluk(f"[KURU] stop güncellenmedi: {emir_id} → {yeni_stop:.2f}")
            return emir_id
        o = self.t.replace_order_by_id(emir_id, ReplaceOrderRequest(stop_price=round(yeni_stop, 2)))
        return str(o.id)

    def iptal(self, emir_id) -> None:
        if self.kuru or str(emir_id).startswith("KURU"):
            self.gunluk(f"[KURU] iptal edilmedi: {emir_id}")
            return
        try:
            self.t.cancel_order_by_id(emir_id)
        except Exception as e:  # noqa: BLE001 — zaten dolmuş/iptal olabilir
            self.gunluk(f"İptal edilemedi {emir_id}: {e}")

    def sembol_durumu(self, sembol) -> tuple[float, int]:
        """Alpaca'da bu hissede (pozisyon adedi, açık emir sayısı). Çift emir koruması için."""
        if self.kuru:
            return 0.0, 0
        from alpaca.trading.enums import QueryOrderStatus
        from alpaca.trading.requests import GetOrdersRequest
        poz = self.pozisyonlar().get(sembol, 0.0)
        acik = self.t.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, symbols=[sembol]))
        return poz, len(acik)

    def acik_emirler(self) -> list[dict]:
        """Tüm açık emirler (bacaklar dahil)."""
        if self.kuru:
            return []
        from alpaca.trading.enums import QueryOrderStatus
        from alpaca.trading.requests import GetOrdersRequest
        sonuc = []
        for o in self.t.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN, nested=True, limit=500)):
            for x in [o] + list(o.legs or []):
                sonuc.append(dict(id=str(x.id), sembol=x.symbol, yon=x.side.value, adet=float(x.qty or 0),
                                  tip=x.type.value, ust=str(o.id) if x is not o else None))
        return sonuc

    def emir(self, emir_id):
        """Emir durumu: dict(durum, dolan_adet, ort_fiyat, dolum_zamani, bacaklar)."""
        from alpaca.trading.requests import GetOrderByIdRequest
        if str(emir_id).startswith("KURU"):
            return None
        o = self.t.get_order_by_id(emir_id, filter=GetOrderByIdRequest(nested=True))
        return {"durum": str(o.status.value if hasattr(o.status, "value") else o.status),
                "dolan_adet": float(o.filled_qty or 0),
                "ort_fiyat": float(o.filled_avg_price) if o.filled_avg_price else None,
                "dolum_zamani": o.filled_at.astimezone(NY).isoformat() if o.filled_at else None,
                "bacaklar": [str(b.id) for b in (o.legs or [])]}

    def iptal_bekle(self, emir_idler, sure=30) -> None:
        """Emirleri iptal eder ve Alpaca iptali gerçekten tamamlayana kadar bekler.
        (Açılışta iptal birkaç saniye sürüyor; beklemeden yeni emir verilince 'insufficient qty' hatası alınıyor.)"""
        idler = [i for i in emir_idler if i and not str(i).startswith("KURU")]
        for i in idler:
            self.iptal(i)
        if self.kuru or not idler:
            return
        bitis = time.time() + sure
        while idler and time.time() < bitis:
            time.sleep(1)
            kalan = []
            for i in idler:
                try:
                    e = self.emir(i)
                except Exception:  # noqa: BLE001
                    continue
                if e and e["durum"] not in ("canceled", "filled", "expired", "rejected", "replaced", "done_for_day"):
                    kalan.append(i)
            idler = kalan
        if idler:
            self.gunluk(f"İptal {sure} sn içinde tamamlanmadı: {idler}")

    def dolumu_bekle(self, emir_id, sure=60):
        bitis = time.time() + sure
        while time.time() < bitis:
            e = self.emir(emir_id)
            if e is None or e["durum"] in ("filled", "canceled", "expired", "rejected"):
                return e
            time.sleep(2)
        return self.emir(emir_id)
