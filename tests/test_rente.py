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
             {"Name": "Wachsend", "Auszahlung": "Rente", "Ab Alter": 67, "Rente garantiert": 200, "Zuwachs": 20},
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
    assert "leer" not in namen and len(namen) == 9
    ein = erg["einkommen"]
    assert ein.at[67, "Gesetzliche Rente"] == pytest.approx(1500 * 1.02 ** 7)
    assert ein.at[66, "Gesetzliche Rente"] == 0
    assert ein.at[67, "Klassik"] == pytest.approx(200)
    assert ein.at[67, "Wachsend"] == pytest.approx(200 + 7 * 20) and ein.at[90, "Wachsend"] == pytest.approx(340)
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
    q = {x.name: x for x in erg["quellen"]}
    assert (q["Fonds"].rendite_bis, q["Fonds"].faktor, q["Fonds"].rendite_nach) == (3.0, 28, None)
    assert q["ETF"].rendite_nach == 0 and q["Klassik"].rendite_bis is None
    assert q["Kapital-LV"].rendite_nach == 0 and q["Altersvorsorgedepot"].rendite_nach == 0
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


def test_pdf_bericht():
    pytest.importorskip("reportlab")
    pypdf = pytest.importorskip("pypdf")
    import io
    from terminal import rente_pdf
    alter = list(range(67, 101))
    b = {"titel_name": "Maria", "stand": "2. Januar 2027", "art_text": "brutto",
         "kpis": [("Monatlich ab 67", "3.301 €", "brutto"), ("davon Renten", "2.718 €", "laufen weiter"),
                  ("aus Vermögen", "582 €", "bis 90"), ("Ab 90 noch", "3.974 €", "danach"),
                  ("Vermögen", "143.649 €", "Depots")],
         "zusammenfassung": "Mit Rentenbeginn mit 67 kommen <b>3.301 €</b> zusammen.",
         "einkommen": {"alter": alter, "serien": [("Gesetzliche Rente", "#2F62B5", [1600.0] * len(alter)),
                                                  ("Depots", "#8E5BB5", [500.0 if a < 90 else 0.0 for a in alter])],
                       "marke": 90, "marke_text": "Vermögen aufgebraucht (90)"},
         "vergleich": {"titel": "Monatlich ab 67", "namen": ["bis 80", "bis 90"], "laufend": [2700.0, 2700.0],
                       "vermoegen": [900.0, 600.0], "farben": ["#2F62B5", "#8E5BB5"],
                       "legende": [("Renten und Mieten", "#2F62B5"), ("aus Vermögen", "#8E5BB5")], "gewaehlt": 1},
         "vermoegen": {"alter": list(range(60, 101)), "serien": [("Depots", "#8E5BB5", [max(0.0, 100_000 - 4000 * i)
                                                                                      for i in range(41)])],
                       "marke": 67, "marke_text": "Rentenbeginn (67)", "untertitel": "Euro"},
         "quellen": [[["Gesetzliche Rente", "Gesetzliche Rente"], "ab 67", "lebenslang", "–", "1.666 €", ""]],
         "spielraum_kopf": ["Renditen", "Kapital", "Monatlich", "aus Vermögen"],
         "spielraum": [["wie eingegeben", "199.705 €", "3.301 €", "582 €"]], "spielraum_fuss": "Hinweis.",
         "annahmen": [("Alter heute", "60 Jahre"), ("Rentenbeginn", "mit 67"), ("Inflation", "2,00 %")],
         "methode": ["Ansparen: so.", "Entnahme: so."], "fuss": "Modellrechnung."}
    daten = rente_pdf.pdf_erstellen(b)
    leser = pypdf.PdfReader(io.BytesIO(daten))
    text = " ".join(s.extract_text() for s in leser.pages)
    assert daten[:5] == b"%PDF-" and len(leser.pages) <= 2
    assert "Rentenübersicht für Maria" in text and "3.301 €" in text and "Seite 1 von" in text
    assert rente_pdf.schritte(3974) == [0, 1000, 2000, 3000, 4000]
    assert rente_pdf.tausender(143649.4) == "143.649"
