"""Alle Bereiche der Aktienanalyse mit künstlichen Yahoo-Daten durchlaufen (ohne Netzwerk, Streamlit und Plotly).

Geprüft wird, dass kein Bereich mit einem Fehler abbricht: mit vollständigen Daten, ohne die Yahoo-Anmeldung
(Analysten, Aktionäre, Termine fehlen), ohne Dividende, für eine Bank, für Kurse in Pence und ganz ohne Daten.
"""
import importlib
import sys
import traceback

import numpy as np
import pandas as pd
import pytest

from tests import attrappen

NEU_LADEN = ("terminal.aktie_bereiche", "terminal.aktie_daten", "terminal.daten", "terminal.ui")


@pytest.fixture()
def b(monkeypatch):
    for name, modul in attrappen.MODULE.items():
        monkeypatch.setitem(sys.modules, name, modul)
    alt = {n: sys.modules.pop(n) for n in NEU_LADEN if n in sys.modules}
    try:
        yield importlib.import_module("terminal.aktie_bereiche")
    finally:
        for n in NEU_LADEN:
            sys.modules.pop(n, None)
        sys.modules.update(alt)


RNG = np.random.default_rng(7)
IDX = pd.bdate_range("2012-01-02", "2026-12-28")
PREIS = 1500 * np.cumprod(1 + RNG.normal(0.0004, 0.015, len(IDX)))


def kurse(dividende=True):
    df = pd.DataFrame({"Open": PREIS, "High": PREIS * 1.01, "Low": PREIS * 0.99, "Close": PREIS,
                       "Adj Close": PREIS * np.linspace(0.6, 1, len(IDX)),
                       "Volume": RNG.integers(1_000_000, 5_000_000, len(IDX)).astype(float), "Dividends": 0.0,
                       "Stock Splits": 0.0}, index=IDX)
    if dividende:
        for j in range(2012, 2027):
            for m in (3, 9):
                df.loc[df.index[df.index.searchsorted(pd.Timestamp(j, m, 27))], "Dividends"] = 20 + (j - 2012) * 3
    df.loc[pd.Timestamp("2020-06-30"), "Stock Splits"] = 5.0
    return df


def _lin(a, e, n):
    return np.linspace(a, e, n)


def abschluesse():
    j = pd.to_datetime(["2023-03-31", "2024-03-31", "2025-03-31", "2026-03-31"])
    q = pd.to_datetime(["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])

    def guv(ix, s):
        n = len(ix)
        return pd.DataFrame({"Total Revenue": _lin(13e12, 15e12, n) * s, "Gross Profit": _lin(2e12, 2.4e12, n) * s,
                             "Operating Income": _lin(6e11, 8e11, n) * s, "EBITDA": _lin(9e11, 1.1e12, n) * s,
                             "Net Income Common Stockholders": _lin(7e11, 8.8e11, n) * s,
                             "Diluted EPS": _lin(480, 610, n) * s, "Pretax Income": _lin(9e11, 1.1e12, n) * s,
                             "Tax Provision": _lin(2e11, 2.4e11, n) * s, "Interest Expense": _lin(4e10, 5e10, n) * s,
                             "Selling General And Administration": _lin(1.2e12, 1.4e12, n) * s,
                             "Diluted Average Shares": _lin(1.48e9, 1.43e9, n)}, index=ix)

    def bil(ix):
        n = len(ix)
        return pd.DataFrame({"Total Assets": _lin(1.4e13, 1.6e13, n), "Stockholders Equity": _lin(5e12, 6e12, n),
                             "Total Liabilities Net Minority Interest": _lin(8e12, 9e12, n),
                             "Total Debt": _lin(3e12, 3.2e12, n), "Long Term Debt": _lin(2.5e12, 2.6e12, n),
                             "Cash And Cash Equivalents": _lin(6e11, 7e11, n), "Current Assets": _lin(6e12, 6.5e12, n),
                             "Current Liabilities": _lin(5e12, 5.2e12, n), "Retained Earnings": _lin(4e12, 5e12, n),
                             "Ordinary Shares Number": _lin(1.47e9, 1.42e9, n)}, index=ix)

    def cf(ix):
        n = len(ix)
        return pd.DataFrame({"Operating Cash Flow": _lin(8e11, 1e12, n), "Capital Expenditure": _lin(-2e11, -2.5e11, n),
                             "Cash Dividends Paid": _lin(-2.2e11, -2.8e11, n),
                             "Repurchase Of Capital Stock": _lin(-1e11, -2e11, n)}, index=ix)
    return {"guv_j": guv(j, 1), "guv_q": guv(q, 0.25), "bilanz_j": bil(j), "bilanz_q": bil(q), "cf_j": cf(j), "cf_q": cf(q)}


def bewertungshistorie():
    q = pd.date_range("2017-03-31", "2026-09-30", freq="QE")
    n = len(q)
    df = pd.DataFrame({"Market Cap": _lin(4e12, 1.2e13, n), "Enterprise Value": _lin(6e12, 1.5e13, n),
                       "Trailing P/E": _lin(8, 15, n), "Forward P/E": _lin(7, 13, n), "Price/Sales": _lin(0.4, 0.9, n),
                       "Price/Book": _lin(0.9, 2, n), "Enterprise Value/EBITDA": _lin(8, 13, n)}, index=q)
    return pd.concat([df, pd.DataFrame([df.iloc[-1] * 1.05], index=["Aktuell"])])


IX4 = ["0q", "+1q", "0y", "+1y"]
ANALYSTEN = {
    "kursziele": {"current": 4200, "low": 3500, "high": 5500, "mean": 4700, "median": 4650},
    "empfehlungen": pd.DataFrame({"period": ["0m", "-1m"], "strongBuy": [3, 3], "buy": [5, 4], "hold": [2, 3],
                                  "sell": [0, 0], "strongSell": [0, 0]}),
    "eps": pd.DataFrame({"numberOfAnalysts": [5, 5, 9, 9], "avg": [150, 160, 640, 700], "low": [140, 150, 600, 650],
                         "high": [160, 170, 680, 760], "yearAgoEps": [140, 150, 610, 640],
                         "growth": [0.07, 0.06, 0.05, 0.09]}, index=IX4),
    "umsatz": pd.DataFrame({"numberOfAnalysts": [5, 5, 9, 9], "avg": [3.8e12, 3.9e12, 15.6e12, 16.2e12],
                            "low": [3.6e12, 3.7e12, 15e12, 15.5e12], "high": [4e12, 4.1e12, 16e12, 17e12],
                            "yearAgoRevenue": [3.6e12, 3.7e12, 15e12, 15.6e12], "growth": [0.05, 0.05, 0.04, 0.04]},
                           index=IX4),
    "eps_trend": pd.DataFrame({"current": [150, 160, 640, 700], "7daysAgo": [150, 160, 640, 700],
                               "30daysAgo": [148, 158, 630, 690], "90daysAgo": [145, 155, 620, 670]}, index=IX4),
    "wachstum": pd.DataFrame({"stock": [0.07, 0.06, 0.05, 0.09], "index": [0.1, 0.1, 0.12, np.nan]}, index=IX4),
    "historie": pd.DataFrame({"epsEstimate": [130, 140], "epsActual": [135, 138], "surprisePercent": [0.04, -0.014]},
                             index=pd.to_datetime(["2026-03-31", "2026-06-30"])),
    "einstufungen": pd.DataFrame({"Firm": ["Haus A"], "ToGrade": ["Buy"], "FromGrade": ["Hold"], "Action": ["up"]},
                                 index=pd.to_datetime(["2026-11-01"])),
}
AKTIONAERE = {
    "anteile": pd.DataFrame({"Value": [0.01, 0.45, 0.46, 650]}, index=["insidersPercentHeld", "institutionsPercentHeld",
                                                                       "institutionsFloatPercentHeld", "institutionsCount"]),
    "institutionen": pd.DataFrame({"Date Reported": pd.to_datetime(["2026-09-30"]), "Holder": ["Fonds A"],
                                   "pctHeld": [0.05], "Shares": [7e7], "Value": [3e11], "pctChange": [0.01]}),
    "insider": pd.DataFrame({"Start Date": pd.to_datetime(["2026-11-01"]), "Insider": ["X Y"], "Position": ["CEO"],
                             "Text": ["Sale"], "Shares": [1000], "Value": [4.2e6]}),
}
TERMINE = {"kalender": {"Earnings Date": [pd.Timestamp("2027-02-03").date()], "Earnings Average": 150.0,
                        "Revenue Average": 3.9e12, "Ex-Dividend Date": pd.Timestamp("2027-03-27").date()},
           "berichte": [{"date": pd.Timestamp("2026-11-01").date(), "type": "10-Q", "title": "Quarterly report",
                         "edgarUrl": "https://www.sec.gov/x"}]}
INFO = {"currency": "JPY", "fullExchangeName": "Tokyo", "regularMarketPrice": 4210.0, "regularMarketPreviousClose": 4150.0,
        "regularMarketTime": 1798000000, "exchangeTimezoneName": "Asia/Tokyo", "longBusinessSummary": "Handel. " * 200,
        "fullTimeEmployees": 110000, "city": "Osaka", "country": "Japan", "website": "https://www.example.com",
        "marketCap": 6.3e12, "targetMeanPrice": 4700, "recommendationKey": "buy", "exDividendDate": 1790000000,
        "dividendRate": 200, "companyOfficers": [{"name": "A", "title": "CEO", "age": 60, "totalPay": 3e8}],
        "overallRisk": 3, "sharesShort": 1e6, "bid": 4200, "ask": 4220, "revenueGrowth": 0.04, "enterpriseToEbitda": 12}


def _info(t):
    if t == "TEST":
        return dict(INFO)
    r = np.random.default_rng(len(t))
    return {"shortName": t, "marketCap": 1e12, "currency": "JPY", "revenueGrowth": r.normal(0.05, 0.05),
            "enterpriseToEbitda": r.uniform(6, 15), "trailingPE": 12.0}


def _kurse(tickers, period="1y", interval="1d"):
    n = {"5d": 5, "1y": 252, "3y": 756, "5y": 1260, "10y": 2520, "max": 3000}.get(period, 252)
    ix = pd.bdate_range(end="2026-12-28", periods=n)
    return pd.DataFrame({t: 100 * np.cumprod(1 + RNG.normal(0.0003, 0.012, n)) for t in tickers}, index=ix)


FAELLE = {
    "voll": {},
    "ohne Yahoo-Anmeldung": dict(analysten={}, aktionaere={}, termine={}, quartalszahlen=None,
                                 info={"currency": "JPY", "marketCap": 6e12}),
    "ohne Dividende": dict(kurse=kurse(dividende=False)),
    "Bank": dict(finanz=True),
    "Pence": dict(w="GBP", info=dict(INFO, currency="GBp")),
    "ohne Daten": dict(kurse=None, abschluesse={k: pd.DataFrame() for k in abschluesse()}, bh=None),
}


@pytest.mark.parametrize("fall", list(FAELLE))
def test_alle_bereiche_laufen(b, monkeypatch, fall):
    from bewertung.daten import Firmendaten
    x = FAELLE[fall]
    ad, td = b.ad, b.td
    monkeypatch.setattr(ad, "kurse_max", lambda t: None if x.get("kurse", 0) is None else
                        (x["kurse"] if "kurse" in x else kurse()).copy())
    monkeypatch.setattr(ad, "abschluesse", lambda t: x.get("abschluesse", abschluesse()))
    monkeypatch.setattr(ad, "bewertungshistorie", lambda t: x.get("bh", bewertungshistorie()) if "bh" in x
                        else bewertungshistorie())
    monkeypatch.setattr(ad, "analysten", lambda t: x.get("analysten", ANALYSTEN))
    monkeypatch.setattr(ad, "aktionaere", lambda t: x.get("aktionaere", AKTIONAERE))
    monkeypatch.setattr(ad, "termine", lambda t: x.get("termine", TERMINE))
    monkeypatch.setattr(ad, "quartalszahlen", lambda t: x.get("quartalszahlen", None))
    monkeypatch.setattr(ad, "handelsplaetze", lambda n: [{"symbol": "TEST", "exchDisp": "Tokyo", "quoteType": "EQUITY"},
                                                         {"symbol": "TST.F", "exchDisp": "Frankfurt", "quoteType": "EQUITY"}])
    monkeypatch.setattr(td, "info", (lambda t: dict(x["info"]) if t == "TEST" else {}) if "info" in x else _info)
    monkeypatch.setattr(td, "infos", lambda ts: {t: td.info(t) for t in ts})
    monkeypatch.setattr(td, "kurse", _kurse)
    monkeypatch.setattr(td, "news", lambda t: [])
    attrappen.st.session_state.clear()
    attrappen.st.session_state["ab_peer_text"] = "AAA, BBB, CCC"
    f = Firmendaten(ticker="TEST", name="Testfirma", sektor="Industrials", branche="Conglomerates", land="Japan",
                    waehrung=x.get("w", "JPY"), fin_waehrung="JPY", fx=1.0, kurs=4210.0, aktien=1430.0, umsatz=15e6,
                    ebit=8e5, nettoergebnis=8.8e5, eigenkapital=6e6, finanzschulden=3.2e6, cash=7e5)
    fehler = []

    def streng(titel, fn, *args, **kwargs):
        try:
            fn(*args, **kwargs)
        except Exception:
            fehler.append(f"{titel}:\n{traceback.format_exc()}")

    monkeypatch.setattr(b, "sicher", streng)
    a = b.laden(f, x.get("finanz", False), lambda: {"fair_value": 5000, "low": 4000, "high": 6000, "upside": 0.18,
                                                     "kaufgrenze": 4000, "urteil": "Unterbewertet", "standard": True})
    b.kopf(a)
    for bereich in b.BEREICHE:
        if bereich == "Bewertung":
            streng(bereich, b.bewertung_multiples, a)
        else:
            b.zeigen(bereich, a, lambda: None, lambda t: None)
    assert not fehler, "\n\n".join(fehler)


def test_bereiche_ohne_doppelte_namen(b):
    assert len(set(b.BEREICHE)) == len(b.BEREICHE) and b.BEREICHE[0] == "Überblick" and "Bewertung" in b.BEREICHE
