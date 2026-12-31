"""Seite Anleihen (Märkte): Renditen von Staatsanleihen, Zinskurven, Spreads, Realzinsen, Leitzinsen und Anleihen-ETFs.
Aufbau nach dem Vorbild der Seite „Rates & Bonds“ von Bloomberg, mit frei nutzbaren Daten offizieller Stellen."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st

from bewertung.design import FARBEN, zahl
from terminal import anleihen_markt as am
from terminal import daten, markt, ui, zins_grafik, zinsdaten

st.markdown(ui.kopf_html("Anleihen", "Renditen von Staatsanleihen, Zinskurven, Spreads, Realzinsen und Leitzinsen. "
                                     "Offizielle Daten von Notenbanken und Finanzministerien, dazu Kurse großer "
                                     "Anleihen-ETFs."), unsafe_allow_html=True)

NBSP = "\u00a0"
US_KURVE = {"DGS1MO": "1M", "DGS3MO": "3M", "DGS6MO": "6M", "DGS1": "1Y", "DGS2": "2Y", "DGS3": "3Y", "DGS5": "5Y",
            "DGS7": "7Y", "DGS10": "10Y", "DGS20": "20Y", "DGS30": "30Y"}
FRED_SONST = ["T10Y2Y", "T10Y3M", "DFII5", "DFII10", "DFII30", "T5YIE", "T10YIE", "T5YIFR", "SOFR", "DFF",
              "DFEDTARU", "DTB3", "IRLTLT01GBM156N"]
ETF_USA = [("SHY", "US-Staatsanleihen 1–3 Jahre"), ("IEF", "US-Staatsanleihen 7–10 Jahre"),
           ("TLT", "US-Staatsanleihen über 20 Jahre"), ("TIP", "US-Inflationsanleihen (TIPS)"),
           ("LQD", "US-Unternehmen, Investment Grade"), ("HYG", "US-Unternehmen, High Yield"),
           ("EMB", "Schwellenländer-Staatsanleihen in USD")]
ETF_EURO = [("EUNH.DE", "Euro-Staatsanleihen"), ("IBCI.DE", "Euro-Inflationsanleihen"),
            ("EUN5.DE", "Euro-Unternehmen, Investment Grade"), ("EUNW.DE", "Euro-Unternehmen, High Yield")]
EZB_DFR = ("FM", "B.U2.EUR.4F.KR.DFR.LEV")

with st.spinner("Lade Anleihedaten …"):
    with ThreadPoolExecutor(max_workers=8) as pool:
        auftraege = {
            "de": pool.submit(zinsdaten.bund_kurve), "jp": pool.submit(zinsdaten.japan),
            "gb": pool.submit(zinsdaten.grossbritannien), "eu10": pool.submit(zinsdaten.euro_10j),
            "estr": pool.submit(zinsdaten.estr), "cb": pool.submit(zinsdaten.leitzinsen),
            "aaa": pool.submit(daten.ezb_kurve), "dfr": pool.submit(daten.ezb_reihe, *EZB_DFR),
            "etf": pool.submit(daten.kurse, [t for t, _ in ETF_USA + ETF_EURO], "1y"),
            "fred": pool.submit(daten.fred_mehrere, list(US_KURVE) + FRED_SONST),
        }
        erg = {k: f.result() for k, f in auftraege.items()}

fred = erg["fred"]
us = pd.DataFrame({lz: fred[c] for c, lz in US_KURVE.items() if len(fred[c])})
us = us[us.index >= pd.Timestamp.today() - pd.DateOffset(years=11)] if len(us) else us
de, jp, gb, aaa = erg["de"], erg["jp"], erg["gb"], erg["aaa"]
gb_monatlich = gb.empty and len(fred["IRLTLT01GBM156N"]) > 0
if gb_monatlich:  # Ausweichweg: Monatswert der OECD über FRED
    gb = pd.DataFrame({"10Y": fred["IRLTLT01GBM156N"]})
eu10 = erg["eu10"]


def spalte(tab: pd.DataFrame, lz: str) -> pd.Series:
    return am.bereinigt(tab[lz]) if isinstance(tab, pd.DataFrame) and lz in tab.columns else pd.Series(dtype=float)


def bp_text(wert) -> str:
    if wert is None or wert != wert:
        return "–"
    return f"{'+' if wert > 0 else ''}{zahl(wert * 100, 0)}{NBSP}Bp"


def kachel_zins(label: str, s: pd.Series, einheit: str = "%", monatlich: bool = False, bp: bool = False):
    s = am.bereinigt(s)
    if s.empty:
        return (label, "–", "Daten gerade nicht verfügbar")
    wert = f"{zahl(s.iloc[-1] * 100, 0)}{NBSP}Bp" if bp else f"{zahl(s.iloc[-1], 2)} {einheit}"
    t = s.index[-1]
    stand = f"Stand {am_monat(t)}" if monatlich else f"Stand {t:%d.%m.%Y}"
    vorjahr = am.zum_stichtag(s, t - pd.DateOffset(years=1))
    if vorjahr is not None and s.index[0] <= t - pd.DateOffset(years=1) + pd.Timedelta(days=10):
        stand += f", 1 Jahr {bp_text(s.iloc[-1] - vorjahr)}"
    return (label, wert, stand)


def am_monat(t) -> str:
    return f"{am.MONATE[t.month - 1]} {t.year}"


def zeigen(fig, titel: str = "", leer: str = ""):
    if titel:
        st.markdown(f"**{titel}**")
    if fig is None:
        st.info(f"{leer or titel}: Daten gerade nicht verfügbar.")
    else:
        st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


bund_it = am.differenz(spalte(eu10, "IT"), spalte(eu10, "DE"), monatlich=True)
de_steil = am.differenz(spalte(de, "10Y"), spalte(de, "2Y"))

st.markdown(ui.kacheln_html([
    kachel_zins("USA 10 Jahre", spalte(us, "10Y")),
    kachel_zins("Deutschland 10 Jahre", spalte(de, "10Y")),
    kachel_zins("Großbritannien 10 Jahre", spalte(gb, "10Y"), monatlich=gb_monatlich),
    kachel_zins("Japan 10 Jahre", spalte(jp, "10Y")),
    kachel_zins("Italien minus Deutschland, 10 J.", bund_it, monatlich=True, bp=True),
    kachel_zins("USA 10 J. minus 2 J.", fred["T10Y2Y"], bp=True),
    kachel_zins("Deutschland 10 J. minus 2 J.", de_steil, bp=True),
]), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Renditen von Staatsanleihen
# ----------------------------------------------------------------------------
st.subheader("Staatsanleihen")
st.caption("Rendite bis Fälligkeit in Prozent; Veränderungen in Basispunkten (100 Bp = 1 Prozentpunkt). Die Quellen "
           "melden mit unterschiedlicher Verzögerung, deshalb steht unter jeder Laufzeit der Stand.")
LAENDER = [
    ("USA", us, ["3M", "2Y", "5Y", "10Y", "30Y"], "US Treasuries, Constant Maturity (FRED)"),
    ("Deutschland", de, ["2Y", "5Y", "10Y", "30Y"], "Bundeswertpapiere, Zinsstruktur der Deutschen Bundesbank"),
    ("Euroraum AAA", aaa, ["2Y", "5Y", "10Y", "30Y"], "Staatsanleihen aller Euroländer mit AAA-Rating (EZB)"),
    ("Großbritannien", gb, ["5Y", "10Y", "20Y"] if not gb_monatlich else ["10Y"],
     "Gilts, Nullkupon-Renditen der Bank of England" if not gb_monatlich else "Gilts 10 Jahre, Monatswert (OECD)"),
    ("Japan", jp, ["2Y", "5Y", "10Y", "30Y"], "JGBs, Finanzministerium Japan"),
]
c1, c2 = st.columns(2, gap="medium")
for i, (land, tab, lz, quelle) in enumerate(LAENDER):
    with (c1 if i % 2 == 0 else c2):
        if tab is None or tab.empty:
            st.markdown(ui.tabelle_html([land], [[("Daten gerade nicht verfügbar", "null")]], fuss=quelle),
                        unsafe_allow_html=True)
            continue
        monatlich = land == "Großbritannien" and gb_monatlich
        st.markdown(ui.kurstabelle_html(land, am.zeilen(tab, lz, monatlich), wert_titel="Rendite", fuss=quelle,
                                        zins_spalten=True), unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Zinskurven
# ----------------------------------------------------------------------------
st.subheader("Zinskurven")
KURVEN = {"Deutschland": de, "USA": us, "Euroraum AAA": aaa, "Großbritannien": gb if not gb_monatlich else pd.DataFrame(),
          "Japan": jp}
verfuegbar = [k for k, t in KURVEN.items() if t is not None and not t.empty and t.shape[1] >= 3]
c1, c2 = st.columns(2, gap="medium")
with c1:
    st.markdown("**Kurve heute, vor einem Monat und vor einem Jahr**")
    if verfuegbar:
        land = st.segmented_control("Land", verfuegbar, default=verfuegbar[0], key="tt_anm_land",
                                    label_visibility="collapsed") or verfuegbar[0]
        tab = KURVEN[land]
        stile = {"heute": (am.FARBEN.get(land, FARBEN["ink"]), "solid"), "vor einem Monat": ("#5D6878", "dot"),
                 "vor einem Jahr": (am.VERGLEICH_GRAU, "dash")}
        liste = [(f"{name} ({tag:%d.%m.%Y})", am.kurve(tab, tag), *stile[name])
                 for name, tag in reversed(am.kurven_stichtage(tab))]
        zeigen(zins_grafik.kurven(liste), leer=f"Zinskurve {land}")
    else:
        st.info("Zinskurven: Daten gerade nicht verfügbar.")
with c2:
    st.markdown("**Länder im Vergleich, heute**")
    liste = []
    for land in verfuegbar:
        tab = KURVEN[land]
        tag = am.letzter_tag(tab)
        liste.append((land, am.kurve(tab, tag), am.FARBEN.get(land, FARBEN["ink"]), "solid"))
    zeigen(zins_grafik.kurven(liste), leer="Zinskurven")

# ----------------------------------------------------------------------------
# Spreads
# ----------------------------------------------------------------------------
st.subheader("Spreads")
st.caption("Renditeabstände in Basispunkten. Gegenüber Bundesanleihen zeigt der Abstand, wie viel mehr Zins Anleger "
           "von einem Euroland verlangen; die Steilheit (10 minus 2 Jahre) zeigt die Form der Zinskurve, negative "
           "Werte heißen inverse Kurve.")
c1, c2 = st.columns(2, gap="medium")
with c1:
    namen, jetzt, vorjahr = [], [], []
    stand = None
    for kz, name in zinsdaten.EURO_LAENDER.items():
        if kz == "DE":
            continue
        s = am.differenz(spalte(eu10, kz), spalte(eu10, "DE"), monatlich=True) * 100
        if s.empty:
            continue
        namen.append(name)
        jetzt.append(float(s.iloc[-1]))
        alt = am.zum_stichtag(s, s.index[-1] - pd.DateOffset(years=1))
        vorjahr.append(alt if alt is not None else float("nan"))
        stand = s.index[-1] if stand is None else max(stand, s.index[-1])
    if namen:
        ordnung = sorted(range(len(namen)), key=lambda i: -jetzt[i])
        namen, jetzt, vorjahr = ([x[i] for i in ordnung] for x in (namen, jetzt, vorjahr))
    titel = "Abstand zu Bundesanleihen, 10 Jahre" + (f" ({am_monat(stand)})" if stand is not None else "")
    zeigen(zins_grafik.balken(namen, jetzt, "Basispunkte", am.SERIEN[0], vergleich=vorjahr,
                              vergleich_name="vor einem Jahr", name="aktuell", einheit="Bp", horizontal=True,
                              hoehe=380), titel, "Abstand zu Bundesanleihen")
with c2:
    reihen = [(name, am.differenz(spalte(eu10, kz), spalte(eu10, "DE"), monatlich=True) * 100,
               am.FARBEN[name]) for kz, name in (("IT", "Italien"), ("FR", "Frankreich"), ("ES", "Spanien"),
                                                 ("GR", "Griechenland"))]
    zeigen(zins_grafik.linien(reihen, "Basispunkte", start=pd.Timestamp.today() - pd.DateOffset(years=10),
                              stellen=0, einheit="Bp", hoehe=380, null_linie=True),
           "Abstand zu Bundesanleihen seit zehn Jahren", "Abstand zu Bundesanleihen")
c1, c2 = st.columns(2, gap="medium")
zehn_jahre = pd.Timestamp.today() - pd.DateOffset(years=10)
with c1:
    zeigen(zins_grafik.linien([("USA", fred["T10Y2Y"] * 100, am.FARBEN["USA"]),
                               ("Deutschland", de_steil * 100, am.FARBEN["Deutschland"])],
                              "Basispunkte", start=zehn_jahre, stellen=0, einheit="Bp", null_linie=True),
           "Steilheit der Zinskurve: 10 Jahre minus 2 Jahre", "Steilheit")
with c2:
    zeigen(zins_grafik.linien([("USA minus Deutschland", am.differenz(spalte(us, "10Y"), spalte(de, "10Y")) * 100,
                                am.SERIEN[0])], "Basispunkte", start=zehn_jahre, stellen=0, einheit="Bp"),
           "Transatlantischer Abstand: USA minus Deutschland, 10 Jahre", "Transatlantischer Abstand")

# ----------------------------------------------------------------------------
# Inflation und Realzinsen
# ----------------------------------------------------------------------------
st.subheader("Inflationserwartung und Realzinsen (USA)")
st.caption("Realzins: Rendite inflationsgeschützter Staatsanleihen (TIPS). Breakeven: Abstand zwischen normaler und "
           "inflationsgeschützter Rendite, also die vom Markt eingepreiste Inflation. Für den Euroraum gibt es diese "
           "Marktdaten nicht frei.")
st.markdown(ui.kacheln_html([
    kachel_zins("Realzins 5 Jahre", fred["DFII5"]), kachel_zins("Realzins 10 Jahre", fred["DFII10"]),
    kachel_zins("Realzins 30 Jahre", fred["DFII30"]), kachel_zins("Breakeven-Inflation 5 Jahre", fred["T5YIE"]),
    kachel_zins("Breakeven-Inflation 10 Jahre", fred["T10YIE"]),
    kachel_zins("Erwartete Inflation in 5 Jahren für 5 Jahre", fred["T5YIFR"]),
]), unsafe_allow_html=True)
zeigen(zins_grafik.linien([("Nominal 10 J.", spalte(us, "10Y"), am.SERIEN[0]),
                           ("Real 10 J.", fred["DFII10"], am.SERIEN[2]),
                           ("Breakeven 10 J.", fred["T10YIE"], am.SERIEN[1])],
                          "%", start=zehn_jahre, stellen=2, einheit="%", null_linie=True, hoehe=320),
       "Zehnjährige US-Rendite: nominal, real und Inflationsausgleich", "Realzinsen")

# ----------------------------------------------------------------------------
# Leitzinsen und Geldmarkt
# ----------------------------------------------------------------------------
st.subheader("Leitzinsen und Geldmarkt")
cb = erg["cb"]
if cb is None or cb.empty:  # Ausweichweg ohne BIS: Fed (Obergrenze) und EZB-Einlagesatz
    cb = pd.DataFrame({"US": fred["DFEDTARU"], "XM": erg["dfr"]}).ffill()
zeilen = am.leitzins_zeilen(cb, zinsdaten.NOTENBANKEN)
c1, c2 = st.columns([5, 6], gap="medium")
with c1:
    if zeilen:
        st.markdown(ui.tabelle_html(
            ["Notenbank", "Leitzins", "Letzte Änderung", "1 Jahr"],
            [[(z["name"], ""),
              (f"{zahl(z['satz'], 2)} %", "", f"Stand {am.MONATE[z['stand'].month - 1]} {z['stand'].year}"
               if z["stand"] < pd.Timestamp.today() - pd.Timedelta(days=20) else ""),
              ((bp_text(z["schritt"]) if z["schritt"] is not None else "–"), ui.richtung(z["schritt"]),
               f"{z['seit']:%d.%m.%Y}" if z["seit"] is not None else ""),
              (bp_text(z["jahr"]), ui.richtung(z["jahr"]))] for z in zeilen],
            fuss="Fed: Obergrenze des Zielbands; EZB: Einlagesatz. Quelle: BIS; antwortet sie nicht, direkt die "
                 "Notenbanken. Japan dann abgeleitet aus dem Basiskreditzins der BoJ (seit März 2024 "
                 "0,25 Prozentpunkte über dem Ziel für Tagesgeld)."),
            unsafe_allow_html=True)
    else:
        st.info("Leitzinsen: Daten gerade nicht verfügbar.")
with c2:
    st.markdown(ui.kacheln_html([
        kachel_zins("€STR (Tagesgeld Euro)", erg["estr"]),
        kachel_zins("SOFR (Tagesgeld USD)", fred["SOFR"]),
        kachel_zins("Fed Funds effektiv", fred["DFF"]),
        kachel_zins("US-Schatzwechsel 3 Monate", fred["DTB3"]),
    ]), unsafe_allow_html=True)
    namen_kurz = {"US": "Fed", "XM": "EZB", "GB": "BoE", "JP": "BoJ", "CH": "SNB"}
    farben = {"US": am.FARBEN["USA"], "XM": am.FARBEN["Deutschland"], "GB": am.FARBEN["Großbritannien"],
              "JP": am.FARBEN["Japan"], "CH": am.SERIEN[4]}
    reihen = [(namen_kurz[k], am.bereinigt(cb[k]), farben[k]) for k in namen_kurz if k in cb.columns]
    zeigen(zins_grafik.linien(reihen, "%", start=zehn_jahre, treppe=True, stellen=2, einheit="%", hoehe=300,
                              null_linie=True), "Leitzinsen seit zehn Jahren", "Leitzinsen")

# ----------------------------------------------------------------------------
# Anleihen-ETFs
# ----------------------------------------------------------------------------
st.subheader("Anleihen-ETFs")
st.caption("Kurse in Handelswährung, ohne Ausschüttungen. Sie zeigen, wie sich Zinsänderungen auf den Wert von "
           "Anleihen auswirken: steigende Renditen drücken die Kurse, vor allem bei langen Laufzeiten.")
kurse = erg["etf"]
c1, c2 = st.columns(2, gap="medium")
for spalte_ui, titel, liste in ((c1, "USA (USD)", ETF_USA), (c2, "Euro (EUR, Xetra)", ETF_EURO)):
    gruppe = [z for z in markt.tabelle(kurse, [(t, n, "index") for t, n in liste]) if z.kurs is not None]
    with spalte_ui:
        if gruppe:
            st.markdown(ui.kurstabelle_html(titel, gruppe), unsafe_allow_html=True)
        else:
            st.info(f"Anleihen-ETFs {titel}: Kurse gerade nicht verfügbar.")

st.page_link("seiten/anleihen.py", label="Eine einzelne Anleihe durchrechnen: Anleihenrechner",
             icon=":material/calculate:")


def stand_text(obj) -> str:
    index = getattr(obj, "index", None)
    if obj is None or len(obj) == 0 or not isinstance(index, pd.DatetimeIndex):
        return ""
    return f"Stand {index.max():%d.%m.%Y}"


with st.expander("Status der Datenquellen"):
    fred_leer = [c for c, s in fred.items() if len(s) == 0]
    status = [
        ("FRED (USA, TIPS, Geldmarkt)", "–" if not fred_leer else f"fehlt: {', '.join(fred_leer)}",
         stand_text(spalte(us, "10Y"))),
        ("Deutsche Bundesbank", zinsdaten.FEHLER.get("Bundesbank", ""), stand_text(de)),
        ("EZB (AAA-Kurve)", "" if len(aaa) else "nicht erreichbar", stand_text(aaa)),
        ("EZB (Langfristzinsen je Land)", zinsdaten.FEHLER.get("EZB (Langfristzinsen)", ""), stand_text(eu10)),
        ("EZB (€STR)", zinsdaten.FEHLER.get("EZB (€STR)", ""), stand_text(erg["estr"])),
        ("Bank of England", zinsdaten.FEHLER.get("Bank of England", ""), stand_text(erg["gb"])),
        ("Finanzministerium Japan", zinsdaten.FEHLER.get("Finanzministerium Japan", ""), stand_text(jp)),
        ("BIS (Leitzinsen)", zinsdaten.FEHLER.get("BIS (Leitzinsen)", ""), stand_text(erg["cb"])),
        *[(f"Leitzins direkt: {zinsdaten.NOTENBANKEN[k]}", zinsdaten.FEHLER.get(f"Leitzins {k}", ""),
           stand_text(am.bereinigt(erg["cb"][k])) if k in getattr(erg["cb"], "columns", []) else "")
          for k in ("US", "XM", "GB", "JP", "CH", "CA") if zinsdaten.FEHLER.get("BIS (Leitzinsen)")],
        ("Yahoo Finance (ETFs)", "" if len(kurse) else "nicht erreichbar", stand_text(kurse)),
    ]
    st.markdown(ui.tabelle_html(["Quelle", "Stand", "Hinweis"],
                                [[(q, ""), (stand or "keine Daten", "" if stand else "minus"),
                                  ("ok" if stand and hinweis in ("", "–") else hinweis or "keine Daten", "")]
                                 for q, hinweis, stand in status]), unsafe_allow_html=True)
st.caption("Quellen: Federal Reserve Bank of St. Louis (FRED, inklusive ICE- und Moody's-Daten), Deutsche Bundesbank, "
           "Europäische Zentralbank, Bank of England, Finanzministerium Japan, Bank für Internationalen "
           "Zahlungsausgleich (BIS); ETF-Kurse von Yahoo Finance, nur für den privaten Gebrauch. Keine Anlageberatung.")
