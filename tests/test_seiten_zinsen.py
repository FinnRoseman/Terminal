"""Die Seiten Makro und Anleihen laufen mit künstlichen Daten durch: einmal vollständig, einmal ohne jede Quelle."""
import importlib
import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests import attrappen

WURZEL = Path(__file__).resolve().parents[1]
NEU_LADEN = ("terminal.daten", "terminal.ui", "terminal.zinsdaten", "terminal.zins_grafik", "terminal.anleihen_markt",
             "terminal.markt", "terminal.quellen", "bewertung.design")
TAGE = pd.bdate_range("2015-01-02", "2026-12-30")
RNG = np.random.default_rng(3)


def pfad(start: float, schritt: float = 0.03, index=TAGE) -> pd.Series:
    return pd.Series(start + np.cumsum(RNG.normal(0, schritt, len(index))), index=index)


def kurve(laufzeiten, basis=2.0) -> pd.DataFrame:
    return pd.DataFrame({lz: pfad(basis + 0.08 * i) for i, lz in enumerate(laufzeiten)})


@pytest.fixture()
def module(monkeypatch):
    for name, modul in attrappen.MODULE.items():
        monkeypatch.setitem(sys.modules, name, modul)
    alt = {n: sys.modules.pop(n) for n in NEU_LADEN if n in sys.modules}
    try:
        yield {n.split(".")[-1]: importlib.import_module(n) for n in ("terminal.daten", "terminal.zinsdaten")}
    finally:
        for n in NEU_LADEN:
            sys.modules.pop(n, None)
        sys.modules.update(alt)


def daten_setzen(monkeypatch, daten, zinsdaten, leer: bool):
    leer_df, leer_s = pd.DataFrame(), pd.Series(dtype=float, index=pd.DatetimeIndex([]))

    def fred(code):
        if leer:
            return leer_s
        if code == "USREC":
            return pd.Series((np.arange(len(TAGE)) % 900 < 60).astype(float), index=TAGE)
        if code.startswith("BAML") or code in ("BAA10Y",):
            return pfad(3.0, 0.02).clip(lower=0.2)
        if code == "IRLTLT01GBM156N":
            return pfad(4.0).resample("MS").last()
        return pfad(3.5)

    monkeypatch.setattr(daten, "fred", fred)
    monkeypatch.setattr(daten, "ezb_reihe", lambda flow, key, jahre=12: leer_s if leer else pfad(2.0))
    monkeypatch.setattr(daten, "ezb_kurve", lambda: leer_df if leer else kurve(
        ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]).iloc[-300:])
    etf = pd.DataFrame({t: 100 + pfad(0, 0.5).values[-260:] for t in ("SHY", "IEF", "TLT", "TIP", "LQD", "HYG", "EMB",
                                                                     "EUNH.DE", "EUN5.DE")}, index=TAGE[-260:])
    monkeypatch.setattr(daten, "kurse", lambda tickers, period="1y", interval="1d": leer_df if leer else etf)
    monkeypatch.setattr(zinsdaten, "bund_kurve", lambda jahre=11: leer_df if leer else kurve(
        ["1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]))
    monkeypatch.setattr(zinsdaten, "japan", lambda: leer_df if leer else kurve(["1Y", "2Y", "5Y", "10Y", "30Y", "40Y"], 1.0))
    monkeypatch.setattr(zinsdaten, "grossbritannien", lambda: leer_df)  # Ausweichweg über den OECD-Monatswert
    monatlich = pd.date_range("2015-01-01", "2026-11-01", freq="MS")
    monkeypatch.setattr(zinsdaten, "euro_10j", lambda: leer_df if leer else pd.DataFrame(
        {kz: pfad(2.5 + i * 0.2, 0.1, monatlich) for i, kz in enumerate(zinsdaten.EURO_LAENDER)}))
    monkeypatch.setattr(zinsdaten, "estr", lambda: leer_s if leer else pfad(2.0))
    stufen = pd.Series(np.repeat([0.0, 0.25, 1.5, 3.0, 2.5], len(TAGE) // 5 + 1)[:len(TAGE)], index=TAGE)
    monkeypatch.setattr(zinsdaten, "leitzinsen", lambda jahre=11: leer_df if leer else pd.DataFrame(
        {k: stufen + i * 0.1 for i, k in enumerate(zinsdaten.NOTENBANKEN)}))


@pytest.mark.parametrize("leer", [False, True])
@pytest.mark.parametrize("seite", ["makro.py", "anleihen_markt.py"])
def test_seite_laeuft(module, monkeypatch, seite, leer):
    daten_setzen(monkeypatch, module["daten"], module["zinsdaten"], leer)
    attrappen.st.session_state.clear()
    attrappen.st.ausgabe.clear()
    runpy.run_path(str(WURZEL / "seiten" / seite), run_name="__main__")
    texte = [str(a[0]) for a, _ in attrappen.st.ausgabe if a]
    hinweise = [t for t in texte if "nicht verfügbar" in t]
    if leer:
        assert hinweise
    else:
        # Mit allen Quellen bleibt höchstens der Hinweis zur fehlenden Gilt-Kurve (nur Monatswert vorhanden)
        assert not [h for h in hinweise if "Gilt" not in h and "Großbritannien" not in h], hinweise
        assert any("Credit Spreads" in t for t in texte) or seite != "makro.py"
