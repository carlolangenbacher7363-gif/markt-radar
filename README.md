# Markt-Radar

Beobachtet rund um die Uhr Wirtschafts- und Weltnachrichten und meldet sich **nur bei wirklich
marktbewegenden Ereignissen** – per Telegram aufs Handy. Keine Kaufempfehlungen, keine KI-Prognosen,
nur Fakten aus seriösen Quellen. Komplett kostenlos.

**Stand:** News-Alarm, Telegram, Aktien-Analyse, Tagesbericht und die Plattform im Browser sind fertig.
Rund um die Uhr läuft es kostenlos über **GitHub Actions** (ohne Kreditkarte) – siehe unten.

---

## Rund um die Uhr über GitHub (kostenlos, ohne Kreditkarte)

GitHub startet den Radar alle 5 Minuten auf seinen Servern – auch wenn dein PC aus ist.
(GitHub startet Läufe manchmal einige Minuten später: Alarme kommen meist 5–20 Minuten nach der Meldung.)

**Einmalig (ca. 10 Minuten):**

1. **Telegram einrichten**, falls noch nicht geschehen: `.venv\Scripts\python.exe telegram_einrichten.py`
2. **GitHub-Konto anlegen** auf https://github.com/signup (nur E-Mail-Adresse nötig).
3. **GitHub CLI installieren** (ein kleines Programm von GitHub):
   ```powershell
   winget install --id GitHub.cli -e
   ```
4. **Neues Terminal öffnen** und bei GitHub anmelden (öffnet den Browser, dort bestätigen):
   ```powershell
   gh auth login --web --git-protocol https
   ```
5. **Hochladen und starten** – das erledigt ein Skript komplett:
   ```powershell
   cd C:\Users\Carlo\Projekte\markt-radar; .venv\Scripts\python.exe github_einrichten.py
   ```

Danach `starten.bat` auf dem PC **nicht mehr** benutzen, sonst kommt jede Meldung doppelt.

**Was hochgeladen wird:** nur die Programmdateien. Deine Telegram-Schlüssel und deine Watchlist liegen
verschlüsselt in den GitHub-„Secrets“ – niemand kann sie sehen. Das Projekt selbst ist öffentlich
(nur so sind die Minuten bei GitHub unbegrenzt kostenlos).

**Später etwas ändern** (Stichwörter, Watchlist …): Datei auf dem PC ändern, dann Schritt 5 nochmal
ausführen.

**Läufe ansehen:** `https://github.com/DEIN-NAME/markt-radar/actions` – grüner Haken = alles gut.
Einen Lauf von Hand starten: dort „Markt-Radar“ → „Run workflow“.

---

## Plattform im Browser (Handy und PC)

Alles übersichtlich an einem Ort, geschützt mit Passwort:

- **Überblick:** DAX, S&P 500, Nasdaq, Euro, Gold · wichtigste Nachrichten der letzten 24 Std. · Quartalszahlen bald
- **Suche:** jede Aktie und jeder ETF (Name, Kürzel oder ISIN) – Chart, Analysten (Kaufen/Halten/Verkaufen,
  Kursziele, Hoch-/Herabstufungen), Quartalszahlen mit Erwartung, Insider, Großanleger, Nachrichten.
  Bei ETFs: Kosten, größte Positionen, Branchen. Bei deutschen Aktien kommen Analysten-Änderungen und
  Insider-Geschäfte aus den Pflichtmeldungen (dpa-AFX-Analysen, EQS-DD, Stimmrechtsmitteilungen).
- **Watchlist:** deine Aktien auf einen Blick, Zeile anklicken für Details
- **Archiv:** alle Telegram-Nachrichten zum Nachlesen und Durchsuchen (ab Einrichtung der Plattform)

**Einmalig einrichten (ca. 5 Minuten):**

1. Änderungen hochladen (erzeugt auch Passwort und Archiv-Schlüssel):
   ```powershell
   cd C:\Users\Carlo\Projekte\markt-radar; .venv\Scripts\python.exe github_einrichten.py
   ```
2. https://share.streamlit.io öffnen → **„Continue with GitHub“** → GitHub-Zugriff erlauben.
3. **„Create app“** → „Deploy a public app from GitHub“ (die Seite ist trotzdem mit Passwort geschützt):
   - Repository: `markt-radar` · Branch: `main` · Main file path: `app.py`
   - App URL: einen Namen wählen, z. B. `mein-markt-radar`
4. **„Advanced settings“** → bei **Secrets** den kompletten Inhalt der Datei `streamlit_secrets.txt`
   (liegt im Projektordner) einfügen → Save → **Deploy**.
5. Nach 2–3 Minuten ist die Seite da. Passwort: steht in `streamlit_secrets.txt` hinter `APP_PASSWORT`.
   Auf dem Handy: Seite öffnen → Browser-Menü → „Zum Startbildschirm hinzufügen“.

**Gut zu wissen:**
- Wurde die Seite länger nicht geöffnet, schläft sie ein. Dann erscheint ein Knopf „Yes, get this app back up“ –
  anklicken, nach ca. 30 Sekunden ist sie da.
- Neue Telegram-Nachrichten erscheinen im Archiv nach etwa 5–10 Minuten.
- Nach jedem Neuladen der Seite fragt sie wieder nach dem Passwort (der Browser kann es sich merken).
- Lokal ansehen: `.venv\Scripts\python.exe -m streamlit run app.py`

---

## Wie es funktioniert (abgeschaut bei den Profi-Apps)

| Idee | Vorbild | Umsetzung hier |
|---|---|---|
| Wichtigkeit in 3 Stufen | Investing.com (1–3 Sterne) | 🔴 Stufe 3 = Sofort-Alarm, 🟡 Stufe 2 = Tagesbericht, ⚪ Stufe 1 = ignorieren |
| Nur das Wichtigste melden | Benzinga „Squawk“ | Punktesystem mit hoher Alarm-Schwelle |
| Gleiche Story nur einmal | Google News „Full Coverage“ | Überschriften mit vielen gleichen Wörtern = ein Ereignis |
| Viele Quellen = wichtig | Google News, Bloomberg | Jeder weitere **seriöse** Verlag gibt Bonuspunkte |
| Primärquellen zuerst | Profi-Terminals | Fed, EZB und Ad-hoc-Pflichtmitteilungen direkt |

**Punkte gibt es für:** wichtige Stichwörter (Zinsentscheid, Gewinnwarnung, Zölle, CEO-Rücktritt …),
große Firmen, Firmen deiner Watchlist, offizielle Quellen und mehrere seriöse Verlage.
**Abzug gibt es für:** Ratgeber, Meinung, Podcasts, Vorschauen.
Ohne seriöse Quelle rutscht eine Meldung eine Stufe tiefer, bis z. B. Reuters oder Handelsblatt nachzieht.

---

## Starten

Die Installation ist schon erledigt (Ordner `.venv`).

**Einfach:** Doppelklick auf **`starten.bat`**.

**Oder im Terminal** (im Ordner `markt-radar`):

```powershell
.venv\Scripts\python.exe radar.py
```

Beim allerersten Start werden die letzten 24 Stunden nur eingelesen (ohne Alarm). Danach prüft das
Programm alle 3 Minuten. Beenden mit **Strg + C**.

### Nur schauen, was gerade wie bewertet wird

```powershell
.venv\Scripts\python.exe radar.py --test
```

Zeigt die 30 wichtigsten Ereignisse der letzten 24 Stunden mit Punkten und Begründung.
Speichert und sendet nichts. Ideal, um die Einstellungen anzupassen.

---

## Aktien-Analyse (Watchlist)

```powershell
.venv\Scripts\python.exe aktien.py
```

Mit `--telegram` am Ende wird der Bericht zusätzlich an Telegram geschickt. Dauer: ca. 10 Sekunden.

Du bekommst für jede Aktie aus `watchlist.txt` – nur Fakten, keine Empfehlung:

| Was | Quelle | US | DAX |
|---|---|---|---|
| Quartalszahlen der nächsten 14 Tage (Watchlist + DAX 40 + große US-Werte) | Yahoo | ✅ | ✅ |
| Letzte 4 Quartale: Gewinn/Aktie vs. Erwartung, Umsatz | Yahoo | ✅ | ✅ |
| Erwartung fürs nächste Quartal | Yahoo | ✅ | ✅ |
| Analysten: Kaufen/Halten/Verkaufen, Kursziele | Yahoo | ✅ | ✅ |
| Einzelne Hoch-/Herabstufungen (30 Tage) | Yahoo / dpa-AFX-Schlagzeilen | ✅ | ✅ (meiste große Banken) |
| Insider-Käufe/-Verkäufe (30 Tage) | Yahoo (SEC Form 4) / EQS-DD-Pflichtmeldungen | ✅ | ✅ |
| Größte Fonds und deren Veränderung | Yahoo (SEC 13F, quartalsweise) | ✅ | ❌ |
| Nach den Zahlen: Ergebnis vs. Erwartung + Kursreaktion | Yahoo | ✅ | ✅ |

---

## Täglicher Bericht

Kommt **automatisch Montag bis Freitag um 07:30**, solange `radar.py` läuft (einmal pro Tag;
war der PC um 07:30 aus, kommt er nach dem Start). Inhalt:

1. DAX, S&P 500, Nasdaq am letzten Handelstag
2. Die wichtigsten Nachrichten der letzten 24 Stunden (🔴 und 🟡, anklickbar)
3. Deine Watchlist: neue Zahlen mit Kursreaktion, neue Analysten-Änderungen, Zahlen in den nächsten 3 Tagen
4. Quartalszahlen der nächsten 14 Tage
5. **Montags** zusätzlich die ausführliche Analyse jeder Watchlist-Aktie

Von Hand ansehen oder senden:

```powershell
.venv\Scripts\python.exe bericht.py
```

```powershell
.venv\Scripts\python.exe bericht.py --telegram
```

Uhrzeit und Umfang: `einstellungen.py` → `BERICHT_UHRZEIT`, `BERICHT_MAX_NEWS`, `MONTAGS_VOLLE_ANALYSE`.

---

## Telegram einrichten (einmalig, ca. 2 Minuten)

```powershell
.venv\Scripts\python.exe telegram_einrichten.py
```

Das Programm erklärt jeden Schritt: Bot bei @BotFather anlegen, Token einfügen, dem Bot „hallo“
schreiben – fertig. Token und Chat-ID landen in der Datei `.env` (bleibt auf deinem PC).

---

## Anpassen

| Was | Wo |
|---|---|
| Deine Aktien | `watchlist.txt` (eine Zeile pro Aktie: `NVDA \| Nvidia`) |
| Stichwörter und Punkte | `einstellungen.py` → `STICHWORT_GRUPPEN` |
| Zu viele / zu wenige Alarme | `einstellungen.py` → `PUNKTE_FUER_ALARM` (höher = weniger Alarme) |
| Seriöse Verlage | `einstellungen.py` → `SERIOESE_QUELLEN` |
| Clickbait-Verlage sperren | `einstellungen.py` → `BLOCKIERTE_QUELLEN` |
| Nachrichtenquellen | `einstellungen.py` → `QUELLEN` |
| Index-Schwellen | `einstellungen.py` → `INDEX_SCHWELLEN_PROZENT` |

**Tipp:** Lass das Programm 1–2 Wochen laufen und schau dir mit `--test` an, was bewertet wird.
Dann die Schwelle anpassen.

---

## Dateien

| Datei | Aufgabe |
|---|---|
| `radar.py` | Hauptprogramm (Ablauf, Alarme) |
| `einstellungen.py` | Alles, was du anpassen kannst |
| `quellen.py` | Holt die Nachrichten (RSS) |
| `bewertung.py` | Punkte, Stufen, Duplikat-Erkennung |
| `speicher.py` | Datenbank `radar.db` (merkt sich, was schon gemeldet wurde) |
| `markt.py` | DAX / S&P 500 / Nasdaq-Bewegungen (Yahoo Finance) |
| `aktien.py` | Aktien-Analyse: Earnings, Analysten, Insider, Großanleger |
| `bericht.py` | Täglicher Bericht (automatisch über `radar.py`) |
| `github_einrichten.py` | Lädt alles zu GitHub hoch und startet den 24/7-Betrieb |
| `.github/workflows/radar.yml` | GitHub-Zeitplan: alle 5 Minuten `radar.py --einmal` |
| `.github/workflows/wachhalten.yml` | Verhindert, dass GitHub den Zeitplan nach 60 Tagen abschaltet |
| `watchlist.beispiel.txt` | Muster-Watchlist (deine echte `watchlist.txt` bleibt privat) |
| `telegram_bot.py` | Versand an Telegram |
| `telegram_einrichten.py` | Einmalige Telegram-Einrichtung |
| `app.py` | Die Plattform (Streamlit) |
| `archiv.py` | Verschlüsseltes Archiv aller Telegram-Nachrichten (Zweig „daten“ bei GitHub) |
| `pflichtmeldungen.py` | Deutsche Aktien: Analysten (dpa-AFX), Insider (EQS-DD), Stimmrechte (EQS-PVR) |

## Quellen (alle kostenlos)

Tagesschau, Handelsblatt, FAZ, Spiegel, CNBC, MarketWatch, BBC, New York Times, Federal Reserve, EZB,
Ad-hoc-Mitteilungen (EQS) und Google News (sammelt Reuters, Bloomberg, WSJ u. v. m.).
Kursdaten: Yahoo Finance über `yfinance` (ca. 15 Min. verzögert).

**Bekannte Grenzen:** Nachrichten kommen ca. 1–5 Minuten nach Veröffentlichung. Deutsch und Englisch
zum selben Ereignis werden noch als zwei Ereignisse gezählt. Gratis-Quellen können sich ändern –
dann in `einstellungen.py` austauschen.
