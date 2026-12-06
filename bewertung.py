# =====================================================================
#  BEWERTUNG: Wie wichtig ist eine Meldung? Und ist sie ein Duplikat?
#
#  Punkte gibt es für:
#   - wichtige Stichwörter (Zinsentscheid, Gewinnwarnung, Zölle ...)
#   - große Firmen und Firmen aus deiner Watchlist
#   - offizielle Quellen (Fed, EZB, Ad-hoc-Pflichtmitteilungen)
#   - mehrere Verlage, die über dasselbe Ereignis berichten
#  Abzug gibt es für Ratgeber-, Meinungs- und Podcast-Artikel.
# =====================================================================
import os
import re
from pathlib import Path

import archiv
import einstellungen

WATCHLIST_DATEI = Path(__file__).parent / "watchlist.txt"
WATCHLIST_BEISPIEL = Path(__file__).parent / "watchlist.beispiel.txt"


# ---------------------------------------------------------------------
#  Watchlist lesen
# ---------------------------------------------------------------------
def _watchlist_text():
    """Woher kommt die Watchlist?
    1. Bei GitHub: aus dem geheimen Wert WATCHLIST (damit sie niemand sieht)
    2. Auf deinem PC: aus watchlist.txt
    3. Sonst: aus watchlist.beispiel.txt"""
    if os.getenv("WATCHLIST", "").strip():
        return os.getenv("WATCHLIST")
    if WATCHLIST_DATEI.exists():
        return WATCHLIST_DATEI.read_text(encoding="utf-8")
    return WATCHLIST_BEISPIEL.read_text(encoding="utf-8")


def watchlist_laden():
    """Gibt die Watchlist als Liste wie [("NVDA", "Nvidia"), ...] zurück.
    Wurde sie in der App geändert (und in Telegram bestätigt), gilt diese Version."""
    geaendert = archiv.einstellungen_lesen()
    if geaendert and geaendert.get("watchlist"):
        return [tuple(x) for x in geaendert["watchlist"]]
    eintraege = []
    for zeile in _watchlist_text().splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        if "|" in zeile:
            kuerzel, name = [teil.strip() for teil in zeile.split("|", 1)]
        else:
            kuerzel, name = zeile, zeile
        eintraege.append((kuerzel, name))
    return eintraege


# ---------------------------------------------------------------------
#  Suchmuster vorbereiten (einmal beim Start, damit es schnell geht)
# ---------------------------------------------------------------------
def _wortanfang(wort):
    # Passt, wenn das Wort am Anfang eines Wortes steht ("zinsentscheid" -> "Zinsentscheidung")
    return re.compile(r"(?<!\w)" + re.escape(wort), re.IGNORECASE)


def _ganzes_wort(wort):
    # Passt nur auf das ganze Wort ("SAP" ja, "Sapphire" nein)
    return re.compile(r"(?<!\w)" + re.escape(wort) + r"(?!\w)", re.IGNORECASE)


_GRUPPEN = {
    gruppe: (punkte, [_wortanfang(w) for w in woerter])
    for gruppe, (punkte, woerter) in einstellungen.STICHWORT_GRUPPEN.items()
}
_MINUS_PUNKTE, _MINUS = einstellungen.MINUS_WOERTER[0], [_wortanfang(w) for w in einstellungen.MINUS_WOERTER[1]]
_FIRMEN = [(name, _ganzes_wort(name)) for name in einstellungen.GROSSE_FIRMEN]


def _watchlist_muster():
    return [(name, _ganzes_wort(name)) for _, name in watchlist_laden()]


# ---------------------------------------------------------------------
#  Punkte für eine einzelne Meldung (ohne "mehrere Quellen")
# ---------------------------------------------------------------------
def grundpunkte(meldung, watchlist_muster=None):
    """Gibt (punkte, gruende) zurück. 'gruende' ist eine lesbare Liste."""
    titel = meldung["titel"]
    punkte = 0.0
    gruende = []

    for gruppe, (wert, muster) in _GRUPPEN.items():
        if any(m.search(titel) for m in muster):
            punkte += wert
            gruende.append(f"{gruppe} +{wert}")

    if any(m.search(titel) for m in _MINUS):
        punkte += _MINUS_PUNKTE
        gruende.append(f"Lesestoff {_MINUS_PUNKTE}")
    elif titel.rstrip().endswith("?"):
        # Überschriften als Frage sind fast immer Spekulation, keine Meldung
        punkte -= 3
        gruende.append("Frage-Überschrift -3")

    for name, muster in (watchlist_muster or []):
        if muster.search(titel):
            punkte += einstellungen.WATCHLIST_BONUS
            gruende.append(f"Watchlist {name} +{einstellungen.WATCHLIST_BONUS}")
            break
    else:
        for name, muster in _FIRMEN:
            if muster.search(titel):
                punkte += einstellungen.GROSSE_FIRMEN_BONUS
                gruende.append(f"Großfirma {name} +{einstellungen.GROSSE_FIRMEN_BONUS}")
                break

    # Offizielle Quellen zählen nur, wenn auch ein Stichwort gepasst hat.
    # (Sonst würde jede Rede eines EZB-Mitglieds einen Bonus bekommen.)
    if meldung.get("offiziell") and punkte > 0:
        punkte += einstellungen.OFFIZIELL_BONUS
        gruende.append(f"offizielle Quelle +{einstellungen.OFFIZIELL_BONUS}")

    return punkte, gruende


def ist_serioes(verlag):
    """True, wenn der Verlag auf der Liste der seriösen Quellen steht."""
    verlag = verlag.lower()
    return any(name.lower() in verlag for name in einstellungen.SERIOESE_QUELLEN)


def bonus_mehrere_quellen(anzahl_serioese):
    """Je mehr verschiedene SERIÖSE Verlage berichten, desto wichtiger (mit Obergrenze)."""
    bonus = (anzahl_serioese - 1) * einstellungen.PUNKTE_PRO_WEITERER_QUELLE
    return min(max(bonus, 0), einstellungen.MAX_PUNKTE_MEHRERE_QUELLEN)


def bonus_breite(anzahl_alle):
    """Berichten sehr viele Medien gleichzeitig (egal welche), ist es ein großes Thema."""
    bonus = 0
    for schwelle, punkte in einstellungen.BREITE_BONUS:
        if anzahl_alle >= schwelle:
            bonus = punkte
    return bonus


def stufe(punkte, hat_serioese_quelle=True):
    if punkte >= einstellungen.PUNKTE_FUER_ALARM:
        ergebnis = 3
    elif punkte >= einstellungen.PUNKTE_FUER_BERICHT:
        ergebnis = 2
    else:
        ergebnis = 1
    # Hat bisher KEINE seriöse oder offizielle Quelle berichtet, rutscht die
    # Meldung eine Stufe tiefer. Sobald z. B. Reuters nachzieht, steigt sie wieder.
    if not hat_serioese_quelle:
        ergebnis = max(ergebnis - 1, 1)
    return ergebnis


# ---------------------------------------------------------------------
#  Duplikate erkennen: Sind zwei Überschriften dasselbe Ereignis?
# ---------------------------------------------------------------------
_FUELLWOERTER = set("""
der die das den dem des ein eine einer eines einem und oder aber mit für von vom zum zur auf aus bei nach
über unter wegen gegen nicht noch auch nur sich sind wird werden wurde hat haben ist war wie was wer
the and for with from that this into over after amid about says said will would could its their his her
are was were has have had not new more than as at by of on in to is it be an a
""".split())


def _kernwoerter(titel):
    woerter = re.findall(r"\w+", titel.lower())
    return {w for w in woerter if len(w) >= 3 and w not in _FUELLWOERTER and not w.isdigit()}


def gleiches_ereignis(titel_a, titel_b):
    """True, wenn beide Überschriften genug wichtige Wörter gemeinsam haben."""
    a, b = _kernwoerter(titel_a), _kernwoerter(titel_b)
    if not a or not b:
        return False
    gemeinsam = len(a & b)
    return gemeinsam >= 3 and gemeinsam / min(len(a), len(b)) >= 0.5
