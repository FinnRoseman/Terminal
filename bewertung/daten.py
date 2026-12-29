"""Datenbeschaffung über yfinance und Aufbereitung in ein einheitliches Format.

Alle Beträge werden in Mio. der Berichtswährung (``fin_waehrung``) gespeichert.
Der Kurs bleibt in der Handelswährung (``waehrung``); ``fx`` rechnet um:
1 Einheit Berichtswährung = ``fx`` Einheiten Handelswährung.
"""
from __future__ import annotations

import importlib
import math
import time
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

MIO = 1e6
INFO_VERSUCHE = 3      # Yahoo sperrt Cloud-Server zeitweise – Stammdaten werden deshalb mehrmals angefragt
INFO_PAUSE = 1.5       # Sekunden; wächst mit jedem Versuch

# Mögliche Zeilennamen in yfinance (erste vorhandene wird genommen)
ZEILEN = {
    # GuV
    "umsatz": ["Total Revenue", "Operating Revenue"],
    "ebit": ["Operating Income", "Total Operating Income As Reported", "EBIT"],
    "abschreibungen_guv": ["Reconciled Depreciation", "Depreciation And Amortization In Income Statement",
                           "Depreciation Amortization Depletion Income Statement"],
    "ebt": ["Pretax Income"],
    "steuern": ["Tax Provision"],
    "nettoergebnis": ["Net Income Common Stockholders", "Net Income",
                      "Net Income From Continuing Operation Net Minority Interest"],
    "nettoergebnis_inkl_minderheiten": ["Net Income Including Noncontrolling Interests"],
    "aktien_verwaessert": ["Diluted Average Shares"],
    # Bilanz
    "finanzschulden": ["Total Debt"],
    "pensionen": ["Non Current Pension And Other Postretirement Benefit Plans",
                  "Pensionand Other Post Retirement Benefit Plans", "Employee Benefits"],
    "cash": ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"],
    "beteiligungen": ["Investments And Advances", "Long Term Equity Investment"],
    "minderheiten": ["Minority Interest"],
    "eigenkapital": ["Stockholders Equity", "Common Stock Equity"],
    "forderungen": ["Accounts Receivable", "Receivables"],
    "vorraete": ["Inventory"],
    "verbindlichkeiten_lul": ["Accounts Payable", "Payables"],
    # Kapitalflussrechnung
    "cfo": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capex": ["Capital Expenditure", "Purchase Of PPE"],
    "abschreibungen_cf": ["Depreciation And Amortization", "Depreciation Amortization Depletion"],
    "sbc": ["Stock Based Compensation"],
    "nwc_veraenderung": ["Change In Working Capital"],
    "nettokredit": ["Net Issuance Payments Of Debt"],
    "kredit_aufnahme": ["Issuance Of Debt", "Long Term Debt Issuance"],
    "kredit_tilgung": ["Repayment Of Debt", "Long Term Debt Payments"],
    "rueckkaeufe": ["Repurchase Of Capital Stock", "Common Stock Payments"],
    "dividenden": ["Cash Dividends Paid", "Common Stock Dividend Paid"],
}

# Richtwerte für den risikolosen Zins (10-jährige Staatsanleihe) je Berichtswährung.
# USD wird live über ^TNX geladen; alle Werte lassen sich in der App überschreiben.
RISIKOLOS_RICHTWERT = {
    "USD": 0.050, "EUR": 0.033, "GBP": 0.045, "CHF": 0.008, "DKK": 0.031, "SEK": 0.026,
    "NOK": 0.039, "JPY": 0.016, "CAD": 0.035, "AUD": 0.044, "HKD": 0.040, "CNY": 0.018,
    "KRW": 0.030, "TWD": 0.016,
}


@dataclass
class Firmendaten:
    ticker: str
    name: str = ""
    sektor: str = ""
    branche: str = ""
    land: str = ""
    waehrung: str = "USD"
    fin_waehrung: str = "USD"
    fx: float = 1.0
    kurs: float = 0.0
    aktien: float = 0.0
    basis: str = ""
    stichtag: str = ""
    # GuV (Mio. Berichtswährung)
    umsatz: Optional[float] = None
    ebit: Optional[float] = None
    abschreibungen: float = 0.0
    zins_netto: float = 0.0
    ebt: Optional[float] = None
    steuern: Optional[float] = None
    nettoergebnis: Optional[float] = None
    minderheiten_quote: float = 0.0
    # Bilanz
    finanzschulden: float = 0.0
    pensionen: float = 0.0
    cash: float = 0.0
    beteiligungen: float = 0.0
    minderheiten: float = 0.0
    eigenkapital: Optional[float] = None
    nwc: float = 0.0
    # Kapitalflussrechnung
    cfo: Optional[float] = None
    capex: float = 0.0
    sbc: float = 0.0
    nwc_zunahme: float = 0.0
    nettokredit: float = 0.0
    rueckkaeufe: float = 0.0
    dividenden: float = 0.0
    # Markt und Konsens
    beta: Optional[float] = None
    forward_eps: Optional[float] = None
    trailing_pe: Optional[float] = None
    analyst_wachstum: list = field(default_factory=list)
    analyst_wachstum_5j: Optional[float] = None
    risikoloser_zins: Optional[float] = None
    risikoloser_zins_quelle: str = ""
    # Historie (älteste zuerst)
    hist_jahre: list = field(default_factory=list)
    hist_umsatz: list = field(default_factory=list)
    hist_ebitda_marge: list = field(default_factory=list)
    hist_abschreibung_quote: list = field(default_factory=list)
    hist_capex_quote: list = field(default_factory=list)
    hist_steuerquote: list = field(default_factory=list)
    hist_nwc_quote: list = field(default_factory=list)
    # Datenqualität
    fehlend: list = field(default_factory=list)
    hinweise: list = field(default_factory=list)
    unvollstaendig: bool = False   # True, wenn auch der Ersatz keine Branche liefert (Unternehmenstyp geraten)
    ersatzdaten: bool = False      # True, wenn Stammdaten aus Kursdaten und Yahoo-Suche stammen
    yahoo_fehler: str = ""         # letzte Fehlermeldung der Stammdaten-Abfrage

    # ---- abgeleitete Größen ----
    @property
    def ebitda(self) -> Optional[float]:
        if self.ebit is None:
            return None
        return self.ebit + (self.abschreibungen or 0.0)

    @property
    def kurs_fin(self) -> float:
        return self.kurs / self.fx if self.fx else self.kurs

    @property
    def marktkap(self) -> float:
        return self.kurs_fin * self.aktien

    @property
    def nettoverschuldung(self) -> float:
        return self.finanzschulden + self.pensionen - self.cash

    @property
    def bruecke(self) -> float:
        """Abzugsposten vom Enterprise Value zum Eigenkapitalwert."""
        return self.nettoverschuldung + self.minderheiten - self.beteiligungen

    @property
    def ev(self) -> float:
        return self.marktkap + self.bruecke

    @property
    def steuerquote(self) -> Optional[float]:
        if self.ebt and self.ebt > 0 and self.steuern is not None:
            return self.steuern / self.ebt
        return None

    @property
    def fcff(self) -> Optional[float]:
        if self.ebit is None:
            return None
        t = _klemmen(self.steuerquote if self.steuerquote is not None else 0.25, 0.0, 0.4)
        return self.ebit * (1 - t) + self.abschreibungen - self.capex - self.nwc_zunahme

    @property
    def fcfe(self) -> Optional[float]:
        if self.cfo is None:
            return None
        return self.cfo - self.capex + self.nettokredit

    @property
    def fcfe_normalisiert(self) -> Optional[float]:
        """Operativer Cashflow − Capex − aktienbasierte Vergütung (ohne Schuldenaufnahme/-tilgung)."""
        if self.cfo is None:
            return None
        return self.cfo - self.capex - self.sbc

    @property
    def eps(self) -> Optional[float]:
        if self.nettoergebnis is None or not self.aktien:
            return None
        return self.nettoergebnis / self.aktien

    @property
    def buchwert_je_aktie(self) -> Optional[float]:
        if self.eigenkapital is None or not self.aktien:
            return None
        return self.eigenkapital / self.aktien

    @property
    def roe(self) -> Optional[float]:
        if self.eigenkapital and self.eigenkapital > 0 and self.nettoergebnis is not None:
            return self.nettoergebnis / self.eigenkapital
        return None

    @property
    def dividende_je_aktie(self) -> float:
        return self.dividenden / self.aktien if self.aktien else 0.0

    @property
    def rueckkauf_je_aktie(self) -> float:
        return self.rueckkaeufe / self.aktien if self.aktien else 0.0

    @property
    def ausschuettungsquote(self) -> Optional[float]:
        if self.nettoergebnis and self.nettoergebnis > 0:
            return self.dividenden / self.nettoergebnis
        return None

    @property
    def gesamt_ausschuettungsquote(self) -> Optional[float]:
        if self.nettoergebnis and self.nettoergebnis > 0:
            return (self.dividenden + self.rueckkaeufe) / self.nettoergebnis
        return None

    @property
    def umsatz_cagr(self) -> Optional[float]:
        u = [x for x in self.hist_umsatz if x and x > 0]
        if len(u) < 2:
            return None
        return (u[-1] / u[0]) ** (1 / (len(u) - 1)) - 1

    @property
    def kgv(self) -> Optional[float]:
        e = self.eps
        if e and e > 0:
            return self.kurs_fin / e
        return None


# ----------------------------------------------------------------------------
# Hilfsfunktionen
# ----------------------------------------------------------------------------
def _klemmen(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _sicher(fn, standard=None):
    try:
        return fn()
    except Exception:  # yfinance wirft je nach Version/Ticker unterschiedliche Fehler
        return standard


def _gueltig(df) -> bool:
    return isinstance(df, pd.DataFrame) and not df.empty


def _sortiert(df):
    """Spalten absteigend nach Datum (neueste zuerst)."""
    if not _gueltig(df):
        return df
    try:
        return df.reindex(sorted(df.columns, reverse=True), axis=1)
    except TypeError:
        return df


def _wert(df, schluessel: str, spalte: int = 0) -> Optional[float]:
    if not _gueltig(df) or spalte >= df.shape[1]:
        return None
    for name in ZEILEN[schluessel]:
        if name in df.index:
            v = df.loc[name]
            if isinstance(v, pd.DataFrame):  # doppelte Zeilennamen
                v = v.iloc[0]
            v = v.iloc[spalte]
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
            if not math.isnan(v):
                return v / MIO
    return None


def analysten_wachstum(rev, umsatz_ist_mio: Optional[float]) -> list:
    """Umsatzwachstum laut Konsens für das laufende und nächste Geschäftsjahr.

    Yahoos Spalte „growth“ bezieht sich auf „yearAgoRevenue“, das bei manchen Werten (z. B. nach Umstellungen oder
    bei japanischen Handelshäusern) nicht zum berichteten Umsatz passt; dann entstehen Werte wie +250 %. Deshalb gilt
    nur ein plausibles Wachstum; sonst wird es aus der Schätzung und dem zuletzt berichteten Jahresumsatz berechnet.
    """
    def zahl_(zeile, spalte):
        try:
            v = float(rev.loc[zeile, spalte])
        except (KeyError, TypeError, ValueError):
            return None
        return None if math.isnan(v) else v

    def plausibel(g):
        return g is not None and -0.5 < g < 0.6

    out = []
    basis = umsatz_ist_mio * MIO if umsatz_ist_mio else None
    for zeile in ("0y", "+1y"):
        if zeile not in rev.index:
            break
        g = zahl_(zeile, "growth")
        avg = zahl_(zeile, "avg")
        if basis and avg:
            eigen = avg / basis - 1
            if plausibel(eigen) and (not plausibel(g) or abs(eigen - g) > 0.25):
                g = eigen
        if not plausibel(g):
            break
        out.append(g)
        basis = avg or (basis * (1 + g) if basis else None)
    return out


def _jahr(spalte) -> str:
    try:
        return str(pd.Timestamp(spalte).year)
    except Exception:
        return str(spalte)


def _letzter_kurs(yf, symbol: str) -> Optional[float]:
    hist = _sicher(lambda: yf.Ticker(symbol).history(period="5d"))
    if _gueltig(hist) and "Close" in hist:
        s = hist["Close"].dropna()
        if len(s):
            return float(s.iloc[-1])
    return None


def _info_laden(tk, fehler: Optional[list] = None) -> dict:
    """Stammdaten mit Wiederholung: Yahoo antwortet bei Überlast oft mit leeren Daten oder „Too Many Requests“.

    Fehlermeldungen von Yahoo landen in ``fehler`` (falls übergeben), damit sie in der App sichtbar werden.
    """
    for versuch in range(INFO_VERSUCHE):
        try:
            info = tk.info or {}
        except Exception as e:  # HTTP-Fehler, Sperre, ungültiges Cookie …
            info = {}
            if fehler is not None:
                fehler.append(f"{type(e).__name__}: {e}"[:240])
        if info.get("longName") or info.get("shortName") or info.get("currentPrice") or info.get("regularMarketPrice"):
            return info
        if versuch < INFO_VERSUCHE - 1:
            time.sleep(INFO_PAUSE * (versuch + 1))
    return {}


def _suche(yf, ticker: str) -> dict:
    """Name, Branche und Wertpapierart über die Yahoo-Suche – ein anderer Endpunkt als die Stammdaten."""
    s = _sicher(lambda: yf.Search(ticker, max_results=6, news_count=0, lists_count=0, raise_errors=False))
    for q in (getattr(s, "quotes", None) or []):
        if str(q.get("symbol", "")).upper() == ticker.upper():
            out = {}
            for ziel, quelle in (("longName", "longname"), ("shortName", "shortname"), ("sector", "sector"),
                                 ("industry", "industry"), ("quoteType", "quoteType"), ("exchange", "exchange")):
                if q.get(quelle):
                    out[ziel] = q[quelle]
            return out
    return {}


_KENNZAHLEN = {"Trailing P/E": "trailingPE", "Forward P/E": "forwardPE", "Price/Book": "priceToBook",
               "Enterprise Value/Revenue": "enterpriseToRevenue", "Enterprise Value/EBITDA": "enterpriseToEbitda",
               "Market Cap": "marketCap", "Enterprise Value": "enterpriseValue"}


def _kennzahlen(tk) -> dict:
    """KGV, KBV, EV-Multiples über die Zeitreihen-Schnittstelle (funktioniert auch ohne Yahoo-Anmeldung)."""
    fn = getattr(tk, "get_valuation_measures", None)
    if fn is None:
        return {}
    df = _sicher(lambda: fn(freq="quarterly", periods=0))
    if df is None or getattr(df, "empty", True) or "Current" not in getattr(df, "columns", []):
        return {}
    out = {}
    for label, schluessel in _KENNZAHLEN.items():
        if label in df.index:
            v = df.loc[label, "Current"]
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                out[schluessel] = float(v)
    return out


def ersatz_info(tk, yf, ticker: str) -> dict:
    """Stammdaten-Ersatz, wenn Yahoos Stammdaten-Abfrage scheitert: Kursdaten (fast_info), Yahoo-Suche und
    Bewertungskennzahlen aus der Zeitreihen-Schnittstelle."""
    info = _fast_info(tk)
    if not info:
        return {}
    info.update(_suche(yf, ticker))
    for k, v in _kennzahlen(tk).items():
        info.setdefault(k, v)
    return info


# Vergleichsindex für ein geschätztes Beta, nach Handelswährung
BETA_INDEX = {"USD": "^GSPC", "EUR": "^STOXX50E", "GBP": "^FTSE", "CHF": "^SSMI", "DKK": "^OMXC25", "SEK": "^OMX",
              "JPY": "^N225", "HKD": "^HSI", "CAD": "^GSPTSE", "AUD": "^AXJO"}


def beta_schaetzen(yf, ticker: str, waehrung: str) -> tuple:
    """Beta aus zwei Jahren Wochenrenditen gegen den passenden Leitindex. Gibt (Beta, Index) oder (None, Index)."""
    index = BETA_INDEX.get(waehrung, "^GSPC")
    df = _sicher(lambda: yf.download([ticker, index], period="2y", interval="1wk", progress=False,
                                     auto_adjust=True, group_by="column", threads=False))
    if df is None or len(df) == 0:
        return None, index
    try:
        kurse = df["Close"] if "Close" in df.columns.get_level_values(0) else df.xs("Close", axis=1, level=1)
        r = kurse[[ticker, index]].pct_change(fill_method=None).dropna()
    except Exception:
        return None, index
    if len(r) < 52 or r[index].var() == 0:
        return None, index
    roh = float(r[ticker].cov(r[index]) / r[index].var())
    # Angepasstes Beta nach Blume (zieht Schätzwerte Richtung 1,0), wie bei Finanzdatendiensten üblich
    return 0.67 * roh + 0.33, index


def _fast_info(tk) -> dict:
    """Ersatz über einen anderen Yahoo-Endpunkt: nur Kurs, Währung, Börsenwert und Aktienanzahl."""
    fi = _sicher(lambda: tk.fast_info)
    if fi is None:
        return {}
    out = {}
    for attr, ziel in (("last_price", "currentPrice"), ("currency", "currency"), ("market_cap", "marketCap"),
                       ("shares", "sharesOutstanding")):
        v = _sicher(lambda: getattr(fi, attr))
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            out[ziel] = v
    return out


# ----------------------------------------------------------------------------
# Laden
# ----------------------------------------------------------------------------
def lade_firma(ticker: str, ltm: bool = True, yf_modul=None) -> Firmendaten:
    """Lädt alle Daten für einen Ticker. Fehlende Werte landen in ``fehlend``."""
    yf = yf_modul or importlib.import_module("yfinance")
    ticker = ticker.strip().upper()
    tk = yf.Ticker(ticker)
    fehler: list = []
    info = _info_laden(tk, fehler)
    f = Firmendaten(ticker=ticker)
    if not info:
        info = ersatz_info(tk, yf, ticker)
        if info:
            f.ersatzdaten = True
            f.yahoo_fehler = fehler[-1] if fehler else ""
            f.unvollstaendig = not info.get("sector")
            if info.get("sector"):
                f.hinweise.append("Yahoo hat die ausführlichen Stammdaten nicht geliefert. Name und Branche stammen "
                                  "aus der Yahoo-Suche, Kurs und Aktienanzahl aus den Kursdaten, das Beta wird aus "
                                  "den Kursen geschätzt. Analystenschätzungen fehlen, das Wachstum kommt deshalb aus "
                                  "der Historie.")
            else:
                f.hinweise.append("Yahoo Finance hat gerade keine Stammdaten geliefert (Name, Branche, Beta, "
                                  "Analystenschätzungen). Kurs und Abschlüsse sind geladen, der Unternehmenstyp ist "
                                  "aber nur geraten.")
            if f.yahoo_fehler:
                f.hinweise.append(f"Fehlermeldung von Yahoo: {f.yahoo_fehler}")
    f.name = info.get("longName") or info.get("shortName") or ticker
    f.sektor = info.get("sector") or ""
    f.branche = info.get("industry") or ""
    f.land = info.get("country") or ""

    # --- Kurs und Währungen ---
    waehrung = info.get("currency") or "USD"
    kurs = info.get("currentPrice") or info.get("regularMarketPrice") or _letzter_kurs(yf, ticker)
    if kurs is None:
        raise ValueError(f"Für „{ticker}“ wurde kein Kurs gefunden. Ist der Ticker korrekt (z. B. SIE.DE für Siemens)?")
    pence = waehrung in ("GBp", "GBX")
    if pence:
        kurs = kurs / 100.0
        waehrung = "GBP"
    f.kurs = float(kurs)
    f.waehrung = waehrung
    f.fin_waehrung = info.get("financialCurrency") or waehrung
    if f.fin_waehrung != f.waehrung:
        fx = _letzter_kurs(yf, f"{f.fin_waehrung}{f.waehrung}=X")
        if fx:
            f.fx = fx
        else:
            f.hinweise.append(f"Wechselkurs {f.fin_waehrung}/{f.waehrung} nicht gefunden – es wird 1:1 gerechnet.")

    # --- Aktienanzahl (Mio.) ---
    mc = info.get("marketCap")
    if mc and info.get("currentPrice") and not pence:
        f.aktien = mc / info["currentPrice"] / MIO
    elif info.get("sharesOutstanding"):
        f.aktien = info["sharesOutstanding"] / MIO

    # --- Abschlüsse ---
    inc_j = _sortiert(_sicher(lambda: tk.income_stmt))
    bil_j = _sortiert(_sicher(lambda: tk.balance_sheet))
    cf_j = _sortiert(_sicher(lambda: tk.cashflow))
    if not _gueltig(inc_j):
        raise ValueError(f"Für „{ticker}“ wurden keine Jahresabschlüsse gefunden.")

    inc, cf, bil = inc_j, cf_j, bil_j
    f.basis = f"GJ {_jahr(inc_j.columns[0])}"
    f.stichtag = str(pd.Timestamp(inc_j.columns[0]).date()) if _sicher(lambda: pd.Timestamp(inc_j.columns[0])) else ""
    if ltm:
        inc_t = _sortiert(_sicher(lambda: tk.get_income_stmt(freq="trailing", pretty=True)))
        cf_fn = getattr(tk, "get_cash_flow", None) or getattr(tk, "get_cashflow", None)
        cf_t = _sortiert(_sicher(lambda: cf_fn(freq="trailing", pretty=True))) if cf_fn else None
        bil_q = _sortiert(_sicher(lambda: tk.quarterly_balance_sheet))
        if _gueltig(inc_t) and _wert(inc_t, "umsatz") and _gueltig(cf_t) and _wert(cf_t, "cfo") is not None:
            inc, cf = inc_t, cf_t
            if _gueltig(bil_q):
                bil = bil_q
            f.basis = "LTM (letzte 12 Monate)"
            f.stichtag = str(pd.Timestamp(bil.columns[0]).date()) if _gueltig(bil) else f.stichtag
        else:
            f.hinweise.append("Keine LTM-Daten verfügbar – Basis ist das letzte Geschäftsjahr.")

    if not f.aktien:
        f.aktien = _wert(inc_j, "aktien_verwaessert") or 0.0

    # GuV
    f.umsatz = _wert(inc, "umsatz")
    f.ebit = _wert(inc, "ebit")
    f.abschreibungen = _wert(cf, "abschreibungen_cf") or _wert(inc, "abschreibungen_guv") or 0.0
    f.ebt = _wert(inc, "ebt")
    f.steuern = _wert(inc, "steuern")
    f.nettoergebnis = _wert(inc, "nettoergebnis")
    if f.ebit is not None and f.ebt is not None:
        f.zins_netto = f.ebit - f.ebt  # alles zwischen EBIT und EBT (Aufwand positiv)
    ni_ges = _wert(inc, "nettoergebnis_inkl_minderheiten")
    if ni_ges and f.nettoergebnis is not None and ni_ges > 0:
        f.minderheiten_quote = _klemmen(1 - f.nettoergebnis / ni_ges, 0.0, 0.5)

    # Bilanz
    f.finanzschulden = _wert(bil, "finanzschulden") or 0.0
    f.pensionen = _wert(bil, "pensionen") or 0.0
    f.cash = _wert(bil, "cash") or 0.0
    f.beteiligungen = _wert(bil, "beteiligungen") or 0.0
    f.minderheiten = _wert(bil, "minderheiten") or 0.0
    f.eigenkapital = _wert(bil, "eigenkapital")
    f.nwc = (_wert(bil, "forderungen") or 0.0) + (_wert(bil, "vorraete") or 0.0) - (_wert(bil, "verbindlichkeiten_lul") or 0.0)

    # Kapitalflussrechnung
    f.cfo = _wert(cf, "cfo")
    f.capex = abs(_wert(cf, "capex") or 0.0)
    f.sbc = _wert(cf, "sbc") or 0.0
    f.nwc_zunahme = -(_wert(cf, "nwc_veraenderung") or 0.0)
    nk = _wert(cf, "nettokredit")
    if nk is None:
        nk = (_wert(cf, "kredit_aufnahme") or 0.0) + (_wert(cf, "kredit_tilgung") or 0.0)
    f.nettokredit = nk
    f.rueckkaeufe = abs(_wert(cf, "rueckkaeufe") or 0.0)
    f.dividenden = abs(_wert(cf, "dividenden") or 0.0)

    # Historie aus Jahresabschlüssen (älteste zuerst)
    n = min(4, inc_j.shape[1])
    for i in reversed(range(n)):
        u = _wert(inc_j, "umsatz", i)
        if not u:
            continue
        e = _wert(inc_j, "ebit", i)
        da = _wert(cf_j, "abschreibungen_cf", i) or _wert(inc_j, "abschreibungen_guv", i) or 0.0
        cx = _wert(cf_j, "capex", i)
        ebt = _wert(inc_j, "ebt", i)
        st = _wert(inc_j, "steuern", i)
        fo = _wert(bil_j, "forderungen", i) or 0.0
        vo = _wert(bil_j, "vorraete", i) or 0.0
        vb = _wert(bil_j, "verbindlichkeiten_lul", i) or 0.0
        f.hist_jahre.append(_jahr(inc_j.columns[i]))
        f.hist_umsatz.append(u)
        f.hist_ebitda_marge.append((e + da) / u if e is not None else None)
        f.hist_abschreibung_quote.append(da / u)
        f.hist_capex_quote.append(abs(cx) / u if cx is not None else None)
        f.hist_steuerquote.append(st / ebt if (ebt and ebt > 0 and st is not None) else None)
        f.hist_nwc_quote.append((fo + vo - vb) / u if _gueltig(bil_j) and i < bil_j.shape[1] else None)

    # Markt und Konsens
    f.beta = info.get("beta")
    f.forward_eps = info.get("forwardEps")
    if f.forward_eps is not None and pence:
        f.forward_eps = f.forward_eps / 100.0
    f.trailing_pe = info.get("trailingPE")
    rev = _sicher(lambda: tk.revenue_estimate)
    if _gueltig(rev):
        f.analyst_wachstum = analysten_wachstum(rev, f.hist_umsatz[-1] if f.hist_umsatz else None)
    ge = _sicher(lambda: tk.growth_estimates)
    if _gueltig(ge) and "+5y" in ge.index:
        for spalte in ("stockTrend", "stock"):
            if spalte in ge.columns:
                g = _sicher(lambda: float(ge.loc["+5y", spalte]))
                if g is not None and not math.isnan(g):
                    f.analyst_wachstum_5j = g
                    break

    # Risikoloser Zins
    if f.fin_waehrung == "USD":
        tnx = _letzter_kurs(yf, "^TNX")
        if tnx:
            f.risikoloser_zins = tnx / 100.0
            f.risikoloser_zins_quelle = "live: 10-jährige US-Staatsanleihe (^TNX)"
    if f.risikoloser_zins is None:
        f.risikoloser_zins = RISIKOLOS_RICHTWERT.get(f.fin_waehrung, 0.04)
        f.risikoloser_zins_quelle = f"Richtwert für {f.fin_waehrung} (bitte prüfen und ggf. anpassen)"

    # Datenqualität
    pflicht = {"Umsatz": f.umsatz, "EBIT": f.ebit, "Nettoergebnis": f.nettoergebnis,
               "Operativer Cashflow": f.cfo, "Eigenkapital": f.eigenkapital, "Aktienanzahl": f.aktien or None}
    f.fehlend = [k for k, v in pflicht.items() if v is None]
    if f.beta is None and getattr(yf, "download", None) is not None:
        beta, index = beta_schaetzen(yf, ticker, f.waehrung)
        if beta is not None:
            f.beta = round(beta, 2)
            beta_text = f"{f.beta:.2f}".replace(".", ",")
            f.hinweise.append(f"Beta geschätzt aus zwei Jahren Wochenrenditen gegen {index} und angepasst "
                              f"(0,67 × Rohwert + 0,33): {beta_text}.")
    if f.beta is None:
        f.hinweise.append("Kein Beta verfügbar – es wird 1,0 angenommen.")
    if f.waehrung != f.fin_waehrung:
        f.hinweise.append(f"Abschlüsse in {f.fin_waehrung}, Kurs in {f.waehrung} – Umrechnung mit {f.fx:.4f}.")
    return f
