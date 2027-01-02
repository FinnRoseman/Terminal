"""Seite Makro: Leitzinsen, Inflation, Arbeitsmarkt, Zinskurven und Credit Spreads für Euroraum und USA."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import FARBEN, zahl
from terminal import anleihen_markt as am
from terminal import daten, quellen, ui, zins_grafik

st.markdown(ui.kopf_html("Makro", "Leitzinsen, Inflation, Arbeitsmarkt, Zinskurven und Risikoaufschläge von "
                                  "Unternehmensanleihen. Offizielle Daten der EZB und der Federal Reserve Bank of "
                                  "St. Louis (FRED)."), unsafe_allow_html=True)

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
EZ_FARBE, US_FARBE = FARBEN["methode"], FARBEN["brass"]


def stand(s: pd.Series, monatlich: bool) -> str:
    if s.empty:
        return ""
    t = s.index[-1]
    return f"Stand {MONATE[t.month - 1]} {t.year}" if monatlich else f"Stand {t:%d.%m.%Y}"


def jahresrate(index: pd.Series) -> pd.Series:
    return (index.pct_change(12, fill_method=None) * 100).dropna()


NBSP = "\u00a0"


def kachel(label: str, s: pd.Series, monatlich: bool, einheit: str = "%", vergleich: str = "Vormonat",
           seit=None, stellen: int = 2):
    if s.empty:
        return (label, "–", "Daten gerade nicht verfügbar")
    wert = f"{zahl(s.iloc[-1], stellen)} {einheit}".strip()
    if seit is not None:
        return (label, wert, f"gilt seit {seit:%d.%m.%Y}")
    hinweis = stand(s, monatlich)
    if monatlich and len(s) > 1:
        hinweis += f", {vergleich} {zahl(s.iloc[-2], 2)}{NBSP}{einheit}"
    elif not monatlich and len(s) > 260:
        vorjahr = s[s.index <= s.index[-1] - pd.DateOffset(years=1)]
        if len(vorjahr):
            hinweis += f", vor einem Jahr {zahl(vorjahr.iloc[-1], stellen)}{NBSP}{einheit}"
    return (label, wert, hinweis)


with st.spinner("Lade Makrodaten …"):
    ez_zins = daten.ezb_reihe("FM", "B.U2.EUR.4F.KR.DFR.LEV")
    # Seit Februar 2026 veröffentlicht die EZB den HVPI im neuen Datensatz HICP (ECOICOP 2, Basis 2025 = 100)
    ez_inflation = daten.ezb_reihe("HICP", "M.U2.N.000000.4D0.ANR")
    if ez_inflation.empty:
        ez_inflation = daten.ezb_reihe("ICP", "M.U2.N.000000.4.ANR")
    ez_arbeitslos = daten.ezb_reihe("LFSI", "M.I9.S.UNEHRT.TOTAL0.15_74.T")
    kurve_ez = daten.ezb_kurve()
    us_zins = daten.fred("DFF")
    us_cpi = jahresrate(daten.fred("CPIAUCSL"))
    us_kern = jahresrate(daten.fred("CPILFESL"))
    us_arbeitslos = daten.fred("UNRATE")
    us_10j = daten.fred("DGS10")
    us_spread = daten.fred("T10Y2Y")

ez_10j = kurve_ez["10Y"].dropna() if "10Y" in kurve_ez else daten.leere_reihe("10Y")
ez_zins_seit = ez_zins.index[-1] if not ez_zins.empty else None
if not ez_zins.empty and ez_zins.index[-1] < pd.Timestamp.today().normalize():
    ez_zins = pd.concat([ez_zins, pd.Series([ez_zins.iloc[-1]], index=[pd.Timestamp.today().normalize()])])

st.subheader("Euroraum")
st.markdown(ui.kacheln_html([
    kachel("EZB-Einlagezins", ez_zins, False, seit=ez_zins_seit),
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


def vergleich(titel: str, reihen: list, y_titel: str, jahre: int = 10, treppe: bool = False):
    """Linien für Euroraum und USA; Legende plus Beschriftung am Linienende."""
    fig = go.Figure()
    start = pd.Timestamp.today() - pd.DateOffset(years=jahre)
    gezeigt = False
    for name, s, farbe in reihen:
        # Leere Reihen (Quelle gerade nicht erreichbar) haben keinen Datumsindex und werden übersprungen
        if s is None or s.empty or not isinstance(s.index, pd.DatetimeIndex):
            continue
        s = s[s.index >= start]
        if s.empty:
            continue
        gezeigt = True
        fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", name=name,
                                 line=dict(color=farbe, width=2.2, shape="hv" if treppe else "linear"),
                                 hovertemplate=f"{name}<br>%{{x|%m.%Y}}: %{{y:,.2f}}<extra></extra>"))
        fig.add_annotation(x=s.index[-1], y=s.iloc[-1], text=f"{name} {zahl(s.iloc[-1], 1)}", showarrow=False,
                           xanchor="left", xshift=6, font=dict(color=farbe, size=12))
    if not gezeigt:
        st.info(f"{titel}: Daten gerade nicht verfügbar.")
        return
    d.stil(fig, 330, y_titel=y_titel)
    fig.update_layout(showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)),
                      margin=dict(l=8, r=110, t=40, b=36),
                      xaxis=dict(range=[start, pd.Timestamp.today() + pd.DateOffset(months=2)]))
    st.markdown(f"**{titel}**")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


c1, c2 = st.columns(2, gap="medium")
with c1:
    vergleich("Leitzinsen", [("EZB", ez_zins, EZ_FARBE), ("Fed", us_zins, US_FARBE)], "%", treppe=True)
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
    fig.update_layout(showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)),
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
    vollstaendig = tab.dropna(thresh=6) if len(tab) else tab
    if len(vollstaendig):
        heute = vollstaendig.index[-1]
        vorher = tab.index[tab.index <= heute - pd.DateOffset(years=1)]
        vorjahr = vorher[-1] if len(vorher) else tab.index[0]
        def punkte_us(tag):
            return [(lz, float(tab.loc[tag, code])) for code, lz in US_LAUFZEITEN if pd.notna(tab.loc[tag, code])]
        kurve_zeichnen("US-Staatsanleihen", punkte_us(heute), punkte_us(vorjahr), heute, vorjahr)
    else:
        st.info("US-Zinskurve: Daten gerade nicht verfügbar.")

st.page_link("seiten/anleihen_markt.py", label="Mehr Renditen, Kurven und Spreads auf der Seite Anleihen",
             icon=":material/arrow_forward:")

# ----------------------------------------------------------------------------
# Credit Spreads
# ----------------------------------------------------------------------------
st.subheader("Credit Spreads")
st.caption("Wie viel Zins Unternehmen über Staatsanleihen gleicher Laufzeit zahlen müssen (optionsbereinigter "
           "Aufschlag, OAS). Steigende Aufschläge zeigen Stress am Kreditmarkt, sehr enge Aufschläge viel "
           "Risikobereitschaft. 100 Basispunkte (Bp) sind 1 Prozentpunkt.")

OAS = [("BAMLC0A0CM", "US Investment Grade"), ("BAMLC0A4CBBB", "US BBB"), ("BAMLH0A0HYM2", "US High Yield"),
       ("BAMLH0A3HYC", "US CCC und schlechter"), ("BAMLHE00EHYIOAS", "Euro High Yield"),
       ("BAMLEMCBPIOAS", "Schwellenländer, Unternehmen")]
RATINGS = [("BAMLC0A1CAAA", "AAA"), ("BAMLC0A2CAA", "AA"), ("BAMLC0A3CA", "A"), ("BAMLC0A4CBBB", "BBB"),
           ("BAMLH0A1HYBB", "BB"), ("BAMLH0A2HYB", "B"), ("BAMLH0A3HYC", "CCC")]
with st.spinner("Lade Credit Spreads …"):
    kredit = daten.fred_mehrere([c for c, _ in OAS + RATINGS] + ["BAA10Y", "USREC"])
bp = {c: s * 100 for c, s in kredit.items() if c != "USREC"}


def kachel_bp(label: str, s: pd.Series, zusatz: str = ""):
    label, wert, hinweis = kachel(label, s, False, "Bp", stellen=0)
    if zusatz and not s.empty:
        hinweis += zusatz
    return (label, wert, hinweis)


def spanne(s: pd.Series) -> str:
    return f", 3 Jahre: {zahl(s.min(), 0)} bis {zahl(s.max(), 0)}{NBSP}Bp" if len(s) > 250 else ""


baa = bp["BAA10Y"]
baa_lage = am.lage_text(am.perzentil(baa))
st.markdown(ui.kacheln_html(
    [kachel_bp(n, bp[c], spanne(bp[c])) for c, n in OAS]
    + [kachel_bp("Moody's Baa minus 10 J. Treasury", baa, f", seit 1986 {baa_lage}" if baa_lage else "")]),
    unsafe_allow_html=True)

c1, c2 = st.columns(2, gap="medium")
with c1:
    st.markdown("**Aufschläge der letzten drei Jahre**")
    fig = zins_grafik.linien([("US Investment Grade", bp["BAMLC0A0CM"], am.SERIEN[0]),
                              ("US BBB", bp["BAMLC0A4CBBB"], am.SERIEN[2]),
                              ("US High Yield", bp["BAMLH0A0HYM2"], am.SERIEN[1]),
                              ("Euro High Yield", bp["BAMLHE00EHYIOAS"], am.SERIEN[3])],
                             "Basispunkte", stellen=0, einheit="Bp")
    if fig is None:
        st.info("Credit Spreads: Daten gerade nicht verfügbar.")
    else:
        st.plotly_chart(fig, theme=None, config={"displayModeBar": False})
with c2:
    st.markdown("**Aufschlag nach Rating, heute und vor einem Jahr**")
    namen, heute_bp, vorjahr_bp = [], [], []
    for code, name in RATINGS:
        s = bp[code]
        if s.empty:
            continue
        namen.append(name)
        heute_bp.append(float(s.iloc[-1]))
        alt = am.zum_stichtag(s, s.index[-1] - pd.DateOffset(years=1))
        vorjahr_bp.append(alt if alt is not None else float("nan"))
    fig = zins_grafik.balken(namen, heute_bp, "Basispunkte", am.SERIEN[0], vergleich=vorjahr_bp,
                             vergleich_name="vor einem Jahr", name="heute", einheit="Bp")
    if fig is None:
        st.info("Aufschläge nach Rating: Daten gerade nicht verfügbar.")
    else:
        st.plotly_chart(fig, theme=None, config={"displayModeBar": False})

st.markdown("**Langer Vergleich: Moody's Baa-Unternehmensanleihen minus 10-jährige US-Staatsanleihe**")
fig = zins_grafik.linien([("Baa minus 10 J.", baa, am.SERIEN[0])], "Basispunkte", stellen=0, einheit="Bp",
                         rezessionen=kredit["USREC"], hoehe=300)
if fig is None:
    st.info("Moody's-Aufschlag: Daten gerade nicht verfügbar.")
else:
    if len(baa) > 20:
        fig.add_hline(y=float(baa.median()), line=dict(color=FARBEN["muted"], width=1, dash="dot"),
                      annotation_text=f"Median seit 1986: {zahl(baa.median(), 0)} Bp", annotation_position="top left",
                      annotation_font=dict(size=12, color=FARBEN["muted"]), annotation_bgcolor="rgba(255,255,255,.85)")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})
st.caption("Graue Flächen: US-Rezessionen laut NBER. Die ICE-BofA-Indizes stellt FRED seit April 2026 nur noch "
           "für die letzten drei Jahre bereit; für den langen Vergleich dient deshalb der Moody's-Aufschlag "
           "(Tageswerte seit 1986). Quellen: ICE Data Indices, LLC, und Moody's, über FRED (Federal Reserve Bank "
           "of St. Louis).")
