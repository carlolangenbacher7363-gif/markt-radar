# =====================================================================
#  MARKT: Prüft, ob DAX, S&P 500 oder Nasdaq heute stark schwanken.
#  Daten kommen kostenlos von Yahoo Finance (über die Bibliothek yfinance),
#  ca. 15 Minuten verzögert.
# =====================================================================
from datetime import datetime

import yfinance as yf

import einstellungen


def tagesbewegungen():
    """Gibt eine Liste zurück: (kürzel, name, prozent, datum) – nur für HEUTE gehandelte Indizes."""
    ergebnisse = []
    for kuerzel, name in einstellungen.INDIZES.items():
        try:
            daten = yf.Ticker(kuerzel).history(period="5d", interval="1d")
        except Exception as fehler:
            print(f"  ! Kurs für {name} nicht abrufbar: {fehler.__class__.__name__}")
            continue
        if len(daten) < 2:
            continue
        letzter_tag = daten.index[-1]
        # Nur melden, wenn der letzte Kurs von heute ist (nicht am Wochenende über Freitag)
        heute_dort = datetime.now(letzter_tag.tzinfo).date()
        if letzter_tag.date() != heute_dort:
            continue
        vorher = daten["Close"].iloc[-2]
        jetzt = daten["Close"].iloc[-1]
        prozent = (jetzt - vorher) / vorher * 100
        ergebnisse.append((kuerzel, name, prozent, letzter_tag.date().isoformat()))
    return ergebnisse


def letzter_handelstag():
    """Für den Morgenbericht: Schlusskurs und Veränderung des letzten Handelstags.
    Gibt eine Liste zurück: (name, schlusskurs, prozent, datum)."""
    ergebnisse = []
    for kuerzel, name in einstellungen.INDIZES.items():
        try:
            daten = yf.Ticker(kuerzel).history(period="7d", interval="1d")
        except Exception:
            continue
        if len(daten) < 2:
            continue
        # Läuft der Handel heute schon, nehmen wir trotzdem den letzten vollständigen Tag
        if daten.index[-1].date() == datetime.now(daten.index[-1].tzinfo).date() and len(daten) >= 3:
            daten = daten.iloc[:-1]
        vorher, schluss = daten["Close"].iloc[-2], daten["Close"].iloc[-1]
        ergebnisse.append((name, schluss, (schluss - vorher) / vorher * 100, daten.index[-1].date()))
    return ergebnisse
