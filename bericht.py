# =====================================================================
#  TÄGLICHER BERICHT (Schritt 4)
#
#  Kommt automatisch Mo–Fr um 07:30 (siehe einstellungen.py), solange
#  radar.py läuft. Von Hand:
#     python bericht.py              (nur im Terminal anzeigen)
#     python bericht.py --telegram   (zusätzlich an Telegram senden)
#
#  Inhalt:
#   1. Indizes am letzten Handelstag (DAX, S&P 500, Nasdaq)
#   2. Wirtschaftstermine heute (Fed, EZB, Inflation ...), montags die ganze Woche
#   3. Wichtigste Nachrichten der letzten 24 Stunden (nur seriöse Quellen)
#   4. Deine Watchlist: Zahlen gemeldet? Neue Analysten-Änderungen?
#   5. Quartalszahlen der nächsten 14 Tage
#   Montags zusätzlich: ausführliche Analyse jeder Watchlist-Aktie
# =====================================================================
import os
import sys
import time
from datetime import date, datetime, timedelta

import aktien
import einstellungen
import fakten
import markt
import speicher
import telegram_bot
import uebersetzer

WOCHENTAGE_LANG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _top_nachrichten(db):
    """Pro Ereignis die am besten bewertete Meldung der letzten 24 Std. (nur Stufe 2 und 3),
    und zwar nur von seriösen Verlagen oder offiziellen Stellen."""
    grenze = time.time() - 24 * 3600
    zeilen = db.execute("""
        SELECT m.titel, m.link, m.quelle, m.punkte, m.stufe, m.ereignis_id, e.quellen
        FROM meldungen m JOIN ereignisse e ON e.id = m.ereignis_id
        WHERE m.zeit > ? AND m.stufe >= 2
        ORDER BY m.stufe DESC, m.punkte DESC
    """, (grenze,)).fetchall()
    beste = {}
    for z in zeilen:
        if fakten.ist_serioes(z["quelle"]):
            beste.setdefault(z["ereignis_id"], z)
    return list(beste.values())[:einstellungen.BERICHT_MAX_NEWS]


def termine_abschnitt(e, fett, heute=None):
    """Wirtschaftstermine heute (montags: ganze Woche). Leerer Text, wenn keine da sind."""
    heute = heute or date.today()
    montag = heute.weekday() == 0
    termine = [t for t in fakten.wirtschaftstermine()
               if (t["zeit"].date() >= heute if montag else t["zeit"].date() == heute)]
    if not termine:
        return ""
    zeilen = [fett("Wichtige Wirtschaftstermine " + ("diese Woche" if montag else "heute"))]
    for t in termine[:12]:
        zeit = f"{aktien.WOCHENTAGE[t['zeit'].weekday()]} {t['zeit']:%H:%M}" if montag else f"{t['zeit']:%H:%M}"
        zusatz = ""
        if t["prognose"] or t["vorher"]:
            zusatz = f" (erwartet {t['prognose'] or '–'}, vorher {t['vorher'] or '–'})"
        zeilen.append(e(f"🗓 {zeit} {t['land']}: {t['titel']}{zusatz}"))
    return "\n".join(zeilen)


def abschnitte_erstellen(db, html=False, aktien_daten=None):
    """Baut den Bericht und gibt ihn als Liste von Abschnitten (Texten) zurück."""
    e = telegram_bot.text_sicher if html else (lambda s: s)

    def fett(text):
        return f"<b>{e(text)}</b>" if html else f"■ {text}"

    heute = date.today()
    abschnitte = [fett(f"☀️ Markt-Radar – {WOCHENTAGE_LANG[heute.weekday()]}, {heute:%d.%m.%Y}")]

    # 1. Indizes
    zeilen = [fett("Indizes am letzten Handelstag")]
    for name, schluss, prozent, tag in markt.letzter_handelstag():
        pfeil = "🟢" if prozent >= 0 else "🔴"
        zeilen.append(e(f"{pfeil} {name}: {aktien.zahl(schluss, 0)} ({aktien.prozent(prozent)}) – {tag:%d.%m.}"))
    abschnitte.append("\n".join(zeilen))

    # 2. Wirtschaftstermine (ein Fehler hier darf nie den ganzen Bericht verhindern)
    try:
        termine = termine_abschnitt(e, fett, heute)
        if termine:
            abschnitte.append(termine)
    except Exception as fehler:
        print(f"  ! Wirtschaftstermine: {fehler.__class__.__name__}")

    # 3. Nachrichten
    news = _top_nachrichten(db)
    zeilen = [fett("Wichtigste Nachrichten (24 Std.)")]
    if not news:
        zeilen.append(e("Keine wichtigen Ereignisse."))
    titel_de = uebersetzer.auf_deutsch([n["titel"] for n in news])  # englische Meldungen auf Deutsch
    for n, (titel, _) in zip(news, titel_de):
        symbol = "🔴" if n["stufe"] == 3 else "🟡"
        anzahl = len(n["quellen"].split("|"))
        quellen_text = n["quelle"] + (f" +{anzahl - 1}" if anzahl > 1 else "")
        if html:
            zeilen.append(f"{symbol} <a href=\"{e(n['link'])}\">{e(titel)}</a> <i>({e(quellen_text)})</i>")
        else:
            zeilen.append(f"{symbol} {titel} ({quellen_text})")
    abschnitte.append("\n".join(zeilen))

    # 4. Watchlist: nur das NEUE seit dem letzten Bericht
    daten = aktien_daten or aktien.daten_holen()
    seit = heute - timedelta(days=3 if heute.weekday() == 0 else 1)  # montags: seit Freitag
    zeilen = [fett("Deine Watchlist – was ist neu?")]
    for a in daten["analysen"]:
        neues = []
        n = a["nach_zahlen"]
        if n:
            text = f"📊 Zahlen: Gewinn/Aktie {aktien.zahl(n['eps'])}"
            if n["erwartung"] is not None:
                text += f" (erw. {aktien.zahl(n['erwartung'])})"
            if n["reaktion"]:
                text += f" → Kurs {aktien.prozent(n['reaktion']['prozent'])}"
            neues.append(text)
        for x in a["aenderungen"]:
            if x["datum"] >= seit:
                text = f"{x['firma']}: {x['art']}"
                if x["art"].startswith(("⬆", "⬇")) and x["von"]:
                    text += f" ({x['von']} → {x['nach']})"
                elif x["nach"] and not x["von"]:
                    text += f" '{x['nach']}'"
                if x["ziel_neu"]:
                    text += f", Ziel {aktien.zahl(x['ziel_neu'], 0)}"
                neues.append(text)
        if a["naechste_zahlen"] and (a["naechste_zahlen"] - heute).days <= 3:
            neues.append(f"📅 Zahlen am {a['naechste_zahlen']:%d.%m.}" + (" (geschätzt)" if a.get("termin_geschaetzt") else ""))
        if neues:
            zeilen.append(e(f"{a['name']}: " + "; ".join(neues)))
    if len(zeilen) == 1:
        zeilen.append(e("Nichts Neues."))
    abschnitte.append("\n".join(zeilen))

    # 5. Earnings-Kalender
    abschnitte.append(aktien.kalender_als_text(daten["termine"], daten["namen"], html))

    # Montags: ausführliche Analyse
    if heute.weekday() == 0 and einstellungen.MONTAGS_VOLLE_ANALYSE:
        abschnitte.append(fett("Wochenstart: ausführliche Analyse deiner Watchlist"))
        abschnitte += [aktien.aktie_als_text(a, html) for a in daten["analysen"]]

    abschnitte.append(e("ℹ️ Nur Informationen, keine Anlageberatung."))
    return abschnitte


def senden(db):
    """Erstellt den Bericht, zeigt ihn an und schickt ihn an Telegram (und ins Archiv)."""
    daten = aktien.daten_holen()
    if os.getenv("GITHUB_ACTIONS") == "true":
        print("Tagesbericht erstellt.")  # GitHub-Protokolle sind öffentlich -> kein Inhalt
    else:
        print("\n\n".join(abschnitte_erstellen(db, html=False, aktien_daten=daten)))
    if telegram_bot.ist_eingerichtet():
        ok = telegram_bot.senden_lang(abschnitte_erstellen(db, html=True, aktien_daten=daten),
                                      art="bericht", titel=f"Tagesbericht {date.today():%d.%m.%Y}")
        print("Tagesbericht an Telegram:", "gesendet" if ok else "FEHLER")


def ist_berichtszeit(db):
    """True, wenn heute ein Werktag ist, die Uhrzeit erreicht ist und noch kein Bericht kam."""
    jetzt = datetime.now()
    if jetzt.weekday() >= 5:  # Samstag/Sonntag
        return False
    if jetzt.strftime("%H:%M") < einstellungen.BERICHT_UHRZEIT:
        return False
    return not speicher.merker_gesetzt(db, f"bericht:{jetzt.date()}")


def bericht_merken(db):
    speicher.merker_setzen(db, f"bericht:{date.today()}")
    db.commit()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    db = speicher.verbinden()
    if speicher.ist_leer(db):
        print("Noch keine Nachrichten gesammelt – starte zuerst radar.py.")
    daten = aktien.daten_holen()
    print("\n\n".join(abschnitte_erstellen(db, html=False, aktien_daten=daten)))
    if "--telegram" in sys.argv:
        if telegram_bot.ist_eingerichtet():
            telegram_bot.senden_lang(abschnitte_erstellen(db, html=True, aktien_daten=daten))
            print("\n✅ An Telegram gesendet.")
        else:
            print("\nTelegram ist noch nicht eingerichtet (python telegram_einrichten.py).")
