"""Die Methoden müssen dieselben Ergebnisse liefern wie das Excel-Modell (Beispiel „Muster AG“)."""
import pytest

from bewertung.modelle import (Prognose, dcf_fcfe, dcf_fcff, ddm, residual_income, reverse_dcf,
                               projektion, sensitivitaet, spanne)

KE = 0.027 + 1.0 * 0.055                       # 8,20 %
WD = 4200 / (4200 + 25000)
WACC = (1 - WD) * KE + WD * 0.04 * (1 - 0.25)  # ≈ 7,45 %
MUSTER = Prognose(
    wachstum=[0.06, 0.055, 0.05, 0.045, 0.04], ebitda_marge=[0.205, 0.21, 0.21, 0.215, 0.215],
    abschreibung_quote=[0.05] * 5, capex_quote=[0.058, 0.056, 0.055, 0.054, 0.052], nwc_quote=[0.125] * 5,
    steuersatz=[0.25] * 5, zins=[150, 150, 145, 140, 140], nettokredit=[60, 60, 55, 55, 50], minderheiten_quote=0.04)


def proj():
    return projektion(12000, 1500, MUSTER, WD)


def test_fcfe_wie_excel():
    r = dcf_fcfe(proj(), KE, 0.02, 500, mid_year=True)
    assert r.wert_je_aktie == pytest.approx(48.60, abs=0.01)


def test_fcff_wie_excel():
    r = dcf_fcff(proj(), WACC, 0.02, bruecke=4000, aktien=500, mid_year=True)
    assert r.wert_je_aktie == pytest.approx(51.63, abs=0.01)


def test_fcff_exit_multiple():
    r = dcf_fcff(proj(), WACC, 0.02, bruecke=4000, aktien=500, mid_year=True, exit_multiple=11.0)
    assert r.wert_je_aktie > 51.63  # 11x EBITDA liegt über dem impliziten Multiple der ewigen Rente


def test_ddm_wie_excel():
    r = ddm(1.5, [0.06, 0.06, 0.05, 0.05, 0.04], KE, 0.025)
    assert r.wert_je_aktie == pytest.approx(30.40, abs=0.01)


def test_residual_income_wie_excel():
    r = residual_income(9000, [0.135, 0.135, 0.135, 0.13, 0.13], [0.625] * 5, KE, 0.02, 500)
    assert r.wert_je_aktie == pytest.approx(33.67, abs=0.01)


def test_ungueltige_kapitalkosten():
    assert dcf_fcfe(proj(), 0.02, 0.03, 500) is None
    assert ddm(1.5, [0.0] * 5, 0.02, 0.03) is None


def test_sensitivitaet_mitte_gleich_basis():
    p = proj()
    grid = sensitivitaet(lambda k, g: dcf_fcfe(p, k, g, 500).wert_je_aktie, KE, 0.02)
    assert grid.iloc[2, 2] == pytest.approx(48.60, abs=0.01)
    lo, hi = spanne(grid)
    assert lo < 48.60 < hi


def test_reverse_dcf_apple():
    # Apple GJ 2026: normalisierter FCFE ≈ 122.267 Mio., Börsenwert ≈ 5.013.540 Mio. USD
    r = reverse_dcf(122267, 345 * 14532, 0.1088, 0.03, 10)
    assert r["implizite_rendite"] == pytest.approx(0.0551, abs=0.0005)
    assert r["implizites_wachstum"] == pytest.approx(0.188, abs=0.002)


def test_reverse_dcf_negativer_fcfe():
    r = reverse_dcf(-100, 1000, 0.1, 0.02)
    assert r["implizites_wachstum"] is None and r["hinweis"]
