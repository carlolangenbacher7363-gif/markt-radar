# =====================================================================
#  MARKT-RADAR PLATTFORM – deine Infos übersichtlich im Browser
#
#  Lokal ansehen:   .venv\Scripts\streamlit.exe run app.py
#  Im Internet:     über Streamlit Community Cloud (siehe README)
#
#  Seiten:
#   Überblick  – Indizes, wichtigste Nachrichten (24 Std.), Quartalszahlen bald
#   Suche      – jede Aktie / jeden ETF: Chart, Analysten, Zahlen, Insider, News
#   Watchlist  – deine Aktien auf einen Blick
#   Archiv     – alle Telegram-Nachrichten zum Nachlesen
#  Nur Fakten, keine Kauf- oder Verkaufsempfehlungen.
# =====================================================================
import hashlib
import hmac
import html
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

import altair as alt
import feedparser
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from dotenv import load_dotenv

load_dotenv()

import aktien  # noqa: E402  (nach load_dotenv, damit die Einstellungen greifen)
import archiv  # noqa: E402
import bewertung  # noqa: E402
import einstellungen  # noqa: E402
import pflichtmeldungen  # noqa: E402

st.set_page_config(page_title="Markt-Radar", page_icon=":material/monitoring:", layout="wide")

# Farben (passend zu .streamlit/config.toml)
AKZENT = "#0E6B63"
NEUTRAL = "#A3A3A3"
LINIE = "#E5E5E5"
TEXT_LEISE = "#737373"
POSITIV = "#16A34A"
NEGATIV = "#DC2626"

st.markdown("""
<style>
  h1, h2, h3 { font-weight: 500 !important; letter-spacing: 0 !important; }
  h1 { font-size: 32px !important; }
  h3 { font-size: 20px !important; }
  [data-testid="stMetricValue"] { font-weight: 500; }
  [data-testid="stMetricValue"], .zahl, td { font-variant-numeric: tabular-nums; }
  .stand { font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 12px; color: #737373;
           margin: 4px 0 16px 0; }
  .zeile { padding: 12px 0; border-bottom: 1px solid rgba(23,23,23,0.08); }
  .zeile:last-child { border-bottom: none; }
  .zeile a { color: #171717; text-decoration: none; }
  .zeile a:hover { color: #0E6B63; text-decoration: underline; }
  .meta { font-size: 13px; color: #737373; margin-top: 4px; }
  .punkt { display: inline-block; width: 8px; height: 8px; border-radius: 4px; margin-right: 8px;
           vertical-align: middle; }
  .archiv { font-size: 14px; line-height: 22px; }
  .archiv a { color: #0E6B63; }
  .karte { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 16px 24px;
           background: #FFFFFF; border: 1px solid rgba(23,23,23,0.08); border-radius: 12px; padding: 20px;
           margin-bottom: 16px; }
  .k-label { font-size: 13px; color: #737373; }
  .k-wert { font-size: 18px; font-weight: 500; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .k-zusatz { font-size: 13px; color: #525252; margin-top: 2px; }
  .kurse { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px;
           margin-bottom: 4px; }
  .kurse > div { background: #FFFFFF; border: 1px solid rgba(23,23,23,0.08); border-radius: 12px;
                 padding: 12px 16px; }
  .zeile-k { padding: 4px 0; }
  .zeile-k a { color: #171717; text-decoration: none; }
  .zeile-k a:hover { color: #0E6B63; text-decoration: underline; }
  [data-testid="stHorizontalBlock"]:has(.zeile-k) { border-bottom: 1px solid rgba(23,23,23,0.08);
                                                    padding-bottom: 8px; }
  .st-key-menue { display: none; }
  @media (max-width: 640px) {
    .st-key-menue { display: block; position: sticky; top: 0; z-index: 99; background: #FAFAFA;
                    border-bottom: 1px solid rgba(23,23,23,0.08); padding: 4px 0; }
    .st-key-menue [data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap; gap: 4px; }
    .st-key-menue [data-testid="stHorizontalBlock"] > div { min-width: 0 !important; width: auto !important;
                                                            flex: 1 1 0 !important; }
    .st-key-menue a { padding: 4px 2px !important; justify-content: center; }
    .st-key-menue a p { font-size: 12px !important; }
    [data-testid="stHorizontalBlock"]:has(.zeile-k) { flex-direction: column; gap: 0; }
    [data-testid="stHorizontalBlock"]:has(.zeile-k) > div { width: 100% !important; flex: 1 1 auto !important; }
    h1 { font-size: 26px !important; }
  }
  .kennzahl-label { font-size: 13px; color: #737373; }
  .kennzahl-wert { font-size: 22px; font-weight: 500; font-variant-numeric: tabular-nums; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------
#  Zugangsdaten: bei Streamlit aus den "Secrets", auf dem PC aus .env
# ---------------------------------------------------------------------
def geheim(name, standard=""):
    try:
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass  # keine secrets-Datei vorhanden (lokal)
    return os.getenv(name, standard).strip()


# Passwortabfrage an/aus. Aus = jeder mit der Adresse kann die Seite öffnen (auf Wunsch so eingestellt).
PASSWORT_NOETIG = False


def anmelden():
    """Einfache Passwort-Abfrage, damit nur du die Plattform siehst."""
    if not PASSWORT_NOETIG:
        st.session_state["angemeldet"] = True
        return
    passwort = geheim("APP_PASSWORT")
    if not passwort:
        st.error("Kein Passwort eingerichtet. Bitte APP_PASSWORT in den Streamlit-Secrets eintragen (siehe README).")
        st.stop()
    if st.session_state.get("angemeldet"):
        return
    # Persönlicher Direkt-Link: ...streamlit.app/?zugang=XYZ meldet ohne Passwort an
    zugang = st.query_params.get("zugang", "")
    if zugang and hmac.compare_digest(zugang, zugangs_schluessel()):
        st.session_state["angemeldet"] = True
        return
    _, mitte, _ = st.columns([1, 2, 1])
    mitte.title("Markt-Radar")
    with mitte.form("anmeldung"):
        eingabe = st.text_input("Passwort", type="password")
        if st.form_submit_button("Anmelden", type="primary"):
            if hmac.compare_digest(eingabe.strip(), passwort):
                st.session_state["angemeldet"] = True
                st.rerun()
            st.error("Passwort falsch")
    st.stop()


def zugangs_schluessel():
    """Aus dem Passwort abgeleiteter Code für den Direkt-Link (das Passwort selbst steht nie im Link)."""
    return hashlib.sha256(("markt-radar|" + geheim("APP_PASSWORT")).encode()).hexdigest()[:20]


def direkt_link():
    """Zeigt den persönlichen Link, mit dem sich die App ohne Passwort öffnet."""
    try:
        basis = st.context.url.split("?")[0].rstrip("/")
        basis = basis.rsplit("/", 1)[0] if basis.count("/") > 2 else basis  # Seitenname abschneiden
    except Exception:
        basis = "https://DEINE-ADRESSE.streamlit.app"
    with st.expander("Ohne Passwort öffnen: dein persönlicher Direkt-Link"):
        st.write("Diesen Link als Lesezeichen speichern oder auf dem Handy zum Startbildschirm hinzufügen. "
                 "Dann öffnet sich die App sofort, ohne Passwort. **Gib den Link niemandem weiter.**")
        st.code(f"{basis}/?zugang={zugangs_schluessel()}", language=None)


def stand(quelle, zeit=None):
    """Kleine Zeile unter jedem Block: wann und woher die Daten stammen."""
    zeit = zeit or datetime.now()
    st.markdown(f'<div class="stand">Stand {zeit:%d.%m. %H:%M} · {html.escape(quelle)}</div>',
                unsafe_allow_html=True)


def euro(wert, stellen=2):
    return aktien.zahl(wert, stellen) if wert is not None else "–"


# ---------------------------------------------------------------------
#  Archiv und Watchlist
# ---------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def archiv_laden():
    """Gibt (daten, hinweis) zurück. daten = {"watchlist": [...], "eintraege": [...]}"""
    schluessel = geheim("ARCHIV_SCHLUESSEL")
    if not schluessel:
        return None, "Kein Archiv-Schlüssel eingerichtet"
    url = geheim("ARCHIV_URL")
    try:
        if url:
            antwort = requests.get(url, timeout=15)
            if antwort.status_code == 404:
                return {"watchlist": [], "eintraege": []}, "Das Archiv ist noch leer"
            antwort.raise_for_status()
            inhalt = antwort.content
        elif archiv.DATEI.exists():
            inhalt = archiv.DATEI.read_bytes()
        else:
            return {"watchlist": [], "eintraege": []}, "Das Archiv ist noch leer"
        return archiv.entschluesseln(inhalt, schluessel), None
    except ValueError as fehler:
        return None, str(fehler)
    except Exception as fehler:
        return None, f"Archiv nicht erreichbar ({fehler.__class__.__name__})"


def watchlist():
    """Watchlist aus dem verschlüsselten Archiv, sonst aus den Secrets, sonst lokal."""
    daten, _ = archiv_laden()
    if daten and daten.get("watchlist"):
        eintraege = [tuple(x) for x in daten["watchlist"]]
    else:
        text = geheim("WATCHLIST")
        if text:
            os.environ["WATCHLIST"] = text
        eintraege = bewertung.watchlist_laden()
    os.environ["WATCHLIST"] = "\n".join(f"{k} | {n}" for k, n in eintraege)  # für die News-Bewertung
    return eintraege


# ---------------------------------------------------------------------
#  Daten holen (mit Zwischenspeicher, damit die Seite schnell bleibt)
# ---------------------------------------------------------------------
UEBERBLICK_WERTE = {**einstellungen.INDIZES, "EURUSD=X": "Euro in Dollar", "GC=F": "Gold"}


@st.cache_data(ttl=300, show_spinner=False)
def tageskurse(kuerzel_liste):
    """Letzter Kurs und Veränderung zum Vortag: {kuerzel: (kurs, prozent, zeit)}"""
    def einer(k):
        try:
            df = yf.Ticker(k).history(period="5d", interval="1d")
            if len(df) < 2:
                return k, None
            kurs, vorher = float(df["Close"].iloc[-1]), float(df["Close"].iloc[-2])
            return k, (kurs, (kurs - vorher) / vorher * 100, df.index[-1].date())
        except Exception:
            return k, None
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(einer, kuerzel_liste))


@st.cache_data(ttl=600, show_spinner=False)
def nachrichten_lage():
    """Die wichtigsten Ereignisse der letzten 24 Std. – gleiche Bewertung wie der Radar."""
    import radar
    import speicher
    db = speicher.verbinden(":memory:")
    radar.nachrichten_durchlauf(db, alarme_erlaubt=False)
    zeilen = db.execute("""
        SELECT m.titel, m.link, m.quelle, m.zeit, MAX(m.punkte) AS punkte, MAX(m.stufe) AS stufe, e.quellen
        FROM meldungen m JOIN ereignisse e ON e.id = m.ereignis_id
        WHERE m.stufe >= 2
        GROUP BY m.ereignis_id
        ORDER BY stufe DESC, punkte DESC
        LIMIT 20
    """).fetchall()
    return [dict(z) for z in zeilen], datetime.now()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def kalender(watchlist_kuerzel):
    alle = list(dict.fromkeys(list(watchlist_kuerzel) + einstellungen.KALENDER_AKTIEN))
    termine = aktien.earnings_kalender(alle)
    with ThreadPoolExecutor(max_workers=8) as pool:
        namen = list(pool.map(aktien.firmenname, [k for _, k in termine]))
    return [(d, k, n) for (d, k), n in zip(termine, namen)], datetime.now()


@st.cache_data(ttl=3600, show_spinner=False)
def suchen(text):
    try:
        treffer = yf.Search(text, max_results=10, news_count=0).quotes
    except Exception:
        return []
    arten = {"EQUITY": "Aktie", "ETF": "ETF", "INDEX": "Index", "MUTUALFUND": "Fonds", "CRYPTOCURRENCY": "Krypto"}
    ergebnis = [{"kuerzel": t["symbol"], "name": t.get("longname") or t.get("shortname") or t["symbol"],
                 "art": arten.get(t.get("quoteType"), t.get("quoteType", "")), "boerse": t.get("exchDisp", "")}
                for t in treffer if t.get("quoteType") in arten]
    # Aktien und ETFs zuerst. Aktien: Yahoo-Reihenfolge (Heimatbörse zuerst, dort gibt es die meisten
    # Analystendaten). ETFs: Xetra-Listing bevorzugen (in Euro).
    return sorted(ergebnis, key=lambda t: (t["art"] not in ("Aktie", "ETF"),
                                           t["art"] == "ETF" and not t["kuerzel"].endswith(".DE")))


@st.cache_data(ttl=1800, show_spinner=False)
def stammdaten(kuerzel):
    try:
        return yf.Ticker(kuerzel).get_info() or {}
    except Exception:
        return {}


@st.cache_data(ttl=600, show_spinner=False)
def kursverlauf(kuerzel, zeitraum, abstand):
    try:
        df = yf.Ticker(kuerzel).history(period=zeitraum, interval=abstand)
        return df[["Close"]].reset_index().rename(columns={df.index.name or "Date": "Zeit", "Close": "Kurs"})
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=1800, show_spinner=False)
def analyse(kuerzel, name):
    return aktien.analysieren(kuerzel, name)


@st.cache_data(ttl=3600, show_spinner=False)
def fondsdaten(kuerzel):
    try:
        f = yf.Ticker(kuerzel).funds_data
        kosten = f.fund_operations
        ter = None
        if kosten is not None and kuerzel in kosten.columns and "Annual Report Expense Ratio" in kosten.index:
            ter = float(kosten.loc["Annual Report Expense Ratio", kuerzel])
        return {"positionen": f.top_holdings, "branchen": f.sector_weightings or {}, "ter": ter,
                "anbieter": (f.fund_overview or {}).get("family")}
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner=False)
def us_insider(kuerzel):
    try:
        df = yf.Ticker(kuerzel).insider_transactions
        if df is None or df.empty:
            return None
        df = df[pd.to_datetime(df["Start Date"]) >= pd.Timestamp.now() - pd.Timedelta(days=90)]
        df = df[df["Text"].fillna("").str.contains("Purchase|Sale")]
        return df
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner=False)
def us_grossanleger(kuerzel):
    try:
        return yf.Ticker(kuerzel).institutional_holders
    except Exception:
        return None


@st.cache_data(ttl=1800, show_spinner=False)
def deutsche_meldungen(name):
    return {"analysten": pflichtmeldungen.analysten(name, tage=90),
            "insider": pflichtmeldungen.insider(name, tage=180),
            "stimmrechte": pflichtmeldungen.stimmrechte(name, tage=365)}


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False, max_entries=5000)
def _uebersetzen_paket(texte):
    """Übersetzt mehrere Texte auf einmal ins Deutsche (kostenloser Google-Übersetzer).
    Klappt es nicht, kommen die Originaltexte zurück."""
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


def auf_deutsch(texte):
    """Übersetzt nur englische Texte; deutsche bleiben, wie sie sind. Gibt (text, wurde_uebersetzt) zurück."""
    englisch = [t for t in dict.fromkeys(texte) if t and not _UMLAUTE.search(t)]
    uebersetzt = {}
    for i in range(0, len(englisch), 25):  # in Paketen, damit die Anfrage nicht zu groß wird
        paket = englisch[i:i + 25]
        uebersetzt.update(zip(paket, _uebersetzen_paket(tuple(paket))))
    return [(uebersetzt.get(t, t), uebersetzt.get(t, t) != t) for t in texte]


def _google_news(suche, deutsch, anzahl=12):
    """Schlagzeilen von Google News, ohne Clickbait-Verlage, neueste zuerst."""
    basis = einstellungen.GOOGLE_DE if deutsch else einstellungen.GOOGLE_EN
    try:
        antwort = requests.get(basis + requests.utils.quote(suche),
                               headers={"User-Agent": "Mozilla/5.0 (MarktRadar)"}, timeout=15)
        eintraege = feedparser.parse(antwort.content).entries
    except Exception:
        return []
    ergebnis, gesehen = [], set()
    for e in eintraege:
        verlag = e.get("source", {}).get("title", "")
        if any(b.lower() in verlag.lower() for b in einstellungen.BLOCKIERTE_QUELLEN):
            continue
        titel = e.title[: -len(verlag) - 3] if verlag and e.title.endswith(" - " + verlag) else e.title
        if titel.lower() in gesehen:
            continue
        gesehen.add(titel.lower())
        zeit = e.get("published_parsed")
        ergebnis.append({"titel": titel, "link": e.get("link", ""), "quelle": verlag,
                         "zeit": datetime(*zeit[:6]) if zeit else None})
    return sorted(ergebnis, key=lambda x: x["zeit"] or datetime.min, reverse=True)[:anzahl]


@st.cache_data(ttl=900, show_spinner=False)
def firmen_news(name, deutsch):
    return _google_news(f'"{name}" when:7d', deutsch)


@st.cache_data(ttl=1800, show_spinner=False)
def analystenberichte(name):
    """Schlagzeilen über Analysten-Einschätzungen (Hoch-/Herabstufungen, Kursziele), deutsch + englisch."""
    de = _google_news(f'"{name}" (Analyst OR Analysten OR Kursziel OR hochgestuft OR abgestuft) when:30d', True, 10)
    en = _google_news(f'"{name}" (analyst OR "price target" OR upgrade OR downgrade) when:30d', False, 10)
    alle = sorted(de + en, key=lambda x: x["zeit"] or datetime.min, reverse=True)
    # seriöse Verlage nach oben, innerhalb davon nach Datum
    return sorted(alle, key=lambda x: not bewertung.ist_serioes(x["quelle"]))[:15]


# Große Firmen -> Kürzel (für den Analysten-Knopf neben den Nachrichten)
FIRMEN_KUERZEL = {
    "Adidas": "ADS.DE", "Airbus": "AIR.DE", "Allianz": "ALV.DE", "BASF": "BAS.DE", "Bayer": "BAYN.DE",
    "Beiersdorf": "BEI.DE", "BMW": "BMW.DE", "Brenntag": "BNR.DE", "Commerzbank": "CBK.DE",
    "Continental": "CON.DE", "Daimler Truck": "DTG.DE", "Deutsche Bank": "DBK.DE", "Deutsche Börse": "DB1.DE",
    "DHL": "DHL.DE", "Deutsche Telekom": "DTE.DE", "E.ON": "EOAN.DE", "Fresenius": "FRE.DE",
    "Hannover Rück": "HNR1.DE", "Heidelberg Materials": "HEI.DE", "Henkel": "HEN3.DE", "Infineon": "IFX.DE",
    "Mercedes": "MBG.DE", "Merck": "MRK.DE", "MTU": "MTX.DE", "Munich Re": "MUV2.DE", "Münchener Rück": "MUV2.DE",
    "Porsche": "P911.DE", "Qiagen": "QIA.DE", "Rheinmetall": "RHM.DE", "RWE": "RWE.DE", "SAP": "SAP.DE",
    "Siemens": "SIE.DE", "Symrise": "SY1.DE", "Volkswagen": "VOW3.DE", "VW": "VOW3.DE", "Vonovia": "VNA.DE",
    "Zalando": "ZAL.DE", "Sartorius": "SRT3.DE", "Scout24": "G24.DE", "GEA": "G1A.DE",
    "Apple": "AAPL", "Microsoft": "MSFT", "Nvidia": "NVDA", "Amazon": "AMZN", "Alphabet": "GOOGL",
    "Google": "GOOGL", "Meta": "META", "Tesla": "TSLA", "Broadcom": "AVGO", "Berkshire": "BRK-B",
    "JPMorgan": "JPM", "Eli Lilly": "LLY", "Visa": "V", "Mastercard": "MA", "Walmart": "WMT", "Exxon": "XOM",
    "UnitedHealth": "UNH", "Oracle": "ORCL", "Netflix": "NFLX", "Costco": "COST", "AMD": "AMD", "Intel": "INTC",
    "Boeing": "BA", "Goldman Sachs": "GS", "Bank of America": "BAC", "Coca-Cola": "KO", "Pfizer": "PFE",
    "Palantir": "PLTR", "TSMC": "TSM",
}
_DPA_NAMEN = {"Mercedes": "Mercedes-Benz", "Volkswagen": "VW Vz", "Münchener Rück": "Munich Re"}
_UMLAUTE = re.compile(r"[äöüß]|\b(der|die|das|und|nach|für|mit|wegen)\b", re.IGNORECASE)


def firmen_in_titel(titel):
    """Welche bekannten Firmen (große Firmen + Watchlist) kommen in der Überschrift vor?"""
    gefunden = {}
    for name, muster in bewertung._FIRMEN:
        if name in FIRMEN_KUERZEL and muster.search(titel):
            gefunden.setdefault(FIRMEN_KUERZEL[name], _DPA_NAMEN.get(name, name))
    for kuerzel, name in watchlist():
        if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", titel, re.IGNORECASE):
            gefunden.setdefault(kuerzel, name)
    return list(gefunden.items())[:3]


@st.cache_data(ttl=1800, show_spinner=False)
def stimmen_zur_meldung(titel):
    """Was sagen Analysten/Ökonomen zum Thema der Meldung? Sucht mit den wichtigsten Wörtern der Überschrift."""
    deutsch = bool(_UMLAUTE.search(titel))
    klein = titel.lower()
    # 1) Thema: Stichwörter, die der Radar schon kennt (z. B. "rate hike", "zölle", "gewinnwarnung")
    themen = [w.strip() for _, (punkte, woerter) in einstellungen.STICHWORT_GRUPPEN.items() if punkte >= 3
              for w in woerter if w in klein]
    # 2) Wer: Firmen aus dem Titel und bekannte Akteure (Fed, EZB, Trump, China ...)
    namen = [n for _, n in firmen_in_titel(titel)]
    namen += [w for w in _AKTEURE if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", titel, re.IGNORECASE)]
    namen = list(dict.fromkeys(namen))
    if not themen and not namen:
        return []
    zusatz = "(Analyst OR Analysten OR Ökonomen OR Experten)" if deutsch else "(analyst OR analysts OR economists)"
    teile = [f'"{w}"' for w in namen[:2]] + [f'"{w}"' for w in themen[:1]]
    treffer = _google_news(" ".join(teile) + f" {zusatz} when:4d", deutsch, 25)
    if len(teile) > 1:  # breiter: nur der wichtigste Teil
        treffer += _google_news(teile[-1] + (" " + teile[0] if namen else "") + f" {zusatz} when:4d", deutsch, 25)
    if deutsch and namen:  # bei deutschen Meldungen auch englische Analysten-Stimmen (dort gibt es mehr)
        en_namen = [{"Hormus": "Hormuz", "Russland": "Russia", "Öl": "oil", "EZB": "ECB"}.get(n, n) for n in namen[:2]]
        treffer += _google_news(" ".join(f'"{n}"' for n in en_namen) + " (analyst OR analysts OR economists) when:4d",
                                False, 25)
        themen = themen + [n.lower() for n in en_namen]

    # Nur Überschriften, die zum Thema gehören UND eine Einschätzung enthalten (Analyst, Bank erwartet ...)
    begriffe = [w.lower() for w in namen + themen]
    gesehen, ergebnis = {klein}, []
    for t in treffer:
        tl = t["titel"].lower()
        if tl in gesehen or not _EINSCHAETZUNG.search(t["titel"]) or not any(b in tl for b in begriffe):
            continue
        gesehen.add(tl)
        ergebnis.append(t)
    return sorted(ergebnis, key=lambda x: not bewertung.ist_serioes(x["quelle"]))[:8]


_AKTEURE = ["Fed", "Federal Reserve", "EZB", "ECB", "Bank of Japan", "Bank of England", "Bank of Canada",
            "Powell", "Lagarde", "Warsh", "Trump", "China", "Iran", "Israel", "Russland", "Russia", "Ukraine",
            "Opec", "Taiwan", "Japan", "Hormus", "Hormuz", "Treasury", "Bund", "Dollar", "Euro", "Gold",
            "Öl", "oil", "Bitcoin"]


_EINSCHAETZUNG = re.compile(
    r"analyst|economist|strateg|forecast|expects?\b|predict|outlook|warns|"
    r"analysten|ökonom|volkswirt|experte|erwartet|prognos|rechnet|sieht|warnt|einschätzung|"
    r"goldman|jpmorgan|morgan stanley|citi|bofa|bank of america|ubs|barclays|deutsche bank|commerzbank|"
    r"wells fargo|jefferies|bernstein|hsbc|nomura|\bing\b|dz bank|helaba|lbbw",
    re.IGNORECASE)


# ---------------------------------------------------------------------
#  Bausteine für die Anzeige
# ---------------------------------------------------------------------
def nachrichten_liste(eintraege, mit_stufe=False):
    teile = []
    titel_de = auf_deutsch([n["titel"] for n in eintraege])
    for n, (titel, uebersetzt) in zip(eintraege, titel_de):
        punkt = ""
        if mit_stufe:
            farbe = NEGATIV if n["stufe"] == 3 else "#D97706"
            punkt = f'<span class="punkt" style="background:{farbe}"></span>'
        meta = _meta_text(n) + (" · übersetzt" if uebersetzt else "")
        teile.append(f'<div class="zeile">{punkt}<a href="{html.escape(n["link"])}" target="_blank"'
                     f' title="{html.escape(n["titel"])}">{html.escape(titel)}</a>'
                     f'<div class="meta">{html.escape(meta)}</div></div>')
    st.markdown("".join(teile), unsafe_allow_html=True)


def _meta_text(n):
    meta = n.get("quelle") or ""
    if n.get("quellen"):
        anzahl = len(n["quellen"].split("|"))
        if anzahl > 1:
            meta += f" und {anzahl - 1} weitere"
    if n.get("zeit"):
        zeit = n["zeit"] if isinstance(n["zeit"], datetime) else datetime.fromtimestamp(n["zeit"])
        meta += f" · {zeit:%d.%m. %H:%M}"
    return meta


def kurz_analyse(kuerzel, name):
    """Kompakte Analysten-Sicht auf eine Firma (für den Analysten-Knopf)."""
    a = analyse(kuerzel, name)
    emp = (a.get("empfehlungen") or {}).get("jetzt")
    st.markdown(f"**{html.escape(name)}** · {kuerzel}")
    if emp and sum(emp.values()):
        analysten_balken(emp)
    z = a.get("kursziele")
    if z:
        abstand = (z["mean"] - z["current"]) / z["current"] * 100
        st.caption(f"Kursziel Ø {euro(z['mean'])} ({aktien.prozent(abstand)} zum Kurs), "
                   f"Spanne {euro(z['low'])} bis {euro(z['high'])}")
    aenderungen = a.get("aenderungen") or []
    for x in aenderungen[:4]:
        text = f"{x['datum']:%d.%m.} {x['firma']}: {x['art'].lstrip('⬆⬇ ')}"
        if x.get("nach"):
            text += f" '{x['nach']}'"
        if x.get("ziel_neu"):
            text += f", Ziel {euro(x['ziel_neu'], 0)}"
        st.caption(text)
    if not emp and not z and not aenderungen:
        st.caption("Keine Analystendaten verfügbar")
    if st.button("Alles zu dieser Aktie", key=f"zur_aktie_{kuerzel}", icon=":material/arrow_forward:"):
        aktie_oeffnen(kuerzel, name)


@st.dialog("Was Analysten sagen", width="large")
def analysten_dialog(titel):
    st.markdown(f"**{html.escape(auf_deutsch([titel])[0][0])}**")
    firmen = firmen_in_titel(titel)
    if firmen:
        st.markdown("##### Einschätzungen zu den genannten Firmen")
        with st.spinner("Hole Analystendaten ..."):
            for kuerzel, name in firmen:
                kurz_analyse(kuerzel, name)
                st.write("")
    st.markdown("##### Stimmen von Analysten und Ökonomen zum Thema")
    with st.spinner("Suche Einschätzungen ..."):
        stimmen = stimmen_zur_meldung(titel)
    if stimmen:
        nachrichten_liste(stimmen)
    else:
        st.caption("Zu diesem Thema wurden in den letzten Tagen keine Analysten-Einschätzungen gefunden")
    stand("Yahoo Finance, dpa-AFX und Google News, 4 Tage")
    st.caption("Nur Informationen, keine Anlageberatung")


def nachrichten_mit_knopf(eintraege, schluessel):
    """Nachrichtenliste, bei der neben jeder Meldung ein Analysten-Knopf steht."""
    titel_de = auf_deutsch([n["titel"] for n in eintraege])
    for i, (n, (titel, uebersetzt)) in enumerate(zip(eintraege, titel_de)):
        text, knopf = st.columns([5, 1], vertical_alignment="center")
        farbe = NEGATIV if n.get("stufe") == 3 else "#D97706"
        text.markdown(f'<div class="zeile-k"><span class="punkt" style="background:{farbe}"></span>'
                      f'<a href="{html.escape(n["link"])}" target="_blank" title="{html.escape(n["titel"])}">'
                      f'{html.escape(titel)}</a><div class="meta">{html.escape(_meta_text(n))}'
                      f'{" · übersetzt" if uebersetzt else ""}</div></div>', unsafe_allow_html=True)
        if knopf.button("Analysten", key=f"{schluessel}_{i}", icon=":material/insights:", type="tertiary"):
            analysten_dialog(n["titel"])


def aktie_oeffnen(kuerzel, name=None):
    st.session_state["auswahl"] = (kuerzel, name)
    st.session_state["suchtext"] = ""
    st.switch_page(SEITE_SUCHE)


def kurs_chart(df, hoehe=320):
    if df.empty:
        st.info("Kein Kursverlauf verfügbar")
        return
    unten = df["Kurs"].min() * 0.98
    basis = alt.Chart(df).encode(
        x=alt.X("Zeit:T", title=None, axis=alt.Axis(grid=False, labelColor=TEXT_LEISE, domainColor=LINIE,
                                                    tickColor=LINIE, labelFont="IBM Plex Mono", format="%d.%m.%y")),
        y=alt.Y("Kurs:Q", title=None, scale=alt.Scale(zero=False, domainMin=unten),
                axis=alt.Axis(gridColor="#F0F0F0", labelColor=TEXT_LEISE, domain=False, tickColor=LINIE,
                              labelFont="IBM Plex Mono",
                              labelExpr="replace(replace(replace(format(datum.value, ',.2~f'), ',', '#'), '.', ','), '#', '.')")),
        tooltip=[alt.Tooltip("Zeit:T", title="Datum", format="%d.%m.%Y %H:%M"),
                 alt.Tooltip("Kurs:Q", format=",.2f")],
    )
    flaeche = basis.mark_area(color=AKZENT, opacity=0.08).encode(y2=alt.datum(unten))
    linie = basis.mark_line(color=AKZENT, strokeWidth=2)
    st.altair_chart((flaeche + linie).properties(height=hoehe).configure_view(strokeWidth=0),
                    use_container_width=True)


def analysten_balken(emp):
    df = pd.DataFrame([
        {"Einschätzung": "Kaufen", "Anzahl": emp["kaufen"], "Reihe": 0},
        {"Einschätzung": "Halten", "Anzahl": emp["halten"], "Reihe": 1},
        {"Einschätzung": "Verkaufen", "Anzahl": emp["verkaufen"], "Reihe": 2},
    ])
    chart = alt.Chart(df).mark_bar(height=20, cornerRadius=4).encode(
        x=alt.X("sum(Anzahl):Q", stack="normalize", axis=None),
        color=alt.Color("Einschätzung:N", legend=None,
                        scale=alt.Scale(domain=["Kaufen", "Halten", "Verkaufen"], range=[AKZENT, "#C8C8C8", "#B4533E"])),
        order=alt.Order("Reihe:Q"),
        tooltip=["Einschätzung", "Anzahl"],
    ).properties(height=28).configure_view(strokeWidth=0)
    st.altair_chart(chart, use_container_width=True)
    st.markdown(f'<div class="meta"><span class="punkt" style="background:{AKZENT}"></span>{emp["kaufen"]} Kaufen'
                f'&nbsp;&nbsp;&nbsp;<span class="punkt" style="background:#C8C8C8"></span>{emp["halten"]} Halten'
                f'&nbsp;&nbsp;&nbsp;<span class="punkt" style="background:#B4533E"></span>{emp["verkaufen"]} Verkaufen'
                f'</div>', unsafe_allow_html=True)


def kennzahl(spalte, label, wert):
    spalte.markdown(f'<div class="kennzahl-label">{html.escape(label)}</div>'
                    f'<div class="kennzahl-wert">{html.escape(wert)}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------
#  Detailansicht einer Aktie / eines ETFs
# ---------------------------------------------------------------------
ZEITRAEUME = {"1 Tag": ("1d", "5m"), "1 Monat": ("1mo", "1d"), "6 Monate": ("6mo", "1d"),
              "1 Jahr": ("1y", "1d"), "5 Jahre": ("5y", "1wk")}


def detail(kuerzel, name=None):
    info = stammdaten(kuerzel)
    art = info.get("quoteType", "")
    name = name or info.get("longName") or info.get("shortName") or kuerzel
    waehrung = info.get("currency", "")
    deutsch = aktien.ist_deutsch(kuerzel)

    st.title(name)
    teile = [kuerzel, info.get("fullExchangeName") or info.get("exchange", ""), waehrung]
    st.caption(" · ".join(t for t in teile if t))

    kurs = info.get("regularMarketPrice") or info.get("currentPrice")
    vorher = info.get("regularMarketPreviousClose") or info.get("previousClose")
    aenderung = (kurs - vorher) / vorher * 100 if kurs and vorher else None

    a, suchname = None, name
    if art == "EQUITY":
        suchname = pflichtmeldungen.kurzname(name) if deutsch else name
        with st.spinner("Hole Analysten- und Quartalsdaten ..."):
            a = analyse(kuerzel, suchname)
        das_wichtigste(info, a, kurs, aenderung, waehrung)
    elif kurs:
        st.metric("Kurs", f"{euro(kurs)} {waehrung}",
                  f"{aktien.prozent(aenderung)} zum Vortag" if aenderung is not None else None)

    zeitraum = st.segmented_control("Zeitraum", list(ZEITRAEUME), default="1 Jahr", label_visibility="collapsed",
                                    key=f"zeitraum_{kuerzel}") or "1 Jahr"
    kurs_chart(kursverlauf(kuerzel, *ZEITRAEUME[zeitraum]))
    stand("Yahoo Finance, ca. 15 Min. verzögert")

    if art == "ETF" or art == "MUTUALFUND":
        etf_ansicht(kuerzel, info, name)
    elif art == "EQUITY":
        aktien_ansicht(kuerzel, info, suchname, deutsch, a)
    else:
        st.subheader("Nachrichten")
        news = firmen_news(name, deutsch)
        nachrichten_liste(news) if news else st.caption("Keine Nachrichten in den letzten 7 Tagen")


BRANCHEN = {"Technology": "Technologie", "Financial Services": "Finanzen", "Healthcare": "Gesundheit",
            "Industrials": "Industrie", "Consumer Cyclical": "Konsum (zyklisch)", "Energy": "Energie",
            "Communication Services": "Kommunikation", "Consumer Defensive": "Konsum (Basis)",
            "Basic Materials": "Rohstoffe", "Utilities": "Versorger", "Real Estate": "Immobilien"}


def das_wichtigste(info, a, kurs, aenderung, waehrung):
    """Die wichtigsten Fakten auf einen Blick, als Karte ganz oben."""
    felder = []
    if kurs:
        farbe = POSITIV if (aenderung or 0) >= 0 else NEGATIV
        zusatz = f'<div class="k-zusatz" style="color:{farbe}">{aktien.prozent(aenderung)} zum Vortag</div>' \
            if aenderung is not None else ""
        felder.append(("Kurs", f"{euro(kurs)} {waehrung}", zusatz))
    emp = (a.get("empfehlungen") or {}).get("jetzt")
    if emp and sum(emp.values()):
        gesamt = sum(emp.values())
        felder.append(("Analysten", f"{emp['kaufen']} von {gesamt} Kaufen",
                       f'<div class="k-zusatz">{emp["halten"]} Halten · {emp["verkaufen"]} Verkaufen</div>'))
    z = a.get("kursziele")
    if z:
        abstand = (z["mean"] - z["current"]) / z["current"] * 100
        felder.append(("Kursziel Ø", euro(z["mean"]),
                       f'<div class="k-zusatz">{aktien.prozent(abstand)} zum Kurs</div>'))
    if a.get("naechste_zahlen"):
        tage = (a["naechste_zahlen"] - date.today()).days
        felder.append(("Nächste Zahlen", f"{a['naechste_zahlen']:%d.%m.%Y}", f'<div class="k-zusatz">in {tage} Tagen</div>'))
    if a.get("quartale"):
        q = a["quartale"][-1]
        ergebnis = "besser als erwartet" if q["eps"] > q["erwartung"] else \
            "schlechter als erwartet" if q["eps"] < q["erwartung"] else "wie erwartet"
        abw = f" ({aktien.prozent(q['ueberraschung'])})" if q["ueberraschung"] is not None else ""
        felder.append(("Letzte Zahlen", f"{q['quartal']:%m/%Y}", f'<div class="k-zusatz">{ergebnis}{abw}</div>'))
    if info.get("marketCap"):
        felder.append(("Börsenwert", aktien.gross(info["marketCap"]), ""))
    if info.get("trailingPE"):
        felder.append(("KGV", euro(info["trailingPE"], 1), '<div class="k-zusatz">Kurs ÷ Gewinn je Aktie</div>'))
    if info.get("dividendYield"):
        felder.append(("Dividende", f"{euro(info['dividendYield'], 2)} %", '<div class="k-zusatz">Rendite pro Jahr</div>'))
    if info.get("fiftyTwoWeekLow"):
        felder.append(("52 Wochen", f"{euro(info['fiftyTwoWeekLow'], 0)} – {euro(info['fiftyTwoWeekHigh'], 0)}",
                       '<div class="k-zusatz">Tiefst- und Höchstkurs</div>'))
    if info.get("sector"):
        felder.append(("Branche", BRANCHEN.get(info["sector"], info["sector"]), ""))

    st.markdown("##### Das Wichtigste")
    st.markdown('<div class="karte">' + "".join(
        f'<div><div class="k-label">{label}</div><div class="k-wert">{html.escape(wert)}</div>{zusatz}</div>'
        for label, wert, zusatz in felder) + "</div>", unsafe_allow_html=True)
    if info.get("longBusinessSummary"):
        with st.expander("Was macht die Firma?"):
            st.write(auf_deutsch([" ".join(info["longBusinessSummary"].split())])[0][0])
            st.caption("Automatisch übersetzt")
            if info.get("website"):
                st.caption(info["website"])


def aktien_ansicht(kuerzel, info, suchname, deutsch, a):
    tab_ana, tab_berichte, tab_zahlen, tab_insider, tab_news = st.tabs(
        ["Analysten", "Analystenberichte", "Quartalszahlen", "Insider und Großanleger", "Nachrichten"])

    with tab_berichte:
        st.caption("Schlagzeilen zu Hoch- und Herabstufungen, Kurszielen und Analysten-Kommentaren der "
                   "letzten 30 Tage. Seriöse Verlage stehen oben.")
        with st.spinner("Suche Analystenberichte ..."):
            berichte = analystenberichte(suchname)
        nachrichten_liste(berichte) if berichte else st.caption("Keine Analystenberichte gefunden")
        stand("Google News, deutsch und englisch, 30 Tage")

    with tab_ana:
        links, rechts = st.columns([3, 2], gap="large")
        with links:
            emp = a["empfehlungen"]
            if emp and emp["jetzt"] and sum(emp["jetzt"].values()):
                st.markdown("**Einschätzungen der Analysten**")
                analysten_balken(emp["jetzt"])
                v = emp["vormonat"]
                if v and v != emp["jetzt"]:
                    st.caption(f"Vormonat: {v['kaufen']} Kaufen, {v['halten']} Halten, {v['verkaufen']} Verkaufen")
            else:
                st.caption("Keine Gesamt-Einschätzung verfügbar")
        with rechts:
            z = a["kursziele"]
            if z:
                abstand = (z["mean"] - z["current"]) / z["current"] * 100
                st.markdown("**Kursziele**")
                kennzahl(st, "Durchschnitt", f"{euro(z['mean'])} ({aktien.prozent(abstand)} zum Kurs)")
                st.caption(f"Spanne {euro(z['low'])} bis {euro(z['high'])}")
        stand("Yahoo Finance")

        st.markdown("**Einzelne Änderungen**")
        if deutsch:
            liste = deutsche_meldungen(suchname)["analysten"]
            quelle = "dpa-AFX-Schlagzeilen über Google News, 90 Tage"
        else:
            liste = a["aenderungen"]
            quelle = f"Yahoo Finance, {einstellungen.ANALYSTEN_TAGE} Tage"
        if liste:
            st.dataframe(pd.DataFrame([{
                "Datum": x["datum"].strftime("%d.%m.%Y"), "Bank": x["firma"], "Art": x["art"].lstrip("⬆⬇ "),
                "Einstufung": (f"{x['von']} → {x['nach']}" if x["von"] else x["nach"]),
                "Kursziel": f"{euro(x['ziel_neu'], 0)}" + (f" (vorher {euro(x['ziel_alt'], 0)})"
                                                         if x.get("ziel_alt") and x["ziel_alt"] != x["ziel_neu"] else "")
                if x["ziel_neu"] else "–",
            } for x in liste]), hide_index=True, use_container_width=True)
        else:
            st.caption("Keine Änderungen im Zeitraum gefunden")
        stand(quelle)

    with tab_zahlen:
        links, rechts = st.columns(2, gap="large")
        with links:
            st.markdown("**Nächste Quartalszahlen**")
            if a["naechste_zahlen"]:
                tage = (a["naechste_zahlen"] - date.today()).days
                kennzahl(st, "Termin", f"{a['naechste_zahlen']:%d.%m.%Y} (in {tage} Tagen)")
                erw = a["erwartung"]
                if erw.get("eps") is not None:
                    text = f"Erwartet: Gewinn je Aktie {euro(erw['eps'])}"
                    if erw.get("umsatz"):
                        text += f", Umsatz {aktien.gross(erw['umsatz'])}"
                    if erw.get("analysten"):
                        text += f" ({erw['analysten']} Analysten)"
                    st.caption(text)
            else:
                st.caption("Kein Termin bekannt")
        with rechts:
            n = a["nach_zahlen"]
            if n:
                st.markdown("**Gerade gemeldet**")
                text = f"{n['datum']:%d.%m.%Y}: Gewinn je Aktie {euro(n['eps'])}"
                if n["erwartung"] is not None:
                    text += f", erwartet {euro(n['erwartung'])}"
                kennzahl(st, "Ergebnis", text)
                if n["reaktion"]:
                    st.caption(f"Kursreaktion am {n['reaktion']['tag']:%d.%m.}: {aktien.prozent(n['reaktion']['prozent'])}")

        if a["quartale"]:
            st.markdown("**Letzte Quartale: Gewinn je Aktie gegen Erwartung**")
            umsaetze = dict(a["umsaetze"])
            st.dataframe(pd.DataFrame([{
                "Quartal": f"{q['quartal']:%m/%Y}", "Gewinn je Aktie": euro(q["eps"]), "Erwartet": euro(q["erwartung"]),
                "Abweichung": aktien.prozent(q["ueberraschung"]) if q["ueberraschung"] is not None else "–",
                "Ergebnis": "besser" if q["eps"] > q["erwartung"] else "schlechter" if q["eps"] < q["erwartung"] else "wie erwartet",
            } for q in reversed(a["quartale"])]), hide_index=True, use_container_width=True)
            if umsaetze:
                st.caption("Umsatz je Quartal: " + " → ".join(aktien.gross(v) for v in umsaetze.values()))
        stand("Yahoo Finance")

    with tab_insider:
        if deutsch:
            m = deutsche_meldungen(suchname)
            st.markdown("**Geschäfte von Vorstand und Aufsichtsrat (Directors' Dealings)**")
            if m["insider"]:
                st.dataframe(pd.DataFrame([{"Datum": x["datum"].strftime("%d.%m.%Y"), "Person": x["person"],
                                            "Art": x["art"], "Meldung": x["link"]} for x in m["insider"]]),
                             hide_index=True, use_container_width=True,
                             column_config={"Meldung": st.column_config.LinkColumn(display_text="öffnen")})
            else:
                st.caption("Keine Meldungen in den letzten 180 Tagen gefunden")
            st.markdown("**Stimmrechtsmitteilungen (Großanleger über oder unter 3, 5, 10 % ...)**")
            if m["stimmrechte"]:
                st.dataframe(pd.DataFrame([{"Datum": x["datum"].strftime("%d.%m.%Y"), "Meldung": x["link"]}
                                           for x in m["stimmrechte"]]),
                             hide_index=True, use_container_width=True,
                             column_config={"Meldung": st.column_config.LinkColumn(display_text="öffnen")})
            else:
                st.caption("Keine Mitteilungen in den letzten 12 Monaten gefunden")
            stand("Pflichtmeldungen EQS-DD und EQS-PVR über Google News")
        else:
            st.markdown("**Insider-Käufe und -Verkäufe (90 Tage)**")
            df = us_insider(kuerzel)
            if df is not None and not df.empty:
                st.dataframe(pd.DataFrame({
                    "Datum": pd.to_datetime(df["Start Date"]).dt.strftime("%d.%m.%Y"),
                    "Person": df["Insider"], "Position": df["Position"],
                    "Art": df["Text"].str.contains("Purchase").map({True: "Kauf", False: "Verkauf"}),
                    "Aktien": df["Shares"].map(lambda v: euro(v, 0)),
                    "Wert": df["Value"].map(lambda v: aktien.gross(v) if pd.notna(v) and v else "–"),
                }), hide_index=True, use_container_width=True)
            else:
                st.caption("Keine Käufe oder Verkäufe in den letzten 90 Tagen")
            st.markdown("**Größte Fonds**")
            g = us_grossanleger(kuerzel)
            if g is not None and not g.empty:
                st.dataframe(pd.DataFrame({
                    "Fonds": g["Holder"], "Anteil": g["pctHeld"].map(lambda v: f"{euro(v * 100, 2)} %"),
                    "Veränderung": g["pctChange"].map(lambda v: aktien.prozent(v * 100)),
                    "Stand": pd.to_datetime(g["Date Reported"]).dt.strftime("%d.%m.%Y"),
                }), hide_index=True, use_container_width=True)
            else:
                st.caption("Keine Daten")
            stand("Yahoo Finance (SEC Form 4 und 13F)")

    with tab_news:
        news = firmen_news(suchname, deutsch)
        nachrichten_liste(news) if news else st.caption("Keine Nachrichten in den letzten 7 Tagen")
        stand("Google News, 7 Tage")


def etf_ansicht(kuerzel, info, name):
    f = fondsdaten(kuerzel)
    s = st.columns(3)
    kennzahl(s[0], "Laufende Kosten (TER)", f"{euro(f['ter'] * 100, 2)} %" if f and f["ter"] is not None else "–")
    kennzahl(s[1], "Fondsvolumen", aktien.gross(info["totalAssets"]) if info.get("totalAssets") else "–")
    kennzahl(s[2], "Anbieter", (f or {}).get("anbieter") or info.get("fundFamily") or "–")
    st.write("")
    if not f:
        st.info("Für diesen Fonds liefert Yahoo keine Zusammensetzung")
        return
    links, rechts = st.columns([3, 2], gap="large")
    with links:
        st.markdown("**Größte Positionen**")
        pos = f["positionen"]
        if pos is not None and not pos.empty:
            df = pos.reset_index().rename(columns={"Symbol": "Kürzel", "Name": "Firma", "Holding Percent": "Anteil"})
            df["Anteil"] = df["Anteil"] * 100
            st.dataframe(df[["Firma", "Kürzel", "Anteil"]], hide_index=True, use_container_width=True,
                         column_config={"Anteil": st.column_config.ProgressColumn(
                             format="%.2f %%", min_value=0, max_value=float(df["Anteil"].max()) * 1.1)})
        else:
            st.caption("Für diesen Fonds liefert Yahoo keine Einzelpositionen. Tipp: dieselbe Indexsorte von "
                       "einem anderen Anbieter (z. B. iShares) zeigt sie oft")
    with rechts:
        st.markdown("**Branchen**")
        namen = {"technology": "Technologie", "financial_services": "Finanzen", "healthcare": "Gesundheit",
                 "industrials": "Industrie", "consumer_cyclical": "Konsum (zyklisch)",
                 "communication_services": "Kommunikation", "consumer_defensive": "Konsum (Basis)",
                 "energy": "Energie", "basic_materials": "Rohstoffe", "utilities": "Versorger",
                 "realestate": "Immobilien"}
        b = sorted(((namen.get(k, k), v * 100) for k, v in f["branchen"].items() if v), key=lambda x: -x[1])
        if b:
            df = pd.DataFrame(b, columns=["Branche", "Anteil"])
            st.dataframe(df, hide_index=True, use_container_width=True,
                         column_config={"Anteil": st.column_config.ProgressColumn(
                             format="%.1f %%", min_value=0, max_value=float(df["Anteil"].max()) * 1.1)})
    stand("Yahoo Finance, Fondsdaten")
    st.caption("Analysten bewerten einzelne Firmen, nicht ETFs – deshalb gibt es hier keine Einschätzungen.")
    st.subheader("Nachrichten")
    news = firmen_news(name, False)
    nachrichten_liste(news) if news else st.caption("Keine Nachrichten in den letzten 7 Tagen")


# ---------------------------------------------------------------------
#  Seiten
# ---------------------------------------------------------------------
def seite_ueberblick():
    st.title(f"Überblick, {datetime.now():%d.%m.%Y}")
    if PASSWORT_NOETIG and not st.query_params.get("zugang"):  # mit Passwort angemeldet -> Direkt-Link anbieten
        direkt_link()

    with st.form("schnellsuche", border=False):
        feld, knopf = st.columns([5, 1], vertical_alignment="bottom")
        text = feld.text_input("Aktie oder ETF suchen", placeholder="z. B. Nvidia, SAP, MSCI World")
        if knopf.form_submit_button("Suchen", icon=":material/search:", use_container_width=True) and text.strip():
            st.session_state["suchtext"] = text.strip()
            st.session_state["auswahl"] = None
            st.switch_page(SEITE_SUCHE)

    kurse = tageskurse(tuple(UEBERBLICK_WERTE))
    kacheln = []
    for k, name in UEBERBLICK_WERTE.items():
        wert = kurse.get(k)
        if wert:
            kurs, prozent, _ = wert
            farbe = POSITIV if prozent >= 0 else NEGATIV
            zahl = euro(kurs, 4 if k == "EURUSD=X" else 0 if kurs > 1000 else 2)
            kacheln.append(f'<div><div class="k-label">{name}</div><div class="k-wert">{zahl}</div>'
                           f'<div class="k-zusatz" style="color:{farbe}">{aktien.prozent(prozent)}</div></div>')
    st.markdown('<div class="kurse">' + "".join(kacheln) + "</div>", unsafe_allow_html=True)
    stand("Yahoo Finance, ca. 15 Min. verzögert, Veränderung zum Vortag")

    links, rechts = st.columns([2, 1], gap="large")
    with links:
        st.subheader("Wichtigste Nachrichten, 24 Stunden")
        st.caption("Tipp: „Analysten“ neben einer Meldung zeigt, was Analysten dazu sagen")
        with st.spinner("Lese die Nachrichtenquellen ..."):
            news, zeit = nachrichten_lage()
        if news:
            nachrichten_mit_knopf(news[:12], "news")
        else:
            st.caption("Keine wichtigen Ereignisse")
        st.markdown(f'<div class="meta"><span class="punkt" style="background:{NEGATIV}"></span>Sofort-Alarm'
                    f'&nbsp;&nbsp;&nbsp;<span class="punkt" style="background:#D97706"></span>wichtig</div>',
                    unsafe_allow_html=True)
        stand("gleiche Bewertung wie der Telegram-Radar", zeit)
    with rechts:
        st.subheader("Quartalszahlen bald")
        eigene = {k for k, _ in watchlist()}
        with st.spinner("Hole Termine ..."):
            termine, zeit = kalender(tuple(sorted(eigene)))
        if termine:
            zeilen = []
            for datum, k, name in termine:
                marke = f'<span class="punkt" style="background:{AKZENT}"></span>' if k in eigene else ""
                zeilen.append(f'<div class="zeile">{marke}{html.escape(name)}'
                              f'<div class="meta">{aktien.WOCHENTAGE[datum.weekday()]} {datum:%d.%m.} · {html.escape(k)}</div></div>')
            st.markdown("".join(zeilen), unsafe_allow_html=True)
        else:
            st.caption(f"Keine Termine in den nächsten {einstellungen.EARNINGS_TAGE_VORAUS} Tagen")
        stand("Yahoo Finance · Punkt = deine Watchlist", zeit)

        st.subheader("Zuletzt an Telegram")
        daten, hinweis = archiv_laden()
        eintraege = (daten or {}).get("eintraege", [])[-4:]
        if eintraege:
            eintraege = list(reversed(eintraege))
            titel_de = auf_deutsch([e["titel"] for e in eintraege])
            st.markdown("".join(
                f'<div class="zeile">{html.escape(t)}<div class="meta">'
                f'{ARTEN.get(e["art"], e["art"])} · {datetime.fromtimestamp(e["zeit"]):%d.%m. %H:%M}</div></div>'
                for e, (t, _) in zip(eintraege, titel_de)), unsafe_allow_html=True)
        else:
            st.caption(hinweis or "Noch nichts archiviert")


def seite_suche():
    st.title("Aktie oder ETF suchen")
    text = st.text_input("Name, Kürzel oder ISIN", placeholder="z. B. Siemens, Apple, MSCI World, DE0007164600",
                         key="suchtext")
    auswahl = st.session_state.get("auswahl")
    if text:
        treffer = suchen(text.strip())
        if not treffer:
            st.caption("Nichts gefunden. Tipp: den Namen anders schreiben oder das Kürzel nehmen")
            return
        beschriftung = {f"{t['name']} · {t['kuerzel']} · {t['art']} · {t['boerse']}": t for t in treffer}
        wahl = st.selectbox("Treffer", list(beschriftung), label_visibility="collapsed")
        auswahl = (beschriftung[wahl]["kuerzel"], None)
    if auswahl:
        st.divider()
        detail(*auswahl)
    elif not text:
        st.caption("Oder direkt eine Aktie aus deiner Watchlist öffnen:")
        knoepfe = st.columns(4)
        for i, (k, name) in enumerate(watchlist()):
            if knoepfe[i % 4].button(name, key=f"wl_{k}", use_container_width=True):
                st.session_state["auswahl"] = (k, name)
                st.rerun()


def seite_watchlist():
    st.title("Deine Watchlist")
    liste = watchlist()
    if not liste:
        st.caption("Keine Watchlist gefunden")
        return
    with st.spinner("Hole Daten zu deinen Aktien ..."):
        kurse = tageskurse(tuple(k for k, _ in liste))
        with ThreadPoolExecutor(max_workers=4) as pool:
            analysen = list(pool.map(lambda kn: analyse(kn[0], kn[1]), liste))
    zeilen = []
    for (k, name), a in zip(liste, analysen):
        kurs = kurse.get(k)
        emp = (a.get("empfehlungen") or {}).get("jetzt") or {}
        z = a.get("kursziele")
        zeilen.append({
            "Name": name, "Kürzel": k,
            "Kurs": euro(kurs[0]) if kurs else "–",
            "Heute": aktien.prozent(kurs[1]) if kurs else "–",
            "Nächste Zahlen": f"{a['naechste_zahlen']:%d.%m.%Y}" if a.get("naechste_zahlen") else "–",
            "Analysten (K/H/V)": f"{emp.get('kaufen', 0)} / {emp.get('halten', 0)} / {emp.get('verkaufen', 0)}" if emp else "–",
            "Kursziel Ø": f"{euro(z['mean'])} ({aktien.prozent((z['mean'] - z['current']) / z['current'] * 100)})" if z else "–",
        })
    ereignis = st.dataframe(pd.DataFrame(zeilen), hide_index=True, use_container_width=True,
                            on_select="rerun", selection_mode="single-row")
    stand("Yahoo Finance · Zeile anklicken für Details")
    gewaehlt = ereignis.selection.rows
    if gewaehlt:
        k, name = liste[gewaehlt[0]]
        st.divider()
        detail(k, name)
    st.caption("Watchlist ändern: watchlist.txt auf dem PC bearbeiten und github_einrichten.py ausführen. "
               "Nach dem nächsten Radar-Lauf erscheint sie hier.")


ARTEN = {"alarm": "Markt-Alarm", "index": "Index-Alarm", "bericht": "Tagesbericht"}
_ERLAUBT = re.compile(r'(<b>|</b>|<i>|</i>|</a>|<a href="[^"]*">)')


def telegram_html(text):
    """Telegram-Text sicher anzeigen: nur fett, kursiv und Links bleiben, alles andere wird zu Text."""
    teile = []
    for stueck in _ERLAUBT.split(text):
        if not stueck:
            continue
        if _ERLAUBT.fullmatch(stueck):
            if stueck.startswith("<a "):
                ziel = html.unescape(stueck[9:-2])
                if not ziel.startswith(("https://", "http://")):
                    continue
                stueck = f'<a href="{html.escape(ziel)}" target="_blank">'
            teile.append(stueck)
        else:
            teile.append(html.escape(html.unescape(stueck)))
    return "".join(teile).replace("\n", "<br>")


def seite_archiv():
    st.title("Archiv")
    daten, hinweis = archiv_laden()
    if hinweis:
        st.caption(hinweis)
    eintraege = list(reversed((daten or {}).get("eintraege", [])))
    art = st.segmented_control("Art", ["Alle", "Markt-Alarm", "Index-Alarm", "Tagesbericht"], default="Alle",
                               label_visibility="collapsed") or "Alle"
    suche = st.text_input("Im Archiv suchen", placeholder="z. B. Nvidia, Zinsen, Zölle")
    if art != "Alle":
        eintraege = [e for e in eintraege if ARTEN.get(e["art"]) == art]
    if suche:
        eintraege = [e for e in eintraege if suche.lower() in (e["titel"] + " " + e["html"]).lower()]
    st.caption(f"{len(eintraege)} Nachrichten")
    if not eintraege:
        st.caption("Archiviert wird ab dem Tag, an dem die Plattform eingerichtet wurde")
    for e in eintraege[:200]:
        zeit = datetime.fromtimestamp(e["zeit"])
        with st.expander(f"{zeit:%d.%m.%Y %H:%M} · {ARTEN.get(e['art'], e['art'])} · {e['titel'][:90]}",
                         expanded=False):
            st.markdown(f'<div class="archiv">{telegram_html(e["html"])}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------
#  Start
# ---------------------------------------------------------------------
anmelden()
watchlist()  # setzt die Watchlist für die Bewertung

SEITE_SUCHE = st.Page(seite_suche, title="Suche", icon=":material/search:", url_path="suche")
seiten = [
    st.Page(seite_ueberblick, title="Überblick", icon=":material/dashboard:", url_path="ueberblick", default=True),
    SEITE_SUCHE,
    st.Page(seite_watchlist, title="Watchlist", icon=":material/bookmark:", url_path="watchlist"),
    st.Page(seite_archiv, title="Archiv", icon=":material/inventory_2:", url_path="archiv"),
]
seite = st.navigation(seiten, position="top")  # Menü oben (PC)

# Auf dem Handy versteckt Streamlit das Menü – deshalb dort eine eigene Leiste oben
with st.container(key="menue"):
    for spalte, s in zip(st.columns(len(seiten)), seiten):
        spalte.page_link(s, label=s.title, icon=s.icon)
seite.run()

st.divider()
fuss, neu = st.columns([4, 1], vertical_alignment="center")
fuss.caption("Markt-Radar · Nur Informationen, keine Anlageberatung · Kurse ca. 15 Min. verzögert")
if neu.button("Daten neu laden", icon=":material/refresh:", type="tertiary"):
    st.cache_data.clear()
    st.rerun()
