# =====================================================================
#  MARKT-RADAR – Hauptprogramm
#
#  Starten:            python radar.py          (läuft dauerhaft)
#  Nur einmal testen:  python radar.py --test   (zeigt die wichtigsten
#                      aktuellen Meldungen, speichert nichts, sendet nichts)
#  Ein Durchlauf:      python radar.py --einmal (so läuft es bei GitHub)
#
#  Ablauf alle paar Minuten:
#   1. Nachrichten aus allen Quellen holen
#   2. Neue Meldungen bewerten (Punkte -> Stufe 1/2/3)
#   3. Gleiche Ereignisse zusammenfassen (Duplikate)
#   4. Bei Stufe 3: sofort Alarm (Telegram, sonst Terminal)
#   5. DAX / S&P 500 / Nasdaq auf starke Bewegungen prüfen
#   6. Deine Kursalarme prüfen (in der App angelegt)
#   7. Mo–Fr morgens: Tagesbericht verschicken (siehe bericht.py)
# =====================================================================
import hashlib
import os
import sys
import time
from datetime import date, datetime, timedelta

import archiv
import bericht
import bewertung
import einstellungen
import markt
import quellen
import speicher
import steuerung
import telegram_bot
import uebersetzer

# Bei GitHub sind die Protokolle ÖFFENTLICH lesbar. Dort schreiben wir deshalb
# keine Inhalte (Schlagzeilen, Watchlist) ins Protokoll, nur Zahlen.
OEFFENTLICH = os.getenv("GITHUB_ACTIONS") == "true"

EIN_TAG = 24 * 3600


def jetzt_text():
    return datetime.now().strftime("%H:%M")


# ---------------------------------------------------------------------
#  Alarm verschicken
# ---------------------------------------------------------------------
def alarm_senden(meldung, ereignis, punkte, gruende):
    quellen_liste = ereignis["quellen"].split("|")
    t = telegram_bot.text_sicher
    titel_de, uebersetzt = uebersetzer.auf_deutsch([meldung["titel"]])[0]
    # Englische Meldungen kommen auf Deutsch, das Original steht klein darunter
    original = f"\n<i>Original: {t(meldung['titel'])}</i>" if uebersetzt else ""
    nachricht = (
        f"🔴 <b>MARKT-ALARM</b>\n\n"
        f"<b>{t(titel_de)}</b>{original}\n\n"
        f"Quellen ({len(quellen_liste)}): {t(', '.join(quellen_liste[:6]))}\n"
        f"Warum wichtig: {t(', '.join(gruende))} (= {punkte:.0f} Punkte)\n"
        f"<a href=\"{t(meldung['link'])}\">Zur Meldung</a>"
    )
    if OEFFENTLICH:
        print(f"[{jetzt_text()}] Alarm gesendet")
    else:
        print("\n" + "=" * 70)
        print(f"🔴 ALARM [{jetzt_text()}]  {meldung['titel']}")
        print(f"   Quellen: {', '.join(quellen_liste)}")
        print(f"   Gründe:  {', '.join(gruende)}  (= {punkte:.0f} Punkte)")
        print(f"   {meldung['link']}")
        print("=" * 70 + "\n")
    telegram_bot.senden(nachricht, art="alarm", titel=titel_de)


# ---------------------------------------------------------------------
#  Ein Durchlauf: Nachrichten holen, bewerten, speichern, alarmieren
# ---------------------------------------------------------------------
def nachrichten_durchlauf(db, alarme_erlaubt=True):
    meldungen = quellen.alle_quellen_abrufen()
    watchlist = bewertung._watchlist_muster()
    bekannte_titel = speicher.titel_der_letzten_stunden(db)  # {ereignis_id: [titel, ...]}
    neu = 0

    # Älteste zuerst, damit die erste Meldung eines Ereignisses dessen Titel wird
    for m in sorted(meldungen, key=lambda x: x["zeit"]):
        if time.time() - m["zeit"] > EIN_TAG:
            continue  # älter als 24 Stunden -> uninteressant
        if speicher.ist_bekannt(db, m["id"]):
            continue
        neu += 1

        # 1) Gehört die Meldung zu einem schon bekannten Ereignis?
        ereignis_id = None
        for eid, titel_liste in bekannte_titel.items():
            if any(bewertung.gleiches_ereignis(m["titel"], alt) for alt in titel_liste):
                ereignis_id = eid
                break
        if ereignis_id is None:
            ereignis_id = speicher.ereignis_anlegen(db, m["titel"], m["zeit"], m["quelle"])
        bekannte_titel.setdefault(ereignis_id, []).append(m["titel"])

        # 2) Punkte: beste Einzelbewertung des Ereignisses + Bonus für mehrere seriöse Quellen
        speicher.quelle_zum_ereignis(db, ereignis_id, m["quelle"])
        grund, gruende = bewertung.grundpunkte(m, watchlist)
        speicher.ereignis_punkte_merken(db, ereignis_id, grund)
        ereignis = speicher.ereignis_lesen(db, ereignis_id)
        serioese = [q for q in ereignis["quellen"].split("|") if bewertung.ist_serioes(q)]
        bonus = bewertung.bonus_mehrere_quellen(len(serioese))
        alle_quellen = len(set(ereignis["quellen"].split("|")))
        breite = bewertung.bonus_breite(alle_quellen)
        punkte = max(grund, ereignis["beste_punkte"]) + bonus + breite
        if bonus:
            gruende = gruende + [f"{len(serioese)} seriöse Quellen +{bonus:g}"]
        if breite:
            gruende = gruende + [f"{alle_quellen} Medien berichten +{breite:g}"]
        m["punkte"] = punkte
        m["stufe"] = bewertung.stufe(punkte, hat_serioese_quelle=bool(serioese))
        m["gruende"] = ", ".join(gruende)
        speicher.meldung_speichern(db, m, ereignis_id)

        # 3) Alarm? Nur einmal pro Ereignis und nur für frische Meldungen
        frisch = time.time() - ereignis["erste_zeit"] < einstellungen.ALARM_MAX_ALTER_STUNDEN * 3600
        if (alarme_erlaubt and m["stufe"] == 3 and frisch
                and not speicher.alarm_schon_gesendet(db, ereignis_id)):
            alarm_senden(m, ereignis, punkte, gruende)
            speicher.alarm_merken(db, ereignis_id)
        elif alarme_erlaubt and m["stufe"] == 2 and not OEFFENTLICH:
            print(f"  [{jetzt_text()}] Stufe 2 ({punkte:.0f} P.): {m['titel']}  – {m['quelle']}")

    db.commit()
    return len(meldungen), neu


# ---------------------------------------------------------------------
#  Index-Alarm (DAX, S&P 500, Nasdaq)
# ---------------------------------------------------------------------
def index_durchlauf(db):
    for kuerzel, name, prozent, datum in markt.tagesbewegungen():
        # Alle Schwellen, die heute neu überschritten wurden (z. B. 2 % und 3 %)
        neue = [s for s in einstellungen.INDEX_SCHWELLEN_PROZENT
                if abs(prozent) >= s and not speicher.merker_gesetzt(db, f"index:{kuerzel}:{datum}:{s}")]
        if not neue:
            continue
        for s in neue:
            speicher.merker_setzen(db, f"index:{kuerzel}:{datum}:{s}")
        richtung = "📈 steigt" if prozent > 0 else "📉 fällt"
        text = f"{richtung}: {name} {prozent:+.1f} % heute"
        print(f"\n🔴 INDEX-ALARM [{jetzt_text()}]  {text}\n")
        telegram_bot.senden(f"🔴 <b>INDEX-ALARM</b>\n\n{telegram_bot.text_sicher(text)}", art="index", titel=text)
    db.commit()


# ---------------------------------------------------------------------
#  Kursalarme (in der App angelegt, nach Bestätigung in Telegram gespeichert)
# ---------------------------------------------------------------------
def _schluessel(*teile):
    # Kürzel nicht im Klartext speichern (die Datenbank liegt im GitHub-Zwischenspeicher)
    return "kurs:" + hashlib.sha1("|".join(map(str, teile)).encode()).hexdigest()[:16]


def _tageskurse(kuerzel_liste):
    """Alle Kurse mit EINER Anfrage: {kuerzel: (datum, vortag_schluss, kurs)}."""
    import yfinance as yf
    daten = yf.download(kuerzel_liste, period="5d", interval="1d", group_by="ticker",
                        progress=False, threads=False, auto_adjust=False)
    ergebnis = {}
    for k in kuerzel_liste:
        try:
            reihe = daten[k]["Close"].dropna()
        except KeyError:
            try:
                reihe = daten["Close"].dropna()  # ältere yfinance-Versionen bei nur einem Wert
            except KeyError:
                continue
        if isinstance(reihe, __import__("pandas").DataFrame):
            continue
        if len(reihe) >= 2:
            ergebnis[k] = (reihe.index[-1].date(), float(reihe.iloc[-2]), float(reihe.iloc[-1]))
    return ergebnis


def kursalarm_durchlauf(db):
    geaendert = archiv.einstellungen_lesen() or {}
    alarme = geaendert.get("kursalarme") or []
    if not alarme:
        return
    kurse = _tageskurse(sorted({a["k"] for a in alarme}))
    gesendet = 0
    for a in alarme:
        if a["k"] not in kurse:
            continue
        tag, vorher, jetzt = kurse[a["k"]]
        if (date.today() - tag).days > 1:
            continue  # alte Kurse (Wochenende, Feiertag) lösen nichts aus
        prozent = (jetzt - vorher) / vorher * 100
        wert = f"{a['wert']:g}".replace(".", ",")
        kurs = f"{jetzt:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        tag_prozent = f"{prozent:+.1f} %".replace(".", ",")
        if a["art"] == "tag":
            schluessel = _schluessel(a["k"], "tag", a["wert"], tag)
            if abs(prozent) < a["wert"] or speicher.merker_gesetzt(db, schluessel):
                continue
            speicher.merker_setzen(db, schluessel)
            text = f"{a['n']} ({a['k']}): {tag_prozent} heute (Kurs {kurs}) – Schwelle ±{wert} %"
        else:
            schluessel = _schluessel(a["k"], a["art"], a["wert"])
            erreicht = jetzt >= a["wert"] if a["art"] == "ueber" else jetzt <= a["wert"]
            if not erreicht:
                speicher.merker_loeschen(db, schluessel)  # wieder scharf, sobald die Grenze erneut erreicht wird
                continue
            schon = speicher.merker_gesetzt(db, schluessel)
            speicher.merker_erneuern(db, schluessel)
            if schon:
                continue
            richtung = "über" if a["art"] == "ueber" else "unter"
            text = f"{a['n']} ({a['k']}) liegt {richtung} {wert}: Kurs {kurs} ({tag_prozent} heute)"
        db.commit()  # zuerst merken, damit nie doppelt gesendet wird
        telegram_bot.senden(f"🔔 <b>KURS-ALARM</b>\n\n{telegram_bot.text_sicher(text)}", art="kurs", titel=text)
        gesendet += 1
    db.commit()
    if gesendet:
        print(f"Kursalarme gesendet: {gesendet}")


# ---------------------------------------------------------------------
#  Testmodus: zeigt, was gerade wie bewertet würde
# ---------------------------------------------------------------------
def testlauf():
    print("Testlauf: hole aktuelle Nachrichten (es wird nichts gespeichert oder gesendet) ...\n")
    db = speicher.verbinden(":memory:")
    gesamt, _ = nachrichten_durchlauf(db, alarme_erlaubt=False)
    zeilen = db.execute("""
        SELECT m.titel, m.quelle, m.punkte, m.stufe, m.gruende
        FROM meldungen m
        JOIN (SELECT ereignis_id, MAX(punkte) AS p FROM meldungen GROUP BY ereignis_id) beste
          ON beste.ereignis_id = m.ereignis_id AND beste.p = m.punkte
        GROUP BY m.ereignis_id
        ORDER BY m.punkte DESC LIMIT 30
    """).fetchall()
    print(f"{gesamt} Meldungen geholt. Die 30 wichtigsten Ereignisse der letzten 24 Std.:\n")
    for z in zeilen:
        symbol = {3: "🔴", 2: "🟡", 1: "⚪"}[z["stufe"]]
        print(f"{symbol} {z['punkte']:4.1f}  {z['titel'][:95]}")
        print(f"         {z['quelle']} | {z['gruende']}")
    print("\n🔴 = würde Sofort-Alarm auslösen, 🟡 = käme in den Tagesbericht")


# ---------------------------------------------------------------------
#  Dauerbetrieb
# ---------------------------------------------------------------------
def dauerbetrieb():
    db = speicher.verbinden()
    print("Markt-Radar gestartet. Beenden mit Strg+C.")
    print("Telegram:", "eingerichtet ✅" if telegram_bot.ist_eingerichtet()
          else "noch nicht eingerichtet – Alarme erscheinen nur hier im Terminal")

    if speicher.ist_leer(db):
        # Beim allerersten Start alles nur einlesen, sonst gäbe es eine Alarm-Flut
        print("Erster Start: lese die letzten 24 Std. ein (ohne Alarme) ...")
        gesamt, neu = nachrichten_durchlauf(db, alarme_erlaubt=False)
        print(f"Fertig: {neu} Meldungen gespeichert. Ab jetzt wird nur Neues gemeldet.\n")

    letzter_index_check = 0
    durchlaeufe = 0
    while True:
        try:
            gesamt, neu = nachrichten_durchlauf(db)
            print(f"[{jetzt_text()}] geprüft: {gesamt} Meldungen, davon {neu} neu")

            if time.time() - letzter_index_check > 15 * 60:  # Indizes und Kursalarme alle 15 Minuten
                index_durchlauf(db)
                _sicher_ausfuehren("Kursalarme", kursalarm_durchlauf, db)
                letzter_index_check = time.time()

            if bericht.ist_berichtszeit(db):  # Mo–Fr ab 07:30, einmal am Tag
                bericht.bericht_merken(db)    # zuerst merken, damit er nie doppelt kommt
                print(f"\n[{jetzt_text()}] Erstelle Tagesbericht ...\n")
                bericht.senden(db)

            durchlaeufe += 1
            if durchlaeufe % 200 == 0:  # ab und zu alte Daten löschen
                speicher.aufraeumen(db)
                db.commit()
        except Exception as fehler:
            # Ein Fehler soll nie das ganze Programm beenden
            print(f"  ! Fehler im Durchlauf: {fehler!r} – versuche es beim nächsten Mal wieder")

        time.sleep(einstellungen.ABRUF_ALLE_MINUTEN * 60)


# ---------------------------------------------------------------------
#  Einmal-Durchlauf: für GitHub Actions (wird dort alle 5 Minuten gestartet)
# ---------------------------------------------------------------------
def _sicher_ausfuehren(name, funktion, *argumente):
    """Ein Fehler in einem Teil darf die anderen Teile nie verhindern."""
    try:
        return funktion(*argumente)
    except Exception as fehler:
        print(f"  ! Fehler bei {name}: {fehler.__class__.__name__}")
        return None


def einmal():
    db = speicher.verbinden()
    erster_lauf = speicher.ist_leer(db)
    # In der App geänderte Einstellungen, die du in Telegram bestätigt hast, übernehmen
    anzahl = _sicher_ausfuehren("Einstellungen", steuerung.bestaetigungen_verarbeiten,
                                telegram_bot.TOKEN, telegram_bot.CHAT_ID, archiv.einstellungen_speichern)
    if anzahl:
        print(f"Einstellungen aus der App übernommen: {anzahl}")
    _sicher_ausfuehren("Watchlist", lambda: archiv.watchlist_merken(bewertung.watchlist_laden()))
    if erster_lauf:
        # Keine Datenbank vom letzten Lauf -> erst einlesen, sonst gäbe es eine Alarm-Flut
        gesamt, neu = nachrichten_durchlauf(db, alarme_erlaubt=False)
        print(f"Erster Lauf: {neu} Meldungen eingelesen (ohne Alarme).")
    else:
        gesamt, neu = nachrichten_durchlauf(db)
        print(f"[{jetzt_text()}] geprüft: {gesamt} Meldungen, davon {neu} neu")

    # Indizes: höchstens alle 15 Minuten
    if not speicher.merker_gesetzt(db, f"indexcheck:{int(time.time() // 900)}"):
        speicher.merker_setzen(db, f"indexcheck:{int(time.time() // 900)}")
        _sicher_ausfuehren("Index", index_durchlauf, db)
        if not erster_lauf:  # ohne Gedächtnis (erster Lauf) keine Kursalarme, sonst kämen alte doppelt
            _sicher_ausfuehren("Kursalarme", kursalarm_durchlauf, db)

    if bericht.ist_berichtszeit(db):
        bericht.bericht_merken(db)  # zuerst merken, damit er nie doppelt kommt
        print("Erstelle Tagesbericht ...")
        _sicher_ausfuehren("Tagesbericht", bericht.senden, db)

    speicher.aufraeumen(db)
    db.commit()
    db.execute("VACUUM")  # Datei klein halten (wird bei GitHub zwischengespeichert)
    db.close()


def archiv_hochladen():
    """Bei GitHub: neue Archiv-Einträge sofort hochladen, damit die Plattform sie zeigt."""
    if OEFFENTLICH and archiv.ist_aktiv():
        import subprocess
        try:
            subprocess.run(["bash", ".github/archiv_speichern.sh"], timeout=90, check=False)
        except Exception as fehler:
            print(f"  ! Archiv hochladen: {fehler.__class__.__name__}")


def dauerlauf_github(minuten):
    """GitHub startet geplante Läufe oft nur alle 45–60 Minuten statt alle 5.
    Deshalb bleibt jeder Lauf bis zu X Minuten aktiv und prüft alle paar Minuten selbst."""
    ende = time.time() + minuten * 60
    while True:
        _sicher_ausfuehren("Durchlauf", einmal)
        archiv_hochladen()
        if time.time() + einstellungen.ABRUF_ALLE_MINUTEN * 60 > ende:
            break
        time.sleep(einstellungen.ABRUF_ALLE_MINUTEN * 60)


if __name__ == "__main__":
    # Damit Umlaute und Symbole im Windows-Terminal richtig angezeigt werden
    sys.stdout.reconfigure(encoding="utf-8")
    if "--test" in sys.argv:
        testlauf()
    elif "--einmal" in sys.argv:
        einmal()
    elif "--dauer" in sys.argv:  # bei GitHub: python radar.py --dauer 50
        dauerlauf_github(float(sys.argv[sys.argv.index("--dauer") + 1]))
    else:
        try:
            dauerbetrieb()
        except KeyboardInterrupt:
            print("\nBeendet.")
