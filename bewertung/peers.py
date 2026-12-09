"""Peer-Vorschläge nach Branche und Abruf der Peer-Multiples."""
from __future__ import annotations

import importlib
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .daten import Firmendaten, ersatz_info

# Branchenbezeichnungen wie bei Yahoo Finance -> Vergleichsunternehmen (USA + Europa + Asien)
BRANCHEN_PEERS = {
    "Consumer Electronics": ["AAPL", "MSFT", "GOOGL", "META", "AMZN", "005930.KS", "1810.HK", "SONY"],
    "Software - Infrastructure": ["MSFT", "ORCL", "ADBE", "CRM", "NOW", "SAP.DE", "PANW", "SNPS"],
    "Software - Application": ["SAP.DE", "CRM", "ADBE", "INTU", "NOW", "WDAY", "DSY.PA", "ADSK"],
    "Semiconductors": ["NVDA", "AMD", "AVGO", "QCOM", "INTC", "TSM", "IFX.DE", "MU"],
    "Semiconductor Equipment & Materials": ["ASML", "AMAT", "LRCX", "KLAC", "TEL", "ASM.AS"],
    "Internet Content & Information": ["GOOGL", "META", "RDDT", "PINS", "SNAP", "BIDU", "TCEHY"],
    "Internet Retail": ["AMZN", "BABA", "JD", "MELI", "PDD", "ZAL.DE", "EBAY"],
    "Entertainment": ["NFLX", "DIS", "WBD", "SPOT", "ROKU", "PARA", "UMG.AS"],
    "Drug Manufacturers - General": ["NOVO-B.CO", "LLY", "AZN", "JNJ", "MRK", "PFE", "ABBV", "NOVN.SW", "ROG.SW", "SAN.PA", "GSK", "BAYN.DE"],
    "Drug Manufacturers - Specialty & Generic": ["TEVA", "VTRS", "ZTS", "MRK.DE", "UCB.BR", "HIK.L"],
    "Biotechnology": ["AMGN", "GILD", "VRTX", "REGN", "BIIB", "ARGX", "GMAB.CO"],
    "Medical Devices": ["MDT", "SYK", "BSX", "ABT", "SHL.DE", "PHG", "EW", "ISRG"],
    "Beverages - Non-Alcoholic": ["KO", "PEP", "KDP", "MNST", "CCEP", "CCH.L"],
    "Beverages - Brewers": ["BUD", "HEIA.AS", "CARL-B.CO", "TAP", "STZ"],
    "Household & Personal Products": ["PG", "UL", "CL", "BEI.DE", "HEN3.DE", "OR.PA", "KMB"],
    "Packaged Foods": ["NESN.SW", "MDLZ", "GIS", "KHC", "DANO.PA", "HSY"],
    "Telecom Services": ["DTE.DE", "TMUS", "VZ", "T", "ORA.PA", "TEF", "VOD", "KPN.AS"],
    "Specialty Industrial Machinery": ["SIE.DE", "ABBN.SW", "SU.PA", "HON", "GE", "EMR", "ROK", "ETN"],
    "Conglomerates": ["SIE.DE", "HON", "MMM", "8001.T", "8058.T", "8031.T", "BRK-B"],
    "Auto Manufacturers": ["P911.DE", "MBG.DE", "BMW.DE", "VOW3.DE", "RACE", "STLA", "TSLA", "TM", "GM"],
    "Banks - Diversified": ["JPM", "BAC", "C", "WFC", "DBK.DE", "BNP.PA", "SAN.MC", "HSBA.L", "UBSG.SW"],
    "Banks - Regional": ["CBK.DE", "USB", "PNC", "TFC", "KBC.BR", "ISP.MI", "BBVA.MC"],
    "Insurance - Diversified": ["ALV.DE", "CS.PA", "ZURN.SW", "G.MI", "AIG", "MUV2.DE"],
    "Insurance - Reinsurance": ["MUV2.DE", "HNR1.DE", "SREN.SW", "RNR", "EG"],
    "Insurance - Property & Casualty": ["ALL", "TRV", "CB", "PGR", "ALV.DE", "ZURN.SW"],
    "Insurance - Life": ["MET", "PRU", "AFL", "AV.L", "LGEN.L"],
    "Credit Services": ["V", "MA", "AXP", "PYPL", "COF", "ADYEN.AS"],
    "Utilities - Regulated Electric": ["NEE", "DUK", "SO", "EOAN.DE", "IBE.MC", "ENEL.MI"],
    "Utilities - Diversified": ["RWE.DE", "EOAN.DE", "ENGI.PA", "IBE.MC", "ENEL.MI", "SRE"],
    "Aerospace & Defense": ["RHM.DE", "AIR.PA", "SAF.PA", "LMT", "RTX", "GD", "NOC", "BA.L"],
    "Chemicals": ["BAS.DE", "DOW", "LYB", "AKZA.AS", "COV.DE"],
    "Specialty Chemicals": ["LIN", "AI.PA", "SY1.DE", "EVK.DE", "APD", "ECL"],
    "Oil & Gas Integrated": ["XOM", "CVX", "SHEL", "TTE.PA", "BP.L", "ENI.MI"],
    "Luxury Goods": ["MC.PA", "RMS.PA", "KER.PA", "CFR.SW", "PRX.AS"],
    "Footwear & Accessories": ["NKE", "ADS.DE", "PUM.DE", "DECK", "ONON"],
    "Restaurants": ["MCD", "SBUX", "CMG", "YUM", "QSR"],
    "Discount Stores": ["WMT", "COST", "TGT", "DG", "DLTR"],
    "Information Technology Services": ["ACN", "IBM", "CAP.PA", "INFY", "CTSH"],
    "Electronic Gaming & Multimedia": ["NTES", "EA", "TTWO", "UBI.PA", "7974.T"],
    "Trading": ["8001.T", "8058.T", "8031.T", "8002.T", "8053.T"],
    "REIT - Residential": ["VNA.DE", "LEG.DE", "EQR", "AVB", "MAA"],
    "Real Estate Services": ["CBRE", "JLL", "VNA.DE", "LEG.DE"],
}

SEKTOR_PEERS = {
    "Technology": ["MSFT", "AAPL", "NVDA", "SAP.DE", "ORCL", "AVGO"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DTE.DE", "TMUS", "DIS"],
    "Healthcare": ["LLY", "NOVO-B.CO", "JNJ", "AZN", "ROG.SW", "MRK"],
    "Consumer Defensive": ["PG", "KO", "PEP", "NESN.SW", "UL", "WMT"],
    "Consumer Cyclical": ["AMZN", "TSLA", "MC.PA", "NKE", "MCD", "BMW.DE"],
    "Industrials": ["SIE.DE", "GE", "HON", "SU.PA", "AIR.PA", "CAT"],
    "Financial Services": ["JPM", "ALV.DE", "BAC", "MUV2.DE", "HSBA.L", "BNP.PA"],
    "Utilities": ["NEE", "RWE.DE", "EOAN.DE", "IBE.MC", "ENEL.MI", "DUK"],
    "Energy": ["XOM", "CVX", "SHEL", "TTE.PA", "BP.L"],
    "Basic Materials": ["LIN", "BAS.DE", "AI.PA", "DOW", "RIO"],
    "Real Estate": ["PLD", "AMT", "VNA.DE", "EQIX", "SPG"],
}


def peer_vorschlag(f: Firmendaten, anzahl: int = 6) -> list:
    liste = BRANCHEN_PEERS.get(f.branche) or SEKTOR_PEERS.get(f.sektor) or []
    eigene = {f.ticker.upper(), f.ticker.split(".")[0].upper()}
    return [t for t in liste if t.upper() not in eigene and t.split(".")[0].upper() not in eigene][:anzahl]


def _eine_peer(yf, ticker: str) -> dict:
    zeile = {"Ticker": ticker, "Name": ticker, "Börsenwert (Mrd.)": None, "Währung": "",
             "EV/Umsatz": None, "EV/EBITDA": None, "KGV": None, "KGV erw.": None, "KBV": None, "Status": "ok"}
    tk = yf.Ticker(ticker)
    # Zuerst Quellen ohne Yahoo-Anmeldung (Kursdaten, Suche, Bewertungskennzahlen). Die Stammdaten-Abfrage
    # braucht eine Anmeldung, die Yahoo Cloud-Servern bei vielen Abfragen sperrt – sie dient nur als Rückfall.
    info = ersatz_info(tk, yf, ticker)
    if not (info.get("marketCap") and (info.get("trailingPE") or info.get("enterpriseToEbitda"))):
        try:
            voll = tk.info or {}
        except Exception:  # Netzwerk- oder Tickerfehler
            voll = {}
        if voll.get("marketCap") or voll.get("regularMarketPrice") or voll.get("currentPrice"):
            info = voll
    if not info or not (info.get("marketCap") or info.get("regularMarketPrice") or info.get("currentPrice")):
        zeile["Status"] = "keine Daten"
        return zeile
    zeile["Name"] = info.get("shortName") or info.get("longName") or ticker
    zeile["Währung"] = info.get("currency") or ""
    if info.get("marketCap"):
        zeile["Börsenwert (Mrd.)"] = info["marketCap"] / 1e9
    for spalte, schluessel in (("EV/Umsatz", "enterpriseToRevenue"), ("EV/EBITDA", "enterpriseToEbitda"),
                               ("KGV", "trailingPE"), ("KGV erw.", "forwardPE"), ("KBV", "priceToBook")):
        v = info.get(schluessel)
        try:
            zeile[spalte] = float(v) if v is not None else None
        except (TypeError, ValueError):
            zeile[spalte] = None
    return zeile


def lade_peer_multiples(tickers: list, yf_modul=None) -> pd.DataFrame:
    yf = yf_modul or importlib.import_module("yfinance")
    tickers = [t.strip().upper() for t in tickers if t and t.strip()]
    if not tickers:
        return pd.DataFrame(columns=["Ticker", "Name", "Börsenwert (Mrd.)", "Währung", "EV/Umsatz",
                                     "EV/EBITDA", "KGV", "KGV erw.", "KBV", "Status"])
    # Wenige parallele Abfragen: Yahoo sperrt sonst schneller.
    with ThreadPoolExecutor(max_workers=min(3, len(tickers))) as ex:
        zeilen = list(ex.map(lambda t: _eine_peer(yf, t), tickers))
    return pd.DataFrame(zeilen)
