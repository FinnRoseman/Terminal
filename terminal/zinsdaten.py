"""Zinsdaten offizieller Stellen mit Zwischenspeicher: Bundesbank, EZB, Bank of England, Finanzministerium Japan
und BIS. Fehlschläge werden nicht gespeichert; jede Funktion liefert dann eine leere
Tabelle oder Reihe, die Seite zeigt einen Hinweis.

Alle Quellen erlauben die Weiterverwendung mit Quellenangabe (siehe Fußzeile der Seite Anleihen).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st

from terminal import quellen
from terminal.daten import KOPF, leere_reihe

SDMX_CSV = {**KOPF, "Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}
DE_LAUFZEITEN = [1, 2, 3, 5, 7, 10, 15, 20, 30]


def _start(jahre: float) -> str:
    return (date.today() - timedelta(days=int(365.25 * jahre) + 40)).isoformat()


def _sortiert(tab: pd.DataFrame) -> pd.DataFrame:
    """Spalten nach Laufzeit ordnen (3M, 6M, 1Y, 2Y …)."""
    if tab.empty:
        return tab
    return tab[sorted(tab.columns, key=quellen.laufzeit_jahre)]


# ----------------------------------------------------------------------------
# Bundesbank: aus der Zinsstruktur abgeleitete Renditen börsennotierter Bundeswertpapiere (Tageswerte)
# ----------------------------------------------------------------------------
def _bbk_schluessel(n: int) -> str:
    return f"D.I.ZAR.ZI.EUR.S1311.B.A604.R{n:02d}XX.R.A.A._Z._Z.A"


def _sdmx_holen(url: str, params: dict, muster: str) -> pd.DataFrame:
    """SDMX-Abfrage erst als CSV, dann als XML (Standardantwort) versuchen."""
    for kopf in (SDMX_CSV, {**KOPF, "Accept": "application/vnd.sdmx.structurespecificdata+xml;version=2.1"}, KOPF):
        try:
            r = requests.get(url, params=params, headers=kopf, timeout=30)
            r.raise_for_status()
        except requests.RequestException:
            continue
        tab = quellen.sdmx_tabelle(r.content.decode("utf-8", errors="ignore"), muster)
        if not tab.empty:
            return tab
    return pd.DataFrame()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _bund_kurve(jahre: int) -> pd.DataFrame:
    start = _start(jahre)
    alle = "D.I.ZAR.ZI.EUR.S1311.B.A604." + "+".join(f"R{n:02d}XX" for n in DE_LAUFZEITEN) + ".R.A.A._Z._Z.A"
    tab = _sdmx_holen(f"https://api.statistiken.bundesbank.de/rest/data/BBSIS/{alle}",
                      {"startPeriod": start, "detail": "dataonly"}, r"R(\d{2})XX")
    if tab.shape[1] >= 5:
        tab.columns = [f"{int(c)}Y" for c in tab.columns]
        return _sortiert(tab)

    def eine(n: int) -> pd.Series:  # Ausweichweg: jede Laufzeit einzeln über den Download-Bereich
        r = requests.get(f"https://api.statistiken.bundesbank.de/rest/download/BBSIS/{_bbk_schluessel(n)}",
                         params={"format": "csv", "lang": "en"}, headers=KOPF, timeout=30)
        r.raise_for_status()
        s = quellen.bundesbank_csv(r.content.decode("utf-8", errors="ignore"))
        return s[s.index >= pd.Timestamp(start)]

    with ThreadPoolExecutor(max_workers=5) as pool:
        reihen = dict(zip(DE_LAUFZEITEN, pool.map(lambda n: _sicher(eine, n), DE_LAUFZEITEN)))
    tab = pd.DataFrame({f"{n}Y": s for n, s in reihen.items() if len(s)})
    if tab.shape[1] < 3:
        raise LookupError("Bundesbank-Zinsstruktur ist leer.")
    return _sortiert(tab)


def _sicher(fn, *args):
    try:
        return fn(*args)
    except Exception:
        return pd.Series(dtype=float)


def bund_kurve(jahre: int = 11) -> pd.DataFrame:
    """Renditen deutscher Bundeswertpapiere je Restlaufzeit (1 bis 30 Jahre), Zeilen = Börsentage."""
    try:
        return _bund_kurve(jahre)
    except Exception:
        return pd.DataFrame()


# ----------------------------------------------------------------------------
# Japan (Finanzministerium)
# ----------------------------------------------------------------------------
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _japan() -> pd.DataFrame:
    teile = []
    for url in ("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv",
                "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"):
        try:
            r = requests.get(url, headers=KOPF, timeout=30)
            r.raise_for_status()
            teile.append(quellen.mof_jgb_csv(r.content.decode("utf-8", errors="ignore")))
        except requests.RequestException:
            continue
    teile = [t for t in teile if not t.empty]
    if not teile:
        raise LookupError("Keine JGB-Renditen.")
    tab = pd.concat(teile)
    tab = tab[~tab.index.duplicated(keep="last")].sort_index()
    return _sortiert(tab[tab.index >= pd.Timestamp(_start(11))])


def japan() -> pd.DataFrame:
    """Renditen japanischer Staatsanleihen (1 bis 40 Jahre), Zeilen = Tage."""
    try:
        return _japan()
    except Exception:
        return pd.DataFrame()


# ----------------------------------------------------------------------------
# Großbritannien (Bank of England, Nullkupon-Renditen)
# ----------------------------------------------------------------------------
BOE_REIHEN = {"IUDSNZC": "5Y", "IUDMNZC": "10Y", "IUDLNZC": "20Y"}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _grossbritannien() -> pd.DataFrame:
    start = date.today() - timedelta(days=int(365.25 * 11))
    r = requests.get("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp",
                     params={"csv.x": "yes", "Datefrom": start.strftime("%d/%b/%Y"), "Dateto": "now",
                             "SeriesCodes": ",".join(BOE_REIHEN), "CSVF": "TN", "UsingCodes": "Y", "VPD": "Y",
                             "VFD": "N"},
                     headers={**KOPF, "Accept": "text/csv,*/*"}, timeout=30)
    r.raise_for_status()
    tab = quellen.boe_csv(r.text, BOE_REIHEN)
    if tab.empty:
        raise LookupError("Keine Gilt-Renditen.")
    return _sortiert(tab)


def grossbritannien() -> pd.DataFrame:
    """Renditen britischer Staatsanleihen (Nullkupon, 5/10/20 Jahre), Zeilen = Tage."""
    try:
        return _grossbritannien()
    except Exception:
        return pd.DataFrame()


# ----------------------------------------------------------------------------
# EZB: langfristige Zinsen je Land (Monatswerte) und €STR; BIS: Leitzinsen
# ----------------------------------------------------------------------------
EURO_LAENDER = {"DE": "Deutschland", "NL": "Niederlande", "AT": "Österreich", "FI": "Finnland", "IE": "Irland",
                "FR": "Frankreich", "BE": "Belgien", "ES": "Spanien", "PT": "Portugal", "IT": "Italien",
                "GR": "Griechenland"}


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def _euro_10j() -> pd.DataFrame:
    schluessel = f"M.{'+'.join(EURO_LAENDER)}.L.L40.CI.0000.EUR.N.Z"
    r = requests.get(f"https://data-api.ecb.europa.eu/service/data/IRS/{schluessel}",
                     params={"format": "csvdata", "startPeriod": _start(11)[:7]}, headers=KOPF, timeout=30)
    r.raise_for_status()
    tab = quellen.sdmx_tabelle(r.text, "^(" + "|".join(EURO_LAENDER) + ")$")
    if tab.empty:
        raise LookupError("Keine EZB-Langfristzinsen.")
    return tab


def euro_10j() -> pd.DataFrame:
    """Rendite zehnjähriger Staatsanleihen je Euroland (Monatsdurchschnitt, Konvergenzkriterium), Spalten = Länder."""
    try:
        return _euro_10j()
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _estr() -> pd.Series:
    r = requests.get("https://data-api.ecb.europa.eu/service/data/EST/B.EU000A2X2A25.WT",
                     params={"format": "csvdata", "startPeriod": _start(3)}, headers=KOPF, timeout=30)
    r.raise_for_status()
    s = quellen.ezb_reihe_csv(r.text)
    if s.empty:
        raise LookupError("€STR leer.")
    return s


def estr() -> pd.Series:
    """Euro Short-Term Rate (Tagesgeldsatz im Euroraum) in %."""
    try:
        return _estr()
    except Exception:
        return leere_reihe("ESTR")


NOTENBANKEN = {"US": "Fed (USA)", "XM": "EZB (Euroraum)", "GB": "Bank of England", "JP": "Bank of Japan",
               "CH": "SNB (Schweiz)", "CA": "Bank of Canada", "AU": "Reserve Bank of Australia",
               "SE": "Riksbank (Schweden)", "NO": "Norges Bank", "CN": "People's Bank of China",
               "IN": "Reserve Bank of India", "BR": "Banco Central do Brasil"}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _leitzinsen(jahre: int) -> pd.DataFrame:
    schluessel = "D." + "+".join(NOTENBANKEN)
    muster = "^(" + "|".join(NOTENBANKEN) + ")$"
    params = {"startPeriod": _start(jahre), "detail": "dataonly"}
    for url in (f"https://stats.bis.org/api/v1/data/WS_CBPOL/{schluessel}/all",
                f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/{schluessel}"):
        tab = _sdmx_holen(url, params, muster)
        if not tab.empty:
            return tab.ffill()
    raise LookupError("Keine BIS-Leitzinsen.")


def leitzinsen(jahre: int = 11) -> pd.DataFrame:
    """Leitzinsen der wichtigsten Notenbanken laut BIS (Tageswerte), Spalten = Länderkürzel."""
    try:
        return _leitzinsen(jahre)
    except Exception:
        return pd.DataFrame()
