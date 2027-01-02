"""Seite Optionen: Black-Scholes-Rechner mit Greeks, Auszahlungsprofil, impliziter Volatilität und Optionskette."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import FARBEN, zahl
from terminal import daten, rechner, ui

st.markdown(ui.kopf_html("Optionen", "Fairer Preis europäischer Optionen nach Black-Scholes, Kennzahlen zum Risiko "
                                     "(Greeks) und das Gewinn- und Verlustprofil."), unsafe_allow_html=True)

rechner_tab, kette_tab = st.tabs(["Rechner", "Optionskette (US-Werte)"])

with rechner_tab:
    c = st.columns([2, 1], vertical_alignment="bottom")
    basis = c[0].text_input("Basiswert laden (optional)", placeholder="z. B. AAPL", key="tt_opt_basis",
                            help="Übernimmt den aktuellen Kurs und eine 1-Jahres-Volatilität aus den Kursen.")
    if c[1].button("Kurs übernehmen", key="tb_opt_laden") and basis.strip():
        reihe = daten.kurse([basis.strip().upper()], period="1y")
        if reihe.empty:
            st.warning("Für diesen Ticker gibt es gerade keine Kurse.")
        else:
            s = reihe.iloc[:, 0].dropna()
            st.session_state["tt_opt_S"] = round(float(s.iloc[-1]), 2)
            st.session_state["tt_opt_K"] = round(float(s.iloc[-1]), 0)
            st.session_state["tt_opt_vola"] = round(float(np.log(s).diff().std() * np.sqrt(252) * 100), 1)
            st.rerun()

    c = st.columns(4)
    S = c[0].number_input("Kurs des Basiswerts", 0.01, 1e7, 100.0, step=1.0, key="tt_opt_S")
    K = c[1].number_input("Basispreis (Strike)", 0.01, 1e7, 100.0, step=1.0, key="tt_opt_K")
    tage = c[2].number_input("Restlaufzeit (Tage)", 1, 3650, 90, step=1, key="tt_opt_tage")
    vola = c[3].number_input("Volatilität p. a. (%)", 0.1, 300.0, 25.0, step=0.5, key="tt_opt_vola")
    c = st.columns(4)
    r = c[0].number_input("Zins p. a. (%)", -2.0, 30.0, 2.5, step=0.25, key="tt_opt_r")
    q = c[1].number_input("Dividendenrendite (%)", 0.0, 30.0, 0.0, step=0.25, key="tt_opt_q")
    art = c[2].segmented_control("Art", ["Call", "Put"], default="Call", key="tt_opt_art") or "Call"
    richtung = c[3].segmented_control("Position", ["Kauf", "Verkauf"], default="Kauf", key="tt_opt_pos") or "Kauf"

    T, rr, qq, ss = tage / 365, r / 100, q / 100, vola / 100
    erg = rechner.black_scholes(S, K, T, rr, ss, qq, art)
    st.markdown(ui.kacheln_html([
        ("Fairer Preis", zahl(erg.preis, 2), f"innerer Wert {zahl(erg.innerer_wert, 2)}, Zeitwert {zahl(erg.zeitwert, 2)}"),
        ("Delta", zahl(erg.delta, 3), "Preisänderung je 1 Einheit Kurs"),
        ("Gamma", zahl(erg.gamma, 4), "Änderung des Deltas je 1 Einheit"),
        ("Vega", zahl(erg.vega, 3), "je 1 Prozentpunkt Volatilität"),
        ("Theta", zahl(erg.theta, 3), "Wertverlust je Kalendertag"),
        ("Rho", zahl(erg.rho, 3), "je 1 Prozentpunkt Zins"),
    ]), unsafe_allow_html=True)

    lang = richtung == "Kauf"
    xs = np.linspace(max(0.01, S * 0.5), S * 1.5, 161)
    heute = [rechner.black_scholes(x, K, T, rr, ss, qq, art).preis - erg.preis for x in xs]
    faellig = [rechner.auszahlung(x, K, erg.preis, art) for x in xs]
    if not lang:
        heute, faellig = [-v for v in heute], [-v for v in faellig]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=faellig, mode="lines", name="bei Fälligkeit",
                             line=dict(color=FARBEN["ink"], width=2.4),
                             hovertemplate="Kurs %{x:,.2f}<br>Ergebnis %{y:,.2f}<extra>bei Fälligkeit</extra>"))
    fig.add_trace(go.Scatter(x=xs, y=heute, mode="lines", name="heute", line=dict(color=FARBEN["brass"], width=2, dash="dash"),
                             hovertemplate="Kurs %{x:,.2f}<br>Ergebnis %{y:,.2f}<extra>heute</extra>"))
    fig.add_hline(y=0, line_color="#A3AEBD", line_width=1)
    fig.add_vline(x=S, line_color=FARBEN["methode"], line_width=1, line_dash="dot", annotation_text=f"Kurs {zahl(S)}",
                  annotation_position="top")
    d.stil(fig, 380, x_titel="Kurs des Basiswerts", y_titel="Gewinn oder Verlust je Option")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    st.markdown(f"**Gewinn- und Verlustprofil: {richtung} eines {art}s zum Preis von {zahl(erg.preis, 2)}**")
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})

    with st.expander("Implizite Volatilität aus einem Marktpreis"):
        markt = st.number_input("Beobachteter Optionspreis", 0.0, 1e6, round(erg.preis, 2), step=0.1, key="tt_opt_markt")
        iv = rechner.implizite_vola(markt, S, K, T, rr, qq, art)
        st.markdown(f"Implizite Volatilität: **{zahl(iv * 100, 2)} %**" if iv is not None else
                    "Für diesen Preis gibt es keine implizite Volatilität (Preis außerhalb der Arbitragegrenzen).")
    st.caption("Black-Scholes gilt für europäische Optionen. Amerikanische Optionen, die vorzeitig ausgeübt werden "
               "können, sind gleich viel oder etwas mehr wert, vor allem Puts und Calls vor einer Dividende.")

with kette_tab:
    c = st.columns([2, 2], vertical_alignment="bottom")
    tk = c[0].text_input("Ticker (US-Börsen)", value="AAPL", key="tt_kette_ticker").strip().upper()
    termine = daten.options_termine(tk) if tk else []
    if not termine:
        st.info("Für diesen Ticker liefert Yahoo gerade keine Optionskette. Optionsdaten gibt es dort fast nur für "
                "US-Werte. Fehlt sie auch bei großen US-Werten wie AAPL, lässt Yahoo die Abfrage von diesem Server aus "
                "gerade nicht zu; ein Neustart der App unter „Manage app“ → „Reboot app“ hilft oft.")
    else:
        termin = c[1].selectbox("Verfall", termine, key="tt_kette_termin")
        calls, puts = daten.optionskette(tk, termin)
        kurs = daten.kurse([tk], period="5d")
        spot = float(kurs.iloc[:, 0].dropna().iloc[-1]) if not kurs.empty else None
        if spot:
            st.markdown(f'<div class="ab tt-hinweis">Kurs {tk}: {zahl(spot)}. Kurse von Yahoo, verzögert.</div>',
                        unsafe_allow_html=True)

        def kette(df: pd.DataFrame) -> pd.DataFrame:
            if df.empty:
                return df
            out = pd.DataFrame({
                "Strike": df["strike"], "Letzter": df.get("lastPrice"), "Geld": df.get("bid"), "Brief": df.get("ask"),
                "Impl. Vola": pd.to_numeric(df.get("impliedVolatility"), errors="coerce") * 100,
                "Volumen": df.get("volume"), "Offene Kontrakte": df.get("openInterest"),
                "Im Geld": df.get("inTheMoney")})
            if spot:
                nah = (out["Strike"] - spot).abs().sort_values().index[:24]
                out = out.loc[sorted(nah)]
            return out

        cfg = {"Strike": st.column_config.NumberColumn(format="%.2f"),
               "Letzter": st.column_config.NumberColumn(format="%.2f"),
               "Geld": st.column_config.NumberColumn(format="%.2f"),
               "Brief": st.column_config.NumberColumn(format="%.2f"),
               "Impl. Vola": st.column_config.NumberColumn(format="%.1f %%")}
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.markdown("**Calls**")
            st.dataframe(kette(calls), hide_index=True, column_config=cfg)
        with c2:
            st.markdown("**Puts**")
            st.dataframe(kette(puts), hide_index=True, column_config=cfg)
        st.caption("Gezeigt werden die 24 Strikes, die dem aktuellen Kurs am nächsten liegen.")
