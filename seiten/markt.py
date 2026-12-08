"""Seite Märkte: Indizes, Zinsen, Währungen, Rohstoffe und Krypto auf einen Blick."""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import FARBEN
from terminal import daten, markt, ui

st.markdown(ui.kopf_html("Märkte", "Die wichtigsten Indizes, Zinsen, Währungen und Rohstoffe. Kurse von Yahoo "
                                   "Finance, je nach Börse bis zu 15 Minuten verzögert."), unsafe_allow_html=True)

with st.spinner("Lade Kurse …"):
    kurse = daten.kurse(markt.alle_ticker(), period="1y")

if kurse.empty:
    st.warning("Yahoo Finance liefert gerade keine Kurse. Lade die Seite in ein, zwei Minuten neu.")
    st.stop()

gruppen = {name: markt.tabelle(kurse, liste) for name, liste in markt.INSTRUMENTE.items()}
st.markdown(ui.kurstabelle_html("Aktienindizes", gruppen["Aktienindizes"]), unsafe_allow_html=True)
links, rechts = st.columns(2, gap="medium")
with links:
    st.markdown(ui.kurstabelle_html("Währungen", gruppen["Währungen"]), unsafe_allow_html=True)
    st.markdown(ui.kurstabelle_html("Anleihen USA (Rendite)", gruppen["Anleihen USA"]), unsafe_allow_html=True)
with rechts:
    st.markdown(ui.kurstabelle_html("Rohstoffe", gruppen["Rohstoffe"]), unsafe_allow_html=True)
    st.markdown(ui.kurstabelle_html("Krypto und Volatilität", gruppen["Krypto und Volatilität"]),
                unsafe_allow_html=True)
letzter = max((z.datum for g in gruppen.values() for z in g if z.datum is not None), default=None)
if letzter is not None:
    st.markdown(f'<div class="ab tt-hinweis">Letzter Handelstag in den Daten: {letzter:%d.%m.%Y}. '
                'Bei Zinsen ist die Veränderung in Basispunkten angegeben (100 Bp = 1 Prozentpunkt).</div>',
                unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Verlauf eines Instruments
# ----------------------------------------------------------------------------
st.subheader("Verlauf")
namen = {t: f"{n} ({t})" for gruppe in markt.INSTRUMENTE.values() for t, n, _ in gruppe}
c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
auswahl = c1.selectbox("Instrument", list(namen), format_func=namen.get, key="tt_markt_instrument")
zeitraum = c2.segmented_control("Zeitraum", ["1 Monat", "6 Monate", "1 Jahr", "5 Jahre", "Maximal"],
                                default="1 Jahr", key="tt_markt_zeitraum")
perioden = {"1 Monat": "1mo", "6 Monate": "6mo", "1 Jahr": "1y", "5 Jahre": "5y", "Maximal": "max"}
reihe = daten.kurse([auswahl], period=perioden.get(zeitraum or "1 Jahr", "1y"))
if reihe.empty or auswahl not in reihe:
    st.info("Für diesen Zeitraum liefert Yahoo gerade keine Daten.")
else:
    s = reihe[auswahl].dropna()
    art = markt.art_von(auswahl)
    fig = go.Figure(go.Scatter(x=s.index, y=s.values, mode="lines", line=dict(color=FARBEN["methode"], width=2),
                               fill="tozeroy" if art != "zins" else None, fillcolor="rgba(59,91,143,0.08)",
                               hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.2f}<extra></extra>"))
    d.stil(fig, 380, y_titel="Rendite in %" if art == "zins" else "")
    lo, hi = float(s.min()), float(s.max())
    rand = (hi - lo) * 0.08 or abs(hi) * 0.02 or 1
    fig.update_layout(yaxis=dict(range=[lo - rand, hi + rand]), margin=dict(l=8, r=16, t=16, b=36))
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})
