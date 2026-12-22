"""Gemeinsamer Zustand über alle Seiten: Portfolio, Watchlist und Sprünge in die Aktienbewertung.

Streamlit löscht die Werte von Eingabefeldern, sobald eine Seite sie nicht mehr anzeigt. Damit Gewichte im
Backtesting oder Annahmen in der Bewertung beim Seitenwechsel erhalten bleiben, schreibt ``erhalten()`` diese
Werte zu Beginn jedes Durchlaufs einmal in den Session State zurück. Schlüssel von Knöpfen, Datei-Uploads,
Daten-Editoren und Tabellenauswahlen dürfen nicht dabei sein – Streamlit erlaubt dort kein Setzen.
"""
from __future__ import annotations

import streamlit as st

# Eingabefelder des Backtesting-Tools (Investmentstool) – Präfixe mit Ticker-Suffix
BACKTEST_PRAEFIXE = ("w_in_", "check_", "curr_", "na_", "sa_", "eu_", "ap_", "af_", "atyp_", "dur_", "btype_",
                     "rohst_", "crypto_", "ter_")
BACKTEST_SCHLUESSEL = {"bench_mode", "standard_bench_select", "custom_bench_input", "mein_kapital", "bt_zeitraum",
                       "bt_rebalance"}
# ab_ = Aktienbewertung, tt_ = übrige Seiten des Terminals (nur Wert-Eingaben)
EIGENE_PRAEFIXE = ("ab_", "tt_")
NIE = ("ab_ed_", "ab_bsp")  # Daten-Editoren und Auswahl-Pillen


def soll_erhalten(k: str) -> bool:
    if k.startswith(NIE):
        return False
    return k in BACKTEST_SCHLUESSEL or k.startswith(BACKTEST_PRAEFIXE) or k.startswith(EIGENE_PRAEFIXE)


def erhalten() -> None:
    for k in list(st.session_state.keys()):
        if soll_erhalten(k):
            try:
                st.session_state[k] = st.session_state[k]
            except Exception:  # z. B. Widget-Typ, der kein Setzen erlaubt
                pass


# ----------------------------------------------------------------------------
# Portfolio (aus dem Backtesting)
# ----------------------------------------------------------------------------
def portfolio() -> list:
    """Positionen aus dem Backtesting: Liste von (Ticker, Gewicht als Anteil, ist_csv)."""
    csv = st.session_state.get("csv_positionen", set())
    out = []
    for t in st.session_state.get("meine_ticker", []):
        gewicht = float(st.session_state.get(f"w_in_{t}", 0.0) or 0.0) / 100
        out.append((t, gewicht, t in csv))
    return out


def ins_portfolio(ticker: str) -> bool:
    ticker = ticker.strip().upper()
    liste = st.session_state.setdefault("meine_ticker", [])
    if ticker in liste:
        return False
    liste.append(ticker)
    st.session_state["run_analysis"] = False
    return True


def portfolio_setzen(gewichte: dict, waehrungen: dict | None = None, ter: dict | None = None) -> None:
    """Ersetzt das Portfolio im Backtesting. gewichte: Ticker -> Prozent; waehrungen: Ticker -> Yahoo-Währung.

    Positionen in Fremdwährung werden zur Umrechnung in Euro markiert, soweit das Backtesting die Währung kennt.
    """
    from terminal.depot import BACKTEST_WAEHRUNGEN
    waehrungen, ter = waehrungen or {}, ter or {}
    ticker = list(gewichte)
    st.session_state["meine_ticker"] = ticker
    st.session_state["ticker_kontrolle"] = list(ticker)
    st.session_state["csv_positionen"] = set()
    erkannt = st.session_state.setdefault("bt_waehrung_erkannt", {})
    for t, g in gewichte.items():
        st.session_state[f"w_in_{t}"] = float(g)
        w = waehrungen.get(t) or ""
        erkannt[t] = {"waehrung": w, "geschaetzt": False}
        fremd = w in BACKTEST_WAEHRUNGEN
        st.session_state[f"check_{t}"] = fremd
        if fremd:
            st.session_state[f"val_{t}"] = w
            st.session_state[f"curr_{t}"] = w
        if ter.get(t) is not None:
            st.session_state[f"ter_val_{t}"] = float(ter[t])
            st.session_state[f"ter_{t}"] = float(ter[t])
    st.session_state["run_analysis"] = False


def in_steuerrechner(ticker: str, kaeufe: list, art: str, kurs=None) -> None:
    """Käufe einer Position in den Steuerrechner übernehmen (Seite danach selbst wechseln oder neu laden)."""
    st.session_state["steuer_kaeufe"] = kaeufe
    for k in ("te_kaeufe", "te_kaeufe_start"):
        if k in st.session_state:
            del st.session_state[k]
    st.session_state["tt_st_ticker"] = ticker
    st.session_state["tt_st_art"] = art
    st.session_state["tt_st_vk_stueck"] = 0.0  # wird auf den Bestand gesetzt
    if kurs:
        st.session_state["tt_st_kurs"] = round(float(kurs), 4)
        st.session_state["tt_st_kurs_info"] = f"Letzter Kurs von {ticker} aus Mein Depot"


# ----------------------------------------------------------------------------
# Watchlist
# ----------------------------------------------------------------------------
def watchlist() -> list:
    return st.session_state.setdefault("watchlist", [])


def auf_watchlist(ticker: str) -> bool:
    ticker = ticker.strip().upper()
    wl = watchlist()
    if not ticker or ticker in wl:
        return False
    wl.append(ticker)
    return True


def von_watchlist(ticker: str) -> None:
    wl = watchlist()
    if ticker in wl:
        wl.remove(ticker)


# ----------------------------------------------------------------------------
# Sprung in die Aktienbewertung
# ----------------------------------------------------------------------------
BEWERTUNG = "seiten/aktienbewertung.py"


def zur_bewertung(ticker: str) -> None:
    st.session_state["ab_ticker_feld"] = ticker.strip().upper()
    st.session_state["ab_auto_los"] = True
    st.switch_page(BEWERTUNG)
