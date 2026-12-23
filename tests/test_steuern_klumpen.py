"""Tests für Steuerrechner, Klumpenrisiko und Browser-Speicher (ohne Netzwerk und ohne Streamlit)."""
import json
from datetime import date, datetime

import pandas as pd
import pytest

from terminal import indexdaten, klumpen, speicher, steuern

ETF = "Aktien-ETF oder Aktienfonds"


# ----------------------------------------------------------------------------
# Steuern
# ----------------------------------------------------------------------------
def test_steuersaetze_mit_und_ohne_kirchensteuer():
    assert steuern.satz(0)["gesamt"] == pytest.approx(0.26375)
    assert steuern.satz(0.09)["gesamt"] == pytest.approx(0.279951, abs=1e-6)
    assert steuern.satz(0.08)["gesamt"] == pytest.approx(0.278186, abs=1e-6)
    assert steuern.steuer_auf(1000, 0) == {"kapest": 250.0, "soli": 13.75, "kist": 0.0, "gesamt": 263.75}
    assert steuern.kirchensteuersatz("9 % (übrige Bundesländer)") == 0.09
    assert steuern.kirchensteuersatz("Keine Kirchensteuer") == 0.0


def _kaeufe():
    return steuern.kaeufe_aus_tabelle([
        {"Kaufdatum": "2022-01-03", "Stück": 10, "Kaufkurs": 150, "Kaufkosten": 5},
        {"Kaufdatum": pd.Timestamp("2020-03-02"), "Stück": 10, "Kaufkurs": 100, "Kaufkosten": 5},
        {"Kaufdatum": pd.NaT, "Stück": 0, "Kaufkurs": 1},  # leere Zeile fällt weg
    ])


def test_fifo_teilfreistellung_und_freibetrag():
    k = _kaeufe()
    assert [x.datum for x in k] == [date(2020, 3, 2), date(2022, 1, 3)]  # älteste zuerst
    v = steuern.verkauf(ETF, k, 15, 200, 5, steuern.Lage(1000, 0, 0, 0))
    assert v.einstand == pytest.approx(10 * 100.5 + 5 * 150.5)
    assert v.gewinn == pytest.approx(3000 - 5 - 1757.5)
    assert v.steuerpflichtig == pytest.approx(1237.5 * 0.7)
    assert v.freibetrag == pytest.approx(866.25) and v.steuer["gesamt"] == 0
    assert v.neue_lage.rest_freibetrag == pytest.approx(133.75)


def test_verlusttoepfe_reihenfolge_und_aktienverlust():
    k = _kaeufe()
    lage = steuern.Lage(rest_freibetrag=100, topf_aktien=200, topf_allgemein=300, kist=0)
    v = steuern.verkauf("Aktie", k, 10, 200, 0, lage)  # Gewinn 10 × 99,50 = 995
    assert (v.aus_topf_aktien, v.aus_topf_allgemein, v.freibetrag) == (200, 300, 100)
    assert v.bemessung == pytest.approx(395) and v.steuer["gesamt"] == pytest.approx(round(395 * 0.26375, 2), abs=0.02)
    # Bei einem ETF bleibt der Aktienverlusttopf unberührt
    e = steuern.verkauf(ETF, k, 10, 200, 0, lage)
    assert e.aus_topf_aktien == 0 and e.aus_topf_allgemein == 300
    # Verlust aus Aktien landet im Aktientopf
    verlust = steuern.verkauf("Aktie", k, 10, 50, 0, lage)
    assert verlust.gewinn < 0 and verlust.neue_lage.topf_aktien == pytest.approx(200 + 505)
    assert verlust.neue_lage.topf_allgemein == 300 and verlust.steuer["gesamt"] == 0


def test_altbestand_vor_2009_steuerfrei():
    k = steuern.kaeufe_aus_tabelle([{"Kaufdatum": "2007-05-01", "Stück": 10, "Kaufkurs": 20},
                                    {"Kaufdatum": "2015-05-01", "Stück": 10, "Kaufkurs": 50}])
    v = steuern.verkauf("Aktie", k, 15, 100, 0, steuern.Lage(0, 0, 0, 0))
    assert v.steuerfrei_altbestand == pytest.approx(800)
    assert v.steuerpflichtig == pytest.approx(5 * 50)


def test_freibetrag_nutzen_trifft_die_grenze():
    k = _kaeufe()
    lage = steuern.Lage(1000, 0, 0, 0)
    p = steuern.freibetrag_nutzen(ETF, k, 200, 5, 5, lage)
    assert p.stueck == pytest.approx(18.86, abs=0.01)
    assert p.stueck_ganz == 18
    unter = steuern._steuerpflichtig_bei(k, 18, 200, 5, 0.3, False)
    ueber = steuern._steuerpflichtig_bei(k, 19, 200, 5, 0.3, False)
    assert unter <= 1000 < ueber
    assert p.ersparnis_spaeter == pytest.approx(steuern.steuer_auf(p.genutzter_freibetrag)["gesamt"])
    # Verlusttöpfe werden zuerst verbraucht und deshalb mit eingeplant
    p2 = steuern.freibetrag_nutzen(ETF, k, 200, 5, 5, steuern.Lage(1000, 0, 200, 0))
    assert p2.ziel == 1200 and p2.stueck > p.stueck
    # Position im Minus: nichts zu holen
    p3 = steuern.freibetrag_nutzen(ETF, k, 90, 5, 5, lage)
    assert p3.stueck_ganz == 20 and p3.gewinn_steuerpflichtig < 0 and p3.genutzter_freibetrag == 0


def test_vorabpauschale_2026():
    v = steuern.vorabpauschale(2026, 100, 100, 110, 0, ETF, None)
    assert v.basiszins == 0.032 and v.gesamt == pytest.approx(224.0)
    assert v.steuerpflichtig == pytest.approx(156.8) and v.steuer["gesamt"] == 0  # Freibetrag 1.000 € deckt
    # Gedeckelt auf den Wertzuwachs
    assert steuern.vorabpauschale(2026, 100, 100, 101, 0, ETF, None).gesamt == pytest.approx(100)
    # Ausschüttungen werden abgezogen
    assert steuern.vorabpauschale(2026, 100, 100, 110, 1, ETF, None).gesamt == pytest.approx(124)
    # Kauf im März: zwei volle Monate vorher -> 10/12
    assert steuern.vorabpauschale(2026, 100, 100, 110, 0, ETF, 3).gesamt == pytest.approx(224 * 10 / 12, abs=0.01)
    # Negativer Basiszins: keine Vorabpauschale
    assert steuern.vorabpauschale(2021, 100, 100, 130, 0, ETF, None).gesamt == 0
    # Ohne Freibetrag fällt Steuer an
    s = steuern.vorabpauschale(2026, 1000, 100, 110, 0, ETF, None, freibetrag=0)
    assert s.steuer["gesamt"] == pytest.approx(steuern.steuer_auf(1568)["gesamt"])


# ----------------------------------------------------------------------------
# Klumpenrisiko
# ----------------------------------------------------------------------------
def test_indexdaten_vollstaendig():
    for name, d in indexdaten.INDIZES.items():
        assert sum(d["laender"].values()) == pytest.approx(100, abs=0.05), name
        assert sum(d["branchen"].values()) == pytest.approx(100, abs=0.05), name
        assert set(d["branchen"]) == set(indexdaten.BRANCHEN)
    assert indexdaten.erkennen("EUNL.DE") == "MSCI World"
    assert indexdaten.erkennen("X", "Vanguard FTSE All-World UCITS ETF") == "MSCI ACWI (Welt inkl. Schwellenländer)"
    assert indexdaten.erkennen("X", "iShares Core MSCI EM IMI UCITS ETF") == "MSCI Emerging Markets"
    assert indexdaten.erkennen("X", "iShares MSCI World Small Cap UCITS ETF") is None
    assert indexdaten.erkennen("X", "Xtrackers MSCI World Information Technology") is None
    assert indexdaten.erkennen("X", "iShares Core S&P 500 UCITS ETF") == "USA (MSCI USA / S&P 500)"


@pytest.mark.parametrize("a,b", [("Apple Inc.", "APPLE"), ("Eli Lilly and Company", "Lilly (Eli) & Company"),
                                 ("Novo Nordisk A/S", "Novo Nordisk B"), ("Amazon.com, Inc.", "Amazon"),
                                 ("Taiwan Semiconductor Manufacturing Company Limited", "Taiwan Semiconductor"),
                                 ("Alphabet Inc.", "Alphabet C"), ("Nestlé S.A.", "NESTLE")])
def test_firmennamen_gleich(a, b):
    assert klumpen.gleich(klumpen.schluessel(a), klumpen.schluessel(b))


def test_firmennamen_verschieden():
    assert not klumpen.gleich(klumpen.schluessel("Banco Santander, S.A."), klumpen.schluessel("Banco Bilbao"))
    assert not klumpen.gleich(klumpen.schluessel("SAP SE"), klumpen.schluessel("Sapiens International"))


def test_durchschauen_welt_plus_apple():
    welt = klumpen.aus_index("MSCI World")
    apple = klumpen.aktie({"country": "United States", "sector": "Technology", "shortName": "Apple Inc."}, "AAPL")
    novo = klumpen.aktie({"sector": "Healthcare", "shortName": "Novo Nordisk A/S"}, "NOVO-B.CO")  # Land geschätzt
    e = klumpen.durchschauen([(0.5, welt, False), (0.3, apple, True), (0.2, novo, True)])
    for reihe in (e.laender, e.branchen, e.waehrungen):
        assert reihe.sum() == pytest.approx(100)
    assert e.laender["USA"] == pytest.approx(30 + 0.5 * 72.85)
    assert e.laender["Dänemark"] == pytest.approx(20)
    assert novo.geschaetzt
    erste = e.einzelwerte.iloc[0]
    assert erste["Name"] == "Apple Inc." and erste["Gesamt"] == pytest.approx(30 + 0.5 * 5.99)
    assert erste["Über Fonds"] == pytest.approx(0.5 * 5.99)
    assert e.waehrungen["US-Dollar"] == pytest.approx(30 + 0.5 * 72.85)
    assert e.waehrungen["Dänische Krone"] == pytest.approx(20)


def test_yahoo_fondsdaten_und_sonstige():
    z = klumpen.aus_yahoo_fonds({"branchen": {"technology": 0.5, "healthcare": 0.3},
                                 "top": [("NVIDIA Corp", 0.08)]})
    assert z.branchen["IT/Technologie"] == pytest.approx(50) and z.branchen[klumpen.NICHT] == pytest.approx(20)
    assert z.einzelwerte["NVIDIA Corp"] == pytest.approx(8)
    assert klumpen.aus_yahoo_fonds({}) is None
    krypto = klumpen.sonstige("CRYPTOCURRENCY")
    e = klumpen.durchschauen([(1.0, krypto, False)])
    assert e.waehrungen["Krypto"] == pytest.approx(100)
    assert klumpen.ist_anleihenfonds("iShares Core Euro Government Bond UCITS ETF")
    assert klumpen.anleihen("iShares Core Euro Government Bond").waehrungen == {"Euro": 100.0}


def test_kurz_fasst_zusammen():
    r = pd.Series({f"L{i}": 10 - i for i in range(10)} | {klumpen.NICHT: 3.0}).sort_values(ascending=False)
    k = klumpen.kurz(r, 5)
    assert len(k) == 6 and k["Übrige"] == pytest.approx(sum(10 - i for i in range(4, 10)))
    assert k.sum() == pytest.approx(r.sum())


# ----------------------------------------------------------------------------
# Browser-Speicher
# ----------------------------------------------------------------------------
def test_speicher_hin_und_zurueck():
    zustand = {"watchlist": ["AAPL", "SAP.DE"], "tt_st_kist": "9 %", "tt_st_genutzt": 250.0,
               "tt_kr_EUNL.DE": "MSCI World", "ab_ticker_feld": "KO", "w_in_AAPL": 50.0,
               "steuer_kaeufe": [{"Kaufdatum": pd.Timestamp("2021-04-01"), "Stück": 3.5, "Kaufkurs": float("nan")},
                                 {"Kaufdatum": pd.NaT, "Stück": 1.0, "Kaufkurs": 10.0}]}
    text = speicher.als_text(zustand)
    daten = json.loads(text)
    assert set(daten["werte"]) == {"tt_st_kist", "tt_st_genutzt", "tt_kr_EUNL.DE"}  # nur gewünschte Felder
    assert daten["steuer_kaeufe"][0] == {"Kaufdatum": "2021-04-01", "Stück": 3.5, "Kaufkurs": None}
    neu = {"watchlist": ["MSFT", "AAPL"], "te_kaeufe": "alt", "te_kaeufe_start": "alt"}
    speicher.anwenden(daten, neu)
    assert neu["watchlist"] == ["AAPL", "SAP.DE", "MSFT"]  # gespeichert zuerst, neue dahinter
    assert neu["tt_st_genutzt"] == 250.0 and "te_kaeufe" not in neu and "te_kaeufe_start" not in neu
    # Die gespeicherten Käufe lassen sich wieder einlesen
    k = steuern.kaeufe_aus_tabelle(neu["steuer_kaeufe"])
    assert [x.datum for x in k] == [None] and k[0].stueck == 1.0  # Zeile ohne Kurs fällt weg


def test_schreibskript_sicher():
    s = speicher.schreib_skript('{"x": "</script><b>"}')
    assert s.count("</script>") == 1 and "<\\/script>" in s
    assert speicher.SCHLUESSEL in s


def test_speicher_komponente_vorhanden():
    import pathlib
    html = (pathlib.Path(speicher._ORDNER) / "index.html").read_text(encoding="utf-8")
    assert "streamlit:componentReady" in html and "streamlit:setComponentValue" in html
    assert "localStorage.getItem" in html


# ----------------------------------------------------------------------------
# Mein Depot
# ----------------------------------------------------------------------------
from terminal import depot  # noqa: E402

KAEUFE = [
    {"Ticker": "eunl.de", "Kaufdatum": "2021-03-15", "Stück": 50, "Kaufkurs": 70, "Kaufkosten": 1},
    {"Ticker": "EUNL.DE", "Kaufdatum": "2023-01-10", "Stück": 10, "Kaufkurs": 80, "Kaufkosten": 1},
    {"Ticker": "AAPL", "Kaufdatum": "2022-06-01", "Stück": 10, "Kaufkurs": 120, "Kaufkosten": 0},
    {"Ticker": "NEU", "Kaufdatum": None, "Stück": 5, "Kaufkurs": 10, "Kaufkosten": None},
    {"Ticker": None, "Stück": 3, "Kaufkurs": 5},  # ohne Ticker: fällt weg
]


def test_depot_uebersicht_und_gewichte():
    je = depot.kaeufe_je_ticker(KAEUFE)
    assert set(je) == {"EUNL.DE", "AAPL", "NEU"} and len(je["EUNL.DE"]) == 2
    tab = depot.uebersicht(KAEUFE, {"EUNL.DE": 130.0, "AAPL": 200.0, "NEU": None})
    zeile = tab.set_index("Ticker").loc["EUNL.DE"]
    assert zeile["Stück"] == 60 and zeile["Einstand"] == pytest.approx(50 * 70 + 1 + 10 * 80 + 1)
    assert zeile["Wert"] == pytest.approx(7800) and zeile["Gewinn"] == pytest.approx(7800 - 4302)
    # NEU ohne Kurs wird mit dem Einstand gewichtet
    neu = tab.set_index("Ticker").loc["NEU"]
    assert pd.isna(neu["Wert"]) and neu["Gewicht"] == pytest.approx(50 / (7800 + 2000 + 50) * 100)
    assert tab["Gewicht"].sum() == pytest.approx(100)
    g = depot.gewichte_runden(dict(zip(tab["Ticker"], tab["Gewicht"])))
    assert sum(g.values()) == pytest.approx(100, abs=1e-9) and all(round(v, 2) == v for v in g.values())


def test_gewichte_runden_drittel():
    g = depot.gewichte_runden({"A": 1, "B": 1, "C": 1})
    assert sorted(g.values()) == [33.33, 33.33, 33.34]
    assert depot.gewichte_runden({"A": 0}) == {"A": 0.0}


def test_depot_fuer_steuerrechner():
    z = depot.zeilen_fuer(KAEUFE, "eunl.de")
    assert len(z) == 2 and "Ticker" not in z[0]
    assert [k.stueck for k in steuern.kaeufe_aus_tabelle(z)] == [50, 10]
    assert depot.steuer_art({"quoteType": "EQUITY"}) == "Aktie"
    assert depot.steuer_art({"quoteType": "ETF", "longName": "iShares Core MSCI World"}) == ETF
    assert depot.steuer_art({"quoteType": "ETF", "longName": "iShares Euro Govt Bond 1-3yr"}) == \
        "Anleihen-ETF oder sonstiger Fonds"


def test_depot_wird_gespeichert():
    z = {"depot_kaeufe": KAEUFE[:1], "te_depot": "x", "te_depot_start": "y"}
    daten = json.loads(speicher.als_text(z))
    assert daten["depot_kaeufe"][0]["Ticker"] == "eunl.de"
    neu = {"te_depot": 1, "te_depot_start": 2}
    speicher.anwenden(daten, neu)
    assert neu["depot_kaeufe"] == daten["depot_kaeufe"] and "te_depot" not in neu


@pytest.mark.parametrize("info,ticker,erwartet", [
    ({"currency": "USD"}, "AAPL", ("USD", False)),
    ({"currency": "GBp"}, "SHEL.L", ("GBp", False)),
    ({"currency": "GBX"}, "SHEL.L", ("GBp", False)),
    ({"currency": "eur"}, "SAP.DE", ("EUR", False)),
    ({}, "NOVO-B.CO", ("DKK", True)),
    ({}, "EUNL.DE", ("EUR", True)),
    ({}, "MSFT", ("USD", True)),
    ({}, "BTC-EUR", ("EUR", True)),
    ({}, "^GSPC", ("", True)),
    ({}, "0700.HK", ("HKD", True)),
])
def test_handelswaehrung(info, ticker, erwartet):
    assert depot.handelswaehrung(info, ticker) == erwartet


def test_backtesting_kennt_alle_waehrungen():
    """Jede Währung, die das Terminal automatisch anhakt, braucht im Backtesting einen Devisenkurs."""
    import pathlib
    import re
    text = (pathlib.Path(__file__).resolve().parent.parent / "seiten" / "backtesting.py").read_text(encoding="utf-8")
    paare = set(re.findall(r'"(\w+)EUR=X": \(', text))
    assert set(depot.BACKTEST_WAEHRUNGEN) <= paare


@pytest.mark.parametrize("name,erwartet", [
    ("Vanguard FTSE Developed Asia Pacific ex Japan UCITS ETF", "Asien-Pazifik entwickelt ohne Japan (FTSE Developed Asia Pacific ex Japan)"),
    ("Xtrackers MSCI Pacific ex Japan UCITS ETF", "Pazifik ohne Japan (MSCI Pacific ex Japan)"),
    ("iShares Core MSCI Pacific ex-Japan UCITS ETF", "Pazifik ohne Japan (MSCI Pacific ex Japan)"),
    ("iShares Core MSCI Japan IMI UCITS ETF", "MSCI Japan"),
    ("Vanguard FTSE Japan UCITS ETF", "MSCI Japan"),
    ("iShares Nikkei 225 UCITS ETF", "MSCI Japan"),
])
def test_asien_etfs_erkennen(name, erwartet):
    assert indexdaten.erkennen("X", name) == erwartet


def test_ex_japan_ist_kein_japan_etf():
    assert indexdaten.erkennen("X", "iShares MSCI World ex Japan") != "MSCI Japan"


def test_einzelwerte_je_index_eindeutig():
    """Die größten Werte eines Index dürfen beim Namensabgleich nicht ineinanderfallen."""
    for index, d in indexdaten.INDIZES.items():
        schl = [klumpen.schluessel(n) for n, _ in d["top"]]
        for i, a in enumerate(schl):
            for b in schl[i + 1:]:
                assert not klumpen.gleich(a, b), (index, a, b)


def test_waehrungen_asien():
    e = klumpen.durchschauen([(1.0, klumpen.aus_index("Asien-Pazifik entwickelt ohne Japan (FTSE Developed Asia Pacific ex Japan)"), False)])
    assert e.waehrungen["Won"] == pytest.approx(46.34, abs=0.01)
    assert e.waehrungen["Neuseeland-Dollar"] == pytest.approx(1.10, abs=0.01)
    assert e.einzelwerte.iloc[0]["Name"] == "Samsung Electronics"
