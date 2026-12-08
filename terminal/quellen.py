"""Aufbereitung der Rohdaten aus Yahoo, FRED, EZB und RSS-Feeds (ohne Netzwerk, testbar)."""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional

import pandas as pd


# ----------------------------------------------------------------------------
# Yahoo
# ----------------------------------------------------------------------------
def schlusskurse(df: pd.DataFrame, tickers: list) -> pd.DataFrame:
    """Schlusskurse aus dem Ergebnis von yf.download – egal ob ein oder mehrere Ticker, mit oder ohne MultiIndex."""
    if df is None or len(df) == 0:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        for ebene in (0, 1):
            if "Close" in df.columns.get_level_values(ebene):
                out = df.xs("Close", axis=1, level=ebene)
                break
        else:
            return pd.DataFrame()
    else:
        if "Close" not in df.columns:
            return pd.DataFrame()
        out = df[["Close"]].rename(columns={"Close": tickers[0] if tickers else "Close"})
    out = out.copy()
    out.index = pd.to_datetime(out.index)
    if getattr(out.index, "tz", None) is not None:
        out.index = out.index.tz_localize(None)
    return out.sort_index()


def news_normalisieren(eintraege: list, ticker: str = "") -> list:
    """Yahoo-Nachrichten in ein einheitliches Format (alte und neue yfinance-Struktur)."""
    out = []
    for e in eintraege or []:
        inhalt = e.get("content") if isinstance(e, dict) else None
        if isinstance(inhalt, dict):
            titel = inhalt.get("title")
            link = ((inhalt.get("canonicalUrl") or {}).get("url") or (inhalt.get("clickThroughUrl") or {}).get("url"))
            quelle = (inhalt.get("provider") or {}).get("displayName") or "Yahoo Finance"
            zeit = _zeit(inhalt.get("pubDate") or inhalt.get("displayTime"))
        elif isinstance(e, dict):
            titel, link, quelle = e.get("title"), e.get("link"), e.get("publisher") or "Yahoo Finance"
            ts = e.get("providerPublishTime")
            zeit = datetime.fromtimestamp(ts, tz=timezone.utc) if isinstance(ts, (int, float)) else None
        else:
            continue
        if titel and link:
            out.append({"titel": titel.strip(), "link": link, "quelle": quelle, "zeit": zeit, "ticker": ticker})
    return out


# ----------------------------------------------------------------------------
# FRED und EZB
# ----------------------------------------------------------------------------
def fred_csv(text: str, code: str) -> pd.Series:
    """FRED-Download (fredgraph.csv) in eine Zeitreihe; fehlende Werte stehen dort als „.“."""
    df = pd.read_csv(io.StringIO(text), na_values=".")
    if df.shape[1] < 2:
        return pd.Series(dtype=float, name=code)
    df.columns = ["datum", code] + list(df.columns[2:])
    s = pd.Series(pd.to_numeric(df[code], errors="coerce").values, index=pd.to_datetime(df["datum"]), name=code)
    return s.dropna().sort_index()


def ezb_csv(text: str) -> pd.DataFrame:
    """EZB-Datenportal (format=csvdata) in eine Tabelle: Laufzeit-Kürzel × Datum → Wert."""
    df = pd.read_csv(io.StringIO(text))
    if not {"KEY", "TIME_PERIOD", "OBS_VALUE"} <= set(df.columns):
        return pd.DataFrame()
    df["laufzeit"] = df["KEY"].str.extract(r"SR_(\d+[YM])$", expand=False)
    df = df.dropna(subset=["laufzeit"])
    tab = df.pivot_table(index="TIME_PERIOD", columns="laufzeit", values="OBS_VALUE", aggfunc="last")
    tab.index = pd.to_datetime(tab.index)
    return tab.sort_index()


def ezb_reihe_csv(text: str) -> pd.Series:
    """Eine einzelne Zeitreihe aus dem EZB-Datenportal (format=csvdata)."""
    df = pd.read_csv(io.StringIO(text))
    if not {"TIME_PERIOD", "OBS_VALUE"} <= set(df.columns):
        return pd.Series(dtype=float)
    s = pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values, index=pd.to_datetime(df["TIME_PERIOD"]))
    return s.dropna().sort_index()


def laufzeit_jahre(kuerzel: str) -> float:
    m = re.fullmatch(r"(\d+)([YM])", kuerzel)
    if not m:
        return float("nan")
    zahl = int(m.group(1))
    return zahl if m.group(2) == "Y" else zahl / 12


# ----------------------------------------------------------------------------
# RSS und Atom
# ----------------------------------------------------------------------------
def _zeit(wert) -> Optional[datetime]:
    """Zeitangabe aus RSS-Datum, ISO-Text oder Unix-Zeit (Sekunden oder Millisekunden)."""
    if wert is None or wert == "":
        return None
    if isinstance(wert, (int, float)) or (isinstance(wert, str) and wert.strip().isdigit()):
        zahl = float(wert)
        if zahl > 1e11:  # Millisekunden
            zahl /= 1000
        try:
            return datetime.fromtimestamp(zahl, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(wert, str):
        return None
    wert = wert.strip()
    try:
        z = parsedate_to_datetime(wert)
    except (TypeError, ValueError, IndexError):
        try:
            z = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        except ValueError:
            return None
    return z if z.tzinfo else z.replace(tzinfo=timezone.utc)


def _text(el, *namen) -> Optional[str]:
    for name in namen:
        x = el.find(name)
        if x is not None and (x.text or "").strip():
            return x.text.strip()
    return None


def rss(text: str, quelle: str) -> list:
    """Schlagzeilen aus RSS 2.0 oder Atom. Es werden nur Titel, Link und Zeit übernommen."""
    try:
        wurzel = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError:
        return []
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for item in wurzel.iter("item"):
        titel, link = _text(item, "title"), _text(item, "link")
        if titel and link:
            out.append({"titel": titel, "link": link, "quelle": quelle,
                        "zeit": _zeit(_text(item, "pubDate", "{http://purl.org/dc/elements/1.1/}date"))})
    for entry in wurzel.iter(f"{atom}entry"):
        titel = _text(entry, f"{atom}title")
        link_el = entry.find(f"{atom}link")
        link = link_el.get("href") if link_el is not None else None
        if titel and link:
            out.append({"titel": titel, "link": link, "quelle": quelle,
                        "zeit": _zeit(_text(entry, f"{atom}updated", f"{atom}published"))})
    return out
