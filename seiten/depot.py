"""Seite Mein Depot: echte Positionen mit Kaufkursen, aktueller Wert und Gewinn; Übergabe an Backtesting,
Klumpenrisiko-Check und Steuerrechner mit einem Klick. Die Käufe werden im Browser gespeichert (terminal/speicher.py).
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import zahl
from terminal import daten, depot, speicher, ui, zustand


def eur(x, d: int = 0) -> str:
    return "–" if x is None or pd.isna(x) else f"{zahl(x, d)} €"


st.markdown(ui.kopf_html("Mein Depot", "Deine echten Positionen mit Kaufkursen. Von hier übernimmst du das Depot mit "
                                       "einem Klick ins Backtesting, in den Klumpenrisiko-Check oder in den "
                                       "Steuerrechner."), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Käufe erfassen
# ----------------------------------------------------------------------------
st.markdown('<div class="tt-abschnitt">Deine Käufe</div>', unsafe_allow_html=True)
st.caption("Eine Zeile je Kauf, Kurs in Euro je Stück. Mehrere Käufe derselben Aktie einfach untereinander, Sparpläne "
           "gern je Monat oder Jahr zusammengefasst. Nach einem Verkauf die verkauften Stücke hier abziehen; ganze "
           "Zeilen löschst du, indem du sie links markierst und Entf drückst. "
           "Ticker wie bei Yahoo, z. B. SAP.DE, EUNL.DE, NOVO-B.CO oder AAPL."
           + ("" if speicher.verfuegbar() else " Achtung: Dein Browser lässt das Speichern gerade nicht zu."))

if "te_depot" not in st.session_state or "te_depot_start" not in st.session_state:
    start = pd.DataFrame(st.session_state.get("depot_kaeufe") or [], columns=depot.SPALTEN)
    start["Ticker"] = start["Ticker"].astype("string")
    start["Kaufdatum"] = pd.to_datetime(start["Kaufdatum"], errors="coerce")
    for spalte in ("Stück", "Kaufkurs", "Kaufkosten"):
        start[spalte] = pd.to_numeric(start[spalte], errors="coerce").astype("float64")
    st.session_state["te_depot_start"] = start
tabelle = st.data_editor(
    st.session_state["te_depot_start"], key="te_depot", num_rows="dynamic", hide_index=True,
    column_config={
        "Ticker": st.column_config.TextColumn("Ticker", help="Kürzel wie bei Yahoo Finance", max_chars=20),
        "Kaufdatum": st.column_config.DateColumn("Kaufdatum", format="DD.MM.YYYY"),
        "Stück": st.column_config.NumberColumn("Stück", min_value=0.0),
        "Kaufkurs": st.column_config.NumberColumn("Kaufkurs (€ je Stück)", min_value=0.0, format="%.2f €"),
        "Kaufkosten": st.column_config.NumberColumn("Kaufkosten (€ gesamt)", min_value=0.0, format="%.2f €"),
    })
st.session_state["depot_kaeufe"] = tabelle.to_dict("records")
zeilen = st.session_state["depot_kaeufe"]
je_ticker = depot.kaeufe_je_ticker(zeilen)

if not je_ticker:
    st.info("Trag oben deine Käufe ein. Danach siehst du hier Wert, Gewinn und Gewichte deines Depots.")
    st.stop()

# ----------------------------------------------------------------------------
# Übersicht mit aktuellen Kursen
# ----------------------------------------------------------------------------
with st.spinner("Lade aktuelle Kurse …"):
    kurse = daten.letzte_kurse_in_euro(list(je_ticker))
    infos = daten.infos(list(je_ticker))
namen = {t: infos.get(t, {}).get("shortName") or infos.get(t, {}).get("longName") or t for t in je_ticker}
tab = depot.uebersicht(zeilen, {t: v["kurs"] for t, v in kurse.items()}, namen)

wert = tab["Wert"].sum(min_count=1)
einstand = tab["Einstand"].sum()
ohne_kurs = tab.loc[tab["Kurs"].isna(), "Ticker"].tolist()
einstand_mit_kurs = tab.loc[tab["Kurs"].notna(), "Einstand"].sum()
gewinn = (wert - einstand_mit_kurs) if pd.notna(wert) else None

st.markdown('<div class="tt-abschnitt">Übersicht</div>', unsafe_allow_html=True)
st.markdown(ui.kacheln_html([
    ("Depotwert", eur(wert), "zu aktuellen Kursen in Euro"),
    ("Eingesetzt", eur(einstand), "Kaufkurse plus Kaufkosten"),
    ("Gewinn oder Verlust", ("+" if (gewinn or 0) >= 0 else "−") + eur(abs(gewinn)) if gewinn is not None else "–",
     f"{'+' if gewinn >= 0 else '−'}{zahl(abs(gewinn) / einstand_mit_kurs * 100, 1)} %, vor Steuern"
     if gewinn is not None and einstand_mit_kurs > 0 else "vor Steuern"),
    ("Positionen", str(len(tab)), f"aus {sum(len(k) for k in je_ticker.values())} Käufen"),
]), unsafe_allow_html=True)

anzeige = tab.drop(columns=["Erster Kauf"])
st.dataframe(anzeige, hide_index=True, column_config={
    "Einstand": st.column_config.NumberColumn("Einstand (€)", format="%.2f"),
    "Kurs": st.column_config.NumberColumn("Kurs (€)", format="%.2f"),
    "Wert": st.column_config.NumberColumn("Wert (€)", format="%.2f"),
    "Gewinn": st.column_config.NumberColumn("Gewinn (€)", format="%+.2f"),
    "Gewinn %": st.column_config.NumberColumn(format="%+.1f %%"),
    "Gewicht": st.column_config.ProgressColumn("Gewicht", format="%.1f %%", min_value=0.0, max_value=100.0),
})
hinweise = []
if ohne_kurs:
    hinweise.append(f"Kein aktueller Kurs für {', '.join(ohne_kurs)} – Ticker prüfen. Gewichtet wird dort mit dem "
                    "Einstand.")
fremd = sorted({v["waehrung"] for v in kurse.values() if v["waehrung"] not in ("EUR", "unbekannt")})
if fremd:
    hinweise.append(f"Kurse in {', '.join(fremd)} sind zum aktuellen Devisenkurs in Euro umgerechnet.")
if hinweise:
    st.caption(" ".join(hinweise))

# ----------------------------------------------------------------------------
# Wertentwicklung seit der heutigen Zusammensetzung
# ----------------------------------------------------------------------------
seit, letzte_neue = depot.seit_zusammensetzung(zeilen)
st.markdown('<div class="tt-abschnitt">Wertentwicklung</div>', unsafe_allow_html=True)
if seit is None:
    st.info("Für den Chart fehlt bei deinen Käufen das Kaufdatum. Trag es oben ein, dann siehst du hier, wie sich "
            "dein Depot entwickelt hat.")
else:
    stueck = dict(zip(tab["Ticker"], tab["Stück"]))
    with st.spinner("Lade Kursverlauf …"):
        preise = daten.verlauf_in_euro(list(stueck), depot.zeitraum_fuer(seit))
    verlauf = depot.wertverlauf(preise, stueck, seit)
    kz = depot.verlauf_kennzahlen(verlauf)
    if not kz:
        st.info(f"Dein Depot besteht in dieser Form erst seit dem {seit:%d.%m.%Y}. Der Chart erscheint, sobald es "
                "mindestens zwei Handelstage mit Kursen gibt.")
    else:
        vz = "+" if kz["prozent"] >= 0 else "−"
        st.markdown(ui.kacheln_html([
            (f"Seit {kz['start']:%d.%m.%Y}", f"{vz}{zahl(abs(kz['prozent']), 1)} %",
             f"{vz}{eur(abs(kz['euro']))}, Stand {kz['ende']:%d.%m.%Y}"),
            ("Rendite pro Jahr", f"{'+' if kz['pro_jahr'] >= 0 else '−'}{zahl(abs(kz['pro_jahr']), 1)} %"
             if kz["pro_jahr"] is not None else "–",
             "durchschnittlich" if kz["pro_jahr"] is not None else "erst ab einem Jahr Dauer"),
            ("Größter Rückgang", f"−{zahl(abs(kz['rueckgang']), 1)} %" if kz["rueckgang"] < 0 else "0 %",
             "vom bisherigen Höchststand"),
            ("Höchster Wert", eur(kz["hoch"]), f"am {kz['hoch_am']:%d.%m.%Y}"),
        ]), unsafe_allow_html=True)

        start_wert = float(verlauf.iloc[0])
        fig = go.Figure()
        fig.add_hline(y=start_wert, line=dict(color="#A3AEBD", width=1, dash="dot"),
                      annotation_text=f"Startwert {eur(start_wert)}", annotation_position="bottom left",
                      annotation_font=dict(size=12, color=d.FARBEN["muted"]))
        fig.add_trace(go.Scatter(
            x=verlauf.index, y=verlauf.values, mode="lines", name="Depotwert",
            line=dict(color="#2F62B5", width=2),
            customdata=(verlauf / start_wert - 1) * 100,
            hovertemplate="%{x|%d.%m.%Y}<br>%{y:,.0f} €<br>%{customdata:+.1f} % seit Start<extra></extra>"))
        fig.add_annotation(x=verlauf.index[-1], y=float(verlauf.iloc[-1]), text=f"{vz}{zahl(abs(kz['prozent']), 1)} %",
                           showarrow=False, xanchor="left", xshift=6, font=dict(size=12, color=d.FARBEN["text"]))
        d.stil(fig, 340, y_titel="Euro")
        fig.update_layout(margin=dict(l=8, r=64, t=16, b=36), hovermode="x",
                          yaxis=dict(tickformat=",.0f"))
        st.plotly_chart(fig, theme=None, config={"displayModeBar": False})

        ohne_verlauf = [t for t in stueck if t not in preise.columns]
        ohne_datum = [t for t, ks in je_ticker.items() if not any(k.datum for k in ks)]
        text = (f"Seit dem {seit:%d.%m.%Y} sind alle heutigen Positionen im Depot (zuletzt kam {letzte_neue} dazu). "
                "Gezeigt wird der Wert deiner heutigen Stückzahlen in Euro, mit wieder angelegten Ausschüttungen. "
                "Spätere Nachkäufe zählen dadurch von Anfang an mit, Einzahlungen verzerren den Verlauf also nicht.")
        if ohne_verlauf:
            text += f" Ohne Kursverlauf und deshalb nicht enthalten: {', '.join(ohne_verlauf)}."
        if ohne_datum:
            text += f" Ohne Kaufdatum (zählt nicht für den Startpunkt): {', '.join(ohne_datum)}."
        st.caption(text)

# ----------------------------------------------------------------------------
# Weiter mit dem Depot
# ----------------------------------------------------------------------------
st.markdown('<div class="tt-abschnitt">Mit deinem Depot weiterarbeiten</div>', unsafe_allow_html=True)
gewichte = depot.gewichte_runden(dict(zip(tab["Ticker"], tab["Gewicht"])))
waehrungen = {t: depot.handelswaehrung(infos.get(t, {}), t)[0] for t in je_ticker}


def _ter(i: dict):
    v = i.get("netExpenseRatio")
    if isinstance(v, (int, float)):
        return float(v)
    v = i.get("annualReportExpenseRatio")
    return float(v) * 100 if isinstance(v, (int, float)) else None


ter = {t: _ter(infos.get(t, {})) for t in je_ticker if infos.get(t, {}).get("quoteType") in ("ETF", "MUTUALFUND")}

c = st.columns(3, gap="medium")
with c[0].container(border=True):
    st.markdown('<div class="tt-feldtitel">Backtesting</div>', unsafe_allow_html=True)
    st.caption("Übernimmt alle Positionen mit ihrem heutigen Gewicht. Was gerade im Backtesting steht, wird ersetzt.")
    if st.button("Ins Backtesting übernehmen", type="primary", icon=":material/timeline:", key="tb_depot_bt"):
        zustand.portfolio_setzen(gewichte, waehrungen, ter)
        st.switch_page("seiten/backtesting.py")
with c[1].container(border=True):
    st.markdown('<div class="tt-feldtitel">Klumpenrisiko</div>', unsafe_allow_html=True)
    st.caption("Zeigt, wie viel deines Depots in Ländern, Branchen, Währungen und Einzelwerten steckt.")
    if st.button("Klumpenrisiko prüfen", icon=":material/fact_check:", key="tb_depot_kr"):
        st.session_state["tt_dc_quelle"] = "Mein Depot"
        st.switch_page("seiten/depot_check.py")
with c[2].container(border=True):
    st.markdown('<div class="tt-feldtitel">Steuern</div>', unsafe_allow_html=True)
    if st.session_state.get("tt_depot_steuer") not in (None, *je_ticker):
        del st.session_state["tt_depot_steuer"]
    position = st.selectbox("Position", list(je_ticker), key="tt_depot_steuer",
                            format_func=lambda t: f"{t} · {namen.get(t, t)}", label_visibility="collapsed")
    if st.button("Im Steuerrechner öffnen", icon=":material/receipt_long:", key="tb_depot_st"):
        zustand.in_steuerrechner(position, depot.zeilen_fuer(zeilen, position),
                                 depot.steuer_art(infos.get(position, {}), namen.get(position, "")),
                                 kurse.get(position, {}).get("kurs"))
        st.switch_page("seiten/steuern.py")
