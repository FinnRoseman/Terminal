"""Daten für die Aktienanalyse aus Yahoo Finance, zwischengespeichert.

Kurse, Abschlüsse und Bewertungshistorie kommen über Schnittstellen ohne Yahoo-Anmeldung und laufen deshalb fast
immer. Analysten, Aktionäre, Termine und Berichte brauchen die Anmeldung („Crumb“), die Yahoo Cloud-Servern zeitweise
verweigert. Jede Funktion gibt dann leere Daten zurück; die Seite zeigt dafür einen Hinweis statt eines Fehlers.

Fehlgeschlagene Abrufe werden nicht zwischengespeichert (die innere Funktion wirft), damit ein neuer Versuch klappt.
"""
from __future__ import annotations

import importlib
from datetime import datetime, timezone

import pandas as pd
import streamlit as st


def _yf():
    return importlib.import_module("yfinance")


def _leer(x) -> bool:
    if x is None:
        return True
    if isinstance(x, (pd.DataFrame, pd.Series)):
        return x.empty
    if isinstance(x, (dict, list, tuple)):
        return len(x) == 0
    return False


def _ohne_zeitzone(index):
    idx = pd.to_datetime(index)
    return idx.tz_localize(None) if getattr(idx, "tz", None) is not None else idx


def _versuch(fn, standard=None):
    try:
        wert = fn()
        return standard if _leer(wert) else wert
    except Exception:
        return standard


# ----------------------------------------------------------------------------
# Kurse
# ----------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner=False)
def _kurse_max(ticker: str) -> pd.DataFrame:
    df = _yf().Ticker(ticker).history(period="max", auto_adjust=False, actions=True)
    if df is None or df.empty or "Close" not in df:
        raise LookupError(f"Keine Kurse für {ticker}.")
    df = df.copy()
    df.index = _ohne_zeitzone(df.index)
    for spalte in ("Adj Close", "Volume", "Dividends", "Stock Splits"):
        if spalte not in df:
            df[spalte] = 0.0 if spalte != "Adj Close" else df["Close"]
    return df[["Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends", "Stock Splits"]]


def kurse_max(ticker: str):
    """Tageskurse seit Börsengang (Schlusskurs, bereinigter Kurs inkl. Dividenden, Volumen, Dividenden, Splits)."""
    return _versuch(lambda: _kurse_max(ticker))


# ----------------------------------------------------------------------------
# Abschlüsse: Zeilen = Stichtage (aufsteigend), Spalten = Positionen
# ----------------------------------------------------------------------------
def _quer(df) -> pd.DataFrame:
    if df is None or getattr(df, "empty", True):
        return pd.DataFrame()
    out = df.T.copy()
    out.index = _ohne_zeitzone(out.index)
    out = out[~out.index.duplicated()].sort_index()
    return out.apply(pd.to_numeric, errors="coerce")


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _abschluesse(ticker: str) -> dict:
    tk = _yf().Ticker(ticker)
    teile = {
        "guv_j": lambda: tk.income_stmt, "guv_q": lambda: tk.quarterly_income_stmt,
        "bilanz_j": lambda: tk.balance_sheet, "bilanz_q": lambda: tk.quarterly_balance_sheet,
        "cf_j": lambda: tk.cashflow, "cf_q": lambda: tk.quarterly_cashflow,
    }
    out = {k: _quer(_versuch(fn)) for k, fn in teile.items()}
    if all(v.empty for v in out.values()):
        raise LookupError(f"Keine Abschlüsse für {ticker}.")
    return out


def abschluesse(ticker: str) -> dict:
    """GuV, Bilanz und Kapitalfluss, jährlich (bis 4 Jahre) und quartalsweise (bis 5 Quartale)."""
    leer = {k: pd.DataFrame() for k in ("guv_j", "guv_q", "bilanz_j", "bilanz_q", "cf_j", "cf_q")}
    return _versuch(lambda: _abschluesse(ticker), leer)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _bewertungshistorie(ticker: str) -> pd.DataFrame:
    df = _yf().Ticker(ticker).get_valuation_measures(freq="quarterly", periods=None)
    if df is None or df.empty:
        raise LookupError("keine Bewertungshistorie")
    spalten = {}
    for c in df.columns:
        if c == "Current":
            continue
        try:
            spalten[c] = pd.to_datetime(c, format="%m/%d/%Y")
        except (ValueError, TypeError):
            continue
    hist = df[list(spalten)].rename(columns=spalten).T.sort_index()
    hist = hist.apply(pd.to_numeric, errors="coerce")
    aktuell = pd.to_numeric(df["Current"], errors="coerce") if "Current" in df else pd.Series(dtype=float)
    return pd.concat([hist, aktuell.to_frame("Aktuell").T])


def bewertungshistorie(ticker: str):
    """Quartalsweise KGV, KUV, KBV, EV/EBITDA, Börsenwert seit 2017; letzte Zeile „Aktuell“."""
    return _versuch(lambda: _bewertungshistorie(ticker))


# ----------------------------------------------------------------------------
# Daten, die die Yahoo-Anmeldung brauchen
# ----------------------------------------------------------------------------
def _teile(tk, namen: dict) -> dict:
    out = {k: _versuch(fn) for k, fn in namen.items()}
    if all(v is None for v in out.values()):
        raise LookupError("Yahoo hat nichts geliefert")
    return out


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def _analysten(ticker: str) -> dict:
    tk = _yf().Ticker(ticker)
    return _teile(tk, {
        "kursziele": lambda: tk.analyst_price_targets,
        "empfehlungen": lambda: tk.recommendations,
        "eps": lambda: tk.earnings_estimate,
        "umsatz": lambda: tk.revenue_estimate,
        "eps_trend": lambda: tk.eps_trend,
        "revisionen": lambda: tk.eps_revisions,
        "wachstum": lambda: tk.growth_estimates,
        "historie": lambda: tk.earnings_history,
        "einstufungen": lambda: tk.upgrades_downgrades,
    })


def analysten(ticker: str) -> dict:
    return _versuch(lambda: _analysten(ticker), {})


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _aktionaere(ticker: str) -> dict:
    tk = _yf().Ticker(ticker)
    return _teile(tk, {
        "anteile": lambda: tk.major_holders,
        "institutionen": lambda: tk.institutional_holders,
        "fonds": lambda: tk.mutualfund_holders,
        "insider": lambda: tk.insider_transactions,
        "insider_kaeufe": lambda: tk.insider_purchases,
    })


def aktionaere(ticker: str) -> dict:
    return _versuch(lambda: _aktionaere(ticker), {})


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def _termine(ticker: str) -> dict:
    tk = _yf().Ticker(ticker)
    return _teile(tk, {
        "kalender": lambda: tk.calendar,
        "berichte": lambda: tk.sec_filings,
    })


def termine(ticker: str) -> dict:
    """Kalender (nächste Zahlen, Dividendentermine) und bei US-Werten die Pflichtmitteilungen an die SEC."""
    return _versuch(lambda: _termine(ticker), {})


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _quartalszahlen(ticker: str) -> pd.DataFrame:
    df = _yf().Ticker(ticker).get_earnings_dates(limit=12)
    if df is None or df.empty:
        raise LookupError("keine Termine")
    df = df.copy()
    df.index = _ohne_zeitzone(df.index)
    return df


def quartalszahlen(ticker: str):
    """Termine der Quartalszahlen mit erwartetem und berichtetem Gewinn je Aktie (liest Yahoos Kalenderseite)."""
    return _versuch(lambda: _quartalszahlen(ticker))


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _handelsplaetze(name: str) -> list:
    yf = _yf()
    treffer = yf.Search(name, max_results=20, news_count=0).quotes
    if not treffer:
        raise LookupError("keine Treffer")
    return [{k: q.get(k) for k in ("symbol", "exchange", "exchDisp", "quoteType", "shortname", "longname")}
            for q in treffer]


def handelsplaetze(name: str) -> list:
    """Wertpapiere mit diesem Namen an anderen Börsen (Yahoo-Suche, ohne Anmeldung)."""
    if not name:
        return []
    return _versuch(lambda: _handelsplaetze(name), [])


def epoche(wert):
    """Yahoo-Zeitstempel (Sekunden oder Millisekunden) als Datum, sonst None."""
    try:
        w = float(wert)
    except (TypeError, ValueError):
        return None
    if w > 1e11:
        w /= 1000
    try:
        return datetime.fromtimestamp(w, tz=timezone.utc).date()
    except (OverflowError, OSError, ValueError):
        return None
