# Finanzterminal

Märkte, Aktienanalyse, Portfolio und Rechner in einer Streamlit-Website, mit kostenlosen Datenquellen.

| Bereich | Seite | Inhalt |
|---|---|---|
| Märkte | Überblick | Indizes, US-Zinsen, Währungen, Rohstoffe, Krypto mit Tages-, Monats- und Jahresveränderung |
| | Makro | EZB- und Fed-Leitzins, Inflation, Arbeitslosigkeit, Zinskurven Euro (AAA) und USA |
| | Nachrichten | Schlagzeilen aus Wirtschaftsmedien und Notenbanken, Meldungen zu Watchlist und Portfolio |
| Aktien | Aktienbewertung | Fairer Wert je Aktie mit DCF, DDM, Residual Income, Multiples und Reverse DCF |
| | Watchlist | Beobachtete Werte mit Kennzahlen, Sprung in die Bewertung; im Browser gespeichert |
| | Screener | Aktien nach Land, Branche, Börsenwert, KGV, KBV und Dividende filtern |
| Portfolio | Mein Depot | Echte Positionen mit Kaufkursen, Wert und Gewinn; mit einem Klick ins Backtesting, in den Klumpenrisiko-Check oder den Steuerrechner; im Browser gespeichert |
| | Backtesting | Das Backtesting-Tool aus dem Repository Investmentstool, Funktionen unverändert |
| | Depot-Check | Klumpenrisiko nach Land, Branche, Währung und Einzelwert (ETFs durchgeschaut), Einzelaktien bewerten, Eckdaten der ETFs |
| Rechner | Optionen | Black-Scholes mit Greeks, Auszahlungsprofil, implizite Volatilität, US-Optionsketten |
| | Anleihen | Kurs und Rendite, Duration, Konvexität, Szenarien |
| | Steuern | Abgeltungsteuer beim Verkauf (FIFO, Teilfreistellung, Verlusttöpfe), Freibetrag nutzen, Vorabpauschale |

Die Seiten sind verbunden: Aus Watchlist, Screener und Depot-Check springst du mit einem Klick in die
Aktienbewertung, und Werte lassen sich ins Backtesting-Portfolio übernehmen. Eingaben bleiben beim
Seitenwechsel erhalten (`terminal/zustand.py`).

## Datenquellen

- **Yahoo Finance** über `yfinance` (inoffiziell): Kurse, Abschlüsse, Screener, Optionen, Meldungen
- **FRED** (Federal Reserve Bank of St. Louis): US-Zinsen, Inflation, Arbeitsmarkt
- **EZB-Datenportal**: Einlagezins, HVPI-Inflation, Arbeitslosenquote, AAA-Zinskurve
- **RSS-Feeds** von Wirtschaftsmedien und Notenbanken (nur Titel und Link)

Alles wird zwischengespeichert (Kurse 10 Minuten, Bewertungsdaten 15 Minuten, Makrodaten 6 Stunden).
Fehlgeschlagene Abrufe werden nicht gespeichert.

## Start

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Auf Streamlit Community Cloud: Repository `FinnRoseman/Terminal`, Branch `main`, Startdatei `streamlit_app.py`.

## Tests

```bash
pip install pytest
pytest
```

Die Tests laufen ohne Netzwerk (Rechner, Datenaufbereitung, Bewertungsmodelle, Oberflächen-Bausteine).

## Struktur

```
streamlit_app.py      Navigation, Design, Kursband
seiten/               eine Datei je Seite
terminal/             Datenabruf, Zustand, Oberfläche, Finanzmathematik
bewertung/            Bewertungsmodelle (aus dem Repository Aktienbewertung)
tests/
```

## Haftungsausschluss

Werkzeug zur eigenen Analyse. Keine Anlageberatung und keine Kauf- oder Verkaufsempfehlung.
