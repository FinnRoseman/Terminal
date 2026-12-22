"""Seite Watchlist: beobachtete Aktien mit Kursentwicklung und Kennzahlen, Sprung in die Bewertung."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from terminal import daten, markt, speicher, ui, zustand

st.markdown(ui.kopf_html("Watchlist", "Werte, die du im Blick behalten willst. Wähle eine Zeile aus, um sie zu "
                                      "bewerten, ins Portfolio zu übernehmen oder zu entfernen."),
            unsafe_allow_html=True)

wl = zustand.watchlist()

with st.form("tf_watchlist", border=False):
    c = st.columns([3, 1.2], vertical_alignment="bottom")
    neu = c[0].text_input("Ticker hinzufügen (mehrere mit Komma)", placeholder="z. B. MSFT, SAP.DE, ASML.AS",
                          key="tt_wl_eingabe")
    if c[1].form_submit_button("Hinzufügen", type="primary") and neu.strip():
        for t in neu.split(","):
            zustand.auf_watchlist(t)
c = st.columns([1.6, 1.6, 4])
if c[0].button("Portfolio übernehmen", icon=":material/move_down:", help="Alle Aktien und ETFs aus dem Backtesting"):
    for t, _, csv in zustand.portfolio():
        if not csv:
            zustand.auf_watchlist(t)
if wl:
    c[1].download_button("Als CSV speichern", pd.Series(wl, name="Ticker").to_csv(index=False).encode("utf-8"),
                         file_name="watchlist.csv", mime="text/csv", icon=":material/download:")
with st.expander("Watchlist aus CSV laden"):
    datei = st.file_uploader("CSV mit einer Spalte „Ticker“", type=["csv"], key="tu_wl_csv")
    if datei is not None and st.button("Laden", key="tb_wl_laden"):
        df = pd.read_csv(datei)
        spalte = "Ticker" if "Ticker" in df.columns else df.columns[0]
        for t in df[spalte].dropna().astype(str):
            zustand.auf_watchlist(t)
        st.rerun()

st.caption("Die Watchlist wird in diesem Browser gespeichert und ist nach dem Neuladen wieder da. Über die CSV-Datei "
           "kannst du sie zusätzlich sichern oder auf ein anderes Gerät mitnehmen."
           if speicher.verfuegbar() else
           "Dein Browser lässt das Speichern gerade nicht zu. Sichere die Watchlist bei Bedarf als CSV-Datei.")

if not wl:
    st.info("Die Watchlist ist leer. Füge oben Ticker hinzu, zum Beispiel aus dem Screener.")
    st.stop()

with st.spinner("Lade Kurse und Kennzahlen …"):
    kurse = daten.kurse(wl, period="1y")
    infos = daten.infos(wl)

zeilen = []
for t in wl:
    i = infos.get(t, {})
    z = markt.kennzahlen(kurse[t] if t in kurse else pd.Series(dtype=float), t, i.get("shortName") or t)
    reihe = kurse[t].dropna() if t in kurse else pd.Series(dtype=float)
    hoch = i.get("fiftyTwoWeekHigh") or (float(reihe[reihe.index >= reihe.index[-1] - pd.Timedelta(days=365)].max())
                                         if len(reihe) else None)
    div = i.get("trailingAnnualDividendYield")
    zeilen.append({
        "Name": i.get("longName") or i.get("shortName") or t, "Ticker": t, "Kurs": z.kurs,
        "Währung": i.get("currency", ""),
        "Heute": None if z.tag is None else z.tag * 100, "1 Monat": None if z.monat is None else z.monat * 100,
        "YTD": None if z.ytd is None else z.ytd * 100, "1 Jahr": None if z.jahr is None else z.jahr * 100,
        "Abstand 52-W-Hoch": (z.kurs / hoch - 1) * 100 if z.kurs and hoch else None,
        "KGV": i.get("trailingPE"), "KGV erw.": i.get("forwardPE"),
        "Div.-Rendite": div * 100 if isinstance(div, (int, float)) else None,
        "Börsenwert (Mrd.)": i.get("marketCap", 0) / 1e9 if i.get("marketCap") else None,
        "3 Monate": z.verlauf,
    })
tab = pd.DataFrame(zeilen)
for spalte in ["Kurs", "Heute", "1 Monat", "YTD", "1 Jahr", "Abstand 52-W-Hoch", "KGV", "KGV erw.",
               "Div.-Rendite", "Börsenwert (Mrd.)"]:
    tab[spalte] = pd.to_numeric(tab[spalte], errors="coerce")
prozent = {s: st.column_config.NumberColumn(s, format="%+.1f %%") for s in
           ["Heute", "1 Monat", "YTD", "1 Jahr", "Abstand 52-W-Hoch"]}
auswahl = st.dataframe(
    tab, hide_index=True, on_select="rerun", selection_mode="single-row", key="tx_wl_tabelle",
    column_config={**prozent,
                   "Kurs": st.column_config.NumberColumn(format="%.2f"),
                   "KGV": st.column_config.NumberColumn(format="%.1f"),
                   "KGV erw.": st.column_config.NumberColumn(format="%.1f"),
                   "Div.-Rendite": st.column_config.NumberColumn(format="%.2f %%"),
                   "Börsenwert (Mrd.)": st.column_config.NumberColumn(format="%.1f"),
                   "3 Monate": st.column_config.LineChartColumn("3 Monate", width="small")})

zeile = auswahl.selection.rows[0] if auswahl.selection.rows else None
if zeile is None:
    st.caption("Klicke links in eine Zeile, um eine Aktie auszuwählen.")
else:
    t = tab.iloc[zeile]["Ticker"]
    st.markdown(f"**{tab.iloc[zeile]['Name']}** ({t})")
    c = st.columns([1.3, 1.6, 1.3, 3])
    if c[0].button("Bewerten", type="primary", icon=":material/query_stats:", key="tb_wl_bewerten"):
        zustand.zur_bewertung(t)
    if c[1].button("Ins Portfolio", icon=":material/add_chart:", key="tb_wl_portfolio"):
        st.toast(f"{t} steht jetzt im Backtesting." if zustand.ins_portfolio(t) else f"{t} ist schon im Portfolio.")
    if c[2].button("Entfernen", icon=":material/delete:", key="tb_wl_entfernen"):
        zustand.von_watchlist(t)
        st.rerun()
