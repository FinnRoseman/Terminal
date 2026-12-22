"""Finanzterminal: Märkte, Aktienanalyse, Portfolio und Rechner in einer Website.

Start lokal:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import streamlit as st

from bewertung import design as d
from terminal import daten, markt, speicher, ui, zustand

st.set_page_config(page_title="Finanzterminal", page_icon="📊", layout="wide")

# Eingaben über Seitenwechsel erhalten (Gewichte im Backtesting, Annahmen in der Bewertung …)
zustand.erhalten()

st.markdown(d.CSS, unsafe_allow_html=True)
st.markdown(ui.CSS, unsafe_allow_html=True)

# Gespeicherte Watchlist, Steuer-Einstellungen usw. aus dem Browser holen (einmal je Sitzung)
speicher.laden()

seiten = {
    "Märkte": [
        st.Page("seiten/markt.py", title="Überblick", icon=":material/monitoring:", default=True),
        st.Page("seiten/makro.py", title="Makro", icon=":material/account_balance:"),
        st.Page("seiten/nachrichten.py", title="Nachrichten", icon=":material/newspaper:"),
    ],
    "Aktien": [
        st.Page("seiten/aktienbewertung.py", title="Aktienbewertung", icon=":material/query_stats:"),
        st.Page("seiten/watchlist.py", title="Watchlist", icon=":material/visibility:"),
        st.Page("seiten/screener.py", title="Screener", icon=":material/filter_alt:"),
    ],
    "Portfolio": [
        st.Page("seiten/depot.py", title="Mein Depot", icon=":material/account_balance_wallet:"),
        st.Page("seiten/backtesting.py", title="Backtesting", icon=":material/timeline:"),
        st.Page("seiten/depot_check.py", title="Depot-Check", icon=":material/fact_check:"),
    ],
    "Rechner": [
        st.Page("seiten/optionen.py", title="Optionen", icon=":material/functions:"),
        st.Page("seiten/anleihen.py", title="Anleihen", icon=":material/percent:"),
        st.Page("seiten/steuern.py", title="Steuern", icon=":material/receipt_long:"),
    ],
}
seite = st.navigation(seiten, position="top")

# Kursband über jeder Seite
_band = markt.tabelle(daten.kurse([t[0] for t in markt.BAND], period="1mo"), markt.BAND)
st.markdown(ui.band_html(_band), unsafe_allow_html=True)

# Nach der Seite den geänderten Stand im Browser sichern. Bei st.stop() auch, bei einem Neustart des
# Durchlaufs (st.rerun, Seitenwechsel) nicht – das übernimmt dann der nächste Durchlauf.
_fertig = False
try:
    seite.run()
    _fertig = True
except BaseException as _abbruch:
    _fertig = type(_abbruch).__name__ == "StopException"
    raise
finally:
    if _fertig:
        speicher.sichern()
