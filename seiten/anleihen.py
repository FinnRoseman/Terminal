"""Seite Anleihenrechner: Kurs, Rendite, Duration und Konvexität einer Anleihe mit festem Kupon."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import FARBEN, zahl
from terminal import rechner, ui

st.markdown(ui.kopf_html("Anleihenrechner", "Rechne Kurs und Rendite einer Anleihe mit festem Kupon ineinander um und sieh, "
                                     "wie stark der Kurs auf Zinsänderungen reagiert."), unsafe_allow_html=True)

c = st.columns(4)
kupon = c[0].number_input("Kupon p. a. (%)", 0.0, 30.0, 3.0, step=0.125, key="tt_anl_kupon") / 100
laufzeit = c[1].number_input("Restlaufzeit (Jahre)", 0.25, 100.0, 10.0, step=0.5, key="tt_anl_laufzeit")
frequenz = c[2].selectbox("Zinszahlungen pro Jahr", [1, 2, 4], key="tt_anl_freq",
                          help="Deutsche Bundesanleihen: 1, US-Treasuries: 2.")
modus = c[3].segmented_control("Eingabe", ["Rendite", "Kurs"], default="Rendite", key="tt_anl_modus") or "Rendite"

if modus == "Rendite":
    rendite = st.number_input("Rendite bis Fälligkeit p. a. (%)", -5.0, 50.0, 2.6, step=0.05, key="tt_anl_rendite") / 100
else:
    kurs_eingabe = st.number_input("Kurs (% vom Nennwert)", 1.0, 300.0, 103.0, step=0.1, key="tt_anl_kurs")
    rendite = rechner.anleihe_rendite(kurs_eingabe, kupon, laufzeit, frequenz)
    if rendite is None:
        st.error("Zu diesem Kurs gibt es keine sinnvolle Rendite.")
        st.stop()

erg = rechner.anleihe_kennzahlen(kupon, laufzeit, rendite, frequenz)
st.markdown(ui.kacheln_html([
    ("Kurs", f"{zahl(erg.kurs, 3)} %", "vom Nennwert, ohne Stückzinsen"),
    ("Rendite bis Fälligkeit", f"{zahl(erg.rendite * 100, 3)} %", "pro Jahr"),
    ("Modifizierte Duration", zahl(erg.modifiziert, 2), f"Macaulay-Duration {zahl(erg.macaulay, 2)} Jahre"),
    ("Konvexität", zahl(erg.konvexitaet, 1), ""),
    ("DV01", zahl(erg.dv01, 4), "Kursänderung je Basispunkt, 100 Nennwert"),
]), unsafe_allow_html=True)

st.markdown(f"Steigt die Rendite um 1 Prozentpunkt, fällt der Kurs laut Duration um etwa "
            f"**{zahl(erg.modifiziert, 1)} %**. Die Konvexität dämpft Verluste und verstärkt Gewinne etwas.")

links, rechts = st.columns([3, 2], gap="medium")
with links:
    ys = np.linspace(max(-0.02, rendite - 0.04), rendite + 0.04, 121)
    kurse = [rechner.anleihe_kurs(kupon, laufzeit, y, frequenz) for y in ys]
    naeherung = [erg.kurs * (1 - erg.modifiziert * (y - rendite) + 0.5 * erg.konvexitaet * (y - rendite) ** 2) for y in ys]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ys * 100, y=kurse, mode="lines", name="tatsächlicher Kurs",
                             line=dict(color=FARBEN["ink"], width=2.4),
                             hovertemplate="Rendite %{x:.2f} %<br>Kurs %{y:.2f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=ys * 100, y=naeherung, mode="lines", name="Näherung Duration und Konvexität",
                             line=dict(color=FARBEN["brass"], width=1.8, dash="dash"), hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=[rendite * 100], y=[erg.kurs], mode="markers", showlegend=False, hoverinfo="skip",
                             marker=dict(color=FARBEN["brass"], size=11, symbol="diamond", line=dict(color="white", width=2))))
    d.stil(fig, 360, x_titel="Rendite in %", y_titel="Kurs in % vom Nennwert")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    st.markdown("**Kurs in Abhängigkeit von der Rendite**")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})
with rechts:
    st.markdown("**Kursänderung bei Renditeänderung**")
    szen = []
    for bp in (-200, -100, -50, 50, 100, 200):
        neu = rechner.anleihe_kurs(kupon, laufzeit, rendite + bp / 10000, frequenz)
        szen.append({"Rendite": f"{'+' if bp > 0 else '−'}{abs(bp)} Bp", "Neuer Kurs": neu,
                     "Änderung": (neu / erg.kurs - 1) * 100})
    st.dataframe(pd.DataFrame(szen), hide_index=True, column_config={
        "Neuer Kurs": st.column_config.NumberColumn(format="%.2f"),
        "Änderung": st.column_config.NumberColumn(format="%+.2f %%")})

with st.expander("Zahlungsplan je 100 Nennwert"):
    st.dataframe(pd.DataFrame([{"Zeitpunkt (Jahre)": t, "Zahlung": cf, "Barwert": bw} for t, cf, bw in erg.zahlungen]),
                 hide_index=True, column_config={"Zahlung": st.column_config.NumberColumn(format="%.3f"),
                                                 "Barwert": st.column_config.NumberColumn(format="%.3f")})
st.caption("Vereinfachung: Bewertungstag ist ein Kupontermin, Stückzinsen und Kalenderkonventionen bleiben außen vor.")
