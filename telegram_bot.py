# =====================================================================
#  TELEGRAM: schickt Nachrichten auf dein Handy.
#  Wenn noch kein Bot eingerichtet ist, wird die Nachricht nur im
#  Terminal angezeigt. So funktioniert alles auch ohne Telegram.
# =====================================================================
import html
import os

import requests
from dotenv import load_dotenv

load_dotenv()  # liest die Datei .env (dort stehen deine geheimen Schlüssel)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def ist_eingerichtet():
    return bool(TOKEN and CHAT_ID)


def text_sicher(text):
    """Macht Text sicher für Telegram (Zeichen wie < > & würden sonst stören)."""
    return html.escape(text, quote=False)


def senden_lang(abschnitte_html):
    """Schickt lange Texte in mehreren Nachrichten. Abschnitte werden nie mittendrin
    getrennt, solange einer allein unter 3.800 Zeichen bleibt."""
    paket = ""
    for abschnitt in abschnitte_html:
        if paket and len(paket) + len(abschnitt) + 2 > 3800:
            senden(paket)
            paket = ""
        paket = f"{paket}\n\n{abschnitt}" if paket else abschnitt
    if paket:
        senden(paket)


def senden(nachricht_html):
    """Schickt eine Nachricht. Gibt True zurück, wenn es geklappt hat."""
    if not ist_eingerichtet():
        return False
    try:
        antwort = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            data={
                "chat_id": CHAT_ID,
                "text": nachricht_html[:4000],  # Telegram erlaubt max. 4096 Zeichen
                "parse_mode": "HTML",
                "disable_web_page_preview": "true",
            },
            timeout=20,
        )
        if not antwort.ok:
            print(f"  ! Telegram-Fehler: {antwort.status_code} {antwort.text[:200]}")
        return antwort.ok
    except Exception as fehler:
        print(f"  ! Telegram nicht erreichbar: {fehler.__class__.__name__}")
        return False
