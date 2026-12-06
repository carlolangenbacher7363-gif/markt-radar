# =====================================================================
#  TELEGRAM EINRICHTEN – einmal ausführen:  python telegram_einrichten.py
#
#  Das Programm fragt nach deinem Bot-Token, findet deine Chat-ID
#  automatisch und speichert beides in der Datei .env.
#  Deine Schlüssel bleiben nur auf deinem Computer.
# =====================================================================
import sys
import time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")
ENV_DATEI = Path(__file__).parent / ".env"


def env_wert_setzen(name, wert):
    """Schreibt NAME=wert in die .env-Datei (ersetzt einen alten Wert)."""
    zeilen = ENV_DATEI.read_text(encoding="utf-8").splitlines() if ENV_DATEI.exists() else []
    zeilen = [z for z in zeilen if not z.startswith(name + "=")]
    zeilen.append(f"{name}={wert}")
    ENV_DATEI.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


print("""
So bekommst du einen Telegram-Bot (2 Minuten):
  1. Öffne Telegram und suche nach  @BotFather  (blauer Haken).
  2. Schreibe ihm:  /newbot
  3. Gib einen Namen ein (z. B. "Mein Markt-Radar") und danach einen
     Benutzernamen, der auf "bot" endet (z. B. "carlo_marktradar_bot").
  4. BotFather schickt dir einen Token, der so aussieht:
     1234567890:AAE...lange Zeichenkette...
""")
token = input("Füge hier den Token ein und drücke Enter: ").strip()

antwort = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=20)
if not antwort.ok:
    print("❌ Der Token funktioniert nicht. Bitte genau kopieren und nochmal versuchen.")
    sys.exit(1)
bot_name = antwort.json()["result"]["username"]
print(f"✅ Token passt! Dein Bot heißt @{bot_name}")

print(f"\nJetzt öffne in Telegram den Chat mit @{bot_name}, drücke START und schreibe \"hallo\".")
print("Ich warte bis zu 2 Minuten auf deine Nachricht ...")

chat_id = None
for _ in range(40):
    updates = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json()
    for u in updates.get("result", []):
        nachricht = u.get("message") or {}
        if "chat" in nachricht:
            chat_id = nachricht["chat"]["id"]
    if chat_id:
        break
    time.sleep(3)

if not chat_id:
    print("❌ Keine Nachricht angekommen. Starte das Programm einfach nochmal.")
    sys.exit(1)

env_wert_setzen("TELEGRAM_BOT_TOKEN", token)
env_wert_setzen("TELEGRAM_CHAT_ID", str(chat_id))
requests.post(
    f"https://api.telegram.org/bot{token}/sendMessage",
    data={"chat_id": chat_id, "text": "✅ Markt-Radar ist verbunden! Ab jetzt bekommst du hier deine Alarme."},
    timeout=20,
)
print("✅ Fertig! Du solltest jetzt eine Testnachricht in Telegram haben.")
print("   Token und Chat-ID sind in der Datei .env gespeichert.")
