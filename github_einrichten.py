# =====================================================================
#  GITHUB EINRICHTEN – einmal ausführen:  python github_einrichten.py
#
#  Voraussetzungen (siehe README):
#   - Telegram ist eingerichtet (python telegram_einrichten.py)
#   - GitHub CLI ist installiert und du bist angemeldet (gh auth login)
#
#  Das Programm:
#   1. lädt das Projekt als öffentliches GitHub-Projekt "markt-radar" hoch
#      (ohne .env, ohne Datenbank, ohne deine watchlist.txt)
#   2. speichert Telegram-Schlüssel und Watchlist als verschlüsselte "Secrets"
#   3. startet den ersten Lauf
#  Später einfach nochmal ausführen, um Änderungen hochzuladen.
# =====================================================================
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

sys.stdout.reconfigure(encoding="utf-8")
ORDNER = Path(__file__).parent
PROJEKTNAME = "markt-radar"


def befehl(*teile, eingabe=None, pruefen=True):
    """Führt einen Befehl aus und gibt die Ausgabe zurück."""
    ergebnis = subprocess.run(teile, cwd=ORDNER, input=eingabe, capture_output=True, text=True, encoding="utf-8")
    if pruefen and ergebnis.returncode != 0:
        print(f"❌ Fehler bei: {' '.join(teile[:3])}\n{ergebnis.stderr.strip()}")
        sys.exit(1)
    return ergebnis


# --- Prüfen, ob alles bereit ist ---
try:
    befehl("gh", "--version")
except FileNotFoundError:
    print("❌ GitHub CLI fehlt. Installieren mit:  winget install --id GitHub.cli -e")
    print("   Danach ein NEUES Terminal öffnen und:  gh auth login")
    sys.exit(1)
if befehl("gh", "auth", "status", pruefen=False).returncode != 0:
    print("❌ Du bist noch nicht bei GitHub angemeldet. Bitte zuerst:  gh auth login")
    sys.exit(1)

geheim = dotenv_values(ORDNER / ".env")
if not geheim.get("TELEGRAM_BOT_TOKEN") or not geheim.get("TELEGRAM_CHAT_ID"):
    print("❌ Telegram ist noch nicht eingerichtet. Bitte zuerst:  python telegram_einrichten.py")
    sys.exit(1)

login = befehl("gh", "api", "user", "--jq", ".login").stdout.strip()
nutzer_id = befehl("gh", "api", "user", "--jq", ".id").stdout.strip()
print(f"✅ Angemeldet bei GitHub als {login}")

# --- 1. Projekt hochladen ---
if not (ORDNER / ".git").exists():
    befehl("git", "init", "-b", "main")
# Für Einträge (Commits) die private GitHub-Adresse benutzen, nicht deine echte E-Mail
befehl("git", "config", "user.name", login)
befehl("git", "config", "user.email", f"{nutzer_id}+{login}@users.noreply.github.com")
befehl("git", "add", "-A")
if befehl("git", "status", "--porcelain").stdout.strip():
    befehl("git", "commit", "-m", "Markt-Radar aktualisiert\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")

if befehl("git", "remote", pruefen=False).stdout.strip():
    befehl("git", "push")
    print("✅ Änderungen hochgeladen")
else:
    befehl("gh", "repo", "create", PROJEKTNAME, "--public", "--source", ".", "--push",
           "--description", "Persönlicher Markt-Radar: Nachrichten-Alarm und Tagesbericht per Telegram")
    print(f"✅ Projekt erstellt: https://github.com/{login}/{PROJEKTNAME}")

# --- 2. Geheime Werte speichern (werden verschlüsselt, niemand kann sie lesen) ---
befehl("gh", "secret", "set", "TELEGRAM_BOT_TOKEN", eingabe=geheim["TELEGRAM_BOT_TOKEN"])
befehl("gh", "secret", "set", "TELEGRAM_CHAT_ID", eingabe=geheim["TELEGRAM_CHAT_ID"])
watchlist = ORDNER / "watchlist.txt"
if watchlist.exists():
    befehl("gh", "secret", "set", "WATCHLIST", eingabe=watchlist.read_text(encoding="utf-8"))
print("✅ Telegram-Schlüssel und Watchlist sicher hinterlegt")

# --- 3. Ersten Lauf starten ---
befehl("gh", "workflow", "enable", "radar.yml", pruefen=False)
befehl("gh", "workflow", "enable", "wachhalten.yml", pruefen=False)
befehl("gh", "workflow", "run", "radar.yml")
print(f"""
🎉 Fertig! Der Markt-Radar läuft jetzt alle 5 Minuten bei GitHub – auch wenn dein PC aus ist.
   Der erste Lauf liest nur ein (keine Alarme). Danach kommen Alarme und Mo–Fr um 07:30 der Bericht.
   Läufe ansehen: https://github.com/{login}/{PROJEKTNAME}/actions

   WICHTIG: Lass radar.py / starten.bat auf deinem PC jetzt NICHT mehr laufen,
   sonst bekommst du jede Meldung doppelt.
""")
