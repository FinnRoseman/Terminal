"""Klumpenrisiko: Wie viel des Portfolios steckt am Ende in einem Land, einer Branche, einer Währung oder einer Firma?

Einzelaktien zählen voll für ihr Land und ihre Branche. ETFs werden durchgeschaut: über die hinterlegte
Zusammensetzung ihres Index (terminal/indexdaten.py) oder über die Fondsdaten von Yahoo. Die Funktionen kommen ohne
Streamlit und ohne Netzwerk aus.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from terminal import indexdaten

NICHT = "Nicht zugeordnet"

LAND = {
    "United States": "USA", "United Kingdom": "Vereinigtes Königreich", "Germany": "Deutschland",
    "France": "Frankreich", "Netherlands": "Niederlande", "Switzerland": "Schweiz", "Denmark": "Dänemark",
    "Sweden": "Schweden", "Norway": "Norwegen", "Finland": "Finnland", "Spain": "Spanien", "Italy": "Italien",
    "Belgium": "Belgien", "Austria": "Österreich", "Ireland": "Irland", "Portugal": "Portugal",
    "Luxembourg": "Luxemburg", "Japan": "Japan", "Canada": "Kanada", "Australia": "Australien",
    "Taiwan": "Taiwan", "China": "China", "Hong Kong": "Hongkong", "South Korea": "Südkorea", "Korea": "Südkorea",
    "India": "Indien", "Brazil": "Brasilien", "Singapore": "Singapur", "Israel": "Israel", "Mexico": "Mexiko",
    "South Africa": "Südafrika", "Poland": "Polen", "Greece": "Griechenland", "Bermuda": "Bermuda",
    "New Zealand": "Neuseeland",
}
EURO = {"Deutschland", "Frankreich", "Niederlande", "Spanien", "Italien", "Finnland", "Belgien", "Österreich",
        "Irland", "Portugal", "Luxemburg", "Griechenland", "Übrige Eurozone"}
WAEHRUNG = {
    "USA": "US-Dollar", "Japan": "Yen", "Vereinigtes Königreich": "Pfund", "Kanada": "Kanada-Dollar",
    "Schweiz": "Franken", "Dänemark": "Dänische Krone", "Schweden": "Schwedische Krone",
    "Norwegen": "Norwegische Krone", "Australien": "Australischer Dollar", "Taiwan": "Taiwan-Dollar",
    "China": "Renminbi / HK-Dollar", "Hongkong": "Hongkong-Dollar", "Südkorea": "Won", "Indien": "Rupie",
    "Brasilien": "Real", "Singapur": "Singapur-Dollar", "Israel": "Schekel", "Bermuda": "US-Dollar",
    "Neuseeland": "Neuseeland-Dollar",
}
SUFFIX_LAND = {
    "DE": "Deutschland", "F": "Deutschland", "MU": "Deutschland", "SG": "Deutschland", "BE": "Deutschland",
    "DU": "Deutschland", "HM": "Deutschland", "HA": "Deutschland", "AS": "Niederlande", "PA": "Frankreich",
    "MI": "Italien", "MC": "Spanien", "L": "Vereinigtes Königreich", "IL": "Vereinigtes Königreich",
    "SW": "Schweiz", "VX": "Schweiz", "CO": "Dänemark", "ST": "Schweden", "OL": "Norwegen", "HE": "Finnland",
    "BR": "Belgien", "VI": "Österreich", "LS": "Portugal", "IR": "Irland", "T": "Japan", "HK": "Hongkong",
    "TO": "Kanada", "V": "Kanada", "AX": "Australien", "TW": "Taiwan", "KS": "Südkorea", "KQ": "Südkorea",
    "NS": "Indien", "BO": "Indien", "SA": "Brasilien", "SS": "China", "SZ": "China", "NZ": "Neuseeland",
    "SI": "Singapur",
}
BRANCHE = {  # Yahoo-Sektoren (Aktien) und Schlüssel der Yahoo-Fondsdaten
    "Technology": "IT/Technologie", "Financial Services": "Finanzen", "Industrials": "Industrie",
    "Healthcare": "Gesundheit", "Consumer Cyclical": "Zyklischer Konsum", "Communication Services": "Kommunikation",
    "Consumer Defensive": "Basiskonsum", "Energy": "Energie", "Basic Materials": "Grundstoffe",
    "Utilities": "Versorger", "Real Estate": "Immobilien",
    "technology": "IT/Technologie", "financial_services": "Finanzen", "industrials": "Industrie",
    "healthcare": "Gesundheit", "consumer_cyclical": "Zyklischer Konsum",
    "communication_services": "Kommunikation", "consumer_defensive": "Basiskonsum", "energy": "Energie",
    "basic_materials": "Grundstoffe", "utilities": "Versorger", "realestate": "Immobilien",
}


def waehrung(land: str) -> str:
    if land in EURO:
        return "Euro"
    if land == NICHT:
        return NICHT
    if land == "Übrige Länder":
        return "Übrige Währungen"
    return WAEHRUNG.get(land, "Übrige Währungen")


@dataclass
class Zusammensetzung:
    laender: dict  # Name -> Anteil in Prozent der Position
    branchen: dict
    einzelwerte: dict = field(default_factory=dict)  # Anzeigename -> Prozent
    quelle: str = ""
    waehrungen: Optional[dict] = None  # sonst aus den Ländern abgeleitet
    geschaetzt: bool = False


# ----------------------------------------------------------------------------
# Namen von Firmen vergleichbar machen (Apple Inc. = APPLE, Alphabet A = Alphabet C …)
# ----------------------------------------------------------------------------
_ENDUNGEN = {"INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "PLC", "AG", "SE",
             "SA", "NV", "AS", "AB", "ASA", "OYJ", "SPA", "HOLDING", "HOLDINGS", "HLDG", "HLDGS", "GROUP", "GRP",
             "CL", "CLASS", "A", "B", "C", "AND", "KGAA", "PART", "REG", "ORD", "ADR", "AKTIENGESELLSCHAFT",
             "PREF", "PFD", "THE"}
_ALIAS = {"ELI LILLY": "LILLY", "LILLY ELI": "LILLY", "TAIWAN SEMICONDUCTOR MFG": "TAIWAN SEMICONDUCTOR"}


def schluessel(name: str) -> str:
    n = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().upper()
    n = re.sub(r"\(.*?\)", " ", n).replace(".COM", " ").replace(".", "").replace("/", "").replace("&", " AND ")
    teile = re.sub(r"[^A-Z0-9 ]", " ", n).split()
    while teile and teile[-1] in _ENDUNGEN:
        teile.pop()
    while teile and teile[0] == "THE":
        teile.pop(0)
    k = " ".join(teile)
    return _ALIAS.get(k, k)


def gleich(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return a == b or a.startswith(b + " ") or b.startswith(a + " ")


# ----------------------------------------------------------------------------
# Zusammensetzung je Position
# ----------------------------------------------------------------------------
def land_von_aktie(info: dict, ticker: str) -> tuple:
    """(Land, geschätzt?) – aus den Stammdaten oder ersatzweise aus dem Börsenkürzel."""
    land = LAND.get((info.get("country") or "").strip())
    if land:
        return land, False
    t = (ticker or "").upper()
    suffix = t.rsplit(".", 1)[1] if "." in t else ""
    return SUFFIX_LAND.get(suffix, "USA" if not suffix else NICHT), True


def aktie(info: dict, ticker: str) -> Zusammensetzung:
    land, geschaetzt = land_von_aktie(info, ticker)
    branche = BRANCHE.get((info.get("sector") or "").strip(), NICHT)
    name = info.get("shortName") or info.get("longName") or ticker
    return Zusammensetzung({land: 100.0}, {branche: 100.0}, {name: 100.0},
                           quelle="Stammdaten" if not geschaetzt else "Land aus dem Börsenkürzel geschätzt",
                           geschaetzt=geschaetzt)


def aus_index(index: str) -> Zusammensetzung:
    d = indexdaten.INDIZES[index]
    return Zusammensetzung(dict(d["laender"]), dict(d["branchen"]), dict(d["top"]),
                           quelle=f"{index}, {indexdaten.QUELLE} {indexdaten.STAND}")


def aus_yahoo_fonds(fonds: dict) -> Optional[Zusammensetzung]:
    """Aus den Yahoo-Fondsdaten (Branchen in Anteilen 0–1, größte Positionen). Länder liefert Yahoo nicht."""
    branchen = {}
    for k, v in (fonds.get("branchen") or {}).items():
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if v > 0:
            name = BRANCHE.get(k, NICHT)
            branchen[name] = branchen.get(name, 0.0) + v * 100
    if not branchen:
        return None
    summe = sum(branchen.values())
    if summe < 99.5:
        branchen[NICHT] = branchen.get(NICHT, 0.0) + 100 - summe
    top = {}
    for name, anteil in fonds.get("top") or []:
        try:
            top[str(name)] = top.get(str(name), 0.0) + float(anteil) * 100
        except (TypeError, ValueError):
            continue
    return Zusammensetzung({NICHT: 100.0}, branchen, top, quelle="Yahoo-Fondsdaten (ohne Länder)")


def anleihen(name: str, waehrung_handel: str = "") -> Zusammensetzung:
    n = (name or "").lower()
    w = "Euro" if ("euro" in n or " eur" in f" {n}") else "US-Dollar" if ("usd" in n or "treasury" in n) else NICHT
    return Zusammensetzung({NICHT: 100.0}, {"Anleihen": 100.0}, {}, quelle="Anleihenfonds", waehrungen={w: 100.0})


def sonstige(art: str = "") -> Zusammensetzung:
    w = {"Krypto": 100.0} if art == "CRYPTOCURRENCY" else {NICHT: 100.0}
    return Zusammensetzung({NICHT: 100.0}, {"Keine Aktien" if art else NICHT: 100.0}, {},
                           quelle="ohne Aufteilung", waehrungen=w)


def ist_anleihenfonds(name: str) -> bool:
    n = f" {(name or '').lower()} "
    return any(w in n for w in (" bond", "govt", "government", "treasury", "anleihe", "aggregate", "corporate",
                                "renten", "money market", "geldmarkt", "overnight", "€str", "ester"))


# ----------------------------------------------------------------------------
# Portfolio durchschauen
# ----------------------------------------------------------------------------
@dataclass
class Ergebnis:
    laender: pd.Series  # Prozent des Portfolios
    branchen: pd.Series
    waehrungen: pd.Series
    einzelwerte: pd.DataFrame  # Name, Gesamt, Direkt, Über Fonds (Prozent des Portfolios)
    abdeckung_top: float  # Anteil des Portfolios, für den Einzelwerte bekannt sind


def _addieren(ziel: dict, teile: dict, gewicht: float) -> None:
    summe = sum(v for v in teile.values() if v > 0) or 100.0
    for k, v in teile.items():
        if v > 0:
            ziel[k] = ziel.get(k, 0.0) + gewicht * v / summe * 100


def durchschauen(positionen: list) -> Ergebnis:
    """positionen: Liste von (Gewicht als Anteil, Zusammensetzung, ist_einzelaktie). Gewichte werden normiert."""
    gesamt = sum(max(0.0, g) for g, _, _ in positionen) or 1.0
    laender, branchen, waehrungen = {}, {}, {}
    werte = []  # [schluessel, anzeigename, direkt, ueber_fonds]
    abdeckung = 0.0
    for g, z, einzel in positionen:
        g = max(0.0, g) / gesamt
        if g <= 0:
            continue
        _addieren(laender, z.laender, g)
        _addieren(branchen, z.branchen, g)
        w = z.waehrungen
        if w is None:
            w = {}
            for land, anteil in z.laender.items():
                k = waehrung(land)
                w[k] = w.get(k, 0.0) + anteil
        _addieren(waehrungen, w, g)
        if z.einzelwerte:
            abdeckung += g
        for name, anteil in z.einzelwerte.items():
            k = schluessel(name)
            beitrag = g * anteil  # Prozent des Portfolios
            treffer = next((e for e in werte if gleich(e[0], k)), None)
            if treffer is None:
                treffer = [k, name, 0.0, 0.0]
                werte.append(treffer)
            elif einzel:
                treffer[1] = name  # Name der direkt gehaltenen Aktie bevorzugen
            treffer[2 if einzel else 3] += beitrag

    def reihe(d: dict) -> pd.Series:
        return pd.Series(d, dtype=float).sort_values(ascending=False)

    tab = pd.DataFrame([{"Name": n, "Gesamt": d + f, "Direkt": d, "Über Fonds": f} for _, n, d, f in werte],
                       columns=["Name", "Gesamt", "Direkt", "Über Fonds"])
    tab = tab.sort_values("Gesamt", ascending=False).reset_index(drop=True)
    return Ergebnis(reihe(laender), reihe(branchen), reihe(waehrungen), tab, abdeckung * 100)


def kurz(reihe: pd.Series, n: int = 10, rest: str = "Übrige") -> pd.Series:
    """Die n größten Einträge, der Rest zusammengefasst (Nicht zugeordnet bleibt einzeln)."""
    if len(reihe) <= n:
        return reihe
    oben = reihe.drop(labels=[NICHT], errors="ignore").iloc[:n - 1]
    uebrig = reihe.drop(labels=list(oben.index) + [NICHT], errors="ignore").sum()
    out = pd.concat([oben, pd.Series({rest: uebrig})])
    if NICHT in reihe:
        out[NICHT] = reihe[NICHT]
    return out
