"""Seite Deep Research: Aktienanalyse in Bereichen (Überblick, Aktienkurs, Financials, Bewertung …).

Aufbau wie bei großen Research-Portalen: Kopf mit Kurs, Bereichsleiste, je Bereich Kennzahlen, Diagramme und Tabellen
aus Yahoo Finance. Im Bereich Bewertung steht das Bewertungsmodell (fairer Wert je Aktie aus Sicht eines Aktionärs,
wie aktienbewertung.streamlit.app). Gezeigt wird immer nur der gewählte Bereich, das hält die Seite schnell.

Alle Schlüssel im Session State beginnen mit „ab_“, damit sie sich nicht mit dem Backtesting überschneiden.
Andere Seiten springen hierher, indem sie ab_ticker_feld und ab_auto_los setzen (terminal.zustand.zur_bewertung).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.analyse import FINANZ_MULTIPLE_GEWICHTE, NAMEN, STANDARD_MULTIPLE_GEWICHTE, bewerte
from bewertung.auswahl import GEWICHTE, TYPEN, Annahmen, Kapitalkosten, klassifiziere, standard_annahmen
from bewertung.design import FARBEN, geld, pct, zahl
from bewertung.modelle import JAHRE, MULTIPLES, Prognose, _zweistufig
from bewertung.peers import peer_vorschlag
from terminal import aktie_bereiche as bereiche
from terminal import aktie_ui as au
from terminal import daten as td
from terminal import zustand



def html(text: str) -> None:
    st.markdown(text, unsafe_allow_html=True)



def jahreslabels(f) -> list:
    if f.basis.startswith("GJ "):
        try:
            j0 = int(f.basis[3:7])
            return [f"{j0 + i}e" for i in range(1, JAHRE + 1)]
        except ValueError:
            pass
    return [f"Jahr {i}" for i in range(1, JAHRE + 1)]


def diagramm(fig) -> None:
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


# ============================================================================
# Daten laden (15 Minuten zwischengespeichert, damit Yahoo die App nicht sperrt)
# ============================================================================
firma_laden = td.firma_laden
peers_laden = td.peers_laden
ohne_stammdaten = td.ohne_stammdaten


PRAEFIXE = ("ab_a_", "ab_w_", "ab_mw_", "ab_ed_")


def zuruecksetzen():
    for k in list(st.session_state.keys()):
        if k.startswith(PRAEFIXE):
            del st.session_state[k]


def beispiel_gewaehlt():
    t = st.session_state.get("ab_bsp")
    if t:
        st.session_state.ab_ticker_feld = t
        st.session_state.ab_auto_los = True


def wechseln(ticker: str):
    """Anderen Ticker laden (z. B. denselben Wert an einer anderen Börse)."""
    st.session_state.ab_ticker_feld = ticker
    st.session_state.ab_auto_los = True


def zur_bewertung():
    st.session_state.ab_bereich = "Bewertung"


def ergebnis_merken(f, e, standard: bool) -> dict:
    erg = dict(ticker=f.ticker, fair_value=e.fair_value, low=e.low, high=e.high, upside=e.upside,
               kaufgrenze=e.kaufgrenze, urteil=e.urteil.partition(" – ")[0], standard=standard)
    st.session_state.ab_ergebnis = erg
    return erg


def standard_ergebnis():
    """Fairer Wert für den Überblick: der zuletzt im Bereich Bewertung berechnete, sonst mit Standardannahmen."""
    f = st.session_state.ab_firma
    erg = st.session_state.get("ab_ergebnis")
    if erg and erg.get("ticker") == f.ticker:
        return erg
    try:
        text = st.session_state.get("ab_peer_text", "")
        tickers = tuple(dict.fromkeys(x.strip().upper() for x in text.split(",") if x.strip()))
        pdf = peers_laden(tickers) if tickers else pd.DataFrame()
        pok = pdf[pdf["Status"] == "ok"] if len(pdf) else pdf
        e = bewerte(f, st.session_state.ab_ann0, st.session_state.ab_kk0, st.session_state.ab_typ_erkannt, pok)
    except Exception:
        return None
    return ergebnis_merken(f, e, standard=True)


def bewertung_kopf(f, e, sicherheitsmarge: float) -> str:
    """Urteil, Kennzahlen und Skala des Bewertungsmodells (ohne den Firmennamen, der steht schon im Seitenkopf)."""
    return ('<div class="ab"><div class="ab-kopf"><div>'
            '<div class="ab-name" role="heading" aria-level="2">Eigener fairer Wert</div>'
            f'<div class="ab-meta">{d._meta_html(f)}</div></div>{d.urteil_html(e)}</div>'
            + d.zahlen_html(f, e, sicherheitsmarge)
            + d.skala_html(f.kurs, e.fair_value, e.low, e.high, e.kaufgrenze, f.waehrung)
            + "</div>")


# ============================================================================
# Suchzeile. Das Feld hat einen festen Schlüssel: So bleibt eine neue Eingabe beim ersten Enter erhalten.
# ============================================================================
st.session_state.setdefault("ab_ticker_feld", "")
with st.form("suche", border=False):
    c = st.columns([2.2, 3.0, 2.3, 1.3], vertical_alignment="bottom")
    with c[0]:
        html(au.MARKE)
    eingabe = c[1].text_input("Ticker wie bei Yahoo Finance", key="ab_ticker_feld",
                              placeholder="z. B. AAPL, SIE.DE, NOVO-B.CO")
    ltm = c[2].toggle("Letzte 12 Monate", value=True, key="ab_ltm",
                      help="An: letzte vier Quartale (LTM). Aus: letztes Geschäftsjahr.")
    abgeschickt = c[3].form_submit_button("Analysieren", type="primary")
los = abgeschickt or st.session_state.pop("ab_auto_los", False)

if los and eingabe.strip():
    t = eingabe.strip().upper()
    firma = None
    try:
        with st.spinner(f"Lade Daten für {t} …"):
            firma = firma_laden(t, ltm)
    except Exception as fehler:  # Netzwerk, unbekannter Ticker, Rate-Limit
        text = str(fehler)
        if "Too Many Requests" in text or "Rate" in type(fehler).__name__:
            text = "Yahoo Finance hat zu viele Anfragen gemeldet. Versuch es in ein paar Minuten erneut."
        alt = st.session_state.get("ab_firma")
        st.error(f"Daten für „{t}“ konnten nicht geladen werden: {text}"
                 + (f" Angezeigt wird weiter {alt.name}." if alt is not None else ""))
    if firma is not None and ohne_stammdaten(firma):
        firma_laden.clear()  # unvollständige Daten nicht zwischenspeichern, damit „Analysieren“ neu lädt
    if firma is not None:
        zuruecksetzen()
        st.session_state.pop("ab_ergebnis", None)
        typ0 = klassifiziere(firma)
        ann0, kk0, notizen0 = standard_annahmen(firma, typ0)
        st.session_state.update(ab_ticker=t, ab_firma=firma, ab_typ_erkannt=typ0, ab_ann0=ann0, ab_kk0=kk0,
                                ab_notizen=notizen0, ab_peer_text=", ".join(peer_vorschlag(firma)))

# ============================================================================
# Startseite
# ============================================================================
if "ab_firma" not in st.session_state:
    html(au.START)
    st.pills("Beispiele", list(d.BEISPIELE), format_func=lambda k: d.BEISPIELE[k], key="ab_bsp",
             on_change=beispiel_gewaehlt, selection_mode="single", label_visibility="collapsed")
    html(d.SCHRITTE)
    html(d.FUSS)
    st.stop()

f = st.session_state.ab_firma
ann0: Annahmen = st.session_state.ab_ann0
kk0: Kapitalkosten = st.session_state.ab_kk0
typ_erkannt = st.session_state.ab_typ_erkannt
w = f.waehrung
labels = jahreslabels(f)

# ============================================================================
# Kopf, Knöpfe und Bereichsleiste
# ============================================================================
html(au.CSS)
with st.spinner(f"Lade {f.name or f.ticker} …"):
    aktie = bereiche.laden(f, typ_erkannt == "finanz", standard_ergebnis)
bereiche.kopf(aktie)
if ohne_stammdaten(f):
    st.warning("Yahoo Finance hat gerade keine Stammdaten geliefert (Name, Branche, Beta, Analystenschätzungen). "
               "Kurs und Abschlüsse sind geladen, der Unternehmenstyp ist aber nur geraten. "
               "Klick in ein, zwei Minuten noch einmal auf „Analysieren“."
               + (f" Fehlermeldung von Yahoo: {f.yahoo_fehler}" if getattr(f, "yahoo_fehler", "") else ""))
b = st.columns([1.5, 1.7, 5])
if b[0].button("Auf die Watchlist", icon=":material/visibility:", key="tb_ab_wl"):
    st.toast("Zur Watchlist hinzugefügt." if zustand.auf_watchlist(f.ticker) else "Steht schon auf der Watchlist.")
if b[1].button("Ins Portfolio", icon=":material/add_chart:", key="tb_ab_pf"):
    st.toast("Steht jetzt im Backtesting." if zustand.ins_portfolio(f.ticker) else "Ist schon im Portfolio.")

if st.session_state.get("ab_bereich") not in bereiche.BEREICHE:
    st.session_state.pop("ab_bereich", None)
with st.container(key="ak_nav"):
    bereich = st.radio("Bereich", bereiche.BEREICHE, horizontal=True, key="ab_bereich",
                       label_visibility="collapsed")

if bereich != "Bewertung":
    bereiche.zeigen(bereich, aktie, zur_bewertung, wechseln)
    html(d.FUSS)
    st.stop()

# ============================================================================
# Bewertung: Multiples im Zeitverlauf, dann das eigene Bewertungsmodell
# ============================================================================
bereiche.sicher("Multiples", bereiche.bewertung_multiples, aktie)
kopf = st.container()  # wird gefüllt, sobald das Ergebnis feststeht
tab_beg, tab_ann, tab_det, tab_rev, tab_peer, tab_dat = st.tabs(
    ["Begründung", "Annahmen", "Methoden im Detail", "Reverse DCF", "Peers", "Daten"])

# ============================================================================
# Peers (wird zuerst ausgeführt, weil die Multiples-Bewertung sie braucht)
# ============================================================================
typ = st.session_state.get("ab_a_typ", typ_erkannt)
with tab_peer:
    st.subheader("Vergleichsunternehmen")
    st.markdown("Vorschlag nach Branche. Passe die Liste an (Yahoo-Ticker, durch Komma getrennt). "
                "Multiples sind Verhältniszahlen, die Währung der Peers spielt deshalb keine Rolle.")
    peer_text = st.text_input("Peer-Ticker", key="ab_peer_text")
    tickers = tuple(dict.fromkeys(x.strip().upper() for x in peer_text.split(",") if x.strip()))
    with st.spinner("Lade Peer-Daten …"):
        peers_df = peers_laden(tickers) if tickers else pd.DataFrame()
    peers_ok = peers_df[peers_df["Status"] == "ok"] if len(peers_df) else peers_df
    if len(peers_df):
        anzeige = peers_df.copy()
        for col in ["Börsenwert (Mrd.)", "EV/Umsatz", "EV/EBITDA", "KGV", "KGV erw.", "KBV"]:
            anzeige[col] = anzeige[col].map(lambda v: zahl(v, 1))
        st.dataframe(anzeige, hide_index=True)
        if len(peers_ok) < len(peers_df):
            st.warning("Für einige Ticker gab es keine Daten. Sie werden ignoriert.")
    else:
        st.info("Keine Peers eingetragen. Die Multiples-Bewertung entfällt.")

    st.markdown("**Gewichte der Multiples** (relativ, 0 = nicht verwenden)")
    standard_mg = FINANZ_MULTIPLE_GEWICHTE if typ == "finanz" else STANDARD_MULTIPLE_GEWICHTE
    if typ != "finanz" and (f.ebitda is None or f.ebitda <= 0):
        standard_mg = dict(standard_mg, ev_umsatz=1.0)
    spalten = st.columns(len(MULTIPLES))
    mult_gewichte = {}
    for sp, (k, (name, _, _)) in zip(spalten, MULTIPLES.items()):
        mult_gewichte[k] = sp.number_input(name, min_value=0.0, max_value=5.0, step=1.0,
                                           value=float(standard_mg.get(k, 0.0)), key=f"ab_mw_{typ}_{k}")

# ============================================================================
# Annahmen
# ============================================================================
with tab_ann:
    oben1, oben2 = st.columns([3, 1])
    oben1.markdown("Alle Annahmen sind aus Historie und Analystenkonsens vorbelegt. Änderungen wirken sofort.")
    if oben2.button("Auf Standardwerte zurücksetzen"):
        zuruecksetzen()
        st.rerun()

    st.subheader("1. Unternehmenstyp und Gewichtung der Methoden")
    typ_liste = list(TYPEN)
    typ = st.selectbox("Unternehmenstyp", typ_liste, index=typ_liste.index(typ_erkannt),
                       format_func=lambda k: TYPEN[k][0] + (" (erkannt)" if k == typ_erkannt else ""), key="ab_a_typ")
    st.caption(TYPEN[typ][1])
    sp = st.columns(len(NAMEN))
    gewichte = {}
    for s, (k, name) in zip(sp, NAMEN.items()):
        gewichte[k] = s.number_input(name, min_value=0, max_value=100, step=5, value=int(GEWICHTE[typ][k]),
                                     key=f"ab_w_{typ}_{k}")

    st.subheader("2. Kapitalkosten")
    c = st.columns(6)
    rf = c[0].number_input("Risikoloser Zins (%)", value=round(kk0.rf * 100, 2), step=0.1, key="ab_a_rf",
                           help=f.risikoloser_zins_quelle) / 100
    mrp = c[1].number_input("Marktrisikoprämie (%)", value=round(kk0.mrp * 100, 2), step=0.25, key="ab_a_mrp") / 100
    beta = c[2].number_input("Beta", value=round(kk0.beta, 2), step=0.05, key="ab_a_beta",
                             help="Aus Yahoo Finance, auf 0,5 bis 2,0 begrenzt.")
    zuschlag = c[3].number_input("Zuschlag (%)", value=0.0, step=0.25, key="ab_a_zuschlag",
                                 help="Optional: Länder- oder Small-Cap-Zuschlag.") / 100
    spread = c[4].number_input("FK-Aufschlag auf Zins (%)", value=round(kk0.kd_spread * 100, 2), step=0.25,
                               key="ab_a_spread") / 100
    steuer_kk = c[5].number_input("Steuersatz (%)", value=round(kk0.steuersatz * 100, 1), step=1.0,
                                  key="ab_a_steuer_kk") / 100
    kk = Kapitalkosten(rf=rf, mrp=mrp, beta=beta, zuschlag=zuschlag, kd_spread=spread, steuersatz=steuer_kk,
                       fremdkapital=kk0.fremdkapital, eigenkapital=kk0.eigenkapital)
    m1, m2, m3 = st.columns(3)
    m1.metric("Eigenkapitalkosten (ke)", pct(kk.ke, 2))
    m2.metric("WACC", pct(kk.wacc, 2))
    m3.metric("Fremdkapitalquote (Marktwerte)", pct(kk.fk_quote, 1))

    st.subheader("3. Prognose der nächsten fünf Jahre (in %)")
    p0 = ann0.prognose
    ist = {
        "Umsatzwachstum": f.umsatz_cagr,
        "EBITDA-Marge": (f.ebitda / f.umsatz) if f.ebitda is not None and f.umsatz else None,
        "Abschreibungen (% vom Umsatz)": (f.abschreibungen / f.umsatz) if f.umsatz else None,
        "Capex (% vom Umsatz)": (f.capex / f.umsatz) if f.umsatz else None,
        "Net Working Capital (% vom Umsatz)": (f.nwc / f.umsatz) if f.umsatz else None,
        "Steuersatz": f.steuerquote,
    }
    reihen = [p0.wachstum, p0.ebitda_marge, p0.abschreibung_quote, p0.capex_quote, p0.nwc_quote, p0.steuersatz]
    prog_df = pd.DataFrame([[None if v is None else round(v * 100, 2) for v in [ist[k]]] +
                            [round(x * 100, 2) for x in r] for k, r in zip(ist, reihen)],
                           index=list(ist), columns=["Ist"] + labels)
    spalten_cfg = {s: st.column_config.NumberColumn(s, format="%.2f %%") for s in prog_df.columns}
    prog_edit = st.data_editor(prog_df, key="ab_ed_prog", disabled=["Ist"], column_config=spalten_cfg)
    st.caption("„Ist“ = Basisjahr (beim Umsatzwachstum: Durchschnitt der verfügbaren Jahre). "
               "Im letzten Jahr sollte Capex mindestens den Abschreibungen entsprechen, sonst ist der Endwert zu hoch.")

    def zeile(i):
        werte = pd.to_numeric(prog_edit.iloc[i, 1:], errors="coerce").tolist()
        return [float(v) / 100 if pd.notna(v) else float(r_) for v, r_ in zip(werte, reihen[i])]

    prognose = Prognose(wachstum=zeile(0), ebitda_marge=zeile(1), abschreibung_quote=zeile(2), capex_quote=zeile(3),
                        nwc_quote=zeile(4), steuersatz=zeile(5), zins=p0.zins, nettokredit=None,
                        minderheiten_quote=p0.minderheiten_quote)

    st.subheader("4. Endwert und Bewertungsdetails")
    c = st.columns(4)
    g = c[0].number_input("Ewiges Wachstum ab Jahr 6 (%)", value=round(ann0.g * 100, 2), step=0.25, key="ab_a_g") / 100
    methode = c[1].radio("Endwert im DCF", ["Ewige Rente", "Exit-Multiple"], key="ab_a_endwert")
    peer_ev_ebitda = pd.to_numeric(peers_ok.get("EV/EBITDA"), errors="coerce").median() if len(peers_ok) else None
    exit_standard = float(round(peer_ev_ebitda, 1)) if peer_ev_ebitda and not np.isnan(peer_ev_ebitda) else 12.0
    exit_m = c[2].number_input("Exit-Multiple EV/EBITDA", value=exit_standard, step=0.5, key="ab_a_exit",
                               help="Vorbelegt mit dem Median der Peers.")
    mid = c[3].checkbox("Mid-Year-Konvention", value=True, key="ab_a_mid")

    c = st.columns(4)
    total = c[0].checkbox("DDM mit Aktienrückkäufen (Total Payout)", value=ann0.ddm_total_payout, key="ab_a_total")
    ddm_g = c[1].number_input("DDM: ewiges Wachstum (%)", value=round(ann0.ddm_g * 100, 2), step=0.25, key="ab_a_ddm_g") / 100
    rim_g = c[2].number_input("Residual Income: ewiges Wachstum (%)", value=round(ann0.rim_g * 100, 2), step=0.25,
                              key="ab_a_rim_g") / 100
    mos = c[3].slider("Sicherheitsmarge (%)", 0, 50, int(round(ann0.sicherheitsmarge * 100)), key="ab_a_mos") / 100

    zusatz_df = pd.DataFrame([[round(x * 100, 2) for x in ann0.ddm_wachstum],
                              [round(x * 100, 2) for x in ann0.rim_roe],
                              [round(x * 100, 2) for x in ann0.rim_ausschuettung]],
                             index=["Wachstum der Ausschüttung (DDM)", "Eigenkapitalrendite ROE (Residual Income)",
                                    "Ausschüttungsquote inkl. Rückkäufe (Residual Income)"], columns=labels)
    zusatz_edit = st.data_editor(zusatz_df, key="ab_ed_zusatz",
                                 column_config={s: st.column_config.NumberColumn(s, format="%.2f %%") for s in labels})

    st.subheader("5. Reverse DCF")
    c = st.columns(2)
    fcfe_std = float(round(ann0.fcfe_reverse, 0)) if ann0.fcfe_reverse is not None else 0.0
    fcfe_rev = c[0].number_input(f"Normalisierter FCFE (Mio. {f.fin_waehrung})", value=fcfe_std, step=100.0,
                                 key="ab_a_fcfe_rev",
                                 help="Standard: operativer Cashflow − Capex − aktienbasierte Vergütung "
                                      "(Schuldenaufnahme und -tilgung herausgerechnet). Bei Banken: Nettoergebnis.")
    jahre_rev = c[1].slider("Dauer der Wachstumsphase (Jahre)", 5, 15, ann0.reverse_jahre, key="ab_a_jahre_rev")

    with st.expander("So wurden die Standardannahmen abgeleitet"):
        for n in st.session_state.ab_notizen:
            st.markdown(f"- {n}")


def zusatz_zeile(i: int, standard: list) -> list:
    werte = pd.to_numeric(zusatz_edit.iloc[i], errors="coerce").tolist()
    return [float(v) / 100 if pd.notna(v) else float(s_) for v, s_ in zip(werte, standard)]


ann = Annahmen(
    prognose=prognose, g=g, mid_year=mid, endwert_methode="exit" if methode == "Exit-Multiple" else "gordon",
    exit_multiple=exit_m, ddm_total_payout=total,
    ddm_wachstum=zusatz_zeile(0, ann0.ddm_wachstum), ddm_g=ddm_g,
    rim_roe=zusatz_zeile(1, ann0.rim_roe),
    rim_ausschuettung=zusatz_zeile(2, ann0.rim_ausschuettung), rim_g=rim_g,
    sicherheitsmarge=mos, fcfe_reverse=fcfe_rev, reverse_jahre=jahre_rev)

e = bewerte(f, ann, kk, typ, peers_ok, gewichte=gewichte, multiple_gewichte=mult_gewichte)
ergebnis_merken(f, e, standard=False)

# ============================================================================
# Kopf: Urteil, Kennzahlen, Skala, Methodenmix und Reverse DCF auf einen Blick
# ============================================================================
with kopf:
    if ohne_stammdaten(f) or getattr(f, "ersatzdaten", False):
        with st.expander("Technische Details für die Fehlersuche"):
            st.json(td.diagnose())
    if ohne_stammdaten(f):
        pass
    elif getattr(f, "ersatzdaten", False):
        st.info("Yahoo hat die ausführlichen Stammdaten nicht geliefert. Name, Branche und Multiples kommen deshalb "
                "aus Ersatzquellen von Yahoo, das Beta wird aus den Kursen geschätzt. Nur Analystenschätzungen fehlen; "
                "das Wachstum kommt aus der Historie. Prüf es bei Bedarf im Reiter Annahmen.")
    html(bewertung_kopf(f, e, ann.sicherheitsmarge))
    html(d.felder_html(
        d.methodenmix_html(e, GEWICHTE[typ], gewichte, typ != typ_erkannt, w),
        d.reverse_html(e.reverse, f, kk.ke, ann.reverse_jahre, typ == "finanz")))


# ============================================================================
# Begründung mit Football Field
# ============================================================================
def football_field(e, kurs: float):
    zeilen = [m for m in e.methoden if m.base is not None and m.base > 0]
    if not zeilen:
        return None
    zeilen.sort(key=lambda m: -m.gewicht)
    fig = go.Figure()
    namen = []
    for m in zeilen:
        aktiv = m.gewicht > 0
        name = f"{m.name}  ({zahl(m.gewicht * 100, 0)} %)" if aktiv else f"{m.name}  (nicht gewichtet)"
        namen.append(name)
        lo, hi = min(m.low or m.base, m.base), max(m.high or m.base, m.base)
        fig.add_trace(go.Bar(
            y=[name], x=[max(hi - lo, m.base * 0.004)], base=[lo], orientation="h", width=0.46,
            marker=dict(color=FARBEN["methode"] if aktiv else FARBEN["methode_aus"]),
            hovertemplate=(f"<b>{m.name}</b><br>Spanne {geld(lo, w)} bis {geld(hi, w)}<br>"
                           f"Basis {geld(m.base, w)}<br>Gewicht {pct(m.gewicht, 0)}<extra></extra>")))
        fig.add_trace(go.Scatter(
            x=[m.base], y=[name], mode="markers", hoverinfo="skip",
            marker=dict(color="white", size=11, line=dict(color=FARBEN["ink"] if aktiv else FARBEN["muted"], width=2))))
    if e.fair_value:
        name = "Fairer Wert, gewichtet"
        namen.append(name)
        fig.add_trace(go.Bar(
            y=[name], x=[max(e.high - e.low, e.fair_value * 0.004)], base=[e.low], orientation="h", width=0.46,
            marker=dict(color="rgba(160,122,60,0.30)", line=dict(color=FARBEN["brass"], width=1)),
            hovertemplate=f"<b>Fairer Wert</b><br>{geld(e.fair_value, w)}<br>Spanne {geld(e.low, w)} bis "
                          f"{geld(e.high, w)}<extra></extra>"))
        fig.add_trace(go.Scatter(
            x=[e.fair_value], y=[name], mode="markers", hoverinfo="skip",
            marker=dict(color=FARBEN["brass"], size=12, symbol="diamond", line=dict(color="white", width=2))))
    fig.add_vline(x=kurs, line_color=FARBEN["ink"], line_width=2, annotation_text=f"Kurs {zahl(kurs)}",
                  annotation_position="top", annotation_font_color=FARBEN["ink"])
    if e.kaufgrenze:
        fig.add_vline(x=e.kaufgrenze, line_dash="dot", line_color=FARBEN["gruen"], line_width=2)
    d.stil(fig, 120 + 52 * len(namen), x_titel=f"Wert je Aktie in {w}")
    fig.update_layout(barmode="overlay", yaxis=dict(autorange="reversed", categoryorder="array", categoryarray=namen,
                                                    gridcolor="rgba(0,0,0,0)"),
                      margin=dict(l=8, r=24, t=40, b=56))
    return fig


with tab_beg:
    st.subheader("Warum dieses Urteil")
    html(d.liste_html(e.begruendung))
    st.subheader("Football Field")
    st.caption("Jeder Balken zeigt die Spanne einer Methode aus der Sensitivitätsanalyse, der Kreis ihren Basiswert. "
               "Graue Methoden zählen nicht. Die dunkle Linie ist der Kurs, die grün gepunktete Linie die Kaufgrenze "
               f"({geld(e.kaufgrenze, w)}).")
    fig = football_field(e, f.kurs)
    if fig is not None:
        diagramm(fig)
    tabelle = pd.DataFrame([{
        "Methode": m.name, "Low": zahl(m.low), "Base": zahl(m.base), "High": zahl(m.high),
        "Gewicht": pct(m.gewicht, 0), "Erläuterung": m.grund} for m in e.methoden])
    st.dataframe(tabelle, hide_index=True)


# ============================================================================
# Methoden im Detail
# ============================================================================
def sens_tabelle(df: pd.DataFrame, spaltenart: str) -> pd.DataFrame:
    out = df.copy()
    out.index = [f"r = {pct(i, 2)}" for i in df.index]
    out.columns = [f"{zahl(c_, 1)}x" if spaltenart.startswith("Exit") else pct(c_, 2) for c_ in df.columns]
    return out.map(lambda v: zahl(v))


with tab_det:
    if e.projektion is not None:
        st.subheader("Fünfjahresplanung (Mio. " + f.fin_waehrung + ")")
        pj = e.projektion.drop(columns=["Richtwert Nettokredit"]).T
        pj.columns = labels
        st.dataframe(pj.map(lambda v: zahl(v, 0)))
    for m in e.methoden:
        with st.expander(f"{m.name}: Basis {geld(m.base, w)}, Gewicht {pct(m.gewicht, 0)}", expanded=False):
            st.markdown(m.grund or "–")
            det = m.details
            if m.key in ("fcff", "fcfe", "ddm", "rim") and det is not None:
                c = st.columns(4)
                einheit = f"Mio. {f.fin_waehrung}" if m.key != "ddm" else f"{f.fin_waehrung} je Aktie"
                if det.unternehmenswert is not None:
                    c[0].metric(f"Unternehmenswert ({einheit})", zahl(det.unternehmenswert, 0))
                c[1].metric(f"Eigenkapitalwert ({einheit})", zahl(det.eigenkapitalwert, 0 if m.key != "ddm" else 2))
                c[2].metric("Anteil Endwert", pct(det.anteil_endwert, 0))
                if det.implizites_exit_multiple:
                    c[3].metric("Implizites Exit-Multiple (EV/EBITDA)", f"{zahl(det.implizites_exit_multiple, 1)}x")
            if m.key == "multiples" and det is not None:
                mt = det["tabelle"].copy()
                for col in ["25 %", "Median", "75 %"]:
                    mt[col] = mt[col].map(lambda v: "–" if v is None or pd.isna(v) else f"{zahl(v, 1)}x")
                for col in ["Low", "Base", "High"]:
                    mt[col] = mt[col].map(lambda v: zahl(v))
                st.dataframe(mt, hide_index=True)
            if m.sens is not None:
                st.markdown(f"**Sensitivität (Wert je Aktie in {w})**. Zeilen: Kapitalkosten, Spalten: {m.sens_spalten}")
                st.dataframe(sens_tabelle(m.sens, m.sens_spalten))

# ============================================================================
# Reverse DCF
# ============================================================================
with tab_rev:
    r = e.reverse
    st.subheader("Was preist der aktuelle Kurs ein?")
    c = st.columns(4)
    c[0].metric("Implizites FCFE-Wachstum p. a.", pct(r.get("implizites_wachstum")),
                help=f"Über {ann.reverse_jahre} Jahre, danach {pct(ann.g)} ewig, bei ke {pct(kk.ke, 2)}.")
    c[1].metric("Erwartete Rendite zum heutigen Kurs", pct(r.get("implizite_rendite")),
                help=f"FCFE-Rendite plus ewiges Wachstum von {pct(ann.g)}.")
    c[2].metric("FCFE-Rendite", pct(r.get("fcfe_rendite"), 2))
    c[3].metric("Implizites ewiges Wachstum (ab sofort)", pct(r.get("implizites_ewiges_wachstum")))
    if r.get("hinweis"):
        st.warning(r["hinweis"])
    st.markdown(
        f"- **Implizites Wachstum:** So stark muss der normalisierte FCFE ({zahl(r.get('fcfe'), 0)} Mio. "
        f"{f.fin_waehrung}) jedes Jahr wachsen, damit der heutige Kurs bei deinen Eigenkapitalkosten von "
        f"{pct(kk.ke, 2)} fair ist.\n"
        f"- Vergleiche das mit dem historischen Umsatzwachstum ({pct(f.umsatz_cagr)} p. a.)"
        + (f" und dem Analystenkonsens ({pct(f.analyst_wachstum[0])})" if f.analyst_wachstum else "") + ".\n"
        f"- **Erwartete Rendite:** Liegt sie unter deinen Eigenkapitalkosten, ist die Aktie eher teuer.")
    fcfe_r = r.get("fcfe")
    if fcfe_r and fcfe_r > 0 and kk.ke > ann.g:
        gs = np.arange(-0.05, 0.401, 0.01)
        werte = [_zweistufig(fcfe_r, gg, kk.ke, ann.g, ann.reverse_jahre) / f.aktien * f.fx for gg in gs]
        fig = go.Figure(go.Scatter(x=gs * 100, y=werte, mode="lines", line=dict(color=FARBEN["methode"], width=2.5),
                                   hovertemplate="Wachstum %{x:.0f} %<br>Wert %{y:,.2f} " + w + "<extra></extra>"))
        fig.add_hline(y=f.kurs, line_dash="dash", line_color=FARBEN["ink"], annotation_text=f"Kurs {zahl(f.kurs)}",
                      annotation_position="top right")
        ig = r.get("implizites_wachstum")
        if ig is not None and -0.05 <= ig <= 0.40:
            fig.add_trace(go.Scatter(
                x=[ig * 100], y=[f.kurs], mode="markers+text", text=[f"eingepreist: {pct(ig)}"],
                textposition="bottom right", hoverinfo="skip", cliponaxis=False,
                textfont=dict(color=FARBEN["ink"], size=13),
                marker=dict(color=FARBEN["brass"], size=12, symbol="diamond", line=dict(color="white", width=2))))
        st.markdown("**Wert je Aktie in Abhängigkeit vom FCFE-Wachstum in der Wachstumsphase**")
        d.stil(fig, 420, x_titel="FCFE-Wachstum pro Jahr", y_titel=f"Wert je Aktie in {w}")
        fig.update_layout(xaxis=dict(ticksuffix=" %"))
        diagramm(fig)

# ============================================================================
# Daten
# ============================================================================
with tab_dat:
    st.subheader("Geladene Basisdaten")
    st.caption(f"Basis: {f.basis}. Bilanzstichtag: {f.stichtag}. Beträge in Mio. {f.fin_waehrung}. "
               f"Quelle: Yahoo Finance (finance.yahoo.com/quote/{f.ticker}).")
    for h in f.hinweise:
        st.warning(h)
    if f.fehlend:
        st.error("Fehlende Werte: " + ", ".join(f.fehlend))
    daten = [
        ("Kurs", f.kurs, f"{w} je Aktie", "Markt"), ("Aktienanzahl", f.aktien, "Mio. Stück", "Markt / GuV"),
        ("Marktkapitalisierung", f.marktkap, "Mio.", "berechnet"),
        ("Umsatz", f.umsatz, "Mio.", "GuV"), ("EBIT", f.ebit, "Mio.", "GuV"),
        ("Abschreibungen", f.abschreibungen, "Mio.", "Kapitalflussrechnung"), ("EBITDA", f.ebitda, "Mio.", "berechnet"),
        ("Finanzergebnis netto (Aufwand +)", f.zins_netto, "Mio.", "GuV (EBIT − EBT)"),
        ("Ergebnis vor Steuern", f.ebt, "Mio.", "GuV"), ("Ertragsteuern", f.steuern, "Mio.", "GuV"),
        ("Nettoergebnis (Aktionäre)", f.nettoergebnis, "Mio.", "GuV"),
        ("Finanzschulden inkl. Leasing", f.finanzschulden, "Mio.", "Bilanz"),
        ("Pensionsrückstellungen", f.pensionen, "Mio.", "Bilanz"),
        ("Zahlungsmittel & kurzfr. Wertpapiere", f.cash, "Mio.", "Bilanz"),
        ("Beteiligungen & langfr. Finanzanlagen", f.beteiligungen, "Mio.", "Bilanz"),
        ("Minderheitsanteile", f.minderheiten, "Mio.", "Bilanz"),
        ("Eigenkapital (Aktionäre)", f.eigenkapital, "Mio.", "Bilanz"),
        ("Net Working Capital", f.nwc, "Mio.", "Bilanz"),
        ("Brücke EV → Eigenkapital", f.bruecke, "Mio.", "berechnet"),
        ("Operativer Cashflow", f.cfo, "Mio.", "Kapitalflussrechnung"),
        ("Capex", f.capex, "Mio.", "Kapitalflussrechnung"),
        ("Aktienbasierte Vergütung", f.sbc, "Mio.", "Kapitalflussrechnung"),
        ("Nettokreditaufnahme", f.nettokredit, "Mio.", "Kapitalflussrechnung"),
        ("Aktienrückkäufe", f.rueckkaeufe, "Mio.", "Kapitalflussrechnung"),
        ("Dividenden gezahlt", f.dividenden, "Mio.", "Kapitalflussrechnung"),
        ("FCFE (ausgewiesen)", f.fcfe, "Mio.", "berechnet"),
        ("FCFE (normalisiert)", f.fcfe_normalisiert, "Mio.", "berechnet"),
        ("Beta", f.beta, "", "Markt"),
    ]
    st.dataframe(pd.DataFrame([{"Position": a, "Wert": zahl(b, 2 if c_ in ("", f"{w} je Aktie") else 0),
                                "Einheit": c_, "Quelle": q} for a, b, c_, q in daten]), hide_index=True)
    if f.hist_jahre:
        st.subheader("Historie (Geschäftsjahre)")
        hist = pd.DataFrame({
            "Umsatz (Mio.)": [zahl(x, 0) for x in f.hist_umsatz],
            "EBITDA-Marge": [pct(x) for x in f.hist_ebitda_marge],
            "Abschreibungen": [pct(x) for x in f.hist_abschreibung_quote],
            "Capex": [pct(x) for x in f.hist_capex_quote],
            "Steuerquote": [pct(x) for x in f.hist_steuerquote],
        }, index=f.hist_jahre).T
        st.dataframe(hist)

html(d.FUSS)
