"""Seite Depot-Check: alle Positionen aus dem Backtesting auf einen Blick bewerten.

Einzelaktien bekommen eine verkürzte Bewertung ohne Peer-Vergleich (spart viele Abfragen bei Yahoo).
ETFs und Fonds lassen sich nicht per DCF bewerten; für sie zeigt die Seite Kosten, Kategorie und Volumen.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from bewertung.analyse import bewerte
from bewertung.auswahl import klassifiziere, standard_annahmen
from bewertung.design import pct, zahl
from terminal import daten, ui, zustand

st.markdown(ui.kopf_html("Depot-Check", "Bewertet alle Einzelaktien aus deinem Backtesting-Portfolio und zeigt für "
                                        "ETFs und Fonds die wichtigsten Eckdaten."), unsafe_allow_html=True)

positionen = zustand.portfolio()
if not positionen:
    st.info("Dein Portfolio ist noch leer. Stell es im Backtesting zusammen, dann kannst du es hier prüfen.")
    st.page_link("seiten/backtesting.py", label="Zum Backtesting", icon=":material/timeline:")
    st.stop()

ARTEN = {"EQUITY": "Aktie", "ETF": "ETF", "MUTUALFUND": "Fonds", "CRYPTOCURRENCY": "Krypto", "INDEX": "Index",
         "FUTURE": "Future", "CURRENCY": "Währung"}

yahoo = [t for t, _, csv in positionen if not csv]
with st.spinner("Lade Stammdaten …"):
    infos = daten.infos(yahoo)

uebersicht = pd.DataFrame([{
    "Position": t, "Name": "CSV-Datei" if csv else (infos.get(t, {}).get("longName") or infos.get(t, {}).get("shortName") or t),
    "Art": "CSV" if csv else ARTEN.get(infos.get(t, {}).get("quoteType", ""), infos.get(t, {}).get("quoteType", "–")),
    "Gewicht": g * 100} for t, g, csv in positionen])
st.dataframe(uebersicht, hide_index=True, column_config={"Gewicht": st.column_config.NumberColumn(format="%.1f %%")})
summe = uebersicht["Gewicht"].sum()
if abs(summe - 100) > 0.5:
    st.caption(f"Die Gewichte im Backtesting ergeben zusammen {zahl(summe, 1)} %. Für die Auswertung zählt das "
               "Verhältnis der Gewichte zueinander.")

aktien = [t for t, _, csv in positionen if not csv and infos.get(t, {}).get("quoteType") == "EQUITY"]
fonds = [t for t, _, csv in positionen if not csv and infos.get(t, {}).get("quoteType") in ("ETF", "MUTUALFUND")]
gewicht = {t: g for t, g, _ in positionen}

# ----------------------------------------------------------------------------
# Einzelaktien
# ----------------------------------------------------------------------------
st.subheader(f"Einzelaktien ({len(aktien)})")
if not aktien:
    st.info("Im Portfolio sind keine Einzelaktien.")
else:
    st.caption("Verkürzte Bewertung mit den Standardannahmen und ohne Peer-Vergleich. Die vollständige Bewertung mit "
               "allen Einstellungen öffnest du über eine Zeile der Tabelle.")
    ergebnisse = st.session_state.setdefault("tt_check_ergebnisse", {})
    offen = [t for t in aktien if t not in ergebnisse]
    if offen and st.button(f"{len(offen)} Aktien bewerten", type="primary", icon=":material/play_arrow:",
                           key="tb_check_start"):
        balken = st.progress(0.0, text="Starte …")
        for i, t in enumerate(offen, 1):
            balken.progress((i - 1) / len(offen), text=f"Bewerte {t} ({i} von {len(offen)}) …")
            try:
                f = daten.firma_laden(t, True)
                typ = klassifiziere(f)
                ann, kk, _ = standard_annahmen(f, typ)
                e = bewerte(f, ann, kk, typ, None)
                ergebnisse[t] = {"Name": f.name, "Kurs": f.kurs, "Währung": f.waehrung, "Fairer Wert": e.fair_value,
                                 "Potenzial": None if e.upside is None else e.upside * 100,
                                 "Kaufgrenze": e.kaufgrenze, "Urteil": e.urteil.partition(" – ")[0],
                                 "Stufe": e.urteil_stufe, "Typ": e.typ_name}
            except Exception as fehler:
                ergebnisse[t] = {"Name": t, "Urteil": f"Fehler: {fehler}"[:80], "Stufe": None}
        balken.progress(1.0, text="Fertig.")
        st.rerun()
    if ergebnisse:
        zeilen = [{"Position": t, "Gewicht": gewicht.get(t, 0) * 100, **ergebnisse[t]} for t in aktien if t in ergebnisse]
        tab = pd.DataFrame(zeilen)
        bewertet = tab[tab["Stufe"].notna()] if "Stufe" in tab else tab.iloc[0:0]
        if len(bewertet):
            g = bewertet["Gewicht"].clip(lower=0)
            g = g / g.sum() if g.sum() > 0 else pd.Series(1 / len(bewertet), index=bewertet.index)
            unter = g[bewertet["Stufe"] >= 1].sum()
            ueber = g[bewertet["Stufe"] <= -1].sum()
            pot = (bewertet["Potenzial"].fillna(0) * g).sum()
            st.markdown(ui.kacheln_html([
                ("Gewichtetes Potenzial", f"{'+' if pot >= 0 else '−'}{zahl(abs(pot), 1)} %", "bis zum fairen Wert"),
                ("Unterbewertet", pct(unter, 0), "Anteil am Aktienteil, nach Gewicht"),
                ("Überbewertet", pct(ueber, 0), "Anteil am Aktienteil, nach Gewicht"),
                ("Bewertete Aktien", str(len(bewertet)), f"von {len(aktien)}"),
            ]), unsafe_allow_html=True)
        anzeige = tab.drop(columns=["Stufe"], errors="ignore")
        auswahl = st.dataframe(
            anzeige, hide_index=True, on_select="rerun", selection_mode="single-row", key="tx_check_tabelle",
            column_config={"Gewicht": st.column_config.NumberColumn(format="%.1f %%"),
                           "Kurs": st.column_config.NumberColumn(format="%.2f"),
                           "Fairer Wert": st.column_config.NumberColumn(format="%.2f"),
                           "Kaufgrenze": st.column_config.NumberColumn(format="%.2f"),
                           "Potenzial": st.column_config.NumberColumn(format="%+.1f %%")})
        c = st.columns([1.8, 1.6, 4])
        if auswahl.selection.rows:
            t = anzeige.iloc[auswahl.selection.rows[0]]["Position"]
            if c[0].button(f"{t} ausführlich bewerten", type="primary", icon=":material/query_stats:",
                           key="tb_check_bewerten"):
                zustand.zur_bewertung(t)
        if c[1].button("Neu bewerten", icon=":material/refresh:", key="tb_check_neu"):
            st.session_state["tt_check_ergebnisse"] = {}
            st.rerun()

# ----------------------------------------------------------------------------
# ETFs und Fonds
# ----------------------------------------------------------------------------
st.subheader(f"ETFs und Fonds ({len(fonds)})")
if not fonds:
    st.info("Im Portfolio sind keine ETFs oder Fonds von Yahoo. CSV-Positionen haben keine Stammdaten.")
else:
    def ter(i: dict):
        for k in ("netExpenseRatio", "annualReportExpenseRatio"):
            v = i.get(k)
            if isinstance(v, (int, float)):
                return v if k == "netExpenseRatio" else v * 100
        return None

    st.dataframe(pd.DataFrame([{
        "Position": t, "Name": infos[t].get("longName") or infos[t].get("shortName") or t,
        "Gewicht": gewicht.get(t, 0) * 100, "Kategorie": infos[t].get("category") or "–",
        "Kosten p. a. (TER)": ter(infos[t]),
        "Fondsvolumen (Mrd.)": (infos[t].get("totalAssets") or 0) / 1e9 or None,
        "Währung": infos[t].get("currency", ""),
    } for t in fonds]), hide_index=True, column_config={
        "Gewicht": st.column_config.NumberColumn(format="%.1f %%"),
        "Kosten p. a. (TER)": st.column_config.NumberColumn(format="%.2f %%"),
        "Fondsvolumen (Mrd.)": st.column_config.NumberColumn(format="%.1f")})
    st.caption("Kosten und Volumen laut Yahoo Finance; bei europäischen ETFs fehlen sie dort manchmal.")
