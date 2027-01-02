"""Finanzterminal: Märkte, Aktienanalyse, Portfolio und Rechner in einer Website.

Start lokal:  streamlit run streamlit_app.py
"""
from __future__ import annotations

import os
import sys

# Nach einem Update auf Streamlit Cloud liegen neue Dateien auf der Platte, eigene Module können aber noch in der
# alten Fassung im Speicher stecken (Folge: AttributeError bei neuen Funktionen). Hat sich eine Datei in terminal/
# oder bewertung/ geändert, werden diese Module deshalb frisch geladen.
_WURZEL = os.path.dirname(os.path.abspath(__file__))


def _stand() -> float:
    neuester = 0.0
    for ordner in ("terminal", "bewertung"):
        pfad = os.path.join(_WURZEL, ordner)
        for datei in os.listdir(pfad):
            if datei.endswith(".py"):
                neuester = max(neuester, os.path.getmtime(os.path.join(pfad, datei)))
    return neuester


_aktuell = _stand()
if getattr(sys, "_finanzterminal_stand", None) not in (None, _aktuell):
    for _name in [n for n in list(sys.modules) if n.split(".")[0] in ("terminal", "bewertung")]:
        del sys.modules[_name]
sys._finanzterminal_stand = _aktuell

import streamlit as st  # noqa: E402

from bewertung import design as d  # noqa: E402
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
        st.Page("seiten/aktienbewertung.py", title="Deep Research", icon=":material/query_stats:"),
        st.Page("seiten/watchlist.py", title="Watchlist", icon=":material/visibility:"),
        st.Page("seiten/screener.py", title="Screener", icon=":material/filter_alt:"),
    ],
    "Anleihen": [
        st.Page("seiten/anleihen_markt.py", title="Anleihen", icon=":material/stacked_line_chart:"),
        st.Page("seiten/anleihen.py", title="Anleihenrechner", icon=":material/percent:"),
    ],
    "Portfolio": [
        st.Page("seiten/depot.py", title="Mein Depot", icon=":material/account_balance_wallet:"),
        st.Page("seiten/backtesting.py", title="Backtesting", icon=":material/timeline:"),
        st.Page("seiten/depot_check.py", title="Depot-Check", icon=":material/fact_check:"),
    ],
    "Rechner": [
        st.Page("seiten/optionen.py", title="Optionen", icon=":material/functions:"),
        st.Page("seiten/steuern.py", title="Steuern", icon=":material/receipt_long:"),
        st.Page("seiten/rente.py", title="Rentenrechner", icon=":material/elderly:"),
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
