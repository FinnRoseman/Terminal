"""Seite Nachrichten: Schlagzeilen aus Wirtschaftsmedien und Notenbanken, dazu Meldungen zu deinen Werten.

Gezeigt werden nur Titel, Quelle und Zeit mit Link zum Original.
"""
from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from terminal import daten, depot, ui, zustand

st.markdown(ui.kopf_html("Nachrichten", "Aktuelle Schlagzeilen mit Link zum Originalartikel. Sortiert nach Zeit, "
                                        "neueste zuerst."), unsafe_allow_html=True)

FEEDS = {
    "tagesschau Wirtschaft": "https://www.tagesschau.de/wirtschaft/index~rss2.xml",
    "FAZ Finanzen": "https://www.faz.net/rss/aktuell/finanzen/",
    "Spiegel Wirtschaft": "https://www.spiegel.de/wirtschaft/index.rss",
    "CNBC": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "EZB": "https://www.ecb.europa.eu/rss/press.html",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
}

markt_tab, werte_tab = st.tabs(["Markt und Wirtschaft", "Zu deinen Werten"])

with markt_tab:
    auswahl = st.pills("Quellen", list(FEEDS), selection_mode="multi", default=list(FEEDS), key="tt_news_quellen")
    with st.spinner("Lade Schlagzeilen …"):
        alle, fehlend = [], []
        for name in auswahl or []:
            eintraege = daten.rss(FEEDS[name], name)
            if eintraege:
                alle.extend(eintraege)
            else:
                fehlend.append(name)
    alt = datetime(1970, 1, 1, tzinfo=timezone.utc)
    alle.sort(key=lambda e: e.get("zeit") or alt, reverse=True)
    if alle:
        st.markdown(ui.news_html(alle[:60]), unsafe_allow_html=True)
    elif auswahl:
        st.info("Gerade konnten keine Schlagzeilen geladen werden. Versuch es in ein paar Minuten erneut.")
    if fehlend:
        st.caption("Nicht erreichbar: " + ", ".join(fehlend) + ".")

with werte_tab:
    # Deine Werte: die Positionen aus Mein Depot, dazu die Watchlist (nicht mehr das Backtesting-Portfolio)
    tickers = list(dict.fromkeys(list(depot.kaeufe_je_ticker(st.session_state.get("depot_kaeufe")))
                                 + zustand.watchlist()))
    if not tickers:
        st.info("Noch keine Werte. Trag dein Depot unter Mein Depot ein oder lege eine Watchlist an.")
        st.page_link("seiten/depot.py", label="Zu Mein Depot", icon=":material/account_balance_wallet:")
    else:
        # Gemerkte Auswahl an die aktuellen Werte anpassen: Verschwundene raus, neu hinzugekommene rein
        bekannt = st.session_state.get("_news_optionen", [])
        if "tt_news_werte" in st.session_state:
            auswahl = [t for t in (st.session_state["tt_news_werte"] or []) if t in tickers]
            neu = [t for t in tickers if t not in bekannt and t not in auswahl]
            st.session_state["tt_news_werte"] = auswahl + neu[:max(0, 12 - len(auswahl))]
        st.session_state["_news_optionen"] = tickers
        st.caption("Aus Mein Depot und deiner Watchlist.")
        gewaehlt = st.pills("Werte", tickers, selection_mode="multi", default=tickers[:12], key="tt_news_werte")
        with st.spinner("Lade Meldungen …"):
            meldungen = [m for t in (gewaehlt or []) for m in daten.news(t)]
        meldungen.sort(key=lambda e: e.get("zeit") or datetime(1970, 1, 1, tzinfo=timezone.utc), reverse=True)
        if meldungen:
            st.markdown(ui.news_html(meldungen[:60]), unsafe_allow_html=True)
        else:
            st.info("Yahoo Finance liefert zu diesen Werten gerade keine Meldungen.")
