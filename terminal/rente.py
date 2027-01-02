"""Rentenrechner: monatliches Einkommen im Ruhestand aus gesetzlicher Rente, Renten- und Lebensversicherungen,
Mieten, Depots und Altersvorsorgedepot (ohne Streamlit, testbar).

Gerechnet wird Monat für Monat ab heute bis zum Alter 100, alle Beträge nominal in Euro. Die Umrechnung in
heutige Kaufkraft und pauschale Abzüge für Steuern und Krankenversicherung macht die Seite.

Regeln in Kurzform:
- Ansparen: Wert heute plus monatliche Beiträge, verzinst mit der Rendite bis Beginn (monatlich verzinst);
  Zulagen zum Altersvorsorgedepot einmal im Jahr.
- Verrentung: Kapital / 10.000 × Rentenfaktor (Monatsrente je 10.000 € Kapital). Bei Versicherungen gilt die
  garantierte Rente als Untergrenze.
- Entnahmeplan: gleichbleibende oder mit der Inflation steigende Entnahmen, die das Kapital genau bis zum
  Planungsalter aufbrauchen; das Restkapital wird währenddessen mit der Rendite danach verzinst.
- Altersvorsorgedepot (ab 2027): Auszahlplan mindestens bis 85, bis zu 30 % Einmalauszahlung zu Beginn,
  oder lebenslange Rente.
"""
from __future__ import annotations

import math
from typing import Optional

import pandas as pd

KATEGORIEN = ["Gesetzliche Rente", "Versicherungen", "Mieten", "Depots", "Altersvorsorgedepot"]
MAX_ALTER = 100
AVD_MINDESTALTER_PLAN = 85
AVD_EINMAL_MAX = 30.0
AVD_BEGINN = (65, 70)  # Beginn der Auszahlung laut Gesetz frühestens mit 65, spätestens mit 70

VERS_SPALTEN = ["Name", "Auszahlung", "Ab Alter", "Rente garantiert", "Zuwachs", "Wert heute", "Beitrag", "Rendite",
                "Rentenfaktor", "Steigerung", "Rendite danach"]
DEPOT_SPALTEN = ["Name", "Wert heute", "Sparrate", "Rendite", "Entnahme ab Alter", "Rendite danach"]
MIET_SPALTEN = ["Objekt", "Miete", "Steigerung", "Bis Alter"]
AUSZAHLUNG = ["Rente", "Kapital"]


# ----------------------------------------------------------------------------
# Bausteine
# ----------------------------------------------------------------------------
def zahl(wert, standard: Optional[float] = 0.0) -> Optional[float]:
    """Zahl aus einer Tabellenzelle; leer, NaN oder Text ergeben den Standardwert."""
    if wert is None or isinstance(wert, bool):
        return standard
    try:
        x = float(wert)
    except (TypeError, ValueError):
        return standard
    return standard if math.isnan(x) else x


def monatszins(rendite_pa: float) -> float:
    return (1 + rendite_pa / 100) ** (1 / 12) - 1


def endwert(wert: float, beitrag_monat: float, rendite_pa: float, monate: int, zulage_jahr: float = 0.0) -> float:
    """Wert nach „monate“ Monaten: Startwert und Beiträge (Monatsende) verzinst, Zulage jeweils nach 12 Monaten."""
    r = monatszins(rendite_pa)
    w = float(wert or 0)
    for m in range(max(0, int(monate))):
        w = w * (1 + r) + beitrag_monat
        if (m + 1) % 12 == 0:
            w += zulage_jahr
    return w


def erste_entnahme(kapital: float, rendite_pa: float, monate: int, dynamik_pa: float = 0.0) -> float:
    """Erste Monatsentnahme eines Plans, der das Kapital in „monate“ Monaten genau aufbraucht; die Entnahmen
    steigen monatlich im Gleichschritt mit der Dynamik (z. B. Inflation)."""
    if kapital <= 0 or monate <= 0:
        return 0.0
    r, g = monatszins(rendite_pa), monatszins(dynamik_pa)
    q = (1 + g) / (1 + r)
    if abs(q - 1) < 1e-12:
        return kapital * (1 + r) / monate
    return kapital * (r - g) / (1 - q ** monate)


def rente_aus_kapital(kapital: float, rentenfaktor: float) -> float:
    return max(0.0, kapital) / 10_000 * max(0.0, rentenfaktor)


# ----------------------------------------------------------------------------
# Eine Quelle über die Zeit (Monatsraster ab heute)
# ----------------------------------------------------------------------------
class Quelle:
    def __init__(self, name: str, kategorie: str, monate: int):
        self.name, self.kategorie = name, kategorie
        self.zahlung = [0.0] * (monate + 1)   # Monatszahlung je Monat
        self.vermoegen = [0.0] * (monate + 1)  # Kapital zu Beginn des Monats
        self.lebenslang = False     # zahlt bis zum Lebensende
        self.aus_vermoegen = False  # Entnahmeplan, der das Kapital aufbraucht
        self.beginn: Optional[float] = None
        self.ende: Optional[float] = None
        self.kapital_beginn = 0.0
        self.einmal = 0.0
        self.hinweis = ""
        # Verwendete Annahmen (für den Bericht): Rendite bis Beginn, Rendite in der Entnahme, Rentenfaktor
        self.rendite_bis: Optional[float] = None
        self.rendite_nach: Optional[float] = None
        self.faktor: Optional[float] = None

    def erste_zahlung(self) -> float:
        return next((z for z in self.zahlung if z > 0), 0.0)


def _monat(alter: float, alter_heute: float) -> int:
    return max(0, int(round((alter - alter_heute) * 12)))


def _rente(q: Quelle, start: int, betrag: float, steigerung_pa: float, ende: Optional[int] = None) -> None:
    """Laufende Zahlung ab Monat „start“, jährlich um die Steigerung erhöht, bis „ende“ (ausschließlich)."""
    ende = len(q.zahlung) if ende is None else min(ende, len(q.zahlung))
    for m in range(start, ende):
        q.zahlung[m] = betrag * (1 + steigerung_pa / 100) ** ((m - start) // 12)


def _ansparen(q: Quelle, wert: float, beitrag: float, rendite: float, bis: int, zulage_jahr: float = 0.0) -> float:
    """Vermögensverlauf bis Monat „bis“ eintragen und den Endwert zurückgeben."""
    r = monatszins(rendite)
    w = float(wert)
    for m in range(0, min(bis, len(q.vermoegen))):
        q.vermoegen[m] = w
        w = w * (1 + r) + beitrag
        if (m + 1) % 12 == 0:
            w += zulage_jahr
    return w


def _entnehmen(q: Quelle, kapital: float, rendite: float, start: int, ende: int, dynamik: float) -> None:
    """Entnahmeplan von Monat „start“ bis „ende“ (ausschließlich); trägt Zahlungen und Restkapital ein."""
    monate = max(0, ende - start)
    if kapital <= 0:
        return
    if monate == 0:
        for m in range(start, len(q.vermoegen)):
            q.vermoegen[m] = kapital  # Plan endet vor dem Beginn: Kapital bleibt unangetastet
        return
    p0 = erste_entnahme(kapital, rendite, monate, dynamik)
    r, g = monatszins(rendite), monatszins(dynamik)
    w = kapital
    for k, m in enumerate(range(start, min(ende, len(q.zahlung)))):
        q.vermoegen[m] = w
        zahlung = p0 * (1 + g) ** k
        q.zahlung[m] = zahlung
        w = max(0.0, w * (1 + r) - zahlung)


# ----------------------------------------------------------------------------
# Gesamtrechnung
# ----------------------------------------------------------------------------
def berechnen(e: dict, planungsalter: float, rendite_plus: float = 0.0) -> dict:
    """Alle Quellen für ein Planungsalter (bis dahin reichen die Entnahmepläne).

    e: alter, rentenbeginn, inflation, dynamik (bool), gesetzlich {betrag, anpassung, beginn},
    versicherungen [Zeilen], depots [Zeilen], mieten [Zeilen], avd {aktiv, wert, beitrag, zulage, rendite,
    rendite_danach, beginn, form, rentenfaktor, einmal}. rendite_plus verschiebt alle Renditen (Prozentpunkte).
    Gibt {"quellen", "einkommen", "vermoegen", "alter"} zurück: einkommen und vermoegen je volles Lebensjahr."""
    alter = float(zahl(e.get("alter"), 60))
    rentenbeginn = float(zahl(e.get("rentenbeginn"), 67))
    monate = max(1, int(round((MAX_ALTER - alter) * 12)))
    dynamik = float(zahl(e.get("inflation"), 2.0)) if e.get("dynamik", True) else 0.0
    plan_ende = _monat(planungsalter, alter)
    quellen: list = []

    # Gesetzliche Rente: Betrag laut Renteninformation (heutige Werte), bis Beginn jährlich angepasst
    g = e.get("gesetzlich") or {}
    betrag = zahl(g.get("betrag"), 0)
    if betrag > 0:
        q = Quelle("Gesetzliche Rente", "Gesetzliche Rente", monate)
        beginn = zahl(g.get("beginn"), rentenbeginn)
        anpassung = zahl(g.get("anpassung"), 2.0)
        jahre_bis = max(0.0, beginn - alter)
        _rente(q, _monat(beginn, alter), betrag * (1 + anpassung / 100) ** jahre_bis, anpassung)
        q.lebenslang, q.beginn = True, max(beginn, alter)
        quellen.append(q)

    # Renten- und Lebensversicherungen
    for i, z in enumerate(e.get("versicherungen") or []):
        name = str(z.get("Name") or "").strip() or f"Versicherung {i + 1}"
        beginn = zahl(z.get("Ab Alter"), rentenbeginn)
        # Garantierte Rente laut letzter Standmitteilung; steigt sie jedes Jahr um einen festen Betrag (weil weiter
        # Beiträge fließen), wird sie bis zum Beginn linear fortgeschrieben
        zuwachs = max(0.0, zahl(z.get("Zuwachs"), 0))
        garantiert = zahl(z.get("Rente garantiert"), 0)
        if garantiert > 0:
            garantiert += zuwachs * max(0.0, beginn - alter)
        wert, beitrag = zahl(z.get("Wert heute"), 0), zahl(z.get("Beitrag"), 0)
        rendite = zahl(z.get("Rendite"), 0) + rendite_plus
        faktor = zahl(z.get("Rentenfaktor"), 0)
        if garantiert <= 0 and wert <= 0 and beitrag <= 0:
            continue
        q = Quelle(name, "Versicherungen", monate)
        start = _monat(beginn, alter)
        kapital = _ansparen(q, wert, beitrag, rendite, start)
        if wert > 0 or beitrag > 0:
            q.rendite_bis = rendite
        q.beginn, q.kapital_beginn = max(beginn, alter), kapital if (wert > 0 or beitrag > 0) else 0.0
        if str(z.get("Auszahlung") or "Rente") == "Kapital" and kapital > 0:
            q.rendite_nach = zahl(z.get("Rendite danach"), 2.0) + rendite_plus
            _entnehmen(q, kapital, q.rendite_nach, start, max(start, plan_ende), dynamik)
            q.ende, q.aus_vermoegen = max(beginn, planungsalter), True
            q.hinweis = "Kapital, Entnahme bis zum Planungsalter"
        else:
            aus_kapital = rente_aus_kapital(kapital, faktor) if faktor > 0 else 0.0
            q.faktor = faktor if faktor > 0 and (wert > 0 or beitrag > 0) else None
            monatlich = max(garantiert, aus_kapital)
            if wert > 0 and faktor <= 0 and garantiert <= 0:
                q.hinweis = "Rentenfaktor fehlt"
            elif aus_kapital > garantiert > 0:
                q.hinweis = "über der Garantie (Rentenfaktor)"
            elif aus_kapital > 0:
                q.hinweis = "aus Kapital × Rentenfaktor"
            elif garantiert > 0:
                q.hinweis = "garantierte Rente" + (f", bis Beginn +{zuwachs:.0f} € pro Jahr" if zuwachs > 0 and
                                                   beginn > alter else "")
            _rente(q, start, monatlich, zahl(z.get("Steigerung"), 0))
            q.lebenslang = monatlich > 0
        quellen.append(q)

    # Mieten: ab heute, jährlich steigend, optional bis zu einem Alter
    for i, z in enumerate(e.get("mieten") or []):
        miete = zahl(z.get("Miete"), 0)
        if miete <= 0:
            continue
        name = str(z.get("Objekt") or "").strip() or f"Miete {i + 1}"
        q = Quelle(name, "Mieten", monate)
        bis = zahl(z.get("Bis Alter"), None)
        _rente(q, 0, miete, zahl(z.get("Steigerung"), 0), _monat(bis, alter) if bis else None)
        q.lebenslang, q.beginn, q.ende = bis is None, alter, bis
        quellen.append(q)

    # Depots: Ansparen bis zur Entnahme, dann Entnahmeplan bis zum Planungsalter
    for i, z in enumerate(e.get("depots") or []):
        wert, sparrate = zahl(z.get("Wert heute"), 0), zahl(z.get("Sparrate"), 0)
        if wert <= 0 and sparrate <= 0:
            continue
        name = str(z.get("Name") or "").strip() or f"Depot {i + 1}"
        q = Quelle(name, "Depots", monate)
        beginn = zahl(z.get("Entnahme ab Alter"), rentenbeginn)
        start = _monat(beginn, alter)
        q.rendite_bis = zahl(z.get("Rendite"), 0) + rendite_plus
        q.rendite_nach = zahl(z.get("Rendite danach"), 2.0) + rendite_plus
        kapital = _ansparen(q, wert, sparrate, q.rendite_bis, start)
        if kapital <= 0:
            continue
        _entnehmen(q, kapital, q.rendite_nach, start, max(start, plan_ende), dynamik)
        q.beginn, q.ende, q.kapital_beginn = max(beginn, alter), max(beginn, planungsalter), kapital
        q.aus_vermoegen = True
        quellen.append(q)

    # Altersvorsorgedepot
    a = e.get("avd") or {}
    if a.get("aktiv") and (zahl(a.get("wert"), 0) > 0 or zahl(a.get("beitrag"), 0) > 0):
        q = Quelle("Altersvorsorgedepot", "Altersvorsorgedepot", monate)
        beginn = zahl(a.get("beginn"), max(65.0, min(70.0, rentenbeginn)))
        start = _monat(beginn, alter)
        q.rendite_bis = zahl(a.get("rendite"), 0) + rendite_plus
        kapital = _ansparen(q, zahl(a.get("wert"), 0), zahl(a.get("beitrag"), 0), q.rendite_bis, start,
                            zahl(a.get("zulage"), 0))
        einmal = kapital * min(AVD_EINMAL_MAX, max(0.0, zahl(a.get("einmal"), 0))) / 100
        rest = kapital - einmal
        q.beginn, q.kapital_beginn, q.einmal = max(beginn, alter), kapital, einmal
        if kapital <= 0:
            pass
        elif a.get("form") == "Lebenslange Rente":
            faktor = zahl(a.get("rentenfaktor"), 0)
            q.faktor = faktor if faktor > 0 else None
            _rente(q, start, rente_aus_kapital(rest, faktor), 0.0)
            q.lebenslang = faktor > 0
            q.hinweis = "lebenslange Rente" if faktor > 0 else "Rentenfaktor fehlt"
        else:
            ende_alter = max(AVD_MINDESTALTER_PLAN, planungsalter)
            q.rendite_nach = zahl(a.get("rendite_danach"), 2.0) + rendite_plus
            _entnehmen(q, rest, q.rendite_nach, start, max(start, _monat(ende_alter, alter)), dynamik)
            q.ende, q.aus_vermoegen = ende_alter, True
            q.hinweis = f"Auszahlplan bis {int(ende_alter)}" + (" (gesetzliches Minimum 85)"
                                                              if planungsalter < AVD_MINDESTALTER_PLAN else "")
        if kapital > 0:
            quellen.append(q)

    # Gleiche Namen unterscheidbar machen (die Tabellen haben eine Spalte je Quelle)
    gesehen: dict = {}
    for q in quellen:
        n = gesehen.get(q.name, 0)
        gesehen[q.name] = n + 1
        if n:
            q.name = f"{q.name} ({n + 1})"

    # Je volles Lebensjahr: Zahlung und Vermögen zu Beginn des Lebensjahres
    alter_liste = list(range(int(math.ceil(alter)), MAX_ALTER + 1))
    def zeile(liste, a):
        m = min(len(liste) - 1, _monat(a, alter))
        return liste[m]
    einkommen = pd.DataFrame({q.name: [zeile(q.zahlung, a) for a in alter_liste] for q in quellen},
                             index=alter_liste)
    vermoegen = pd.DataFrame({q.name: [zeile(q.vermoegen, a) for a in alter_liste] for q in quellen},
                             index=alter_liste)
    return {"quellen": quellen, "einkommen": einkommen, "vermoegen": vermoegen, "alter": alter,
            "rentenbeginn": rentenbeginn, "planungsalter": planungsalter}


def summe_bei(ergebnis: dict, alter: float) -> dict:
    """Monatliches Einkommen im Lebensjahr „alter“ (nominal): gesamt, laufend (Renten und Mieten) und aus
    Vermögen (Entnahmepläne)."""
    ein = ergebnis["einkommen"]
    if ein.empty:
        return {"gesamt": 0.0, "laufend": 0.0, "vermoegen": 0.0}
    a = int(min(max(alter, ein.index[0]), ein.index[-1]))
    aus_vermoegen = sum(ein.at[a, q.name] for q in ergebnis["quellen"] if q.aus_vermoegen)
    gesamt = float(ein.loc[a].sum())
    return {"gesamt": gesamt, "laufend": gesamt - float(aus_vermoegen), "vermoegen": float(aus_vermoegen)}


def nach_kategorie(tabelle: pd.DataFrame, quellen: list) -> pd.DataFrame:
    """Spalten je Quelle zu den fünf Kategorien zusammenfassen (Reihenfolge fest)."""
    kat = {q.name: q.kategorie for q in quellen}
    if tabelle.empty:
        return pd.DataFrame(index=tabelle.index)
    gruppen = tabelle.T.groupby(lambda n: kat.get(n, "Sonstiges")).sum().T
    return gruppen[[k for k in KATEGORIEN if k in gruppen.columns]]


def vergleich_planungsalter(e: dict, alter_liste: list, bei_alter: float) -> pd.DataFrame:
    """Monatliches Einkommen im Lebensjahr „bei_alter“ je Planungsalter: lebenslang und aus Vermögen."""
    zeilen = []
    for p in alter_liste:
        s = summe_bei(berechnen(e, p), bei_alter)
        zeilen.append({"planungsalter": p, **s})
    return pd.DataFrame(zeilen).set_index("planungsalter")


def kaufkraft(tabelle: pd.DataFrame, alter_heute: float, inflation_pa: float) -> pd.DataFrame:
    """Nominale Werte je Lebensjahr in heutige Kaufkraft umrechnen."""
    faktor = pd.Series([(1 + inflation_pa / 100) ** max(0.0, a - alter_heute) for a in tabelle.index],
                       index=tabelle.index)
    return tabelle.div(faktor, axis=0)
