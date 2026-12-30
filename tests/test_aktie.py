"""Tests für die Kennzahlen der Aktienanalyse (synthetische Daten, ohne Netzwerk)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from terminal import aktie_kennzahlen as k


def _ab():
    jahre = pd.to_datetime(["2023-12-31", "2024-12-31", "2025-12-31"])
    guv = pd.DataFrame({"Total Revenue": [100.0, 110.0, 121.0], "Gross Profit": [40.0, 45.0, 52.0],
                        "Operating Income": [10.0, 12.0, 15.0], "EBITDA": [15.0, 17.0, 20.0],
                        "Net Income": [7.0, 8.0, 10.0], "Diluted EPS": [0.7, 0.8, 1.0],
                        "Pretax Income": [9.0, 11.0, 13.0], "Tax Provision": [2.0, 3.0, 3.0],
                        "Interest Expense": [1.0, 1.0, 1.0]}, index=jahre)
    bil = pd.DataFrame({"Total Assets": [200.0, 210.0, 220.0], "Stockholders Equity": [80.0, 85.0, 95.0],
                        "Total Liabilities Net Minority Interest": [120.0, 125.0, 125.0],
                        "Total Debt": [50.0, 48.0, 45.0], "Long Term Debt": [40.0, 38.0, 35.0],
                        "Cash And Cash Equivalents": [20.0, 22.0, 30.0], "Current Assets": [60.0, 62.0, 70.0],
                        "Current Liabilities": [40.0, 40.0, 41.0], "Retained Earnings": [30.0, 35.0, 42.0],
                        "Ordinary Shares Number": [10.0, 10.0, 9.9]}, index=jahre)
    cf = pd.DataFrame({"Operating Cash Flow": [9.0, 11.0, 14.0], "Capital Expenditure": [-3.0, -3.0, -4.0],
                       "Cash Dividends Paid": [-2.0, -2.5, -3.0]}, index=jahre)
    return {"guv_j": guv, "bilanz_j": bil, "cf_j": cf}


def test_tabelle_margen_und_renditen():
    t = k.tabelle(_ab())
    a = t.iloc[-1]
    assert a["ebit_marge"] == pytest.approx(15 / 121)
    assert a["fcf"] == pytest.approx(10.0)  # aus CFO + Capex, weil Yahoo keinen FCF lieferte
    assert a["roe"] == pytest.approx(10 / 95)
    assert a["nettoschulden"] == pytest.approx(15.0)
    assert a["zinsdeckung"] == pytest.approx(15.0)
    assert a["ausschuettung"] == pytest.approx(3.0)
    steuer = 3 / 13
    assert a["roic"] == pytest.approx(15 * (1 - steuer) / (95 + 45 - 30))
    assert k.veraenderung(t, "umsatz") == pytest.approx(0.10)
    assert k.reihe_cagr(t["umsatz"]) == pytest.approx(0.10, abs=0.002)


def test_piotroski_und_altman():
    punkte, kriterien = k.piotroski(_ab())
    assert len(kriterien) == 9 and punkte == 9  # alle Kriterien im Beispiel erfüllt
    z, zone = k.altman_z(_ab(), boersenwert=300.0)
    erwartet = 1.2 * 29 / 220 + 1.4 * 42 / 220 + 3.3 * 15 / 220 + 0.6 * 300 / 125 + 121 / 220
    assert z == pytest.approx(erwartet) and zone == "Graubereich"
    assert k.piotroski({"guv_j": _ab()["guv_j"].iloc[-1:]})[0] is None


def test_kurs_kennzahlen():
    idx = pd.bdate_range("2020-01-01", "2026-12-29")
    kurs = pd.Series(np.linspace(100, 200, len(idx)), index=idx)
    kurs.iloc[500:520] = 80.0  # Einbruch
    assert k.wertentwicklung(kurs, "Max") == pytest.approx(1.0)
    assert k.wertentwicklung(kurs, "10J") is None  # zu wenig Historie
    assert k.max_drawdown(kurs) < -0.35
    assert k.ausschnitt(kurs, "YTD").index[0].year == 2025  # Bezug: letzter Kurs des Vorjahres
    rng = np.random.default_rng(3)
    zufall = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.02, len(idx))), index=idx)
    assert k.volatilitaet(zufall) == pytest.approx(0.02 * 252 ** 0.5, rel=0.15)
    assert -0.045 < k.value_at_risk(zufall) < -0.025
    w = k.verdichten(pd.DataFrame({"Close": kurs, "Volume": 1.0}), 1000)
    assert len(w) < 1000 and w["Volume"].iloc[1] == 5.0


def test_beta():
    idx = pd.bdate_range("2023-01-01", "2026-12-29")
    rng = np.random.default_rng(1)
    markt = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, len(idx))), index=idx)
    aktie = markt ** 1.5
    assert k.beta(aktie, markt) == pytest.approx(1.5, abs=0.15)


def test_dividenden():
    termine = pd.to_datetime(["2019-06-01", "2019-12-01", "2020-06-01", "2020-12-01", "2021-06-01", "2021-12-01",
                              "2022-06-01", "2022-12-01", "2023-06-01", "2023-12-01", "2024-06-01", "2024-12-01",
                              "2025-06-01", "2025-12-01", "2026-06-01", "2026-12-01"])
    betraege = [1, 1, 1.1, 1.1, 1.2, 1.2, 1.2, 1.2, 1.3, 1.3, 1.4, 1.4, 1.5, 1.5, 1.6, 1.6]
    div = pd.Series(betraege, index=termine, dtype=float)
    d = k.dividenden_kennzahlen(div, kurs=100.0, heute=date(2026, 12, 29))
    assert d["ttm"] == pytest.approx(3.2) and d["rendite"] == pytest.approx(0.032)
    assert d["jahre_gezahlt"] == 8 and d["zahlungen_pro_jahr"] == 2
    assert d["erhoeht_in_folge"] == 4  # 2023 bis 2026, 2022 war gleich
    assert d["ohne_kuerzung"] == 7
    assert d["wachstum_5j"] == pytest.approx((3.2 / 2.4) ** 0.2 - 1)  # 2021 → 2026
    assert d["monate"] == [6, 12]
    # Laufendes Jahr erst mit einer von zwei Zahlungen: zählt noch nicht
    d2 = k.dividenden_kennzahlen(div.iloc[:-1], kurs=100.0, heute=date(2026, 9, 1))
    assert d2["erhoeht_in_folge"] == 3


def test_bewertung_hilfen():
    med, perz = k.median_perzentil(pd.Series([10.0, 12.0, 14.0, 16.0, -5.0]), 15.0)
    assert med == 13.0 and perz == 75.0
    assert k.groessenklasse(3e11) == "Mega Cap" and k.groessenklasse(5e9) == "Mid Cap"
    assert k.gross(14.82e12, "JPY") == "14,82 Bio. JPY" and k.gross(-900.3e9) == "-900,30 Mrd."
    assert k.gross(None) == "–"


def test_oberflaeche_bausteine():
    from terminal import aktie_ui as u
    assert u.z(-3.5, 1) == "−3,5" and u.p(-0.123) == "−12,3 %" and u.vz(0.05) == "+5,0 %"
    assert u.betrag(14.82e12) == "14,82 Bio." and u.betrag(-2.5e6, 1) == "−2,5 Mio." and u.mult(-3) == "–"
    assert u.skala([13e12, 2e12, 4e10, 6e11, 9e11], median=True) == (1e9, "Mrd.")
    assert u.skala([13e12, 2e12]) == (1e12, "Bio.")
    df = pd.DataFrame({"2025": ["1", "−2"]}, index=pd.Index(["<b>Umsatz</b>", "EBIT"], name="Posten"))
    t = u.tabelle_html(df, fett=("EBIT",), links={"EBIT": "javascript:alert(1)"})
    assert "&lt;b&gt;Umsatz" in t and "<th>Posten</th>" in t and "javascript" not in t and 'class="fett"' in t
    assert u.ziel_html(None, 10, 12, 11, "USD") == "" and "Kurs 11,00" in u.ziel_html(9, 10, 12, 11, "USD")
    kopf = u.kopf_html("A & B", "AB", [("Börse", "NYSE"), ("Land", "")], "10,00", "USD", -0.01, "−0,10", "")
    assert "A &amp; B" in kopf and "Land" not in kopf and "minus" in kopf
    assert u.monate_html([3, 9]).count('class="ja"') == 2


def test_split_bereinigung_und_eigene_multiples():
    t = k.tabelle(_ab())
    splits = pd.Series([5.0], index=pd.to_datetime(["2025-06-30"]))
    b = k.split_bereinigen(t, splits, aktien_jetzt=49.5)  # 9,9 Mio. Aktien × 5
    assert b.loc[pd.Timestamp("2025-12-31"), "aktien"] == pytest.approx(9.9)  # nach dem Split: kein Faktor mehr
    assert b.loc[pd.Timestamp("2024-12-31"), "aktien"] == pytest.approx(50.0) and b.loc[pd.Timestamp("2024-12-31"), "eps"] == pytest.approx(0.16)
    # Yahoo hat schon angepasst: Anzahl passt ohne Faktor zur heutigen
    assert k.split_bereinigen(t, splits, aktien_jetzt=10.0).loc[pd.Timestamp("2024-12-31"), "eps"] == pytest.approx(0.8)
    idx = pd.bdate_range("2023-01-01", "2026-12-29")
    close = pd.Series(30.0, index=idx)
    m = k.multiples_eigen(close, t, fx=1.0)
    assert m.index[0] >= pd.Timestamp("2023-12-31")
    juni = m.loc[pd.Timestamp("2026-06-30")]
    assert juni["KGV"] == pytest.approx(30 * 9.9 / 10) and juni["EV/EBIT"] == pytest.approx((297 + 15) / 15)
    leer = k.tabelle({"guv_j": pd.DataFrame({"Total Revenue": [None, 5.0]}, index=pd.to_datetime(["2021-12-31", "2022-12-31"]))})
    assert leer.empty  # Zeilen mit fast nichts darin fallen weg


def test_eigene_multiples_mit_anderer_aktiengattung():
    t = k.tabelle(_ab())  # 9,9 Mio. Aktien im Abschluss
    close = pd.Series(30.0, index=pd.bdate_range("2024-01-01", "2026-12-29"))
    m = k.multiples_eigen(close, t, aktien_jetzt=9.9 * 1500)  # Kurs gilt für eine Gattung mit 1.500-facher Anzahl
    assert m.loc[pd.Timestamp("2026-06-30"), "KGV"] == pytest.approx(30 * 9.9 * 1500 / 10)
    assert k.multiples_eigen(close, t, aktien_jetzt=11.0).loc[pd.Timestamp("2026-06-30"), "KGV"] == \
        pytest.approx(30 * 9.9 / 10)  # kleine Abweichung: Abschluss bleibt maßgeblich
