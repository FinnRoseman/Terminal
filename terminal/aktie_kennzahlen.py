"""Kennzahlen für die Aktienanalyse aus Kursen und Abschlüssen (ohne Streamlit und ohne Netzwerk, getestet).

Abschlüsse kommen als DataFrame mit Stichtagen als Zeilen (aufsteigend) und Positionen als Spalten
(Yahoo-Namen wie „Total Revenue“). Beträge bleiben in der Berichtswährung und in Einheiten (nicht Mio.).
"""
from __future__ import annotations

import math
from datetime import date
from typing import Optional

import numpy as np
import pandas as pd

ZEILEN = {
    # GuV
    "umsatz": ["Total Revenue", "Operating Revenue"],
    "brutto": ["Gross Profit"],
    "ebit": ["Operating Income", "EBIT", "Total Operating Income As Reported"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "gewinn": ["Net Income Common Stockholders", "Net Income",
               "Net Income From Continuing Operation Net Minority Interest"],
    "eps": ["Diluted EPS", "Basic EPS"],
    "vorsteuer": ["Pretax Income"],
    "steuern": ["Tax Provision"],
    "zinsaufwand": ["Interest Expense", "Interest Expense Non Operating"],
    "forschung": ["Research And Development"],
    "vertrieb_verwaltung": ["Selling General And Administration"],
    "aktien_verwaessert": ["Diluted Average Shares", "Basic Average Shares"],
    # Bilanz
    "aktiva": ["Total Assets"],
    "verbindlichkeiten": ["Total Liabilities Net Minority Interest"],
    "eigenkapital": ["Stockholders Equity", "Common Stock Equity"],
    "schulden": ["Total Debt"],
    "langfr_schulden": ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"],
    "cash": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "umlaufvermoegen": ["Current Assets"],
    "kurzfr_verbindlichkeiten": ["Current Liabilities"],
    "vorraete": ["Inventory"],
    "gewinnruecklagen": ["Retained Earnings"],
    "aktien": ["Ordinary Shares Number", "Share Issued"],
    # Kapitalfluss
    "cfo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure", "Purchase Of PPE"],
    "fcf": ["Free Cash Flow"],
    "dividenden": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
    "rueckkaeufe": ["Repurchase Of Capital Stock", "Common Stock Payments"],
    "abschreibungen": ["Depreciation And Amortization", "Depreciation Amortization Depletion",
                       "Reconciled Depreciation"],
    "sbc": ["Stock Based Compensation"],
}


def reihe(df: Optional[pd.DataFrame], schluessel: str) -> pd.Series:
    """Erste vorhandene Spalte zu einem Schlüssel aus ZEILEN, ohne Lücken."""
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for name in ZEILEN.get(schluessel, [schluessel]):
        if name in df.columns:
            s = pd.to_numeric(df[name], errors="coerce").dropna()
            if not s.empty:
                return s.sort_index()
    return pd.Series(dtype=float)


def letzte(df, schluessel: str, i: int = -1) -> Optional[float]:
    s = reihe(df, schluessel)
    if len(s) < abs(i) if i < 0 else len(s) <= i:
        return None
    return float(s.iloc[i])


def teile(a, b) -> Optional[float]:
    if a is None or b is None:
        return None
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return None
    if b == 0 or math.isnan(a) or math.isnan(b):
        return None
    return a / b


def cagr(anfang, ende, jahre) -> Optional[float]:
    if anfang is None or ende is None or not jahre or anfang <= 0 or ende <= 0:
        return None
    return (ende / anfang) ** (1 / jahre) - 1


def jahre_zwischen(a, b) -> float:
    return max((pd.Timestamp(b) - pd.Timestamp(a)).days / 365.25, 0.0)


def reihe_cagr(s: pd.Series) -> Optional[float]:
    """Jährliches Wachstum vom ersten zum letzten Wert einer Zeitreihe."""
    s = s.dropna()
    if len(s) < 2:
        return None
    return cagr(float(s.iloc[0]), float(s.iloc[-1]), jahre_zwischen(s.index[0], s.index[-1]))


# ----------------------------------------------------------------------------
# Jahreskennzahlen
# ----------------------------------------------------------------------------
def steuerquote(guv) -> float:
    q = teile(letzte(guv, "steuern"), letzte(guv, "vorsteuer"))
    return min(max(q, 0.0), 0.5) if q is not None else 0.25


def tabelle(ab: dict, quartal: bool = False) -> pd.DataFrame:
    """Kennzahlen je Geschäftsjahr (oder Quartal): Beträge, Margen, Renditen, Verschuldung."""
    g, b, c = (ab.get("guv_q"), ab.get("bilanz_q"), ab.get("cf_q")) if quartal else \
        (ab.get("guv_j"), ab.get("bilanz_j"), ab.get("cf_j"))
    werte = {k: reihe(df, k) for df, keys in ((g, ("umsatz", "brutto", "ebit", "ebitda", "gewinn", "eps",
                                                    "vorsteuer", "steuern", "zinsaufwand", "aktien_verwaessert")),
                                               (b, ("aktiva", "verbindlichkeiten", "eigenkapital", "schulden",
                                                    "langfr_schulden", "cash", "umlaufvermoegen",
                                                    "kurzfr_verbindlichkeiten", "aktien")),
                                               (c, ("cfo", "capex", "fcf", "dividenden", "rueckkaeufe", "sbc")))
             for k in keys}
    df = pd.DataFrame(werte)
    if df.empty:
        return df
    df = df.sort_index()
    df = df[df.notna().sum(axis=1) >= 3]  # Stichtage, zu denen Yahoo praktisch nichts liefert, weglassen
    if df.empty:
        return df
    if df["fcf"].isna().all() and not df["cfo"].isna().all():
        df["fcf"] = df["cfo"] + df["capex"].fillna(0)
    t = (df["steuern"] / df["vorsteuer"]).clip(0, 0.5).fillna(0.25)
    investiert = df["eigenkapital"] + df["schulden"].fillna(0) - df["cash"].fillna(0)
    df["bruttomarge"] = df["brutto"] / df["umsatz"]
    df["ebit_marge"] = df["ebit"] / df["umsatz"]
    df["nettomarge"] = df["gewinn"] / df["umsatz"]
    df["fcf_marge"] = df["fcf"] / df["umsatz"]
    df["roe"] = df["gewinn"] / df["eigenkapital"]
    df["roa"] = df["gewinn"] / df["aktiva"]
    df["roic"] = df["ebit"] * (1 - t) / investiert.where(investiert > 0)
    df["roce"] = df["ebit"] / (df["aktiva"] - df["kurzfr_verbindlichkeiten"]).where(lambda x: x > 0)
    df["ek_quote"] = df["eigenkapital"] / df["aktiva"]
    df["nettoschulden"] = df["schulden"] - df["cash"]
    df["nettoschulden_ebitda"] = df["nettoschulden"] / df["ebitda"].where(df["ebitda"] > 0)
    df["zinsdeckung"] = df["ebit"] / df["zinsaufwand"].abs().where(df["zinsaufwand"].abs() > 0)
    df["current_ratio"] = df["umlaufvermoegen"] / df["kurzfr_verbindlichkeiten"]
    df["verschuldungsgrad"] = df["schulden"] / df["eigenkapital"].where(df["eigenkapital"] > 0)
    df["cash_conversion"] = df["fcf"] / df["gewinn"].where(df["gewinn"] > 0)
    df["ausschuettung"] = -df["dividenden"].fillna(0)
    df["rueckkauf"] = -df["rueckkaeufe"].fillna(0)
    return df.replace([np.inf, -np.inf], np.nan)


def split_bereinigen(t: pd.DataFrame, splits: Optional[pd.Series], aktien_jetzt: Optional[float]) -> pd.DataFrame:
    """Gewinn je Aktie und Aktienanzahl älterer Abschlüsse auf den heutigen Stand nach Aktiensplits bringen.

    Yahoo liefert Abschlüsse oft so, wie sie berichtet wurden, Kurse und Dividenden aber nach Splits angepasst.
    Angepasst wird nur, wenn die Aktienanzahl des Abschlusses mal dem Splitfaktor zur heutigen Anzahl passt
    (sonst hat Yahoo den Abschluss schon angepasst).
    """
    if t is None or t.empty or splits is None or aktien_jetzt is None or aktien_jetzt <= 0:
        return t
    s = pd.to_numeric(splits, errors="coerce").dropna()
    s = s[s > 0]
    if s.empty:
        return t
    t = t.copy()
    for ts in t.index:
        spaeter = s[s.index > ts]
        faktor = float(np.prod(spaeter.values)) if len(spaeter) else 1.0
        if abs(faktor - 1) < 1e-9:
            continue
        ref = t.at[ts, "aktien"] if "aktien" in t and pd.notna(t.at[ts, "aktien"]) else None
        if ref is None and "aktien_verwaessert" in t and pd.notna(t.at[ts, "aktien_verwaessert"]):
            ref = t.at[ts, "aktien_verwaessert"]
        if not ref or abs(aktien_jetzt / ref / faktor - 1) > 0.35:
            continue
        for sp in ("aktien", "aktien_verwaessert"):
            if sp in t:
                t.at[ts, sp] = t.at[ts, sp] * faktor
        if "eps" in t:
            t.at[ts, "eps"] = t.at[ts, "eps"] / faktor
    return t


def multiples_eigen(close: pd.Series, t: pd.DataFrame, fx: float = 1.0,
                    aktien_jetzt: Optional[float] = None) -> pd.DataFrame:
    """Multiples zum Monatsende aus Kurs mal Aktienanzahl und dem zuletzt abgeschlossenen Geschäftsjahr.

    close in Handelswährung, t aus ``tabelle`` (Berichtswährung, fx rechnet in die Handelswährung um).
    aktien_jetzt: heutige Anzahl in der Gattung des Kurses. Weicht die Anzahl im Abschluss um mehr als den Faktor 2
    ab (z. B. Berkshire: Yahoo zählt in A-Aktien, der Kurs ist der der B-Aktie), wird sie darauf umgerechnet."""
    if t is None or t.empty or close is None or close.dropna().empty:
        return pd.DataFrame()
    m = close.dropna().resample("ME").last()
    m = m[m.index >= t.index[0]]
    if m.empty:
        return pd.DataFrame()
    a = t.sort_index().reindex(m.index, method="ffill")
    aktien = a["aktien"].fillna(a["aktien_verwaessert"])
    zuletzt = aktien.dropna()
    if aktien_jetzt and len(zuletzt) and zuletzt.iloc[-1] > 0:
        r = aktien_jetzt / float(zuletzt.iloc[-1])
        if r > 2 or r < 0.5:
            aktien = aktien * r
    mk = m * aktien
    ev = mk + a["nettoschulden"].fillna(0) * fx

    def pos(x):
        return (x * fx).where(x > 0)

    out = pd.DataFrame({
        "KGV": mk / pos(a["gewinn"]), "KUV": mk / pos(a["umsatz"]), "KBV": mk / pos(a["eigenkapital"]),
        "EV/Umsatz": ev / pos(a["umsatz"]), "EV/EBITDA": ev / pos(a["ebitda"]), "EV/EBIT": ev / pos(a["ebit"]),
        "KCV (Kurs/FCF)": mk / pos(a["fcf"]), "FCF-Rendite": a["fcf"] * fx / mk}, index=m.index)
    return out.replace([np.inf, -np.inf], np.nan).dropna(how="all")


def veraenderung(df: pd.DataFrame, spalte: str) -> Optional[float]:
    """Veränderung des letzten Werts gegenüber dem vorletzten (relativ)."""
    if spalte not in df:
        return None
    s = df[spalte].dropna()
    if len(s) < 2 or s.iloc[-2] == 0:
        return None
    return float(s.iloc[-1] / abs(s.iloc[-2]) - (1 if s.iloc[-2] > 0 else -1))


def ttm(df_q: Optional[pd.DataFrame], schluessel: str) -> Optional[float]:
    """Summe der letzten vier Quartale (für GuV- und Kapitalflusspositionen)."""
    s = reihe(df_q, schluessel)
    if len(s) < 4:
        return None
    return float(s.iloc[-4:].sum())


# ----------------------------------------------------------------------------
# Qualität und Ausfallrisiko
# ----------------------------------------------------------------------------
def piotroski(ab: dict, t: Optional[pd.DataFrame] = None) -> tuple:
    """Piotroski F-Score (0–9) aus den letzten zwei Geschäftsjahren. Gibt (Punkte, [(Kriterium, erfüllt)]) zurück.
    t: schon berechnete (nach Splits bereinigte) Jahrestabelle, sonst wird sie aus ab gebildet."""
    t = tabelle(ab) if t is None else t
    if len(t) < 2:
        return None, []
    a, v = t.iloc[-1], t.iloc[-2]

    def pruef(x):
        return None if x is None or (isinstance(x, float) and math.isnan(x)) else bool(x)

    def wert(x):
        return None if x is None or pd.isna(x) else float(x)

    roa_a, roa_v = wert(a["roa"]), wert(v["roa"])
    hebel_a = teile(wert(a["langfr_schulden"]) or 0.0, wert(a["aktiva"]))
    hebel_v = teile(wert(v["langfr_schulden"]) or 0.0, wert(v["aktiva"]))
    umschlag_a, umschlag_v = teile(wert(a["umsatz"]), wert(a["aktiva"])), teile(wert(v["umsatz"]), wert(v["aktiva"]))
    kriterien = [
        ("Gewinn im letzten Jahr (Gesamtkapitalrendite positiv)", pruef(roa_a > 0 if roa_a is not None else None)),
        ("Operativer Cashflow positiv", pruef(wert(a["cfo"]) > 0 if wert(a["cfo"]) is not None else None)),
        ("Gesamtkapitalrendite gestiegen", pruef(roa_a > roa_v if None not in (roa_a, roa_v) else None)),
        ("Cashflow höher als Gewinn", pruef(wert(a["cfo"]) > wert(a["gewinn"])
                                           if None not in (wert(a["cfo"]), wert(a["gewinn"])) else None)),
        ("Langfristige Schulden im Verhältnis gesunken", pruef(hebel_a <= hebel_v
                                                             if None not in (hebel_a, hebel_v) else None)),
        ("Liquidität (Current Ratio) gestiegen", pruef(wert(a["current_ratio"]) > wert(v["current_ratio"])
                                                       if None not in (wert(a["current_ratio"]),
                                                                       wert(v["current_ratio"])) else None)),
        ("Keine neuen Aktien ausgegeben", pruef(wert(a["aktien"]) <= wert(v["aktien"]) * 1.005
                                                if None not in (wert(a["aktien"]), wert(v["aktien"])) else None)),
        ("Bruttomarge gestiegen", pruef(wert(a["bruttomarge"]) > wert(v["bruttomarge"])
                                        if None not in (wert(a["bruttomarge"]), wert(v["bruttomarge"])) else None)),
        ("Kapitalumschlag gestiegen", pruef(umschlag_a > umschlag_v if None not in (umschlag_a, umschlag_v) else None)),
    ]
    bewertet = [k for k in kriterien if k[1] is not None]
    if len(bewertet) < 6:
        return None, kriterien
    return sum(1 for _, ok in bewertet if ok), kriterien


def altman_z(ab: dict, boersenwert: Optional[float]) -> tuple:
    """Altman Z-Score (Originalformel). Gibt (Z, Einordnung) zurück; für Banken und Versicherer nicht aussagekräftig."""
    t = tabelle(ab)
    if t.empty or not boersenwert:
        return None, ""
    a = t.iloc[-1]
    ta = a.get("aktiva")
    if ta is None or pd.isna(ta) or ta <= 0:
        return None, ""
    ab_b = ab.get("bilanz_j")
    wc = teile(None, None)
    um, kv = a.get("umlaufvermoegen"), a.get("kurzfr_verbindlichkeiten")
    if pd.notna(um) and pd.notna(kv):
        wc = um - kv
    re_ = letzte(ab_b, "gewinnruecklagen")
    tl = a.get("verbindlichkeiten")
    teile_ = [wc, re_, a.get("ebit"), tl, a.get("umsatz")]
    if any(x is None or pd.isna(x) for x in teile_) or tl <= 0:
        return None, ""
    z = 1.2 * wc / ta + 1.4 * re_ / ta + 3.3 * a["ebit"] / ta + 0.6 * boersenwert / tl + 1.0 * a["umsatz"] / ta
    zone = "sicher" if z > 2.99 else ("Graubereich" if z >= 1.81 else "gefährdet")
    return float(z), zone


# ----------------------------------------------------------------------------
# Kurse
# ----------------------------------------------------------------------------
ZEITRAEUME = {"1W": 7, "1M": 30, "3M": 91, "6M": 182, "YTD": None, "1J": 365, "3J": 3 * 365, "5J": 5 * 365,
              "10J": 3652, "Max": 0}


def ab_datum(index: pd.DatetimeIndex, schluessel: str) -> pd.Timestamp:
    ende = index[-1]
    if schluessel == "Max":
        return index[0]
    if schluessel == "YTD":
        return pd.Timestamp(ende.year, 1, 1)
    return ende - pd.Timedelta(days=ZEITRAEUME[schluessel])


def ausschnitt(s: pd.Series, schluessel: str) -> pd.Series:
    s = s.dropna()
    if s.empty:
        return s
    start = ab_datum(s.index, schluessel)
    vorher = s[s.index < start]
    if schluessel == "YTD" and not vorher.empty:  # Bezug: letzter Schlusskurs des Vorjahres
        return s[s.index >= vorher.index[-1]]
    return s[s.index >= start]


def wertentwicklung(s: pd.Series, schluessel: str) -> Optional[float]:
    a = ausschnitt(s, schluessel)
    if len(a) < 2 or a.iloc[0] <= 0:
        return None
    if schluessel not in ("Max", "YTD") and (a.index[0] - ab_datum(s.dropna().index, schluessel)).days > 10:
        return None  # nicht genug Historie für den Zeitraum
    return float(a.iloc[-1] / a.iloc[0] - 1)


def drawdown(s: pd.Series) -> pd.Series:
    s = s.dropna()
    return s / s.cummax() - 1


def max_drawdown(s: pd.Series) -> Optional[float]:
    s = s.dropna()
    return float(drawdown(s).min()) if len(s) > 1 else None


def volatilitaet(s: pd.Series, tage: Optional[int] = 252) -> Optional[float]:
    r = np.log(s.dropna()).diff().dropna()
    if tage:
        r = r.iloc[-tage:]
    return float(r.std() * math.sqrt(252)) if len(r) > 20 else None


def value_at_risk(s: pd.Series, quantil: float = 0.05, tage: int = 252) -> Optional[float]:
    r = s.dropna().pct_change().dropna().iloc[-tage:]
    return float(r.quantile(quantil)) if len(r) > 20 else None


def beta(s: pd.Series, markt: pd.Series, tage: int = 252 * 2) -> Optional[float]:
    """Beta aus Wochenrenditen (weniger Rauschen durch unterschiedliche Handelszeiten)."""
    df = pd.concat([s, markt], axis=1).dropna()
    df = df[df.index >= df.index[-1] - pd.Timedelta(days=int(tage * 365 / 252))] if len(df) else df
    w = df.resample("W-FRI").last().pct_change().dropna()
    if len(w) < 26 or w.iloc[:, 1].var() == 0:
        return None
    return float(w.iloc[:, 0].cov(w.iloc[:, 1]) / w.iloc[:, 1].var())


def gleitender_schnitt(s: pd.Series, tage: int) -> pd.Series:
    return s.rolling(tage, min_periods=max(5, tage // 2)).mean()


def verdichten(df: pd.DataFrame, max_punkte: int = 1500):
    """Lange Reihen für Diagramme auf Wochen- oder Monatswerte verdichten (Schlusskurs, Volumen als Summe)."""
    if len(df) <= max_punkte:
        return df
    regel = "W-FRI" if len(df) / 5 <= max_punkte else "ME"
    agg = {c: ("sum" if c in ("Volume", "Dividends") else "last") for c in df.columns}
    return df.resample(regel).agg(agg).dropna(how="all")


# ----------------------------------------------------------------------------
# Dividenden
# ----------------------------------------------------------------------------
def dividenden_jahre(div: pd.Series, heute: Optional[date] = None) -> tuple:
    """Summe je Kalenderjahr und ob das laufende Jahr schon vollständig ist (so viele Zahlungen wie im Vorjahr)."""
    d = div[div > 0].dropna() if div is not None else pd.Series(dtype=float)
    if d.empty:
        return pd.Series(dtype=float), False
    heute = heute or date.today()
    jahre = d.groupby(d.index.year).sum()
    anzahl = d.groupby(d.index.year).count()
    komplett = (heute.year in anzahl.index and (heute.year - 1) in anzahl.index
                and anzahl[heute.year] >= anzahl[heute.year - 1])
    return jahre, bool(komplett)


def dividenden_kennzahlen(div: pd.Series, kurs: Optional[float], heute: Optional[date] = None) -> dict:
    heute = heute or date.today()
    d = div[div > 0].dropna() if div is not None else pd.Series(dtype=float)
    out = {"ttm": None, "rendite": None, "jahre_gezahlt": 0, "zahlungen_pro_jahr": None, "erhoeht_in_folge": 0,
           "ohne_kuerzung": 0, "wachstum_5j": None, "monate": [], "letzte": None, "jahre": pd.Series(dtype=float)}
    if d.empty:
        return out
    grenze = pd.Timestamp(heute) - pd.Timedelta(days=365)
    out["ttm"] = float(d[d.index > grenze].sum())
    out["rendite"] = teile(out["ttm"], kurs)
    jahre, komplett = dividenden_jahre(d, heute)
    voll = jahre if komplett else jahre[jahre.index < heute.year]
    out["jahre"] = jahre
    out["jahre_gezahlt"] = int(len(jahre))
    if len(voll):
        letztes = voll.index[-1]
        out["zahlungen_pro_jahr"] = int(d[d.index.year == letztes].count())
    werte = voll.tolist()
    erhoeht = ohne = 0
    for i in range(len(werte) - 1, 0, -1):
        if werte[i] > werte[i - 1] * 1.0001:
            erhoeht += 1
        else:
            break
    for i in range(len(werte) - 1, 0, -1):
        if werte[i] >= werte[i - 1] * 0.999:
            ohne += 1
        else:
            break
    out["erhoeht_in_folge"], out["ohne_kuerzung"] = erhoeht, ohne
    if len(voll) >= 6 and (voll.index[-1] - voll.index[-6]) == 5:
        out["wachstum_5j"] = cagr(float(voll.iloc[-6]), float(voll.iloc[-1]), 5)
    out["monate"] = sorted({ts.month for ts in d[d.index > grenze].index})
    out["letzte"] = (d.index[-1], float(d.iloc[-1]))
    return out


# ----------------------------------------------------------------------------
# Bewertung
# ----------------------------------------------------------------------------
def median_perzentil(hist: pd.Series, aktuell: Optional[float]) -> tuple:
    """Median der Historie und Perzentil des aktuellen Werts (Anteil der Werte darunter, in %)."""
    h = pd.to_numeric(hist, errors="coerce").dropna()
    h = h[h > 0]
    if h.empty or aktuell is None or pd.isna(aktuell):
        return None, None
    return float(h.median()), float((h < aktuell).mean() * 100)


def groessenklasse(boersenwert_usd: Optional[float]) -> str:
    if not boersenwert_usd:
        return ""
    for grenze, name in ((2e11, "Mega Cap"), (1e10, "Large Cap"), (2e9, "Mid Cap"), (3e8, "Small Cap")):
        if boersenwert_usd >= grenze:
            return name
    return "Micro Cap"


def gross(x, waehrung: str = "", d: int = 2) -> str:
    """Große Beträge lesbar: 14,82 Bio. / 900,3 Mrd. / 12,5 Mio."""
    from bewertung.design import zahl
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    a = abs(float(x))
    for faktor, einheit in ((1e12, "Bio."), (1e9, "Mrd."), (1e6, "Mio."), (1e3, "Tsd.")):
        if a >= faktor:
            text = f"{zahl(float(x) / faktor, d)} {einheit}"
            break
    else:
        text = zahl(float(x), d)
    return f"{text} {waehrung}".strip()
