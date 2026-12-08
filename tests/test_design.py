"""Tests der HTML-Bausteine (ohne Streamlit)."""
import re
from types import SimpleNamespace as NS

from bewertung import design as d


def _methode(key, name, base, gewicht, grund=""):
    return NS(key=key, name=name, base=base, low=base, high=base, gewicht=gewicht, grund=grund)


def _ergebnis(**k):
    basis = dict(urteil="Deutlich überbewertet", urteil_stufe=-2, upside=-0.526, fair_value=165.8, low=149.14,
                 high=183.54, kaufgrenze=124.35, typ_name="Wachstums- / Technologiewert", typ_grund="Wert liegt in der Zukunft.",
                 methoden=[_methode("fcff", "DCF – FCFF (WACC)", 132.1, 0.45),
                           _methode("ddm", "Dividendenmodell (DDM)", 60.0, 0.0),
                           _methode("rim", "Residual Income", None, 0.0, "Eigenkapital ≤ 0 – nicht anwendbar.")],
                 reverse={"implizites_wachstum": 0.178, "implizite_rendite": 0.055})
    basis.update(k)
    return NS(**basis)


FIRMA = NS(name="Apple Inc. & Co <Test>", ticker="AAPL", sektor="Technology", branche="Consumer Electronics",
           land="United States", marktkap=3_000_000.0, fx=1.0, waehrung="USD", basis="LTM (letzte 12 Monate)",
           stichtag="2026-09-27", kurs=349.46, analyst_wachstum=[0.103], umsatz_cagr=0.077)


def test_zahlenformate():
    assert d.zahl(1234567.891) == "1.234.567,89"
    assert d.vz_pct(-0.526) == "−52,6 %"
    assert d.vz_pct(0.1) == "+10,0 %"
    assert d.kurz(7123.4) == "7.123"
    assert d.kurz(None) == "–"


def test_kopf_escaped_und_vollstaendig():
    h = d.kopf_html(FIRMA, _ergebnis(), 0.25)
    assert "Apple Inc. &amp; Co &lt;Test&gt;" in h
    assert "27.09.2026" in h and "Letzte 12 Monate" in h
    assert "−52,6 %" in h and "ab-rot" in h
    assert "\n" not in h  # Markdown darf das HTML nicht als Codeblock lesen


def test_urteil_zusatz_wird_abgetrennt():
    h = d.urteil_html(_ergebnis(urteil="Unterbewertet – Kurs unter der Kaufgrenze", urteil_stufe=2, upside=0.4))
    assert "ab-gruen" in h and "Kurs unter der Kaufgrenze." in h and "+40,0 %" in h


def test_skala_positionen_und_kanten():
    h = d.skala_html(349.46, 165.8, 149.14, 183.54, 124.35, "USD")
    links = [float(x) for x in re.findall(r"left:([\d.]+)%", h)]
    assert all(0 <= x <= 100 for x in links)
    # Kurs ist der höchste Wert und steht deshalb rechts außen mit rechtsbündiger Beschriftung
    assert 'class="rechts">Kurs' in h
    assert d.skala_html(100, None, None, None, None, "USD") == ""


def test_methodenmix_erklaert_nullgewichte():
    e = _ergebnis()
    h = d.methodenmix_html(e, {"fcff": 45, "ddm": 0, "rim": 0}, {"fcff": 45, "ddm": 0, "rim": 0}, False, "USD")
    assert "Passt nicht zu diesem Unternehmenstyp" in h
    assert "Eigenkapital ≤ 0" in h
    assert h.index("DCF – FCFF") < h.index("Dividendenmodell")
    h2 = d.methodenmix_html(e, {"fcff": 45, "ddm": 10, "rim": 0}, {"fcff": 45, "ddm": 0, "rim": 0}, True, "USD")
    assert "Von dir auf 0 % gesetzt" in h2 and "(von dir gewählt)" in h2


def test_reverse_feld():
    h = d.reverse_html({"implizites_wachstum": 0.178, "implizite_rendite": 0.055}, FIRMA, 0.104, 10, False)
    assert "17,8 %" in h and "10,3 %" in h and "7,7 %" in h and "verdient ihre Kapitalkosten nicht" in h
    h2 = d.reverse_html({"hinweis": "FCFE negativ"}, FIRMA, 0.104, 10, False)
    assert "FCFE negativ" in h2
