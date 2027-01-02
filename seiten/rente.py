"""Seite Rentenrechner: Was im Ruhestand pro Monat zusammenkommt, je nachdem, bis zu welchem Alter das Vermögen
reichen soll. Die Rechenregeln stehen in terminal/rente.py. Eingaben mit dem Präfix tt_re_ und die Tabellen werden
im Browser gespeichert (terminal/speicher.py)."""
from __future__ import annotations

import json
import re
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from bewertung import design as d
from bewertung.design import zahl
from terminal import rente, rente_pdf, ui

FARBEN = {"Gesetzliche Rente": "#2F62B5", "Versicherungen": "#0A9A86", "Mieten": "#C0842F", "Depots": "#8E5BB5",
          "Altersvorsorgedepot": "#6E9A1E"}
LAUFEND, VERMOEGEN = "#2F62B5", "#8E5BB5"
NBSP = "\u00a0"
ANZEIGE = ["Euro im jeweiligen Jahr", "Heutige Kaufkraft"]


def eur(x, d_: int = 0) -> str:
    return "–" if x is None or pd.isna(x) else f"{zahl(x, d_)}{NBSP}€"


st.markdown(ui.kopf_html("Rentenrechner", "Was im Ruhestand pro Monat zusammenkommt: gesetzliche Rente, "
                                          "Versicherungen, Mieten, Depots und Altersvorsorgedepot. Alle Angaben "
                                          "bleiben in deinem Browser gespeichert."), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Beispielwerte (nur solange noch nichts eingetragen ist)
# ----------------------------------------------------------------------------
LISTEN = {"rente_versicherungen": ("te_re_vers", rente.VERS_SPALTEN),
          "rente_mieten": ("te_re_miete", rente.MIET_SPALTEN),
          "rente_depots": ("te_re_depot", rente.DEPOT_SPALTEN)}
BEISPIEL = {
    "rente_versicherungen": [
        {"Name": "Private Rente (klassisch)", "Auszahlung": "Rente", "Ab Alter": 67, "Rente garantiert": 180,
         "Steigerung": 0.0},
        {"Name": "Fondsgebundene Rente", "Auszahlung": "Rente", "Ab Alter": 67, "Rente garantiert": 60,
         "Wert heute": 38000, "Beitrag": 100, "Rendite": 3.0, "Rentenfaktor": 27, "Steigerung": 0.0}],
    "rente_mieten": [{"Objekt": "Eigentumswohnung", "Miete": 650, "Steigerung": 1.5}],
    "rente_depots": [{"Name": "ETF-Depot", "Wert heute": 85000, "Sparrate": 200, "Rendite": 4.0,
                      "Rendite danach": 3.0}],
}
BEISPIEL_WERTE = {"tt_re_alter": 60, "tt_re_beginn": 67, "tt_re_gr_betrag": 1450.0, "tt_re_gr_beginn": 67,
                  "tt_re_avd": True, "tt_re_avd_beitrag": 100.0, "tt_re_avd_zulage": 360.0, "tt_re_avd_beginn": 67}


def beispiel_laden():
    for k, v in BEISPIEL.items():
        st.session_state[k] = v
        editor, _ = LISTEN[k]
        st.session_state.pop(editor, None)
        st.session_state.pop(editor + "_start", None)
    st.session_state.update(BEISPIEL_WERTE)


leer = not any(st.session_state.get(k) for k in LISTEN) and not st.session_state.get("tt_re_gr_betrag")
if leer:
    st.button("Mit Beispielwerten ausprobieren", icon=":material/science:", on_click=beispiel_laden,
              key="tb_re_beispiel", help="Füllt alle Felder mit erfundenen Werten. Du kannst sie danach einfach "
                                          "mit den echten überschreiben.")

# ----------------------------------------------------------------------------
# Eckdaten
# ----------------------------------------------------------------------------
with st.container(border=True, key="re_eckdaten"):
    st.markdown('<div class="tt-abschnitt">Eckdaten</div>', unsafe_allow_html=True)
    c = st.columns([1, 1, 1.6, 1, 1])
    alter = c[0].number_input("Alter heute", min_value=18, max_value=99, value=60, step=1, key="tt_re_alter")
    beginn = c[1].number_input("Rentenbeginn mit", min_value=50, max_value=80, value=67, step=1, key="tt_re_beginn",
                               help="Alter, ab dem das Einkommen im Ruhestand zählt.")
    min_plan = int(max(beginn, alter)) + 1
    if min_plan >= rente.MAX_ALTER:
        plan = rente.MAX_ALTER
        c[2].markdown(f"Vermögen reicht bis **{plan}**")
    else:
        if int(st.session_state.get("tt_re_plan") or 90) < min_plan:
            st.session_state["tt_re_plan"] = max(min_plan, 90) if min_plan <= 90 else min_plan
        plan = c[2].slider("Vermögen soll reichen bis Alter", min_value=min_plan, max_value=rente.MAX_ALTER,
                           value=max(min_plan, 90), key="tt_re_plan",
                           help="Bis zu diesem Alter werden Depots und ausgezahltes Kapital aufgebraucht. Renten "
                                "und Mieten laufen unabhängig davon weiter.")
    inflation = c[3].number_input("Inflation (% p. a.)", min_value=0.0, max_value=10.0, value=2.0, step=0.25,
                                  key="tt_re_inflation")
    abzug = c[4].number_input("Abzüge (%)", min_value=0.0, max_value=50.0, value=0.0, step=1.0, key="tt_re_abzug",
                              help="Grobe Pauschale für Steuern sowie Kranken- und Pflegeversicherung. 0 % zeigt "
                                   "Bruttowerte.")
    c = st.columns([2, 3])
    anzeige = c[0].radio("Beträge zeigen als", ANZEIGE, horizontal=True, key="tt_re_anzeige")
    dynamik = c[1].checkbox("Entnahmen aus Vermögen jedes Jahr um die Inflation erhöhen", value=True,
                            key="tt_re_dynamik",
                            help="Aus: gleich hohe Entnahmen in Euro (die Kaufkraft sinkt). An: die Entnahmen "
                                 "steigen, dafür starten sie niedriger.")

# ----------------------------------------------------------------------------
# Einnahmequellen
# ----------------------------------------------------------------------------
def editor(liste: str, spalten_config: dict, text: tuple = (), hilfe_leer: str = "") -> list:
    """Tabelle zum Eintragen; der Inhalt liegt unter „liste“ im Session State und wird im Browser gespeichert."""
    schluessel, spalten = LISTEN[liste]
    start = schluessel + "_start"
    if schluessel not in st.session_state or start not in st.session_state:
        df = pd.DataFrame(st.session_state.get(liste) or [], columns=spalten)
        for s in spalten:
            df[s] = df[s].astype("string") if s in text else pd.to_numeric(df[s], errors="coerce").astype("float64")
        st.session_state[start] = df
    tab = st.data_editor(st.session_state[start], key=schluessel, num_rows="dynamic", hide_index=True,
                         column_config=spalten_config, use_container_width=True)
    st.session_state[liste] = tab.to_dict("records")
    return st.session_state[liste]


def euro_spalte(titel, hilfe, fmt="%.0f €"):
    return st.column_config.NumberColumn(titel, help=hilfe, min_value=0.0, format=fmt)


def prozent_spalte(titel, hilfe):
    return st.column_config.NumberColumn(titel, help=hilfe, min_value=-10.0, max_value=20.0, format="%.1f %%")


def alter_spalte(titel, hilfe):
    return st.column_config.NumberColumn(titel, help=hilfe, min_value=40, max_value=100, step=1, format="%d")


st.markdown('<div class="tt-abschnitt">Einnahmen im Ruhestand</div>', unsafe_allow_html=True)
reiter = st.tabs(["Gesetzliche Rente", "Versicherungen", "Mieten", "Depots", "Altersvorsorgedepot"])

with reiter[0]:
    st.caption("Der Betrag steht in der Renteninformation als „Höhe Ihrer künftigen Regelaltersrente“, in heutigen "
               "Werten und brutto. Die Anpassung rechnet ihn bis zum Beginn und danach Jahr für Jahr hoch; die "
               "Renteninformation nennt dafür Beispiele mit 1 % und 2 %.")
    c = st.columns(3)
    gr_betrag = c[0].number_input("Monatliche Rente (€, brutto)", min_value=0.0, value=0.0, step=50.0,
                                  key="tt_re_gr_betrag")
    gr_beginn = c[1].number_input("Beginn mit Alter", min_value=50, max_value=80, value=67, step=1,
                                  key="tt_re_gr_beginn")
    gr_anpassung = c[2].number_input("Rentenanpassung (% p. a.)", min_value=0.0, max_value=6.0, value=2.0, step=0.25,
                                     key="tt_re_gr_anpassung")

with reiter[1]:
    st.caption("Eine Zeile je Vertrag, auch Betriebsrenten oder eine Witwenrente. Klassische Verträge: nur die "
               "garantierte Rente eintragen; steigt sie jedes Jahr um einen festen Betrag, diesen unter „Zuwachs“. "
               "Fondsgebundene: Wert heute, Beitrag, eine vorsichtige Rendite nach "
               "Kosten und den Rentenfaktor aus der Standmitteilung; die garantierte Rente gilt dann als "
               "Untergrenze. Bei „Kapital“ wird der Betrag ausgezahlt und bis zum Planungsalter entnommen.")
    versicherungen = editor("rente_versicherungen", {
        "Name": st.column_config.TextColumn("Vertrag", max_chars=40),
        "Auszahlung": st.column_config.SelectboxColumn("Auszahlung", options=rente.AUSZAHLUNG, default="Rente",
                                                       help="Rente: lebenslang. Kapital: Einmalzahlung, die bis "
                                                            "zum Planungsalter entnommen wird."),
        "Ab Alter": alter_spalte("Ab Alter", "Beginn der Auszahlung"),
        "Rente garantiert": euro_spalte("Rente garantiert (€/Monat)", "Garantierte Monatsrente laut Vertrag"),
        "Zuwachs": euro_spalte("Zuwachs bis Beginn (€ pro Jahr)", "Um wie viel Euro die garantierte Monatsrente jedes "
                                                                   "Jahr bis zum Beginn steigt, z. B. laut den letzten "
                                                                   "Standmitteilungen, weil weiter Beiträge fließen"),
        "Wert heute": euro_spalte("Wert heute (€)", "Vertragsguthaben bzw. Fondsguthaben laut Standmitteilung"),
        "Beitrag": euro_spalte("Beitrag (€/Monat)", "Monatlicher Beitrag bis zum Beginn"),
        "Rendite": prozent_spalte("Rendite bis Beginn (% p. a.)", "Erwartete Rendite pro Jahr nach Kosten, nicht die Summe über alle Jahre; lieber vorsichtig"),
        "Rentenfaktor": st.column_config.NumberColumn("Rentenfaktor", min_value=0.0, format="%.2f",
                                                      help="Monatsrente in Euro je 10.000 € Kapital, steht in der "
                                                           "Standmitteilung (oft garantiert)"),
        "Steigerung": prozent_spalte("Steigerung der Rente (% p. a.)", "Jährliche Erhöhung der Rente, z. B. aus "
                                                             "Überschüssen; ohne Angabe 0 %"),
        "Rendite danach": prozent_spalte("Rendite danach (% p. a.)", "Nur bei Kapital: Rendite pro Jahr während der Entnahme"),
    }, text=("Name", "Auszahlung"))

with reiter[2]:
    st.caption("Miete nach allen Kosten (Hausgeld, Rücklagen, Instandhaltung), vor Steuern. Leeres „Bis Alter“ "
               "heißt: dauerhaft.")
    mieten = editor("rente_mieten", {
        "Objekt": st.column_config.TextColumn("Objekt", max_chars=40),
        "Miete": euro_spalte("Miete netto (€/Monat)", "Was nach allen Kosten übrig bleibt"),
        "Steigerung": prozent_spalte("Steigerung (% p. a.)", "Mieterhöhung pro Jahr"),
        "Bis Alter": alter_spalte("Bis Alter", "Zum Beispiel, wenn ein Verkauf geplant ist"),
    }, text=("Objekt",))

with reiter[3]:
    st.caption("Depots, Tagesgeld und anderes Vermögen, aus dem entnommen werden soll. Bis zur Entnahme wird mit "
               "der ersten Rendite angespart, danach wird das Kapital bis zum Planungsalter aufgebraucht. Leeres "
               "„Entnahme ab“ heißt: ab Rentenbeginn.")
    depots = editor("rente_depots", {
        "Name": st.column_config.TextColumn("Depot", max_chars=40),
        "Wert heute": euro_spalte("Wert heute (€)", "Aktueller Depotwert"),
        "Sparrate": euro_spalte("Sparrate (€/Monat)", "Monatliche Sparrate bis zur Entnahme"),
        "Rendite": prozent_spalte("Rendite bis Entnahme (% p. a.)", "Erwartete Rendite pro Jahr nach Kosten, nicht die Summe über alle Jahre; lieber vorsichtig"),
        "Entnahme ab Alter": alter_spalte("Entnahme ab Alter", "Ohne Angabe: ab Rentenbeginn"),
        "Rendite danach": prozent_spalte("Rendite in der Entnahme (% p. a.)", "Pro Jahr; oft niedriger, weil vorsichtiger angelegt; "
                                                                    "ohne Angabe 2 %"),
    }, text=("Name",))

with reiter[4]:
    st.caption("Das geförderte Altersvorsorgedepot gibt es seit Januar 2027. Die Auszahlung beginnt zwischen 65 und "
               "70. Zu Beginn sind bis zu 30 % auf einmal möglich. Danach zahlt ein Auszahlplan mindestens bis 85 "
               "oder eine lebenslange Rente.")
    avd_aktiv = st.toggle("Altersvorsorgedepot einrechnen", value=False, key="tt_re_avd")
    if avd_aktiv:
        c = st.columns(4)
        avd_wert = c[0].number_input("Wert heute (€)", min_value=0.0, value=0.0, step=500.0, key="tt_re_avd_wert")
        avd_beitrag = c[1].number_input("Eigenbeitrag (€/Monat)", min_value=0.0, value=0.0, step=10.0,
                                        key="tt_re_avd_beitrag")
        avd_zulage = c[2].number_input("Zulagen (€/Jahr)", min_value=0.0, value=0.0, step=10.0, key="tt_re_avd_zulage",
                                       help="Staatliche Zulagen laut Anbieter, einmal im Jahr gutgeschrieben")
        avd_rendite = c[3].number_input("Rendite bis Beginn (% p. a.)", min_value=-5.0, max_value=15.0, value=4.0,
                                        step=0.25, key="tt_re_avd_rendite")
        c = st.columns(4)
        avd_beginn = c[0].number_input("Auszahlung ab Alter", min_value=60, max_value=75, value=67, step=1,
                                       key="tt_re_avd_beginn")
        avd_form = c[1].selectbox("Auszahlung als", ["Auszahlplan", "Lebenslange Rente"], key="tt_re_avd_form")
        if avd_form == "Auszahlplan":
            avd_danach = c[2].number_input("Rendite in der Auszahlung (% p. a.)", min_value=-5.0, max_value=15.0,
                                           value=3.0, step=0.25, key="tt_re_avd_danach")
            avd_faktor = 0.0
        else:
            avd_faktor = c[2].number_input("Rentenfaktor (€ je 10.000 €)", min_value=0.0, value=0.0, step=0.5,
                                           key="tt_re_avd_faktor")
            avd_danach = 0.0
        avd_einmal = c[3].number_input("Einmalauszahlung (%)", min_value=0.0, max_value=30.0, value=0.0, step=5.0,
                                       key="tt_re_avd_einmal")
        if not rente.AVD_BEGINN[0] <= avd_beginn <= rente.AVD_BEGINN[1]:
            st.warning("Die Auszahlung darf laut Gesetz erst mit 65 beginnen und muss spätestens mit 70 starten.",
                       icon=":material/warning:")
    else:
        avd_wert = avd_beitrag = avd_zulage = avd_rendite = avd_danach = avd_faktor = avd_einmal = 0.0
        avd_beginn, avd_form = 67, "Auszahlplan"

eingaben = {
    "alter": alter, "rentenbeginn": beginn, "inflation": inflation, "dynamik": dynamik,
    "gesetzlich": {"betrag": gr_betrag, "anpassung": gr_anpassung, "beginn": gr_beginn},
    "versicherungen": versicherungen, "mieten": mieten, "depots": depots,
    "avd": {"aktiv": avd_aktiv, "wert": avd_wert, "beitrag": avd_beitrag, "zulage": avd_zulage,
            "rendite": avd_rendite, "rendite_danach": avd_danach, "beginn": avd_beginn, "form": avd_form,
            "rentenfaktor": avd_faktor, "einmal": avd_einmal},
}
erg = rente.berechnen(eingaben, plan)
quellen = erg["quellen"]
if not quellen:
    st.info("Trag oben mindestens eine Einnahmequelle ein. Danach siehst du hier, was pro Monat zusammenkommt.")
    st.stop()

# ----------------------------------------------------------------------------
# Darstellung: Kaufkraft und Abzüge
# ----------------------------------------------------------------------------
real = anzeige == ANZEIGE[1]
netto = 1 - abzug / 100


def darstellen(tab: pd.DataFrame, abziehen: bool = True) -> pd.DataFrame:
    out = rente.kaufkraft(tab, alter, inflation) if real else tab.copy()
    return out * (netto if abziehen else 1)


def wert_bei(betrag: float, bei_alter: float, abziehen: bool = True) -> float:
    f = (1 + inflation / 100) ** max(0.0, bei_alter - alter) if real else 1.0
    return betrag / f * (netto if abziehen else 1)


VERRENTET = ("Versicherungen, die als Rente ausgezahlt werden, zählen nur bis zu ihrem Beginn zum Vermögen. Danach "
             "steckt das Kapital in der lebenslangen Rente und zählt beim Einkommen nach Alter mit.")
ein = darstellen(erg["einkommen"])
ver = darstellen(erg["vermoegen"], abziehen=False)
art_text = ("in heutiger Kaufkraft" if real else "in Euro des jeweiligen Jahres") + \
           (f", nach {zahl(abzug, 0)} % Abzügen" if abzug > 0 else ", brutto")

ab = int(max(beginn, alter))  # Bei schon laufender Rente zählt das heutige Alter
s0 = rente.summe_bei(erg, ab)
nach_plan = rente.summe_bei(erg, plan)
# Kapital zu Beginn der Auszahlungen: was entnommen wird (Depots, Kapital, Auszahlpläne) und was in eine lebenslange
# Rente übergeht (fondsgebundene Versicherungen, Leibrente aus dem Altersvorsorgedepot)
vermoegen_beginn = sum(wert_bei(q.kapital_beginn, q.beginn or beginn, False) for q in quellen if q.aus_vermoegen)
kapital_rente = sum(wert_bei(q.kapital_beginn, q.beginn or beginn, False) for q in quellen
                    if not q.aus_vermoegen and q.kapital_beginn > 0)
einmal = sum(wert_bei(q.einmal, q.beginn or beginn, False) for q in quellen if q.einmal > 0)

st.markdown('<div class="tt-abschnitt">Ergebnis</div>', unsafe_allow_html=True)
pdf_platz = st.container(key="re_pdf")  # wird am Ende gefüllt, wenn alle Zahlen für das PDF feststehen
kpis = [
    (f"Monatlich ab {ab}", eur(wert_bei(s0["gesamt"], ab)), art_text),
    ("davon Renten und Mieten", eur(wert_bei(s0["laufend"], ab)), "laufen unabhängig vom Planungsalter"),
    ("davon aus Vermögen", eur(wert_bei(s0["vermoegen"], ab)), f"Entnahmen, die bis {plan} reichen"),
    (f"Ab {plan} noch", eur(wert_bei(nach_plan["gesamt"], plan)),
     "wenn das Vermögen aufgebraucht ist" + ("" if real else ", in Euro von dann")),
    ("Kapital bei Auszahlungsbeginn", eur(vermoegen_beginn + kapital_rente),
     (f"{eur(vermoegen_beginn)} für Entnahmen, {eur(kapital_rente)} wird zur Rente" if kapital_rente > 0
      else "Depots, Kapital und Auszahlpläne") + (f", {eur(einmal)} auf einmal" if einmal > 0 else "")),
]
st.markdown(ui.kacheln_html(kpis), unsafe_allow_html=True)


def zeigen(fig):
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


# Einkommen nach Alter, gestapelt nach Kategorie
erste = min([beginn] + [q.beginn for q in quellen if q.kategorie != "Mieten" and q.beginn is not None])
kat = rente.nach_kategorie(ein, quellen)
kat = kat[kat.index >= int(erste)]
st.markdown(f"**Monatliches Einkommen nach Alter** ({art_text})")
fig = go.Figure()
for k in kat.columns:
    if kat[k].abs().sum() == 0:
        continue
    fig.add_trace(go.Bar(x=kat.index, y=kat[k], name=k, marker=dict(color=FARBEN[k], line=dict(color="#fff", width=1)),
                         hovertemplate=f"{k}: %{{y:,.0f}} €<extra></extra>"))
gesamt = kat.sum(axis=1)
fig.add_trace(go.Scatter(x=kat.index, y=gesamt, mode="markers", marker=dict(size=1, opacity=0), name="Gesamt",
                         showlegend=False, hovertemplate="Gesamt: %{y:,.0f} €<extra></extra>"))
if plan < rente.MAX_ALTER:
    fig.add_vline(x=plan - 0.5, line=dict(color=d.FARBEN["muted"], width=1, dash="dot"))
    rechts = plan < (kat.index[0] + rente.MAX_ALTER) / 2  # Beschriftung auf die Seite mit mehr Platz
    fig.add_annotation(x=plan - 0.5, y=float(gesamt.max()) * 1.04, text=f"Vermögen aufgebraucht ({plan})",
                       showarrow=False, xanchor="left" if rechts else "right", xshift=4 if rechts else -4,
                       font=dict(size=12, color=d.FARBEN["muted"]))
d.stil(fig, 380, x_titel="Alter", y_titel="€ pro Monat")
fig.update_layout(barmode="stack", bargap=0.18, showlegend=True, hovermode="x unified",
                  legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)), margin=dict(l=8, r=16, t=48, b=40),
                  yaxis=dict(tickformat=",.0f"),
                  xaxis=dict(dtick=5, range=[kat.index[0] - 0.6, rente.MAX_ALTER + 0.6]))
zeigen(fig)

c1, c2 = st.columns(2, gap="medium")
with c1:
    st.markdown(f"**Monatlich ab {ab}, je nachdem, bis wann das Vermögen reichen soll**")
    vergleich = sorted({p for p in (80, 85, 90, 95, 100, plan) if p > max(beginn, alter)})
    tab = rente.vergleich_planungsalter(eingaben, vergleich, ab)
    lauf = [wert_bei(v, ab) for v in tab["laufend"]]
    verm = [wert_bei(v, ab) for v in tab["vermoegen"]]
    namen = [f"<b>bis {p} (gewählt)</b>" if p == plan else f"bis {p}" for p in tab.index]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=namen, y=lauf, name="Renten und Mieten", marker=dict(color=LAUFEND),
                         hovertemplate="%{y:,.0f} €<extra>Renten und Mieten</extra>"))
    fig.add_trace(go.Bar(x=namen, y=verm, name="aus Vermögen", marker=dict(color=VERMOEGEN),
                         marker_line=dict(color="#fff", width=1),
                         text=[eur(a + b) for a, b in zip(lauf, verm)], textposition="outside", cliponaxis=False,
                         textfont=dict(size=12, color=d.FARBEN["text"]),
                         hovertemplate="%{y:,.0f} €<extra>aus Vermögen</extra>"))
    d.stil(fig, 330, y_titel="€ pro Monat")
    fig.update_layout(barmode="stack", bargap=0.35, showlegend=True, barcornerradius=4,
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)), margin=dict(l=8, r=16, t=48, b=36),
                      yaxis=dict(tickformat=",.0f"))
    zeigen(fig)
with c2:
    st.markdown("**Vermögen im Zeitverlauf**" + (" (heutige Kaufkraft)" if real else ""))
    vk = rente.nach_kategorie(ver, quellen)
    fig = go.Figure()
    for k in vk.columns:
        if vk[k].abs().sum() == 0:
            continue
        fig.add_trace(go.Scatter(x=vk.index, y=vk[k], name=k, mode="lines", stackgroup="v",
                                 line=dict(color=FARBEN[k], width=1.5),
                                 hovertemplate=f"{k}: %{{y:,.0f}} €<extra></extra>"))
    if beginn > alter:
        fig.add_vline(x=beginn, line=dict(color=d.FARBEN["muted"], width=1, dash="dot"))
    d.stil(fig, 330, x_titel="Alter", y_titel="€")
    fig.update_layout(showlegend=True, hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0,
                                                                         font=dict(size=12)),
                      margin=dict(l=8, r=16, t=48, b=40), yaxis=dict(tickformat=",.0f"))
    zeigen(fig)
    if kapital_rente > 0:
        st.caption(VERRENTET)

# Spielraum bei den Renditen
st.markdown("**Was passiert, wenn die Renditen anders kommen?**")
spielraum = []
for plus, name in ((-1.0, "1 Prozentpunkt weniger"), (0.0, "wie eingegeben"), (1.0, "1 Prozentpunkt mehr")):
    e2 = rente.berechnen(eingaben, plan, rendite_plus=plus)
    s = rente.summe_bei(e2, ab)
    kap = sum(wert_bei(q.kapital_beginn, q.beginn or beginn, False) for q in e2["quellen"]
              if q.aus_vermoegen or q.kapital_beginn > 0)
    spielraum.append([name, eur(kap), eur(wert_bei(s["gesamt"], ab)), eur(wert_bei(s["vermoegen"], ab))])
SPIELRAUM_KOPF = ["Renditen", "Kapital bei Beginn", f"Monatlich ab {ab}", "davon aus Vermögen"]
SPIELRAUM_FUSS = ("Gilt für alle Renditen: Depots, fondsgebundene Versicherungen und Altersvorsorgedepot, in der "
                  "Anspar- und der Entnahmephase. Kapital bei Beginn schließt fondsgebundene Versicherungen vor der "
                  "Verrentung ein.")
st.markdown(ui.tabelle_html(SPIELRAUM_KOPF, [[(x, "") for x in z] for z in spielraum], fuss=SPIELRAUM_FUSS),
            unsafe_allow_html=True)

# Übersicht je Quelle
st.markdown("**Alle Quellen im Überblick**")
zeilen, pdf_quellen = [], []
for q in sorted(quellen, key=lambda q: (rente.KATEGORIEN.index(q.kategorie), q.beginn or 0)):
    start = q.beginn if q.beginn is not None else alter
    erste_z = erg["einkommen"][q.name]
    erste_z = erste_z[erste_z > 0]
    monatlich = wert_bei(float(erste_z.iloc[0]), float(erste_z.index[0])) if len(erste_z) else 0.0
    dauer = "lebenslang" if q.lebenslang else (f"bis {int(q.ende)}" if q.ende else "–")
    kapital_text = eur(wert_bei(q.kapital_beginn, start, False)) if q.kapital_beginn > 0 else "–"
    zeilen.append([(q.name, "", q.kategorie), (f"ab {int(start)}", ""), (dauer, ""), (kapital_text, ""),
                   (eur(monatlich), ""), (q.hinweis or "", "")])
    pdf_quellen.append([[q.name, q.kategorie], f"ab {int(start)}", dauer, kapital_text, eur(monatlich),
                        q.hinweis or ""])
st.markdown(ui.tabelle_html(["Quelle", "Beginn", "Dauer", "Kapital bei Beginn", "Monatlich zu Beginn", "Hinweis"],
                            zeilen, fuss=f"Beträge {art_text}."), unsafe_allow_html=True)

METHODE = [
    "Ansparen: Wert heute plus monatliche Beiträge, monatlich verzinst mit der Rendite bis Beginn. Zulagen zum "
    "Altersvorsorgedepot kommen einmal im Jahr dazu.",
    "Verrentung: Kapital geteilt durch 10.000 mal Rentenfaktor. Bei Versicherungen zählt mindestens die garantierte "
    "Rente.",
    "Entnahme aus Vermögen: So viel, dass das Kapital genau bis zum Planungsalter reicht. Das Restkapital bleibt bis "
    "dahin angelegt und bringt die Rendite in der Entnahme. Beim Altersvorsorgedepot läuft der Auszahlplan "
    "mindestens bis 85, wie es das Gesetz verlangt.",
    "Gesetzliche Rente: Betrag aus der Renteninformation, bis zum Beginn und danach jährlich mit der "
    "Rentenanpassung erhöht.",
    "Heutige Kaufkraft: Alle Beträge werden mit der Inflation auf heute zurückgerechnet.",
    "Steuern und Krankenversicherung sind nur als Pauschale berücksichtigt. Wie viel tatsächlich abgeht, hängt vom "
    "gesamten Einkommen, dem Jahr des Rentenbeginns und der Art der Krankenversicherung ab.",
]
with st.expander("So rechnet der Rentenrechner"):
    st.markdown("\n".join(f"- {m}" for m in METHODE) + "\n\nEine Modellrechnung mit deinen Annahmen, keine Renten- "
                "oder Anlageberatung.")

# ----------------------------------------------------------------------------
# PDF zum Herunterladen (oben im Ergebnis eingeblendet)
# ----------------------------------------------------------------------------
def prozent(x) -> str:
    return f"{zahl(x, 1)} %"


renditen_zeilen = []
for q in sorted(quellen, key=lambda q: (rente.KATEGORIEN.index(q.kategorie), q.beginn or 0)):
    if q.rendite_bis is None and q.rendite_nach is None and q.faktor is None:
        continue
    if q.rendite_nach is not None:
        danach = f"{prozent(q.rendite_nach)} in der Entnahme"
    elif q.faktor is not None:
        faktor_text = f"{q.faktor:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        danach = f"verrentet, Rentenfaktor {faktor_text}"
    else:
        danach = "–"
    renditen_zeilen.append([[q.name, q.kategorie], prozent(q.rendite_bis) if q.rendite_bis is not None else "–",
                            danach])

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember"]


@st.cache_data(show_spinner=False, max_entries=20)
def pdf_bytes(daten_json: str) -> bytes:
    return rente_pdf.pdf_erstellen(json.loads(daten_json))


with pdf_platz:
    c = st.columns([2.2, 1.3, 2.5], vertical_alignment="bottom")
    name = c[0].text_input("Name im Dokument (optional)", max_chars=40, key="tt_re_pdf_name",
                           placeholder="z. B. Maria Muster")
    heute = date.today()
    summe_text = (f"Mit Rentenbeginn mit {ab} kommen voraussichtlich <b>{eur(wert_bei(s0['gesamt'], ab))}</b> im "
                  f"Monat zusammen ({art_text}). {eur(wert_bei(s0['laufend'], ab))} davon zahlen Renten und Mieten "
                  f"unabhängig davon, wie alt man wird. {eur(wert_bei(s0['vermoegen'], ab))} kommen aus dem "
                  f"Vermögen, das so bis zum Alter {plan} reicht.")
    if plan < rente.MAX_ALTER:
        summe_text += f" Danach bleiben {eur(wert_bei(nach_plan['gesamt'], plan))} im Monat."
    bericht = {
        "titel_name": (name or "").strip(),
        "stand": f"{heute.day}. {MONATE[heute.month - 1]} {heute.year}",
        "art_text": art_text,
        "kpis": kpis,
        "zusammenfassung": summe_text,
        "einkommen": {"alter": [int(a) for a in kat.index],
                      "serien": [(k, FARBEN[k], [float(x) for x in kat[k]]) for k in kat.columns
                                 if kat[k].abs().sum() > 0],
                      "marke": int(plan) if plan < rente.MAX_ALTER else None,
                      "marke_text": f"Vermögen aufgebraucht ({plan})"},
        "vergleich": {"titel": f"Monatlich ab {ab}", "namen": [f"bis {p}" for p in tab.index],
                      "laufend": [float(x) for x in lauf], "vermoegen": [float(x) for x in verm],
                      "farben": [LAUFEND, VERMOEGEN],
                      "legende": [("Renten und Mieten", LAUFEND), ("aus Vermögen", VERMOEGEN)],
                      "gewaehlt": list(tab.index).index(plan) if plan in tab.index else None},
        "vermoegen": {"alter": [int(a) for a in vk.index],
                      "serien": [(k, FARBEN[k], [float(x) for x in vk[k]]) for k in vk.columns
                                 if vk[k].abs().sum() > 0],
                      "marke": int(beginn) if beginn > alter else None, "marke_text": f"Rentenbeginn ({beginn})",
                      "untertitel": "Euro, heutige Kaufkraft" if real else "Euro des jeweiligen Jahres",
                      "hinweis": VERRENTET if kapital_rente > 0 else ""},
        "quellen": pdf_quellen,
        "spielraum_kopf": SPIELRAUM_KOPF, "spielraum": spielraum, "spielraum_fuss": SPIELRAUM_FUSS,
        "annahmen": [
            ("Alter heute", f"{alter} Jahre"), ("Rentenbeginn", f"mit {beginn}"),
            ("Vermögen soll reichen bis", f"Alter {plan}"), ("Inflation", f"{zahl(inflation, 2)} % pro Jahr"),
            ("Rentenanpassung", f"{zahl(gr_anpassung, 2)} % pro Jahr"),
            ("Entnahmen aus Vermögen", "steigen mit der Inflation" if dynamik else "gleich hoch in Euro"),
            ("Steuern und Krankenkasse", f"pauschal {zahl(abzug, 0)} % abgezogen" if abzug > 0 else "nicht abgezogen"),
            ("Darstellung", anzeige),
        ],
        "renditen": renditen_zeilen,
        "methode": METHODE,
        "fuss": "Modellrechnung mit den eingegebenen Annahmen, keine Renten- oder Anlageberatung.",
    }
    try:
        datei = pdf_bytes(json.dumps(bericht, ensure_ascii=False, default=str))
        sauber = re.sub(r"[^\w .-]", "", bericht["titel_name"]).strip()
        c[1].download_button("Als PDF herunterladen", data=datei, mime="application/pdf",
                             file_name=f"Rentenübersicht {sauber + ' ' if sauber else ''}{heute:%Y-%m-%d}.pdf",
                             icon=":material/picture_as_pdf:", type="primary", key="tb_re_pdf",
                             use_container_width=True)
        c[2].caption("Kennzahlen, Grafiken, alle Quellen, Renditeannahmen und Rechenweg auf A4.")
    except Exception as fehler:  # Das PDF darf die Seite nie blockieren
        c[1].caption(f"PDF gerade nicht möglich ({type(fehler).__name__}).")
