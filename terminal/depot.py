"""Mein Depot: echte Positionen aus einzelnen Käufen zusammenfassen, bewerten und gewichten (ohne Streamlit).

Die Käufe sind Zeilen mit Ticker, Kaufdatum, Stück, Kaufkurs (Euro je Stück) und Kaufkosten (Euro gesamt).
"""
from __future__ import annotations

import math

import pandas as pd

from terminal import klumpen, steuern

SPALTEN = ["Ticker", "Kaufdatum", "Stück", "Kaufkurs", "Kaufkosten"]
# Währungen, die das Backtesting in Euro umrechnen kann (Devisenkurse von FRED, siehe seiten/backtesting.py)
BACKTEST_WAEHRUNGEN = ("USD", "JPY", "GBP", "GBp", "CHF", "SEK", "DKK", "CAD", "AUD", "NOK", "HKD", "SGD", "CNY",
                       "KRW", "INR", "TWD", "BRL", "MXN", "ZAR", "NZD")

# Börsenplatz (Endung des Yahoo-Tickers) -> übliche Handelswährung; nur als Ersatz, wenn Yahoo keine Währung nennt
_SUFFIX_WAEHRUNG = {
    **dict.fromkeys(("DE", "F", "MU", "SG", "BE", "DU", "HM", "HA", "AS", "PA", "MI", "MC", "BR", "VI", "LS", "IR",
                     "HE"), "EUR"),
    "L": "GBp", "IL": "GBp", "SW": "CHF", "VX": "CHF", "CO": "DKK", "ST": "SEK", "OL": "NOK", "T": "JPY",
    "HK": "HKD", "TO": "CAD", "V": "CAD", "AX": "AUD", "NZ": "NZD", "TW": "TWD", "KS": "KRW", "KQ": "KRW",
    "NS": "INR", "BO": "INR", "SA": "BRL", "MX": "MXN", "SS": "CNY", "SZ": "CNY", "SI": "SGD",
}


def handelswaehrung(info: dict, ticker: str) -> tuple:
    """(Währung, geschätzt?) eines Wertpapiers: aus den Yahoo-Stammdaten, sonst aus dem Börsenplatz."""
    w = ((info or {}).get("currency") or "").strip()
    if w:
        return ("GBp" if w == "GBX" else w if w in ("GBp", "ZAc", "ILA") else w.upper()), False
    t = (ticker or "").strip().upper()
    if t.endswith("-EUR"):
        return "EUR", True
    if t.endswith("-USD") or t.endswith("=F"):
        return "USD", True
    if t.startswith("^") or t.endswith("=X"):
        return "", True
    endung = t.rsplit(".", 1)[1] if "." in t else ""
    return (_SUFFIX_WAEHRUNG.get(endung, "") if endung else "USD"), True


def ticker_von(zeile: dict) -> str:
    t = zeile.get("Ticker")
    if not isinstance(t, str):
        return ""
    return t.strip().upper()


def kaeufe_je_ticker(zeilen) -> dict:
    """Ticker -> Liste der Käufe (FIFO-sortiert). Zeilen ohne Ticker oder ohne Kurs fallen weg."""
    gruppen = {}
    for z in zeilen or []:
        t = ticker_von(z)
        if t:
            gruppen.setdefault(t, []).append(z)
    out = {}
    for t, zs in gruppen.items():
        k = steuern.kaeufe_aus_tabelle(zs)
        if k:
            out[t] = k
    return out


def zeilen_fuer(zeilen, ticker: str) -> list:
    """Die Käufe eines Tickers im Format des Steuerrechners (ohne Ticker-Spalte)."""
    t = ticker.strip().upper()
    return [{k: z.get(k) for k in SPALTEN[1:]} for z in zeilen or [] if ticker_von(z) == t]


def uebersicht(zeilen, kurse: dict, namen: dict | None = None) -> pd.DataFrame:
    """Eine Zeile je Position. kurse: Ticker -> aktueller Kurs in Euro (oder None)."""
    namen = namen or {}
    reihen = []
    for t, kaeufe in kaeufe_je_ticker(zeilen).items():
        stueck = sum(k.stueck for k in kaeufe)
        einstand = sum(k.stueck * k.einstand_je_stueck for k in kaeufe)
        kurs = kurse.get(t)
        kurs = float(kurs) if isinstance(kurs, (int, float)) and not math.isnan(kurs) and kurs > 0 else None
        wert = stueck * kurs if kurs is not None else None
        reihen.append({
            "Ticker": t, "Name": namen.get(t) or t, "Stück": stueck, "Einstand": einstand,
            "Kurs": kurs, "Wert": wert,
            "Gewinn": None if wert is None else wert - einstand,
            "Gewinn %": None if wert is None or einstand <= 0 else (wert / einstand - 1) * 100,
            "Erster Kauf": min((k.datum for k in kaeufe if k.datum), default=None),
        })
    df = pd.DataFrame(reihen, columns=["Ticker", "Name", "Stück", "Einstand", "Kurs", "Wert", "Gewinn", "Gewinn %",
                                       "Erster Kauf"])
    if df.empty:
        df["Gewicht"] = pd.Series(dtype=float)
        return df
    # Gewicht nach aktuellem Wert; ohne Kurs ersatzweise nach Einstand
    basis = df["Wert"].where(df["Wert"].notna(), df["Einstand"]).astype(float)
    df["Gewicht"] = basis / basis.sum() * 100 if basis.sum() > 0 else 0.0
    return df.sort_values("Gewicht", ascending=False).reset_index(drop=True)


def gewichte_runden(werte: dict, stellen: int = 2) -> dict:
    """Prozentgewichte so runden, dass sie genau 100 ergeben (Methode des größten Rests)."""
    werte = {k: max(0.0, float(v)) for k, v in werte.items() if v is not None}
    summe = sum(werte.values())
    if summe <= 0:
        return {k: 0.0 for k in werte}
    faktor = 10 ** stellen
    roh = {k: v / summe * 100 * faktor for k, v in werte.items()}
    unten = {k: math.floor(v) for k, v in roh.items()}
    fehlend = int(round(100 * faktor - sum(unten.values())))
    for k in sorted(roh, key=lambda k: roh[k] - unten[k], reverse=True)[:max(0, fehlend)]:
        unten[k] += 1
    return {k: v / faktor for k, v in unten.items()}


def steuer_art(info: dict, name: str = "") -> str:
    """Passende Anlageart für den Steuerrechner."""
    art = (info or {}).get("quoteType") or ""
    if art == "EQUITY":
        return "Aktie"
    if art in ("ETF", "MUTUALFUND"):
        n = name or info.get("longName") or info.get("shortName") or ""
        return "Anleihen-ETF oder sonstiger Fonds" if klumpen.ist_anleihenfonds(n) else "Aktien-ETF oder Aktienfonds"
    return "Anleihe, Zertifikat oder ETC"
