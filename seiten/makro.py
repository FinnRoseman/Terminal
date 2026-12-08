"""Seite Makro: Leitzinsen, Inflation, Arbeitsmarkt und Zinskurven für Euroraum und USA."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import FARBEN, zahl
from terminal import daten, quellen, ui

st.markdown(ui.kopf_html("Makro", "Leitzinsen, Inflation, Arbeitsmarkt und Zinskurven. Offizielle Daten der EZB "
                                  "und der Federal Reserve Bank of St. Louis (FRED)."), unsafe_allow_html=True)

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
EZ_FARBE, US_FARBE = FARBEN["methode"], FARBEN["brass"]


def stand(s: pd.Series, monatlich: bool) -> str:
    if s.empty:
        return ""
    t = s.index[-1]
    return f"Stand {MONATE[t.month - 1]} {t.year}" if monatlich else f"Stand {t:%d.%m.%Y}"


def jahresrate(index: pd.Series) -> pd.Series:
    return (index.pct_change(12, fill_method=None) * 100).dropna()


def kachel(label: str, s: pd.Series, monatlich: bool, einheit: str = "%", vergleich: str = "Vormonat"):
    if s.empty:
        return (label, "–", "Daten gerade nicht verfügbar")
    wert = f"{zahl(s.iloc[-1], 2)} {einheit}".strip()
    hinweis = stand(s, monatlich)
    if monatlich and len(s) > 1:
        hinweis += f", {vergleich} {zahl(s.iloc[-2], 2)} {einheit}".rstrip()
    elif not monatlich and len(s) > 260:
        hinweis += f", vor einem Jahr {zahl(s.iloc[-261], 2)} {einheit}"
    return (label, wert, hinweis)


with st.spinner("Lade Makrodaten …"):
    ez_zins = daten.ezb_reihe("FM", "B.U2.EUR.4F.KR.DFR.LEV")
    ez_inflation = daten.ezb_reihe("ICP", "M.U2.N.000000.4.ANR")
    ez_arbeitslos = daten.ezb_reihe("LFSI", "M.I9.S.UNEHRT.TOTAL0.15_74.T")
    kurve_ez = daten.ezb_kurve()
    us_zins = daten.fred("DFF")
    us_cpi = jahresrate(daten.fred("CPIAUCSL"))
    us_kern = jahresrate(daten.fred("CPILFESL"))
    us_arbeitslos = daten.fred("UNRATE")
    us_10j = daten.fred("DGS10")
    us_spread = daten.fred("T10Y2Y")

ez_10j = kurve_ez["10Y"].dropna() if "10Y" in kurve_ez else pd.Series(dtype=float)

st.subheader("Euroraum")
st.markdown(ui.kacheln_html([
    kachel("EZB-Einlagezins", ez_zins, False),
    kachel("Inflation (HVPI, ggü. Vorjahr)", ez_inflation, True),
    kachel("Arbeitslosenquote", ez_arbeitslos, True),
    kachel("Rendite 10 Jahre (Staatsanleihen AAA)", ez_10j, False),
]), unsafe_allow_html=True)

st.subheader("USA")
st.markdown(ui.kacheln_html([
    kachel("Fed Funds Rate", us_zins, False),
    kachel("Inflation (CPI, ggü. Vorjahr)", us_cpi, True),
    kachel("Kerninflation (ohne Energie, Nahrung)", us_kern, True),
    kachel("Arbeitslosenquote", us_arbeitslos, True),
    kachel("Rendite 10 Jahre", us_10j, False),
    kachel("Zinsdifferenz 10 J. minus 2 J.", us_spread, False, "Pp"),
]), unsafe_allow_html=True)


def vergleich(titel: str, reihen: list, y_titel: str, jahre: int = 10):
    """Linien für Euroraum und USA; Legende plus Beschriftung am Linienende."""
    fig = go.Figure()
    start = pd.Timestamp.today() - pd.DateOffset(years=jahre)
    gezeigt = False
    for name, s, farbe in reihen:
        s = s[s.index >= start]
        if s.empty:
            continue
        gezeigt = True
        fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", name=name, line=dict(color=farbe, width=2.2),
                                 hovertemplate=f"{name}<br>%{{x|%m.%Y}}: %{{y:,.2f}}<extra></extra>"))
        fig.add_annotation(x=s.index[-1], y=s.iloc[-1], text=f"{name} {zahl(s.iloc[-1], 1)}", showarrow=False,
                           xanchor="left", xshift=6, font=dict(color=farbe, size=12))
    if not gezeigt:
        st.info(f"{titel}: Daten gerade nicht verfügbar.")
        return
    d.stil(fig, 330, y_titel=y_titel)
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12, x=0, font=dict(size=12)),
                      margin=dict(l=8, r=110, t=40, b=36))
    st.markdown(f"**{titel}**")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


c1, c2 = st.columns(2, gap="medium")
with c1:
    vergleich("Leitzinsen", [("EZB", ez_zins, EZ_FARBE), ("Fed", us_zins, US_FARBE)], "%")
with c2:
    vergleich("Inflation gegenüber Vorjahr", [("Euroraum", ez_inflation, EZ_FARBE), ("USA", us_cpi, US_FARBE)], "%")
c1, c2 = st.columns(2, gap="medium")
with c1:
    vergleich("Arbeitslosenquote", [("Euroraum", ez_arbeitslos, EZ_FARBE), ("USA", us_arbeitslos, US_FARBE)], "%")
with c2:
    vergleich("Zinsdifferenz USA 10 Jahre minus 2 Jahre", [("USA", us_spread, US_FARBE)], "Prozentpunkte")

# ----------------------------------------------------------------------------
# Zinskurven
# ----------------------------------------------------------------------------
st.subheader("Zinskurven heute und vor einem Jahr")
US_LAUFZEITEN = [("DGS1MO", 1 / 12), ("DGS3MO", 0.25), ("DGS6MO", 0.5), ("DGS1", 1), ("DGS2", 2), ("DGS3", 3),
                 ("DGS5", 5), ("DGS7", 7), ("DGS10", 10), ("DGS20", 20), ("DGS30", 30)]


def kurve_zeichnen(titel: str, punkte_heute: list, punkte_vorjahr: list, datum_heute, datum_vorjahr):
    if len(punkte_heute) < 3:
        st.info(f"{titel}: Daten gerade nicht verfügbar.")
        return
    fig = go.Figure()
    for punkte, name, farbe, strich in ((punkte_vorjahr, f"vor einem Jahr ({datum_vorjahr:%d.%m.%Y})", "#A3AEBD", "dash"),
                                         (punkte_heute, f"heute ({datum_heute:%d.%m.%Y})", FARBEN["ink"], "solid")):
        if len(punkte) < 3:
            continue
        xs, ys = zip(*punkte)
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines+markers", name=name,
                                 line=dict(color=farbe, width=2.2, dash=strich), marker=dict(size=7, color=farbe),
                                 hovertemplate="%{x:.2g} Jahre: %{y:.2f} %<extra>" + name + "</extra>"))
    d.stil(fig, 330, x_titel="Restlaufzeit in Jahren", y_titel="Rendite in %")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12, x=0, font=dict(size=12)),
                      xaxis=dict(type="log", tickvals=[0.25, 0.5, 1, 2, 5, 10, 20, 30],
                                 ticktext=["3M", "6M", "1", "2", "5", "10", "20", "30"]))
    st.markdown(f"**{titel}**")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


c1, c2 = st.columns(2, gap="medium")
with c1:
    if not kurve_ez.empty:
        heute = kurve_ez.dropna(how="all").index[-1]
        vorjahr_idx = kurve_ez.index[kurve_ez.index <= heute - pd.DateOffset(years=1)]
        vorjahr = vorjahr_idx[-1] if len(vorjahr_idx) else kurve_ez.index[0]
        def punkte(tag):
            zeile = kurve_ez.loc[tag]
            return sorted((quellen.laufzeit_jahre(k), float(v)) for k, v in zeile.items() if pd.notna(v))
        kurve_zeichnen("Euro-Staatsanleihen (AAA)", punkte(heute), punkte(vorjahr), heute, vorjahr)
    else:
        st.info("Euro-Zinskurve: Daten gerade nicht verfügbar.")
with c2:
    reihen = {code: daten.fred(code) for code, _ in US_LAUFZEITEN}
    tab = pd.DataFrame(reihen).dropna(how="all")
    if len(tab):
        heute = tab.dropna(thresh=6).index[-1]
        vorher = tab.index[tab.index <= heute - pd.DateOffset(years=1)]
        vorjahr = vorher[-1] if len(vorher) else tab.index[0]
        def punkte_us(tag):
            return [(lz, float(tab.loc[tag, code])) for code, lz in US_LAUFZEITEN if pd.notna(tab.loc[tag, code])]
        kurve_zeichnen("US-Staatsanleihen", punkte_us(heute), punkte_us(vorjahr), heute, vorjahr)
    else:
        st.info("US-Zinskurve: Daten gerade nicht verfügbar.")
