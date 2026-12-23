"""Seite Depot-Check: alle Positionen aus dem Backtesting auf einen Blick bewerten.

Einzelaktien bekommen eine verkürzte Bewertung ohne Peer-Vergleich (spart viele Abfragen bei Yahoo).
ETFs und Fonds lassen sich nicht per DCF bewerten; für sie zeigt die Seite Kosten, Kategorie und Volumen.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung.analyse import bewerte
from bewertung.auswahl import klassifiziere, standard_annahmen
from bewertung.design import FARBEN, pct, stil, zahl
from terminal import daten, depot, indexdaten, klumpen, ui, zustand

st.markdown(ui.kopf_html("Depot-Check", "Zeigt, wo dein Portfolio Klumpen hat, bewertet die Einzelaktien und fasst für "
                                        "ETFs und Fonds die wichtigsten Eckdaten zusammen."),
            unsafe_allow_html=True)

QUELLEN = ["Backtesting-Portfolio", "Mein Depot"]
mein_depot = depot.kaeufe_je_ticker(st.session_state.get("depot_kaeufe"))
if mein_depot:
    if st.session_state.get("tt_dc_quelle") not in QUELLEN:
        st.session_state["tt_dc_quelle"] = QUELLEN[0] if zustand.portfolio() else QUELLEN[1]
    quelle = st.segmented_control("Was prüfen?", QUELLEN, key="tt_dc_quelle") or QUELLEN[0]
else:
    quelle = QUELLEN[0]

if quelle == "Mein Depot":
    with st.spinner("Lade aktuelle Kurse …"):
        _kurse = daten.letzte_kurse_in_euro(list(mein_depot))
    _tab = depot.uebersicht(st.session_state.get("depot_kaeufe"), {t: v["kurs"] for t, v in _kurse.items()})
    positionen = [(t, g / 100, False) for t, g in zip(_tab["Ticker"], _tab["Gewicht"])]
    st.caption("Gewichte nach dem heutigen Wert deiner Positionen in Mein Depot.")
else:
    positionen = zustand.portfolio()
if not positionen:
    st.info("Dein Portfolio ist noch leer. Stell es im Backtesting zusammen oder trag dein Depot unter Mein Depot "
            "ein, dann kannst du es hier prüfen.")
    c = st.columns([1, 1, 4])
    with c[0]:
        st.page_link("seiten/backtesting.py", label="Zum Backtesting", icon=":material/timeline:")
    with c[1]:
        st.page_link("seiten/depot.py", label="Zu Mein Depot", icon=":material/account_balance_wallet:")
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
    st.caption(f"Die Gewichte ergeben zusammen {zahl(summe, 1)} %. Für die Auswertung zählt das "
               "Verhältnis der Gewichte zueinander.")

aktien = [t for t, _, csv in positionen if not csv and infos.get(t, {}).get("quoteType") == "EQUITY"]
fonds = [t for t, _, csv in positionen if not csv and infos.get(t, {}).get("quoteType") in ("ETF", "MUTUALFUND")]
gewicht = {t: g for t, g, _ in positionen}

# ----------------------------------------------------------------------------
# Klumpenrisiko: ETFs durchgeschaut
# ----------------------------------------------------------------------------
AUTO, OHNE = "Automatisch erkennen", "Nicht aufteilen"
UEBRIGE = {klumpen.NICHT, "Übrige", "Übrige Länder", "Übrige Währungen"}

st.subheader("Klumpenrisiko")
st.caption("Wie viel deines Portfolios am Ende in einem Land, einer Branche, einer Währung oder einer Firma steckt. "
           "ETFs werden dafür in ihre Bestandteile zerlegt.")
# ETFs und Fonds, dazu Positionen, deren Art Yahoo gerade nicht nennt – auch die kannst du einem Index zuordnen
fonds_alle = [t for t, _, csv in positionen
              if not csv and (infos.get(t, {}).get("quoteType") or "") in ("ETF", "MUTUALFUND", "")]
with st.spinner("Lade Fondsdaten …"):
    fonds_yahoo = daten.fonds_daten_alle(fonds_alle)
ergebnis_bereich = st.container()


def _name(t: str) -> str:
    i = infos.get(t, {})
    return i.get("longName") or i.get("shortName") or t


def zusammensetzung(t: str, csv: bool) -> klumpen.Zusammensetzung:
    if csv:
        return klumpen.sonstige()
    i = infos.get(t, {})
    art = i.get("quoteType") or ""
    if art == "EQUITY":
        return klumpen.aktie(i, t)
    if art not in ("ETF", "MUTUALFUND", ""):
        return klumpen.sonstige(art)
    wahl = st.session_state.get(f"tt_kr_{t}", AUTO)
    if wahl in indexdaten.INDIZES:
        return klumpen.aus_index(wahl)
    if wahl == OHNE:
        return klumpen.sonstige()
    if klumpen.ist_anleihenfonds(_name(t)):
        return klumpen.anleihen(_name(t))
    index = indexdaten.erkennen(t, _name(t))
    if index:
        return klumpen.aus_index(index)
    return klumpen.aus_yahoo_fonds(fonds_yahoo.get(t, {})) or klumpen.Zusammensetzung(
        {klumpen.NICHT: 100.0}, {klumpen.NICHT: 100.0}, {}, quelle="keine Daten gefunden")


if fonds_alle:
    with st.expander("Zusammensetzung der ETFs prüfen"):
        st.caption("Die meisten ETFs erkennt das Terminal am Namen und rechnet mit der hinterlegten Zusammensetzung "
                   f"ihres Index ({indexdaten.QUELLE}, Stand {indexdaten.STAND}). Passt die Zuordnung nicht, wähl den "
                   "Index, dem der ETF am ehesten folgt. Deine Auswahl wird in diesem Browser gespeichert.")
        for t in fonds_alle:
            c = st.columns([2.6, 2.2], vertical_alignment="center")
            erkannt = indexdaten.erkennen(t, _name(t))
            if klumpen.ist_anleihenfonds(_name(t)):
                auto_text = "Anleihenfonds"
            elif erkannt:
                auto_text = erkannt
            elif fonds_yahoo.get(t):
                auto_text = "Branchen und größte Positionen von Yahoo, Länder unbekannt"
            else:
                auto_text = "keine Daten – bitte Index wählen"
            c[0].markdown(f"**{t}** · {_name(t)}  \n<span style='color:#5D6878;font-size:.85rem'>Automatisch: "
                          f"{auto_text}</span>", unsafe_allow_html=True)
            optionen = [AUTO, *indexdaten.INDIZES, OHNE]
            if st.session_state.get(f"tt_kr_{t}") not in (None, *optionen):
                del st.session_state[f"tt_kr_{t}"]  # gespeicherte Auswahl gibt es nicht mehr
            c[1].selectbox(f"Zusammensetzung von {t}", optionen, key=f"tt_kr_{t}", label_visibility="collapsed")

teile = [(g, zusammensetzung(t, csv), infos.get(t, {}).get("quoteType") == "EQUITY" and not csv)
         for t, g, csv in positionen]
erg = klumpen.durchschauen(teile)


def balken(reihe: pd.Series, n: int = 10) -> None:
    r = klumpen.kurz(reihe[reihe > 0.005], n).iloc[::-1]
    if r.empty:
        st.caption("Keine Daten.")
        return
    farben = [FARBEN["rule"] if k in UEBRIGE else FARBEN["ink"] for k in r.index]
    fig = go.Figure(go.Bar(x=r.values, y=list(r.index), orientation="h", marker_color=farben,
                           text=[f"{zahl(v, 1)} %" for v in r.values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:.1f} %<extra></extra>"))
    stil(fig, 30 + 30 * len(r))
    fig.update_layout(margin=dict(l=8, r=56, t=6, b=6), bargap=0.32, xaxis=dict(visible=False))
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


def oben(reihe: pd.Series) -> tuple:
    r = reihe.drop(labels=list(UEBRIGE), errors="ignore")
    return (r.index[0], r.iloc[0]) if len(r) else ("–", 0.0)


with ergebnis_bereich:
    land, land_w = oben(erg.laender)
    branche, branche_w = oben(erg.branchen)
    wert = erg.einzelwerte.iloc[0] if len(erg.einzelwerte) else None
    fremd = erg.waehrungen.drop(labels=["Euro", klumpen.NICHT], errors="ignore").sum()
    st.markdown(ui.kacheln_html([
        ("Größtes Land", f"{zahl(land_w, 0)} %", land),
        ("Größte Branche", f"{zahl(branche_w, 0)} %", branche),
        ("Größter Einzelwert", f"{zahl(wert['Gesamt'], 1)} %" if wert is not None else "–",
         wert["Name"] if wert is not None else "keine Angaben"),
        ("Nicht in Euro", f"{zahl(fremd, 0)} %", "Währungsrisiko aus Sicht eines Euro-Anlegers"),
    ]), unsafe_allow_html=True)
    c = st.columns(2, gap="large")
    with c[0]:
        st.markdown('<div class="tt-feldtitel">Länder</div>', unsafe_allow_html=True)
        balken(erg.laender)
        st.markdown('<div class="tt-feldtitel">Währungen</div>', unsafe_allow_html=True)
        balken(erg.waehrungen, 8)
    with c[1]:
        st.markdown('<div class="tt-feldtitel">Branchen</div>', unsafe_allow_html=True)
        balken(erg.branchen, 12)
        st.markdown('<div class="tt-feldtitel">Größte Einzelwerte, direkt und über ETFs</div>', unsafe_allow_html=True)
        if erg.einzelwerte.empty:
            st.caption("Keine Angaben zu Einzelwerten.")
        else:
            top = erg.einzelwerte.head(12)
            st.dataframe(top, hide_index=True, column_config={
                "Gesamt": st.column_config.ProgressColumn("Gesamt", format="%.1f %%", min_value=0.0,
                                                          max_value=float(max(top["Gesamt"].max(), 1.0))),
                "Direkt": st.column_config.NumberColumn(format="%.1f %%"),
                "Über Fonds": st.column_config.NumberColumn(format="%.1f %%")})
            if erg.abdeckung_top < 99.5:
                st.caption(f"Einzelwerte sind für {zahl(erg.abdeckung_top, 0)} % des Portfolios bekannt.")
    hinweise = ["Bei ETFs zählen nur die zehn größten Positionen je Index, kleinere Firmen fehlen in der Liste der "
                "Einzelwerte.", "Land einer Aktie ist der Firmensitz laut Yahoo; die Währung folgt dem Land."]
    if any(z.geschaetzt for _, z, _ in teile):
        hinweise.append("Bei manchen Aktien fehlte das Land in den Stammdaten; es ist aus dem Börsenplatz geschätzt.")
    st.caption(" ".join(hinweise))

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
