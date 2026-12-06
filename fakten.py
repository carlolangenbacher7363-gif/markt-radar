# =====================================================================
#  FAKTEN – zusätzliche, geprüfte Daten für Plattform und Telegram
#
#   1. Analysten: nur AKTUELLE Einschätzungen (letzte 90 Tage, je Bank
#      die neueste) statt veralteter Durchschnittswerte
#   2. Trefferquote: Wie oft haben Banken ihr Kursziel erreicht? (nur US)
#   3. Wirtschaftskalender: Fed, EZB, Inflation, Arbeitsmarkt
#   4. ETF-Details: ISIN, Replikation, thesaurierend/ausschüttend ...
#   5. Kennzahlen: Wachstum, Marge, Schulden, Cashflow – mit Erklärung
#
#  Alles kostenlos und ohne Anmeldung. Klappt eine Quelle nicht, gibt es
#  einfach weniger Daten – nie einen Absturz.
# =====================================================================
import html
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

import einstellungen

BERLIN = ZoneInfo("Europe/Berlin")
KOPFZEILEN = {"User-Agent": "Mozilla/5.0 (MarktRadar; privates Info-Tool)"}
AKTUELL_TAGE = 90  # Einschätzungen, die älter sind, zählen nicht mehr


# ---------------------------------------------------------------------
#  Seriöse Quellen
# ---------------------------------------------------------------------
def ist_serioes(verlag):
    """True für seriöse Verlage und offizielle Stellen, False für Clickbait und Unbekannte."""
    v = verlag or ""
    if not v or _BLOCKIERT.search(v):
        return False
    return bool(_SERIOES.search(v))


def _wortliste(namen):
    # Nur ganze Wörter: "Fed" passt auf "Fed" und "Federal Reserve"-Meldungen der Fed, aber nicht auf "FedEx"
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(n) for n in namen) + r")(?!\w)", re.I)


_BLOCKIERT = _wortliste(einstellungen.BLOCKIERTE_QUELLEN)
_SERIOES = _wortliste(einstellungen.SERIOESE_QUELLEN + einstellungen.FACH_QUELLEN + ["Federal Reserve"])


# ---------------------------------------------------------------------
#  1. Analysten: aktuelle Einschätzungen
# ---------------------------------------------------------------------
_VERKAUFEN = re.compile(r"sell|underweight|underperform|reduce|verkaufen|untergewicht|negative", re.I)
_KAUFEN = re.compile(r"buy|overweight|outperform|accumulate|\badd\b|kaufen|übergewicht|positive|top pick", re.I)
_HALTEN = re.compile(r"hold|neutral|equal[- ]?weight|perform|in[- ]line|halten|sector weight|market weight|mixed|fair", re.I)


def rating_gruppe(rating):
    """'Overweight' -> 'kaufen', 'Equal Weight' -> 'halten', 'Underperform' -> 'verkaufen'."""
    r = rating or ""
    if _VERKAUFEN.search(r):  # zuerst, weil 'Underperform' auch 'perform' enthält
        return "verkaufen"
    if _KAUFEN.search(r):
        return "kaufen"
    if _HALTEN.search(r):
        return "halten"
    return None


def aktuelle_us(upgrades_downgrades, tage=AKTUELL_TAGE):
    """Aus Yahoo (nur US): je Bank die neueste Einschätzung der letzten X Tage."""
    df = upgrades_downgrades
    if df is None or df.empty:
        return []
    grenze = pd.Timestamp(datetime.now() - timedelta(days=tage))
    df = df[df.index >= grenze].sort_index(ascending=False)
    ergebnis, gesehen = [], set()
    for zeitpunkt, z in df.iterrows():
        bank = str(z.get("Firm") or "").strip()
        if not bank or bank.lower() in gesehen:
            continue
        gesehen.add(bank.lower())
        ziel = z.get("currentPriceTarget")
        ergebnis.append({
            "datum": zeitpunkt.date(), "bank": bank, "rating": z.get("ToGrade") or "",
            "gruppe": rating_gruppe(z.get("ToGrade")),
            "ziel": float(ziel) if ziel and not pd.isna(ziel) and ziel > 0 else None,
        })
    return ergebnis


def aktuelle_de(meldungen, tage=AKTUELL_TAGE):
    """Aus dpa-AFX-Schlagzeilen (siehe pflichtmeldungen.analysten): je Bank die neueste."""
    grenze = date.today() - timedelta(days=tage)
    ergebnis, gesehen = [], set()
    for x in sorted(meldungen or [], key=lambda m: m["datum"], reverse=True):
        bank = x["firma"].strip()
        if x["datum"] < grenze or bank.lower() in gesehen:
            continue
        gesehen.add(bank.lower())
        ergebnis.append({
            "datum": x["datum"], "bank": bank, "rating": x["nach"], "gruppe": rating_gruppe(x["nach"]),
            # nur Euro-Ziele, sonst würden Dollar und Euro vermischt
            "ziel": x["ziel_neu"] if x["ziel_neu"] and x.get("waehrung", "Euro") in ("Euro", "") else None,
        })
    return ergebnis


def konsens(einschaetzungen):
    """Zählt Kaufen/Halten/Verkaufen und rechnet das mittlere Kursziel aus."""
    zaehler = {"kaufen": 0, "halten": 0, "verkaufen": 0}
    for x in einschaetzungen:
        if x["gruppe"]:
            zaehler[x["gruppe"]] += 1
    ziele = sorted(x["ziel"] for x in einschaetzungen if x["ziel"])
    return {
        **zaehler,
        "anzahl": sum(zaehler.values()),
        "ziel_mittel": sum(ziele) / len(ziele) if ziele else None,
        "ziel_median": ziele[len(ziele) // 2] if ziele else None,
        "ziel_min": ziele[0] if ziele else None,
        "ziel_max": ziele[-1] if ziele else None,
        "ziele_anzahl": len(ziele),
    }


def _mehrheit(zaehler):
    werte = {k: zaehler.get(k, 0) for k in ("kaufen", "halten", "verkaufen")}
    beste = max(werte.values())
    gewinner = [k for k, v in werte.items() if v == beste]
    return gewinner[0] if beste and len(gewinner) == 1 else None


def abweichung(yahoo, eigener, quelle="dpa-AFX"):
    """Warntext, wenn Yahoo und die eigene Zählung eine andere Mehrheit zeigen (sonst None)."""
    if not yahoo or not eigener or eigener["anzahl"] < 3:
        return None
    a, b = _mehrheit(yahoo), _mehrheit(eigener)
    if a and b and a != b:
        wort = {"kaufen": "Kaufen", "halten": "Halten", "verkaufen": "Verkaufen"}
        return (f"Die Quellen widersprechen sich: Yahoo zählt mehrheitlich „{wort[a]}“, die Meldungen von "
                f"{quelle} der letzten {AKTUELL_TAGE} Tage mehrheitlich „{wort[b]}“. Yahoo-Zahlen sind bei "
                f"deutschen Aktien oft unvollständig – die {quelle}-Meldungen sind einzeln nachprüfbar.")
    return None


# ---------------------------------------------------------------------
#  2. Trefferquote der Banken (nur US – nur dort gibt es die Historie kostenlos)
# ---------------------------------------------------------------------
def trefferquote(upgrades_downgrades, kurse, mindestens=4):
    """Prüft jedes Kursziel, das älter als 12 Monate ist: Wurde es innerhalb von 12 Monaten erreicht?
    kurse = Tageskurse (Spalten High/Low/Close) seit 2019.
    Gibt (gesamt, [je Bank]) zurück; je Bank: bank, anzahl, treffer, quote."""
    df = upgrades_downgrades
    if df is None or df.empty or kurse is None or kurse.empty:
        return None, []
    kurse = kurse.copy()
    kurse.index = pd.to_datetime(kurse.index).tz_localize(None).normalize()
    # Aktiensplits: Yahoo-Kurse sind rückwirkend angepasst, alte Kursziele nicht -> umrechnen
    splits = kurse["Stock Splits"][kurse["Stock Splits"] > 0] if "Stock Splits" in kurse else pd.Series(dtype=float)

    def split_faktor(tag):
        faktor = 1.0
        for split_tag, verhaeltnis in splits.items():
            if split_tag > tag:
                faktor *= verhaeltnis
        return faktor

    ende = kurse.index.max() - pd.Timedelta(days=365)
    banken = {}
    for zeitpunkt, z in df.sort_index().iterrows():
        tag = pd.Timestamp(zeitpunkt).tz_localize(None).normalize()
        ziel = z.get("currentPriceTarget")
        if tag > ende or not ziel or pd.isna(ziel) or ziel <= 0:
            continue
        ziel = float(ziel) / split_faktor(tag)
        danach = kurse[kurse.index >= tag]
        if danach.empty:
            continue
        start = float(danach["Close"].iloc[0])
        fenster = danach[danach.index <= tag + pd.Timedelta(days=365)]
        if abs(ziel / start - 1) < 0.02:
            continue  # Ziel praktisch gleich dem Kurs -> sagt nichts aus
        erreicht = fenster["High"].max() >= ziel if ziel > start else fenster["Low"].min() <= ziel
        b = banken.setdefault(str(z.get("Firm")), {"bank": str(z.get("Firm")), "anzahl": 0, "treffer": 0})
        b["anzahl"] += 1
        b["treffer"] += int(bool(erreicht))
    liste = [dict(b, quote=b["treffer"] / b["anzahl"] * 100) for b in banken.values() if b["anzahl"] >= mindestens]
    liste.sort(key=lambda b: (-b["anzahl"], b["bank"]))
    alle_anzahl = sum(b["anzahl"] for b in banken.values())
    alle_treffer = sum(b["treffer"] for b in banken.values())
    gesamt = {"anzahl": alle_anzahl, "treffer": alle_treffer,
              "quote": alle_treffer / alle_anzahl * 100 if alle_anzahl else None,
              "seit": df.index.min().date() if alle_anzahl else None}
    return gesamt, liste


# ---------------------------------------------------------------------
#  3. Wirtschaftskalender (Fed, EZB, Inflation, Arbeitsmarkt)
# ---------------------------------------------------------------------
KALENDER_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

_TERMIN_NAMEN = {
    "Federal Funds Rate": "Fed-Zinsentscheid (US-Leitzins)",
    "FOMC Statement": "Fed: Erklärung zum Zinsentscheid",
    "FOMC Press Conference": "Fed: Pressekonferenz",
    "FOMC Economic Projections": "Fed: Wirtschaftsprognosen",
    "FOMC Meeting Minutes": "Fed: Sitzungsprotokoll",
    "Main Refinancing Rate": "EZB-Zinsentscheid (Leitzins)",
    "Monetary Policy Statement": "EZB: Erklärung zum Zinsentscheid",
    "ECB Press Conference": "EZB: Pressekonferenz",
    "Deposit Facility Rate": "EZB: Einlagenzins",
    "Non-Farm Employment Change": "US-Arbeitsmarktbericht (neue Stellen)",
    "ADP Non-Farm Employment Change": "ADP-Arbeitsmarktbericht (Privatwirtschaft)",
    "Unemployment Rate": "Arbeitslosenquote",
    "Unemployment Claims": "Erstanträge auf Arbeitslosenhilfe",
    "Average Hourly Earnings m/m": "Stundenlöhne (Monat)",
    "JOLTS Job Openings": "Offene Stellen (JOLTS)",
    "CPI m/m": "Inflation (Monat)",
    "CPI y/y": "Inflation (Jahr)",
    "Core CPI m/m": "Kerninflation (Monat)",
    "Core CPI y/y": "Kerninflation (Jahr)",
    "Core PCE Price Index m/m": "PCE-Kerninflation (Fed-Lieblingsmaß, Monat)",
    "PPI m/m": "Erzeugerpreise (Monat)",
    "Core PPI m/m": "Erzeugerpreise ohne Energie/Nahrung (Monat)",
    "Retail Sales m/m": "Einzelhandelsumsatz (Monat)",
    "Core Retail Sales m/m": "Einzelhandelsumsatz ohne Autos (Monat)",
    "Advance GDP q/q": "Wirtschaftswachstum (erste Schätzung, Quartal)",
    "Prelim GDP q/q": "Wirtschaftswachstum (vorläufig, Quartal)",
    "Final GDP q/q": "Wirtschaftswachstum (endgültig, Quartal)",
    "ISM Manufacturing PMI": "ISM-Einkaufsmanagerindex Industrie",
    "ISM Services PMI": "ISM-Einkaufsmanagerindex Dienstleister",
    "Prelim UoM Consumer Sentiment": "Verbraucherstimmung Uni Michigan (vorläufig)",
    "CB Consumer Confidence": "Verbrauchervertrauen (Conference Board)",
    "German Ifo Business Climate": "Ifo-Geschäftsklima",
    "German ZEW Economic Sentiment": "ZEW-Konjunkturerwartungen",
    "Crude Oil Inventories": "US-Öl-Lagerbestände",
}
_TERMIN_WOERTER = [
    (r"^German ", "Deutschland: "), (r"^French ", "Frankreich: "), (r"^Italian ", "Italien: "),
    (r"^Spanish ", "Spanien: "), (r"\bFlash\b", "vorläufig"), (r"\bPrelim\b", "vorläufig"),
    (r"\bFinal\b", "endgültig"), (r"\bManufacturing PMI\b", "Einkaufsmanagerindex Industrie"),
    (r"\bServices PMI\b", "Einkaufsmanagerindex Dienstleister"), (r"\bCPI\b", "Inflation"),
    (r"\bGDP\b", "Wirtschaftswachstum"), (r"\bm/m\b", "(Monat)"), (r"\by/y\b", "(Jahr)"),
    (r"\bq/q\b", "(Quartal)"), (r"^Fed Chair (.+) Speaks$", r"Rede: \1 (Fed-Spitze)"),
    (r"^ECB President-Designate (.+) Speaks$", r"Rede: \1 (künftige EZB-Spitze)"),
    (r"^ECB President (.+) Speaks$", r"Rede: \1 (EZB-Spitze)"),
    (r"^FOMC Member (.+) Speaks$", r"Rede: \1 (Fed)"),
    (r"^ECB (?:Member )?(.+) Speaks$", r"Rede: \1 (EZB)"),
    (r"^(.+) Speaks$", r"Rede: \1"),
]
LAENDER = {"USD": "USA", "EUR": "Eurozone"}


def termin_name(titel):
    """Übersetzt die englischen Termin-Namen (fester Wortschatz statt Maschinen-Übersetzung)."""
    if titel in _TERMIN_NAMEN:
        return _TERMIN_NAMEN[titel]
    for muster, ersatz in _TERMIN_WOERTER:
        titel = re.sub(muster, ersatz, titel)
    return titel


def _komma(wert):
    """'4.25%' -> '4,25 %' (deutsche Schreibweise)."""
    return re.sub(r"(\d)%$", r"\1 %", re.sub(r"(\d)\.(\d)", r"\1,\2", wert))


def wirtschaftstermine(laender=("USD", "EUR"), mit_mittel=False):
    """Wichtige Wirtschaftstermine dieser Woche (Uhrzeit deutsch).
    Gibt [{zeit, land, titel, original, wichtig, prognose, vorher}] zurück."""
    try:
        antwort = requests.get(KALENDER_URL, headers=KOPFZEILEN, timeout=15)
        antwort.raise_for_status()
        daten = antwort.json()
    except Exception:
        return []
    stufen = ("High", "Medium") if mit_mittel else ("High",)
    ergebnis = []
    for x in daten:
        if x.get("country") not in laender or x.get("impact") not in stufen:
            continue
        try:
            zeit = datetime.fromisoformat(x["date"]).astimezone(BERLIN)
        except (KeyError, ValueError):
            continue
        land = LAENDER.get(x["country"], x["country"])
        titel = termin_name(x.get("title", ""))
        if titel.startswith(("Deutschland:", "Frankreich:", "Italien:", "Spanien:")):
            land, titel = titel.split(": ", 1)
        ergebnis.append({
            "zeit": zeit, "land": land, "titel": titel, "original": x.get("title", ""),
            "wichtig": x.get("impact") == "High", "prognose": _komma(x.get("forecast") or ""),
            "vorher": _komma(x.get("previous") or ""),
        })
    return sorted(ergebnis, key=lambda t: t["zeit"])


# ---------------------------------------------------------------------
#  4. ETF-Details (ISIN über onvista, Details von justETF)
# ---------------------------------------------------------------------
_THESAURIEREND = re.compile(r"\b(acc|thes|accumulating|capitalisation|\(c\)|1c)\b", re.I)
_AUSSCHUETTEND = re.compile(r"\b(dist|dis|distributing|\(d\)|1d)\b", re.I)


def _onvista(suche):
    try:
        antwort = requests.get("https://api.onvista.de/api/v1/instruments/search/facet",
                               params={"searchValue": suche}, headers=KOPFZEILEN, timeout=12)
        facetten = antwort.json().get("facets") or []
    except Exception:
        return []
    return [x for f in facetten for x in (f.get("results") or []) if x.get("isin")]


def _woerter(text):
    return set(re.findall(r"[a-z0-9&]+", text.lower())) - {"ucits", "etf", "usd", "eur", "the", "fund"}


def isin_finden(kuerzel, name=""):
    """Sucht die ISIN zu einem Börsenkürzel (z. B. EUNL.DE -> IE00B4L5Y983).
    Gibt (isin, sicher) zurück. sicher=False heißt: nur über den Namen zugeordnet."""
    basis = kuerzel.split(".")[0].upper()
    for x in _onvista(basis):  # 1. genau gleiches Kürzel
        if (x.get("symbol") or "").upper() == basis and x.get("entityType") in ("FUND", "STOCK"):
            return x["isin"], True
    if not name:
        return None, False
    # 2. über den Namen: alle Wörter müssen passen, die Variante (thesaurierend/ausschüttend) auch
    gesucht = _woerter(name)
    kandidaten = [x for x in _onvista(name)
                  if x.get("entityType") == "FUND" and gesucht <= _woerter(x.get("name", ""))]
    if "hedged" not in name.lower():
        kandidaten = [x for x in kandidaten if "hedged" not in x.get("name", "").lower()]
    variante = _THESAURIEREND if _THESAURIEREND.search(name) else _AUSSCHUETTEND
    passend = [x for x in kandidaten if variante.search(x.get("name", ""))] or kandidaten
    return (passend[0]["isin"], False) if passend else (None, False)


_JUSTETF_FELDER = ["Replikation", "Ertragsverwendung", "Ausschüttungsintervall", "Fondsdomizil", "Fondsgröße",
                   "Auflagedatum", "Positionen", "Fondswährung", "Währungsgesichert", "Anbieter", "Fondsstruktur",
                   "Gesamtkostenquote (TER)", "Index"]


def _justetf_text(isin):
    antwort = requests.get("https://www.justetf.com/de/etf-profile.html", params={"isin": isin},
                           headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    antwort.raise_for_status()
    if "etf-profile" not in antwort.url or isin not in antwort.text:
        return ""  # justETF kennt den Fonds nicht (z. B. US-ETFs) und leitet zur Suche um
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", antwort.text, flags=re.S)
    t = re.sub(r'<span[^>]*caption-helper[^>]*>.*?</span>', "", t, flags=re.S)
    t = html.unescape(" ".join(re.sub(r"<[^>]+>", " | ", t).split()))
    return re.sub(r"(\|\s*)+", "| ", t)


def etf_details(kuerzel, name=""):
    """Gibt ein Dictionary mit ISIN, Replikation, Ertragsverwendung, Domizil ... zurück (was gefunden wird)."""
    details = {}
    isin, sicher = isin_finden(kuerzel, name)
    if isin:
        details["ISIN"] = isin if sicher else f"{isin} (über den Namen zugeordnet)"
        try:
            text = _justetf_text(isin)
            for feld in _JUSTETF_FELDER:
                m = re.search(r"\| " + re.escape(feld) + r" \| ([^|]{1,60})\|(?: (Mio\.|Mrd\.) \|)?", text)
                if m and m.group(1).strip() not in ("-", "--"):
                    details[feld] = (m.group(1).strip() + (" " + m.group(2) if m.group(2) else "")).strip()
            if details.get("Index", "").startswith(("Total Return", "Net Total", "Price")):
                details.pop("Index")  # das ist der Indextyp, nicht der Name
        except Exception:
            pass
    if "Ertragsverwendung" not in details:  # Notlösung: steht oft im Namen
        if _THESAURIEREND.search(name):
            details["Ertragsverwendung"] = "Thesaurierend (laut Name)"
        elif _AUSSCHUETTEND.search(name):
            details["Ertragsverwendung"] = "Ausschüttend (laut Name)"
    return details


# ---------------------------------------------------------------------
#  5. Kennzahlen mit Erklärung
# ---------------------------------------------------------------------
def _p(wert):
    return f"{wert * 100:+.1f} %".replace(".", ",")


def _p0(wert):
    return f"{wert * 100:.1f} %".replace(".", ",")


def _z(wert, stellen=1):
    return f"{wert:,.{stellen}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _betrag(wert, waehrung):
    if abs(wert) >= 1e9:
        return f"{_z(wert / 1e9)} Mrd. {waehrung}"
    return f"{_z(wert / 1e6)} Mio. {waehrung}"


def kennzahlen(info):
    """Liste von Gruppen: [(gruppe, [(name, wert_text, erklärung), ...]), ...] – nur vorhandene Werte."""
    w = info.get("financialCurrency") or info.get("currency") or ""

    def da(schluessel):
        v = info.get(schluessel)
        return isinstance(v, (int, float)) and not pd.isna(v)

    gruppen = []
    wachstum = []
    if da("revenueGrowth"):
        wachstum.append(("Umsatzwachstum", _p(info["revenueGrowth"]),
                         "Umsatz im letzten Quartal verglichen mit demselben Quartal ein Jahr vorher."))
    if da("earningsGrowth"):
        wachstum.append(("Gewinnwachstum", _p(info["earningsGrowth"]),
                         "Gewinn im letzten Quartal verglichen mit demselben Quartal ein Jahr vorher."))
    gruppen.append(("Wachstum", wachstum))

    marge = []
    if da("grossMargins"):
        marge.append(("Bruttomarge", _p0(info["grossMargins"]),
                      "Von 100 Euro Umsatz bleibt so viel nach den direkten Herstellungskosten."))
    if da("operatingMargins"):
        marge.append(("Operative Marge", _p0(info["operatingMargins"]),
                      "Von 100 Euro Umsatz bleibt so viel nach allen laufenden Kosten (vor Zinsen und Steuern)."))
    if da("profitMargins"):
        marge.append(("Nettomarge", _p0(info["profitMargins"]),
                      "Von 100 Euro Umsatz bleibt so viel als Gewinn übrig (nach allem), letzte 12 Monate."))
    if da("returnOnEquity"):
        marge.append(("Eigenkapitalrendite", _p0(info["returnOnEquity"]),
                      "Gewinn im Verhältnis zum Geld der Aktionäre in der Firma."))
    gruppen.append(("Gewinn und Marge", marge))

    schulden = []
    if da("totalCash"):
        schulden.append(("Bargeld und Anlagen", _betrag(info["totalCash"], w), "Flüssige Mittel der Firma."))
    if da("totalDebt"):
        schulden.append(("Schulden", _betrag(info["totalDebt"], w), "Kredite und Anleihen der Firma."))
    if da("debtToEquity"):
        schulden.append(("Schulden je 100 Eigenkapital", _z(info["debtToEquity"], 0),
                         "Unter 100: weniger Schulden als eigenes Geld. Banken und Versorger liegen "
                         "üblicherweise deutlich höher."))
    if da("currentRatio"):
        schulden.append(("Liquidität", _z(info["currentRatio"], 2),
                         "Über 1: kurzfristiges Vermögen deckt die Rechnungen der nächsten 12 Monate."))
    gruppen.append(("Schulden und Liquidität", schulden))

    geld = []
    if da("freeCashflow"):
        geld.append(("Freier Cashflow", _betrag(info["freeCashflow"], w),
                     "Geld, das nach allen Ausgaben und Investitionen übrig bleibt (letzte 12 Monate)."))
    if da("operatingCashflow"):
        geld.append(("Cashflow aus Geschäft", _betrag(info["operatingCashflow"], w),
                     "Geld, das das laufende Geschäft eingebracht hat (letzte 12 Monate)."))
    if da("payoutRatio") and info["payoutRatio"] > 0:
        geld.append(("Ausschüttungsquote", _p0(info["payoutRatio"]),
                     "Anteil des Gewinns, der als Dividende ausgezahlt wird."))
    gruppen.append(("Geldfluss", geld))

    bewertungs = []
    if da("trailingPE"):
        bewertungs.append(("KGV", _z(info["trailingPE"]),
                           "Kurs geteilt durch Gewinn je Aktie der letzten 12 Monate."))
    if da("forwardPE"):
        bewertungs.append(("KGV erwartet", _z(info["forwardPE"]),
                           "Kurs geteilt durch den von Analysten erwarteten Gewinn der nächsten 12 Monate."))
    if da("priceToBook"):
        bewertungs.append(("Kurs-Buchwert", _z(info["priceToBook"]),
                           "Börsenwert geteilt durch das Eigenkapital laut Bilanz."))
    if da("priceToSalesTrailing12Months"):
        bewertungs.append(("Kurs-Umsatz", _z(info["priceToSalesTrailing12Months"]),
                           "Börsenwert geteilt durch den Jahresumsatz."))
    if da("beta"):
        bewertungs.append(("Beta", _z(info["beta"], 2),
                           "Schwankung im Vergleich zum Gesamtmarkt: 1 = wie der Markt, über 1 = stärker."))
    gruppen.append(("Bewertung", bewertungs))
    return [(g, werte) for g, werte in gruppen if werte]


def jahreszahlen(income_stmt):
    """Umsatz und Gewinn der letzten Geschäftsjahre: [(jahr, umsatz, gewinn), ...] (älteste zuerst)."""
    df = income_stmt
    if df is None or df.empty or "Total Revenue" not in df.index:
        return []
    ergebnis = []
    for spalte in sorted(df.columns):
        umsatz = df.loc["Total Revenue", spalte]
        gewinn = df.loc["Net Income", spalte] if "Net Income" in df.index else None
        if pd.isna(umsatz):
            continue
        ergebnis.append((pd.Timestamp(spalte).year, float(umsatz),
                         None if gewinn is None or pd.isna(gewinn) else float(gewinn)))
    return ergebnis
