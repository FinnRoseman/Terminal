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


# ----------------------------------------------------------------------------
# Zinsen: Bundesbank, BIS, EZB (SDMX), Finanzministerium Japan, Bank of England
# ----------------------------------------------------------------------------
def _zahl(text) -> float:
    """Zahl aus Text mit Punkt oder Komma als Dezimaltrenner; „.“, „-“ oder leer bedeuten fehlend."""
    if text is None:
        return float("nan")
    t = str(text).strip().strip('"').replace("\u2212", "-")
    if t in ("", ".", "-", "–", "NaN", "nan", "ND", "n.a."):
        return float("nan")
    if "," in t and "." not in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return float("nan")


def _trenner(text: str) -> str:
    kopf = str(text).lstrip("\ufeff").splitlines()[0] if str(text).strip() else ""
    return ";" if kopf.count(";") > kopf.count(",") else ","


def sdmx_csv(text: str, merkmal: Optional[str] = None) -> pd.DataFrame:
    """SDMX-CSV (EZB, BIS, Bundesbank) in eine Tabelle Datum × Reihe.

    merkmal: Spalte, die die Reihen unterscheidet (z. B. REF_AREA). Ohne Angabe heißt die einzige Spalte „wert“."""
    try:
        df = pd.read_csv(io.StringIO(str(text).lstrip("\ufeff")), sep=_trenner(text), dtype=str)
    except (pd.errors.ParserError, ValueError, IndexError):
        return pd.DataFrame()
    spalten = {c.upper(): c for c in df.columns}
    if "TIME_PERIOD" not in spalten or "OBS_VALUE" not in spalten:
        return pd.DataFrame()
    df = df.copy()
    df["_wert"] = df[spalten["OBS_VALUE"]].map(_zahl)
    df["_datum"] = pd.to_datetime(df[spalten["TIME_PERIOD"]], errors="coerce")
    df = df.dropna(subset=["_datum", "_wert"])
    if df.empty:
        return pd.DataFrame()
    if merkmal is not None and merkmal not in df.columns:
        merkmal = spalten.get(merkmal.upper())
    if merkmal is None:
        return df.groupby("_datum")["_wert"].last().to_frame("wert").sort_index()
    tab = df.pivot_table(index="_datum", columns=merkmal, values="_wert", aggfunc="last")
    tab.index.name = None
    tab.columns.name = None
    return tab.sort_index()


def _sdmx_xml_zeilen(text: str) -> list:
    """Beobachtungen aus SDMX-ML (generisch oder strukturspezifisch): Liste von (Reihenschlüssel, Datum, Wert)."""
    try:
        wurzel = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError:
        return []
    def lokal(tag):
        return tag.rsplit("}", 1)[-1]
    out = []
    for serie in wurzel.iter():
        if lokal(serie.tag) != "Series":
            continue
        teile = list(serie.attrib.values())
        for el in serie:
            if lokal(el.tag) == "SeriesKey":
                teile += [v.get("value", "") for v in el if lokal(v.tag) == "Value"]
        schluessel = ".".join(teile)
        for obs in serie:
            if lokal(obs.tag) != "Obs":
                continue
            zeit, wert = obs.get("TIME_PERIOD"), obs.get("OBS_VALUE")
            for el in obs:
                if lokal(el.tag) == "ObsDimension":
                    zeit = el.get("value")
                elif lokal(el.tag) == "ObsValue":
                    wert = el.get("value")
            if zeit is not None and wert is not None:
                out.append((schluessel, zeit, wert))
    return out


def sdmx_tabelle(text: str, muster: str) -> pd.DataFrame:
    """SDMX-Antwort (CSV oder XML) in eine Tabelle Datum × Reihe.

    muster: regulärer Ausdruck mit einer Gruppe; sie benennt die Reihe (z. B. r"R(\\d{2})XX" für die Laufzeit in der
    Bundesbank-Zinsstruktur oder r"^(US|XM|GB)$" für Länder). Gesucht wird in jeder Spalte bzw. im Reihenschlüssel."""
    text = str(text or "")
    if text.lstrip().startswith("<"):
        zeilen = []
        for schluessel, zeit, wert in _sdmx_xml_zeilen(text):
            treffer = None
            for teil in [schluessel] + schluessel.split("."):
                m = re.search(muster, teil)
                if m:
                    treffer = m.group(1)
                    break
            if treffer is not None:
                zeilen.append((treffer, pd.to_datetime(zeit, errors="coerce"), _zahl(wert)))
        df = pd.DataFrame(zeilen, columns=["reihe", "datum", "wert"]).dropna()
    else:
        try:
            roh = pd.read_csv(io.StringIO(text.lstrip("\ufeff")), sep=_trenner(text), dtype=str)
        except (pd.errors.ParserError, ValueError, IndexError):
            return pd.DataFrame()
        spalten = {c.upper(): c for c in roh.columns}
        if "TIME_PERIOD" not in spalten or "OBS_VALUE" not in spalten:
            return pd.DataFrame()
        reihe = None
        for c in roh.columns:
            if c in (spalten["TIME_PERIOD"], spalten["OBS_VALUE"]):
                continue
            gefunden = roh[c].astype(str).str.extract(muster, expand=False)
            if gefunden.notna().all():
                reihe = gefunden
                break
        if reihe is None:
            return pd.DataFrame()
        df = pd.DataFrame({"reihe": reihe, "datum": pd.to_datetime(roh[spalten["TIME_PERIOD"]], errors="coerce"),
                           "wert": roh[spalten["OBS_VALUE"]].map(_zahl)}).dropna()
    if df.empty:
        return pd.DataFrame()
    tab = df.pivot_table(index="datum", columns="reihe", values="wert", aggfunc="last")
    tab.index.name = None
    tab.columns.name = None
    return tab.sort_index()


def bundesbank_csv(text: str) -> pd.Series:
    """Eine Zeitreihe der Bundesbank: SDMX-CSV oder das CSV des Download-Bereichs (Kopfzeilen, Datum; Wert)."""
    tab = sdmx_csv(text)
    if not tab.empty and tab.shape[1] == 1:
        return tab.iloc[:, 0].rename(None)
    werte = {}
    for zeile in str(text).splitlines():
        m = re.match(r'^\s*"?(\d{4}-\d{2}(?:-\d{2})?)"?\s*[;,]\s*"?([^;"]*)"?', zeile)
        if m:
            v = _zahl(m.group(2))
            if v == v:  # nicht NaN
                werte[pd.Timestamp(m.group(1))] = v
    return pd.Series(werte, dtype=float).sort_index()


def _laufzeit_spalte(name: str) -> Optional[str]:
    """„10Y“, „10J“, „10 Jahre“, „R10XX“ → „10Y“; „6M“ → „6M“."""
    n = str(name).strip().upper().replace(" ", "")
    m = re.fullmatch(r"R?(\d{1,2})(XX|Y|J|JAHRE?|YEARS?)", n)
    if m:
        return f"{int(m.group(1))}Y"
    m = re.fullmatch(r"(\d{1,2})(M|MO|MONATE?)", n)
    if m:
        return f"{int(m.group(1))}M"
    return None


def mof_jgb_csv(text: str) -> pd.DataFrame:
    """Renditen japanischer Staatsanleihen (Finanzministerium, jgbcme*.csv): Datum × Laufzeit."""
    zeilen = str(text).splitlines()
    start = next((i for i, z in enumerate(zeilen) if z.split(",")[0].strip().strip('"').lower() == "date"), None)
    if start is None:
        return pd.DataFrame()
    kopf = [k.strip().strip('"') for k in zeilen[start].split(",")]
    namen = [_laufzeit_spalte(k) for k in kopf[1:]]
    daten = {}
    for z in zeilen[start + 1:]:
        teile = [t.strip().strip('"') for t in z.split(",")]
        if len(teile) < 2:
            continue
        datum = pd.to_datetime(teile[0].replace("/", "-"), errors="coerce")
        if pd.isna(datum):
            continue
        daten[datum] = {n: _zahl(v) for n, v in zip(namen, teile[1:]) if n}
    tab = pd.DataFrame.from_dict(daten, orient="index")
    return tab.sort_index().dropna(how="all") if not tab.empty else tab


def snb_reihe(text: str, code: str) -> pd.Series:
    """Eine Reihe aus einem SNB-Datenwürfel (CSV mit Semikolon, Spalten Date; D0; Value), z. B. „LZ“ = Leitzins."""
    werte = {}
    for z in str(text).splitlines():
        teile = [x.strip().strip('"') for x in z.split(";")]
        if len(teile) >= 3 and teile[1] == code:
            datum, wert = pd.to_datetime(teile[0], errors="coerce"), _zahl(teile[2])
            if not pd.isna(datum) and wert == wert:
                werte[datum] = wert
    return pd.Series(werte, dtype=float).sort_index()


def valet_reihe(daten: dict, code: str) -> pd.Series:
    """Reihe aus der Valet-Schnittstelle der Bank of Canada (JSON: observations → d, code → v)."""
    werte = {}
    for beob in (daten or {}).get("observations", []):
        datum = pd.to_datetime(beob.get("d"), errors="coerce")
        wert = _zahl((beob.get(code) or {}).get("v"))
        if not pd.isna(datum) and wert == wert:
            werte[datum] = wert
    return pd.Series(werte, dtype=float).sort_index()


def boj_reihe(daten) -> pd.Series:
    """Reihe aus der Schnittstelle der Bank of Japan (JSON). Gesucht wird ein Eintrag mit gleich langen Listen
    SURVEY_DATES und VALUES; Daten wie 20261230 oder 202612."""
    def finden(obj):
        if isinstance(obj, dict):
            schluessel = {str(k).upper(): k for k in obj}
            if "SURVEY_DATES" in schluessel and "VALUES" in schluessel:
                d, v = obj[schluessel["SURVEY_DATES"]], obj[schluessel["VALUES"]]
                if isinstance(d, list) and isinstance(v, list) and len(d) == len(v):
                    return d, v
            for wert in obj.values():
                treffer = finden(wert)
                if treffer:
                    return treffer
        elif isinstance(obj, list):
            for wert in obj:
                treffer = finden(wert)
                if treffer:
                    return treffer
        return None
    treffer = finden(daten)
    if not treffer:
        return pd.Series(dtype=float)
    werte = {}
    for d, v in zip(*treffer):
        text = str(d).strip()
        datum = pd.to_datetime(text, format={8: "%Y%m%d", 6: "%Y%m"}.get(len(text)), errors="coerce") \
            if text.isdigit() else pd.to_datetime(text, errors="coerce")
        wert = _zahl(v)
        if not pd.isna(datum) and wert == wert:
            werte[datum] = wert
    return pd.Series(werte, dtype=float).sort_index()


def boe_csv(text: str, namen: dict) -> pd.DataFrame:
    """Bank-of-England-Datenbank (CSV): Kopfzeile DATE plus Reihencodes, Datum wie „29 Dec 2026“.
    namen: Reihencode → Spaltenname (z. B. IUDMNZC → 10Y)."""
    zeilen = [z for z in str(text).splitlines() if z.strip()]
    start = next((i for i, z in enumerate(zeilen) if z.upper().startswith("DATE")), None)
    if start is None:
        return pd.DataFrame()
    try:
        df = pd.read_csv(io.StringIO("\n".join(zeilen[start:])), dtype=str)
    except (pd.errors.ParserError, ValueError):
        return pd.DataFrame()
    df.columns = [c.strip().upper() for c in df.columns]
    df["DATE"] = pd.to_datetime(df["DATE"], format="mixed", dayfirst=True, errors="coerce")
    df = df.dropna(subset=["DATE"]).set_index("DATE")
    tab = pd.DataFrame({namen[c]: df[c].map(_zahl) for c in df.columns if c in namen}, index=df.index)
    tab.index.name = None
    return tab.sort_index().dropna(how="all")
