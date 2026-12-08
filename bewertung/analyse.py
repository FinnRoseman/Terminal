"""Führt alle Methoden zusammen, gewichtet sie und formuliert das Bewertungsurteil."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from .auswahl import GEWICHTE, TYPEN, Annahmen, Kapitalkosten
from .daten import Firmendaten
from .modelle import (dcf_fcfe, dcf_fcff, ddm, multiples_bewertung, projektion, residual_income,
                      reverse_dcf, sensitivitaet, spanne)

NAMEN = {
    "fcff": "DCF – FCFF (WACC)",
    "fcfe": "DCF – FCFE",
    "ddm": "Dividendenmodell (DDM)",
    "multiples": "Multiples (Peer-Vergleich)",
    "rim": "Residual Income",
}

STANDARD_MULTIPLE_GEWICHTE = {"ev_umsatz": 0.0, "ev_ebitda": 1.0, "kgv": 1.0, "kgv_fwd": 1.0, "kbv": 0.0}
FINANZ_MULTIPLE_GEWICHTE = {"ev_umsatz": 0.0, "ev_ebitda": 0.0, "kgv": 1.0, "kgv_fwd": 1.0, "kbv": 1.0}


@dataclass
class Methode:
    key: str
    name: str
    low: Optional[float] = None
    base: Optional[float] = None
    high: Optional[float] = None
    gewicht_roh: float = 0.0
    gewicht: float = 0.0
    grund: str = ""
    details: object = None
    sens: Optional[pd.DataFrame] = None
    sens_spalten: str = "Wachstum g"


@dataclass
class Ergebnis:
    typ: str
    typ_name: str
    typ_grund: str
    methoden: list
    projektion: Optional[pd.DataFrame]
    fair_value: Optional[float]
    low: Optional[float]
    high: Optional[float]
    kurs: float
    upside: Optional[float]
    kaufgrenze: Optional[float]
    urteil: str
    urteil_stufe: int          # 2 = deutlich unterbewertet … -2 = deutlich überbewertet
    begruendung: list = field(default_factory=list)
    reverse: dict = field(default_factory=dict)


def _fx(x: Optional[float], fx: float) -> Optional[float]:
    return None if x is None else x * fx


def bewerte(f: Firmendaten, ann: Annahmen, kk: Kapitalkosten, typ: str, peers: Optional[pd.DataFrame],
            gewichte: Optional[dict] = None, multiple_gewichte: Optional[dict] = None,
            schritt: float = 0.005) -> Ergebnis:
    finanz = typ == "finanz"
    roh = dict(gewichte if gewichte is not None else GEWICHTE[typ])
    methoden = {k: Methode(k, NAMEN[k], gewicht_roh=float(roh.get(k, 0))) for k in NAMEN}
    proj = None

    # ---------- DCF ----------
    if finanz:
        for k in ("fcff", "fcfe"):
            methoden[k].grund = "Bei Banken/Versicherern nicht anwendbar (Fremdkapital ist Teil des Geschäfts)."
    elif not f.umsatz or f.ebit is None:
        for k in ("fcff", "fcfe"):
            methoden[k].grund = "Umsatz oder EBIT fehlen in den Daten."
    else:
        proj = projektion(f.umsatz, f.nwc, ann.prognose, kk.fk_quote)
        exit_m = ann.exit_multiple if ann.endwert_methode == "exit" and ann.exit_multiple else None

        def fcff_wert(w, g, m=None):
            r = dcf_fcff(proj, w, g, f.bruecke, f.aktien, ann.mid_year, m)
            return None if r is None else r.wert_je_aktie * f.fx

        r = dcf_fcff(proj, kk.wacc, ann.g, f.bruecke, f.aktien, ann.mid_year, exit_m)
        m = methoden["fcff"]
        m.details = r
        if r is not None:
            m.base = r.wert_je_aktie * f.fx
            if exit_m:
                m.sens = sensitivitaet(lambda w, x: fcff_wert(w, ann.g, x), kk.wacc, exit_m, schritt, 1.0)
                m.sens_spalten = "Exit-Multiple EV/EBITDA"
            else:
                m.sens = sensitivitaet(fcff_wert, kk.wacc, ann.g, schritt, schritt)
            m.low, m.high = spanne(m.sens)
            m.grund = (f"WACC {kk.wacc:.2%}, Endwert per {'Exit-Multiple' if exit_m else 'ewiger Rente'}; "
                       f"Endwert macht {r.anteil_endwert:.0%} des Unternehmenswerts aus.")
        else:
            m.grund = "WACC muss größer als das ewige Wachstum sein."

        def fcfe_wert(k, g):
            r2 = dcf_fcfe(proj, k, g, f.aktien, ann.mid_year)
            return None if r2 is None else r2.wert_je_aktie * f.fx

        r = dcf_fcfe(proj, kk.ke, ann.g, f.aktien, ann.mid_year)
        m = methoden["fcfe"]
        m.details = r
        if r is not None:
            m.base = r.wert_je_aktie * f.fx
            m.sens = sensitivitaet(fcfe_wert, kk.ke, ann.g, schritt, schritt)
            m.low, m.high = spanne(m.sens)
            m.grund = f"Eigenkapitalkosten {kk.ke:.2%}; Kreditaufnahme bei konstanter Fremdkapitalquote."
        else:
            m.grund = "Eigenkapitalkosten müssen größer als das ewige Wachstum sein."

    # ---------- DDM ----------
    m = methoden["ddm"]
    d0 = f.dividende_je_aktie + (f.rueckkauf_je_aktie if ann.ddm_total_payout else 0.0)
    if d0 <= 0:
        m.grund = "Keine Ausschüttungen – Dividendenmodell nicht anwendbar."
    else:
        def ddm_wert(k, g):
            r3 = ddm(d0, ann.ddm_wachstum, k, g)
            return None if r3 is None else r3.wert_je_aktie * f.fx
        r = ddm(d0, ann.ddm_wachstum, kk.ke, ann.ddm_g)
        m.details = r
        if r is not None:
            m.base = r.wert_je_aktie * f.fx
            m.sens = sensitivitaet(ddm_wert, kk.ke, ann.ddm_g, schritt, schritt)
            m.low, m.high = spanne(m.sens)
            m.grund = ("Dividenden plus Aktienrückkäufe (Total Payout)." if ann.ddm_total_payout
                       else "Nur Dividenden; Rückkäufe nicht berücksichtigt.")

    # ---------- Residual Income ----------
    m = methoden["rim"]
    if not f.eigenkapital or f.eigenkapital <= 0:
        m.grund = "Eigenkapital ≤ 0 – Residual Income nicht anwendbar."
    else:
        def rim_wert(k, g):
            r4 = residual_income(f.eigenkapital, ann.rim_roe, ann.rim_ausschuettung, k, g, f.aktien)
            return None if r4 is None else r4.wert_je_aktie * f.fx
        r = residual_income(f.eigenkapital, ann.rim_roe, ann.rim_ausschuettung, kk.ke, ann.rim_g, f.aktien)
        m.details = r
        if r is not None:
            m.base = r.wert_je_aktie * f.fx
            m.sens = sensitivitaet(rim_wert, kk.ke, ann.rim_g, schritt, schritt)
            m.low, m.high = spanne(m.sens)
            m.grund = f"Buchwert {f.eigenkapital:,.0f} Mio. plus Übergewinne bei ROE {ann.rim_roe[0]:.1%} → {ann.rim_roe[-1]:.1%}."
            if (f.roe or 0) > 0.6:
                m.grund += " Achtung: ROE über 60 % – der Buchwert ist (z. B. durch Rückkäufe) kaum aussagekräftig."

    # ---------- Multiples ----------
    m = methoden["multiples"]
    mg = dict(multiple_gewichte if multiple_gewichte is not None else
              (FINANZ_MULTIPLE_GEWICHTE if finanz else STANDARD_MULTIPLE_GEWICHTE))
    if multiple_gewichte is None and not finanz and (f.ebitda is None or f.ebitda <= 0):
        mg["ev_umsatz"] = 1.0
    if peers is None or len(peers) == 0:
        m.grund = "Keine Peers ausgewählt."
    else:
        kennz = {"umsatz": f.umsatz, "ebitda": f.ebitda, "eps": f.eps, "bvps": f.buchwert_je_aktie,
                 "forward_eps": f.forward_eps}
        mb = multiples_bewertung(peers, kennz, mg, f.bruecke, f.aktien, f.fx)
        m.details = mb
        m.low, m.base, m.high = mb["low"], mb["base"], mb["high"]
        anzahl = int((pd.to_numeric(peers.get("KGV"), errors="coerce") > 0).sum()) if "KGV" in peers else 0
        m.grund = f"Median der Peers (Spanne 25 %–75 %-Quantil), {anzahl} Peers mit KGV." if m.base else \
            "Zu wenige Peer-Daten für eine Bewertung."

    # ---------- Gewichtung ----------
    for m in methoden.values():
        if m.base is None or m.base <= 0:
            if m.base is not None and m.gewicht_roh > 0:
                m.grund += " Ergebnis ≤ 0 – nicht gewichtet."
            m.gewicht_roh = 0.0
    summe = sum(m.gewicht_roh for m in methoden.values())
    for m in methoden.values():
        m.gewicht = m.gewicht_roh / summe if summe > 0 else 0.0
        if m.low is None and m.base is not None:
            m.low = m.high = m.base

    aktiv = [m for m in methoden.values() if m.gewicht > 0]
    fv = sum(m.gewicht * m.base for m in aktiv) if aktiv else None
    lo = sum(m.gewicht * min(m.low, m.base) for m in aktiv) if aktiv else None
    hi = sum(m.gewicht * max(m.high, m.base) for m in aktiv) if aktiv else None

    # ---------- Reverse DCF ----------
    fcfe_rev = ann.fcfe_reverse if ann.fcfe_reverse is not None else f.fcfe_normalisiert
    rev = reverse_dcf(fcfe_rev if fcfe_rev is not None else -1, f.marktkap, kk.ke, ann.g, ann.reverse_jahre)
    rev["fcfe"] = fcfe_rev

    erg = Ergebnis(typ=typ, typ_name=TYPEN[typ][0], typ_grund=TYPEN[typ][1], methoden=list(methoden.values()),
                   projektion=proj, fair_value=fv, low=lo, high=hi, kurs=f.kurs,
                   upside=(fv / f.kurs - 1) if fv and f.kurs else None,
                   kaufgrenze=fv * (1 - ann.sicherheitsmarge) if fv else None,
                   urteil="Keine Bewertung möglich", urteil_stufe=0, reverse=rev)
    _urteil(erg, f, ann, kk)
    return erg


def _pct(x: Optional[float]) -> str:
    return "–" if x is None else f"{x:.1%}".replace(".", ",")


def _geld(x: Optional[float], w: str) -> str:
    if x is None:
        return "–"
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} {w}"


def _urteil(e: Ergebnis, f: Firmendaten, ann: Annahmen, kk: Kapitalkosten) -> None:
    b = []
    if e.fair_value is None:
        e.begruendung = ["Keine Methode lieferte ein verwertbares Ergebnis – bitte Daten und Annahmen prüfen."]
        return
    up = e.upside
    if f.kurs <= e.kaufgrenze:
        e.urteil, e.urteil_stufe = "Unterbewertet – Kurs unter der Kaufgrenze", 2
    elif f.kurs <= e.fair_value:
        e.urteil, e.urteil_stufe = "Leicht unterbewertet – Sicherheitsmarge nicht erreicht", 1
    elif up >= -0.15:
        e.urteil, e.urteil_stufe = "Fair bis leicht überbewertet", 0
    elif up >= -0.40:
        e.urteil, e.urteil_stufe = "Überbewertet", -1
    else:
        e.urteil, e.urteil_stufe = "Deutlich überbewertet", -2

    w = f.waehrung
    b.append(f"Gewichteter fairer Wert {_geld(e.fair_value, w)} (Spanne {_geld(e.low, w)} bis {_geld(e.high, w)}) "
             f"gegenüber einem Kurs von {_geld(f.kurs, w)} → {'Aufwärtspotenzial' if up >= 0 else 'Abschlag'} von {_pct(abs(up))}.")
    b.append(f"Mit {_pct(ann.sicherheitsmarge)} Sicherheitsmarge liegt die Kaufgrenze bei {_geld(e.kaufgrenze, w)}.")

    rev = e.reverse
    if rev.get("implizites_wachstum") is not None:
        ig = rev["implizites_wachstum"]
        vergleich = []
        if f.umsatz_cagr is not None:
            vergleich.append(f"historisches Umsatzwachstum {_pct(f.umsatz_cagr)} p. a.")
        if f.analyst_wachstum:
            vergleich.append(f"Analysten für das laufende Jahr {_pct(f.analyst_wachstum[0])}")
        ref = max([x for x in [f.umsatz_cagr] + f.analyst_wachstum[:1] if x is not None], default=None)
        if ref is None:
            einordnung = ""
        elif ig <= ref + 0.02:
            einordnung = " – das wirkt erreichbar."
        elif ig <= ref + 0.08:
            einordnung = " – das ist anspruchsvoll."
        else:
            einordnung = " – das ist sehr anspruchsvoll."
        b.append(f"Reverse DCF: Der Kurs setzt {_pct(ig)} FCFE-Wachstum pro Jahr über {ann.reverse_jahre} Jahre voraus"
                 + (f" (zum Vergleich: {', '.join(vergleich)})" if vergleich else "") + einordnung)
    if rev.get("implizite_rendite") is not None:
        ir = rev["implizite_rendite"]
        b.append(f"Bei {_pct(ann.g)} Dauerwachstum bringt die Aktie zum heutigen Kurs rund {_pct(ir)} Rendite pro Jahr – "
                 f"deine Eigenkapitalkosten liegen bei {_pct(kk.ke)}"
                 + (" (die Aktie verdient ihre Kapitalkosten nicht)." if ir < kk.ke else " (die Kapitalkosten werden verdient)."))
    elif rev.get("hinweis"):
        b.append(f"Reverse DCF: {rev['hinweis']}")

    aktiv = [m for m in e.methoden if m.gewicht > 0]
    if len(aktiv) >= 2:
        werte = [m.base for m in aktiv]
        streuung = (max(werte) - min(werte)) / e.fair_value
        if streuung > 0.6:
            b.append("Die Methoden liegen weit auseinander – das Ergebnis ist unsicher; die Annahmen der Ausreißer prüfen.")
        elif streuung < 0.25:
            b.append("Die Methoden liegen nah beieinander – das stärkt das Ergebnis.")
    fehlend = [x for x in f.fehlend if not (e.typ == "finanz" and x == "EBIT")]
    if fehlend:
        b.append(f"Fehlende Daten: {', '.join(fehlend)} – Ergebnis mit Vorsicht lesen.")
    e.begruendung = b
