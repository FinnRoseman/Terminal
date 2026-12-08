"""Instrumente des Marktüberblicks und Kennzahlen aus Kursreihen (ohne Streamlit, testbar)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

# Gruppe → Liste von (Yahoo-Ticker, Anzeigename, Art). Art "zins": Kurs ist ein Zinssatz in Prozent.
INSTRUMENTE = {
    "Aktienindizes": [
        ("^GDAXI", "DAX", "index"), ("^MDAXI", "MDAX", "index"), ("^STOXX50E", "Euro Stoxx 50", "index"),
        ("^GSPC", "S&P 500", "index"), ("^NDX", "Nasdaq 100", "index"), ("^DJI", "Dow Jones", "index"),
        ("^N225", "Nikkei 225", "index"), ("^HSI", "Hang Seng", "index"), ("URTH", "MSCI World (ETF)", "index"),
    ],
    "Anleihen USA": [
        ("^IRX", "3 Monate", "zins"), ("^FVX", "5 Jahre", "zins"), ("^TNX", "10 Jahre", "zins"), ("^TYX", "30 Jahre", "zins"),
    ],
    "Währungen": [
        ("EURUSD=X", "EUR/USD", "fx"), ("EURGBP=X", "EUR/GBP", "fx"), ("EURCHF=X", "EUR/CHF", "fx"),
        ("EURJPY=X", "EUR/JPY", "fx"), ("USDJPY=X", "USD/JPY", "fx"), ("EURCNY=X", "EUR/CNY", "fx"),
    ],
    "Rohstoffe": [
        ("GC=F", "Gold", "rohstoff"), ("SI=F", "Silber", "rohstoff"), ("BZ=F", "Brent", "rohstoff"),
        ("CL=F", "WTI", "rohstoff"), ("NG=F", "Erdgas USA", "rohstoff"), ("HG=F", "Kupfer", "rohstoff"),
    ],
    "Krypto und Volatilität": [
        ("BTC-EUR", "Bitcoin in EUR", "krypto"), ("ETH-EUR", "Ethereum in EUR", "krypto"), ("^VIX", "VIX", "vola"),
    ],
}

# Kursband oben auf jeder Seite
BAND = [("^GDAXI", "DAX"), ("^STOXX50E", "Euro Stoxx 50"), ("^GSPC", "S&P 500"), ("^NDX", "Nasdaq 100"),
        ("^N225", "Nikkei"), ("EURUSD=X", "EUR/USD"), ("GC=F", "Gold"), ("BZ=F", "Brent"),
        ("^TNX", "US 10J", "zins"), ("BTC-EUR", "Bitcoin")]


def alle_ticker() -> list:
    return [t for gruppe in INSTRUMENTE.values() for t, _, _ in gruppe]


def art_von(ticker: str) -> str:
    for gruppe in INSTRUMENTE.values():
        for t, _, a in gruppe:
            if t == ticker:
                return a
    return "index"


@dataclass
class Zeile:
    ticker: str
    name: str
    art: str
    kurs: Optional[float] = None
    tag: Optional[float] = None      # Veränderung zum Vortag: Anteil, bei Zinsen Prozentpunkte
    monat: Optional[float] = None
    ytd: Optional[float] = None
    jahr: Optional[float] = None
    verlauf: list = field(default_factory=list)   # Schlusskurse der letzten drei Monate
    datum: Optional[pd.Timestamp] = None


def _veraenderung(neu: float, alt: Optional[float], art: str) -> Optional[float]:
    if alt is None or pd.isna(alt) or alt == 0:
        return None
    return (neu - alt) if art == "zins" else (neu / alt - 1)


def kennzahlen(serie: pd.Series, ticker: str = "", name: str = "", art: str = "index") -> Zeile:
    """Kurs, Tages-, Monats-, Jahresanfangs- und Jahresveränderung aus einer Schlusskursreihe."""
    s = pd.Series(serie).dropna()
    z = Zeile(ticker=ticker, name=name or ticker, art=art)
    if s.empty:
        return z
    s.index = pd.to_datetime(s.index)
    if getattr(s.index, "tz", None) is not None:
        s.index = s.index.tz_localize(None)
    letzte = s.index[-1]
    z.kurs = float(s.iloc[-1])
    z.datum = letzte
    z.tag = _veraenderung(z.kurs, float(s.iloc[-2]) if len(s) > 1 else None, art)

    def stand(tage: int) -> Optional[float]:
        ziel = letzte - pd.Timedelta(days=tage)
        vorher = s[s.index <= ziel]
        if len(vorher):
            return float(vorher.iloc[-1])
        # Reihe beginnt knapp nach dem Stichtag (z. B. Abruf genau über ein Jahr): ersten Wert nehmen
        kurz_danach = s[s.index <= ziel + pd.Timedelta(days=7)]
        return float(kurz_danach.iloc[0]) if len(kurz_danach) else None

    z.monat = _veraenderung(z.kurs, stand(30), art)
    z.jahr = _veraenderung(z.kurs, stand(365), art)
    vorjahr = s[s.index < pd.Timestamp(year=letzte.year, month=1, day=1)]
    z.ytd = _veraenderung(z.kurs, float(vorjahr.iloc[-1]) if len(vorjahr) else None, art)
    z.verlauf = [float(v) for v in s[s.index >= letzte - pd.Timedelta(days=92)].tolist()]
    return z


def tabelle(schlusskurse: pd.DataFrame, instrumente: list) -> list:
    """Kennzahlen für eine Gruppe. Fehlende Ticker erscheinen mit leeren Werten."""
    zeilen = []
    for eintrag in instrumente:
        t, name = eintrag[0], eintrag[1]
        art = eintrag[2] if len(eintrag) > 2 else art_von(t)
        serie = schlusskurse[t] if t in getattr(schlusskurse, "columns", []) else pd.Series(dtype=float)
        zeilen.append(kennzahlen(serie, t, name, art))
    return zeilen
