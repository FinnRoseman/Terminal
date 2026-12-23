"""Hinterlegte Zusammensetzung gängiger Aktienindizes für den Klumpenrisiko-Check.

Yahoo liefert für ETFs keine Länderaufteilung und die Branchen nur über eine Schnittstelle, die zeitweise gesperrt
ist. Deshalb stehen hier Länder, Branchen und die zehn größten Werte der Indizes, die die meisten ETFs abbilden.

Quelle: MSCI-Index-Factsheets, Stand 30.11.2026 (MSCI World, ACWI, Emerging Markets, USA, Europe, EMU).
Die Factsheets nennen nur die fünf größten Länder. Weitere Länder sind aus den Teilindizes abgeleitet:
- Eurozone im MSCI World = Frankreich-Anteil am MSCI World ex USA (8,42 % von 27,15 %) / Frankreich-Anteil am
  MSCI EMU (28,4 %) = 8,05 %; darin die Länder laut MSCI EMU. Gegenprobe: Niederlande und Deutschland im MSCI
  Europe stimmen auf 0,01 Prozentpunkte.
- MSCI ACWI = 88,76 % MSCI World + 11,24 % MSCI Emerging Markets (aus dem USA-Anteil); Gegenprobe Taiwan 3,06 %.
FTSE All-World und STOXX Europe 600 sind sehr ähnlich zusammengesetzt und werden mit ACWI bzw. MSCI Europe genähert.

Asien-Pazifik, ebenfalls Stand 30.11.2026:
- MSCI Japan und MSCI Pacific ex Japan laut MSCI-Factsheet.
- FTSE Developed Asia Pacific ex Japan (z. B. Vanguard-ETF): Länder und größte Positionen laut Vanguard. Anders als bei
  MSCI zählt Südkorea hier zu den Industrieländern. Die Branchen sind aus MSCI Korea (46,34 %) und MSCI Pacific ex
  Japan (53,66 %, gleiche Länder wie der Rest des Index) gemischt.
"""
from __future__ import annotations

STAND = "30.11.2026"
QUELLE = "Factsheets von MSCI und Vanguard"

BRANCHEN = ["IT/Technologie", "Finanzen", "Industrie", "Gesundheit", "Zyklischer Konsum", "Kommunikation",
            "Basiskonsum", "Energie", "Grundstoffe", "Versorger", "Immobilien"]


def _b(it, fin, ind, ges, zyk, kom, bas, ene, gru, ver, imm) -> dict:
    return dict(zip(BRANCHEN, (it, fin, ind, ges, zyk, kom, bas, ene, gru, ver, imm)))


INDIZES = {
    "MSCI World": {
        "laender": {"USA": 72.85, "Japan": 5.67, "Vereinigtes Königreich": 3.52, "Kanada": 3.42, "Schweiz": 2.37,
                    "Frankreich": 2.29, "Deutschland": 2.07, "Niederlande": 1.22, "Spanien": 0.94, "Italien": 0.74,
                    "Übrige Eurozone": 0.79, "Übrige Länder": 4.12},
        "branchen": _b(27.78, 16.48, 10.92, 10.43, 9.35, 7.75, 5.61, 4.19, 3.2, 2.61, 1.66),
        "top": [("Apple", 5.99), ("NVIDIA", 4.04), ("Microsoft", 3.96), ("Amazon", 2.89), ("Alphabet", 3.57),
                ("Broadcom", 1.69), ("Meta Platforms", 1.60), ("Tesla", 1.36), ("Eli Lilly", 1.29)],
    },
    "MSCI ACWI (Welt inkl. Schwellenländer)": {
        "laender": {"USA": 64.66, "Japan": 5.03, "Vereinigtes Königreich": 3.12, "Taiwan": 3.06, "Kanada": 3.04,
                    "Schweiz": 2.10, "Frankreich": 2.03, "Deutschland": 1.84, "Niederlande": 1.08, "Spanien": 0.84,
                    "Italien": 0.66, "Übrige Eurozone": 0.70, "China": 2.28, "Südkorea": 2.04, "Indien": 1.56,
                    "Brasilien": 0.46, "Übrige Länder": 5.50},
        "branchen": _b(29.06, 17.07, 10.4, 9.61, 9.2, 7.57, 5.32, 4.14, 3.48, 2.55, 1.6),
        "top": [("Apple", 5.32), ("NVIDIA", 3.59), ("Microsoft", 3.52), ("Amazon", 2.56), ("Alphabet", 3.17),
                ("Taiwan Semiconductor", 1.74), ("Broadcom", 1.50), ("Meta Platforms", 1.42), ("Tesla", 1.21)],
    },
    "MSCI Emerging Markets": {
        "laender": {"Taiwan": 27.2, "China": 20.28, "Südkorea": 18.14, "Indien": 13.87, "Brasilien": 4.09,
                    "Übrige Länder": 16.42},
        "branchen": _b(39.14, 21.7, 6.26, 3.09, 8.05, 6.09, 3.06, 3.68, 5.72, 2.05, 1.15),
        "top": [("Taiwan Semiconductor", 15.52), ("Samsung Electronics", 7.02), ("SK Hynix", 4.70),
                ("Tencent", 2.56), ("Alibaba", 1.74), ("MediaTek", 1.59), ("China Construction Bank", 1.00),
                ("HDFC Bank", 0.98), ("ICICI Bank", 0.88)],
    },
    "USA (MSCI USA / S&P 500)": {
        "laender": {"USA": 100.0},
        "branchen": _b(34.74, 12.4, 8.57, 10.54, 9.89, 9.36, 5.16, 3.65, 1.82, 2.11, 1.77),
        "top": [("Apple", 8.23), ("NVIDIA", 5.55), ("Microsoft", 5.44), ("Amazon", 3.96), ("Alphabet", 4.90),
                ("Broadcom", 2.32), ("Meta Platforms", 2.20), ("Tesla", 1.87), ("Eli Lilly", 1.77)],
    },
    "Europa (MSCI Europe / STOXX Europe 600)": {
        "laender": {"Vereinigtes Königreich": 22.94, "Schweiz": 15.42, "Frankreich": 14.89, "Deutschland": 13.51,
                    "Niederlande": 7.93, "Spanien": 6.14, "Italien": 4.83, "Übrige Eurozone": 5.13,
                    "Übrige Länder": 9.21},
        "branchen": _b(7.97, 24.5, 17.75, 14.51, 6.14, 3.24, 9.38, 5.45, 5.34, 5.15, 0.56),
        "top": [("ASML", 3.88), ("Roche", 2.53), ("HSBC", 2.12), ("Shell", 2.09), ("Novartis", 2.05),
                ("AstraZeneca", 2.05), ("Nestlé", 1.99), ("SAP", 1.59), ("Siemens", 1.50), ("Allianz", 1.45)],
    },
    "Eurozone (MSCI EMU / EURO STOXX)": {
        "laender": {"Frankreich": 28.4, "Deutschland": 25.76, "Niederlande": 15.12, "Spanien": 11.71,
                    "Italien": 9.21, "Übrige Eurozone": 9.79},
        "branchen": _b(13.84, 26.6, 18.93, 6.97, 7.76, 3.24, 6.18, 4.14, 4.39, 7.38, 0.57),
        "top": [("ASML", 7.39), ("SAP", 3.04), ("Siemens", 2.85), ("Allianz", 2.77), ("Banco Santander", 2.41),
                ("TotalEnergies", 2.39), ("Iberdrola", 2.27), ("Schneider Electric", 1.93), ("BBVA", 1.93),
                ("Air Liquide", 1.86)],
    },
    "MSCI Japan": {
        "laender": {"Japan": 100.0},
        "branchen": _b(15.87, 19.3, 24.17, 6.34, 16.69, 6.18, 3.84, 0.9, 3.71, 1.03, 1.98),
        "top": [("Mitsubishi UFJ Financial", 4.41), ("Toyota Motor", 4.11), ("Sony", 3.30), ("Hitachi", 3.10),
                ("Recruit", 2.90), ("Sumitomo Mitsui Financial", 2.86), ("Advantest", 2.62), ("Tokyo Electron", 2.47),
                ("Mizuho Financial", 2.34), ("Mitsubishi Shoji", 2.06)],
    },
    "Pazifik ohne Japan (MSCI Pacific ex Japan)": {
        "laender": {"Australien": 63.81, "Hongkong": 18.45, "Singapur": 15.91, "Neuseeland": 1.83},
        "branchen": _b(0.73, 45.8, 9.69, 4.66, 6.05, 2.26, 2.98, 2.74, 14.71, 3.56, 6.84),
        "top": [("Commonwealth Bank of Australia", 8.85), ("BHP", 8.79), ("DBS", 4.97), ("AIA", 4.62),
                ("Westpac Banking", 3.84), ("ANZ", 3.69), ("National Australia Bank", 3.58), ("OCBC", 3.20),
                ("CSL", 3.09), ("Wesfarmers", 2.77)],
    },
    "Asien-Pazifik entwickelt ohne Japan (FTSE Developed Asia Pacific ex Japan)": {
        "laender": {"Südkorea": 46.34, "Australien": 34.71, "Hongkong": 10.35, "Singapur": 7.50, "Neuseeland": 1.10},
        "branchen": _b(32.07, 28.31, 10.7, 3.62, 5.19, 2.12, 2.17, 1.74, 8.4, 2.03, 3.67),
        "top": [("Samsung Electronics", 16.39), ("SK Hynix", 11.51), ("Commonwealth Bank of Australia", 4.04),
                ("BHP", 4.03), ("DBS", 2.23), ("AIA", 2.11), ("Westpac Banking", 1.75), ("ANZ", 1.69),
                ("National Australia Bank", 1.63)],
    },
}
# Alphabet A und C sind zusammengefasst, Samsung Stamm- und Vorzugsaktien ebenso.

# Bekannte Ticker -> Index (Yahoo-Schreibweise)
TICKER = {
    # MSCI World
    "EUNL.DE": "MSCI World", "IWDA.AS": "MSCI World", "IWDA.L": "MSCI World", "SWDA.L": "MSCI World",
    "SWDA.MI": "MSCI World", "XDWD.DE": "MSCI World", "XDWD.L": "MSCI World", "URTH": "MSCI World",
    "SPPW.DE": "MSCI World", "IWRD.L": "MSCI World",
    # Welt inkl. Schwellenländer
    "VWCE.DE": "MSCI ACWI (Welt inkl. Schwellenländer)", "VWCE.MI": "MSCI ACWI (Welt inkl. Schwellenländer)",
    "VWRL.AS": "MSCI ACWI (Welt inkl. Schwellenländer)", "VWRL.L": "MSCI ACWI (Welt inkl. Schwellenländer)",
    "VWRA.L": "MSCI ACWI (Welt inkl. Schwellenländer)", "IUSQ.DE": "MSCI ACWI (Welt inkl. Schwellenländer)",
    "SSAC.L": "MSCI ACWI (Welt inkl. Schwellenländer)", "ISAC.L": "MSCI ACWI (Welt inkl. Schwellenländer)",
    "ACWI": "MSCI ACWI (Welt inkl. Schwellenländer)", "VT": "MSCI ACWI (Welt inkl. Schwellenländer)",
    "SPYI.DE": "MSCI ACWI (Welt inkl. Schwellenländer)", "VGWL.DE": "MSCI ACWI (Welt inkl. Schwellenländer)",
    # Schwellenländer
    "IS3N.DE": "MSCI Emerging Markets", "EIMI.L": "MSCI Emerging Markets", "EIMI.AS": "MSCI Emerging Markets",
    "XMME.DE": "MSCI Emerging Markets", "VFEM.AS": "MSCI Emerging Markets", "VFEM.L": "MSCI Emerging Markets",
    "EEM": "MSCI Emerging Markets", "IEMG": "MSCI Emerging Markets", "VWO": "MSCI Emerging Markets",
    "EUNM.DE": "MSCI Emerging Markets", "AEEM.PA": "MSCI Emerging Markets",
    # USA
    "SXR8.DE": "USA (MSCI USA / S&P 500)", "CSPX.L": "USA (MSCI USA / S&P 500)", "CSPX.AS": "USA (MSCI USA / S&P 500)",
    "VUSA.L": "USA (MSCI USA / S&P 500)", "VUSA.AS": "USA (MSCI USA / S&P 500)", "VUAA.DE": "USA (MSCI USA / S&P 500)",
    "VUAA.L": "USA (MSCI USA / S&P 500)", "SPY": "USA (MSCI USA / S&P 500)", "VOO": "USA (MSCI USA / S&P 500)",
    "IVV": "USA (MSCI USA / S&P 500)", "SPXS.L": "USA (MSCI USA / S&P 500)", "XD9U.DE": "USA (MSCI USA / S&P 500)",
    "SPY5.DE": "USA (MSCI USA / S&P 500)", "VTI": "USA (MSCI USA / S&P 500)", "^GSPC": "USA (MSCI USA / S&P 500)",
    # Europa
    "EXSA.DE": "Europa (MSCI Europe / STOXX Europe 600)", "MEUD.PA": "Europa (MSCI Europe / STOXX Europe 600)",
    "IMEU.AS": "Europa (MSCI Europe / STOXX Europe 600)", "VEUR.AS": "Europa (MSCI Europe / STOXX Europe 600)",
    "VEUR.L": "Europa (MSCI Europe / STOXX Europe 600)", "SMEA.L": "Europa (MSCI Europe / STOXX Europe 600)",
    "IQQY.DE": "Europa (MSCI Europe / STOXX Europe 600)", "^STOXX": "Europa (MSCI Europe / STOXX Europe 600)",
    "EUNK.DE": "Europa (MSCI Europe / STOXX Europe 600)", "LYP6.DE": "Europa (MSCI Europe / STOXX Europe 600)",
    # Eurozone
    "EXW1.DE": "Eurozone (MSCI EMU / EURO STOXX)", "SXRT.DE": "Eurozone (MSCI EMU / EURO STOXX)",
    "CSEMU.L": "Eurozone (MSCI EMU / EURO STOXX)", "^STOXX50E": "Eurozone (MSCI EMU / EURO STOXX)",
    "XESC.DE": "Eurozone (MSCI EMU / EURO STOXX)", "EUN2.DE": "Eurozone (MSCI EMU / EURO STOXX)",
}

# Namensbestandteile -> Index, in dieser Reihenfolge geprüft (spezifisch vor allgemein)
NAMEN = [
    (("developed asia", "dev asia", "developed apac", "asia pacific ex japan", "asia pacific ex-japan"),
     "Asien-Pazifik entwickelt ohne Japan (FTSE Developed Asia Pacific ex Japan)"),
    (("pacific ex japan", "pacific ex-japan", "pacific ex jp"), "Pazifik ohne Japan (MSCI Pacific ex Japan)"),
    (("all-world", "all world", "acwi", "all country", "ftse global all cap"), "MSCI ACWI (Welt inkl. Schwellenländer)"),
    (("emerging", " em ", "em imi", "schwellenl"), "MSCI Emerging Markets"),
    (("msci world", "ftse developed world", "developed world"), "MSCI World"),
    (("s&p 500", "s&p500", "msci usa", "total stock market"), "USA (MSCI USA / S&P 500)"),
    (("euro stoxx", "eurostoxx", "msci emu", "eurozone", "euro area"), "Eurozone (MSCI EMU / EURO STOXX)"),
    (("stoxx europe 600", "stoxx 600", "msci europe", "ftse developed europe", "europe"), "Europa (MSCI Europe / STOXX Europe 600)"),
]
# Fonds mit diesen Wörtern im Namen folgen nicht dem breiten Index (Branchen-, Stil- und Anleihefonds)
AUSNAHMEN = ("small cap", "smallcap", "momentum", "value", "quality", "min vol", "minimum vol", "dividend",
             "information tech", "health", "energy", "financials", "consumer", "industrials", "materials",
             "utilities", "real estate", "communication", "bond", "govt", "treasury", "corporate", "aggregate",
             "anleihe", "ex usa", "ex-usa", "equal weight", "leveraged", "2x", "3x", "short", "inverse")


def erkennen(ticker: str, name: str = "") -> str | None:
    """Welchem hinterlegten Index ein ETF folgt – oder None, wenn unklar."""
    t = (ticker or "").strip().upper()
    if t in TICKER:
        return TICKER[t]
    n = f" {(name or '').lower()} "
    if not n.strip() or any(a in n for a in AUSNAHMEN):
        return None
    for woerter, index in NAMEN:
        if any(w in n for w in woerter):
            return index
    # Japan zuletzt, damit „ex Japan“ (z. B. MSCI World ex Japan) nicht als Japan-ETF gilt
    if any(w in n for w in (" japan", "nikkei", "topix")) and not any(w in n for w in ("ex japan", "ex-japan")):
        return "MSCI Japan"
    return None
