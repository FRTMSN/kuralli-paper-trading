"""ACİL DURDURMA (trade-bot-starter güvenlik listesi: "tek komutla açık emirleri iptal et, bot'u kapat").

    python -m araclar.acil_durdur            # SADECE GÖSTERİR: neyin iptal edileceğini/kapanacağını listeler
    python -m araclar.acil_durdur --evet     # tüm açık emirleri iptal eder, tüm pozisyonları piyasa emriyle
                                             # kapatır ve durdur.txt yazar (zamanlanmış işler yeni işlem açmaz)

GitHub'dan telefonla: Actions → "ACİL DURDUR" → Run workflow → onay kutusuna EVET yaz.
Yeniden başlatma: durdur.txt silinir ve defter Claude ile sıfırlanır/mutabakat yapılır.
"""
from __future__ import annotations

import argparse
import copy
import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
from trader import ayarlar, telegram  # noqa: E402
from trader.broker import Broker, env_yukle  # noqa: E402
from trader.isler import DURDUR  # noqa: E402


def durdur(br, evet: bool, yaz=print) -> dict:
    emirler = br.acik_emirler()
    poz = br.pozisyonlar()
    yaz(f"Açık emir: {len(emirler)}  |  Pozisyon: " + (", ".join(f"{s} {a:g}" for s, a in poz.items()) or "yok"))
    if not evet:
        yaz("Deneme modu: hiçbir şey yapılmadı. Gerçekten durdurmak için --evet ekle.")
        return {"emir": len(emirler), "pozisyon": poz, "yapildi": False}
    DURDUR.write_text(f"ACİL DURDUR {datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")
    br.iptal_bekle([e["id"] for e in emirler], sure=30)   # önce stoplar dahil tüm emirler (hisseler serbest kalsın)
    br.t.close_all_positions(cancel_orders=True)
    for _ in range(12):                       # kapanışları 60 sn'ye kadar bekle
        time.sleep(5)
        kalan = br.pozisyonlar()
        if not kalan:
            break
    kalan = br.pozisyonlar()
    yaz("Kalan pozisyon: " + (", ".join(f"{s} {a:g}" for s, a in kalan.items()) or "yok"))
    return {"emir": len(emirler), "pozisyon": poz, "kalan": kalan, "yapildi": True}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--evet", action="store_true")
    arg = a.parse_args()
    env_yukle(KOK)
    cfg = copy.deepcopy(ayarlar.yukle())
    br = Broker(cfg)
    s = durdur(br, arg.evet)
    if s["yapildi"]:
        kalan = s["kalan"]
        telegram.gonder("🛑 <b>ACİL DURDUR çalıştı.</b>\n"
                        f"{s['emir']} açık emir iptal edildi, {len(s['pozisyon'])} pozisyon kapatıldı.\n"
                        + (f"⚠️ Kapanmayan: {', '.join(kalan)}\n" if kalan else "")
                        + "Yeni işlem açılmayacak (durdur.txt). Yeniden başlatmak için Claude'a haber ver.")
        sys.exit(1 if kalan else 0)


if __name__ == "__main__":
    main()
