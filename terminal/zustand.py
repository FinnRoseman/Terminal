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
