# =====================================================================
#  STEUERUNG – Watchlist und Kursalarme in der App ändern
#
#  Die Plattform ist ohne Passwort erreichbar. Damit trotzdem niemand
#  Fremdes deine Einstellungen ändern kann, läuft jede Änderung so:
#   1. Du änderst in der App die Watchlist oder die Kursalarme.
#   2. Die App schickt dir die Änderung per Telegram mit dem Knopf
#      "Übernehmen".
#   3. Nur wenn DU in Telegram auf "Übernehmen" tippst, übernimmt der
#      Radar sie beim nächsten Lauf (bei GitHub meist in 5–15 Minuten).
#  Gespeichert wird im verschlüsselten Archiv (siehe archiv.py).
# =====================================================================
import hashlib
import json
import re

import requests

KENNUNG = "#einstellungen"
MAX_WATCHLIST = 40
MAX_KURSALARME = 25
ARTEN = {"tag": "Tagesbewegung", "ueber": "Kurs über", "unter": "Kurs unter"}
_KUERZEL = re.compile(r"^[A-Za-z0-9.\-^=]{1,20}$")


# ---------------------------------------------------------------------
#  Prüfen: nur saubere, begrenzte Einstellungen werden angenommen
# ---------------------------------------------------------------------
def pruefen(daten):
    """Gibt bereinigte Einstellungen zurück oder wirft ValueError mit einer verständlichen Meldung."""
    if not isinstance(daten, dict):
        raise ValueError("Unbekanntes Format")
    watchlist, gesehen = [], set()
    for eintrag in daten.get("watchlist") or []:
        if not isinstance(eintrag, (list, tuple)) or len(eintrag) != 2:
            raise ValueError("Watchlist-Eintrag unlesbar")
        kuerzel, name = str(eintrag[0]).strip().upper(), " ".join(str(eintrag[1]).split())[:60]
        if not _KUERZEL.match(kuerzel):
            raise ValueError(f"Ungültiges Kürzel: {kuerzel[:20]}")
        if kuerzel not in gesehen:
            gesehen.add(kuerzel)
            watchlist.append([kuerzel, name or kuerzel])
    if len(watchlist) > MAX_WATCHLIST:
        raise ValueError(f"Höchstens {MAX_WATCHLIST} Werte in der Watchlist")
    alarme = []
    for a in daten.get("kursalarme") or []:
        kuerzel = str(a.get("k", "")).strip().upper()
        art = a.get("art")
        try:
            wert = float(a.get("wert"))
        except (TypeError, ValueError):
            raise ValueError("Kursalarm ohne gültigen Wert")
        if not _KUERZEL.match(kuerzel) or art not in ARTEN:
            raise ValueError("Kursalarm unlesbar")
        if not (0 < wert <= (50 if art == "tag" else 10_000_000)):
            raise ValueError("Kursalarm-Wert außerhalb des erlaubten Bereichs")
        alarme.append({"k": kuerzel, "n": " ".join(str(a.get("n") or kuerzel).split())[:60], "art": art, "wert": wert})
    if len(alarme) > MAX_KURSALARME:
        raise ValueError(f"Höchstens {MAX_KURSALARME} Kursalarme")
    return {"watchlist": watchlist, "kursalarme": alarme}


def alarm_text(a):
    """{'k': 'NVDA', 'art': 'tag', 'wert': 5} -> 'Nvidia (NVDA): Tagesbewegung ±5 %'"""
    wert = f"{a['wert']:g}".replace(".", ",")
    if a["art"] == "tag":
        bedingung = f"bewegt sich an einem Tag um ±{wert} %"
    else:
        bedingung = f"{'steigt über' if a['art'] == 'ueber' else 'fällt unter'} {wert}"
    return f"{a['n']} ({a['k']}) {bedingung}"


def unterschiede(alt, neu):
    """Lesbare Liste der Änderungen (für die App und die Telegram-Nachricht)."""
    alt = alt or {"watchlist": [], "kursalarme": []}
    zeilen = []
    alt_w = {k: n for k, n in alt.get("watchlist", [])}
    neu_w = {k: n for k, n in neu.get("watchlist", [])}
    zeilen += [f"+ Watchlist: {n} ({k})" for k, n in neu_w.items() if k not in alt_w]
    zeilen += [f"− Watchlist: {n} ({k})" for k, n in alt_w.items() if k not in neu_w]
    alt_a = [alarm_text(a) for a in alt.get("kursalarme", [])]
    neu_a = [alarm_text(a) for a in neu.get("kursalarme", [])]
    zeilen += [f"+ Kursalarm: {t}" for t in neu_a if t not in alt_a]
    zeilen += [f"− Kursalarm: {t}" for t in alt_a if t not in neu_a]
    return zeilen


def _pruefsumme(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------
#  1. App: Änderung zur Bestätigung an Telegram schicken
# ---------------------------------------------------------------------
def anfrage_senden(token, chat_id, alt, neu):
    """Schickt die Änderung mit den Knöpfen Übernehmen / Verwerfen. Gibt (ok, fehlertext) zurück.
    Fehlertexte enthalten nie den Schlüssel (die Plattform ist öffentlich)."""
    try:
        neu = pruefen(neu)
    except ValueError as fehler:
        return False, str(fehler)
    aenderungen = unterschiede(alt, neu)
    if not aenderungen:
        return False, "Keine Änderung"
    daten = json.dumps(neu, ensure_ascii=False, separators=(",", ":"))
    text = ("Änderung aus der Plattform – bitte bestätigen\n\n" + "\n".join(aenderungen[:30])
            + "\n\nNur übernehmen, wenn du das selbst warst. Gilt ab dem nächsten Radar-Lauf."
            + f"\n\n{KENNUNG} {daten}")
    if len(text) > 4000:
        return False, "Zu viele Einträge für eine Nachricht"
    knoepfe = {"inline_keyboard": [[{"text": "✅ Übernehmen", "callback_data": f"ok:{_pruefsumme(daten)}"},
                                     {"text": "Verwerfen", "callback_data": "nein"}]]}
    try:
        antwort = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                data={"chat_id": chat_id, "text": text, "reply_markup": json.dumps(knoepfe)},
                                timeout=15)
        if antwort.ok:
            return True, None
        return False, f"Telegram hat abgelehnt (Fehler {antwort.status_code})"
    except Exception as fehler:
        return False, f"Telegram nicht erreichbar ({fehler.__class__.__name__})"


# ---------------------------------------------------------------------
#  2. Radar: Bestätigungen abholen und übernehmen
# ---------------------------------------------------------------------
def _api(token, methode, **daten):
    try:
        antwort = requests.post(f"https://api.telegram.org/bot{token}/{methode}", data=daten, timeout=20)
        return antwort.json() if antwort.ok else None
    except Exception:
        return None


def bestaetigungen_verarbeiten(token, chat_id, speichern):
    """Holt Knopfdrücke von Telegram. Bei "Übernehmen" wird speichern(einstellungen) aufgerufen.
    Gibt die Zahl der übernommenen Änderungen zurück."""
    if not token or not chat_id:
        return 0
    antwort = _api(token, "getUpdates", timeout=0, allowed_updates=json.dumps(["callback_query"]))
    if not antwort or not antwort.get("result"):
        return 0
    uebernommen, letzte = 0, 0
    for update in antwort["result"]:
        letzte = max(letzte, update["update_id"])
        frage = update.get("callback_query")
        if not frage:
            continue
        nachricht = frage.get("message") or {}
        # Nur Knopfdrücke von DIR, in DEINEM Chat, auf eine Nachricht DIESES Bots
        if str(frage.get("from", {}).get("id")) != str(chat_id) or str(nachricht.get("chat", {}).get("id")) != str(chat_id):
            continue
        text = nachricht.get("text") or ""
        if frage.get("data") == "nein":
            _api(token, "editMessageText", chat_id=chat_id, message_id=nachricht.get("message_id"),
                 text="Verworfen – es wurde nichts geändert.")
            _api(token, "answerCallbackQuery", callback_query_id=frage["id"], text="Verworfen")
            continue
        ergebnis = "Konnte nicht übernommen werden – bitte in der Plattform noch einmal senden."
        try:
            daten = text.rsplit(KENNUNG + " ", 1)[1]
            if frage.get("data") != f"ok:{_pruefsumme(daten)}":
                raise ValueError("Prüfsumme passt nicht")
            einstellungen = pruefen(json.loads(daten))
            if speichern(einstellungen):
                uebernommen += 1
                ergebnis = "✅ Übernommen.\n\n" + text.split("\n\n")[1]
        except (IndexError, ValueError):
            pass
        _api(token, "editMessageText", chat_id=chat_id, message_id=nachricht.get("message_id"), text=ergebnis)
        _api(token, "answerCallbackQuery", callback_query_id=frage["id"], text=ergebnis[:60])
    _api(token, "getUpdates", offset=letzte + 1, timeout=0, limit=1)  # Telegram: diese sind erledigt
    return uebernommen
