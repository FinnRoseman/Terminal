"""Wertentwicklung in Mein Depot: Startpunkt der heutigen Zusammensetzung und Wert der heutigen Stückzahlen."""
from datetime import date

import pandas as pd
import pytest

from terminal import depot


def kauf(t, d, n=10, k=100.0):
    return {"Ticker": t, "Kaufdatum": d, "Stück": n, "Kaufkurs": k, "Kaufkosten": 0}


def test_startpunkt_ist_spaetester_erster_kauf():
    zeilen = [kauf("EUNL.DE", "2021-03-01"), kauf("EUNL.DE", "2026-11-01"),  # Sparplan zählt nicht als neu
              kauf("SAP.DE", "2024-05-10"), kauf("BRYN.DE", "2023-01-02"), kauf("OHNE", None)]
    seit, ticker = depot.seit_zusammensetzung(zeilen)
    assert seit == date(2024, 5, 10) and ticker == "SAP.DE"
    assert depot.seit_zusammensetzung([kauf("X", None)]) == (None, "")


def test_wertverlauf_und_kennzahlen():
    idx = pd.bdate_range("2024-05-01", "2026-12-30")
    preise = pd.DataFrame({"A": 10.0, "B": [20.0 + i * 0.01 for i in range(len(idx))]}, index=idx)
    preise.loc[idx[5], "A"] = float("nan")  # Feiertag nur an einer Börse
    preise["C"] = float("nan")              # Ticker ohne Kurse
    w = depot.wertverlauf(preise, {"A": 2, "B": 1, "C": 5}, date(2024, 5, 10))
    assert w.index[0] == pd.Timestamp("2024-05-10") and w.notna().all()
    assert w.iloc[0] == pytest.approx(2 * 10 + 20 + 7 * 0.01)
    kz = depot.verlauf_kennzahlen(w)
    assert kz["prozent"] > 0 and kz["pro_jahr"] is not None and kz["rueckgang"] == pytest.approx(0)
    assert kz["hoch_am"] == w.index[-1]
    assert depot.verlauf_kennzahlen(w.iloc[:1]) == {}
    assert depot.wertverlauf(pd.DataFrame(), {"A": 1}, date(2024, 1, 1)).empty


def test_zeitraum():
    heute = pd.Timestamp.today().normalize()
    assert depot.zeitraum_fuer(heute - pd.Timedelta(days=100)) == "1y"
    assert depot.zeitraum_fuer(heute - pd.Timedelta(days=900)) == "5y"
    assert depot.zeitraum_fuer(heute - pd.Timedelta(days=5000)) == "max"
