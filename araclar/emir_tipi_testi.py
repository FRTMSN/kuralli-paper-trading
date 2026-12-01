"""Alpaca'nın kullandığımız emir tiplerini kabul ettiğini doğrular. Piyasa KAPALIYKEN çalıştırılır;
emirler gerçekleşmesi imkânsız fiyatlardadır ve hemen iptal edilir."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trader import ayarlar  # noqa: E402
from trader.ayarlar import KOK  # noqa: E402
from trader.broker import Broker, env_yukle  # noqa: E402


def main():
    env_yukle(KOK)
    b = Broker(ayarlar.yukle())
    if b.t.get_clock().is_open:
        sys.exit("Piyasa açık — test sadece piyasa kapalıyken yapılır.")
    fiyat = b.son_fiyatlar(["SPY"])["SPY"]
    idler = []
    try:
        # 1) ORB tipi: stop-giriş + OTO stop-zarar (tetik fiyatın 2 katı → asla tetiklenmez)
        oid, bacak = b.stop_giris_emri("SPY", 1, "buy", fiyat * 2, fiyat * 1.9, aciklama="TEST ORB tipi")
        idler.append(oid)
        print("1) Stop-giriş + OTO kabul edildi; stop bacağı:", "var" if bacak else "YOK")
        if bacak:
            yeni = b.stop_guncelle(bacak[0], round(fiyat * 1.95, 2))
            print("   Stop bacağı güncelleme (replace) kabul edildi:", bool(yeni))
        # 2) Swing tipi: piyasa + OTO, GTC — limit yerine stop bacağı; hemen iptal edilir
        q = b.son_fiyatlar(["QQQ"])["QQQ"]
        oid2, bacak2 = b.stop_giris_emri("QQQ", 1, "sell", q * 0.5, q * 0.55, aciklama="TEST short ORB tipi")
        idler.append(oid2)
        print("2) Short stop-giriş + OTO kabul edildi; stop bacağı:", "var" if bacak2 else "YOK")
        from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
        from alpaca.trading.requests import LimitOrderRequest, StopLossRequest
        d = b.son_fiyatlar(["DIA"])["DIA"]
        o = b.t.submit_order(LimitOrderRequest(symbol="DIA", qty=1, side=OrderSide.BUY, time_in_force=TimeInForce.GTC,
                                               limit_price=round(d * 0.5, 2), order_class=OrderClass.OTO,
                                               stop_loss=StopLossRequest(stop_price=round(d * 0.45, 2))))
        idler.append(str(o.id))
        print("3) GTC + OTO (swing tipi, güvenli limit ile) kabul edildi; bacak TIF:",
              [str(x.time_in_force) for x in (o.legs or [])])
    finally:
        time.sleep(2)
        for i in idler:
            b.iptal(i)
        time.sleep(2)
        acik = b.t.get_orders()
        print("İptal sonrası açık emir sayısı:", len(acik))


if __name__ == "__main__":
    main()
