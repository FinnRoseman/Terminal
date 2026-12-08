"""Bewertungsmethoden – dieselbe Logik wie im Excel-Modell.

Alle Funktionen rechnen in Mio. bzw. je Aktie in Berichtswährung.
Ergebnisse je Aktie werden erst in der Oberfläche in die Handelswährung umgerechnet.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import pandas as pd

JAHRE = 5


@dataclass
class Prognose:
    """Annahmen für die fünf Prognosejahre (Quoten als Dezimalzahl)."""
    wachstum: list
    ebitda_marge: list
    abschreibung_quote: list
    capex_quote: list
    nwc_quote: list
    steuersatz: list
    zins: list            # Zinsergebnis netto, Aufwand positiv (Mio.)
    nettokredit: Optional[list] = None  # Nettokreditaufnahme (Mio.), nur FCFE; None = konstante FK-Quote
    minderheiten_quote: float = 0.0


def projektion(umsatz0: float, nwc0: float, p: Prognose, wd_quote: float = 0.0) -> pd.DataFrame:
    """Fünfjahresplanung mit FCFF und FCFE (Zeilen = Jahre 1..5)."""
    zeilen = []
    umsatz, nwc_vorher = umsatz0, nwc0
    for t in range(JAHRE):
        umsatz = umsatz * (1 + p.wachstum[t])
        ebitda = umsatz * p.ebitda_marge[t]
        da = umsatz * p.abschreibung_quote[t]
        ebit = ebitda - da
        steuer_ebit = max(0.0, ebit) * p.steuersatz[t]
        nopat = ebit - steuer_ebit
        capex = umsatz * p.capex_quote[t]
        nwc = umsatz * p.nwc_quote[t]
        d_nwc = nwc - nwc_vorher
        nwc_vorher = nwc
        fcff = nopat + da - capex - d_nwc
        ebt = ebit - p.zins[t]
        jue = (ebt - max(0.0, ebt) * p.steuersatz[t]) * (1 - p.minderheiten_quote)
        richtwert = wd_quote * (capex - da + d_nwc)
        nk = p.nettokredit[t] if p.nettokredit is not None else richtwert
        fcfe = jue + da - capex - d_nwc + nk
        zeilen.append({
            "Jahr": t + 1, "Umsatz": umsatz, "EBITDA": ebitda, "Abschreibungen": da, "EBIT": ebit,
            "Steuern auf EBIT": steuer_ebit, "NOPAT": nopat, "Capex": capex, "Zunahme NWC": d_nwc,
            "FCFF": fcff, "Zinsergebnis": p.zins[t], "Jahresüberschuss": jue,
            "Nettokreditaufnahme": nk, "FCFE": fcfe,
            "Richtwert Nettokredit": richtwert,
        })
    return pd.DataFrame(zeilen).set_index("Jahr")


def _perioden(mid_year: bool) -> np.ndarray:
    t = np.arange(1, JAHRE + 1, dtype=float)
    return t - 0.5 if mid_year else t


def barwert_reihe(cf: np.ndarray, r: float, mid_year: bool) -> float:
    return float(np.sum(cf / (1 + r) ** _perioden(mid_year)))


@dataclass
class DCFErgebnis:
    wert_je_aktie: float
    eigenkapitalwert: float
    unternehmenswert: Optional[float]
    barwert_prognose: float
    barwert_endwert: float
    endwert: float
    anteil_endwert: float
    implizites_exit_multiple: Optional[float] = None


def dcf_fcff(proj: pd.DataFrame, wacc: float, g: float, bruecke: float, aktien: float,
             mid_year: bool = True, exit_multiple: Optional[float] = None) -> Optional[DCFErgebnis]:
    """Unternehmenswert aus FCFF (WACC) − Brücke = Eigenkapitalwert je Aktie."""
    if wacc <= g or aktien <= 0:
        return None
    cf = proj["FCFF"].to_numpy()
    pv = barwert_reihe(cf, wacc, mid_year)
    if exit_multiple:
        tv = float(proj["EBITDA"].iloc[-1]) * exit_multiple
    else:
        tv = float(cf[-1]) * (1 + g) / (wacc - g)
    pv_tv = tv / (1 + wacc) ** JAHRE
    ev = pv + pv_tv
    eq = ev - bruecke
    ebitda5 = float(proj["EBITDA"].iloc[-1])
    impl = (float(cf[-1]) * (1 + g) / (wacc - g)) / ebitda5 if ebitda5 > 0 else None
    return DCFErgebnis(eq / aktien, eq, ev, pv, pv_tv, tv, pv_tv / ev if ev else 0.0, impl)


def dcf_fcfe(proj: pd.DataFrame, ke: float, g: float, aktien: float, mid_year: bool = True) -> Optional[DCFErgebnis]:
    """Eigenkapitalwert direkt aus FCFE, abgezinst mit Eigenkapitalkosten."""
    if ke <= g or aktien <= 0:
        return None
    cf = proj["FCFE"].to_numpy()
    pv = barwert_reihe(cf, ke, mid_year)
    tv = float(cf[-1]) * (1 + g) / (ke - g)
    pv_tv = tv / (1 + ke) ** JAHRE
    eq = pv + pv_tv
    return DCFErgebnis(eq / aktien, eq, None, pv, pv_tv, tv, pv_tv / eq if eq else 0.0)


def ddm(d0: float, wachstum: list, ke: float, g: float) -> Optional[DCFErgebnis]:
    """Mehrstufiges Dividendenmodell je Aktie (Zahlung jeweils am Jahresende)."""
    if ke <= g or d0 <= 0:
        return None
    d, pv = d0, 0.0
    for t in range(JAHRE):
        d *= 1 + wachstum[t]
        pv += d / (1 + ke) ** (t + 1)
    tv = d * (1 + g) / (ke - g)
    pv_tv = tv / (1 + ke) ** JAHRE
    wert = pv + pv_tv
    return DCFErgebnis(wert, wert, None, pv, pv_tv, tv, pv_tv / wert if wert else 0.0)


def residual_income(bv0: float, roe: list, ausschuettung: list, ke: float, g: float,
                    aktien: float) -> Optional[DCFErgebnis]:
    """Buchwert + Barwert der Übergewinne (Clean Surplus)."""
    if ke <= g or bv0 <= 0 or aktien <= 0:
        return None
    bv, pv, ri = bv0, 0.0, 0.0
    for t in range(JAHRE):
        ni = bv * roe[t]
        ri = ni - ke * bv
        pv += ri / (1 + ke) ** (t + 1)
        bv = bv + ni * (1 - ausschuettung[t])
    tv = ri * (1 + g) / (ke - g)
    pv_tv = tv / (1 + ke) ** JAHRE
    eq = bv0 + pv + pv_tv
    return DCFErgebnis(eq / aktien, eq, None, pv, pv_tv, tv, pv_tv / eq if eq else 0.0)


def sensitivitaet(fn: Callable[[float, float], Optional[float]], r0: float, g0: float,
                  schritt_r: float = 0.005, schritt_g: float = 0.005) -> pd.DataFrame:
    """5×5-Gitter: Zeilen = Kapitalkosten, Spalten = Wachstum (bzw. Multiple)."""
    zeilen = [r0 + k * schritt_r for k in range(-2, 3)]
    spalten = [g0 + k * schritt_g for k in range(-2, 3)]
    daten = [[fn(r, g) for g in spalten] for r in zeilen]
    return pd.DataFrame(daten, index=zeilen, columns=spalten)


def spanne(gitter: pd.DataFrame) -> tuple[Optional[float], Optional[float]]:
    """Low/High aus dem inneren 3×3-Bereich (± 1 Schritt) – wie im Excel-Modell."""
    innen = gitter.iloc[1:4, 1:4].to_numpy(dtype=float)
    innen = innen[~np.isnan(innen)]
    if innen.size == 0:
        return None, None
    return float(innen.min()), float(innen.max())


# ----------------------------------------------------------------------------
# Reverse DCF
# ----------------------------------------------------------------------------
def _zweistufig(fcfe: float, wachstum: float, ke: float, g_ewig: float, jahre: int) -> float:
    t = np.arange(1, jahre + 1)
    phase1 = float(np.sum(fcfe * (1 + wachstum) ** t / (1 + ke) ** t))
    tv = fcfe * (1 + wachstum) ** jahre * (1 + g_ewig) / (ke - g_ewig)
    return phase1 + tv / (1 + ke) ** jahre


def reverse_dcf(fcfe: float, marktkap: float, ke: float, g_ewig: float, jahre: int = 10) -> dict:
    """Implizites Wachstum (Phase 1) und implizite Rendite zum aktuellen Kurs."""
    erg = {"fcfe_rendite": fcfe / marktkap if marktkap else None,
           "implizite_rendite": None, "implizites_wachstum": None,
           "implizites_ewiges_wachstum": None, "hinweis": ""}
    if fcfe is None or fcfe <= 0 or marktkap <= 0:
        erg["hinweis"] = "Free Cashflow ≤ 0 – Reverse DCF nicht anwendbar (normalisierten Wert eintragen)."
        return erg
    erg["implizite_rendite"] = fcfe * (1 + g_ewig) / marktkap + g_ewig
    erg["implizites_ewiges_wachstum"] = (marktkap * ke - fcfe) / (marktkap + fcfe)
    if ke <= g_ewig:
        erg["hinweis"] = "Eigenkapitalkosten müssen über dem ewigen Wachstum liegen."
        return erg
    lo, hi = -0.5, 1.0
    if _zweistufig(fcfe, lo, ke, g_ewig, jahre) > marktkap:
        erg["hinweis"] = "Kurs liegt unter dem Wert bei −50 % Wachstum."
        return erg
    if _zweistufig(fcfe, hi, ke, g_ewig, jahre) < marktkap:
        erg["hinweis"] = "Kurs impliziert mehr als 100 % Wachstum pro Jahr."
        return erg
    for _ in range(200):
        mid = (lo + hi) / 2
        if _zweistufig(fcfe, mid, ke, g_ewig, jahre) < marktkap:
            lo = mid
        else:
            hi = mid
    erg["implizites_wachstum"] = (lo + hi) / 2
    return erg


# ----------------------------------------------------------------------------
# Multiples
# ----------------------------------------------------------------------------
MULTIPLES = {
    # Schlüssel: (Anzeigename, Spalte in Peer-Tabelle, Typ)
    "ev_umsatz": ("EV / Umsatz", "EV/Umsatz", "ev"),
    "ev_ebitda": ("EV / EBITDA", "EV/EBITDA", "ev"),
    "kgv": ("KGV (letzte 12 M.)", "KGV", "ek"),
    "kgv_fwd": ("KGV (erwartet)", "KGV erw.", "ek_fwd"),
    "kbv": ("KBV", "KBV", "ek"),
}


def multiples_bewertung(peers: pd.DataFrame, kennzahlen: dict, gewichte: dict, bruecke: float,
                        aktien: float, fx: float) -> dict:
    """Bewertung je Multiple (Low = 25 %-, Base = Median, High = 75 %-Quantil) in Handelswährung je Aktie.

    kennzahlen: umsatz, ebitda (Mio. Berichtswährung), eps, bvps (Berichtswährung je Aktie),
                forward_eps (Handelswährung je Aktie)
    """
    zeilen = []
    for key, (anzeige, spalte, typ) in MULTIPLES.items():
        z = {"Multiple": anzeige, "Gewicht": gewichte.get(key, 0.0), "Peers": 0,
             "25 %": None, "Median": None, "75 %": None, "Low": None, "Base": None, "High": None}
        werte = pd.to_numeric(peers.get(spalte, pd.Series(dtype=float)), errors="coerce").dropna() if peers is not None and len(peers) else pd.Series(dtype=float)
        werte = werte[(werte > 0) & (werte < 200)]
        z["Peers"] = int(werte.size)
        if werte.size >= 2:
            q = [float(werte.quantile(x)) for x in (0.25, 0.5, 0.75)]
            z["25 %"], z["Median"], z["75 %"] = q
            ergebnisse = []
            for m in q:
                if typ == "ev":
                    basis = kennzahlen.get("umsatz" if key == "ev_umsatz" else "ebitda")
                    w = (m * basis - bruecke) / aktien * fx if basis and basis > 0 and aktien else None
                elif typ == "ek_fwd":
                    e = kennzahlen.get("forward_eps")
                    w = m * e if e and e > 0 else None
                else:
                    basis = kennzahlen.get("eps" if key == "kgv" else "bvps")
                    w = m * basis * fx if basis and basis > 0 else None
                ergebnisse.append(w)
            z["Low"], z["Base"], z["High"] = ergebnisse
        zeilen.append(z)
    tabelle = pd.DataFrame(zeilen)
    gueltig = tabelle[tabelle["Base"].notna() & (tabelle["Gewicht"] > 0)]
    ges = {"tabelle": tabelle, "low": None, "base": None, "high": None}
    if len(gueltig):
        w = gueltig["Gewicht"].to_numpy(dtype=float)
        for spalte, ziel in (("Low", "low"), ("Base", "base"), ("High", "high")):
            ges[ziel] = float(np.sum(w * gueltig[spalte].to_numpy(dtype=float)) / w.sum())
    return ges
