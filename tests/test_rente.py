"""Rentenrechner: Ansparen, Verrentung, Entnahmeplan, Altersvorsorgedepot und Gesamtrechnung."""
import pytest

from terminal import rente


def test_bausteine():
    assert rente.endwert(10_000, 100, 0, 12) == pytest.approx(11_200)
    assert rente.endwert(10_000, 0, 12, 12) == pytest.approx(11_200)
    assert rente.endwert(0, 0, 0, 24, zulage_jahr=540) == pytest.approx(1_080)
    assert rente.erste_entnahme(120_000, 0, 120) == pytest.approx(1_000)
    assert rente.rente_aus_kapital(100_000, 30) == pytest.approx(300)
    # Entnahmeplan mit Rendite und Dynamik braucht das Kapital genau auf
    k, r, n, g = 200_000, 3.0, 300, 2.0
    p0 = rente.erste_entnahme(k, r, n, g)
    w = k
    for i in range(n):
        w = w * (1 + rente.monatszins(r)) - p0 * (1 + rente.monatszins(g)) ** i
    assert abs(w) < 1e-6 * k


def beispiel(**aenderung):
    e = {"alter": 60, "rentenbeginn": 67, "inflation": 2.0, "dynamik": False,
         "gesetzlich": {"betrag": 1500, "anpassung": 2.0, "beginn": 67},
         "versicherungen": [
             {"Name": "Klassik", "Auszahlung": "Rente", "Ab Alter": 67, "Rente garantiert": 200},
             {"Name": "Fonds", "Auszahlung": "Rente", "Ab Alter": 67, "Rente garantiert": 50, "Wert heute": 50_000,
              "Beitrag": 100, "Rendite": 3.0, "Rentenfaktor": 28},
             {"Name": "Kapital-LV", "Auszahlung": "Kapital", "Ab Alter": 65, "Wert heute": 30_000, "Rendite": 0,
              "Rendite danach": 0},
             {"Name": "leer"}],
         "mieten": [{"Objekt": "Wohnung", "Miete": 600, "Steigerung": 1.5}, {"Objekt": "Garage", "Miete": 50,
                                                                             "Bis Alter": 75}],
         "depots": [{"Name": "ETF", "Wert heute": 100_000, "Sparrate": 0, "Rendite": 0, "Rendite danach": 0}],
         "avd": {"aktiv": True, "wert": 0, "beitrag": 100, "zulage": 540, "rendite": 0, "rendite_danach": 0,
                 "beginn": 67, "form": "Auszahlplan", "einmal": 30}}
    e.update(aenderung)
    return e


def test_gesamtrechnung():
    erg = rente.berechnen(beispiel(), planungsalter=90)
    namen = [q.name for q in erg["quellen"]]
    assert "leer" not in namen and len(namen) == 8
    ein = erg["einkommen"]
    assert ein.at[67, "Gesetzliche Rente"] == pytest.approx(1500 * 1.02 ** 7)
    assert ein.at[66, "Gesetzliche Rente"] == 0
    assert ein.at[67, "Klassik"] == pytest.approx(200)
    fonds = next(q for q in erg["quellen"] if q.name == "Fonds")
    assert fonds.kapital_beginn == pytest.approx(rente.endwert(50_000, 100, 3.0, 84))
    assert ein.at[67, "Fonds"] == pytest.approx(fonds.kapital_beginn / 10_000 * 28)
    # Depot ohne Rendite: 100.000 € über 23 Jahre (67 bis 90)
    assert ein.at[67, "ETF"] == pytest.approx(100_000 / (23 * 12))
    assert ein.at[89, "ETF"] > 0 and ein.at[90, "ETF"] == 0
    assert ein.at[65, "Kapital-LV"] == pytest.approx(30_000 / (25 * 12))
    assert ein.at[74, "Garage"] == 50 and ein.at[75, "Garage"] == 0
    # Altersvorsorgedepot: 7 Jahre Beiträge plus Zulagen, 30 % Einmalauszahlung, Rest bis 90
    avd = next(q for q in erg["quellen"] if q.name == "Altersvorsorgedepot")
    assert avd.kapital_beginn == pytest.approx(7 * 1200 + 7 * 540)
    assert avd.einmal == pytest.approx(avd.kapital_beginn * 0.3)
    assert ein.at[67, "Altersvorsorgedepot"] == pytest.approx(avd.kapital_beginn * 0.7 / (23 * 12))
    s = rente.summe_bei(erg, 67)
    assert s["gesamt"] == pytest.approx(s["laufend"] + s["vermoegen"])
    assert s["vermoegen"] == pytest.approx(ein.at[67, "ETF"] + ein.at[67, "Kapital-LV"] + ein.at[67, "Altersvorsorgedepot"])


def test_planungsalter_und_avd_minimum():
    frueh, spaet = rente.berechnen(beispiel(), 80), rente.berechnen(beispiel(), 100)
    assert frueh["einkommen"].at[67, "ETF"] > spaet["einkommen"].at[67, "ETF"]
    # Auszahlplan des Altersvorsorgedepots läuft mindestens bis 85, auch bei Planungsalter 80
    assert frueh["einkommen"].at[84, "Altersvorsorgedepot"] > 0 and frueh["einkommen"].at[85, "Altersvorsorgedepot"] == 0
    assert frueh["einkommen"].at[80, "ETF"] == 0
    tab = rente.vergleich_planungsalter(beispiel(), [80, 90, 100], 67)
    assert list(tab.index) == [80, 90, 100] and tab["gesamt"].is_monotonic_decreasing
    leib = rente.berechnen(beispiel(avd={"aktiv": True, "wert": 100_000, "beitrag": 0, "rendite": 0, "beginn": 67,
                                         "form": "Lebenslange Rente", "rentenfaktor": 25}), 90)
    assert leib["einkommen"].at[99, "Altersvorsorgedepot"] == pytest.approx(250)


def test_dynamik_kaufkraft_und_namen():
    erg = rente.berechnen(beispiel(dynamik=True, depots=[{"Name": "A", "Wert heute": 100_000},
                                                         {"Name": "A", "Wert heute": 50_000}]), 90)
    assert [q.name for q in erg["quellen"] if q.kategorie == "Depots"] == ["A", "A (2)"]
    ein = erg["einkommen"]
    assert ein.at[80, "A"] > ein.at[67, "A"]  # Entnahmen steigen mit der Inflation
    real = rente.kaufkraft(ein, 60, 2.0)
    assert real.at[70, "Gesetzliche Rente"] == pytest.approx(ein.at[70, "Gesetzliche Rente"] / 1.02 ** 10)
    kat = rente.nach_kategorie(ein, erg["quellen"])
    assert list(kat.columns) == rente.KATEGORIEN
    assert rente.berechnen({"alter": 70}, 90)["einkommen"].empty
