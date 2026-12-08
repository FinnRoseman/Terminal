"""Unternehmenstyp erkennen, Methoden gewichten und Standardannahmen ableiten."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .daten import Firmendaten
from .modelle import JAHRE, Prognose


def _k(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _mittel(werte: list, n: int = 3) -> Optional[float]:
    v = [x for x in werte[-n:] if x is not None and not np.isnan(x)]
    return float(np.mean(v)) if v else None


# ----------------------------------------------------------------------------
# Kapitalkosten
# ----------------------------------------------------------------------------
@dataclass
class Kapitalkosten:
    rf: float
    mrp: float = 0.05
    beta: float = 1.0
    zuschlag: float = 0.0
    kd_spread: float = 0.01
    steuersatz: float = 0.25
    fremdkapital: float = 0.0     # Nettofinanzverschuldung (mind. 0), Mio.
    eigenkapital: float = 1.0     # Marktkapitalisierung, Mio.

    @property
    def ke(self) -> float:
        return self.rf + self.beta * self.mrp + self.zuschlag

    @property
    def kd(self) -> float:
        return self.rf + self.kd_spread

    @property
    def fk_quote(self) -> float:
        ges = self.fremdkapital + self.eigenkapital
        return self.fremdkapital / ges if ges > 0 else 0.0

    @property
    def wacc(self) -> float:
        wd = self.fk_quote
        return (1 - wd) * self.ke + wd * self.kd * (1 - self.steuersatz)


def standard_kapitalkosten(f: Firmendaten, steuersatz: float) -> Kapitalkosten:
    beta = _k(f.beta, 0.5, 2.0) if f.beta is not None else 1.0
    return Kapitalkosten(rf=f.risikoloser_zins or 0.04, beta=beta, steuersatz=steuersatz,
                         fremdkapital=max(0.0, f.nettoverschuldung), eigenkapital=max(f.marktkap, 1.0))


# ----------------------------------------------------------------------------
# Unternehmenstyp und Gewichte
# ----------------------------------------------------------------------------
TYPEN = {
    "finanz": ("Bank / Versicherung / Finanzdienstleister",
               "Fremdkapital ist hier Teil des Geschäfts – FCFF und FCFE sind nicht aussagekräftig. "
               "Bewertet wird über Buchwert und Übergewinne (Residual Income), Ausschüttungen (DDM) und KGV/KBV."),
    "immobilien": ("Immobilien / REIT",
                   "Hohe, stabile Ausschüttungen – Dividendenmodell und Multiples stehen im Vordergrund."),
    "konglomerat": ("Mischkonzern",
                    "Unterschiedliche Segmente – eigentlich ideal für Sum-of-the-Parts. Das braucht Segmentdaten aus dem "
                    "Geschäftsbericht und ist deshalb nur im Excel-Modell möglich; hier: FCFF und Multiples."),
    "pharma": ("Pharma / Biotech",
               "Planbare Cashflows, aber Patentabläufe und Pipeline – DCF als Hauptmethode, Multiples als Marktcheck."),
    "dividende": ("Dividendenwert",
                  "Ausschüttungen sind der Kern der Aktionärsrendite – Dividendenmodell stark gewichtet."),
    "wachstum": ("Wachstums- / Technologiewert",
                 "Der Wert liegt überwiegend in der Zukunft – FCFF-DCF als Hauptmethode, Multiples als Marktcheck, "
                 "Reverse DCF als Realitätscheck. Dividendenmodell ungeeignet."),
    "standard": ("Reifes operatives Unternehmen",
                 "Planbare Cashflows und gute Vergleichbarkeit – FCFF-DCF und Multiples gleichgewichtet, FCFE und DDM ergänzend."),
}

GEWICHTE = {
    "standard":    {"fcff": 35, "fcfe": 20, "ddm": 10, "multiples": 35, "rim": 0},
    "dividende":   {"fcff": 15, "fcfe": 25, "ddm": 35, "multiples": 25, "rim": 0},
    "wachstum":    {"fcff": 45, "fcfe": 20, "ddm": 0, "multiples": 35, "rim": 0},
    "pharma":      {"fcff": 40, "fcfe": 25, "ddm": 5, "multiples": 30, "rim": 0},
    "finanz":      {"fcff": 0, "fcfe": 0, "ddm": 30, "multiples": 30, "rim": 40},
    "immobilien":  {"fcff": 20, "fcfe": 20, "ddm": 30, "multiples": 30, "rim": 0},
    "konglomerat": {"fcff": 40, "fcfe": 20, "ddm": 0, "multiples": 40, "rim": 0},
}

SICHERHEITSMARGE = {"wachstum": 0.25, "standard": 0.20, "dividende": 0.15, "pharma": 0.20,
                    "finanz": 0.20, "immobilien": 0.15, "konglomerat": 0.20}


def erwartetes_wachstum(f: Firmendaten) -> Optional[float]:
    if f.analyst_wachstum:
        return f.analyst_wachstum[0]
    return f.umsatz_cagr


def klassifiziere(f: Firmendaten) -> str:
    s = (f.sektor or "").lower()
    b = (f.branche or "").lower()
    if s == "financial services" and (any(x in b for x in ("bank", "insurance", "capital markets",
                                                            "asset management", "mortgage"))):
        return "finanz"
    if "insurance" in b or "bank" in b:
        return "finanz"
    if s == "real estate" or "reit" in b:
        return "immobilien"
    if "conglomerate" in b:
        return "konglomerat"
    if "drug manufacturers" in b or "biotechnology" in b:
        return "pharma"
    div_rendite = f.dividende_je_aktie / f.kurs_fin if f.kurs_fin else 0.0
    quote = f.ausschuettungsquote or 0.0
    if s == "utilities" or "telecom" in b or div_rendite >= 0.035 or (s == "consumer defensive" and quote >= 0.5):
        return "dividende"
    g = erwartetes_wachstum(f)
    if (g is not None and g >= 0.12) or (s in ("technology", "communication services") and (f.kgv or 0) >= 30):
        return "wachstum"
    return "standard"


# ----------------------------------------------------------------------------
# Standardannahmen
# ----------------------------------------------------------------------------
@dataclass
class Annahmen:
    prognose: Prognose
    g: float
    mid_year: bool = True
    endwert_methode: str = "gordon"          # "gordon" oder "exit"
    exit_multiple: Optional[float] = None
    ddm_total_payout: bool = False
    ddm_wachstum: list = field(default_factory=list)
    ddm_g: float = 0.025
    rim_roe: list = field(default_factory=list)
    rim_ausschuettung: list = field(default_factory=list)
    rim_g: float = 0.02
    sicherheitsmarge: float = 0.20
    fcfe_reverse: Optional[float] = None     # normalisierter FCFE (Mio.)
    reverse_jahre: int = 10


def _pfad(start: float, ende: float, zweites: Optional[float] = None) -> list:
    """Jahr 1 = start, dann linear auf ``ende`` in Jahr 5."""
    y2 = zweites if zweites is not None else start + (ende - start) * 0.25
    rest = np.linspace(y2, ende, JAHRE - 1)
    return [float(start)] + [float(x) for x in rest]


def standard_annahmen(f: Firmendaten, typ: str) -> tuple[Annahmen, Kapitalkosten, list]:
    """Leitet alle Annahmen aus Historie und Konsens ab. Gibt auch Begründungen zurück."""
    notizen = []
    g_ewig = 0.03 if f.fin_waehrung == "USD" else 0.025

    # Umsatzwachstum
    if f.analyst_wachstum:
        start = f.analyst_wachstum[0]
        zweites = f.analyst_wachstum[1] if len(f.analyst_wachstum) > 1 else None
        notizen.append("Umsatzwachstum Jahr 1–2: Analystenkonsens.")
    elif f.umsatz_cagr is not None:
        start, zweites = f.umsatz_cagr, None
        notizen.append(f"Umsatzwachstum Jahr 1: historisches Wachstum ({len(f.hist_umsatz) - 1} Jahre).")
    else:
        start, zweites = 0.04, None
        notizen.append("Umsatzwachstum: keine Daten – 4 % angenommen.")
    start = _k(start, -0.10, 0.35)
    zweites = _k(zweites, -0.10, 0.35) if zweites is not None else None
    ende = min(max(start, g_ewig), g_ewig + 0.015)
    wachstum = _pfad(start, ende, zweites)
    notizen.append(f"Danach linear auf {ende:.1%} in Jahr 5, ewiges Wachstum {g_ewig:.1%}.")

    # Margen und Quoten (Durchschnitt der letzten drei Jahre)
    marge = _mittel(f.hist_ebitda_marge)
    if marge is None:
        marge = (f.ebitda / f.umsatz) if f.ebitda is not None and f.umsatz else 0.15
    marge = _k(marge, -0.5, 0.8)
    da_q = _mittel(f.hist_abschreibung_quote) or ((f.abschreibungen / f.umsatz) if f.umsatz else 0.04)
    cx_q = _mittel(f.hist_capex_quote) or ((f.capex / f.umsatz) if f.umsatz else da_q)
    cx_ende = max(cx_q, da_q)
    capex = [float(x) for x in np.linspace(cx_q, cx_ende, JAHRE)]
    nwc_q = (f.hist_nwc_quote[-1] if f.hist_nwc_quote and f.hist_nwc_quote[-1] is not None
             else (f.nwc / f.umsatz if f.umsatz else 0.0))
    steuer = _mittel(f.hist_steuerquote)
    steuer = _k(steuer, 0.10, 0.35) if steuer is not None else (0.21 if f.fin_waehrung == "USD" else 0.25)
    notizen.append("EBITDA-Marge, Abschreibungen, Capex und Steuersatz: Durchschnitt der letzten drei Jahre; "
                   "Capex steigt bis Jahr 5 mindestens auf das Niveau der Abschreibungen.")

    prog = Prognose(
        wachstum=wachstum, ebitda_marge=[marge] * JAHRE, abschreibung_quote=[da_q] * JAHRE,
        capex_quote=capex, nwc_quote=[nwc_q] * JAHRE, steuersatz=[steuer] * JAHRE,
        zins=[f.zins_netto] * JAHRE, nettokredit=None, minderheiten_quote=f.minderheiten_quote)

    kk = standard_kapitalkosten(f, steuer)

    # Dividendenmodell
    total_payout = f.rueckkaeufe > f.dividenden and f.rueckkaeufe > 0
    if total_payout:
        notizen.append("Dividendenmodell mit Aktienrückkäufen (Total Payout), weil mehr über Rückkäufe als über Dividenden ausgeschüttet wird.")
    ddm_w = [_k(x, 0.0, 0.15) for x in wachstum]

    # Residual Income
    roe0 = f.roe if f.roe is not None else kk.ke
    roe0 = _k(roe0, -0.2, 0.6)
    roe_pfad = [float(x) for x in np.linspace(roe0, (roe0 + kk.ke) / 2, JAHRE)]
    aus = f.gesamt_ausschuettungsquote if f.gesamt_ausschuettungsquote is not None else 0.4
    aus = _k(aus, 0.0, 1.0)

    ann = Annahmen(
        prognose=prog, g=g_ewig, ddm_total_payout=total_payout, ddm_wachstum=ddm_w, ddm_g=g_ewig,
        rim_roe=roe_pfad, rim_ausschuettung=[aus] * JAHRE, rim_g=min(g_ewig, 0.02),
        sicherheitsmarge=SICHERHEITSMARGE.get(typ, 0.2),
        fcfe_reverse=f.nettoergebnis if typ == "finanz" else f.fcfe_normalisiert)
    if typ == "finanz":
        notizen.append("Reverse DCF bei Finanzwerten mit dem Nettoergebnis statt dem operativen Cashflow.")
    return ann, kk, notizen
