# =====================================================================
#  SPEICHER: merkt sich alle Meldungen in einer kleinen Datenbank (SQLite).
#  SQLite ist in Python eingebaut – keine Installation nötig.
#  Die Datei heißt "radar.db" und liegt im Projektordner.
# =====================================================================
import sqlite3
import time
from pathlib import Path

DB_DATEI = Path(__file__).parent / "radar.db"


def verbinden(datei=DB_DATEI):
    """Öffnet die Datenbank und legt die Tabellen an, falls es sie noch nicht gibt.
    Mit datei=":memory:" wird nur im Arbeitsspeicher gearbeitet (für Testläufe)."""
    db = sqlite3.connect(datei)
    db.row_factory = sqlite3.Row  # damit man Spalten per Name lesen kann
    db.executescript("""
        CREATE TABLE IF NOT EXISTS meldungen (
            id          TEXT PRIMARY KEY,   -- eindeutige Kennung (meist der Link)
            titel       TEXT,
            link        TEXT,
            quelle      TEXT,               -- z. B. "Handelsblatt" oder "Reuters"
            zeit        REAL,               -- Veröffentlichung (Sekunden seit 1970)
            punkte      REAL,
            stufe       INTEGER,            -- 1, 2 oder 3
            gruende     TEXT,               -- warum diese Punkte? (zum Nachvollziehen)
            ereignis_id INTEGER             -- gleiche Ereignisse haben dieselbe Nummer
        );
        CREATE TABLE IF NOT EXISTS ereignisse (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            titel         TEXT,             -- Überschrift der ersten Meldung
            erste_zeit    REAL,
            quellen       TEXT,             -- alle Quellen, durch | getrennt
            beste_punkte  REAL,
            alarm_gesendet INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS merker (
            schluessel TEXT PRIMARY KEY,    -- z. B. "index:^GDAXI:2026-12-06:2"
            zeit       REAL
        );
    """)
    return db


def ist_bekannt(db, meldung_id):
    """True, wenn wir diese Meldung schon einmal gesehen haben."""
    return db.execute("SELECT 1 FROM meldungen WHERE id = ?", (meldung_id,)).fetchone() is not None


def meldung_speichern(db, m, ereignis_id):
    db.execute(
        "INSERT OR IGNORE INTO meldungen VALUES (?,?,?,?,?,?,?,?,?)",
        (m["id"], m["titel"], m["link"], m["quelle"], m["zeit"],
         m["punkte"], m["stufe"], m["gruende"], ereignis_id),
    )


def ist_leer(db):
    return db.execute("SELECT COUNT(*) FROM meldungen").fetchone()[0] == 0


def titel_der_letzten_stunden(db, stunden=24):
    """Gibt {ereignis_id: [titel, titel, ...]} zurück – zum Vergleichen auf Duplikate."""
    grenze = time.time() - stunden * 3600
    ergebnis = {}
    for zeile in db.execute("SELECT ereignis_id, titel FROM meldungen WHERE zeit > ?", (grenze,)):
        ergebnis.setdefault(zeile["ereignis_id"], []).append(zeile["titel"])
    return ergebnis


def ereignis_lesen(db, ereignis_id):
    return db.execute("SELECT * FROM ereignisse WHERE id = ?", (ereignis_id,)).fetchone()


def ereignis_anlegen(db, titel, zeit, quelle):
    cur = db.execute(
        "INSERT INTO ereignisse (titel, erste_zeit, quellen, beste_punkte) VALUES (?,?,?,0)",
        (titel, zeit, quelle),
    )
    return cur.lastrowid


def quelle_zum_ereignis(db, ereignis_id, quelle):
    """Fügt eine Quelle zum Ereignis hinzu und gibt die Anzahl verschiedener Quellen zurück."""
    zeile = db.execute("SELECT quellen FROM ereignisse WHERE id = ?", (ereignis_id,)).fetchone()
    quellen = set(zeile["quellen"].split("|")) if zeile and zeile["quellen"] else set()
    quellen.add(quelle)
    db.execute("UPDATE ereignisse SET quellen = ? WHERE id = ?", ("|".join(sorted(quellen)), ereignis_id))
    return len(quellen)


def ereignis_punkte_merken(db, ereignis_id, punkte):
    db.execute("UPDATE ereignisse SET beste_punkte = MAX(beste_punkte, ?) WHERE id = ?", (punkte, ereignis_id))


def alarm_schon_gesendet(db, ereignis_id):
    zeile = db.execute("SELECT alarm_gesendet FROM ereignisse WHERE id = ?", (ereignis_id,)).fetchone()
    return bool(zeile and zeile["alarm_gesendet"])


def alarm_merken(db, ereignis_id):
    db.execute("UPDATE ereignisse SET alarm_gesendet = 1 WHERE id = ?", (ereignis_id,))


def merker_gesetzt(db, schluessel):
    return db.execute("SELECT 1 FROM merker WHERE schluessel = ?", (schluessel,)).fetchone() is not None


def merker_setzen(db, schluessel):
    db.execute("INSERT OR IGNORE INTO merker VALUES (?, ?)", (schluessel, time.time()))


def merker_erneuern(db, schluessel):
    """Setzt den Merker oder frischt seine Zeit auf (damit aufraeumen ihn nicht löscht)."""
    db.execute("INSERT OR REPLACE INTO merker VALUES (?, ?)", (schluessel, time.time()))


def merker_loeschen(db, schluessel):
    db.execute("DELETE FROM merker WHERE schluessel = ?", (schluessel,))


def aufraeumen(db, tage=30):
    """Löscht Meldungen, die älter als X Tage sind, damit die Datei klein bleibt."""
    grenze = time.time() - tage * 86400
    db.execute("DELETE FROM meldungen WHERE zeit < ?", (grenze,))
    db.execute("DELETE FROM ereignisse WHERE erste_zeit < ?", (grenze,))
    db.execute("DELETE FROM merker WHERE zeit < ?", (grenze,))
