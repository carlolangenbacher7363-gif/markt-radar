# =====================================================================
#  EINSTELLUNGEN – hier kannst du alles anpassen, ohne den Rest zu verstehen.
#
#  Die Idee hinter der Bewertung (abgeschaut bei Investing.com & Co.):
#  Jede Meldung bekommt Punkte. Aus den Punkten wird eine Stufe:
#     Stufe 3 = "sehr wichtig"  -> sofort Telegram-Alarm
#     Stufe 2 = "wichtig"       -> kommt in den täglichen Bericht
#     Stufe 1 = "unwichtig"     -> wird nur gespeichert
# =====================================================================

# Wie oft sollen die Nachrichten abgerufen werden? (in Minuten)
ABRUF_ALLE_MINUTEN = 3

# Ab wie vielen Punkten welche Stufe?
PUNKTE_FUER_ALARM = 8     # Stufe 3
PUNKTE_FUER_BERICHT = 4   # Stufe 2

# Ein Sofort-Alarm nur für Meldungen, die höchstens so alt sind (Stunden).
# So wirst du nach einem Neustart nicht mit alten Nachrichten überflutet.
ALARM_MAX_ALTER_STUNDEN = 3

# Index-Alarm: Bei welchen Tagesbewegungen (in Prozent) soll gewarnt werden?
INDEX_SCHWELLEN_PROZENT = [2, 3, 4, 5]
INDIZES = {
    "^GDAXI": "DAX",
    "^GSPC": "S&P 500",
    "^NDX": "Nasdaq 100",
}

# ---------------------------------------------------------------------
#  NACHRICHTENQUELLEN (alle kostenlos, getestet am 06.12.2026)
#  "offiziell" = Primärquelle (Zentralbank / Pflichtmitteilung) -> Bonuspunkte
# ---------------------------------------------------------------------
GOOGLE_EN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
GOOGLE_DE = "https://news.google.com/rss/search?hl=de&gl=DE&ceid=DE:de&q="

QUELLEN = [
    # --- Deutsch ---
    {"name": "Tagesschau", "url": "https://www.tagesschau.de/wirtschaft/index~rss2.xml"},
    {"name": "Handelsblatt", "url": "https://www.handelsblatt.com/contentexport/feed/schlagzeilen"},
    {"name": "Handelsblatt Finanzen", "url": "https://www.handelsblatt.com/contentexport/feed/finanzen"},
    {"name": "FAZ", "url": "https://www.faz.net/rss/aktuell/wirtschaft/"},
    {"name": "Spiegel", "url": "https://www.spiegel.de/wirtschaft/index.rss"},
    # Ad-hoc-Mitteilungen: Pflichtmeldungen deutscher Firmen (Gewinnwarnung, Vorstandswechsel ...)
    {"name": "Ad-hoc", "url": GOOGLE_DE + "%22EQS-Adhoc%22+when:1d", "offiziell": True},
    {"name": "Google DE Markt", "url": GOOGLE_DE + "DAX+Börse+when:1d"},
    {"name": "Google DE Gewinnwarnung", "url": GOOGLE_DE + "Gewinnwarnung+OR+Prognosesenkung+when:1d"},
    # --- Englisch ---
    {"name": "CNBC", "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"},
    {"name": "CNBC Markets", "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"},
    {"name": "MarketWatch", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
    {"name": "BBC Business", "url": "https://feeds.bbci.co.uk/news/business/rss.xml"},
    {"name": "NYT Business", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml"},
    {"name": "Google EN Markt", "url": GOOGLE_EN + "stock+market+when:1d"},
    {"name": "Google EN Fed", "url": GOOGLE_EN + "Federal+Reserve+rate+when:1d"},
    {"name": "Google EN Zölle", "url": GOOGLE_EN + "tariffs+when:1d"},
    {"name": "Google EN CEO", "url": GOOGLE_EN + "CEO+%22steps+down%22+OR+ousted+OR+fired+when:1d"},
    {"name": "Google EN Firmen", "url": GOOGLE_EN + "%22profit+warning%22+OR+%22cuts+guidance%22+OR+bankruptcy+OR+acquire+when:1d"},
    # --- Offizielle Quellen ---
    {"name": "Fed", "url": "https://www.federalreserve.gov/feeds/press_monetary.xml", "offiziell": True},
    {"name": "EZB", "url": "https://www.ecb.europa.eu/rss/press.html", "offiziell": True},
]

# ---------------------------------------------------------------------
#  STICHWÖRTER mit Punkten
#  Groß-/Kleinschreibung egal. Ein Wort passt auch, wenn es der ANFANG
#  eines längeren Wortes ist: "zinsentscheid" findet auch "Zinsentscheidung".
#  Jede Gruppe zählt pro Meldung nur einmal.
# ---------------------------------------------------------------------
STICHWORT_GRUPPEN = {
    "Zentralbank": (5, [
        "zinsentscheid", "leitzins", "zinssenkung", "zinserhöhung", "geldpolitische beschlüsse",
        "monetary policy decision", "rate cut", "rate hike", "cuts rates", "raises rates",
        "holds rates", "fomc", "fed decision", "federal reserve issues fomc statement",
        "ezb senkt", "ezb erhöht", "ecb cuts", "ecb raises", "ecb holds",
    ]),
    "Konjunkturdaten": (3, [
        "inflationsrate", "verbraucherpreise", "consumer price index", "cpi report", "inflation report",
        "payrolls", "jobs report", "arbeitsmarktbericht", "rezession", "recession",
    ]),
    # Neue Ereignisse (Angriff, Sanktionen, Zölle) – das bewegt Märkte
    "Geopolitik": (4, [
        "angriff auf", "angriffe auf", "beschuss", "invasion", "invades", "missile strike", "airstrikes",
        "declares war", "kriegserklärung", "sanktionen", "sanctions", "zölle", "strafzölle", "tariffs",
        "tariff", "handelskrieg", "trade war", "embargo", "blockade", "ölpreis", "oil prices",
    ]),
    # Laufende Kriege tauchen täglich in den Nachrichten auf -> nur wenige Punkte
    # ("war" allein geht nicht – das ist auch ein deutsches Wort)
    "Krieg allgemein": (1, ["krieg", "the war", "war in ", "war on "]),
    "Firmen-Schock": (4, [
        "gewinnwarnung", "prognosesenkung", "senkt prognose", "profit warning", "cuts guidance",
        "lowers guidance", "slashes forecast", "insolvenz", "insolvent", "bankruptcy", "chapter 11",
        "betrug", "fraud", "razzia", "bilanzskandal", "accounting scandal", "sec charges",
    ]),
    "Chefwechsel": (4, [
        "ceo steps down", "ceo resigns", "ceo ousted", "ceo fired", "steps down as ceo",
        "tritt zurück", "rücktritt", "vorstandschef", "konzernchef", "entlassen", "abberufen",
    ]),
    "Übernahme": (3, [
        "übernahme", "übernahmeangebot", "fusion", "takeover", "to acquire", "acquires", "acquisition",
        "merger", "buyout",
    ]),
    "Marktbeben": (3, [
        "kurssturz", "crash", "ausverkauf", "selloff", "sell-off", "plunge", "plunges", "tumble",
        "rout", "circuit breaker", "rekordverlust", "börsenbeben",
    ]),
    "Ad-hoc": (3, ["eqs-adhoc", "ad-hoc-mitteilung", "adhoc"]),
}

# Abzug für typische "Lesestoff"-Artikel, die keine Ereignisse sind
MINUS_WOERTER = (-4, [
    "podcast", "kommentar", "kolumne", "ratgeber", "so profitieren", "lohnt sich", "was anleger jetzt",
    "tipps", "quiz", "opinion", "analysis:", "how to", "what to know", "why you should",
    "best stocks", "top stocks to buy", "should you buy", "explainer", "newsletter", "live:",
    "here's how", "here's what", "need to know", "i'm investing", "week ahead", "wochenausblick",
    "preview", "what to expect", "scheduled for", "outlook:", "aktienanalyse", "why ",
    "history says", "statistically", "prediction:", "millionaire", "forever",
])

# Diese Verlage werden komplett ignoriert (Clickbait, alte Meldungen neu aufgewärmt)
BLOCKIERTE_QUELLEN = [
    "Motley Fool", "AktienCheck", "24/7 Wall St", "InvestorPlace", "Zacks", "Seeking Alpha",
    "Benzinga", "TipRanks", "GuruFocus", "MarketBeat", "Insider Monkey", "Simply Wall St",
    "BigGo", "NewsBreak", "TIKR", "Finanztrends", "Dosya Haber", "Stock Titan", "Nasdaq.com",
    "FXStreet", "Coinpedia", "AInvest", "Meyka", "Intellectia", "StocksToTrade", "Markets Insider Automated",
    "Kalkine", "Watcher.Guru", "Invezz", "Finbold", "ts2.tech", "Sharewise", "Aktienwelt360",
]

# Große Firmen: Bonuspunkte, wenn sie in der Überschrift vorkommen
GROSSE_FIRMEN_BONUS = 2
GROSSE_FIRMEN = [
    # DAX 40
    "Adidas", "Airbus", "Allianz", "BASF", "Bayer", "Beiersdorf", "BMW", "Brenntag", "Commerzbank",
    "Continental", "Daimler Truck", "Deutsche Bank", "Deutsche Börse", "DHL", "Deutsche Telekom",
    "E.ON", "Fresenius", "Hannover Rück", "Heidelberg Materials", "Henkel", "Infineon", "Mercedes",
    "Merck", "MTU", "Munich Re", "Münchener Rück", "Porsche", "Qiagen", "Rheinmetall", "RWE", "SAP",
    "Siemens", "Symrise", "Volkswagen", "VW", "Vonovia", "Zalando", "Sartorius", "Scout24", "GEA",
    # Große US-Werte
    "Apple", "Microsoft", "Nvidia", "Amazon", "Alphabet", "Google", "Meta", "Tesla", "Broadcom",
    "Berkshire", "JPMorgan", "Eli Lilly", "Visa", "Mastercard", "Walmart", "Exxon", "UnitedHealth",
    "Oracle", "Netflix", "Costco", "AMD", "Intel", "Boeing", "Goldman Sachs", "Bank of America",
    "Coca-Cola", "Pfizer", "Palantir", "OpenAI", "TSMC",
]

# ---------------------------------------------------------------------
#  AKTIEN-ANALYSE (Schritt 3)
# ---------------------------------------------------------------------
# Wie viele Tage im Voraus sollen Quartalszahlen angekündigt werden?
EARNINGS_TAGE_VORAUS = 14
# Analysten-Änderungen der letzten X Tage
ANALYSTEN_TAGE = 30
# Bericht "Nach den Zahlen" für Zahlen der letzten X Tage
NACH_ZAHLEN_TAGE = 5

# Für den Earnings-Kalender werden zusätzlich zur Watchlist diese großen
# Werte geprüft (DAX 40 + große US-Werte). Kürzel wie bei Yahoo Finance.
KALENDER_AKTIEN = [
    # DAX 40
    "ADS.DE", "AIR.DE", "ALV.DE", "BAS.DE", "BAYN.DE", "BEI.DE", "BMW.DE", "BNR.DE", "CBK.DE",
    "CON.DE", "DTG.DE", "DBK.DE", "DB1.DE", "DHL.DE", "DTE.DE", "EOAN.DE", "FRE.DE", "HNR1.DE",
    "HEI.DE", "HEN3.DE", "IFX.DE", "MBG.DE", "MRK.DE", "MTX.DE", "MUV2.DE", "P911.DE", "QIA.DE",
    "RHM.DE", "RWE.DE", "SAP.DE", "SIE.DE", "ENR.DE", "SHL.DE", "SY1.DE", "VOW3.DE", "VNA.DE",
    "ZAL.DE", "SRT3.DE", "G24.DE", "G1A.DE",
    # Große US-Werte
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "BRK-B", "JPM", "LLY", "V",
    "MA", "WMT", "XOM", "UNH", "ORCL", "NFLX", "COST", "AMD", "INTC", "BA", "GS", "BAC", "KO",
    "PFE", "PLTR", "TSM",
]

# ---------------------------------------------------------------------
#  TÄGLICHER BERICHT (Schritt 4)
# ---------------------------------------------------------------------
# Um wie viel Uhr soll der Bericht kommen? (Montag bis Freitag)
BERICHT_UHRZEIT = "07:30"
# Wie viele Nachrichten sollen höchstens im Bericht stehen?
BERICHT_MAX_NEWS = 12
# Montags zusätzlich die ausführliche Analyse jeder Watchlist-Aktie mitschicken?
MONTAGS_VOLLE_ANALYSE = True

# Firmen aus deiner Watchlist (watchlist.txt) geben noch mehr Punkte
WATCHLIST_BONUS = 3

# Offizielle Quellen (Fed, EZB, Ad-hoc) bekommen Bonuspunkte
OFFIZIELL_BONUS = 2

# Mehrere SERIÖSE Quellen berichten über dasselbe -> sehr starkes Signal
PUNKTE_PRO_WEITERER_QUELLE = 1.5
MAX_PUNKTE_MEHRERE_QUELLEN = 6

# Sehr viele Medien insgesamt (auch kleinere) zum selben Ereignis -> großes Thema
# (ab 8 Medien +1,5 Punkte, ab 15 Medien +3 Punkte)
BREITE_BONUS = [(8, 1.5), (15, 3)]

# Seriöse Verlage. Nur diese zählen bei "mehrere Quellen". Ein Sofort-Alarm
# braucht mindestens eine seriöse oder offizielle Quelle – sonst höchstens Stufe 2.
# (Es reicht ein Teil des Namens: "Reuters" passt auch auf "Reuters UK".)
SERIOESE_QUELLEN = [
    # Englisch
    "Reuters", "Bloomberg", "CNBC", "Wall Street Journal", "WSJ", "Financial Times", "Associated Press",
    "AP News", "MarketWatch", "Barron's", "New York Times", "NYT", "BBC", "Yahoo Finance", "Fox Business",
    "CNN", "Axios", "The Guardian", "The Economist", "Nikkei", "Politico", "Fortune", "Business Insider",
    "Investing.com", "Washington Post", "NBC News", "ABC News", "CBS News", "NPR", "Sky News", "The Times",
    "The Telegraph", "The Independent", "Al Jazeera", "Euronews", "Times of India", "Business Standard",
    "Hindustan Times", "South China Morning Post", "Straits Times", "Le Monde", "Kyodo", "Semafor",
    "The Hill", "USA Today", "Los Angeles Times", "Australian Financial Review", "Globe and Mail",
    # Deutsch
    "Handelsblatt", "FAZ", "Frankfurter Allgemeine", "Tagesschau", "tagesschau", "Spiegel", "SPIEGEL",
    "Börsen-Zeitung", "n-tv", "WELT", "Süddeutsche", "ZEIT ONLINE", "WirtschaftsWoche", "manager magazin",
    "finanzen.net", "dpa", "Deutsche Welle",
    # Offiziell
    "Fed", "EZB", "EQS", "Ad-hoc",
]

# Fachseiten für Börsenmeldungen: zählen NICHT für Sofort-Alarme, dürfen aber auf der
# Plattform bei Analysten-Berichten und Firmen-Nachrichten erscheinen.
FACH_QUELLEN = [
    "onvista", "Börse Online", "boerse-frankfurt", "Börse Frankfurt", "Morningstar", "Investor's Business Daily",
    "TheStreet", "Kiplinger", "Euro am Sonntag", "finanzen.ch", "cash.ch", "Finanz und Wirtschaft",
    "Der Standard", "NZZ", "Handelszeitung", "Tagesspiegel", "Focus", "Stern", "boerse.de", "Capital",
    "Wirtschaftswoche", "Automobilwoche", "Lebensmittel Zeitung", "heise", "Golem", "TechCrunch", "The Verge",
    "Ars Technica", "Wired", "Fierce", "Endpoints", "STAT News", "Electrek", "Investopedia", "Forbes",
]
