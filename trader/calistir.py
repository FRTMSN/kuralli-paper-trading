"""Komut satırı: python -m trader.calistir <sabah|ogleden_sonra|erken_kapanis|aksam|ilk5_doldur> [--kuru] [--tarih YYYY-MM-DD]

Hata olursa: olaylar.csv'ye yazılır, Telegram'a "İŞ BAŞARISIZ" mesajı gider, çıkış kodu 1 olur
(GitHub Actions da işi kırmızı gösterir).
"""
from __future__ import annotations

import argparse
import copy
import sys
import traceback
from datetime import date

from . import ayarlar, telegram
from .ayarlar import KOK
from .broker import env_yukle


def main():
    a = argparse.ArgumentParser()
    a.add_argument("is_adi", choices=["sabah", "ogleden_sonra", "erken_kapanis", "aksam", "ilk5_doldur"])
    a.add_argument("--kuru", action="store_true", help="emir göndermeden çalıştır (dry-run)")
    a.add_argument("--tarih", help="kuru modda sinyal günü (YYYY-MM-DD)")
    arg = a.parse_args()
    env_yukle(KOK)
    cfg = copy.deepcopy(ayarlar.yukle())
    if cfg["mode"] == "live":
        cfg["risk"]["islem_basina_risk"] = cfg["risk"]["canli_ilk_ay_risk"]
    from .isler import Isler
    i = None
    try:
        tarih = date.fromisoformat(arg.tarih) if arg.tarih else None
        i = Isler(cfg, kuru=arg.kuru, tarih=tarih)
        if arg.is_adi == "aksam":
            i.aksam(tarih)
        else:
            getattr(i, arg.is_adi)()
    except Exception as e:  # noqa: BLE001
        iz = traceback.format_exc()
        print(iz, flush=True)
        if i is not None:
            try:   # o ana kadar verilen emirler kaybolmasın: defteri kaydet (yedek iş aynı emri tekrar vermesin)
                i.defter.kaydet()
            except Exception:  # noqa: BLE001
                pass
        try:
            from .defter import Defter
            Defter(KOK / ("kuru" if arg.kuru else "data"), cfg).olay(date.today().isoformat(), "", "HATA",
                                                                    f"{arg.is_adi}: {type(e).__name__}: {e}")
        except Exception:  # noqa: BLE001
            pass
        telegram.gonder(f"❌ <b>İŞ BAŞARISIZ: {arg.is_adi}</b>\n{type(e).__name__}: {str(e)[:300]}\n"
                        "Açık pozisyonların stopları Alpaca sunucusunda duruyor. Ayrıntı: GitHub → Actions.", arg.kuru)
        sys.exit(1)


if __name__ == "__main__":
    main()
