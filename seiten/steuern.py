"""Seite Steuern: Abgeltungsteuer beim Verkauf, Freibetrag noch im laufenden Jahr nutzen, Vorabpauschale.

Die Rechenregeln stehen in terminal/steuern.py. Eingaben mit dem Präfix tt_st_ und die Käufe werden im Browser
gespeichert (terminal/speicher.py).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from bewertung.design import liste_html, zahl
from terminal import daten, depot, speicher, steuern, ui, zustand

HEUTE = date.today()


def eur(x, d: int = 2) -> str:
    return f"{zahl(x, d)} €"


def minus_eur(x) -> str:
    return f"−{zahl(abs(x), 2)} €" if x else eur(0)


st.markdown(ui.kopf_html("Steuern", "Rechnet Abgeltungsteuer, Freibetrag und Vorabpauschale für Privatanleger in "
                                    "Deutschland durch (Rechtsstand 2026). Ersetzt keine Steuerberatung."),
            unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Ausgangslage im laufenden Jahr
# ----------------------------------------------------------------------------
VERANLAGUNG = ["Einzeln (1.000 € Freibetrag)", "Zusammen veranlagt (2.000 € Freibetrag)"]
KIST = ["Keine Kirchensteuer", "8 % (Bayern, Baden-Württemberg)", "9 % (übrige Bundesländer)"]

jahr_gespeichert = st.session_state.get("tt_st_jahr")
if isinstance(jahr_gespeichert, (int, float)) and int(jahr_gespeichert) < HEUTE.year:
    st.session_state["tt_st_genutzt"] = 0.0
    st.info(f"Deine Angaben stammen aus {int(jahr_gespeichert)}. Der Freibetrag gilt je Kalenderjahr, deshalb steht "
            "der genutzte Freibetrag wieder auf 0 €. Die Verlusttöpfe bitte mit deinem Broker abgleichen.",
            icon=":material/event_repeat:")
st.session_state["tt_st_jahr"] = HEUTE.year

with st.container(border=True, key="st_lage"):
    st.markdown(f'<div class="tt-abschnitt">Deine Lage im Jahr {HEUTE.year}</div>', unsafe_allow_html=True)
    c = st.columns([1.4, 1.4, 1, 1, 1])
    veranlagung = c[0].selectbox("Veranlagung", VERANLAGUNG, key="tt_st_veranlagung")
    kist_text = c[1].selectbox("Kirchensteuer", KIST, index=0, key="tt_st_kist")
    pausch = steuern.PAUSCHBETRAG["zusammen" if veranlagung.startswith("Zusammen") else "einzeln"]
    if float(st.session_state.get("tt_st_genutzt") or 0) > pausch:
        st.session_state["tt_st_genutzt"] = pausch
    genutzt = c[2].number_input("Freibetrag genutzt (€)", min_value=0.0, max_value=pausch, step=50.0,
                                value=0.0, key="tt_st_genutzt",
                                help="Steht bei deinem Broker meist unter Steuern oder Freistellungsauftrag.")
    topf_aktien = c[3].number_input("Aktienverlusttopf (€)", min_value=0.0, step=100.0, value=0.0,
                                    key="tt_st_topf_aktien",
                                    help="Verluste aus Aktienverkäufen. Sie mindern nur Gewinne aus Aktien.")
    topf_allg = c[4].number_input("Verlusttopf Sonstige (€)", min_value=0.0, step=100.0, value=0.0,
                                  key="tt_st_topf_allg",
                                  help="Allgemeiner Verlusttopf: übrige Verluste, z. B. aus ETFs oder Anleihen. "
                                       "Sie mindern alle Kapitalerträge.")
    kist = steuern.kirchensteuersatz(kist_text)
    lage = steuern.Lage(rest_freibetrag=max(0.0, pausch - genutzt), topf_aktien=topf_aktien,
                        topf_allgemein=topf_allg, kist=kist)
    satz = steuern.satz(kist)["gesamt"]
    st.markdown(ui.kacheln_html([
        ("Freibetrag übrig", eur(lage.rest_freibetrag, 0), f"von {eur(pausch, 0)} im Jahr {HEUTE.year}"),
        ("Steuersatz auf Gewinne", f"{zahl(satz * 100, 2)} %", "Abgeltungsteuer, Soli" + (" und Kirchensteuer" if kist else "")),
        ("Verluste verrechenbar", eur(topf_aktien + topf_allg, 0), "Aktientopf und Topf Sonstige"),
    ]), unsafe_allow_html=True)
    st.caption("Wird nur in diesem Browser gespeichert." if speicher.verfuegbar() else
               "Dein Browser lässt das Speichern gerade nicht zu, die Angaben gelten nur bis zum Neuladen.")

reiter = st.tabs(["Verkauf und Freibetrag", "Vorabpauschale"])

# ----------------------------------------------------------------------------
# Verkauf und Freibetrag
# ----------------------------------------------------------------------------
with reiter[0]:
    st.markdown('<div class="tt-abschnitt">Position</div>', unsafe_allow_html=True)
    mein_depot = depot.kaeufe_je_ticker(st.session_state.get("depot_kaeufe"))
    if mein_depot:
        c = st.columns([2.2, 1.2, 2.6], vertical_alignment="bottom")
        if st.session_state.get("tt_st_aus_depot") not in (None, *mein_depot):
            del st.session_state["tt_st_aus_depot"]
        wahl = c[0].selectbox("Position aus Mein Depot", list(mein_depot), key="tt_st_aus_depot")
        if c[1].button("Übernehmen", icon=":material/move_down:", key="tb_st_depot",
                       help="Ticker, Art und alle Käufe dieser Position aus Mein Depot übernehmen."):
            zustand.in_steuerrechner(wahl, depot.zeilen_fuer(st.session_state.get("depot_kaeufe"), wahl),
                                     depot.steuer_art(daten.info(wahl)),
                                     daten.letzte_kurse_in_euro([wahl]).get(wahl, {}).get("kurs"))
            st.rerun()
    c = st.columns([1.2, 1, 2.2], vertical_alignment="bottom")
    ticker = c[0].text_input("Ticker (optional, für den aktuellen Kurs)", key="tt_st_ticker",
                             placeholder="z. B. EUNL.DE, NOVO-B.CO")
    if c[1].button("Kurs laden", icon=":material/download:", key="tb_st_kurs", disabled=not ticker.strip()):
        with st.spinner("Lade Kurs …"):
            reihe, waehrung = daten.in_euro(ticker, period="5d")
            i = daten.info(ticker.strip().upper())
        if reihe is None or reihe.empty:
            st.warning(f"Für „{ticker}“ kam kein Kurs in Euro zustande. Trag den Verkaufskurs bitte selbst ein.")
        else:
            st.session_state["tt_st_kurs"] = round(float(reihe.iloc[-1]), 4)
            st.session_state["tt_st_kurs_info"] = (f"Letzter Kurs von {ticker.strip().upper()}"
                                                  + (f", umgerechnet aus {waehrung}" if waehrung not in ("EUR", "EUR?") else "")
                                                  + f" ({reihe.index[-1]:%d.%m.%Y})")
            art_jetzt = st.session_state.get("tt_st_art", "Aktie")
            if i.get("quoteType") == "EQUITY":
                st.session_state["tt_st_art"] = "Aktie"
            elif i.get("quoteType") in ("ETF", "MUTUALFUND") and art_jetzt == "Aktie":
                st.session_state["tt_st_art"] = "Aktien-ETF oder Aktienfonds"
    arten = list(steuern.ARTEN)
    art = c[2].selectbox("Art der Anlage", arten, key="tt_st_art",
                         help="Bestimmt Teilfreistellung und Verlusttopf. Aktien-ETFs sind zu 30 % steuerfrei.")
    tf, ist_aktie, ist_fonds = steuern.ARTEN[art]

    st.markdown('<div class="tt-feldtitel">Deine Käufe dieser Position</div>', unsafe_allow_html=True)
    st.caption("Jeden Kauf einzeln, Kurs in Euro je Stück. Verkauft wird nach FIFO: zuerst die ältesten Stücke. "
               "Sparplan-Käufe kannst du zur Vereinfachung je Monat oder Jahr zusammenfassen.")
    if "te_kaeufe" not in st.session_state or "te_kaeufe_start" not in st.session_state:
        start = pd.DataFrame(st.session_state.get("steuer_kaeufe") or [],
                             columns=["Kaufdatum", "Stück", "Kaufkurs", "Kaufkosten"])
        start["Kaufdatum"] = pd.to_datetime(start["Kaufdatum"], errors="coerce")
        for spalte in ("Stück", "Kaufkurs", "Kaufkosten"):
            start[spalte] = pd.to_numeric(start[spalte], errors="coerce").astype("float64")
        st.session_state["te_kaeufe_start"] = start
    tabelle = st.data_editor(
        st.session_state["te_kaeufe_start"], key="te_kaeufe", num_rows="dynamic", hide_index=True,
        column_config={
            "Kaufdatum": st.column_config.DateColumn("Kaufdatum", format="DD.MM.YYYY"),
            "Stück": st.column_config.NumberColumn("Stück", min_value=0.0),
            "Kaufkurs": st.column_config.NumberColumn("Kaufkurs (€ je Stück)", min_value=0.0, format="%.2f €"),
            "Kaufkosten": st.column_config.NumberColumn("Kaufkosten (€ gesamt)", min_value=0.0, format="%.2f €"),
        })
    st.session_state["steuer_kaeufe"] = tabelle.to_dict("records")
    kaeufe = steuern.kaeufe_aus_tabelle(st.session_state["steuer_kaeufe"])
    bestand = sum(k.stueck for k in kaeufe)
    einstand = sum(k.stueck * k.einstand_je_stueck for k in kaeufe)
    if kaeufe:
        st.markdown(f'<div class="tt-hinweis">Bestand {zahl(bestand, 4 if bestand % 1 else 0)} Stück, Einstand '
                    f'{eur(einstand)} (im Schnitt {eur(einstand / bestand)} je Stück inklusive Kaufkosten).</div>',
                    unsafe_allow_html=True)

    links, rechts = st.columns(2, gap="large")
    with links:
        st.markdown('<div class="tt-abschnitt">Was bleibt beim Verkauf?</div>', unsafe_allow_html=True)
        c = st.columns(2)
        if bestand > 0 and not st.session_state.get("tt_st_vk_stueck"):
            st.session_state["tt_st_vk_stueck"] = float(bestand)  # Vorschlag: alles verkaufen
        stueck = c[0].number_input("Stück verkaufen", min_value=0.0, step=1.0, value=float(bestand or 0.0),
                                   key="tt_st_vk_stueck", format="%.4f")
        kurs = c[1].number_input("Verkaufskurs (€ je Stück)", min_value=0.0, step=1.0, value=0.0, key="tt_st_kurs",
                                 format="%.4f")
        if st.session_state.get("tt_st_kurs_info"):
            st.caption(st.session_state["tt_st_kurs_info"])
        c = st.columns(2)
        kosten_vk = c[0].number_input("Ordergebühr Verkauf (€)", min_value=0.0, step=1.0, value=1.0,
                                      key="tt_st_vk_kosten")
        vorab = c[1].number_input("Schon versteuerte Vorabpauschalen (€)", min_value=0.0, step=10.0, value=0.0,
                                  key="tt_st_vorab", disabled=not ist_fonds,
                                  help="Nur bei Fonds und ETFs: Summe der Vorabpauschalen für die verkauften Anteile. "
                                       "Sie mindern den Gewinn, damit nichts doppelt besteuert wird.")
        if not kaeufe:
            st.info("Trag oben deine Käufe ein, dann rechnet die Seite den Verkauf durch.")
        elif stueck <= 0 or kurs <= 0:
            st.info("Gib Stückzahl und Verkaufskurs an.")
        else:
            v = steuern.verkauf(art, kaeufe, stueck, kurs, kosten_vk, lage, vorab)
            if v.fehlende_stueck > 1e-9:
                st.warning(f"Du verkaufst {zahl(v.fehlende_stueck, 4)} Stück mehr, als Käufe eingetragen sind. "
                           "Für diese Stücke fehlt der Einstand; gerechnet wird, als wären sie geschenkt.")
            zeilen = [("Verkaufserlös", eur(v.erloes)), ("Ordergebühr", minus_eur(v.kosten)),
                      ("Einstand nach FIFO", minus_eur(v.einstand))]
            if v.vorabpauschalen:
                zeilen.append(("Schon versteuerte Vorabpauschalen", minus_eur(v.vorabpauschalen)))
            zeilen.append(("Gewinn" if v.gewinn >= 0 else "Verlust", eur(v.gewinn)))
            if v.steuerfrei_altbestand:
                zeilen.append(("davon steuerfrei (Kauf vor 2009)", minus_eur(v.steuerfrei_altbestand)))
            if tf:
                zeilen.append((f"Teilfreistellung {zahl(tf * 100, 0)} %",
                               minus_eur((v.gewinn - v.steuerfrei_altbestand) * tf)))
            zeilen.append(("Steuerpflichtig", eur(v.steuerpflichtig)))
            if v.aus_topf_aktien:
                zeilen.append(("Verrechnet mit Aktienverlusttopf", minus_eur(v.aus_topf_aktien)))
            if v.aus_topf_allgemein:
                zeilen.append(("Verrechnet mit allgemeinem Verlusttopf", minus_eur(v.aus_topf_allgemein)))
            if v.freibetrag:
                zeilen.append(("Durch Freibetrag gedeckt", minus_eur(v.freibetrag)))
            zeilen.append(("Zu versteuern", eur(v.bemessung)))
            zeilen += [("Abgeltungsteuer", eur(v.steuer["kapest"])), ("Solidaritätszuschlag", eur(v.steuer["soli"]))]
            if kist:
                zeilen.append(("Kirchensteuer", eur(v.steuer["kist"])))
            st.dataframe(pd.DataFrame(zeilen, columns=["Schritt", "Betrag"]), hide_index=True,
                         height=min(38 + 35 * len(zeilen), 640))
            st.markdown(ui.kacheln_html([
                ("Steuer", eur(v.steuer["gesamt"]), f"{zahl(v.steuer['gesamt'] / v.gewinn * 100, 1)} % des Gewinns"
                 if v.gewinn > 0 else "kein Gewinn"),
                ("Auf dem Konto", eur(v.netto), "Erlös nach Gebühr und Steuern"),
            ]), unsafe_allow_html=True)
            nl = v.neue_lage
            st.caption(f"Danach: Freibetrag übrig {eur(nl.rest_freibetrag, 0)}, Aktienverlusttopf "
                       f"{eur(nl.topf_aktien, 0)}, allgemeiner Verlusttopf {eur(nl.topf_allgemein, 0)}."
                       + (" Ein Verlust aus Aktien landet im Aktienverlusttopf und mindert nur spätere Aktiengewinne."
                          if v.gewinn < 0 and ist_aktie else ""))

    with rechts:
        st.markdown(f'<div class="tt-abschnitt">Freibetrag {HEUTE.year} noch nutzen</div>', unsafe_allow_html=True)
        st.caption("Idee: so viele Stück verkaufen und sofort zurückkaufen, dass der Gewinn gerade steuerfrei bleibt. "
                   "Der Einstand steigt, spätere Gewinne fallen kleiner aus. Ungenutzter Freibetrag verfällt am "
                   "Jahresende.")
        kosten_rk = st.number_input("Ordergebühr Rückkauf (€)", min_value=0.0, step=1.0, value=1.0,
                                    key="tt_st_rk_kosten")
        if not kaeufe or kurs <= 0:
            st.info("Dafür braucht die Seite deine Käufe und den aktuellen Kurs (links).")
        elif lage.rest_freibetrag <= 0:
            st.info(f"Dein Freibetrag für {HEUTE.year} ist schon aufgebraucht.")
        else:
            p = steuern.freibetrag_nutzen(art, kaeufe, kurs, kosten_vk, kosten_rk, lage)
            if p.stueck_ganz <= 0:
                if p.stueck > 0:
                    st.info(f"Schon ein ganzes Stück bringt mehr Gewinn, als steuerfrei möglich ist. Rechnerisch "
                            f"passen {zahl(p.stueck, 4)} Stück – das geht nur, wenn dein Broker Bruchstücke "
                            "verkauft.")
                else:
                    st.info("Die Position liegt nicht im Gewinn, mit ihr lässt sich kein Freibetrag nutzen.")
            else:
                st.markdown(ui.kacheln_html([
                    ("Verkaufen und zurückkaufen", f"{p.stueck_ganz} Stück",
                     f"rund {eur(p.erloes, 0)}" + (f"; rechnerisch {zahl(p.stueck, 4)} Stück"
                                                  if p.stueck - p.stueck_ganz > 0.001 else "")),
                    ("Steuerfreier Gewinn", eur(p.gewinn_steuerpflichtig), f"davon Freibetrag {eur(p.genutzter_freibetrag)}"),
                    ("Spätere Steuer gespart", eur(p.ersparnis_spaeter), f"bei Gebühren von {eur(p.kosten)}"),
                ]), unsafe_allow_html=True)
                hinweise = []
                if p.davon_toepfe:
                    hinweise.append(f"Zuerst verrechnet die Bank {eur(p.davon_toepfe)} aus deinen Verlusttöpfen, erst "
                                    "danach greift der Freibetrag. Das ist eingerechnet.")
                if p.ganze_position_reicht_nicht:
                    hinweise.append("Selbst die ganze Position bringt nicht genug Gewinn, um den Freibetrag "
                                    "auszuschöpfen. Den Rest kannst du mit einer anderen Position nutzen.")
                if p.ersparnis_spaeter < p.kosten:
                    hinweise.append("Die Gebühren sind höher als die gesparte Steuer – lohnt sich so nicht.")
                if tf:
                    hinweise.append(f"Der Kursgewinn dieser {p.stueck_ganz} Stück beträgt nach Gebühr "
                                    f"{eur(p.gewinn_steuerpflichtig / (1 - tf))}; wegen der Teilfreistellung sind "
                                    f"davon nur {zahl((1 - tf) * 100, 0)} % steuerpflichtig.")
                hinweise.append("Gezählt wird das Handelsdatum im Kalenderjahr. Den letzten Handelstag des Jahres "
                                "nennt dein Broker" + (" (2026: Mittwoch, 30. Dezember, auf Xetra bis 14 Uhr)."
                                                       if HEUTE.year == 2026 else "."))
                st.markdown(liste_html(hinweise), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Vorabpauschale
# ----------------------------------------------------------------------------
with reiter[1]:
    st.caption("Für thesaurierende und gering ausschüttende Fonds und ETFs. Die Vorabpauschale eines Jahres zieht der "
               "Broker Anfang des Folgejahres ein. Sie zählt zum Freibetrag des Folgejahres und mindert später den "
               "steuerpflichtigen Verkaufsgewinn.")
    jahre = sorted(steuern.BASISZINS, reverse=True)
    c = st.columns([1, 1.2, 2.2], vertical_alignment="bottom")
    jahr = c[0].selectbox("Jahr", jahre, key="tt_st_vap_jahr",
                          format_func=lambda j: f"{j} (Basiszins {zahl(steuern.BASISZINS[j] * 100, 2)} %)")
    vticker = c[1].text_input("Ticker (optional)", key="tt_st_vap_ticker", placeholder="z. B. EUNL.DE")
    if c[2].button("Kurse zu Jahresanfang und -ende laden", icon=":material/download:", key="tb_st_vap_kurse",
                   disabled=not vticker.strip()):
        with st.spinner("Lade Kurse …"):
            reihe, waehrung = daten.in_euro(vticker, period="max" if jahr < HEUTE.year - 4 else "5y")
        if reihe is None or reihe.empty:
            st.warning(f"Für „{vticker}“ kamen keine Kurse in Euro zustande. Trag die Werte bitte selbst ein.")
        else:
            im_jahr = reihe[(reihe.index >= pd.Timestamp(jahr, 1, 1)) & (reihe.index <= pd.Timestamp(jahr, 12, 31))]
            if im_jahr.empty:
                st.warning(f"Für {jahr} liegen keine Kurse vor.")
            else:
                st.session_state["tt_st_vap_anfang"] = round(float(im_jahr.iloc[0]), 4)
                st.session_state["tt_st_vap_ende"] = round(float(im_jahr.iloc[-1]), 4)
                st.session_state["tt_st_vap_info"] = (
                    f"Börsenkurse als Näherung für die Rücknahmepreise: {im_jahr.index[0]:%d.%m.%Y} und "
                    f"{im_jahr.index[-1]:%d.%m.%Y}" + (f", umgerechnet aus {waehrung}" if waehrung not in ("EUR", "EUR?") else "")
                    + (" – das Jahr läuft noch, das Ergebnis ist vorläufig." if jahr >= HEUTE.year else "."))
    c = st.columns(4)
    fondsarten = [a for a, (_, _, fonds) in steuern.ARTEN.items() if fonds]
    vart = c[0].selectbox("Fondsart", fondsarten, key="tt_st_vap_art")
    anteile = c[1].number_input("Anteile", min_value=0.0, step=1.0, value=0.0, key="tt_st_vap_anteile", format="%.4f")
    anfang = c[2].number_input("Preis am Jahresanfang (€)", min_value=0.0, step=1.0, value=0.0, key="tt_st_vap_anfang",
                               format="%.4f")
    ende = c[3].number_input("Preis am Jahresende (€)", min_value=0.0, step=1.0, value=0.0, key="tt_st_vap_ende",
                             format="%.4f")
    if st.session_state.get("tt_st_vap_info"):
        st.caption(st.session_state["tt_st_vap_info"])
    c = st.columns(4)
    aussch = c[0].number_input("Ausschüttungen im Jahr (€ je Anteil)", min_value=0.0, step=0.1, value=0.0,
                               key="tt_st_vap_aussch")
    monate = ["Schon vor dem Jahr gekauft"] + [f"Im {m}. Monat gekauft" for m in range(1, 13)]
    kauf = c[1].selectbox("Kaufzeitpunkt", monate, key="tt_st_vap_kauf",
                          help="Im Kaufjahr sinkt die Vorabpauschale um ein Zwölftel je vollem Monat vor dem Kauf.")
    kaufmonat = None if kauf == monate[0] else monate.index(kauf)
    frei_folge = c[2].number_input(f"Freibetrag {jahr + 1} verfügbar (€)", min_value=0.0, step=50.0, value=pausch,
                                   key="tt_st_vap_frei",
                                   help="Die Vorabpauschale belastet den Freibetrag des Folgejahres. Meist ist er "
                                        "Anfang Januar noch komplett frei.")
    if anteile <= 0 or anfang <= 0:
        st.info("Gib Anteile und Preis am Jahresanfang an.")
    else:
        vap = steuern.vorabpauschale(jahr, anteile, anfang, ende or anfang, aussch, vart, kaufmonat, kist, frei_folge)
        if vap.basiszins <= 0:
            st.info(f"Für {jahr} war der Basiszins nicht positiv – es gibt keine Vorabpauschale.")
        st.markdown(ui.kacheln_html([
            ("Vorabpauschale", eur(vap.gesamt), f"{eur(vap.je_anteil, 4)} je Anteil"),
            ("Steuerpflichtig", eur(vap.steuerpflichtig),
             f"nach {zahl(steuern.ARTEN[vart][0] * 100, 0)} % Teilfreistellung"),
            ("Steuer", eur(vap.steuer["gesamt"]), f"fällig am {vap.zufluss}"),
        ]), unsafe_allow_html=True)
        erklaerung = (f"Basisertrag: {eur(anfang)} × {zahl(vap.basiszins * 100, 2)} % × 0,7 = {eur(vap.basisertrag, 4)} "
                      f"je Anteil. Wertzuwachs im Jahr inklusive Ausschüttungen: {eur(vap.wertzuwachs, 4)} je Anteil. "
                      "Angesetzt wird der kleinere Wert, abzüglich der Ausschüttungen.")
        if vap.freibetrag:
            erklaerung += f" Davon deckt der Freibetrag {eur(vap.freibetrag)}."
        st.caption(erklaerung)

st.markdown('<div class="tt-hinweis">Rechenstand 2026: Abgeltungsteuer 25 % plus Soli, Sparerpauschbetrag 1.000 € '
            '(zusammen 2.000 €), Basiszins 2026 3,20 %. Aktienverluste sind weiter nur mit Aktiengewinnen '
            'verrechenbar; das Bundesverfassungsgericht hat das im November 2026 beanstandet, die Regel gilt aber bis '
            'zu einer Neuregelung, längstens bis Ende 2027. Nicht berücksichtigt: Quellensteuer, Günstigerprüfung, '
            'Fonds-Altbestände vor 2009.</div>', unsafe_allow_html=True)
