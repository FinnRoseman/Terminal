"""Seite Screener: Aktien nach Region, Branche, Größe und Kennzahlen filtern (Yahoo-Screener)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from terminal import daten, ui, zustand

st.markdown(ui.kopf_html("Screener", "Finde Aktien nach Land, Branche, Börsenwert, KGV und Dividende. Bis zu 250 "
                                     "Treffer, sortiert nach Börsenwert."), unsafe_allow_html=True)

REGIONEN = {"de": "Deutschland", "us": "USA", "fr": "Frankreich", "nl": "Niederlande", "ch": "Schweiz",
            "gb": "Großbritannien", "it": "Italien", "es": "Spanien", "dk": "Dänemark", "se": "Schweden",
            "jp": "Japan", "ca": "Kanada"}
SEKTOREN = {"": "Alle Branchen", "Technology": "Technologie", "Healthcare": "Gesundheit",
            "Financial Services": "Finanzen", "Industrials": "Industrie", "Consumer Cyclical": "Zyklischer Konsum",
            "Consumer Defensive": "Basiskonsum", "Communication Services": "Kommunikation", "Energy": "Energie",
            "Basic Materials": "Rohstoffe und Chemie", "Real Estate": "Immobilien", "Utilities": "Versorger"}
LISTEN = {"undervalued_large_caps": "Günstige große Werte", "undervalued_growth_stocks": "Günstige Wachstumswerte",
          "growth_technology_stocks": "Wachstum Technologie", "most_actives": "Meistgehandelt heute",
          "day_gainers": "Gewinner heute", "day_losers": "Verlierer heute", "aggressive_small_caps": "Kleine Werte"}

modus = st.segmented_control("Art der Suche", ["Eigene Filter", "Fertige Listen (USA)"], default="Eigene Filter",
                             key="tt_sc_modus")

if modus == "Fertige Listen (USA)":
    liste = st.selectbox("Liste von Yahoo Finance", list(LISTEN), format_func=LISTEN.get, key="tt_sc_liste")
    with st.spinner("Suche …"):
        roh, fehler = daten.screen(liste=liste, groesse=100)
    filter_lokal = {}
else:
    with st.form("tf_screener", border=False):
        c = st.columns(3)
        region = c[0].selectbox("Land", list(REGIONEN), format_func=REGIONEN.get, key="tt_sc_region")
        sektor = c[1].selectbox("Branche", list(SEKTOREN), format_func=SEKTOREN.get, key="tt_sc_sektor")
        min_kap = c[2].number_input("Börsenwert mindestens (Mrd.)", 0.0, 3000.0, 1.0, step=1.0, key="tt_sc_kap")
        c = st.columns(3)
        max_kgv = c[0].number_input("KGV höchstens (0 = egal)", 0.0, 500.0, 0.0, step=1.0, key="tt_sc_kgv")
        max_kbv = c[1].number_input("KBV höchstens (0 = egal)", 0.0, 100.0, 0.0, step=0.5, key="tt_sc_kbv")
        min_div = c[2].number_input("Dividendenrendite mindestens (%)", 0.0, 20.0, 0.0, step=0.5, key="tt_sc_div")
        st.form_submit_button("Suchen", type="primary")
    spez = {"region": region, "sektor": sektor or None, "min_kap": min_kap * 1e9 if min_kap else None}
    with st.spinner("Suche …"):
        roh, fehler = daten.screen(spez, groesse=250)
    filter_lokal = {"kgv": max_kgv, "kbv": max_kbv, "div": min_div}

if roh.empty:
    if "401" in fehler or "Unauthorized" in fehler:
        st.warning("Yahoo lässt den Screener von diesem Server aus gerade nicht zu (Fehler 401, fehlende Anmeldung "
                   "bei Yahoo). Das betrifft nur Screener, Optionsketten und Analystenschätzungen. Ein Neustart der "
                   "App unter „Manage app“ → „Reboot app“ behebt das oft.")
    else:
        st.warning("Keine Treffer oder Yahoo hat die Suche gerade abgelehnt." + (f" ({fehler})" if fehler else ""))
    st.stop()


def spalte(name: str, faktor: float = 1.0) -> pd.Series:
    return pd.to_numeric(roh[name], errors="coerce") * faktor if name in roh else pd.Series([None] * len(roh))


div = spalte("trailingAnnualDividendYield", 100)
if div.isna().all():
    div = spalte("dividendYield")
tab = pd.DataFrame({
    "Name": roh.get("longName", roh.get("shortName", roh.get("symbol"))),
    "Ticker": roh["symbol"],
    "Kurs": spalte("regularMarketPrice"),
    "Währung": roh.get("currency", ""),
    "Heute": spalte("regularMarketChangePercent"),
    "Börsenwert (Mrd.)": spalte("marketCap", 1e-9),
    "KGV": spalte("trailingPE"),
    "KGV erw.": spalte("forwardPE"),
    "KBV": spalte("priceToBook"),
    "Div.-Rendite": div,
    "52 Wochen": spalte("fiftyTwoWeekChangePercent"),
    "Analysten": roh.get("averageAnalystRating", ""),
})
if filter_lokal.get("kgv"):
    tab = tab[(tab["KGV"] > 0) & (tab["KGV"] <= filter_lokal["kgv"])]
if filter_lokal.get("kbv"):
    tab = tab[(tab["KBV"] > 0) & (tab["KBV"] <= filter_lokal["kbv"])]
if filter_lokal.get("div"):
    tab = tab[tab["Div.-Rendite"] >= filter_lokal["div"]]
tab = tab.reset_index(drop=True)

st.markdown(f'<div class="ab tt-hinweis">{len(tab)} Treffer. Wähle eine Zeile aus, um die Aktie zu bewerten oder '
            'zu übernehmen.</div>', unsafe_allow_html=True)
auswahl = st.dataframe(
    tab, hide_index=True, on_select="rerun", selection_mode="single-row", key="tx_sc_tabelle",
    column_config={"Kurs": st.column_config.NumberColumn(format="%.2f"),
                   "Heute": st.column_config.NumberColumn(format="%+.2f %%"),
                   "Börsenwert (Mrd.)": st.column_config.NumberColumn(format="%.1f"),
                   "KGV": st.column_config.NumberColumn(format="%.1f"),
                   "KGV erw.": st.column_config.NumberColumn(format="%.1f"),
                   "KBV": st.column_config.NumberColumn(format="%.2f"),
                   "Div.-Rendite": st.column_config.NumberColumn(format="%.2f %%"),
                   "52 Wochen": st.column_config.NumberColumn(format="%+.1f %%")})
if auswahl.selection.rows:
    z = tab.iloc[auswahl.selection.rows[0]]
    st.markdown(f"**{z['Name']}** ({z['Ticker']})")
    c = st.columns([1.3, 1.7, 1.6, 3])
    if c[0].button("Bewerten", type="primary", icon=":material/query_stats:", key="tb_sc_bewerten"):
        zustand.zur_bewertung(z["Ticker"])
    if c[1].button("Auf die Watchlist", icon=":material/visibility:", key="tb_sc_wl"):
        st.toast("Zur Watchlist hinzugefügt." if zustand.auf_watchlist(z["Ticker"]) else "Steht schon auf der Watchlist.")
    if c[2].button("Ins Portfolio", icon=":material/add_chart:", key="tb_sc_pf"):
        st.toast("Steht jetzt im Backtesting." if zustand.ins_portfolio(z["Ticker"]) else "Ist schon im Portfolio.")
