"""Bereiche der Aktienanalyse (Überblick, Aktienkurs, Financials …) als Streamlit-Ausgabe.

Jeder Bereich holt sich nur die Daten, die er braucht (zwischengespeichert in terminal.aktie_daten). Fehlt bei Yahoo
etwas, steht dort ein Hinweis; ein Fehler in einem Teil bricht nie die ganze Seite ab (``sicher``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from functools import cached_property
from typing import Callable, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from bewertung import design as d
from bewertung.daten import BETA_INDEX
from bewertung.design import zahl
from terminal import aktie_daten as ad
from terminal import aktie_kennzahlen as k
from terminal import aktie_ui as u
from terminal import daten as td
from terminal import ui

BEREICHE = ["Überblick", "Aktienkurs", "Financials", "Geschäftsmodell", "Bewertung", "Peers", "Vergleich", "Dividende",
            "Prognose", "Ergebnisse", "Berichte", "Aktionärsstruktur", "Trading", "Handelsplätze", "Kredit", "Risiko",
            "Management"]

INDEX_NAMEN = {"^GSPC": "S&P 500", "^STOXX50E": "Euro Stoxx 50", "^GDAXI": "DAX", "^FTSE": "FTSE 100", "^SSMI": "SMI",
               "^OMXC25": "OMX Kopenhagen 25", "^OMX": "OMX Stockholm 30", "^N225": "Nikkei 225", "^HSI": "Hang Seng",
               "^GSPTSE": "S&P/TSX", "^AXJO": "S&P/ASX 200", "^FCHI": "CAC 40", "^AEX": "AEX", "^IBEX": "IBEX 35",
               "FTSEMIB.MI": "FTSE MIB", "^NDX": "Nasdaq 100"}
BOERSEN = {"NMS": "Nasdaq", "NGM": "Nasdaq", "NCM": "Nasdaq", "NYQ": "NYSE", "ASE": "NYSE American",
           "PCX": "NYSE Arca", "GER": "Xetra", "FRA": "Frankfurt", "STU": "Stuttgart", "MUN": "München", "BER": "Berlin",
           "DUS": "Düsseldorf", "HAM": "Hamburg", "HAN": "Hannover", "LSE": "London", "IOB": "London", "PAR": "Paris",
           "AMS": "Amsterdam", "BRU": "Brüssel", "LIS": "Lissabon", "MIL": "Mailand", "MCE": "Madrid", "EBS": "SIX Swiss",
           "VTX": "SIX Swiss", "CPH": "Kopenhagen", "STO": "Stockholm", "OSL": "Oslo", "HEL": "Helsinki", "VIE": "Wien",
           "JPX": "Tokio", "TYO": "Tokio", "HKG": "Hongkong", "TOR": "Toronto", "ASX": "Sydney", "KSC": "Seoul",
           "TAI": "Taiwan", "NSI": "Indien (NSE)", "BSE": "Indien (BSE)", "SAO": "São Paulo"}
LAENDER_INDEX = {"Germany": "^GDAXI", "France": "^FCHI", "Netherlands": "^AEX", "Spain": "^IBEX", "Italy": "FTSEMIB.MI"}
# Feste Reihenfolge für Vergleichslinien (Referenzpalette, geprüft); die Aktie selbst immer dunkelblau
VERGLEICH_FARBEN = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
ZEITRAUM_NAMEN = {"0q": "Laufendes Quartal", "+1q": "Nächstes Quartal", "0y": "Laufendes Geschäftsjahr",
                  "+1y": "Nächstes Geschäftsjahr", "+5y": "Nächste 5 Jahre (p. a.)", "-5y": "Letzte 5 Jahre (p. a.)"}
CRUMB = ("Yahoo liefert diese Angaben gerade nicht aus (die Schnittstelle dafür ist zeitweise für Cloud-Server gesperrt). "
         "Versuch es in ein paar Minuten noch einmal.")


def html(text: str) -> None:
    if text:
        st.markdown(text, unsafe_allow_html=True)


def ok(x) -> bool:
    if x is None:
        return False
    if isinstance(x, (pd.DataFrame, pd.Series)):
        return not x.empty
    if isinstance(x, (list, dict, tuple)):
        return len(x) > 0
    return not u.leer(x)


def zahl_oder_none(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def sicher(titel: str, fn: Callable, *args, **kwargs) -> None:
    """Einen Teil der Seite zeigen; scheitert er, erscheint ein Hinweis statt eines Fehlers."""
    try:
        fn(*args, **kwargs)
    except Exception as fehler:  # Streamlit-Steuerung (Stop, Rerun) erbt von BaseException und geht durch
        html(u.leer_html(f"{titel}: Dieser Teil ließ sich gerade nicht darstellen ({type(fehler).__name__})."))


def diagramm(fig) -> None:
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False, "scrollZoom": False})


def stil(fig, hoehe: int, legende: bool = False, y_titel: str = "", x_titel: str = "", prozent: bool = False):
    d.stil(fig, hoehe, x_titel=x_titel, y_titel=y_titel)
    fig.update_layout(
        showlegend=legende, barcornerradius=3, bargap=0.3, bargroupgap=0.08,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                    font=dict(size=12, color=u.GRAU), bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=8, r=16, t=40 if legende else 18, b=36))
    fig.update_yaxes(tickfont=dict(size=12, color=u.GRAU))
    if prozent:
        fig.update_yaxes(ticksuffix=" %")
    return fig


def epoche(x) -> Optional[date]:
    return ad.epoche(x)


# ============================================================================
# Daten einer Aktie
# ============================================================================
@dataclass
class Aktie:
    ticker: str
    f: object                      # Firmendaten der Bewertung
    info: dict
    kurse: Optional[pd.DataFrame]  # Tageskurse in Handelswährung (Pence bereits in Pfund umgerechnet)
    ab: dict                       # Abschlüsse, Beträge in Berichtswährung
    bh: Optional[pd.DataFrame]     # Bewertungshistorie (Quartale + „Aktuell“)
    w: str                         # Handelswährung
    fin_w: str                     # Berichtswährung
    faktor: float                  # 0,01 bei Kursen in Pence/Cent, sonst 1
    finanz: bool                   # Bank oder Versicherung
    fairer_wert: Callable = field(default=lambda: None, repr=False)

    @cached_property
    def analysten(self) -> dict:
        return ad.analysten(self.ticker)

    @cached_property
    def aktionaere(self) -> dict:
        return ad.aktionaere(self.ticker)

    @cached_property
    def termine(self) -> dict:
        return ad.termine(self.ticker)

    @cached_property
    def aktien_jetzt(self) -> Optional[float]:
        return zahl_oder_none(self.info.get("sharesOutstanding")) or (self.f.aktien * 1e6 if self.f.aktien else None)

    @cached_property
    def splits(self) -> Optional[pd.Series]:
        return self.kurse["Stock Splits"] if ok(self.kurse) else None

    @cached_property
    def t(self) -> pd.DataFrame:
        """Kennzahlen je Geschäftsjahr; Gewinn je Aktie und Aktienanzahl nach Splits angepasst."""
        return k.split_bereinigen(k.tabelle(self.ab), self.splits, self.aktien_jetzt)

    @cached_property
    def tq(self) -> pd.DataFrame:
        return k.split_bereinigen(k.tabelle(self.ab, quartal=True), self.splits, self.aktien_jetzt)

    @cached_property
    def mh(self) -> pd.DataFrame:
        return multiples_historie(self)

    @cached_property
    def close(self) -> pd.Series:
        return self.kurse["Close"].dropna() if ok(self.kurse) else pd.Series(dtype=float)

    @cached_property
    def total(self) -> pd.Series:
        return self.kurse["Adj Close"].dropna() if ok(self.kurse) else pd.Series(dtype=float)

    @cached_property
    def div(self) -> dict:
        reihe = self.kurse["Dividends"] if ok(self.kurse) else pd.Series(dtype=float)
        return k.dividenden_kennzahlen(reihe, self.kurs)

    @property
    def name(self) -> str:
        return self.f.name or self.ticker

    @property
    def kurs(self) -> Optional[float]:
        return self.f.kurs or (float(self.close.iloc[-1]) if len(self.close) else None)

    @property
    def boersenwert(self) -> Optional[float]:
        """Börsenwert in Handelswährung (Einheiten)."""
        if self.f.kurs and self.f.aktien:
            return self.f.kurs * self.f.aktien * 1e6
        return zahl_oder_none(self.info.get("marketCap"))

    @property
    def fx(self) -> float:
        return self.f.fx or 1.0

    def preis(self, schluessel: str) -> Optional[float]:
        """Kursangabe aus den Stammdaten in Handelswährung (Pence → Pfund)."""
        v = zahl_oder_none(self.info.get(schluessel))
        return None if v is None else v * self.faktor

    @cached_property
    def index_ticker(self) -> str:
        return LAENDER_INDEX.get(self.f.land or self.info.get("country", ""), BETA_INDEX.get(self.w, "^GSPC"))


def laden(f, finanz: bool, fairer_wert: Callable) -> Aktie:
    t = f.ticker
    info = td.info(t) or {}
    roh_w = info.get("currency") or f.waehrung or ""
    faktor = 0.01 if roh_w in td.CENT else 1.0
    kurse = ad.kurse_max(t)
    if kurse is not None and faktor != 1.0:
        kurse = kurse.copy()
        for c in ("Open", "High", "Low", "Close", "Adj Close", "Dividends"):
            kurse[c] = kurse[c] * faktor
    return Aktie(ticker=t, f=f, info=info, kurse=kurse, ab=ad.abschluesse(t), bh=ad.bewertungshistorie(t),
                 w=td.CENT.get(roh_w, roh_w) or f.waehrung, fin_w=f.fin_waehrung or f.waehrung, faktor=faktor,
                 finanz=finanz, fairer_wert=fairer_wert)


# ============================================================================
# Kopf
# ============================================================================
def kopf(a: Aktie) -> None:
    i = a.info
    kurs = a.preis("regularMarketPrice") or a.kurs
    vortag = a.preis("regularMarketPreviousClose") or a.preis("previousClose")
    if vortag is None and len(a.close) > 1:
        vortag = float(a.close.iloc[-2])
    aend = (kurs / vortag - 1) if kurs and vortag else None
    stand = ""
    zeit = zahl_oder_none(i.get("regularMarketTime"))
    if zeit:
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo(i.get("exchangeTimezoneName") or "UTC")
            dt = datetime.fromtimestamp(zeit, tz=timezone.utc).astimezone(zone)
            stand = f"Stand {dt:%d.%m.%Y, %H:%M} Uhr Ortszeit der Börse"
        except Exception:
            stand = ""
    if not stand and len(a.close):
        stand = f"Schlusskurs vom {a.close.index[-1]:%d.%m.%Y}"
    boerse = i.get("fullExchangeName") or BOERSEN.get(i.get("exchange", ""), i.get("exchange") or "")
    meta = [("Börse", boerse), ("Währung", a.w),
            ("Sektor", a.f.sektor), ("Branche", a.f.branche), ("Land", a.f.land or i.get("country", ""))]
    html(u.kopf_html(a.name, a.ticker, meta, ui.kurs_text(kurs), a.w, aend,
                     u.vz(kurs - vortag, 2, einheit="", faktor=1) if kurs and vortag else "", stand))


# ============================================================================
# Bausteine für mehrere Bereiche
# ============================================================================
def jahr_label(ts) -> str:
    return str(pd.Timestamp(ts).year)


def quartal_label(ts) -> str:
    ts = pd.Timestamp(ts)
    return f"Q{(ts.month - 1) // 3 + 1} {ts.year}"


def schaetzungen(a: Aktie) -> dict:
    """Analystenschätzungen für das laufende und nächste Geschäftsjahr: {Label: {umsatz, gewinn, eps, ...}}."""
    an = a.analysten
    t = a.t
    if not an or t.empty:
        return {}
    letztes = pd.Timestamp(t.index[-1])
    umsatz_ist = t["umsatz"].dropna()
    gewinn_ist = t["gewinn"].dropna()
    gewinn_vorher, eps_vorher = (float(gewinn_ist.iloc[-1]) if len(gewinn_ist) else None), None
    eps_df = an.get("eps")
    if ok(eps_df) and "0y" in eps_df.index and "yearAgoEps" in eps_df:
        eps_vorher = zahl_oder_none(eps_df.loc["0y"].get("yearAgoEps"))
    out = {}
    for i, key in enumerate(("0y", "+1y"), start=1):
        e = {}
        um, eps = an.get("umsatz"), an.get("eps")
        if ok(um) and key in um.index:
            for feld in ("avg", "low", "high"):
                e["umsatz_" + feld] = zahl_oder_none(um.loc[key].get(feld))
            e["umsatz_n"] = zahl_oder_none(um.loc[key].get("numberOfAnalysts"))
        if ok(eps) and key in eps.index:
            for feld in ("avg", "low", "high"):
                e["eps_" + feld] = zahl_oder_none(eps.loc[key].get(feld))
            e["eps_n"] = zahl_oder_none(eps.loc[key].get("numberOfAnalysts"))
        # Plausibilität: Schätzungen in anderer Währung oder Einheit verwerfen
        if e.get("umsatz_avg") and len(umsatz_ist) and not 0.4 < e["umsatz_avg"] / float(umsatz_ist.iloc[-1]) < 2.5:
            e = {k_: v for k_, v in e.items() if not k_.startswith("umsatz")}
        # Gewinn: berichteter Gewinn mal Veränderung des erwarteten Gewinns je Aktie (so stören Splits nicht)
        if e.get("eps_avg") and eps_vorher and eps_vorher > 0 and gewinn_vorher and gewinn_vorher > 0:
            faktor = e["eps_avg"] / eps_vorher
            if 0.2 < faktor < 5:
                e["gewinn"] = gewinn_vorher * faktor
                gewinn_vorher, eps_vorher = e["gewinn"], e["eps_avg"]
        if e:
            out[f"{letztes.year + i}e"] = e
    return out


def balken_ueg(a: Aktie, quartal: bool = False, mit_schaetzung: bool = True, hoehe: int = 340):
    """Gruppierte Balken Umsatz, EBIT, Gewinn; Schätzungen schraffiert und heller."""
    t = a.tq if quartal else a.t
    if t.empty:
        return None
    labels = [quartal_label(x) if quartal else jahr_label(x) for x in t.index]
    reihen = {"umsatz": list(t["umsatz"]), "ebit": list(t["ebit"]), "gewinn": list(t["gewinn"])}
    sch = schaetzungen(a) if (mit_schaetzung and not quartal) else {}
    for lab, e in sch.items():
        labels.append(lab)
        reihen["umsatz"].append(e.get("umsatz_avg"))
        reihen["ebit"].append(None)
        reihen["gewinn"].append(e.get("gewinn"))
    faktor, einheit = u.skala([v for r in reihen.values() for v in r if v is not None])
    fig = go.Figure()
    for key, name in (("umsatz", "Umsatz"), ("ebit", "EBIT"), ("gewinn", "Gewinn")):
        werte = [None if u.leer(v) else v / faktor for v in reihen[key]]
        if all(v is None for v in werte):
            continue
        ist_sch = [lab.endswith("e") for lab in labels]
        fig.add_trace(go.Bar(
            x=labels, y=werte, name=name,
            marker=dict(color=u.REIHEN[key], opacity=[0.6 if s else 1 for s in ist_sch],
                        pattern=dict(shape=["/" if s else "" for s in ist_sch], fgcolor="white", size=7, solidity=0.3, fillmode="overlay")),
            hovertemplate=f"<b>{name}</b> %{{x}}<br>%{{y:,.2f}} {einheit} {a.fin_w}<extra></extra>"))
    stil(fig, hoehe, legende=True, y_titel=f"{einheit} {a.fin_w}".strip())
    fig.update_layout(barmode="group", xaxis=dict(type="category"))
    return fig


def kurs_diagramm(a: Aktie, schluessel: str, kompakt: bool = False) -> None:
    """Kurschart mit Zeitraumwahl, Kennzahlen zum Zeitraum und (ausführlich) Volumen, Durchschnitten und Dividenden."""
    if not len(a.close):
        html(u.leer_html("Yahoo hat für diesen Wert gerade keine Kurse geliefert."))
        return
    optionen = list(k.ZEITRAEUME)
    zr = st.segmented_control("Zeitraum", optionen, default="1J", key=f"{schluessel}_zr",
                              label_visibility="collapsed") or "1J"
    extras, total, log = [], False, False
    if not kompakt:
        c = st.columns([3, 1.3, 1.1])
        extras = c[0].pills("Einblenden", ["Ø 50 Tage", "Ø 200 Tage", "Ex-Dividende", "Splits"],
                            selection_mode="multi", default=["Ø 200 Tage"], key=f"{schluessel}_extra",
                            label_visibility="collapsed") or []
        total = c[1].toggle("Mit Dividenden", key=f"{schluessel}_tr",
                            help="Total Return: Dividenden gelten als wieder angelegt (bereinigter Kurs von Yahoo).")
        log = c[2].toggle("Logarithmisch", key=f"{schluessel}_log")
    reihe = a.total if total else a.close
    aus = k.ausschnitt(reihe, zr)
    if len(aus) < 2:
        html(u.leer_html("Für diesen Zeitraum gibt es zu wenige Kurse."))
        return
    jahre = k.jahre_zwischen(aus.index[0], aus.index[-1])
    rendite = float(aus.iloc[-1] / aus.iloc[0] - 1)
    j52 = k.ausschnitt(a.close, "1J")
    kpis = [dict(l=f"Rendite {zr}", w=u.vz(rendite), t=u.ton(rendite),
                 h=f"{aus.index[0]:%d.%m.%Y} bis {aus.index[-1]:%d.%m.%Y}")]
    if jahre >= 1.5:
        pa = k.cagr(float(aus.iloc[0]), float(aus.iloc[-1]), jahre)
        kpis.append(dict(l="Rendite pro Jahr", w=u.vz(pa), t=u.ton(pa), h=f"über {zahl(jahre, 1)} Jahre"))
    kpis += [dict(l="Hoch", w=ui.kurs_text(float(aus.max())), h=f"am {aus.idxmax():%d.%m.%Y}"),
             dict(l="Tief", w=ui.kurs_text(float(aus.min())), h=f"am {aus.idxmin():%d.%m.%Y}"),
             dict(l="Max. Drawdown", w=u.vz(k.max_drawdown(aus)), t="minus", h="größter Rückgang vom Hoch")]
    if not kompakt:
        vol = k.volatilitaet(aus, None)
        kpis.append(dict(l="Volatilität", w=u.p(vol), h="Schwankung pro Jahr"))
        if len(j52):
            abstand = float(a.close.iloc[-1] / j52.max() - 1)
            kpis.append(dict(l="Abstand zum 52-Wochen-Hoch", w=u.vz(abstand), t=u.ton(abstand),
                             h=f"Spanne {ui.kurs_text(float(j52.min()))} bis {ui.kurs_text(float(j52.max()))}"))
    html(u.kpis_html(kpis))

    df = pd.DataFrame({"Kurs": reihe, "Volume": a.kurse["Volume"], "Ø50": k.gleitender_schnitt(reihe, 50),
                       "Ø200": k.gleitender_schnitt(reihe, 200)}).loc[aus.index[0]:]
    df = k.verdichten(df, 1200)
    if kompakt:
        fig = go.Figure(go.Scatter(x=df.index, y=df["Kurs"], mode="lines", line=dict(color=u.INK, width=2),
                                   fill="tozeroy", fillcolor="rgba(20,40,75,0.05)",
                                   hovertemplate=f"%{{x|%d.%m.%Y}}<br><b>%{{y:,.2f}} {a.w}</b><extra></extra>"))
        stil(fig, 300)
        lo, hi = float(df["Kurs"].min()), float(df["Kurs"].max())
        fig.update_yaxes(range=[lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.08])
        fig.update_layout(hovermode="x")
        diagramm(fig)
        return
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.04)
    fig.add_trace(go.Scatter(x=df.index, y=df["Kurs"], mode="lines", name="Kurs", line=dict(color=u.INK, width=2),
                             hovertemplate=f"%{{x|%d.%m.%Y}}<br><b>%{{y:,.2f}} {a.w}</b><extra>Kurs</extra>"),
                  row=1, col=1)
    for spalte, name, farbe in (("Ø50", "Ø 50 Tage", u.REIHEN["ebit"]), ("Ø200", "Ø 200 Tage", u.REIHEN["umsatz"])):
        if name in extras:
            fig.add_trace(go.Scatter(x=df.index, y=df[spalte], mode="lines", name=name,
                                     line=dict(color=farbe, width=1.5, dash="dot" if spalte == "Ø50" else "solid"),
                                     hovertemplate=f"%{{y:,.2f}} {a.w}<extra>{name}</extra>"), row=1, col=1)
    if "Ex-Dividende" in extras:
        dv = a.kurse["Dividends"]
        dv = dv[(dv > 0) & (dv.index >= aus.index[0])]
        if len(dv):
            y = reihe.reindex(dv.index, method="ffill")
            fig.add_trace(go.Scatter(x=dv.index, y=y, mode="markers", name="Ex-Dividende",
                                     marker=dict(symbol="triangle-up", size=9, color="#A07A3C",
                                                 line=dict(color="white", width=1)),
                                     customdata=dv.values,
                                     hovertemplate=f"Ex-Dividende %{{x|%d.%m.%Y}}<br>%{{customdata:,.4f}} {a.w}<extra></extra>"),
                          row=1, col=1)
    if "Splits" in extras:
        sp = a.kurse["Stock Splits"]
        for ts, v in sp[(sp > 0) & (sp.index >= aus.index[0])].items():
            fig.add_shape(type="line", x0=ts, x1=ts, y0=0, y1=1, yref="y domain", xref="x",
                          line=dict(color=u.GRAU, width=1, dash="dot"))
            fig.add_annotation(x=ts, y=1, yref="y domain", xref="x", text=f"Split {zahl(v, 0 if v >= 1 else 2)}:1",
                               showarrow=False, yanchor="bottom", font=dict(size=11, color=u.GRAU))
    steigt = df["Kurs"].diff().fillna(0) >= 0
    fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="Volumen", showlegend=False,
                         marker=dict(color=np.where(steigt, u.PLUS, u.MINUS).tolist(), opacity=0.55),
                         hovertemplate="Volumen %{y:,.0f}<extra></extra>"), row=2, col=1)
    stil(fig, 470, legende=len(extras) > 0)
    fig.update_layout(hovermode="x", bargap=0.1, barcornerradius=0)
    fig.update_yaxes(type="log" if log else "linear", row=1, col=1)
    fig.update_yaxes(showticklabels=False, row=2, col=1, gridcolor="rgba(0,0,0,0)")
    diagramm(fig)


def tabelle_formatiert(t: pd.DataFrame, zeilen: list, labels: list, w: str) -> tuple:
    """zeilen: (Label, Spalte, Art) mit Art betrag/eps/prozent/faktor/stueck. Gibt (Tabelle, Einheit) zurück."""
    betraege = [v for _, sp, art in zeilen if art == "betrag" and sp in t for v in t[sp].tolist()]
    faktor, einheit = u.skala(betraege, median=True)
    groesse = sorted(abs(v) / faktor for v in betraege if not u.leer(v) and v)
    stellen = 2 if groesse and groesse[len(groesse) // 2] < 10 else 1
    daten = {}
    for lab, sp, art in zeilen:
        if sp not in t or t[sp].isna().all():
            continue
        werte = t[sp].tolist()
        if art == "betrag":
            daten[lab] = [u.z(None if u.leer(v) else v / faktor, stellen if faktor > 1 else 0) for v in werte]
        elif art == "eps":
            daten[lab] = [u.z(v, 2) for v in werte]
        elif art == "prozent":
            daten[lab] = [u.p(v) for v in werte]
        elif art == "faktor":
            daten[lab] = [u.leer(v) and "–" or zahl(v, 1) + "x" for v in werte]
        elif art == "stueck":
            daten[lab] = [u.betrag(v) for v in werte]
    out = pd.DataFrame(daten, index=labels).T
    return out, f"{einheit} {w}".strip()


# ============================================================================
# Überblick
# ============================================================================
def ueberblick(a: Aktie, zur_bewertung: Callable) -> None:
    t, bh, dv = a.t, a.bh, a.div
    kpis = []
    kgv_now, kgv_med, _, jahre_hist = multiple_lage(a, "KGV")
    if kgv_now and kgv_med:
        rel = kgv_now / kgv_med - 1
        zeit = f"{jahre_hist} Jahre" if jahre_hist > 1 else "1 Jahr"
        kpis.append(dict(l=f"KGV gegen Median ({zeit})", w=u.vz(rel, 0), t=u.ton(-rel),
                         h=f"jetzt {zahl(kgv_now, 1)}, Median {zahl(kgv_med, 1)}"))
    elif a.f.kgv:
        kpis.append(dict(l="KGV", w=zahl(a.f.kgv, 1), h="Kurs zu Gewinn je Aktie"))
    if not t.empty:
        g = k.reihe_cagr(t["umsatz"])
        if g is not None:
            s = t["umsatz"].dropna()
            kpis.append(dict(l="Umsatzwachstum pro Jahr", w=u.vz(g), t=u.ton(g),
                             h=f"{s.index[0].year} bis {s.index[-1].year}"))
        if not a.finanz and t["ebit_marge"].notna().any():
            m = t["ebit_marge"].dropna()
            kpis.append(dict(l=f"EBIT-Marge {m.index[-1].year}", w=u.p(m.iloc[-1]),
                             h=f"Vorjahr {u.p(m.iloc[-2])}" if len(m) > 1 else ""))
        elif t["roe"].notna().any():
            r = t["roe"].dropna()
            kpis.append(dict(l=f"Eigenkapitalrendite {r.index[-1].year}", w=u.p(r.iloc[-1]),
                             h=f"Vorjahr {u.p(r.iloc[-2])}" if len(r) > 1 else ""))
    kpis.append(dict(l="Dividendenrendite", w=u.p(dv["rendite"], 2) if dv["rendite"] else "keine",
                     h=f"{zahl(dv['ttm'], 2)} {a.w} in 12 Monaten" if dv["ttm"] else "in den letzten 12 Monaten"))
    termin = naechster_bericht(a)
    kpis.append(dict(l="Nächster Bericht", w=termin or "–", h="Quartals- oder Jahreszahlen" if termin else
                     "Termin noch nicht bekannt"))
    kpis.append(dict(l="Börsenwert", w=u.betrag(a.boersenwert, 1), h=a.w))
    html(u.kpis_html(kpis))

    links, rechts = st.columns([2.3, 1], gap="large")
    with links:
        text = a.info.get("longBusinessSummary") or ""
        if text:
            html(u.h_html(f"Was {a.name} macht", erst=True))
            if len(text) > 700:
                schnitt = text[:700].rsplit(". ", 1)[0] + "."
                html(u.text_html(schnitt))
                with st.expander("Ganze Beschreibung lesen"):
                    html(u.text_html(text))
            else:
                html(u.text_html(text))
        html(u.h_html("Aktienkurs", erst=not text))
        sicher("Kurschart", kurs_diagramm, a, "ab_ue", kompakt=True)
        html(u.h_html("Umsatz, EBIT, Gewinn", "Geschäftsjahre laut Yahoo; schraffiert: Erwartung der Analysten."))
        fig = balken_ueg(a)
        diagramm(fig) if fig is not None else html(u.leer_html("Yahoo hat keine Abschlüsse geliefert."))
        sicher("Schätzungen", schaetzungs_trend, a)
        html(u.h_html("Nachrichten"))
        nachrichten = [dict(n, ticker="") for n in td.news(a.ticker)[:8]]
        html(ui.news_html(nachrichten) if nachrichten else u.leer_html("Gerade keine Nachrichten von Yahoo."))
    with rechts:
        sicher("Fairer Wert", seitenleiste_fairer_wert, a, zur_bewertung)
        sicher("Analysten", seitenleiste_analysten, a)
        sicher("Steckbrief", seitenleiste_steckbrief, a)
        sicher("Durchschnitte", seitenleiste_durchschnitt, a)


def naechster_bericht(a: Aktie) -> str:
    kal = (a.termine or {}).get("kalender") or {}
    termine = kal.get("Earnings Date") if isinstance(kal, dict) else None
    heute = date.today()
    kandidaten = []
    for x in (termine if isinstance(termine, (list, tuple)) else [termine]):
        try:
            if x is not None:
                kandidaten.append(pd.Timestamp(x).date())
        except (ValueError, TypeError):
            pass
    for key in ("earningsTimestampStart", "earningsTimestamp"):
        e = epoche(a.info.get(key))
        if e:
            kandidaten.append(e)
    kandidaten = sorted(x for x in kandidaten if x >= heute)
    return kandidaten[0].strftime("%d.%m.%y") if kandidaten else ""


def schaetzungs_trend(a: Aktie) -> None:
    tr = (a.analysten or {}).get("eps_trend")
    if not ok(tr):
        return
    html(u.h_html("Schätzungen: So haben sich die Prognosen verändert",
                  "Erwarteter Gewinn je Aktie laut Analystenkonsens, heute und vor 7 bis 90 Tagen."))
    spalten = {"current": "Aktuell", "7daysAgo": "vor 7 Tagen", "30daysAgo": "vor 30 Tagen",
               "60daysAgo": "vor 60 Tagen", "90daysAgo": "vor 90 Tagen"}
    df = tr[[c for c in spalten if c in tr.columns]].apply(pd.to_numeric, errors="coerce")
    df = df.where(df != 0)  # Yahoo meldet fehlende Stände als 0
    aend = None
    if "current" in df and "90daysAgo" in df:
        aend = df["current"] / df["90daysAgo"].where(df["90daysAgo"].abs() > 0) - 1
    out = df.rename(columns=spalten).map(lambda v: zahl(v, 2))
    toene = None
    if aend is not None:
        out["Änderung 90 Tage"] = [u.vz(v) for v in aend]
        toene = pd.DataFrame("", index=out.index, columns=out.columns)
        toene["Änderung 90 Tage"] = [u.ton(v) for v in aend]
    out.index = [ZEITRAUM_NAMEN.get(i, i) for i in out.index]
    if toene is not None:
        toene.index = out.index
    html(u.tabelle_html(out, toene=toene))


def seitenleiste_fairer_wert(a: Aktie, zur_bewertung: Callable) -> None:
    e = a.fairer_wert()
    if not e or not e.get("fair_value"):
        html(u.box_html("Fairer Wert", [], unter="Ließ sich mit den geladenen Daten nicht berechnen."))
        return
    w = a.w
    unter = f"{e['urteil']}, {u.vz(e['upside'], 0)} zum Kurs" if e.get("upside") is not None else e.get("urteil", "")
    zeilen = [("Spanne", f"{zahl(e['low'])} – {zahl(e['high'])} {w}"),
              ("Kaufgrenze", f"{zahl(e['kaufgrenze'])} {w}" if e.get("kaufgrenze") else "")]
    fuss = ("Mit Standardannahmen berechnet. Unter Bewertung kannst du sie anpassen." if e.get("standard")
            else "Mit deinen Annahmen aus dem Bereich Bewertung.")
    html(u.box_html("Fairer Wert", zeilen, gross=f"{zahl(e['fair_value'])} {w}", unter=unter, fuss=fuss))
    st.button("Zur Bewertung", key="tb_ak_zur_bewertung", on_click=zur_bewertung, icon=":material/balance:")


EMPFEHLUNG_TEXT = {"strong_buy": "Stark kaufen", "buy": "Kaufen", "hold": "Halten", "underperform": "Untergewichten",
                   "sell": "Verkaufen", "strong_sell": "Stark verkaufen", "none": ""}


def seitenleiste_analysten(a: Aktie) -> None:
    i = a.info
    mittel = a.preis("targetMeanPrice")
    if mittel is None:
        ziele = (a.analysten or {}).get("kursziele")
        mittel = zahl_oder_none(ziele.get("mean")) * a.faktor if isinstance(ziele, dict) and ziele.get("mean") else None
    if mittel is None:
        return
    potenzial = mittel / a.kurs - 1 if a.kurs else None
    n = zahl_oder_none(i.get("numberOfAnalystOpinions"))
    zeilen = [("Potenzial", u.vz(potenzial), u.ton(potenzial)),
              ("Empfehlung", EMPFEHLUNG_TEXT.get(i.get("recommendationKey", ""), "")),
              ("Analysten", zahl(n, 0) if n else "")]
    html(u.box_html("Kursziel der Analysten", zeilen, gross=f"{zahl(mittel)} {a.w}", unter="Durchschnitt"))


def seitenleiste_steckbrief(a: Aktie) -> None:
    i, f, t = a.info, a.f, a.t
    mitarbeiter = zahl_oder_none(i.get("fullTimeEmployees"))
    umsatz = k.letzte(a.ab.get("guv_j"), "umsatz")
    je_ma = umsatz / mitarbeiter if umsatz and mitarbeiter else None
    ev = (f.ev * 1e6 * a.fx) if getattr(f, "ev", None) else zahl_oder_none(i.get("enterpriseValue"))
    gj = ""
    if not t.empty:
        ende = pd.Timestamp(t.index[-1])
        gj = f"{ende.day:02d}.{ende.month:02d}."
    usd = a.boersenwert
    if usd and a.w != "USD":
        fx = td.kurse((f"{a.w}USD=X",), "5d")
        usd = usd * float(fx.iloc[-1, 0]) if ok(fx) else None
    zeilen = [("Sektor", f.sektor), ("Branche", f.branche), ("Land", f.land or i.get("country", "")),
              ("Sitz", i.get("city", "")), ("Mitarbeiter", zahl(mitarbeiter, 0) if mitarbeiter else ""),
              ("Umsatz je Mitarbeiter", f"{u.betrag(je_ma, 1)} {a.fin_w}" if je_ma else ""),
              ("Börsenwert", f"{u.betrag(a.boersenwert, 1)} {a.w}"), ("Unternehmenswert", f"{u.betrag(ev, 1)} {a.w}" if ev else ""),
              ("Größe", k.groessenklasse(usd)), ("Geschäftsjahr endet", gj),
              ("Berichtswährung", a.fin_w if a.fin_w != a.w else "")]
    html(u.box_html("Steckbrief", zeilen))
    web = i.get("website") or ""
    if web.startswith(("http://", "https://")):
        st.markdown(f"[Website des Unternehmens]({web})")


def seitenleiste_durchschnitt(a: Aktie) -> None:
    t = a.t
    if t.empty:
        return
    n = len(t)
    zeilen = [("Umsatzwachstum p. a.", u.p(k.reihe_cagr(t["umsatz"])))]
    for sp, lab in (("bruttomarge", "Bruttomarge"), ("ebit_marge", "EBIT-Marge"), ("nettomarge", "Nettomarge"),
                    ("fcf_marge", "FCF-Marge"), ("roe", "Eigenkapitalrendite"), ("roic", "ROIC")):
        if a.finanz and sp in ("bruttomarge", "ebit_marge", "fcf_marge", "roic"):
            continue
        if t[sp].notna().any():
            zeilen.append((lab, u.p(t[sp].mean())))
    _, med, _, jahre = multiple_lage(a, "KGV")
    if med:
        zeilen.append((f"KGV, Median der letzten {jahre} Jahre" if jahre > 1 else "KGV, Median", zahl(med, 1)))
    html(u.box_html(f"Durchschnitt der letzten {n} Jahre", zeilen,
                    fuss="Yahoo liefert Abschlüsse für bis zu vier Geschäftsjahre."))


# ============================================================================
# Aktienkurs
# ============================================================================
def aktienkurs(a: Aktie) -> None:
    html(u.h_html(f"{a.name}: Aktienkurs", "Schlusskurse in " + a.w + ". Volumen unten: grün an Tagen mit steigendem, "
                                           "rot an Tagen mit fallendem Kurs.", erst=True))
    kurs_diagramm(a, "ab_k")
    sicher("Wertentwicklung", wertentwicklung_tabelle, a)
    sicher("Monatsrenditen", monatsrenditen, a)


def wertentwicklung_tabelle(a: Aktie) -> None:
    html(u.h_html("Wertentwicklung", "Kursentwicklung, mit wieder angelegten Dividenden und im Vergleich zum Index."))
    idx = td.kurse((a.index_ticker,), "max", "1d")
    reihen = {"Kurs": a.close, "Mit Dividenden": a.total}
    if ok(idx):
        reihen[INDEX_NAMEN.get(a.index_ticker, a.index_ticker)] = idx.iloc[:, 0].dropna()
    spalten = ["1W", "1M", "3M", "6M", "YTD", "1J", "3J", "5J", "10J", "Max"]
    werte = {name: [k.wertentwicklung(s, z) for z in spalten] for name, s in reihen.items()}
    out = pd.DataFrame({n: [u.vz(v) for v in w] for n, w in werte.items()}, index=spalten).T
    toene = pd.DataFrame({n: [u.ton(v) for v in w] for n, w in werte.items()}, index=spalten).T
    html(u.tabelle_html(out, toene=toene))
    html(u.fuss_html("Index als Kursindex ohne Dividenden, außer beim DAX (Performanceindex)."))


def monatsrenditen(a: Aktie) -> None:
    s = a.total
    if len(s) < 60:
        return
    m = s.resample("ME").last().pct_change().dropna()
    m = m[m.index.year >= m.index[-1].year - 9]
    if m.empty:
        return
    tab = m.groupby([m.index.year, m.index.month]).first().unstack()
    tab = tab.reindex(columns=range(1, 13))
    jahr = s.resample("YE").last().pct_change().reindex(pd.to_datetime([f"{j}-12-31" for j in tab.index]))
    erst = s[s.index.year == tab.index[0]]
    jahreswerte = []
    for j, v in zip(tab.index, jahr.values):
        if j == tab.index[0] and len(erst):
            v = float(s[s.index.year == j].iloc[-1] / erst.iloc[0] - 1) if np.isnan(v) else v
        if j == date.today().year:
            vorher = s[s.index.year < j]
            v = float(s.iloc[-1] / vorher.iloc[-1] - 1) if len(vorher) else v
        jahreswerte.append(v)
    z = np.column_stack([tab.values, np.array(jahreswerte, dtype=float)]) * 100
    text = [["" if np.isnan(v) else zahl(v, 1) for v in zeile] for zeile in z]
    x = u.MONATE + ["Jahr"]
    y = [str(j) for j in tab.index]
    fig = go.Figure(go.Heatmap(
        z=np.clip(z, -15, 15), x=x, y=y, text=text, texttemplate="%{text}", zmid=0, zmin=-15, zmax=15,
        colorscale=[[0, u.MINUS], [0.5, "#F3F4F6"], [1, u.PLUS]], showscale=False, xgap=2, ygap=2,
        customdata=text, hovertemplate="%{y} %{x}: %{customdata} %<extra></extra>",
        textfont=dict(size=11)))
    stil(fig, 70 + 30 * len(y))
    fig.update_layout(yaxis=dict(autorange="reversed", type="category", gridcolor="rgba(0,0,0,0)"),
                      xaxis=dict(side="top", gridcolor="rgba(0,0,0,0)"), margin=dict(l=8, r=8, t=30, b=8))
    html(u.h_html("Monatsrenditen", "Mit Dividenden, in Prozent; Farbe gekappt bei ±15 %."))
    diagramm(fig)


# ============================================================================
# Financials
# ============================================================================
GUV = [("Umsatz", "umsatz", "betrag"), ("Bruttoergebnis", "brutto", "betrag"), ("EBITDA", "ebitda", "betrag"),
       ("EBIT", "ebit", "betrag"), ("Zinsaufwand", "zinsaufwand", "betrag"), ("Ergebnis vor Steuern", "vorsteuer", "betrag"),
       ("Steuern", "steuern", "betrag"), ("Gewinn", "gewinn", "betrag"), ("Gewinn je Aktie (verwässert)", "eps", "eps"),
       ("Aktien (verwässert)", "aktien_verwaessert", "stueck")]
BILANZ = [("Bilanzsumme", "aktiva", "betrag"), ("Umlaufvermögen", "umlaufvermoegen", "betrag"),
          ("Zahlungsmittel", "cash", "betrag"), ("Verbindlichkeiten", "verbindlichkeiten", "betrag"),
          ("Kurzfristige Verbindlichkeiten", "kurzfr_verbindlichkeiten", "betrag"),
          ("Finanzschulden", "schulden", "betrag"), ("Nettoverschuldung", "nettoschulden", "betrag"),
          ("Eigenkapital", "eigenkapital", "betrag"), ("Aktien im Umlauf", "aktien", "stueck")]
CASHFLOW = [("Operativer Cashflow", "cfo", "betrag"), ("Investitionen (Capex)", "capex", "betrag"),
            ("Free Cashflow", "fcf", "betrag"), ("Dividenden", "ausschuettung", "betrag"),
            ("Aktienrückkäufe", "rueckkauf", "betrag"), ("Aktienbasierte Vergütung", "sbc", "betrag")]
KENNZAHLEN = [("Bruttomarge", "bruttomarge", "prozent"), ("EBIT-Marge", "ebit_marge", "prozent"),
              ("Nettomarge", "nettomarge", "prozent"), ("FCF-Marge", "fcf_marge", "prozent"),
              ("Eigenkapitalrendite", "roe", "prozent"), ("Gesamtkapitalrendite", "roa", "prozent"),
              ("ROIC", "roic", "prozent"), ("Eigenkapitalquote", "ek_quote", "prozent"),
              ("Nettoschulden / EBITDA", "nettoschulden_ebitda", "faktor"), ("Zinsdeckung", "zinsdeckung", "faktor"),
              ("Current Ratio", "current_ratio", "faktor"), ("Cash Conversion (FCF / Gewinn)", "cash_conversion", "prozent")]


def financials(a: Aktie) -> None:
    takt = st.segmented_control("Zeitraum", ["Geschäftsjahre", "Quartale"], default="Geschäftsjahre", key="ab_f_takt",
                                label_visibility="collapsed") or "Geschäftsjahre"
    quartal = takt == "Quartale"
    t = a.tq if quartal else a.t
    if t.empty:
        html(u.leer_html("Yahoo hat für diesen Wert keine Abschlüsse geliefert."))
        return
    letzt = t.index[-1]
    vergleich = -5 if quartal else -2  # Quartal: gleiches Quartal im Vorjahr
    titel = quartal_label(letzt) if quartal else f"Geschäftsjahr {letzt.year}"
    html(u.h_html(f"{titel}, in {a.fin_w}", "Veränderung gegenüber dem " +
                  ("Vorjahresquartal" if quartal else "Vorjahr") + ".", erst=True))

    def aend(sp):
        s = t[sp].dropna()
        if len(s) < abs(vergleich) or s.index[vergleich] >= letzt or s.iloc[vergleich] == 0:
            return None
        return float(s.iloc[-1] / abs(s.iloc[vergleich]) - (1 if s.iloc[vergleich] > 0 else -1))

    kpis = []
    for lab, sp, art in (("Umsatz", "umsatz", "b"), ("EBIT", "ebit", "b"), ("EBIT-Marge", "ebit_marge", "p"),
                         ("Gewinn", "gewinn", "b"), ("Free Cashflow", "fcf", "b"), ("ROIC", "roic", "p"),
                         ("Gewinn je Aktie", "eps", "e")):
        if sp not in t or pd.isna(t[sp].iloc[-1]) or (a.finanz and sp in ("ebit", "ebit_marge", "roic")):
            continue
        v = float(t[sp].iloc[-1])
        if art == "p":
            vorher = t[sp].iloc[vergleich] if len(t) >= abs(vergleich) else None
            h = f"Vorjahr {u.p(vorher)}" if not u.leer(vorher) else ""
            kpis.append(dict(l=lab, w=u.p(v), h=h))
        else:
            x = aend(sp)
            kpis.append(dict(l=lab, w=u.betrag(v, 1) if art == "b" else zahl(v, 2),
                             h=(u.vz(x) + (" zum Vorjahresquartal" if quartal else " zum Vorjahr")) if x is not None else ""))
    html(u.kpis_html(kpis))

    ansicht = st.segmented_control(
        "Diagramm", ["Umsatz, EBIT, Gewinn", "Margen", "Wachstum", "Cash Conversion", "Rückkäufe und Dividenden",
                     "Schulden und Cash"], default="Umsatz, EBIT, Gewinn", key="ab_f_ansicht",
        label_visibility="collapsed") or "Umsatz, EBIT, Gewinn"
    sicher("Diagramm", financials_diagramm, a, t, ansicht, quartal)

    labels = [quartal_label(x) if quartal else jahr_label(x) for x in t.index]
    reiter = st.tabs(["Gewinn- und Verlustrechnung", "Bilanz", "Kapitalfluss", "Kennzahlen", "Alle Positionen"])
    for tab, zeilen in zip(reiter[:4], (GUV, BILANZ, CASHFLOW, KENNZAHLEN)):
        with tab:
            df, einheit = tabelle_formatiert(t, zeilen, labels, a.fin_w)
            if df.empty:
                html(u.leer_html("Keine Angaben."))
                continue
            fett = ("Umsatz", "EBIT", "Gewinn", "Free Cashflow", "Eigenkapital", "Bilanzsumme")
            html(u.tabelle_html(df, fett=fett))
            if zeilen is not KENNZAHLEN:
                html(u.fuss_html(f"Beträge in {einheit}; Aktien in Stück."))
    with reiter[4]:
        teil = st.segmented_control("Rechenwerk", ["GuV", "Bilanz", "Kapitalfluss"], default="GuV",
                                    key="ab_f_roh", label_visibility="collapsed") or "GuV"
        roh = a.ab.get({"GuV": "guv", "Bilanz": "bilanz", "Kapitalfluss": "cf"}[teil] + ("_q" if quartal else "_j"))
        if ok(roh):
            anzeige = roh.copy()
            anzeige.index = [quartal_label(x) if quartal else jahr_label(x) for x in anzeige.index]
            st.dataframe(anzeige.T.dropna(how="all").map(lambda v: u.betrag(v, 2)))
            st.caption("Originalpositionen von Yahoo Finance (englisch), Beträge in " + a.fin_w + ".")


def financials_diagramm(a: Aktie, t: pd.DataFrame, ansicht: str, quartal: bool) -> None:
    labels = [quartal_label(x) if quartal else jahr_label(x) for x in t.index]
    if ansicht == "Umsatz, EBIT, Gewinn":
        fig = balken_ueg(a, quartal=quartal, hoehe=380)
    elif ansicht == "Margen":
        fig = go.Figure()
        for sp, name, farbe in (("bruttomarge", "Bruttomarge", u.INK), ("ebit_marge", "EBIT-Marge", u.REIHEN["umsatz"]),
                                ("nettomarge", "Nettomarge", u.REIHEN["ebit"]),
                                ("fcf_marge", "FCF-Marge", u.REIHEN["gewinn"])):
            if t[sp].notna().any():
                fig.add_trace(go.Scatter(x=labels, y=t[sp] * 100, name=name, mode="lines+markers",
                                         line=dict(color=farbe, width=2), marker=dict(size=8),
                                         hovertemplate=f"{name} %{{x}}: %{{y:,.1f}} %<extra></extra>"))
        stil(fig, 360, legende=True, prozent=True)
    elif ansicht == "Wachstum":
        fig = go.Figure()
        schritt = 4 if quartal else 1
        for sp, name in (("umsatz", "Umsatz"), ("ebit", "EBIT"), ("gewinn", "Gewinn")):
            vorher = t[sp].shift(schritt)
            g = (t[sp] / vorher.abs() - np.sign(vorher)) * 100
            if g.notna().any():
                fig.add_trace(go.Bar(x=labels, y=g, name=name, marker=dict(color=u.REIHEN[sp]),
                                     hovertemplate=f"{name} %{{x}}: %{{y:+,.1f}} %<extra></extra>"))
        stil(fig, 360, legende=True, prozent=True)
        fig.update_layout(barmode="group")
        fig.add_hline(y=0, line_color=u.LINIE, line_width=1)
    elif ansicht == "Cash Conversion":
        faktor, einheit = u.skala(list(t["gewinn"]) + list(t["fcf"]))
        fig = go.Figure()
        for sp, name, farbe in (("gewinn", "Gewinn", u.REIHEN["gewinn"]), ("fcf", "Free Cashflow", u.REIHEN["umsatz"])):
            fig.add_trace(go.Bar(x=labels, y=t[sp] / faktor, name=name, marker=dict(color=farbe),
                                 hovertemplate=f"{name} %{{x}}: %{{y:,.2f}} {einheit}<extra></extra>"))
        stil(fig, 360, legende=True, y_titel=f"{einheit} {a.fin_w}")
        fig.update_layout(barmode="group")
    elif ansicht == "Rückkäufe und Dividenden":
        faktor, einheit = u.skala(list(t["ausschuettung"] + t["rueckkauf"]) + list(t["fcf"]))
        fig = go.Figure()
        for sp, name, farbe in (("ausschuettung", "Dividenden", u.REIHEN["ebit"]),
                                ("rueckkauf", "Aktienrückkäufe", u.REIHEN["umsatz"])):
            fig.add_trace(go.Bar(x=labels, y=t[sp] / faktor, name=name, marker=dict(color=farbe),
                                 hovertemplate=f"{name} %{{x}}: %{{y:,.2f}} {einheit}<extra></extra>"))
        fig.add_trace(go.Scatter(x=labels, y=t["fcf"] / faktor, name="Free Cashflow", mode="markers",
                                 marker=dict(symbol="line-ew", size=26, line=dict(width=3, color=u.INK)),
                                 hovertemplate=f"Free Cashflow %{{x}}: %{{y:,.2f}} {einheit}<extra></extra>"))
        stil(fig, 360, legende=True, y_titel=f"{einheit} {a.fin_w}")
        fig.update_layout(barmode="stack")
    else:  # Schulden und Cash
        faktor, einheit = u.skala(list(t["schulden"]) + list(t["cash"]))
        fig = go.Figure()
        for sp, name, farbe in (("schulden", "Finanzschulden", u.REIHEN["umsatz"]), ("cash", "Zahlungsmittel",
                                                                                       u.REIHEN["gewinn"])):
            fig.add_trace(go.Bar(x=labels, y=t[sp] / faktor, name=name, marker=dict(color=farbe),
                                 hovertemplate=f"{name} %{{x}}: %{{y:,.2f}} {einheit}<extra></extra>"))
        stil(fig, 360, legende=True, y_titel=f"{einheit} {a.fin_w}")
        fig.update_layout(barmode="group")
    if fig is not None:
        fig.update_layout(xaxis=dict(type="category"))
        diagramm(fig)


# ============================================================================
# Geschäftsmodell
# ============================================================================
def geschaeftsmodell(a: Aktie) -> None:
    i = a.info
    links, rechts = st.columns([2.2, 1], gap="large")
    with links:
        html(u.h_html(f"Geschäftsmodell von {a.name}", erst=True))
        text = i.get("longBusinessSummary")
        html(u.text_html(text) if text else u.leer_html("Yahoo liefert gerade keine Beschreibung."))
        sicher("Kostenstruktur", kostenstruktur, a)
        sicher("Stärken und Schwächen", staerken_schwaechen, a)
    with rechts:
        adresse = ", ".join(x for x in (i.get("address1"), i.get("zip", "") + " " + i.get("city", ""),
                                        i.get("country")) if x and x.strip())
        mitarbeiter = zahl_oder_none(i.get("fullTimeEmployees"))
        html(u.box_html("Unternehmen", [("Sektor", a.f.sektor), ("Branche", a.f.branche), ("Sitz", adresse),
                                        ("Mitarbeiter", zahl(mitarbeiter, 0) if mitarbeiter else ""),
                                        ("Telefon", i.get("phone", ""))]))
        web = i.get("website") or ""
        if web.startswith(("http://", "https://")):
            st.markdown(f"[Website des Unternehmens]({web})")


def kostenstruktur(a: Aktie) -> None:
    g = a.ab.get("guv_j")
    um = k.letzte(g, "umsatz")
    if not um or a.finanz:
        return
    brutto, ebit = k.letzte(g, "brutto"), k.letzte(g, "ebit")
    fe, vv = k.letzte(g, "forschung") or 0.0, k.letzte(g, "vertrieb_verwaltung") or 0.0
    vst, steuer, gewinn = k.letzte(g, "vorsteuer"), k.letzte(g, "steuern"), k.letzte(g, "gewinn")
    if None in (ebit, gewinn):
        return
    posten = []
    if brutto is not None:
        posten.append(("Herstellkosten", -(um - brutto)))
        rest = brutto - fe - vv - ebit
        if fe:
            posten.append(("Forschung", -fe))
        if vv:
            posten.append(("Vertrieb und Verwaltung", -vv))
        if abs(rest) > um * 0.002:
            posten.append(("Sonstige Kosten", -rest))
    else:
        posten.append(("Betriebliche Kosten", -(um - ebit)))
    if vst is not None:
        posten.append(("Zinsen und Sonstiges", vst - ebit))
        if steuer is not None:
            posten.append(("Steuern", -steuer))
            rest = gewinn - (vst - steuer)
            if abs(rest) > um * 0.002:
                posten.append(("Minderheiten und Sonstiges", rest))
    else:
        posten.append(("Zinsen, Steuern, Sonstiges", gewinn - ebit))
    jahr = a.t.index[-1].year
    html(u.h_html(f"Wohin 100 {a.fin_w} Umsatz fließen", f"Geschäftsjahr {jahr}, aus der Gewinn- und Verlustrechnung."))
    x = ["Umsatz"] + [p_[0] for p_ in posten] + ["Gewinn"]
    y = [100.0] + [v / um * 100 for _, v in posten] + [gewinn / um * 100]
    fig = go.Figure(go.Waterfall(
        x=x, y=y, measure=["absolute"] + ["relative"] * len(posten) + ["total"],
        text=[zahl(v, 1) for v in y], textposition="outside", cliponaxis=False,
        increasing=dict(marker=dict(color=u.PLUS)), decreasing=dict(marker=dict(color="#C9CFD8")),
        totals=dict(marker=dict(color=u.REIHEN["umsatz"])), connector=dict(line=dict(color=u.LINIE, width=1)),
        hovertemplate="%{x}: %{y:,.1f} je 100 Umsatz<extra></extra>"))
    stil(fig, 360)
    fig.update_yaxes(range=[min(0, min(np.cumsum(y[:-1]))) - 5, 112])
    diagramm(fig)


def punkte(a: Aktie) -> tuple:
    """Stärken und Schwächen, die sich aus den Zahlen ablesen lassen."""
    t, plus, minus = a.t, [], []
    if t.empty:
        return plus, minus
    letzte = t.iloc[-1]
    g = k.reihe_cagr(t["umsatz"])
    if g is not None:
        (plus if g >= 0.08 else minus if g < 0 else []).append(f"Umsatz {'wächst' if g >= 0 else 'schrumpft'} um "
                                                               f"{u.p(abs(g))} pro Jahr")
    if not a.finanz:
        m = letzte.get("ebit_marge")
        if not u.leer(m):
            if m >= 0.2:
                plus.append(f"Hohe EBIT-Marge von {u.p(m)}")
            elif m < 0.05:
                minus.append(f"Niedrige EBIT-Marge von {u.p(m)}")
        r = letzte.get("roic")
        if not u.leer(r):
            if r >= 0.15:
                plus.append(f"Hohe Rendite auf das eingesetzte Kapital (ROIC {u.p(r)})")
            elif r < 0.06:
                minus.append(f"Niedrige Rendite auf das eingesetzte Kapital (ROIC {u.p(r)})")
        ns, nse = letzte.get("nettoschulden"), letzte.get("nettoschulden_ebitda")
        if not u.leer(ns) and ns < 0:
            plus.append(f"Mehr Cash als Schulden (Nettoliquidität {u.betrag(-ns, 1)} {a.fin_w})")
        elif not u.leer(nse):
            if nse > 3:
                minus.append(f"Hohe Verschuldung: Nettoschulden gleich {zahl(nse, 1)} EBITDA")
            elif nse < 1:
                plus.append(f"Geringe Verschuldung: Nettoschulden gleich {zahl(nse, 1)} EBITDA")
        zd = letzte.get("zinsdeckung")
        if not u.leer(zd) and zd < 3:
            minus.append(f"EBIT deckt die Zinsen nur {zahl(zd, 1)}-fach")
        fcf = t["fcf"].dropna()
        if len(fcf) and (fcf > 0).all():
            plus.append(f"Positiver Free Cashflow in allen {len(fcf)} Jahren")
        elif len(fcf) and fcf.iloc[-1] < 0:
            minus.append("Negativer Free Cashflow im letzten Jahr")
        z, zone = k.altman_z(a.ab, a.boersenwert / a.fx if a.boersenwert else None)
        if zone == "gefährdet":
            minus.append(f"Altman Z-Score von {zahl(z, 2)}: erhöhtes Ausfallrisiko")
    fs, _ = k.piotroski(a.ab, a.t)
    if fs is not None:
        if fs >= 7:
            plus.append(f"Piotroski F-Score von {fs} aus 9: solide Entwicklung")
        elif fs <= 3:
            minus.append(f"Piotroski F-Score von {fs} aus 9: schwache Entwicklung")
    aktien = t["aktien"].dropna()
    if len(aktien) >= 2:
        ga = k.reihe_cagr(aktien)
        if ga is not None and ga < -0.01:
            plus.append(f"Aktienanzahl sinkt um {u.p(-ga)} pro Jahr (Rückkäufe)")
        elif ga is not None and ga > 0.02:
            minus.append(f"Aktienanzahl steigt um {u.p(ga)} pro Jahr (Verwässerung)")
    dv = a.div
    if dv["erhoeht_in_folge"] >= 5:
        plus.append(f"Dividende {dv['erhoeht_in_folge']} Jahre in Folge erhöht")
    jetzt, med, perz, jahre = multiple_lage(a, "KGV")
    if jahre >= 2:
        if perz is not None and perz <= 25:
            plus.append(f"KGV von {zahl(jetzt, 1)} liegt unter dem eigenen Median von {zahl(med, 1)}")
        elif perz is not None and perz >= 80:
            minus.append(f"KGV von {zahl(jetzt, 1)} liegt über dem eigenen Median von {zahl(med, 1)}")
    dd = k.max_drawdown(k.ausschnitt(a.close, "5J")) if len(a.close) else None
    if dd is not None and dd < -0.5:
        minus.append(f"Kurs ist in den letzten fünf Jahren zeitweise um {u.p(-dd, 0)} gefallen")
    return plus, minus


def staerken_schwaechen(a: Aktie) -> None:
    plus, minus = punkte(a)
    if not plus and not minus:
        return
    html(u.h_html("Stärken und Schwächen in den Zahlen",
                  "Automatisch aus Abschlüssen, Kursen und Bewertung abgeleitet; ersetzt keine eigene Analyse."))
    c1, c2 = st.columns(2)
    with c1:
        html('<div class="ab ak-h3">Stärken</div>')
        html(u.liste_html([("+", "plus", x) for x in plus]) if plus else u.leer_html("Keine auffälligen Stärken."))
    with c2:
        html('<div class="ab ak-h3">Schwächen</div>')
        html(u.liste_html([("−", "minus", x) for x in minus]) if minus else u.leer_html("Keine auffälligen Schwächen."))


# ============================================================================
# Bewertung: Multiples im Zeitverlauf (der faire Wert folgt auf der Seite selbst)
# ============================================================================
MULTIPLES = [("KGV", "Trailing P/E"), ("KGV erwartet", "Forward P/E"), ("PEG", "PEG Ratio (5yr expected)"),
             ("KUV", "Price/Sales"), ("KBV", "Price/Book"), ("EV/Umsatz", "Enterprise Value/Revenue"),
             ("EV/EBITDA", "Enterprise Value/EBITDA")]


INFO_MULTIPLES = {"KGV": "trailingPE", "KGV erwartet": "forwardPE", "PEG": "trailingPegRatio",
                  "KUV": "priceToSalesTrailing12Months", "KBV": "priceToBook", "EV/Umsatz": "enterpriseToRevenue",
                  "EV/EBITDA": "enterpriseToEbitda"}
ZUKAUF = ("EV/EBIT", "KCV (Kurs/FCF)", "FCF-Rendite")  # gibt es bei Yahoo nicht, immer selbst berechnet


def ttm_werte(a: Aktie) -> dict:
    """Letzte zwölf Monate (vier Quartale), sonst letztes Geschäftsjahr; Bilanzwerte vom letzten Stichtag."""
    out = {}
    for sp in ("gewinn", "umsatz", "ebitda", "ebit", "fcf"):
        q = a.tq[sp].dropna() if sp in a.tq else pd.Series(dtype=float)
        if len(q) >= 4 and (q.index[-1] - q.index[-4]).days < 300:
            out[sp] = float(q.iloc[-4:].sum())
        elif sp in a.t and a.t[sp].notna().any():
            out[sp] = float(a.t[sp].dropna().iloc[-1])
    for sp in ("eigenkapital", "nettoschulden"):
        for t in (a.tq, a.t):
            if sp in t and t[sp].notna().any():
                out[sp] = float(t[sp].dropna().iloc[-1])
                break
    return out


def multiples_historie(a: Aktie) -> pd.DataFrame:
    """Multiples im Zeitverlauf; die letzte Zeile (Index 2100-01-01) enthält die heutigen Werte.

    Reicht Yahoos Bewertungshistorie (Quartalsenden) mindestens drei Jahre zurück, wird sie genommen, sonst die
    eigene Rechnung aus Monatskursen und Jahresabschlüssen. KCV, EV/EBIT, FCF- und Dividendenrendite immer selbst."""
    yahoo = pd.DataFrame()
    if ok(a.bh):
        hist = a.bh.drop("Aktuell", errors="ignore")
        hist.index = pd.to_datetime(hist.index)
        yahoo = pd.DataFrame({name: pd.to_numeric(hist[sp], errors="coerce") for name, sp in MULTIPLES if sp in hist},
                             index=hist.index).dropna(how="all", axis=1)
    eigen = k.multiples_eigen(a.close, a.t, a.fx, a.aktien_jetzt)
    jahre_yahoo = k.jahre_zwischen(yahoo.index[0], yahoo.index[-1]) if len(yahoo) > 1 else 0
    if jahre_yahoo >= 3 or eigen.empty:
        basis = yahoo
        zusatz = eigen[[c for c in ZUKAUF if c in eigen]] if not eigen.empty else pd.DataFrame()
    else:
        basis = eigen
        zusatz = yahoo[[c for c in yahoo.columns if c not in eigen.columns]] if not yahoo.empty else pd.DataFrame()
    out = basis.join(zusatz, how="outer") if not zusatz.empty else basis.copy()
    if ok(a.kurse) and (a.kurse["Dividends"] > 0).any() and len(out):
        dv = a.kurse["Dividends"].rolling("365D").sum()
        out["Dividendenrendite"] = (dv / a.close).reindex(out.index, method="ffill")
    if out.empty:
        return out
    # Heutige Werte: Yahoo (aktuell), sonst Stammdaten, sonst eigene Rechnung aus den letzten zwölf Monaten
    ttm, mk, fx = ttm_werte(a), a.boersenwert, a.fx
    ev = mk + ttm.get("nettoschulden", 0) * fx if mk else None

    def teil(zaehler, nenner_sp):
        n = ttm.get(nenner_sp)
        return zaehler / (n * fx) if zaehler and n and n > 0 else None

    eigen_jetzt = {"KGV": teil(mk, "gewinn"), "KUV": teil(mk, "umsatz"), "KBV": teil(mk, "eigenkapital"),
                   "EV/Umsatz": teil(ev, "umsatz"), "EV/EBITDA": teil(ev, "ebitda"),
                   "EV/EBIT": None if a.finanz else teil(ev, "ebit"), "KCV (Kurs/FCF)": teil(mk, "fcf"),
                   "FCF-Rendite": ttm["fcf"] * fx / mk if mk and ttm.get("fcf") is not None else None,
                   "Dividendenrendite": a.div["rendite"]}
    aktuell = {}
    for c in out.columns:
        sp = dict(MULTIPLES).get(c)
        v = None
        if sp and ok(a.bh) and "Aktuell" in a.bh.index and sp in a.bh:
            v = zahl_oder_none(a.bh.loc["Aktuell", sp])
        if v is None and c in INFO_MULTIPLES:
            v = zahl_oder_none(a.info.get(INFO_MULTIPLES[c]))
        if v is None:
            v = eigen_jetzt.get(c)
        aktuell[c] = v
    out.loc[pd.Timestamp("2100-01-01")] = [aktuell.get(c) for c in out.columns]
    return out


def multiple_lage(a: Aktie, name: str) -> tuple:
    """(heute, Median, Perzentil, Jahre der Historie) für ein Multiple, sonst Nones."""
    mh = a.mh
    if mh.empty or name not in mh:
        return None, None, None, 0
    h = pd.to_numeric(mh[name].iloc[:-1], errors="coerce").dropna()
    h = h[(h > 0) & (h < 1000)]
    jetzt = zahl_oder_none(mh[name].iloc[-1])
    med, perz = k.median_perzentil(h, jetzt)
    jahre = round(k.jahre_zwischen(h.index[0], h.index[-1])) if len(h) > 1 else 0
    return jetzt, med, perz, jahre


def bewertung_multiples(a: Aktie) -> None:
    hist = a.mh
    if hist.empty:
        html(u.leer_html("Yahoo liefert für diesen Wert gerade keine Bewertungshistorie."))
        return
    aktuell = hist.iloc[-1]
    hist = hist.iloc[:-1]
    seit = hist.index[0].year if len(hist) else None
    zeilen, toene = {}, {}
    rendite_art = ("FCF-Rendite", "Dividendenrendite")
    for name in hist.columns:
        h = pd.to_numeric(hist[name], errors="coerce").dropna()
        h = h[(h > 0) & (h < 1000)]
        jetzt = zahl_oder_none(aktuell[name])
        if h.empty and jetzt is None:
            continue
        med, perz = k.median_perzentil(h, jetzt)
        fmt = (lambda v: u.p(v, 2)) if name in rendite_art else (lambda v: u.mult(v))
        rel = (jetzt / med - 1) if jetzt and med else None
        zeilen[name] = [fmt(jetzt), fmt(med), fmt(h.min()) if len(h) else "–", fmt(h.max()) if len(h) else "–",
                        f"{zahl(perz, 0)} %" if perz is not None else "–", u.vz(rel, 0)]
        guenstig = (rel is not None) and ((rel > 0) if name in rendite_art else (rel < 0))
        toene[name] = ["", "", "", "", "", "" if rel is None else ("plus" if guenstig else "minus")]
    spalten = ["Aktuell", f"Median seit {seit}", "Tief", "Hoch", "Perzentil", "gegen Median"]
    tab = pd.DataFrame(zeilen, index=spalten).T
    yahoo_lang = "KGV" in hist and ok(a.bh) and len(hist["KGV"].dropna()) and \
        (hist["KGV"].dropna().index.month % 3 == 0).all()
    stichtage = "Quartalsenden" if yahoo_lang else "Monatsenden"
    html(u.h_html(f"Bewertung von {a.name}",
                  f"Multiples heute im Vergleich zur eigenen Geschichte ({stichtage} seit {seit}). Perzentil 80 % heißt: "
                  f"teurer als an 80 % der {stichtage}. Grün: günstiger als üblich.", erst=True))
    kp = []
    for name in ("KGV", "KGV erwartet", "EV/EBIT", "KCV (Kurs/FCF)", "KUV", "Dividendenrendite"):
        if name in zeilen:
            kp.append(dict(l=name, w=zeilen[name][0], h=f"Median {zeilen[name][1]}, Perzentil {zeilen[name][4]}"))
    html(u.kpis_html(kp))
    html(u.tabelle_html(tab, toene=pd.DataFrame(toene, index=spalten).T))
    wahl = st.segmented_control("Verlauf", list(zeilen), default=next(iter(zeilen)), key="ab_b_mult",
                                label_visibility="collapsed") or next(iter(zeilen))
    s = pd.to_numeric(hist[wahl], errors="coerce").dropna()
    s = s[(s > 0) & (s < 1000)]
    if len(s) >= 2:
        prozent = wahl in rendite_art
        faktor = 100 if prozent else 1
        med = float(s.median()) * faktor
        fig = go.Figure(go.Scatter(x=s.index, y=s * faktor, mode="lines", line=dict(color=u.REIHEN["umsatz"], width=2),
                                   name=wahl, hovertemplate="%{x|%d.%m.%Y}: %{y:,.2f}<extra>" + wahl + "</extra>"))
        fig.add_hline(y=med, line_dash="dash", line_color=u.GRAU, line_width=1)
        fig.add_annotation(x=s.index[0], y=med, text=f"Median {zahl(med, 1)}", showarrow=False, xanchor="left",
                           yanchor="bottom", font=dict(size=11, color=u.GRAU))
        jetzt = zahl_oder_none(aktuell[wahl])
        if jetzt:
            fig.add_trace(go.Scatter(x=[s.index[-1] + pd.Timedelta(days=45)], y=[jetzt * faktor], mode="markers+text",
                                     text=[f"heute {zahl(jetzt * faktor, 1)}"], textposition="middle right",
                                     marker=dict(color=u.INK, size=9), hoverinfo="skip", cliponaxis=False))
        stil(fig, 320, prozent=prozent)
        fig.update_layout(margin=dict(l=8, r=80, t=18, b=36))
        diagramm(fig)
    html(u.fuss_html(("Historie laut Yahoo (Quartalsenden); KCV, EV/EBIT, FCF- und Dividendenrendite selbst berechnet "
                      if yahoo_lang else "Historie selbst berechnet: Monatsschlusskurs mal Aktienanzahl ")
                     + "zum zuletzt berichteten Geschäftsjahr. Heutige Werte auf Basis der letzten zwölf Monate."))


# ============================================================================
# Peers und Vergleich
# ============================================================================
def peer_ticker(a: Aktie) -> list:
    text = st.session_state.get("ab_peer_text", "")
    return [x for x in dict.fromkeys(x.strip().upper() for x in text.split(",") if x.strip()) if x != a.ticker]


def peers(a: Aktie) -> None:
    html(u.h_html(f"{a.name} im Vergleich", "Vergleichsunternehmen nach Branche vorgeschlagen. Ändere die Liste hier; "
                                             "sie gilt auch für die Bewertung.", erst=True))
    st.text_input("Vergleichsunternehmen (Yahoo-Ticker, durch Komma getrennt)", key="ab_peer_text")
    liste = peer_ticker(a)
    if not liste:
        html(u.leer_html("Keine Vergleichsunternehmen eingetragen."))
        return
    with st.spinner("Lade Daten der Vergleichsunternehmen …"):
        infos = td.infos([a.ticker] + liste[:10])
    zeilen, punkte_ = [], []
    for t_, i in infos.items():
        if not i:
            continue
        preis = zahl_oder_none(i.get("regularMarketPrice") or i.get("currentPrice"))
        divr = zahl_oder_none(i.get("trailingAnnualDividendRate"))
        z = {"Ticker": t_, "Name": i.get("shortName") or i.get("longName") or t_,
             "Börsenwert": zahl_oder_none(i.get("marketCap")), "Währung": i.get("currency", ""),
             "Umsatzwachstum": zahl_oder_none(i.get("revenueGrowth")),
             "Bruttomarge": zahl_oder_none(i.get("grossMargins")),
             "EBIT-Marge": zahl_oder_none(i.get("operatingMargins")),
             "Nettomarge": zahl_oder_none(i.get("profitMargins")), "ROE": zahl_oder_none(i.get("returnOnEquity")),
             "KGV": zahl_oder_none(i.get("trailingPE")), "KGV erw.": zahl_oder_none(i.get("forwardPE")),
             "EV/EBITDA": zahl_oder_none(i.get("enterpriseToEbitda")), "EV/Umsatz": zahl_oder_none(i.get("enterpriseToRevenue")),
             "KBV": zahl_oder_none(i.get("priceToBook")),
             "Div.-Rendite": divr / preis if divr and preis else None}
        zeilen.append(z)
    if not zeilen:
        html(u.leer_html(CRUMB))
        return
    df = pd.DataFrame(zeilen).set_index("Ticker")
    andere = df.drop(index=a.ticker, errors="ignore")
    prozent = ("Umsatzwachstum", "Bruttomarge", "EBIT-Marge", "Nettomarge", "ROE", "Div.-Rendite")
    faktoren = ("KGV", "KGV erw.", "EV/EBITDA", "EV/Umsatz", "KBV")
    median = {c: andere[c].median() for c in prozent + faktoren if c in andere}
    anzeige = pd.DataFrame(index=df.index)
    anzeige["Name"] = df["Name"]
    anzeige["Börsenwert"] = [f"{u.betrag(v, 1)} {w}" for v, w in zip(df["Börsenwert"], df["Währung"])]
    for c in prozent:
        anzeige[c] = df[c].map(lambda v: u.vz(v) if c == "Umsatzwachstum" else u.p(v))
    for c in faktoren:
        anzeige[c] = df[c].map(lambda v: u.mult(v))
    med_zeile = {"Name": "Median der Vergleichsunternehmen", "Börsenwert": ""}
    med_zeile.update({c: u.vz(median.get(c)) if c == "Umsatzwachstum" else u.p(median.get(c)) for c in prozent})
    med_zeile.update({c: u.mult(median.get(c)) for c in faktoren})
    anzeige.loc["Median"] = med_zeile
    anzeige = anzeige.reset_index().rename(columns={"index": "Ticker"}).set_index("Ticker")
    fett = (a.ticker, "Median")
    html(u.tabelle_html(anzeige, fett=fett))
    html(u.fuss_html("Kennzahlen der letzten zwölf Monate laut Yahoo. Umsatzwachstum: letztes Quartal zum Vorjahresquartal. "
                     "Börsenwert in der jeweiligen Handelswährung."))
    sicher("Streudiagramm", peer_streuung, a, df)


def peer_streuung(a: Aktie, df: pd.DataFrame) -> None:
    sub = df[["Name", "Umsatzwachstum", "EV/EBITDA"]].dropna()
    sub = sub[(sub["EV/EBITDA"] > 0) & (sub["EV/EBITDA"] < 100)]
    if len(sub) < 3:
        return
    html(u.h_html("Umsatzwachstum und EV/EBITDA", "Rechts unten: viel Wachstum für wenig Bewertung."))
    selbst = sub.index == a.ticker
    fig = go.Figure()
    for maske, farbe, groesse, name in ((~selbst, u.REIHEN["umsatz"], 11, "Vergleichsunternehmen"),
                                        (selbst, u.INK, 15, a.name)):
        s = sub[maske]
        if s.empty:
            continue
        fig.add_trace(go.Scatter(
            x=s["Umsatzwachstum"] * 100, y=s["EV/EBITDA"], mode="markers+text", text=list(s.index), name=name,
            textposition="top center", textfont=dict(size=11, color=u.TEXT), cliponaxis=False,
            marker=dict(color=farbe, size=groesse, line=dict(color="white", width=2)), customdata=s["Name"],
            hovertemplate="<b>%{customdata}</b><br>Umsatzwachstum %{x:+.1f} %<br>EV/EBITDA %{y:.1f}x<extra></extra>"))
    stil(fig, 380, legende=True, x_titel="Umsatzwachstum zum Vorjahresquartal", y_titel="EV/EBITDA")
    fig.update_xaxes(ticksuffix=" %")
    diagramm(fig)


def vergleich(a: Aktie) -> None:
    html(u.h_html(f"{a.name} im Vergleich zu Index und Wettbewerbern",
                  "Wertentwicklung mit wieder angelegten Dividenden, jeweils in der eigenen Handelswährung, "
                  "Startwert 100.", erst=True))
    c = st.columns([2, 3])
    zr = c[0].segmented_control("Zeitraum", ["1J", "3J", "5J", "10J", "Max"], default="5J", key="ab_v_zr",
                                label_visibility="collapsed") or "5J"
    extra = c[1].text_input("Weitere Ticker", key="ab_v_extra", placeholder="z. B. URTH, ^NDX, MSFT",
                            label_visibility="collapsed")
    liste = [a.ticker, a.index_ticker] + peer_ticker(a)[:4]
    liste += [x.strip().upper() for x in (extra or "").split(",") if x.strip()]
    liste = list(dict.fromkeys(liste))[:8]
    periode, intervall = {"1J": ("1y", "1d"), "3J": ("3y", "1d"), "5J": ("5y", "1wk"), "10J": ("10y", "1wk"),
                          "Max": ("max", "1mo")}[zr]
    with st.spinner("Lade Kurse …"):
        df = td.kurse(tuple(liste), periode, intervall)
    if not ok(df) or a.ticker not in df:
        html(u.leer_html("Yahoo hat die Kurse für den Vergleich gerade nicht geliefert."))
        return
    df = df.ffill()
    weg = [c_ for c_ in df.columns if df[c_].first_valid_index() > df.index[0] + (df.index[-1] - df.index[0]) * 0.3]
    if a.ticker in weg:
        weg = []
    df = df.drop(columns=weg)
    start = max(df[c_].first_valid_index() for c_ in df.columns)
    df = df.loc[start:]
    norm = df / df.iloc[0] * 100
    namen = {c_: (td.info(c_) or {}).get("shortName") or c_ for c_ in norm.columns
             if c_ not in (a.ticker, a.index_ticker)}
    namen.update({a.ticker: a.name, a.index_ticker: INDEX_NAMEN.get(a.index_ticker, a.index_ticker)})
    fig = go.Figure()
    reihenfolge = [c_ for c_ in norm.columns if c_ != a.ticker] + [a.ticker]
    farben = iter(VERGLEICH_FARBEN)
    for c_ in reihenfolge:
        selbst = c_ == a.ticker
        farbe = u.INK if selbst else next(farben, u.GRAU)
        fig.add_trace(go.Scatter(x=norm.index, y=norm[c_], mode="lines", name=namen.get(c_, c_),
                                 line=dict(color=farbe, width=2.6 if selbst else 1.6),
                                 hovertemplate="%{x|%d.%m.%Y}: %{y:,.1f}<extra>" + namen.get(c_, c_) + "</extra>"))
    stil(fig, 420, legende=True)
    fig.update_layout(hovermode="x unified")
    fig.add_hline(y=100, line_color=u.LINIE, line_width=1)
    diagramm(fig)
    if weg:
        html(u.fuss_html("Ohne " + ", ".join(weg) + ": zu kurze Kurshistorie für den Zeitraum."))
    # Kennzahlen je Reihe
    jahre = k.jahre_zwischen(norm.index[0], norm.index[-1])
    pro_jahr = {"1d": 252, "1wk": 52, "1mo": 12}[intervall]
    r = norm.pct_change().dropna()
    idx = a.index_ticker if a.index_ticker in r else None
    zeilen = {}
    for c_ in reihenfolge[::-1]:
        s = norm[c_]
        beta = (r[c_].cov(r[idx]) / r[idx].var()) if idx and c_ != idx and r[idx].var() > 0 else None
        korr = r[c_].corr(r[idx]) if idx and c_ != idx else None
        zeilen[namen.get(c_, c_)] = [u.vz(float(s.iloc[-1] / 100 - 1), 0), u.vz(k.cagr(100, float(s.iloc[-1]), jahre)),
                                     u.p(float(r[c_].std() * math.sqrt(pro_jahr))), u.vz(k.max_drawdown(s), 0),
                                     u.z(beta, 2) if beta is not None else "–", u.z(korr, 2) if korr is not None else "–"]
    tab = pd.DataFrame(zeilen, index=["Rendite", "Pro Jahr", "Volatilität", "Max. Drawdown",
                                      "Beta zum Index", "Korrelation"]).T
    html(u.tabelle_html(tab, fett=(a.name,)))


# ============================================================================
# Dividende
# ============================================================================
def dividende(a: Aktie) -> None:
    dv = a.div
    html(u.h_html(f"Dividende von {a.name}", f"Beträge je Aktie in {a.w}, laut Kurshistorie von Yahoo "
                                              "(nach Aktiensplits angepasst).", erst=True))
    if not dv["jahre_gezahlt"]:
        html(u.leer_html(f"{a.name} hat laut Yahoo bisher keine Dividende gezahlt."))
        return
    t = a.t
    quote = quote_fcf = None
    if not t.empty:
        letzte = t.iloc[-1]
        if not u.leer(letzte.get("ausschuettung")) and letzte.get("ausschuettung"):
            quote = k.teile(letzte["ausschuettung"], letzte.get("gewinn")) if (letzte.get("gewinn") or 0) > 0 else None
            quote_fcf = k.teile(letzte["ausschuettung"], letzte.get("fcf")) if (letzte.get("fcf") or 0) > 0 else None
    ex = epoche(a.info.get("exDividendDate"))
    kal = (a.termine or {}).get("kalender")
    if isinstance(kal, dict) and kal.get("Ex-Dividend Date"):
        try:
            ex = pd.Timestamp(kal["Ex-Dividend Date"]).date()
        except (ValueError, TypeError):
            pass
    vorw = a.preis("dividendRate")
    fwd = vorw / a.kurs if vorw and a.kurs else None
    if fwd and dv["rendite"] and not 0.3 < fwd / dv["rendite"] < 3:
        fwd = None
    kpis = [dict(l="Rendite", w=u.p(dv["rendite"], 2), h="Zahlungen der letzten 12 Monate zum Kurs"),
            dict(l="Dividende 12 Monate", w=zahl(dv['ttm'], 2),
                 h=(f"{a.w}, {dv['zahlungen_pro_jahr']} " + ("Zahlung" if dv["zahlungen_pro_jahr"] == 1 else "Zahlungen")
                    + " pro Jahr") if dv["zahlungen_pro_jahr"] else a.w)]
    if fwd:
        kpis.append(dict(l="Erwartete Rendite", w=u.p(fwd, 2), h=f"angekündigt {zahl(vorw, 2)} {a.w} pro Jahr"))
    kpis += [dict(l="Wachstum pro Jahr", w=u.vz(dv["wachstum_5j"]) if dv["wachstum_5j"] is not None else "–",
                  t=u.ton(dv["wachstum_5j"]), h="über die letzten 5 vollen Jahre"),
             dict(l="In Folge erhöht", w=f"{dv['erhoeht_in_folge']} Jahre", h=f"ohne Kürzung: {dv['ohne_kuerzung']} Jahre"),
             dict(l="Ausschüttungsquote", w=u.p(quote, 0), h=f"vom Free Cashflow: {u.p(quote_fcf, 0)}"),
             dict(l="Nächster Ex-Tag" if ex and ex >= date.today() else "Letzter Ex-Tag",
                  w=ex.strftime("%d.%m.%y") if ex else (f"{dv['letzte'][0]:%d.%m.%y}" if dv["letzte"] else "–"),
                  h=f"zuletzt {zahl(dv['letzte'][1], 4 if dv['letzte'][1] < 1 else 2)} {a.w}" if dv["letzte"] else "")]
    html(u.kpis_html(kpis))

    links, rechts = st.columns([2, 1], gap="large")
    with links:
        art = st.segmented_control("Darstellung", ["Betrag je Jahr", "Wachstum", "Rendite im Zeitverlauf"],
                                   default="Betrag je Jahr", key="ab_d_art", label_visibility="collapsed") or "Betrag je Jahr"
        sicher("Dividendendiagramm", dividenden_diagramm, a, art)
    with rechts:
        html('<div class="ab ak-h3">Monate mit Zahlung (Ex-Tag)</div>')
        html(u.monate_html(dv["monate"]))
        d_ = a.kurse["Dividends"]
        d_ = d_[d_ > 0].iloc[::-1].head(10)
        if len(d_):
            vorher = d_.shift(-1)
            tab = pd.DataFrame({"Betrag": [zahl(v, 4 if v < 1 else 2) for v in d_],
                                "Änderung": [u.vz(x / y - 1, 0) if y else "–" for x, y in zip(d_, vorher.fillna(0))]},
                               index=[f"{i:%d.%m.%Y}" for i in d_.index])
            tab.index.name = "Ex-Tag"
            html('<div class="ab ak-h3">Letzte Zahlungen</div>')
            html(u.tabelle_html(tab))


def dividenden_diagramm(a: Aktie, art: str) -> None:
    dv = a.div
    jahre = dv["jahre"]
    if jahre.empty:
        return
    heute = date.today()
    _, komplett = k.dividenden_jahre(a.kurse["Dividends"], heute)
    teilweise = [j == heute.year and not komplett for j in jahre.index]
    labels = [str(j) for j in jahre.index]
    if art == "Betrag je Jahr":
        fig = go.Figure(go.Bar(x=labels, y=jahre.values, marker=dict(
            color=u.REIHEN["ebit"], opacity=[0.6 if t_ else 1 for t_ in teilweise],
            pattern=dict(shape=["/" if t_ else "" for t_ in teilweise], fgcolor="white", size=7, solidity=0.3, fillmode="overlay")),
            hovertemplate=f"%{{x}}: %{{y:,.4f}} {a.w}<extra></extra>"))
        stil(fig, 340, y_titel=f"{a.w} je Aktie")
        unter = "Schraffiert: laufendes Jahr, noch nicht alle Zahlungen." if any(teilweise) else ""
    elif art == "Wachstum":
        voll = jahre[[not t_ for t_ in teilweise]]
        g = voll.pct_change().dropna() * 100
        fig = go.Figure(go.Bar(x=[str(j) for j in g.index], y=g.values,
                               marker=dict(color=[u.PLUS if v >= 0 else u.MINUS for v in g.values]),
                               hovertemplate="%{x}: %{y:+,.1f} %<extra></extra>"))
        stil(fig, 340, prozent=True)
        fig.add_hline(y=0, line_color=u.LINIE, line_width=1)
        unter = "Veränderung der Jahressumme gegenüber dem Vorjahr, nur volle Jahre."
    else:
        roll = a.kurse["Dividends"].rolling("365D").sum()
        r = (roll / a.close).resample("ME").last().dropna()
        r = r[r.index >= r.index[-1] - pd.DateOffset(years=15)]
        r = r[r > 0] * 100
        fig = go.Figure(go.Scatter(x=r.index, y=r.values, mode="lines", line=dict(color=u.REIHEN["ebit"], width=2),
                                   hovertemplate="%{x|%m.%Y}: %{y:,.2f} %<extra></extra>"))
        med = float(r.median()) if len(r) else None
        if med:
            fig.add_hline(y=med, line_dash="dash", line_color=u.GRAU, line_width=1)
            fig.add_annotation(x=r.index[0], y=med, text=f"Median {zahl(med, 2)} %", showarrow=False, xanchor="left",
                               yanchor="bottom", font=dict(size=11, color=u.GRAU))
        stil(fig, 340, prozent=True)
        unter = "Zahlungen der letzten 12 Monate zum Kurs, Monatsende."
    fig.update_layout(xaxis=dict(type="category") if art != "Rendite im Zeitverlauf" else {})
    diagramm(fig)
    if unter:
        html(u.fuss_html(unter))


# ============================================================================
# Prognose
# ============================================================================
def prognose(a: Aktie) -> None:
    an = a.analysten
    html(u.h_html(f"Prognose für {a.name}", "Konsens der Analysten laut Yahoo Finance.", erst=True))
    if not an:
        html(u.leer_html(CRUMB))
        return
    i = a.info
    ziele = an.get("kursziele") if isinstance(an.get("kursziele"), dict) else {}
    z = {}
    for k_, ersatz in (("low", "targetLowPrice"), ("mean", "targetMeanPrice"), ("median", "targetMedianPrice"),
                       ("high", "targetHighPrice")):
        v = zahl_oder_none(ziele.get(k_))
        z[k_] = v * a.faktor if v else a.preis(ersatz)
    potenzial = z["mean"] / a.kurs - 1 if z.get("mean") and a.kurs else None
    emp = an.get("empfehlungen")
    aktuell = {}
    if ok(emp):
        zeile = emp[emp["period"] == "0m"] if "period" in emp else emp.iloc[:1]
        aktuell = zeile.iloc[0].to_dict() if len(zeile) else {}
    n = sum(int(aktuell.get(x) or 0) for x in ("strongBuy", "buy", "hold", "sell", "strongSell"))
    kp = [dict(l="Ø Kursziel", w=zahl(z['mean']) if z.get("mean") else "–",
               h=f"{a.w}, Median {zahl(z['median'])}" if z.get("median") else a.w),
          dict(l="Potenzial", w=u.vz(potenzial), t=u.ton(potenzial), h="zum aktuellen Kurs"),
          dict(l="Empfehlung", w=EMPFEHLUNG_TEXT.get(i.get("recommendationKey", ""), "") or "–",
               h=f"Durchschnitt {zahl(zahl_oder_none(i.get('recommendationMean')), 1)} (1 = stark kaufen)"
               if i.get("recommendationMean") else ""),
          dict(l="Analysten", w=str(n) if n else "–", h="mit Empfehlung im laufenden Monat")]
    html(u.kpis_html(kp))
    c1, c2 = st.columns(2, gap="large")
    with c1:
        html('<div class="ab ak-h3">Empfehlungen</div>')
        html(u.empfehlung_html(aktuell) or u.leer_html("Keine Empfehlungen."))
        if ok(emp) and "period" in emp:
            verlauf = emp.set_index("period")[[c for c, _, _ in u.EMPFEHLUNG if c in emp]]
            verlauf.columns = [n_ for c, n_, _ in u.EMPFEHLUNG if c in emp]
            verlauf.index = [{"0m": "Aktuell", "-1m": "Vor 1 Monat", "-2m": "Vor 2 Monaten", "-3m": "Vor 3 Monaten"}
                             .get(x, x) for x in verlauf.index]
            html(u.tabelle_html(verlauf.map(lambda v: zahl(zahl_oder_none(v), 0))))
    with c2:
        html('<div class="ab ak-h3">Kursziele</div>')
        html(u.ziel_html(z.get("low"), z.get("mean"), z.get("high"), a.kurs, a.w) or u.leer_html("Keine Kursziele."))
    sicher("Schätzungen", schaetzungs_tabellen, a)
    sicher("Umsatz und Gewinn", berichtet_erwartet, a)
    sicher("Wachstum", wachstum_tabelle, a)
    schaetzungs_trend(a)
    sicher("Einstufungen", einstufungen, a)


def schaetzungs_tabellen(a: Aktie) -> None:
    an = a.analysten
    for key, titel, vorjahr in (("eps", "Gewinn je Aktie", "yearAgoEps"), ("umsatz", "Umsatz", "yearAgoRevenue")):
        df = an.get(key)
        if not ok(df):
            continue
        fmt = (lambda v: zahl(zahl_oder_none(v), 2)) if key == "eps" else (lambda v: u.betrag(zahl_oder_none(v), 2))
        out = pd.DataFrame(index=[ZEITRAUM_NAMEN.get(x, x) for x in df.index])
        for sp, name in (("avg", "Ø Schätzung"), ("low", "Tief"), ("high", "Hoch"), (vorjahr, "Vorjahr")):
            if sp in df:
                out[name] = [fmt(v) for v in df[sp]]
        if "growth" in df:
            out["Wachstum"] = [u.vz(v) if v is not None and -0.6 < v < 1.5 else "–"
                               for v in (zahl_oder_none(x) for x in df["growth"])]
        if "numberOfAnalysts" in df:
            out["Analysten"] = [zahl(zahl_oder_none(v), 0) for v in df["numberOfAnalysts"]]
        html(u.h_html(f"{titel}: Konsensschätzung", f"In {a.fin_w}." if key == "umsatz" else ""))
        html(u.tabelle_html(out))


def berichtet_erwartet(a: Aktie) -> None:
    t, sch = a.t, schaetzungen(a)
    if t.empty:
        return
    c1, c2 = st.columns(2, gap="large")
    for spalte, (feld, titel, farbe) in zip((c1, c2), (("umsatz", "Umsatz: berichtet und erwartet", u.REIHEN["umsatz"]),
                                                       ("eps", "Gewinn je Aktie: berichtet und erwartet",
                                                        u.REIHEN["gewinn"]))):
        ist = t[feld].dropna()
        x = [jahr_label(i) for i in ist.index]
        y = list(ist.values)
        lo, hi = [None] * len(y), [None] * len(y)
        for lab, e in sch.items():
            avg = e.get(f"{feld}_avg")
            if avg is None:
                continue
            x.append(lab)
            y.append(avg)
            lo.append(avg - (e.get(f"{feld}_low") or avg))
            hi.append((e.get(f"{feld}_high") or avg) - avg)
        if not y:
            continue
        faktor, einheit = (u.skala(y) if feld == "umsatz" else (1.0, ""))
        schaetz = [lab.endswith("e") for lab in x]
        fig = go.Figure(go.Bar(
            x=x, y=[v / faktor for v in y],
            error_y=dict(type="data", symmetric=False, array=[(v or 0) / faktor for v in hi],
                         arrayminus=[(v or 0) / faktor for v in lo], color=u.GRAU, thickness=1.2, width=5),
            marker=dict(color=farbe, opacity=[0.6 if s else 1 for s in schaetz],
                        pattern=dict(shape=["/" if s else "" for s in schaetz], fgcolor="white", size=7, solidity=0.3, fillmode="overlay")),
            hovertemplate=f"%{{x}}: %{{y:,.2f}} {einheit} {a.fin_w}<extra></extra>"))
        stil(fig, 300, y_titel=f"{einheit} {a.fin_w}".strip())
        fig.update_layout(xaxis=dict(type="category"))
        with spalte:
            html(u.h_html(titel, "Schraffiert: Konsens, Strich: Spanne der Schätzungen."))
            diagramm(fig)


def wachstum_tabelle(a: Aktie) -> None:
    df = (a.analysten or {}).get("wachstum")
    if not ok(df):
        return
    namen = {"stock": a.ticker, "industry": "Branche", "sector": "Sektor", "index": "Index"}
    out = pd.DataFrame(index=[ZEITRAUM_NAMEN.get(x, x) for x in df.index])
    for sp, n in namen.items():
        if sp in df and df[sp].notna().any():
            out[n] = [u.vz(zahl_oder_none(v)) for v in df[sp]]
    if out.empty:
        return
    html(u.h_html("Erwartetes Wachstum des Gewinns je Aktie", "Konsens im Vergleich zum Gesamtmarkt."))
    html(u.tabelle_html(out))


AKTION = {"up": "Hochgestuft", "down": "Herabgestuft", "main": "Bestätigt", "init": "Neu aufgenommen",
          "reit": "Bestätigt"}


def einstufungen(a: Aktie) -> None:
    df = (a.analysten or {}).get("einstufungen")
    if not ok(df):
        return
    df = df.sort_index(ascending=False).head(15)
    out = pd.DataFrame(index=[f"{i:%d.%m.%Y}" for i in df.index])
    out["Analysehaus"] = list(df.get("Firm", [""] * len(df)))
    out["Aktion"] = [AKTION.get(x, x) for x in df.get("Action", [""] * len(df))]
    out["Von"] = list(df.get("FromGrade", [""] * len(df)))
    out["Auf"] = list(df.get("ToGrade", [""] * len(df)))
    if "currentPriceTarget" in df:
        out["Kursziel"] = [zahl(zahl_oder_none(v) * a.faktor) if zahl_oder_none(v) else "–"
                           for v in df["currentPriceTarget"]]
    out.index.name = "Datum"
    html(u.h_html("Letzte Einstufungen"))
    html(u.tabelle_html(out))


# ============================================================================
# Ergebnisse und Berichte
# ============================================================================
def ergebnisse(a: Aktie) -> None:
    html(u.h_html(f"Ergebnisse von {a.name}", "Gewinn je Aktie je Quartal: erwartet und berichtet.", erst=True))
    hist = (a.analysten or {}).get("historie")
    dates = ad.quartalszahlen(a.ticker)
    if ok(hist):
        h = hist.copy().sort_index()
        x = [quartal_label(i) if isinstance(i, (pd.Timestamp, datetime, date)) else str(i) for i in h.index]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=x, y=h.get("epsEstimate"), mode="markers", name="Erwartet",
                                 marker=dict(size=13, color="white", line=dict(color=u.GRAU, width=2)),
                                 hovertemplate="Erwartet %{x}: %{y:,.2f}<extra></extra>"))
        schlag = (h.get("epsActual") >= h.get("epsEstimate")).tolist() if "epsActual" in h else []
        fig.add_trace(go.Scatter(x=x, y=h.get("epsActual"), mode="markers", name="Berichtet",
                                 marker=dict(size=13, color=[u.PLUS if s else u.MINUS for s in schlag],
                                             line=dict(color="white", width=2)),
                                 hovertemplate="Berichtet %{x}: %{y:,.2f}<extra></extra>"))
        stil(fig, 300, legende=True, y_titel=f"{a.fin_w} je Aktie")
        fig.update_layout(xaxis=dict(type="category"))
        diagramm(fig)
        out = pd.DataFrame(index=x)
        out["Erwartet"] = [zahl(zahl_oder_none(v), 2) for v in h.get("epsEstimate", [])]
        out["Berichtet"] = [zahl(zahl_oder_none(v), 2) for v in h.get("epsActual", [])]
        sp = h.get("surprisePercent")
        if sp is not None:
            out["Überraschung"] = [u.vz(zahl_oder_none(v)) for v in sp]
            toene = pd.DataFrame("", index=out.index, columns=out.columns)
            toene["Überraschung"] = [u.ton(zahl_oder_none(v)) for v in sp]
        else:
            toene = None
        html(u.tabelle_html(out.iloc[::-1], toene=toene.iloc[::-1] if toene is not None else None))
    elif ok(dates):
        pass
    else:
        html(u.leer_html(CRUMB))
    if ok(dates):
        df = dates.copy().sort_index(ascending=False)
        out = pd.DataFrame(index=[f"{pd.Timestamp(i):%d.%m.%Y}" for i in df.index])
        out["Erwartet"] = [zahl(zahl_oder_none(v), 2) for v in df.get("EPS Estimate", [None] * len(df))]
        out["Berichtet"] = [zahl(zahl_oder_none(v), 2) for v in df.get("Reported EPS", [None] * len(df))]
        if "Surprise(%)" in df:
            out["Überraschung"] = [u.vz((zahl_oder_none(v) or float("nan")) / 100) for v in df["Surprise(%)"]]
        out.index.name = "Termin"
        html(u.h_html("Termine der Quartalszahlen", "Vergangene und angekündigte Termine."))
        html(u.tabelle_html(out))
    sicher("Quartale", quartals_balken, a)


def quartals_balken(a: Aktie) -> None:
    fig = balken_ueg(a, quartal=True, hoehe=320)
    if fig is not None:
        html(u.h_html("Umsatz, EBIT, Gewinn je Quartal", "Die letzten Quartale laut Yahoo."))
        diagramm(fig)


def berichte(a: Aktie) -> None:
    html(u.h_html(f"Berichte und Termine von {a.name}", erst=True))
    kal = (a.termine or {}).get("kalender")
    zeilen = []
    if isinstance(kal, dict) and kal:
        ed = kal.get("Earnings Date")
        ed = ed if isinstance(ed, (list, tuple)) else [ed]
        ed = [u.datum(x) for x in ed if x is not None]
        zeilen.append(("Nächste Quartalszahlen", " bis ".join(dict.fromkeys(ed)) if ed else "–"))
        for lab, sp, fmt in (("Erwarteter Gewinn je Aktie", "Earnings Average", lambda v: zahl(v, 2)),
                             ("Spanne Gewinn je Aktie", None, None),
                             ("Erwarteter Umsatz", "Revenue Average", lambda v: u.betrag(v, 2) + " " + a.fin_w)):
            if sp and kal.get(sp) is not None:
                zeilen.append((lab, fmt(kal[sp])))
            elif sp is None and kal.get("Earnings Low") is not None and kal.get("Earnings High") is not None:
                zeilen.append((lab, f"{zahl(kal['Earnings Low'], 2)} bis {zahl(kal['Earnings High'], 2)}"))
        for lab, sp in (("Ex-Dividende", "Ex-Dividend Date"), ("Dividendenzahlung", "Dividend Date")):
            if kal.get(sp):
                zeilen.append((lab, u.datum(kal[sp])))
    else:
        termin = naechster_bericht(a)
        if termin:
            zeilen.append(("Nächste Quartalszahlen", termin))
    c1, c2 = st.columns([1.3, 1], gap="large")
    with c1:
        html(u.box_html("Termine", zeilen) if zeilen else u.leer_html(CRUMB))
        berichte_liste = (a.termine or {}).get("berichte")
        if isinstance(berichte_liste, dict):
            berichte_liste = berichte_liste.get("filings") or list(berichte_liste.values())
        if isinstance(berichte_liste, list) and berichte_liste:
            arten = {"10-K": "Jahresbericht", "10-Q": "Quartalsbericht", "8-K": "Ad-hoc-Meldung",
                     "DEF 14A": "Einladung zur Hauptversammlung", "20-F": "Jahresbericht", "6-K": "Meldung"}
            reihen, links = [], {}
            for b in berichte_liste[:25]:
                if not isinstance(b, dict):
                    continue
                titel = f"{b.get('type', '')}: {b.get('title', '')}".strip(": ")
                schluessel = f"{u.datum(b.get('date'))}  {titel}"
                reihen.append({"Bericht": schluessel, "Art": arten.get(b.get("type", ""), "")})
                links[schluessel] = b.get("edgarUrl", "")
            if reihen:
                tab = pd.DataFrame(reihen).set_index("Bericht")
                tab.index.name = "Datum und Bericht"
                html(u.h_html("Pflichtmitteilungen bei der SEC", "Nur für Unternehmen mit US-Börsennotierung."))
                html(u.tabelle_html(tab, links=links))
    with c2:
        web = a.info.get("website") or ""
        verweise = [("Yahoo Finance: Übersicht", f"https://finance.yahoo.com/quote/{a.ticker}"),
                    ("Yahoo Finance: Abschlüsse", f"https://finance.yahoo.com/quote/{a.ticker}/financials")]
        if web.startswith(("http://", "https://")):
            verweise.insert(0, ("Website und Investor Relations", web))
        if a.info.get("country") == "United States" or (a.termine or {}).get("berichte"):
            verweise.append(("SEC EDGAR", f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK="
                                          f"{a.ticker.split('.')[0]}&type=10-K"))
        html('<div class="ab ak-h3">Geschäftsberichte im Original</div>')
        st.markdown("\n".join(f"- [{n}]({url})" for n, url in verweise))


# ============================================================================
# Aktionärsstruktur
# ============================================================================
def aktionaere(a: Aktie) -> None:
    ak = a.aktionaere
    html(u.h_html(f"Wem {a.name} gehört", "Laut Pflichtmeldungen, wie Yahoo sie zusammenstellt (vor allem für "
                                         "US-Aktien vollständig).", erst=True))
    if not ak:
        html(u.leer_html(CRUMB))
    mh = ak.get("anteile") if ak else None
    c1, c2 = st.columns([1, 1.4], gap="large")
    with c1:
        if ok(mh) and "Value" in mh:
            v = {i: zahl_oder_none(x) for i, x in mh["Value"].items()}
            ins, inst = v.get("insidersPercentHeld"), v.get("institutionsPercentHeld")
            zeilen = []
            if ins is not None:
                zeilen.append(("Insider", ins, u.p(ins)))
            if inst is not None:
                zeilen.append(("Institutionen", inst, u.p(inst)))
            if ins is not None and inst is not None and ins + inst < 1:
                zeilen.append(("Übrige (vor allem Privatanleger)", 1 - ins - inst, u.p(1 - ins - inst)))
            html('<div class="ab ak-h3">Nach Art der Aktionäre</div>')
            html(u.balken_html(zeilen))
            n = v.get("institutionsCount")
            if n:
                html(u.fuss_html(f"{zahl(n, 0)} Institutionen melden Anteile."))
        sicher("Aktienanzahl", aktienanzahl, a)
    with c2:
        for key, titel in (("institutionen", "Größte institutionelle Aktionäre"), ("fonds", "Größte Fonds")):
            df = ak.get(key) if ak else None
            if not ok(df):
                continue
            out = pd.DataFrame(index=list(df.get("Holder", range(len(df)))))
            out["Anteil"] = [u.p(zahl_oder_none(x), 2) for x in df.get("pctHeld", [None] * len(df))]
            out["Aktien"] = [u.betrag(zahl_oder_none(x), 1) for x in df.get("Shares", [None] * len(df))]
            out["Wert"] = [u.betrag(zahl_oder_none(x), 1) for x in df.get("Value", [None] * len(df))]
            if "pctChange" in df:
                out["Veränderung"] = [u.vz(zahl_oder_none(x)) for x in df["pctChange"]]
            if "Date Reported" in df:
                out["Stand"] = [u.datum(x) for x in df["Date Reported"]]
            html(f'<div class="ab ak-h3">{titel}</div>')
            html(u.tabelle_html(out))
    df = ak.get("insider") if ak else None
    if ok(df):
        html(u.h_html("Käufe und Verkäufe von Insidern", "Letzte gemeldete Geschäfte von Vorstand, Aufsichtsrat und "
                                                         "Großaktionären."))
        df = df.head(15)
        out = pd.DataFrame(index=[u.datum(x) for x in df.get("Start Date", [None] * len(df))])
        out["Insider"] = list(df.get("Insider", [""] * len(df)))
        out["Position"] = list(df.get("Position", [""] * len(df)))
        out["Geschäft"] = [str(x or "") for x in df.get("Text", [""] * len(df))]
        out["Aktien"] = [u.betrag(zahl_oder_none(x), 1) for x in df.get("Shares", [None] * len(df))]
        out["Wert"] = [u.betrag(zahl_oder_none(x), 1) if zahl_oder_none(x) else "–" for x in df.get("Value", [None] * len(df))]
        out.index.name = "Datum"
        html(u.tabelle_html(out))


def aktienanzahl(a: Aktie) -> None:
    b = a.ab.get("bilanz_q")
    s = k.reihe(b, "aktien")
    if len(s) < 2:
        s = k.reihe(a.ab.get("bilanz_j"), "aktien")
    if len(s) < 2:
        return
    html('<div class="ab ak-h3">Aktien im Umlauf</div>')
    faktor, einheit = u.skala(s.values)
    fig = go.Figure(go.Scatter(x=s.index, y=s.values / faktor, mode="lines+markers",
                               line=dict(color=u.REIHEN["umsatz"], width=2), marker=dict(size=8),
                               hovertemplate=f"%{{x|%m/%Y}}: %{{y:,.3f}} {einheit} Aktien<extra></extra>"))
    stil(fig, 240, y_titel=f"{einheit} Stück")
    diagramm(fig)
    g = k.reihe_cagr(s)
    if g is not None:
        html(u.fuss_html(f"Veränderung {u.vz(g)} pro Jahr " + ("(Rückkäufe)" if g < 0 else "(Verwässerung)" if g > 0
                                                               else "")))


# ============================================================================
# Trading und Handelsplätze
# ============================================================================
def trading(a: Aktie) -> None:
    html(u.h_html(f"Handel mit {a.name}", "Kurse und Umsätze am Heimatmarkt laut Yahoo.", erst=True))
    kd = a.kurse
    if not ok(kd):
        html(u.leer_html("Yahoo hat gerade keine Kurse geliefert."))
        return
    letzte = kd.iloc[-1]
    vol3m = kd["Volume"].iloc[-63:].mean()
    umsatz3m = (kd["Volume"] * kd["Close"]).iloc[-63:].mean()
    j52 = k.ausschnitt(a.close, "1J")
    kp = [dict(l="Eröffnung", w=ui.kurs_text(a.preis("open") or float(letzte["Open"])), h=a.w),
          dict(l="Tageshoch", w=ui.kurs_text(a.preis("dayHigh") or float(letzte["High"])), h=a.w),
          dict(l="Tagestief", w=ui.kurs_text(a.preis("dayLow") or float(letzte["Low"])), h=a.w),
          dict(l="Volumen", w=u.betrag(zahl_oder_none(a.info.get("regularMarketVolume")) or float(letzte["Volume"]), 1),
               h=f"Ø 3 Monate {u.betrag(vol3m, 1)}"),
          dict(l="Ø Handelsumsatz", w=u.betrag(umsatz3m, 1), h=f"{a.w} pro Tag, letzte 3 Monate"),
          dict(l="Abstand zum 52-Wochen-Hoch", w=u.vz(float(a.close.iloc[-1] / j52.max() - 1)),
               h=f"Spanne {ui.kurs_text(float(j52.min()))} bis {ui.kurs_text(float(j52.max()))}")]
    html(u.kpis_html(kp))
    c1, c2 = st.columns([2, 1], gap="large")
    with c1:
        html('<div class="ab ak-h3">Volumen der letzten sechs Monate</div>')
        teil = kd.iloc[-126:]
        steigt = teil["Close"].diff().fillna(0) >= 0
        fig = go.Figure(go.Bar(x=teil.index, y=teil["Volume"], marker=dict(color=np.where(steigt, u.PLUS, u.MINUS).tolist(),
                                                                         opacity=0.6),
                               hovertemplate="%{x|%d.%m.%Y}: %{y:,.0f}<extra></extra>", name="Volumen"))
        fig.add_trace(go.Scatter(x=teil.index, y=teil["Volume"].rolling(20, min_periods=5).mean(), mode="lines",
                                 name="Ø 20 Tage", line=dict(color=u.INK, width=1.6),
                                 hovertemplate="Ø 20 Tage %{y:,.0f}<extra></extra>"))
        stil(fig, 300, legende=True)
        fig.update_layout(bargap=0.15, barcornerradius=0)
        diagramm(fig)
    with c2:
        i = a.info
        bid, ask = a.preis("bid"), a.preis("ask")
        html(u.box_html("Geld und Brief", [("Geld (Bid)", f"{ui.kurs_text(bid)} × {zahl(zahl_oder_none(i.get('bidSize')), 0)}"
                                             if bid else ""),
                                            ("Brief (Ask)", f"{ui.kurs_text(ask)} × {zahl(zahl_oder_none(i.get('askSize')), 0)}"
                                             if ask else ""),
                                            ("Spanne", u.p((ask - bid) / ask, 2) if bid and ask and ask > bid else ""),
                                            ("Streubesitz", u.betrag(zahl_oder_none(i.get("floatShares")), 1) + " Aktien"
                                             if i.get("floatShares") else "")]))
        short = zahl_oder_none(i.get("sharesShort"))
        if short:
            vorher = zahl_oder_none(i.get("sharesShortPriorMonth"))
            html(u.box_html("Leerverkäufe", [
                ("Leerverkaufte Aktien", u.betrag(short, 2)),
                ("Anteil am Streubesitz", u.p(zahl_oder_none(i.get("shortPercentOfFloat")), 2)),
                ("Tage zum Eindecken", zahl(zahl_oder_none(i.get("shortRatio")), 1)),
                ("Zum Vormonat", u.vz(short / vorher - 1) if vorher else ""),
                ("Stand", u.datum(epoche(i.get("dateShortInterest"))))]))
        else:
            html(u.box_html("Leerverkäufe", [], unter="Yahoo meldet Leerverkäufe nur für US-Aktien."))


def handelsplaetze(a: Aktie, wechseln: Callable) -> None:
    html(u.h_html(f"Wo {a.name} gehandelt wird", "Wertpapiere mit diesem Namen an anderen Börsen (Yahoo-Suche).",
                  erst=True))
    name = a.info.get("longName") or a.info.get("shortName") or a.name
    treffer = [q for q in ad.handelsplaetze(name) if q.get("quoteType") in ("EQUITY", None) and q.get("symbol")]
    if not treffer:
        html(u.leer_html("Die Yahoo-Suche hat keine weiteren Handelsplätze gefunden."))
        return
    df = pd.DataFrame([{"Symbol": q["symbol"], "Börse": q.get("exchDisp") or q.get("exchange") or "",
                        "Name": q.get("longname") or q.get("shortname") or ""} for q in treffer]).set_index("Symbol")
    kurse = td.kurse(tuple(df.index[:15]), "5d")
    if ok(kurse):
        df["Letzter Kurs"] = [ui.kurs_text(zahl_oder_none(kurse[s].dropna().iloc[-1])) if s in kurse and
                              kurse[s].notna().any() else "–" for s in df.index]
    html(u.tabelle_html(df, fett=(a.ticker,)))
    html(u.fuss_html("Kurse in der Währung des jeweiligen Handelsplatzes (an der Londoner Börse oft in Pence)."))
    c = st.columns([2, 1, 3], vertical_alignment="bottom")
    optionen = [s for s in df.index if s != a.ticker] or [a.ticker]
    if st.session_state.get("tb_ak_platz_wahl") not in optionen:
        st.session_state.pop("tb_ak_platz_wahl", None)
    wahl = c[0].selectbox("Handelsplatz ansehen", optionen, key="tb_ak_platz_wahl")
    c[1].button("Laden", key="tb_ak_platz", on_click=wechseln, args=(wahl,))


# ============================================================================
# Kredit und Risiko
# ============================================================================
def kredit(a: Aktie) -> None:
    t = a.t
    html(u.h_html(f"Bilanz und Kreditwürdigkeit von {a.name}", "Ratings der Agenturen liefert Yahoo nicht; hier die "
                                                              "Kennzahlen, auf die sie schauen.", erst=True))
    if t.empty:
        html(u.leer_html("Yahoo hat keine Bilanz geliefert."))
        return
    if a.finanz:
        html(u.leer_html("Bei Banken und Versicherern sind Schulden Teil des Geschäfts; Verschuldungskennzahlen sagen "
                         "dort wenig aus."))
    z = t.iloc[-1]
    ns = z.get("nettoschulden")
    kp = [dict(l="Nettoliquidität" if not u.leer(ns) and ns < 0 else "Nettoverschuldung",
               w=f"{u.betrag(abs(ns) if not u.leer(ns) else None, 1)}", h=a.fin_w),
          dict(l="Nettoschulden / EBITDA", w=u.leer(z.get("nettoschulden_ebitda")) and "–" or
               zahl(z["nettoschulden_ebitda"], 1) + "x", h="unter 2x gilt als solide"),
          dict(l="Zinsdeckung", w=u.leer(z.get("zinsdeckung")) and "–" or zahl(z["zinsdeckung"], 1) + "x",
               h="EBIT zu Zinsaufwand"),
          dict(l="Eigenkapitalquote", w=u.p(z.get("ek_quote")), h="Eigenkapital zu Bilanzsumme"),
          dict(l="Current Ratio", w=u.leer(z.get("current_ratio")) and "–" or zahl(z["current_ratio"], 2),
               h="kurzfristiges Vermögen zu kurzfr. Schulden"),
          dict(l="Verschuldungsgrad", w=u.p(z.get("verschuldungsgrad"), 0), h="Finanzschulden zu Eigenkapital")]
    html(u.kpis_html(kp))
    c1, c2 = st.columns([1.4, 1], gap="large")
    with c1:
        html('<div class="ab ak-h3">Schulden und Zahlungsmittel</div>')
        financials_diagramm(a, t, "Schulden und Cash", False)
        html('<div class="ab ak-h3">Altman Z-Score</div>')
        z_wert, zone = k.altman_z(a.ab, a.boersenwert / a.fx if a.boersenwert else None)
        if z_wert is None or a.finanz:
            html(u.leer_html("Nicht berechenbar (fehlende Bilanzposten oder Finanzunternehmen)."))
        else:
            html(u.kpis_html([dict(l="Z-Score", w=zahl(z_wert, 2), t={"sicher": "plus", "gefährdet": "minus"}.get(zone, ""),
                                   h=f"Zone: {zone} (über 2,99 sicher, unter 1,81 gefährdet)")]))
    with c2:
        fs, kriterien = k.piotroski(a.ab, a.t)
        html('<div class="ab ak-h3">Piotroski F-Score</div>')
        if fs is None:
            html(u.leer_html("Für den F-Score fehlen Angaben aus den letzten zwei Geschäftsjahren."))
        else:
            html(u.kpis_html([dict(l="Punkte", w=f"{fs} von 9", t="plus" if fs >= 7 else ("minus" if fs <= 3 else ""),
                                   h="7 bis 9: stark, 0 bis 3: schwach")]))
            html(u.liste_html([("✓" if erf else ("✗" if erf is False else "?"),
                                "plus" if erf else ("minus" if erf is False else "null"), txt)
                               for txt, erf in kriterien]))


def risiko(a: Aktie) -> None:
    html(u.h_html(f"Risiko von {a.name}", "Schwankung und Rückschläge des Kurses, Beta zum Index.", erst=True))
    s = a.total
    if len(s) < 60:
        html(u.leer_html("Zu wenige Kurse für Risikokennzahlen."))
        return
    idx = td.kurse((a.index_ticker,), "5y")
    try:
        b = k.beta(s, idx.iloc[:, 0]) if ok(idx) else None
    except Exception:
        b = None
    r1 = s.pct_change().dropna().iloc[-252:]
    kp = [dict(l="Volatilität 1 Jahr", w=u.p(k.volatilitaet(s)), h=f"3 Jahre: {u.p(k.volatilitaet(s, 756))}"),
          dict(l="Beta", w=u.z(b, 2) if b is not None else "–",
               h=f"zum {INDEX_NAMEN.get(a.index_ticker, a.index_ticker)}, 2 Jahre wöchentlich"
               + (f"; Yahoo: {zahl(zahl_oder_none(a.info.get('beta')), 2)}" if a.info.get("beta") else "")),
          dict(l="Max. Drawdown 5 Jahre", w=u.vz(k.max_drawdown(k.ausschnitt(s, "5J")), 0), t="minus",
               h=f"seit Beginn: {u.vz(k.max_drawdown(s), 0)}"),
          dict(l="Value at Risk (95 %)", w=u.vz(k.value_at_risk(s)), t="minus",
               h="an 1 von 20 Tagen mehr Verlust"),
          dict(l="Schlechtester Tag", w=u.vz(float(r1.min())), t="minus", h=f"am {r1.idxmin():%d.%m.%Y}, letzte 12 Monate")]
    html(u.kpis_html(kp))
    zr = st.segmented_control("Zeitraum", ["5J", "10J", "Max"], default="10J", key="ab_r_zr",
                              label_visibility="collapsed") or "10J"
    aus = k.ausschnitt(s, zr)
    dd = k.drawdown(aus) * 100
    dd = k.verdichten(dd.to_frame("dd"), 3000)["dd"]
    fig = go.Figure(go.Scatter(x=dd.index, y=dd.values, mode="lines", fill="tozeroy", line=dict(color=u.MINUS, width=1.2),
                               fillcolor="rgba(180,35,24,0.12)", hovertemplate="%{x|%d.%m.%Y}: %{y:,.1f} %<extra></extra>"))
    stil(fig, 300, prozent=True)
    html('<div class="ab ak-h3">Abstand zum bisherigen Höchststand (mit Dividenden)</div>')
    diagramm(fig)
    rv = s.pct_change().rolling(63).std() * math.sqrt(252) * 100
    rv = rv[rv.index >= aus.index[0]].dropna()
    if len(rv):
        rv = k.verdichten(rv.to_frame("v"), 1200)["v"]
        fig2 = go.Figure(go.Scatter(x=rv.index, y=rv.values, mode="lines", line=dict(color=u.REIHEN["umsatz"], width=1.6),
                                    hovertemplate="%{x|%d.%m.%Y}: %{y:,.1f} %<extra></extra>"))
        stil(fig2, 260, prozent=True)
        html('<div class="ab ak-h3">Schwankung im Zeitverlauf (3 Monate, auf ein Jahr hochgerechnet)</div>')
        diagramm(fig2)


# ============================================================================
# Management
# ============================================================================
RISIKO_NAMEN = [("overallRisk", "Gesamt"), ("auditRisk", "Prüfung und Rechnungslegung"), ("boardRisk", "Aufsichtsgremium"),
                ("compensationRisk", "Vergütung"), ("shareHolderRightsRisk", "Aktionärsrechte")]


def management(a: Aktie) -> None:
    i = a.info
    html(u.h_html(f"Management und Board von {a.name}", erst=True))
    leute = i.get("companyOfficers") or []
    if leute:
        out = pd.DataFrame(index=[p_.get("name", "") for p_ in leute])
        out["Funktion"] = [p_.get("title", "") for p_ in leute]
        out["Alter"] = [str(p_.get("age")) if p_.get("age") else (f"Jg. {p_['yearBorn']}" if p_.get("yearBorn") else "–")
                        for p_ in leute]
        bezahlt = [zahl_oder_none(p_.get("totalPay")) for p_ in leute]
        if any(bezahlt):
            out["Vergütung"] = [f"{u.betrag(v, 2)} {a.fin_w}" if v else "–" for v in bezahlt]
            jahr = next((p_.get("fiscalYear") for p_ in leute if p_.get("fiscalYear")), None)
        else:
            jahr = None
        out.index.name = "Name"
        html(u.tabelle_html(out))
        html(u.fuss_html("Vergütung laut Yahoo" + (f" für {jahr}" if jahr else "") + ", soweit gemeldet."))
    else:
        html(u.leer_html("Yahoo liefert gerade keine Angaben zum Management."))
    werte = [(n, zahl_oder_none(i.get(sp))) for sp, n in RISIKO_NAMEN]
    werte = [(n, v) for n, v in werte if v is not None]
    if werte:
        html(u.h_html("Governance-Risiko", "Bewertung von ISS auf einer Skala von 1 (geringes) bis 10 (hohes Risiko)."))
        html(u.balken_html([(n, v / 10, f"{zahl(v, 0)} von 10") for n, v in werte], farbe=u.REIHEN["umsatz"]))
        stand = epoche(i.get("governanceEpochDate"))
        if stand:
            html(u.fuss_html(f"Stand {stand:%d.%m.%Y}."))


# ============================================================================
# Verteiler
# ============================================================================
def zeigen(bereich: str, a: Aktie, zur_bewertung: Callable, wechseln: Callable) -> None:
    funktionen = {
        "Überblick": lambda: ueberblick(a, zur_bewertung), "Aktienkurs": lambda: aktienkurs(a),
        "Financials": lambda: financials(a), "Geschäftsmodell": lambda: geschaeftsmodell(a),
        "Peers": lambda: peers(a), "Vergleich": lambda: vergleich(a), "Dividende": lambda: dividende(a),
        "Prognose": lambda: prognose(a), "Ergebnisse": lambda: ergebnisse(a), "Berichte": lambda: berichte(a),
        "Aktionärsstruktur": lambda: aktionaere(a), "Trading": lambda: trading(a),
        "Handelsplätze": lambda: handelsplaetze(a, wechseln), "Kredit": lambda: kredit(a),
        "Risiko": lambda: risiko(a), "Management": lambda: management(a)}
    fn = funktionen.get(bereich)
    if fn is not None:
        sicher(bereich, fn)
