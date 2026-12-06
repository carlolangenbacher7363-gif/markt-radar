# =====================================================================
#  ÜBERSETZER – macht englische Überschriften deutsch
#
#  Nutzt den kostenlosen Google-Übersetzer (ohne Anmeldung). Es werden
#  nur Überschriften übertragen, keine persönlichen Daten.
#  Klappt die Übersetzung nicht, bleibt der englische Originaltext –
#  so geht nie eine Meldung verloren.
# =====================================================================
import re

import requests

# Erkennt deutsche Texte (Umlaute oder typische deutsche Wörter) – die werden nicht übersetzt
DEUTSCH = re.compile(r"[äöüß]|\b(der|das|und|nach|für|mit|wegen|nicht|sich|auf)\b", re.IGNORECASE)

_merker = {}  # schon übersetzte Texte (damit nichts doppelt angefragt wird)

# Typische Fehler der Maschinen-Übersetzung bei Börsen-Fachwörtern -> richtige Fachbegriffe
GLOSSAR = [
    (r"\bPreisziel(e|s|en)?\b", r"Kursziel\1"),
    (r"\bAnalystenanruf(e|en)?\b", "Analysten-Einschätzungen"),
    (r"\b(Gewinn|Ertrags|Einnahmen)aufruf(e|s)?\b", "Telefonkonferenz zu den Zahlen"),
    (r"\b(Gewinn|Ertrags)bericht(e|s)?\b", "Quartalszahlen"),
    (r"\bGewinnsaison\b", "Berichtssaison"),
    (r"\bLagerbestand\b(?= (steigt|fällt|springt|stürzt|legt|verliert))", "Aktie"),
    (r"\b(Die|die) Lager\b(?= (steigt|fällt|springt|stürzt|legt|verliert|klettert|rutscht))", r"\1 Aktie"),
    (r"\bLager (steigt|fällt|springt|stürzt|klettert|rutscht)\b", r"Aktie \1"),
    (r"\bAktienlager\b", "Aktien"),
    (r"\bAnleitung\b", "Prognose"),
    (r"\bLeitfaden\b", "Prognose"),
    (r"\bÜbergewicht(ung)?\b", "Übergewichten"),
    (r"\bUntergewicht(ung)?\b", "Untergewichten"),
    (r"\bGleichgewicht(ung)?\b", "Neutral gewichten"),
    (r"\bAufwertung(en)?\b(?= (auf|von|durch))", r"Hochstufung\1"),
    (r"\bAbwertung(en)?\b(?= (auf|von|durch))", r"Herabstufung\1"),
    (r"\bEinkaufsmanagerindex\b", "Einkaufsmanagerindex"),
    (r"\bFederal Reserve\b", "US-Notenbank Fed"),
    (r"\bFed-Stuhl\b", "Fed-Chef"),
    (r"\bFinanzministerium-Renditen\b", "Renditen der US-Staatsanleihen"),
    (r"\bSchatzrenditen\b", "Renditen der US-Staatsanleihen"),
    (r"\bBärenmarkt\b", "Bärenmarkt"),
    (r"\bKurs-Gewinn\b", "Kurs-Gewinn"),
]
_GLOSSAR = [(re.compile(muster), ersatz) for muster, ersatz in GLOSSAR]


def fachbegriffe(text):
    """Bessert typische Übersetzungsfehler aus ('Preisziel' -> 'Kursziel')."""
    for muster, ersatz in _GLOSSAR:
        text = muster.sub(ersatz, text)
    return text


def paket_uebersetzen(texte):
    """Übersetzt mehrere Texte in einer Anfrage. Bei Fehlern kommen die Originale zurück."""
    try:
        antwort = requests.post("https://translate.googleapis.com/translate_a/single",
                                params={"client": "gtx", "sl": "auto", "tl": "de", "dt": "t"},
                                data={"q": "\n".join(texte)}, timeout=15)
        antwort.raise_for_status()
        ergebnis = "".join(teil[0] for teil in antwort.json()[0] if teil and teil[0]).split("\n")
        if len(ergebnis) == len(texte):
            return [e.strip() or t for e, t in zip(ergebnis, texte)]
    except Exception:
        pass
    return list(texte)


def auf_deutsch(texte, paket_funktion=None):
    """Gibt für jeden Text (text_auf_deutsch, wurde_uebersetzt) zurück.
    Deutsche Texte bleiben unverändert. Zeilenumbrüche im Text werden zu Leerzeichen."""
    paket_funktion = paket_funktion or paket_uebersetzen
    texte = [" ".join((t or "").split()) for t in texte]
    offen = [t for t in dict.fromkeys(texte) if t and not DEUTSCH.search(t) and t not in _merker]
    for i in range(0, len(offen), 25):  # in Paketen, damit die Anfrage nicht zu groß wird
        paket = offen[i:i + 25]
        # nur echte Übersetzungen merken – ist der Dienst kurz weg, wird es beim nächsten Mal neu versucht
        _merker.update((o, fachbegriffe(u)) for o, u in zip(paket, paket_funktion(tuple(paket))) if u != o)
    return [(_merker.get(t, t), _merker.get(t, t) != t) for t in texte]


def ein_text(text):
    """Bequem für einen einzelnen Text."""
    return auf_deutsch([text])[0][0]
