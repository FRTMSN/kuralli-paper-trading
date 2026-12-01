"""Telegram botunu kontrol eder: .env'deki TELEGRAM_TOKEN ile sohbet kimliğini (chat id) bulur,
.env'ye yazar ve deneme mesajı gönderir. Token ekrana YAZILMAZ."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

KOK = Path(__file__).resolve().parent.parent
ENV = KOK / ".env"


def oku() -> dict:
    d = {}
    for s in ENV.read_text(encoding="utf-8").splitlines():
        if "=" in s and not s.strip().startswith("#"):
            k, v = s.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def yaz(anahtar, deger):
    satirlar = ENV.read_text(encoding="utf-8").splitlines()
    satirlar = [s for s in satirlar if not s.startswith(anahtar + "=")] + [f"{anahtar}={deger}"]
    ENV.write_text("\n".join(satirlar) + "\n", encoding="utf-8")


def main():
    token = oku().get("TELEGRAM_TOKEN", "")
    if not token or "BURAYA" in token:
        sys.exit("HATA: .env dosyasında TELEGRAM_TOKEN yok.")
    r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=20)
    if not r.ok:
        sys.exit("HATA: Token geçersiz görünüyor (BotFather'dan aldığın token'ı kontrol et).")
    print("Bot bulundu:", r.json()["result"]["username"])
    u = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json().get("result", [])
    chat = next((x["message"]["chat"]["id"] for x in reversed(u) if "message" in x), None)
    if chat is None:
        sys.exit("HATA: Bota henüz mesaj yazılmamış. Telegram'da botunu aç, 'merhaba' yaz ve tekrar dene.")
    yaz("TELEGRAM_CHAT_ID", str(chat))
    os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"] = token, str(chat)
    sys.path.insert(0, str(KOK))
    from trader import telegram
    ok = telegram.gonder("✅ Kurulum testi: Paper trading sistemi bu sohbete rapor gönderebiliyor.")
    print("Deneme mesajı gönderildi." if ok else "HATA: mesaj gönderilemedi.")


if __name__ == "__main__":
    main()
