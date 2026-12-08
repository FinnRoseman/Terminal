"""Finanzmathematik ohne externe Abhängigkeiten: Optionen (Black-Scholes-Merton) und Anleihen.

Konventionen:
- Zinsen, Volatilität und Dividendenrendite als Dezimalzahl (0,05 = 5 %), stetig verzinst.
- Laufzeit T in Jahren.
- Vega und Rho je 1 Prozentpunkt, Theta je Kalendertag.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional


# ----------------------------------------------------------------------------
# Normalverteilung
# ----------------------------------------------------------------------------
def N(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def n(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


# ----------------------------------------------------------------------------
# Optionen
# ----------------------------------------------------------------------------
@dataclass
class OptionErgebnis:
    preis: float
    delta: float
    gamma: float
    vega: float    # je 1 Prozentpunkt Volatilität
    theta: float   # je Kalendertag
    rho: float     # je 1 Prozentpunkt Zins
    innerer_wert: float
    zeitwert: float


def black_scholes(S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0,
                  art: str = "call") -> OptionErgebnis:
    """Europäische Option nach Black-Scholes-Merton (mit stetiger Dividendenrendite q)."""
    call = art.lower().startswith("c")
    innerer = max(S - K, 0.0) if call else max(K - S, 0.0)
    if T <= 0 or sigma <= 0:
        delta = (1.0 if S > K else 0.0) if call else (-1.0 if S < K else 0.0)
        return OptionErgebnis(innerer, delta, 0.0, 0.0, 0.0, 0.0, innerer, 0.0)
    wT = math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma ** 2) * T) / (sigma * wT)
    d2 = d1 - sigma * wT
    dq, dr = math.exp(-q * T), math.exp(-r * T)
    if call:
        preis = S * dq * N(d1) - K * dr * N(d2)
        delta = dq * N(d1)
        theta = -S * dq * n(d1) * sigma / (2 * wT) - r * K * dr * N(d2) + q * S * dq * N(d1)
        rho = K * T * dr * N(d2)
    else:
        preis = K * dr * N(-d2) - S * dq * N(-d1)
        delta = dq * (N(d1) - 1.0)
        theta = -S * dq * n(d1) * sigma / (2 * wT) + r * K * dr * N(-d2) - q * S * dq * N(-d1)
        rho = -K * T * dr * N(-d2)
    gamma = dq * n(d1) / (S * sigma * wT)
    vega = S * dq * n(d1) * wT
    return OptionErgebnis(preis=preis, delta=delta, gamma=gamma, vega=vega / 100, theta=theta / 365,
                          rho=rho / 100, innerer_wert=innerer, zeitwert=preis - innerer)


def implizite_vola(marktpreis: float, S: float, K: float, T: float, r: float, q: float = 0.0,
                   art: str = "call") -> Optional[float]:
    """Implizite Volatilität per Bisektion. None, wenn der Preis außerhalb der Arbitragegrenzen liegt."""
    if marktpreis <= 0 or T <= 0:
        return None
    unten, oben = 1e-4, 5.0
    p_unten = black_scholes(S, K, T, r, unten, q, art).preis
    p_oben = black_scholes(S, K, T, r, oben, q, art).preis
    if not (p_unten - 1e-9 <= marktpreis <= p_oben + 1e-9):
        return None
    for _ in range(200):
        mitte = 0.5 * (unten + oben)
        if black_scholes(S, K, T, r, mitte, q, art).preis > marktpreis:
            oben = mitte
        else:
            unten = mitte
        if oben - unten < 1e-7:
            break
    return 0.5 * (unten + oben)


def auszahlung(S_T: float, K: float, praemie: float, art: str = "call", long: bool = True) -> float:
    """Gewinn oder Verlust je Option bei Fälligkeit."""
    wert = max(S_T - K, 0.0) if art.lower().startswith("c") else max(K - S_T, 0.0)
    g = wert - praemie
    return g if long else -g


# ----------------------------------------------------------------------------
# Anleihen (Stichtag an einem Kupontermin, keine Stückzinsen)
# ----------------------------------------------------------------------------
@dataclass
class AnleiheErgebnis:
    kurs: float              # in % vom Nennwert
    rendite: float           # Rendite bis Fälligkeit p. a.
    macaulay: float          # Jahre
    modifiziert: float       # Prozent Kursänderung je 1 Prozentpunkt Rendite (als Faktor)
    konvexitaet: float
    dv01: float              # Kursänderung je Basispunkt bei 100 Nennwert
    zahlungen: list          # (Zeitpunkt in Jahren, Zahlung, Barwert)


def _perioden(laufzeit: float, frequenz: int) -> int:
    return max(1, int(round(laufzeit * frequenz)))


def anleihe_kurs(kupon: float, laufzeit: float, rendite: float, frequenz: int = 1, nennwert: float = 100.0) -> float:
    k = _perioden(laufzeit, frequenz)
    c = nennwert * kupon / frequenz
    y = rendite / frequenz
    if abs(y) < 1e-12:
        return c * k + nennwert
    return sum(c / (1 + y) ** i for i in range(1, k + 1)) + nennwert / (1 + y) ** k


def anleihe_rendite(kurs: float, kupon: float, laufzeit: float, frequenz: int = 1, nennwert: float = 100.0) -> Optional[float]:
    """Rendite bis Fälligkeit aus dem Kurs (Bisektion zwischen −50 % und +100 %)."""
    unten, oben = -0.5, 1.0
    f = lambda y: anleihe_kurs(kupon, laufzeit, y, frequenz, nennwert) - kurs
    if f(unten) * f(oben) > 0:
        return None
    for _ in range(200):
        mitte = 0.5 * (unten + oben)
        if f(unten) * f(mitte) <= 0:
            oben = mitte
        else:
            unten = mitte
        if oben - unten < 1e-10:
            break
    return 0.5 * (unten + oben)


def anleihe_kennzahlen(kupon: float, laufzeit: float, rendite: float, frequenz: int = 1,
                       nennwert: float = 100.0) -> AnleiheErgebnis:
    k = _perioden(laufzeit, frequenz)
    c = nennwert * kupon / frequenz
    y = rendite / frequenz
    kurs = anleihe_kurs(kupon, laufzeit, rendite, frequenz, nennwert)
    zahlungen, mac, konv = [], 0.0, 0.0
    for i in range(1, k + 1):
        cf = c + (nennwert if i == k else 0.0)
        bw = cf / (1 + y) ** i
        t = i / frequenz
        zahlungen.append((t, cf, bw))
        mac += t * bw
        konv += bw * i * (i + 1)
    mac /= kurs
    modifiziert = mac / (1 + y)
    konvexitaet = konv / (kurs * (1 + y) ** 2 * frequenz ** 2)
    dv01 = modifiziert * kurs * 0.0001
    return AnleiheErgebnis(kurs=kurs, rendite=rendite, macaulay=mac, modifiziert=modifiziert,
                           konvexitaet=konvexitaet, dv01=dv01, zahlungen=zahlungen)
