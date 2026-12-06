# =====================================================================
#  ARCHIV – merkt sich jede an Telegram gesendete Nachricht, damit du sie
#  auf der Plattform (app.py) nachlesen kannst.
#
#  Das GitHub-Projekt ist öffentlich. Deshalb wird das Archiv VERSCHLÜSSELT
#  gespeichert (Datei daten/archiv.enc im Zweig "daten"). Nur wer den
#  Schlüssel ARCHIV_SCHLUESSEL kennt (GitHub-Secret + Streamlit-Secret),
#  kann es lesen.
# =====================================================================
import hashlib
import json
import os
import time
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

ORDNER = Path(__file__).parent / "daten"
DATEI = ORDNER / "archiv.enc"
MAX_EINTRAEGE = 3000  # reicht für mehrere Jahre (ca. 1 Bericht + wenige Alarme pro Tag)


def _schluessel():
    wert = os.getenv("ARCHIV_SCHLUESSEL", "").strip()
    return wert.encode() if wert else None


def ist_aktiv():
    """Archiv nur, wenn ein Schlüssel da ist und der Ordner daten/ existiert (bei GitHub ausgecheckt)."""
    return bool(_schluessel()) and ORDNER.is_dir()


def entschluesseln(inhalt, schluessel):
    """Bytes -> {"watchlist": [...], "eintraege": [...]}"""
    try:
        roh = Fernet(schluessel if isinstance(schluessel, bytes) else schluessel.encode()).decrypt(inhalt)
    except (InvalidToken, ValueError):
        raise ValueError("Archiv-Schlüssel passt nicht")
    return json.loads(roh.decode("utf-8"))


def _laden():
    if not DATEI.exists():
        return {"watchlist": [], "eintraege": []}
    return entschluesseln(DATEI.read_bytes(), _schluessel())


def _speichern(daten):
    daten["eintraege"] = daten["eintraege"][-MAX_EINTRAEGE:]
    roh = json.dumps(daten, ensure_ascii=False).encode("utf-8")
    DATEI.write_bytes(Fernet(_schluessel()).encrypt(roh))


def merken(art, titel, html_text):
    """Eine gesendete Nachricht ins Archiv schreiben. art: 'alarm', 'index' oder 'bericht'.
    Ein Fehler hier darf nie den Radar stoppen – deshalb alles in try."""
    if not ist_aktiv():
        return
    try:
        daten = _laden()
        jetzt = time.time()
        kennung = hashlib.sha1(f"{art}|{titel}|{int(jetzt // 60)}".encode()).hexdigest()[:12]
        if any(e["id"] == kennung for e in daten["eintraege"]):
            return
        daten["eintraege"].append({"id": kennung, "zeit": jetzt, "art": art, "titel": titel, "html": html_text})
        _speichern(daten)
    except Exception as fehler:
        print(f"  ! Archiv: {fehler.__class__.__name__}")


def einstellungen_lesen():
    """Die in der App geänderten (und in Telegram bestätigten) Einstellungen oder None."""
    if not ist_aktiv():
        return None
    try:
        return _laden().get("einstellungen")
    except Exception as fehler:
        print(f"  ! Archiv: {fehler.__class__.__name__}")
        return None


def einstellungen_speichern(einstellungen):
    """Speichert Watchlist und Kursalarme. Gibt True zurück, wenn es geklappt hat."""
    if not ist_aktiv():
        return False
    try:
        daten = _laden()
        daten["einstellungen"] = einstellungen
        daten["watchlist"] = einstellungen.get("watchlist", daten.get("watchlist", []))
        _speichern(daten)
        return True
    except Exception as fehler:
        print(f"  ! Archiv: {fehler.__class__.__name__}")
        return False


def watchlist_merken(watchlist):
    """Die Watchlist steht mit im verschlüsselten Archiv, damit die Plattform sie kennt.
    Die Datei wird nur neu geschrieben, wenn sich etwas geändert hat."""
    if not ist_aktiv():
        return
    try:
        daten = _laden()
        neu = [list(x) for x in watchlist]
        if daten.get("watchlist") != neu:
            daten["watchlist"] = neu
            _speichern(daten)
    except Exception as fehler:
        print(f"  ! Archiv: {fehler.__class__.__name__}")
