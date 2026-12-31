"""Leser für Zinsdaten (Bundesbank, BIS, EZB, MoF Japan, SNB, Bank of England) und Kennzahlen der Anleihenseite."""
import pandas as pd
import pytest

from terminal import quellen


def test_sdmx_csv_mehrere_reihen_und_eine_reihe():
    bis = ("FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE\n"
           "D,US,2026-12-29,3.875\nD,US,2026-12-30,3.875\nD,XM,2026-12-29,2\nD,XM,2026-12-30,2\n")
    tab = quellen.sdmx_csv(bis, "REF_AREA")
    assert list(tab.columns) == ["US", "XM"] and tab.loc["2026-12-30", "US"] == 3.875
    muster = quellen.sdmx_tabelle(bis, "^(US|XM)$")
    assert set(muster.columns) == {"US", "XM"} and muster.loc["2026-12-29", "XM"] == 2
    eine = quellen.sdmx_csv("KEY,FREQ,TIME_PERIOD,OBS_VALUE\nEST.B.X.WT,B,2026-12-29,1.93\nEST.B.X.WT,B,2026-12-30,1.92\n")
    assert list(eine.columns) == ["wert"] and eine["wert"].iloc[-1] == 1.92
    assert quellen.sdmx_csv("kein,csv\n1,2\n").empty


def test_bundesbank_beide_formate():
    sdmx = ("BBK_STD_FREQ;BBK_ID;TIME_PERIOD;OBS_VALUE\nD;R10XX;2026-12-29;2,61\nD;R10XX;2026-12-30;2,63\n")
    s = quellen.bundesbank_csv(sdmx)
    assert s.iloc[-1] == pytest.approx(2.63) and len(s) == 2
    download = ('"";BBSIS.D.I.ZAR...;BBK_OBS_STATUS\n"unit";"% p.a."\n"2026-12-29";"2.61";""\n'
                '"2026-12-30";"2.63";""\n"2026-12-31";".";"Kein Wert vorhanden"\n')
    s2 = quellen.bundesbank_csv(download)
    assert list(s2.values) == [2.61, 2.63]


def test_mof_boe():
    mof = ("Interest Rate,,,\nDate,1Y,2Y,10Y,40Y\n2026/12/29,0.80,0.95,1.95,3.10\n2026/12/30,0.81,-,1.97,3.12\n")
    jgb = quellen.mof_jgb_csv(mof)
    assert jgb.loc["2026-12-30", "10Y"] == 1.97 and pd.isna(jgb.loc["2026-12-30", "2Y"])
    boe = "DATE,IUDSNZC,IUDMNZC\n29 Dec 2026,3.91,4.48\n30 Dec 2026,3.95,4.51\n"
    uk = quellen.boe_csv(boe, {"IUDSNZC": "5Y", "IUDMNZC": "10Y"})
    assert uk.loc["2026-12-30", "10Y"] == 4.51


def test_laufzeiten():
    assert [quellen._laufzeit_spalte(x) for x in ("R10XX", "10J", "6M", "30Y", "Datum")] == ["10Y", "10Y", "6M", "30Y", None]


def test_sdmx_tabelle_bundesbank_csv_und_xml():
    csv = ("KEY;BBK_STD_FREQ;BBK_SIS_MATURITY;TIME_PERIOD;OBS_VALUE\n"
           "BBSIS.D.I.ZAR.ZI.EUR.S1311.B.A604.R02XX.R.A.A._Z._Z.A;D;R02XX;2026-12-30;2,05\n"
           "BBSIS.D.I.ZAR.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A;D;R10XX;2026-12-30;2,63\n")
    tab = quellen.sdmx_tabelle(csv, r"R(\d{2})XX")
    assert tab.loc["2026-12-30", "10"] == pytest.approx(2.63) and tab.loc["2026-12-30", "02"] == pytest.approx(2.05)
    xml_spezifisch = (
        '<?xml version="1.0"?><message:StructureSpecificData xmlns:message="urn:m"><message:DataSet>'
        '<Series BBK_STD_FREQ="D" BBK_SIS_MATURITY="R10XX"><Obs TIME_PERIOD="2026-12-29" OBS_VALUE="2.61"/>'
        '<Obs TIME_PERIOD="2026-12-30" OBS_VALUE="2.63"/></Series></message:DataSet></message:StructureSpecificData>')
    assert quellen.sdmx_tabelle(xml_spezifisch, r"R(\d{2})XX").loc["2026-12-30", "10"] == pytest.approx(2.63)
    xml_generisch = (
        '<m:GenericData xmlns:m="urn:m" xmlns:g="urn:g"><m:DataSet><g:Series><g:SeriesKey>'
        '<g:Value id="FREQ" value="D"/><g:Value id="REF_AREA" value="US"/></g:SeriesKey>'
        '<g:Obs><g:ObsDimension value="2026-12-30"/><g:ObsValue value="3.875"/></g:Obs></g:Series></m:DataSet>'
        '</m:GenericData>')
    assert quellen.sdmx_tabelle(xml_generisch, "^(US|XM)$").loc["2026-12-30", "US"] == 3.875
    assert quellen.sdmx_tabelle("<kaputt", "^(US)$").empty


def test_anleihen_kennzahlen():
    from terminal import anleihen_markt as am
    idx = pd.bdate_range("2025-01-01", "2026-12-30")
    tab = pd.DataFrame({"2Y": 2.0, "10Y": [2.5 + i * 0.001 for i in range(len(idx))], "30Y": 3.0}, index=idx)
    z = am.zeilen(tab, ["10Y", "5Y"])
    assert z[0].name == "10 Jahre" and z[0].ticker == "Stand 30.12.2026" and z[0].art == "zins"
    assert z[0].jahr == pytest.approx(0.001 * 260, abs=0.01) and z[1].kurs is None
    assert [n for n, _ in am.kurven_stichtage(tab)] == ["heute", "vor einem Monat", "vor einem Jahr"]
    assert am.kurve(tab, idx[-1])[0] == (2, 2.0)
    d = am.differenz(tab["10Y"], tab["2Y"])
    assert d.iloc[-1] == pytest.approx(tab["10Y"].iloc[-1] - 2.0)
    stufen = pd.Series([4.0] * 200 + [3.75] * (len(idx) - 200), index=idx)
    l = am.leitzins_zeilen(pd.DataFrame({"US": stufen}), {"US": "Fed", "XM": "EZB"})
    assert len(l) == 1 and l[0]["seit"] == idx[200] and l[0]["schritt"] == pytest.approx(-0.25)
    assert am.lage_text(am.perzentil(pd.Series(range(100)))) == "sehr hoch"
    assert am.laufzeit_name("3M") == "3 Monate" and am.laufzeit_name("1Y") == "1 Jahr"


def test_beschriftungen_ueberlappen_nicht(monkeypatch):
    import importlib
    import sys
    from tests import attrappen
    for name, modul in attrappen.MODULE.items():
        monkeypatch.setitem(sys.modules, name, modul)
    monkeypatch.delitem(sys.modules, "terminal.zins_grafik", raising=False)
    monkeypatch.delitem(sys.modules, "bewertung.design", raising=False)
    zins_grafik = importlib.import_module("terminal.zins_grafik")
    pos = zins_grafik._versetzt([100.0, 102.0, 400.0], 20.0)
    assert pos[1] - pos[0] >= 20 - 1e-9 and pos[2] > pos[1]


def test_snb_und_kanada():
    snb = ('"CubeId";"snbgwdzid"\n\n"Date";"D0";"Value"\n"2026-12-29";"LZ";"0"\n"2026-12-29";"SARON";"-0.04"\n'
           '"2026-12-30";"LZ";"0.25"\n"2026-12-30";"ENG";\n')
    s = quellen.snb_reihe(snb, "LZ")
    assert list(s.values) == [0.0, 0.25]
    boc = {"observations": [{"d": "2026-12-09", "V39079": {"v": "2.25"}}, {"d": "2026-12-10", "V39079": {"v": "2.50"}}]}
    assert quellen.valet_reihe(boc, "V39079").iloc[-1] == 2.5


def test_boj():
    antwort = {"STATUS": 200, "RESULTSET": [{"SERIES_CODE": "MADR1Z@D",
               "VALUES": {"SURVEY_DATES": [20260916, 20260917, 20260918], "VALUES": [1.25, None, 1.5]}}]}
    s = quellen.boj_reihe(antwort)
    assert list(s.values) == [1.25, 1.5] and s.index[-1] == pd.Timestamp("2026-09-18")
    assert quellen.boj_reihe({"STATUS": 400}).empty
