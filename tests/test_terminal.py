"""Tests der Terminal-Bausteine ohne Netzwerk und ohne Streamlit."""
import pathlib
import py_compile
import re
import sys
import types
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from terminal import markt, quellen, rechner, ui

WURZEL = pathlib.Path(__file__).resolve().parent.parent


# ----------------------------------------------------------------------------
# Rechner
# ----------------------------------------------------------------------------
def test_black_scholes_lehrbuchwerte():
    c = rechner.black_scholes(100, 100, 1, 0.05, 0.2, 0, "call")
    p = rechner.black_scholes(100, 100, 1, 0.05, 0.2, 0, "put")
    assert c.preis == pytest.approx(10.4506, abs=1e-3)
    assert p.preis == pytest.approx(5.5735, abs=1e-3)
    assert c.delta == pytest.approx(0.6368, abs=1e-3)
    # Put-Call-Parität
    assert c.preis - p.preis == pytest.approx(100 - 100 * np.exp(-0.05), abs=1e-9)
    assert c.gamma == pytest.approx(p.gamma)


def test_implizite_vola_rueckrechnung():
    preis = rechner.black_scholes(120, 110, 0.5, 0.03, 0.31, 0.01, "put").preis
    assert rechner.implizite_vola(preis, 120, 110, 0.5, 0.03, 0.01, "put") == pytest.approx(0.31, abs=1e-5)
    assert rechner.implizite_vola(0.0001, 120, 100, 0.5, 0.03, 0, "call") is None  # unter innerem Wert


def test_anleihe_pari_und_duration():
    e = rechner.anleihe_kennzahlen(0.05, 10, 0.05, 1)
    assert e.kurs == pytest.approx(100, abs=1e-9)
    assert e.macaulay == pytest.approx(8.1078, abs=1e-3)
    assert e.modifiziert == pytest.approx(7.7217, abs=1e-3)
    y = rechner.anleihe_rendite(95.0, 0.03, 7, 2)
    assert rechner.anleihe_kurs(0.03, 7, y, 2) == pytest.approx(95.0, abs=1e-6)
    # Duration-Konvexitäts-Näherung trifft den Kurs bei kleiner Renditeänderung gut
    neu = rechner.anleihe_kurs(0.05, 10, 0.06, 1)
    naeh = e.kurs * (1 - e.modifiziert * 0.01 + 0.5 * e.konvexitaet * 0.01 ** 2)
    assert neu == pytest.approx(naeh, abs=0.05)


# ----------------------------------------------------------------------------
# Quellen
# ----------------------------------------------------------------------------
def test_fred_und_ezb():
    s = quellen.fred_csv("observation_date,DFF\n2026-01-01,4.33\n2026-01-02,.\n2026-01-05,4.30\n", "DFF")
    assert list(s.values) == [4.33, 4.30]
    text = ("KEY,FREQ,TIME_PERIOD,OBS_VALUE\n"
            "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,B,2026-12-04,2.61\n"
            "YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_3M,B,2026-12-04,1.95\n")
    tab = quellen.ezb_csv(text)
    assert tab.loc["2026-12-04", "10Y"] == 2.61 and quellen.laufzeit_jahre("3M") == 0.25
    r = quellen.ezb_reihe_csv("KEY,TIME_PERIOD,OBS_VALUE\nICP.M.U2,2026-10,2.1\nICP.M.U2,2026-09,2.2\n")
    assert r.iloc[-1] == 2.1


def test_rss_und_atom():
    rss = ('<?xml version="1.0" encoding="UTF-8"?><rss><channel><item><title>Zinsen steigen</title>'
           '<link>https://example.org/a</link><pubDate>Mon, 07 Dec 2026 08:00:00 +0100</pubDate></item>'
           '<item><title>Ohne Link</title></item></channel></rss>')
    e = quellen.rss(rss, "Test")
    assert len(e) == 1 and e[0]["titel"] == "Zinsen steigen" and e[0]["zeit"].tzinfo is not None
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Pressemitteilung</title>'
            '<link href="https://example.org/b"/><updated>2026-12-07T10:00:00Z</updated></entry></feed>')
    assert quellen.rss(atom, "EZB")[0]["link"] == "https://example.org/b"
    assert quellen.rss("kein xml", "x") == []


def test_news_beide_formate():
    neu = [{"id": "1", "content": {"title": "Apple steigt", "pubDate": "2026-12-07T10:00:00Z",
                                   "provider": {"displayName": "Reuters"},
                                   "canonicalUrl": {"url": "https://example.org/x"}}}]
    alt = [{"title": "Alt", "link": "https://example.org/y", "publisher": "AP", "providerPublishTime": 1_800_000_000}]
    assert quellen.news_normalisieren(neu, "AAPL")[0]["quelle"] == "Reuters"
    assert quellen.news_normalisieren(alt)[0]["zeit"].year >= 2026
    ms = [{"content": {"title": "T", "pubDate": 1_796_000_000_000, "canonicalUrl": {"url": "https://e.org"}}}]
    assert quellen.news_normalisieren(ms)[0]["zeit"].year == 2026


def test_schlusskurse_multiindex():
    idx = pd.date_range("2026-01-01", periods=3)
    df = pd.DataFrame(np.arange(12).reshape(3, 4), index=idx,
                      columns=pd.MultiIndex.from_product([["Close", "Open"], ["A", "B"]]))
    out = quellen.schlusskurse(df, ["A", "B"])
    assert list(out.columns) == ["A", "B"] and out.iloc[-1, 0] == 8


# ----------------------------------------------------------------------------
# Markt und Oberfläche
# ----------------------------------------------------------------------------
def test_kennzahlen_und_tabelle():
    idx = pd.bdate_range("2025-11-03", "2026-12-07")
    s = pd.Series(np.linspace(100, 120, len(idx)), index=idx)
    z = markt.kennzahlen(s, "^GDAXI", "DAX")
    assert z.kurs == pytest.approx(120) and z.tag > 0 and z.ytd > 0 and z.jahr > 0 and len(z.verlauf) > 40
    zins = markt.kennzahlen(pd.Series([4.0, 4.12], index=idx[-2:]), "^TNX", "US 10J", "zins")
    assert zins.tag == pytest.approx(0.12)
    assert ui.aenderung(zins.tag, "zins") == "▲ 12 Bp"
    zeilen = markt.tabelle(pd.DataFrame({"^GDAXI": s}), markt.INSTRUMENTE["Aktienindizes"][:2])
    assert zeilen[1].kurs is None  # MDAX fehlt in den Daten
    html = ui.kurstabelle_html("Aktienindizes", zeilen)
    assert "DAX" in html and "<svg" in html and "\n" not in html


def test_band_und_news_html():
    assert ui.band_html([]) == ""
    z = markt.kennzahlen(pd.Series([1.05, 1.06], index=pd.date_range("2026-12-06", periods=2)), "EURUSD=X", "EUR/USD", "fx")
    band = ui.band_html([z])
    assert band.count("EUR/USD") == 3  # zweimal sichtbar für die Schleife, einmal im aria-label
    jetzt = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
    html = ui.news_html([{"titel": "A <b>", "link": "https://x.org", "quelle": "Q", "zeit": jetzt - timedelta(hours=3)},
                         {"titel": "böse", "link": "javascript:alert(1)", "quelle": "Q"}], jetzt)
    assert "vor 3 Std." in html and "&lt;b&gt;" in html and "javascript" not in html


# ----------------------------------------------------------------------------
# Struktur: Seiten kompilieren, Schlüssel passen zum Zustand
# ----------------------------------------------------------------------------
def _zustand_modul():
    if "streamlit" not in sys.modules:
        sys.modules["streamlit"] = types.ModuleType("streamlit")
    from terminal import zustand
    return zustand


def test_seiten_kompilieren_und_existieren():
    app = (WURZEL / "streamlit_app.py").read_text(encoding="utf-8")
    seiten = re.findall(r'st\.Page\("([^"]+)"', app)
    assert len(seiten) == 11
    for s in seiten + ["streamlit_app.py"]:
        py_compile.compile(str(WURZEL / s), doraise=True)


def test_nicht_setzbare_widgets_werden_nicht_erhalten():
    """Knöpfe, Uploads, Editoren und Tabellenauswahlen dürfen keine Schlüssel haben, die erhalten() zurückschreibt."""
    zustand = _zustand_modul()
    muster = re.compile(r'(button|file_uploader|data_editor|download_button|on_select)[^\n]*?key=f?"([^"{]+)')
    funde = []
    for datei in (WURZEL / "seiten").glob("*.py"):
        text = datei.read_text(encoding="utf-8")
        for zeile in text.splitlines():
            for m in muster.finditer(zeile):
                funde.append((datei.name, m.group(2)))
    for name, key in funde:
        assert not zustand.soll_erhalten(key), f"{name}: Schlüssel {key} würde zurückgeschrieben"
    assert zustand.soll_erhalten("w_in_AAPL") and zustand.soll_erhalten("ab_a_rf")
    assert not zustand.soll_erhalten("ab_ed_prog") and not zustand.soll_erhalten("csv_file_uploader")


def test_keine_magischen_ausgaben():
    """Streamlit zeigt jeden alleinstehenden Ausdruck an, der kein Funktionsaufruf ist (z. B. „None“)."""
    import ast
    funde = []
    for datei in sorted((WURZEL / "seiten").glob("*.py")) + [WURZEL / "streamlit_app.py"]:
        for node in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Expr) and not isinstance(node.value, (ast.Call, ast.Await, ast.Yield)):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    continue  # Docstring
                funde.append(f"{datei.name}:{node.lineno}")
    assert not funde, f"Alleinstehende Ausdrücke würden angezeigt: {funde}"


def test_leere_reihe_vergleichbar():
    import pandas as pd
    leer = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    assert leer[leer.index >= pd.Timestamp("2020-01-01")].empty  # kein TypeError


def test_css_klammern_ausgeglichen():
    """Eine überzählige Klammer würde die folgenden CSS-Regeln unwirksam machen."""
    from bewertung import design
    for css in (ui.CSS, design.CSS):
        assert css.count("{") == css.count("}")
