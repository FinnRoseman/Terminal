"""Kennzahlen der Seite Anleihen (Renditetabellen, Zinskurven, Spreads, Leitzinsen), ohne Streamlit und testbar."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from terminal import markt, quellen

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
LAUFZEIT_NAMEN = {"3M": "3 Monate", "6M": "6 Monate", "1Y": "1 Jahr"}

# Feste Farbe je Land bzw. Reihe (Farbe folgt dem Land, nicht der Reihenfolge); geprüft auf Farbsehschwäche und Kontrast
FARBEN = {"Deutschland": "#2F62B5", "USA": "#C0842F", "Großbritannien": "#0A9A86", "Japan": "#8E5BB5",
          "Euroraum AAA": "#6E9A1E", "Italien": "#D0587A", "Frankreich": "#0A9A86", "Spanien": "#8E5BB5",
          "Griechenland": "#6E9A1E"}
SERIEN = ["#2F62B5", "#C0842F", "#0A9A86", "#8E5BB5", "#6E9A1E", "#D0587A"]
VERGLEICH_GRAU = "#A3AEBD"


def laufzeit_name(kuerzel: str) -> str:
    if kuerzel in LAUFZEIT_NAMEN:
        return LAUFZEIT_NAMEN[kuerzel]
    jahre = quellen.laufzeit_jahre(kuerzel)
    if jahre != jahre:  # NaN
        return kuerzel
    if jahre < 1:
        return f"{round(jahre * 12)} Monate"
    return f"{int(jahre)} Jahre" if jahre != 1 else "1 Jahr"


def bereinigt(s: pd.Series) -> pd.Series:
    s = pd.Series(s, dtype=float).dropna()
    if len(s) and not isinstance(s.index, pd.DatetimeIndex):
        s.index = pd.to_datetime(s.index)
    return s.sort_index()


def zeilen(tab: pd.DataFrame, laufzeiten: list, monatlich: bool = False) -> list:
    """Renditezeilen (markt.Zeile, Art „zins“) für die gewünschten Laufzeiten einer Kurventabelle Datum × Laufzeit.
    Unter dem Namen steht das Datum des letzten Werts, weil die Quellen unterschiedlich aktuell sind."""
    out = []
    for lz in laufzeiten:
        s = bereinigt(tab[lz]) if isinstance(tab, pd.DataFrame) and lz in tab.columns else pd.Series(dtype=float)
        z = markt.kennzahlen(s, "", laufzeit_name(lz), "zins")
        if z.datum is None:
            z.ticker = "keine Daten"
        else:
            z.ticker = f"Stand {MONATE[z.datum.month - 1]} {z.datum.year}" if monatlich else f"Stand {z.datum:%d.%m.%Y}"
        out.append(z)
    return out


def letzter_tag(tab: pd.DataFrame, bis: Optional[pd.Timestamp] = None, mindestens: int = 3) -> Optional[pd.Timestamp]:
    """Letzter Tag (bis einschließlich „bis“) mit mindestens „mindestens“ Laufzeiten."""
    if tab is None or tab.empty:
        return None
    voll = tab[tab.notna().sum(axis=1) >= min(mindestens, tab.shape[1])]
    if bis is not None:
        voll = voll[voll.index <= bis]
    return voll.index[-1] if len(voll) else None


def kurve(tab: pd.DataFrame, tag) -> list:
    """Punkte (Restlaufzeit in Jahren, Rendite) einer Zeile, nach Laufzeit sortiert."""
    if tag is None or tab is None or tag not in tab.index:
        return []
    zeile = tab.loc[tag]
    return sorted((quellen.laufzeit_jahre(k), float(v)) for k, v in zeile.items()
                  if pd.notna(v) and quellen.laufzeit_jahre(k) == quellen.laufzeit_jahre(k))


def kurven_stichtage(tab: pd.DataFrame) -> list:
    """(Bezeichnung, Tag) für heute, vor einem Monat und vor einem Jahr."""
    heute = letzter_tag(tab)
    if heute is None:
        return []
    out = [("heute", heute)]
    for name, versatz in (("vor einem Monat", pd.DateOffset(months=1)), ("vor einem Jahr", pd.DateOffset(years=1))):
        tag = letzter_tag(tab, heute - versatz)
        if tag is not None and tag >= heute - versatz - pd.Timedelta(days=10):
            out.append((name, tag))
    return out


def differenz(a: pd.Series, b: pd.Series, monatlich: bool = False) -> pd.Series:
    """a minus b in Prozentpunkten, nur an gemeinsamen Tagen (bzw. Monaten)."""
    a, b = bereinigt(a), bereinigt(b)
    if a.empty or b.empty:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    if monatlich:
        a = a.groupby(a.index.to_period("M")).last()
        b = b.groupby(b.index.to_period("M")).last()
        d = (a - b).dropna()
        d.index = d.index.to_timestamp()
        return d
    return (a - b).dropna()


def zum_stichtag(s: pd.Series, tag: pd.Timestamp) -> Optional[float]:
    s = bereinigt(s)
    vorher = s[s.index <= tag]
    return float(vorher.iloc[-1]) if len(vorher) else None


def leitzins_zeilen(tab: pd.DataFrame, namen: dict) -> list:
    """Je Notenbank: aktueller Satz, Datum der letzten Änderung, Veränderung in einem Jahr (Prozentpunkte)."""
    out = []
    for kuerzel, name in namen.items():
        if tab is None or kuerzel not in getattr(tab, "columns", []):
            continue
        s = bereinigt(tab[kuerzel])
        if s.empty:
            continue
        aktuell = float(s.iloc[-1])
        wechsel = s[s.diff().fillna(0).abs() > 1e-9]
        seit = wechsel.index[-1] if len(wechsel) else None
        vorher = float(s[s.index < seit].iloc[-1]) if seit is not None and len(s[s.index < seit]) else None
        vorjahr = zum_stichtag(s, s.index[-1] - pd.DateOffset(years=1))
        out.append({"kuerzel": kuerzel, "name": name, "satz": aktuell, "seit": seit,
                    "schritt": (aktuell - vorher) if vorher is not None else None,
                    "jahr": (aktuell - vorjahr) if vorjahr is not None else None, "stand": s.index[-1]})
    return out


def perzentil(s: pd.Series, wert: Optional[float] = None) -> Optional[float]:
    """Anteil der Werte in % (0–100), die kleiner oder gleich dem aktuellen sind."""
    s = bereinigt(s)
    if len(s) < 20:
        return None
    wert = float(s.iloc[-1]) if wert is None else wert
    return float((s <= wert).mean() * 100)


def lage_text(p: Optional[float]) -> str:
    if p is None:
        return ""
    if p <= 10:
        return "sehr niedrig"
    if p <= 30:
        return "niedrig"
    if p < 70:
        return "mittel"
    if p < 90:
        return "hoch"
    return "sehr hoch"
