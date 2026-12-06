# =====================================================================
#  QUELLEN: holt die Nachrichten aus allen RSS-Feeds.
#  RSS ist ein einfaches, kostenloses Format, in dem Nachrichtenseiten
#  ihre neuesten Überschriften anbieten.
# =====================================================================
import calendar
import time
from concurrent.futures import ThreadPoolExecutor

import feedparser
import requests

import einstellungen

# So stellt sich unser Programm bei den Webseiten vor.
KOPFZEILEN = {"User-Agent": "Mozilla/5.0 (MarktRadar; privates Info-Tool)"}


def _verlag(quelle, eintrag):
    """Wer hat die Meldung geschrieben? Bei Google News steht der echte Verlag dabei."""
    if quelle.get("offiziell"):
        return quelle["name"]  # "Fed", "EZB", "Ad-hoc" – damit die Herkunft klar bleibt
    if "news.google.com" in quelle["url"]:
        verlag = eintrag.get("source", {}).get("title")
        if verlag:
            return verlag
    # "CNBC Markets" -> "CNBC", damit derselbe Verlag nicht doppelt zählt
    return quelle["name"].split()[0]


def _titel_saeubern(titel, verlag):
    """Google News hängt ' - Verlag' an die Überschrift. Das schneiden wir ab."""
    titel = " ".join(titel.split())  # doppelte Leerzeichen/Zeilenumbrüche weg
    endung = " - " + verlag
    if titel.endswith(endung):
        titel = titel[: -len(endung)]
    return titel


def _zeit(eintrag):
    """Veröffentlichungszeit als Zahl (Sekunden seit 1970, Weltzeit UTC)."""
    for feld in ("published_parsed", "updated_parsed"):
        wert = eintrag.get(feld)
        if wert:
            return calendar.timegm(wert)
    return time.time()  # keine Zeit angegeben -> "jetzt"


def eine_quelle_abrufen(quelle):
    """Lädt einen Feed und gibt eine Liste von Meldungen (Dictionaries) zurück."""
    try:
        antwort = requests.get(quelle["url"], headers=KOPFZEILEN, timeout=20)
        antwort.raise_for_status()
    except Exception as fehler:
        print(f"  ! {quelle['name']} nicht erreichbar: {fehler.__class__.__name__}")
        return []

    feed = feedparser.parse(antwort.content)
    meldungen = []
    for e in feed.entries:
        if not e.get("title"):
            continue
        verlag = _verlag(quelle, e)
        if any(b.lower() in verlag.lower() for b in einstellungen.BLOCKIERTE_QUELLEN):
            continue  # Clickbait-Quelle -> überspringen
        meldungen.append({
            "id": e.get("link") or e.get("id") or e.title,
            "titel": _titel_saeubern(e.title, verlag),
            "link": e.get("link", ""),
            "quelle": verlag,
            "feed": quelle["name"],
            "offiziell": quelle.get("offiziell", False),
            "zeit": _zeit(e),
        })
    return meldungen


def alle_quellen_abrufen():
    """Ruft alle Feeds gleichzeitig ab (schneller) und gibt alle Meldungen zurück."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        ergebnisse = pool.map(eine_quelle_abrufen, einstellungen.QUELLEN)
    alle = []
    for liste in ergebnisse:
        alle.extend(liste)
    return alle
