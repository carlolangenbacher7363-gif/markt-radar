# =====================================================================
#  AKTIEN-ANALYSE – Fakten zu deinen Watchlist-Aktien (Schritt 3)
#
#  Starten:   python aktien.py               (Ausgabe im Terminal)
#             python aktien.py --telegram    (zusätzlich an Telegram senden)
#
#  Was du bekommst (alles kostenlos über Yahoo Finance / yfinance):
#   1. Earnings-Kalender: Wer meldet in den nächsten 14 Tagen Zahlen?
#   2. Letzte 4 Quartale: Umsatz, Gewinn je Aktie, besser/schlechter als erwartet
#   3. Analysten: Empfehlungen, Kursziele, Hoch-/Herabstufungen (30 Tage)
#   4. Großanleger und Insider: Wer hat gekauft oder verkauft?
#   5. Nach den Zahlen: Ergebnis gegen Erwartung und Kursreaktion
#
#  Hinweis: Das sind reine Fakten. Es gibt bewusst KEINE Kauf-/Verkaufsempfehlung.
# =====================================================================
import logging
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import pandas as pd
import yfinance as yf

import bewertung
import einstellungen
import fakten
import pflichtmeldungen
import telegram_bot

# yfinance meldet fehlende Daten (z. B. bei DAX-Werten) sehr laut – das blenden wir aus.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
warnings.filterwarnings("ignore")


# ---------------------------------------------------------------------
#  Kleine Helfer für schöne Zahlen
# ---------------------------------------------------------------------
def zahl(wert, stellen=2):
    """1234.5 -> '1.234,50' (deutsches Format)."""
    text = f"{wert:,.{stellen}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def gross(wert):
    """Große Beträge lesbar: 96221000000 -> '96,2 Mrd.'"""
    if abs(wert) >= 1e9:
        return zahl(wert / 1e9, 1) + " Mrd."
    if abs(wert) >= 1e6:
        return zahl(wert / 1e6, 1) + " Mio."
    return zahl(wert, 0)


def prozent(wert):
    return ("+" if wert > 0 else "") + zahl(wert, 1) + " %"


def _sicher(funktion, standard=None):
    """Führt eine Abfrage aus. Klappt sie nicht, gibt es den Standardwert statt eines Absturzes."""
    try:
        ergebnis = funktion()
        if ergebnis is None:
            return standard
        if isinstance(ergebnis, pd.DataFrame) and ergebnis.empty:
            return standard
        return ergebnis
    except Exception:
        return standard


# ---------------------------------------------------------------------
#  1. Earnings-Kalender
# ---------------------------------------------------------------------
_GESCHAETZT = {}  # kuerzel -> True, wenn die Firma den Termin noch nicht bestätigt hat


def naechster_termin(kuerzel):
    """Datum der nächsten Quartalszahlen oder None.
    Merkt sich zusätzlich, ob der Termin nur geschätzt ist (siehe ist_geschaetzt)."""
    heute = date.today()
    info = _sicher(lambda: yf.Ticker(kuerzel).get_info(), {})
    zeitstempel = info.get("earningsTimestampStart") or info.get("earningsTimestamp")
    if zeitstempel:
        termin = datetime.fromtimestamp(zeitstempel).date()
        if termin >= heute:
            _GESCHAETZT[kuerzel] = bool(info.get("isEarningsDateEstimate"))
            return termin
    kalender = _sicher(lambda: yf.Ticker(kuerzel).calendar, {})
    termine = kalender.get("Earnings Date") or []
    zukunft = [t for t in termine if isinstance(t, date) and t >= heute]
    if zukunft:
        _GESCHAETZT[kuerzel] = len(termine) > 1  # Spanne statt festem Tag = Schätzung
    return min(zukunft) if zukunft else None


def ist_geschaetzt(kuerzel):
    """True, wenn der nächste Termin nur geschätzt ist (vorher naechster_termin aufrufen)."""
    return _GESCHAETZT.get(kuerzel, False)


def earnings_kalender(kuerzel_liste, tage=None):
    """Gibt [(datum, kuerzel), ...] für alle Termine in den nächsten X Tagen zurück.
    Ob ein Termin geschätzt ist, sagt danach ist_geschaetzt(kuerzel)."""
    tage = tage or einstellungen.EARNINGS_TAGE_VORAUS
    grenze = date.today() + timedelta(days=tage)
    with ThreadPoolExecutor(max_workers=8) as pool:
        termine = list(pool.map(naechster_termin, kuerzel_liste))
    treffer = [(t, k) for t, k in zip(termine, kuerzel_liste) if t and t <= grenze]
    return sorted(treffer)


def firmenname(kuerzel):
    info = _sicher(lambda: yf.Ticker(kuerzel).get_info(), {})
    return " ".join((info.get("shortName") or info.get("longName") or kuerzel).split())


# ---------------------------------------------------------------------
#  2.–5. Analyse einer einzelnen Aktie
# ---------------------------------------------------------------------
def _letzte_quartale(t):
    """EPS der letzten 4 Quartale mit Erwartung und Überraschung."""
    df = _sicher(lambda: t.earnings_history)
    if df is None:
        return []
    df = df.sort_index().tail(4)
    quartale = []
    for quartal, z in df.iterrows():
        if pd.isna(z.get("epsActual")) or pd.isna(z.get("epsEstimate")):
            continue
        quartale.append({
            "quartal": pd.Timestamp(quartal).date(),
            "eps": float(z["epsActual"]),
            "erwartung": float(z["epsEstimate"]),
            "ueberraschung": float(z["surprisePercent"]) * 100 if not pd.isna(z.get("surprisePercent")) else None,
        })
    return quartale


def _umsaetze(t):
    df = _sicher(lambda: t.quarterly_income_stmt)
    if df is None or "Total Revenue" not in df.index:
        return []
    reihe = df.loc["Total Revenue"].dropna().sort_index().tail(4)
    return [(pd.Timestamp(d).date(), float(v)) for d, v in reihe.items()]


def _erwartung_naechstes_quartal(t):
    eps = _sicher(lambda: t.earnings_estimate)
    ums = _sicher(lambda: t.revenue_estimate)
    ergebnis = {}
    if eps is not None and "0q" in eps.index:
        ergebnis["eps"] = float(eps.loc["0q", "avg"])
        ergebnis["analysten"] = int(eps.loc["0q", "numberOfAnalysts"])
        ergebnis["waehrung"] = eps.loc["0q"].get("currency", "")
    if ums is not None and "0q" in ums.index:
        ergebnis["umsatz"] = float(ums.loc["0q", "avg"])
    return ergebnis


def _empfehlungen(t):
    df = _sicher(lambda: t.recommendations)
    if df is None:
        return None
    df = df.set_index("period")

    def zusammen(zeile):
        return {
            "kaufen": int(zeile["strongBuy"] + zeile["buy"]),
            "halten": int(zeile["hold"]),
            "verkaufen": int(zeile["sell"] + zeile["strongSell"]),
        }

    jetzt = zusammen(df.loc["0m"]) if "0m" in df.index else None
    vormonat = zusammen(df.loc["-1m"]) if "-1m" in df.index else None
    return {"jetzt": jetzt, "vormonat": vormonat}


def _kursziele(t):
    ziele = _sicher(lambda: t.analyst_price_targets, {})
    if not ziele or not ziele.get("current") or not ziele.get("mean"):
        return None
    return ziele


_AKTION = {"up": "⬆ Hochstufung", "down": "⬇ Herabstufung", "init": "Neu bewertet"}
_ZIEL = {"Raises": "Kursziel ↑", "Lowers": "Kursziel ↓"}


def _analysten_aenderungen(t):
    df = _sicher(lambda: t.upgrades_downgrades)
    if df is None:
        return []
    grenze = datetime.now() - timedelta(days=einstellungen.ANALYSTEN_TAGE)
    df = df[df.index >= grenze]
    aenderungen = []
    for zeitpunkt, z in df.iterrows():
        art = _AKTION.get(z.get("Action")) or _ZIEL.get(z.get("priceTargetAction"))
        if not art:
            continue  # "bestätigt" ohne Änderung ist keine Neuigkeit
        aenderungen.append({
            "datum": zeitpunkt.date(),
            "firma": z.get("Firm", "?"),
            "art": art,
            "von": z.get("FromGrade") or "",
            "nach": z.get("ToGrade") or "",
            "ziel_alt": z.get("priorPriceTarget") or 0,
            "ziel_neu": z.get("currentPriceTarget") or 0,
        })
    return aenderungen


def _insider(t):
    """Insider-Käufe und -Verkäufe der letzten 30 Tage (nur US-Aktien)."""
    df = _sicher(lambda: t.insider_transactions)
    if df is None or "Start Date" not in df.columns:
        return None
    grenze = pd.Timestamp(date.today() - timedelta(days=einstellungen.ANALYSTEN_TAGE))
    df = df[pd.to_datetime(df["Start Date"]) >= grenze]
    text = df["Text"].fillna("")
    kaeufe = df[text.str.contains("Purchase")]
    verkaeufe = df[text.str.contains("Sale")]
    return {
        "kaeufe": len(kaeufe), "kauf_wert": float(kaeufe["Value"].fillna(0).sum()),
        "verkaeufe": len(verkaeufe), "verkauf_wert": float(verkaeufe["Value"].fillna(0).sum()),
    }


def _grossanleger(t):
    """Die 5 größten Fonds aus den letzten 13F-Meldungen (nur US sinnvoll)."""
    df = _sicher(lambda: t.institutional_holders)
    if df is None or df["pctHeld"].sum() < 0.05:  # weniger als 5 % -> Daten nicht aussagekräftig
        return None
    df = df.head(5)
    return {
        "stand": pd.Timestamp(df["Date Reported"].iloc[0]).date(),
        "fonds": [(z["Holder"], float(z["pctHeld"]) * 100, float(z["pctChange"]) * 100) for _, z in df.iterrows()],
    }


def _nach_den_zahlen(t):
    """Wurden in den letzten Tagen Zahlen gemeldet? Dann Ergebnis + Kursreaktion."""
    termine = _sicher(lambda: t.get_earnings_dates(limit=8))
    if termine is None:
        return None
    gemeldet = termine.dropna(subset=["Reported EPS"])
    if gemeldet.empty:
        return None
    zeitpunkt = gemeldet.index.max()
    if (pd.Timestamp.now(tz=zeitpunkt.tz) - zeitpunkt).days > einstellungen.NACH_ZAHLEN_TAGE:
        return None
    z = gemeldet.loc[zeitpunkt]

    # Kursreaktion: Meldung nach Börsenschluss (ab 16 Uhr New York) -> Reaktion am nächsten Handelstag
    kurse = _sicher(lambda: t.history(period="1mo", interval="1d"))
    reaktion = None
    if kurse is not None:
        tage = [d.date() for d in kurse.index]
        nach_schluss = zeitpunkt.hour >= 16
        kandidaten = [d for d in tage if (d > zeitpunkt.date() if nach_schluss else d >= zeitpunkt.date())]
        if kandidaten:
            tag = kandidaten[0]
            i = tage.index(tag)
            if i > 0:
                vorher, danach = kurse["Close"].iloc[i - 1], kurse["Close"].iloc[i]
                reaktion = {"tag": tag, "prozent": (danach - vorher) / vorher * 100}
    return {
        "datum": zeitpunkt.date(),
        "eps": float(z["Reported EPS"]),
        "erwartung": float(z["EPS Estimate"]) if not pd.isna(z["EPS Estimate"]) else None,
        "ueberraschung": float(z["Surprise(%)"]) if not pd.isna(z["Surprise(%)"]) else None,
        "reaktion": reaktion,
    }


def _deutsche_pflichtmeldungen(name, analysten_meldungen=None):
    """Für deutsche Aktien: Analysten-Schlagzeilen und Insider-Meldungen (siehe pflichtmeldungen.py)."""
    grenze = date.today() - timedelta(days=einstellungen.ANALYSTEN_TAGE)
    if analysten_meldungen is None:
        analysten_meldungen = _sicher(lambda: pflichtmeldungen.analysten(name), [])
    aenderungen = [x for x in analysten_meldungen if x["datum"] >= grenze]
    meldungen = [x for x in _sicher(lambda: pflichtmeldungen.insider(name), []) if x["datum"] >= grenze]
    return aenderungen, {"meldungen": meldungen}


def ist_deutsch(kuerzel):
    return kuerzel.upper().endswith((".DE", ".F"))


def aktuelle_einschaetzungen(kuerzel, name, t=None, dpa_meldungen=None):
    """Je Bank die neueste Einschätzung der letzten 90 Tage.
    Gibt (liste, quelle) zurück: US aus Yahoo, deutsche Aktien aus dpa-AFX-Meldungen."""
    if ist_deutsch(kuerzel):
        if dpa_meldungen is None:
            dpa_meldungen = _sicher(lambda: pflichtmeldungen.analysten(name, tage=fakten.AKTUELL_TAGE), [])
        return fakten.aktuelle_de(dpa_meldungen), "dpa-AFX"
    t = t or yf.Ticker(kuerzel)
    return fakten.aktuelle_us(_sicher(lambda: t.upgrades_downgrades)), "Yahoo"


def analysieren(kuerzel, name):
    """Sammelt alle Fakten zu einer Aktie in einem Dictionary."""
    t = yf.Ticker(kuerzel)
    ziele = _kursziele(t)
    aenderungen, insider = _analysten_aenderungen(t), _insider(t)
    dpa = None
    if ist_deutsch(kuerzel):  # einmal 90 Tage holen, für Änderungen und aktuelle Einschätzungen
        dpa = _sicher(lambda: pflichtmeldungen.analysten(name, tage=fakten.AKTUELL_TAGE), [])
        if not aenderungen:
            aenderungen, insider = _deutsche_pflichtmeldungen(name, dpa)
    einschaetzungen, quelle = aktuelle_einschaetzungen(kuerzel, name, t, dpa)
    aktuell = fakten.konsens(einschaetzungen)
    empfehlungen = _empfehlungen(t)
    termin = naechster_termin(kuerzel)
    return {
        "kuerzel": kuerzel,
        "name": name,
        "kurs": ziele["current"] if ziele else None,
        "naechste_zahlen": termin,
        "termin_geschaetzt": ist_geschaetzt(kuerzel) if termin else False,
        "aktuell": aktuell,
        "aktuell_quelle": quelle,
        "einschaetzungen": einschaetzungen,
        "abweichung": fakten.abweichung(empfehlungen and empfehlungen["jetzt"], aktuell, quelle)
        if quelle == "dpa-AFX" else None,
        "erwartung": _erwartung_naechstes_quartal(t),
        "quartale": _letzte_quartale(t),
        "umsaetze": _umsaetze(t),
        "empfehlungen": empfehlungen,
        "kursziele": ziele,
        "aenderungen": aenderungen,
        "insider": insider,
        "grossanleger": _grossanleger(t),
        "nach_zahlen": _nach_den_zahlen(t),
    }


# ---------------------------------------------------------------------
#  Text erzeugen (für Terminal und Telegram gleich)
# ---------------------------------------------------------------------
WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _fett(text, html):
    return f"<b>{telegram_bot.text_sicher(text)}</b>" if html else f"■ {text}"


def aktie_als_text(a, html=False):
    e = telegram_bot.text_sicher if html else (lambda s: s)
    z = []
    kopf = f"{a['name']} ({a['kuerzel']})"
    if a["kurs"]:
        kopf += f" – Kurs {zahl(a['kurs'])}"
    z.append(_fett(kopf, html))

    # 5. Nach den Zahlen (ganz oben, weil am aktuellsten)
    n = a["nach_zahlen"]
    if n:
        zeile = f"📊 Zahlen vom {n['datum']:%d.%m.}: Gewinn/Aktie {zahl(n['eps'])}"
        if n["erwartung"] is not None:
            zeile += f" (erwartet {zahl(n['erwartung'])}"
            if n["ueberraschung"] is not None:
                zeile += f", {prozent(n['ueberraschung'])}"
            zeile += ")"
        if n["reaktion"]:
            zeile += f" → Kurs {prozent(n['reaktion']['prozent'])} am {n['reaktion']['tag']:%d.%m.}"
        z.append(e(zeile))

    # 1. Nächste Zahlen
    if a["naechste_zahlen"]:
        tage = (a["naechste_zahlen"] - date.today()).days
        zeile = f"📅 Nächste Zahlen: {a['naechste_zahlen']:%d.%m.%Y} (in {tage} Tagen)"
        if a.get("termin_geschaetzt"):
            zeile += " – Termin geschätzt, noch nicht bestätigt"
        erw = a["erwartung"]
        if erw.get("eps") is not None:
            zeile += f" – erwartet: Gewinn/Aktie {zahl(erw['eps'])}"
            if erw.get("umsatz"):
                zeile += f", Umsatz {gross(erw['umsatz'])}"
            if erw.get("analysten"):
                zeile += f" ({erw['analysten']} Analysten)"
        z.append(e(zeile))

    # 2. Letzte Quartale
    q = a["quartale"]
    if q:
        besser = sum(1 for x in q if x["eps"] > x["erwartung"])
        z.append(e(f"📈 Letzte {len(q)} Quartale: {besser}× besser, {len(q) - besser}× schlechter als erwartet"))
        for x in q:
            u = f"{x['ueberraschung']:+.1f} %".replace(".", ",") if x["ueberraschung"] is not None else ""
            z.append(e(f"   {x['quartal']:%m/%Y}: Gewinn/Aktie {zahl(x['eps'])} (erw. {zahl(x['erwartung'])}) {u}"))
    if a["umsaetze"]:
        z.append(e("   Umsatz: " + " → ".join(gross(v) for _, v in a["umsaetze"])))

    # 3. Analysten: zuerst die aktuellen Einschätzungen (90 Tage, je Bank die neueste)
    emp = a["empfehlungen"]
    akt = a.get("aktuell") or {}
    if akt.get("anzahl"):
        zeile = (f"🧑‍💼 Analysten ({akt['anzahl']} Banken, letzte {fakten.AKTUELL_TAGE} Tage, {a['aktuell_quelle']}): "
                 f"{akt['kaufen']} Kaufen / {akt['halten']} Halten / {akt['verkaufen']} Verkaufen")
        z.append(e(zeile))
        if akt["ziel_median"]:
            zeile = f"   Kursziel Mitte {zahl(akt['ziel_median'])}"
            if a["kurs"]:
                zeile += f" ({prozent((akt['ziel_median'] - a['kurs']) / a['kurs'] * 100)} zum Kurs)"
            if akt["ziele_anzahl"] > 1:
                zeile += f", Spanne {zahl(akt['ziel_min'])} – {zahl(akt['ziel_max'])}"
            z.append(e(zeile))
        if a.get("abweichung"):
            z.append(e("   ⚠️ " + a["abweichung"]))
    elif emp and emp["jetzt"]:
        j = emp["jetzt"]
        zeile = f"🧑‍💼 Analysten: {j['kaufen']} Kaufen / {j['halten']} Halten / {j['verkaufen']} Verkaufen"
        v = emp["vormonat"]
        if v and v != j:
            zeile += f" (Vormonat {v['kaufen']}/{v['halten']}/{v['verkaufen']})"
        z.append(e(zeile))
    ziele = a["kursziele"]
    if ziele and not akt.get("ziel_median"):
        abstand = (ziele["mean"] - ziele["current"]) / ziele["current"] * 100
        z.append(e(f"   Kursziel Ø {zahl(ziele['mean'])} ({prozent(abstand)} zum Kurs), "
                   f"Spanne {zahl(ziele['low'])} – {zahl(ziele['high'])}"))
    if a["aenderungen"]:
        z.append(e(f"   Änderungen ({einstellungen.ANALYSTEN_TAGE} Tage): {len(a['aenderungen'])}"))
        for x in a["aenderungen"][:6]:
            zeile = f"   {x['datum']:%d.%m.} {x['firma']}: {x['art']}"
            if x["art"].startswith(("⬆", "⬇")) and x["von"]:
                zeile += f" {x['von']} → {x['nach']}"
            elif x["nach"] and not x["von"]:
                zeile += f" '{x['nach']}'"
            if x["ziel_neu"]:
                if x["ziel_alt"] and x["ziel_alt"] != x["ziel_neu"]:
                    zeile += f", Ziel {zahl(x['ziel_alt'], 0)} → {zahl(x['ziel_neu'], 0)}"
                else:
                    zeile += f", Ziel {zahl(x['ziel_neu'], 0)}"
            z.append(e(zeile))
    elif ist_deutsch(a["kuerzel"]):
        z.append(e(f"   Keine Analysten-Meldungen (dpa-AFX) in den letzten {einstellungen.ANALYSTEN_TAGE} Tagen gefunden"))

    # 4. Insider und Großanleger
    ins = a["insider"]
    if ins and ins.get("meldungen"):
        z.append(e(f"👔 Insider-Meldungen ({einstellungen.ANALYSTEN_TAGE} Tage):"))
        for x in ins["meldungen"][:5]:
            z.append(e(f"   {x['datum']:%d.%m.} {x['person']}: {x['art']}"))
    elif ins and (ins.get("kaeufe") or ins.get("verkaeufe")):
        def anzahl(n, wert, wort):
            return f"{n} {wort} ({gross(wert)})" if n else f"keine {wort}"
        z.append(e(f"👔 Insider ({einstellungen.ANALYSTEN_TAGE} Tage): {anzahl(ins['kaeufe'], ins['kauf_wert'], 'Käufe')}, "
                   f"{anzahl(ins['verkaeufe'], ins['verkauf_wert'], 'Verkäufe')}"))
    ga = a["grossanleger"]
    if ga:
        teile = [f"{name.split(',')[0][:22]} {zahl(anteil, 1)} % ({prozent(aend)})" for name, anteil, aend in ga["fonds"][:3]]
        z.append(e(f"🏦 Größte Fonds (Stand {ga['stand']:%d.%m.%Y}): " + "; ".join(teile)))

    return "\n".join(z)


def kalender_als_text(termine, namen, html=False):
    e = telegram_bot.text_sicher if html else (lambda s: s)
    if not termine:
        return e(f"Keine Quartalszahlen in den nächsten {einstellungen.EARNINGS_TAGE_VORAUS} Tagen.")
    zeilen = [_fett(f"📅 Quartalszahlen in den nächsten {einstellungen.EARNINGS_TAGE_VORAUS} Tagen", html)]
    for datum, kuerzel in termine:
        stern = " ⭐" if kuerzel in namen else ""
        wtag = WOCHENTAGE[datum.weekday()]
        geschaetzt = " (geschätzt)" if ist_geschaetzt(kuerzel) else ""
        zeilen.append(e(f"{wtag} {datum:%d.%m.}{geschaetzt}  {namen.get(kuerzel) or firmenname(kuerzel)} ({kuerzel}){stern}"))
    return "\n".join(zeilen)


# ---------------------------------------------------------------------
#  Gesamtbericht
# ---------------------------------------------------------------------
def daten_holen():
    """Holt alle Daten einmal (dauert etwa 1 Minute)."""
    watchlist = bewertung.watchlist_laden()
    namen = dict(watchlist)
    alle = list(dict.fromkeys([k for k, _ in watchlist] + einstellungen.KALENDER_AKTIEN))
    termine = earnings_kalender(alle)
    with ThreadPoolExecutor(max_workers=4) as pool:
        analysen = list(pool.map(lambda kn: analysieren(*kn), watchlist))
    return {"namen": namen, "termine": termine, "analysen": analysen}


def bericht_abschnitte(daten, html=False):
    """Gibt den Bericht als Liste von Abschnitten zurück (Kalender + eine pro Aktie)."""
    teile = [kalender_als_text(daten["termine"], daten["namen"], html)]
    teile += [aktie_als_text(a, html) for a in daten["analysen"]]
    return teile


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("Hole Aktien-Daten (dauert einige Sekunden) ...\n")
    daten = daten_holen()
    print("\n\n".join(bericht_abschnitte(daten)))
    if "--telegram" in sys.argv:
        if telegram_bot.ist_eingerichtet():
            # Telegram erlaubt max. 4096 Zeichen pro Nachricht -> pro Abschnitt eine Nachricht
            for abschnitt in bericht_abschnitte(daten, html=True):
                telegram_bot.senden(abschnitt)
            print("\n✅ An Telegram gesendet.")
        else:
            print("\nTelegram ist noch nicht eingerichtet (python telegram_einrichten.py).")
