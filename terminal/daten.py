"""Datenabruf mit Zwischenspeicher. Fehlschläge werden nicht gespeichert, damit ein neuer Versuch wirklich neu lädt.

Quellen: Yahoo Finance (yfinance), FRED (St. Louis Fed), EZB-Datenportal, RSS-Feeds.
"""
from __future__ import annotations

import importlib
import logging
import sys
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st

from bewertung.daten import _info_laden, ersatz_info, lade_firma
from bewertung.peers import lade_peer_multiples
from terminal import quellen

KOPF = {"User-Agent": "Mozilla/5.0 (Finanzterminal; https://github.com/FinnRoseman/Terminal)"}


def _yf():
    return importlib.import_module("yfinance")


# ----------------------------------------------------------------------------
# Fehlersuche: Warnungen von yfinance mitschreiben (z. B. „Invalid Crumb“, „curl_cffi not available“)
# ----------------------------------------------------------------------------
class _Puffer(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.eintraege = deque(maxlen=15)

    def emit(self, record):
        try:
            self.eintraege.append(f"{record.levelname}: {record.getMessage()}"[:300])
        except Exception:
            pass


_log = logging.getLogger("yfinance")
_PUFFER = next((h for h in _log.handlers if type(h).__name__ == "_Puffer"), None)  # auch nach Neuladen des Moduls
if _PUFFER is None:
    _PUFFER = _Puffer()
    _log.addHandler(_PUFFER)


def diagnose() -> dict:
    """Technische Angaben, die bei einer Yahoo-Sperre helfen, die Ursache zu finden."""
    out = {"Python": sys.version.split()[0]}
    try:
        yf = _yf()
        out["yfinance"] = getattr(yf, "__version__", "unbekannt")
        http = importlib.import_module("yfinance._http")
        out["curl_cffi aktiv (Browser-Tarnung)"] = bool(getattr(http, "HAS_CURL_CFFI", False))
    except Exception as e:
        out["yfinance"] = f"Fehler: {e}"
    try:
        out["curl_cffi"] = importlib.import_module("curl_cffi").__version__
    except Exception as e:
        out["curl_cffi"] = f"nicht ladbar: {type(e).__name__}: {e}"[:200]
    out["Letzte Meldungen von yfinance"] = list(_PUFFER.eintraege) or ["keine"]
    return out


# ----------------------------------------------------------------------------
# Kurse und Stammdaten (Yahoo)
# ----------------------------------------------------------------------------
@st.cache_data(ttl=600, show_spinner=False)
def _kurse(tickers: tuple, period: str, interval: str) -> pd.DataFrame:
    df = _yf().download(list(tickers), period=period, interval=interval, progress=False, auto_adjust=True,
                        group_by="column", threads=True)
    out = quellen.schlusskurse(df, list(tickers)).dropna(how="all", axis=1)
    if out.empty:
        raise LookupError("Yahoo hat keine Kurse geliefert.")
    return out


def kurse(tickers, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    """Schlusskurse als Tabelle (Spalten = Ticker). Bei Fehlern eine leere Tabelle."""
    tickers = tuple(dict.fromkeys(t for t in tickers if t))
    if not tickers:
        return pd.DataFrame()
    try:
        return _kurse(tickers, period, interval)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=3600, show_spinner=False)
def _info(ticker: str) -> dict:
    yf = _yf()
    tk = yf.Ticker(ticker)
    i = _info_laden(tk) or ersatz_info(tk, yf, ticker)
    if not i:
        raise LookupError(f"Keine Stammdaten für {ticker}.")
    return i


def info(ticker: str) -> dict:
    try:
        return _info(ticker)
    except Exception:
        return {}


def infos(tickers) -> dict:
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        return {}
    with ThreadPoolExecutor(max_workers=min(3, len(tickers))) as ex:
        return dict(zip(tickers, ex.map(info, tickers)))


CENT = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}  # Kurse in Hundertsteln der Währung


def in_euro(ticker: str, period: str = "5d"):
    """Kursreihe eines Wertpapiers in Euro. Gibt (Reihe, Originalwährung) zurück, bei Fehlern (None, "").

    Fremdwährungen werden zum jeweiligen Tageskurs umgerechnet (Yahoo-Devisenkurse, z. B. USDEUR=X);
    Pence-Kurse aus London (GBp) erst durch 100 geteilt.
    """
    t = (ticker or "").strip().upper()
    if not t:
        return None, ""
    reihe = kurse([t], period=period)
    if t not in reihe or reihe[t].dropna().empty:
        return None, ""
    s = reihe[t].dropna()
    waehrung = (info(t).get("currency") or "").strip()
    w = waehrung
    if w in CENT:
        s, w = s / 100, CENT[w]
    if w in ("", "EUR"):
        return s, waehrung or "EUR?"
    fx = kurse([f"{w.upper()}EUR=X"], period=period)
    sp = f"{w.upper()}EUR=X"
    if sp not in fx or fx[sp].dropna().empty:
        return None, waehrung
    f = fx[sp].dropna()
    f.index = pd.to_datetime(f.index).tz_localize(None) if getattr(f.index, "tz", None) else pd.to_datetime(f.index)
    idx = pd.to_datetime(s.index).tz_localize(None) if getattr(s.index, "tz", None) else pd.to_datetime(s.index)
    s = pd.Series(s.values, index=idx)
    kurs = f.reindex(f.index.union(idx)).sort_index().ffill().bfill().reindex(idx)
    return (s * kurs).dropna(), waehrung


def verlauf_in_euro(tickers, period: str = "1y") -> pd.DataFrame:
    """Tägliche Schlusskurse in Euro (Spalten = Ticker), dividendenbereinigt. Fremdwährungen zum jeweiligen
    Tageskurs, Pence-Kurse durch 100. Lädt Kurse und Devisenkurse gesammelt; Ticker ohne Kurse fehlen."""
    tickers = list(dict.fromkeys(t.strip().upper() for t in tickers if isinstance(t, str) and t.strip()))
    preise = kurse(tickers, period=period) if tickers else pd.DataFrame()
    if preise.empty:
        return pd.DataFrame()
    i = infos(tickers)
    waehrung = {t: (i.get(t, {}).get("currency") or "").strip() for t in tickers}
    basis = {t: CENT.get(w, w.upper()) for t, w in waehrung.items()}
    paare = sorted({f"{w}EUR=X" for w in basis.values() if w and w != "EUR"})
    fx = kurse(paare, period=period) if paare else pd.DataFrame()
    out = {}
    for t in tickers:
        if t not in preise or preise[t].dropna().empty:
            continue
        s = preise[t].dropna() / (100 if waehrung[t] in CENT else 1)
        w = basis[t]
        if w and w != "EUR":
            sp = f"{w}EUR=X"
            if sp not in fx or fx[sp].dropna().empty:
                continue
            f = fx[sp].dropna()
            f = f.reindex(f.index.union(s.index)).sort_index().ffill().bfill().reindex(s.index)
            s = (s * f).dropna()
        out[t] = s
    if not out:
        return pd.DataFrame()
    tab = pd.DataFrame(out)
    tab.index = pd.to_datetime(tab.index).normalize()
    return tab.groupby(level=0).last().sort_index()


def letzte_kurse_in_euro(tickers) -> dict:
    """Letzter Kurs je Ticker in Euro: {Ticker: {"kurs", "waehrung", "datum"}}. Fehlt ein Kurs, fehlt der Eintrag.

    Lädt alle Kurse und Devisenkurse gesammelt (zwei Abfragen statt einer je Wertpapier).
    """
    tickers = list(dict.fromkeys(t.strip().upper() for t in tickers if isinstance(t, str) and t.strip()))
    if not tickers:
        return {}
    preise = kurse(tickers, period="5d")
    i = infos(tickers)
    waehrung = {t: (i.get(t, {}).get("currency") or "").strip() for t in tickers}
    basis = {t: CENT.get(w, w.upper()) for t, w in waehrung.items()}
    paare = sorted({f"{w}EUR=X" for w in basis.values() if w and w != "EUR"})
    fx = kurse(paare, period="5d") if paare else pd.DataFrame()
    out = {}
    for t in tickers:
        if t not in preise or preise[t].dropna().empty:
            continue
        reihe = preise[t].dropna()
        p = float(reihe.iloc[-1]) / (100 if waehrung[t] in CENT else 1)
        w = basis[t]
        if w and w != "EUR":
            sp = f"{w}EUR=X"
            if sp not in fx or fx[sp].dropna().empty:
                continue
            p *= float(fx[sp].dropna().iloc[-1])
        out[t] = {"kurs": p, "waehrung": waehrung[t] or "unbekannt", "datum": reihe.index[-1]}
    return out


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _fonds(ticker: str) -> dict:
    fd = _yf().Ticker(ticker).funds_data
    branchen = dict(getattr(fd, "sector_weightings", None) or {})
    top = []
    th = getattr(fd, "top_holdings", None)
    if th is not None and len(th):
        for symbol, zeile in th.iterrows():
            name = zeile.get("Name") if hasattr(zeile, "get") else None
            anteil = zeile.get("Holding Percent") if hasattr(zeile, "get") else None
            if anteil is not None:
                top.append((str(name or symbol), float(anteil)))
    if not branchen and not top:
        raise LookupError(f"Keine Fondsdaten für {ticker}.")
    return {"branchen": branchen, "top": top}


def fonds_daten(ticker: str) -> dict:
    """Branchen (Anteile 0–1) und größte Positionen eines ETFs laut Yahoo; leer, wenn Yahoo nichts liefert."""
    try:
        return _fonds(ticker)
    except Exception:
        return {}


def fonds_daten_alle(tickers) -> dict:
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        return {}
    with ThreadPoolExecutor(max_workers=min(3, len(tickers))) as ex:
        return dict(zip(tickers, ex.map(fonds_daten, tickers)))


@st.cache_data(ttl=900, show_spinner=False)
def firma_laden(ticker: str, ltm: bool):
    """Firmendaten für die Bewertung (gemeinsam für Aktienbewertung und Depot-Check)."""
    return lade_firma(ticker, ltm)


def ohne_stammdaten(firma) -> bool:
    return bool(getattr(firma, "unvollstaendig", False)) or (firma.name == firma.ticker and not firma.sektor)


@st.cache_data(ttl=3600, show_spinner=False)
def peers_laden(tickers: tuple):
    return lade_peer_multiples(list(tickers))


@st.cache_data(ttl=900, show_spinner=False)
def _news(ticker: str) -> list:
    return quellen.news_normalisieren(_yf().Ticker(ticker).news or [], ticker)


def news(ticker: str) -> list:
    try:
        return _news(ticker)
    except Exception:
        return []


@st.cache_data(ttl=3600, show_spinner=False)
def _optionsdaten(ticker: str):
    tk = _yf().Ticker(ticker)
    termine = list(tk.options or [])
    if not termine:
        raise LookupError("Keine Optionsdaten.")
    return termine


def options_termine(ticker: str) -> list:
    try:
        return _optionsdaten(ticker)
    except Exception:
        return []


@st.cache_data(ttl=900, show_spinner=False)
def _optionskette(ticker: str, termin: str):
    kette = _yf().Ticker(ticker).option_chain(termin)
    return kette.calls, kette.puts


def optionskette(ticker: str, termin: str):
    try:
        return _optionskette(ticker, termin)
    except Exception:
        return pd.DataFrame(), pd.DataFrame()


@st.cache_data(ttl=900, show_spinner=False)
def _screen(abfrage_json: str, groesse: int, liste: str = ""):
    """Yahoo-Screener. Bei eigener Abfrage wird ein JSON-Text übergeben (damit der Zwischenspeicher greift)."""
    import json
    yf = _yf()
    if liste:
        res = yf.screen(liste, count=groesse) if _hat_parameter(yf.screen, "count") else yf.screen(liste, size=groesse)
    else:
        q = _baue_abfrage(yf, json.loads(abfrage_json))
        res = yf.screen(q, sortField="intradaymarketcap", sortAsc=False, size=groesse)
    quotes = res.get("quotes", []) if isinstance(res, dict) else []
    if not quotes:
        raise LookupError("Keine Treffer.")
    return pd.DataFrame(quotes)


def _hat_parameter(fn, name: str) -> bool:
    import inspect
    try:
        return name in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _baue_abfrage(yf, spez: dict):
    EQ = yf.EquityQuery
    teile = [EQ("eq", ["region", spez["region"]])]
    if spez.get("sektor"):
        teile.append(EQ("eq", ["sector", spez["sektor"]]))
    if spez.get("min_kap"):
        teile.append(EQ("gte", ["intradaymarketcap", spez["min_kap"]]))
    return teile[0] if len(teile) == 1 else EQ("and", teile)


def screen(spez: dict | None = None, groesse: int = 250, liste: str = ""):
    """Gibt (Tabelle, Fehlertext) zurück."""
    import json
    try:
        return _screen(json.dumps(spez or {}, sort_keys=True), groesse, liste), ""
    except Exception as e:
        return pd.DataFrame(), f"{type(e).__name__}: {e}"


# ----------------------------------------------------------------------------
# FRED, EZB, RSS
# ----------------------------------------------------------------------------
def leere_reihe(name: str = "") -> pd.Series:
    """Leere Zeitreihe mit Datumsindex, damit Vergleiche mit Datumswerten nicht scheitern."""
    return pd.Series(dtype=float, index=pd.DatetimeIndex([]), name=name)

@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _fred(code: str) -> pd.Series:
    r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}", timeout=20, headers=KOPF)
    r.raise_for_status()
    s = quellen.fred_csv(r.text, code)
    if s.empty:
        raise LookupError(f"FRED-Reihe {code} ist leer.")
    return s


def fred(code: str) -> pd.Series:
    try:
        return _fred(code)
    except Exception:
        return leere_reihe(code)


def fred_mehrere(codes) -> dict:
    """Mehrere FRED-Reihen parallel laden (Code → Reihe, leere Reihe bei Fehlern)."""
    codes = list(dict.fromkeys(codes))
    if not codes:
        return {}
    with ThreadPoolExecutor(max_workers=min(6, len(codes))) as ex:
        return dict(zip(codes, ex.map(fred, codes)))


EZB_LAUFZEITEN = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _ezb_kurve() -> pd.DataFrame:
    schluessel = "+".join(f"SR_{x}" for x in EZB_LAUFZEITEN)
    start = (date.today() - timedelta(days=420)).isoformat()
    url = (f"https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.{schluessel}"
           f"?format=csvdata&startPeriod={start}")
    r = requests.get(url, timeout=30, headers=KOPF)
    r.raise_for_status()
    tab = quellen.ezb_csv(r.text)
    if tab.empty:
        raise LookupError("EZB-Zinskurve ist leer.")
    return tab


def ezb_kurve() -> pd.DataFrame:
    """Zinskurve der Euro-Staatsanleihen mit AAA-Rating (Kassazinsen in %), Zeilen = Tage."""
    try:
        return _ezb_kurve()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _ezb_reihe(flow: str, schluessel: str, jahre: int) -> pd.Series:
    start = (date.today() - timedelta(days=365 * jahre + 40)).isoformat()
    url = f"https://data-api.ecb.europa.eu/service/data/{flow}/{schluessel}?format=csvdata&startPeriod={start}"
    r = requests.get(url, timeout=30, headers=KOPF)
    r.raise_for_status()
    s = quellen.ezb_reihe_csv(r.text)
    if s.empty:
        raise LookupError(f"EZB-Reihe {flow}/{schluessel} ist leer.")
    return s


def ezb_reihe(flow: str, schluessel: str, jahre: int = 12) -> pd.Series:
    try:
        return _ezb_reihe(flow, schluessel, jahre)
    except Exception:
        return leere_reihe(schluessel)


@st.cache_data(ttl=900, show_spinner=False)
def _rss(url: str, quelle: str) -> list:
    r = requests.get(url, timeout=15, headers=KOPF)
    r.raise_for_status()
    eintraege = quellen.rss(r.content, quelle)
    if not eintraege:
        raise LookupError("Feed ohne Einträge.")
    return eintraege


def rss(url: str, quelle: str) -> list:
    try:
        return _rss(url, quelle)
    except Exception:
        return []
