"""Telegram bildirimleri. Token/chat id yoksa mesaj sadece ekrana yazılır."""
from __future__ import annotations

import os

import requests


def gonder(metin: str, kuru: bool = False) -> bool:
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if kuru or not token or not chat:
        print("---- TELEGRAM (gönderilmedi) ----\n" + metin + "\n---------------------------------", flush=True)
        return False
    for parca in [metin[i:i + 3900] for i in range(0, len(metin), 3900)]:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": parca, "parse_mode": "HTML",
                                "disable_web_page_preview": True}, timeout=20)
        if not r.ok:
            print("Telegram hatası:", r.status_code, flush=True)
            return False
    return True
