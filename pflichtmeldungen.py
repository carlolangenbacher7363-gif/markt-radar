# =====================================================================
#  PFLICHTMELDUNGEN – füllt die Lücken bei deutschen Aktien
#
#  Yahoo liefert für DAX-Werte keine einzelnen Analysten-Änderungen und
#  keine Insider-Geschäfte. Diese Infos sind in Deutschland aber öffentlich:
#   - Analysten:  dpa-AFX-Schlagzeilen, immer gleich aufgebaut, z. B.
#                 "Jefferies hebt Ziel für SAP auf 260 Euro - 'Buy'"
#   - Insider:    Pflichtmeldung "EQS-DD" (Directors' Dealings), z. B.
#                 "EQS-DD: Rheinmetall AG: Armin Papperger, Kauf"
#   - Großanleger: Pflichtmeldung "EQS-PVR" (Stimmrechtsmitteilung)
#  Wir suchen die Schlagzeilen kostenlos über Google News und lesen nur
#  Überschriften aus, die genau diesem Muster folgen. Alles andere
#  (Meinungsartikel, "Prognosen") wird ignoriert.
# =====================================================================
import re
import time
from datetime import date, datetime

import feedparser
import requests

GOOGLE_DE = "https://news.google.com/rss/search?hl=de&gl=DE&ceid=DE:de&q="
KOPFZEILEN = {"User-Agent": "Mozilla/5.0 (MarktRadar; privates Info-Tool)"}

# Rechtsform-Endungen, die beim Namensvergleich nicht zählen
_RECHTSFORMEN = re.compile(
    r"\b(aktiengesellschaft|ag|se|kgaa|co\.?|&|gmbh|n\.?v\.?|plc|inc\.?|s\.?a\.?|\(deutsch\)|\(english\)|vz|st|n)\b",
    re.IGNORECASE)


def _name_normal(name):
    name = _RECHTSFORMEN.sub(" ", name.replace("’", "'"))
    return " ".join(name.lower().replace("-aktie", "").split())


def kurzname(name):
    """'SIEMENS AG N' -> 'Siemens', 'Rheinmetall AG' -> 'Rheinmetall', 'SAP SE' -> 'SAP'."""
    name = re.sub(r"^The\s+|\b(Corporation|Corp\.?|Incorporated|Holdings?|Limited|Ltd\.?|Company|Class [A-C])(?!\w)", " ",
                  name.replace(",", " "), flags=re.IGNORECASE)
    teile = _RECHTSFORMEN.sub(" ", name).split()
    if not teile:
        return name
    # Großbuchstaben-Namen lesbar machen, kurze Abkürzungen (SAP, BMW) bleiben
    return " ".join(t if len(t) <= 4 else t.capitalize() if t.isupper() else t for t in teile)


def _schlagzeilen(suche, tage=60):
    """Holt Überschriften von Google News: [(titel, link, datum), ...]."""
    url = GOOGLE_DE + requests.utils.quote(f"{suche} when:{tage}d")
    try:
        antwort = requests.get(url, headers=KOPFZEILEN, timeout=15)
        antwort.raise_for_status()
    except Exception:
        return []
    ergebnis = []
    for e in feedparser.parse(antwort.content).entries:
        titel = " ".join(e.get("title", "").split())
        verlag = e.get("source", {}).get("title", "")
        if verlag and titel.endswith(" - " + verlag):
            titel = titel[: -len(verlag) - 3]
        zeit = e.get("published_parsed")
        datum = date(*zeit[:3]) if zeit else date.today()
        ergebnis.append((titel, e.get("link", ""), datum))
    return ergebnis


def _saeubern(titel):
    titel = titel.replace("’", "'").replace("‘", "'")
    titel = re.sub(r"^(ANALYSE-FLASH|ROUNDUP|dpa-AFX)[^:]*:\s*", "", titel)
    titel = re.sub(r"\s+Von dpa-AFX.*$", "", titel)
    return titel.strip()


# ---------------------------------------------------------------------
#  Analysten (dpa-AFX)
# ---------------------------------------------------------------------
_BANK = r"(?P<bank>[A-Z][\w.&' -]{1,40}?)"
_ZIEL = r"(?P<ziel>\d[\d.,]*) (?P<waehrung>Euro|Dollar|US-Dollar|Franken|Pfund|Pence|Kronen)"
_MUSTER_ZIEL = re.compile(  # "Jefferies hebt Ziel für SAP auf 260 Euro - 'Buy'"
    _BANK + r" (?P<aktion>hebt|senkt|kappt) (?:Ziel|Kursziel|fairen Wert) für (?P<firma>.+?) auf "
    + _ZIEL + r" - '(?P<rating>[^']+)'")
_MUSTER_RATING = re.compile(  # "Barclays belässt SAP auf 'Overweight' - Ziel 250 Euro"
    _BANK + r" (?P<aktion>belässt|hebt|senkt|stuft|startet|nimmt) (?P<firma>.+?) (?:auf|mit) '(?P<rating>[^']+)'"
    r"(?: (?P<richtung>hoch|ab|auf|wieder auf))?(?: - (?:Ziel|fairer Wert)(?: auf)? " + _ZIEL + ")?")

_ART = {"hebt": "Kursziel ↑", "senkt": "Kursziel ↓", "kappt": "Kursziel ↓"}


def _zahl(text):
    return float(text.replace(".", "").replace(",", "."))


def analysten(name, tage=60):
    """Analysten-Änderungen zu einer Firma. Gleiches Format wie aktien._analysten_aenderungen."""
    ziel_name = _name_normal(name)
    gesehen, ergebnis = set(), []
    zeilen = _schlagzeilen(f'"Ziel für {name}"', tage) + _schlagzeilen(f'"{name} auf" Ziel', tage)
    for titel, link, datum in zeilen:
        t = _saeubern(titel)
        m = _MUSTER_ZIEL.match(t)
        if m:
            art = _ART[m["aktion"]]
        else:
            m = _MUSTER_RATING.match(t)
            if not m:
                continue
            aktion, richtung = m["aktion"], m["richtung"] or ""
            if aktion == "hebt" or (aktion == "stuft" and richtung == "hoch"):
                art = "⬆ Hochstufung"
            elif aktion == "senkt" or (aktion == "stuft" and richtung == "ab"):
                art = "⬇ Herabstufung"
            elif aktion in ("startet", "nimmt"):
                art = "Neu bewertet"
            else:
                art = "bestätigt"
        if _name_normal(m["firma"]) != ziel_name:
            continue  # z. B. "Siemens Energy", wenn wir "Siemens" suchen
        ziel = _zahl(m["ziel"]) if m["ziel"] else 0
        schluessel = (m["bank"].lower(), m["rating"].lower(), ziel, art)
        if schluessel in gesehen:
            continue  # dieselbe Meldung bei mehreren Verlagen
        gesehen.add(schluessel)
        ergebnis.append({
            "datum": datum, "firma": m["bank"].strip(), "art": art, "von": "", "nach": m["rating"],
            "ziel_alt": 0, "ziel_neu": ziel, "waehrung": m["waehrung"] or "", "link": link,
        })
    return sorted(ergebnis, key=lambda x: x["datum"], reverse=True)


# ---------------------------------------------------------------------
#  Insider (Directors' Dealings) und Stimmrechtsmitteilungen
# ---------------------------------------------------------------------
_MUSTER_DD = re.compile(r"^EQS-DD: (?P<firma>[^:]+): (?P<person>[^,:]+)[,:] (?P<art>.+)$")
_MUSTER_PVR = re.compile(r"^EQS-PVR: (?P<firma>[^:]+): (?P<text>.+)$")


def _dd_art(text):
    """Macht aus dem Meldungstext eine kurze Art: Kauf, Verkauf, Zuteilung ..."""
    t = text.lower()
    verkauf = "verkauf" in t or "sale" in t or "sell" in t
    if "program" in t or "steuer" in t or "tax" in t:  # deckt auch "Programm" ab
        return "Verkauf für Steuern (Aktienprogramm)" if verkauf else "Zuteilung (Aktienprogramm)"
    if "erhalt" in t or "übertragung" in t or "zuteilung" in t or "grant" in t:
        return "Zuteilung (Aktienprogramm)"
    if verkauf:
        return "Verkauf"
    if "kauf" in t or "purchase" in t:
        return "Kauf"
    return text[:60]


def _passt(firma, name):
    return _name_normal(firma).startswith(_name_normal(name)) and \
        _name_normal(firma).split()[: len(_name_normal(name).split()) + 1] in (
            _name_normal(name).split(), _name_normal(name).split() + ["aktiengesellschaft"])


def insider(name, tage=90):
    """Insider-Geschäfte von Vorständen/Aufsichtsräten: [{datum, person, art, link}, ...]."""
    ergebnis, gesehen = [], set()
    for titel, link, datum in _schlagzeilen(f'"EQS-DD" "{name}"', tage):
        m = _MUSTER_DD.match(_saeubern(titel))
        if not m or not _passt(m["firma"], name):
            continue
        art = _dd_art(m["art"])
        schluessel = (m["person"].lower(), art, datum)
        if schluessel in gesehen:
            continue
        gesehen.add(schluessel)
        ergebnis.append({"datum": datum, "person": m["person"].strip(), "art": art, "link": link})
    return sorted(ergebnis, key=lambda x: x["datum"], reverse=True)


def stimmrechte(name, tage=180):
    """Stimmrechtsmitteilungen (Großanleger über/unter 3 %, 5 %, 10 % ...): [{datum, link}, ...]."""
    ergebnis, tage_gesehen = [], set()
    for titel, link, datum in _schlagzeilen(f'"EQS-PVR" "{name}"', tage):
        m = _MUSTER_PVR.match(_saeubern(titel))
        if not m or not _passt(m["firma"], name) or datum in tage_gesehen:
            continue
        tage_gesehen.add(datum)
        ergebnis.append({"datum": datum, "link": link})
    return sorted(ergebnis, key=lambda x: x["datum"], reverse=True)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    for n in sys.argv[1:] or ["SAP", "Siemens", "Rheinmetall", "Allianz"]:
        start = time.time()
        print(f"=== {n}")
        for x in analysten(n):
            print(f"  {x['datum']:%d.%m.} {x['firma']}: {x['art']} '{x['nach']}' Ziel {x['ziel_neu']:g} {x['waehrung']}")
        for x in insider(n):
            print(f"  INSIDER {x['datum']:%d.%m.} {x['person']}: {x['art']}")
        for x in stimmrechte(n):
            print(f"  STIMMRECHTE {x['datum']:%d.%m.}")
        print(f"  ({time.time() - start:.1f} s)")
