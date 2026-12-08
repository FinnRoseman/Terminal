"""Datenaufbereitung, Typ-Erkennung und Gesamtbewertung mit nachgebildeten yfinance-Daten."""
import types

import pytest

import fake_yf
from bewertung.analyse import bewerte
from bewertung.auswahl import klassifiziere, standard_annahmen
from bewertung.daten import lade_firma
from bewertung.peers import lade_peer_multiples, peer_vorschlag


def _alles(ticker):
    f = lade_firma(ticker, yf_modul=fake_yf)
    typ = klassifiziere(f)
    ann, kk, _ = standard_annahmen(f, typ)
    peers = lade_peer_multiples(peer_vorschlag(f), yf_modul=fake_yf)
    return f, typ, ann, kk, bewerte(f, ann, kk, typ, peers[peers["Status"] == "ok"])


def test_apple_daten():
    f = lade_firma("aapl", yf_modul=fake_yf)
    assert f.aktien == pytest.approx(14532, rel=1e-6)
    assert f.bruecke == pytest.approx(94479 - 56722 - 80213, abs=1)
    assert f.fcfe_normalisiert == pytest.approx(145097 - 9041 - 13789, abs=1)
    assert f.zins_netto == pytest.approx(158063 - 159237, abs=1)
    assert f.risikoloser_zins == pytest.approx(0.0508)
    assert f.hist_jahre == ["2023", "2024", "2025", "2026"]


def test_apple_bewertung():
    f, typ, ann, kk, e = _alles("AAPL")
    assert typ == "wachstum"
    assert ann.ddm_total_payout is True
    assert sum(m.gewicht for m in e.methoden) == pytest.approx(1.0)
    fcff = next(m for m in e.methoden if m.key == "fcff")
    assert 110 < fcff.base < 160           # Excel-Nachrechnung lag bei ≈ 132 USD
    assert fcff.low <= fcff.base <= fcff.high
    assert e.urteil_stufe <= -1            # Kurs 345 USD deutlich über dem Modellwert
    assert e.reverse["implizites_wachstum"] > 0.15


def test_bank_ohne_dcf():
    f, typ, ann, kk, e = _alles("TESTBANK.DE")
    assert typ == "finanz"
    gew = {m.key: m.gewicht for m in e.methoden}
    assert gew["fcff"] == 0 and gew["fcfe"] == 0
    assert gew["rim"] > 0
    assert e.fair_value is not None


def test_waehrungsumrechnung():
    f = lade_firma("PHRM", yf_modul=fake_yf)
    assert f.fin_waehrung == "DKK" and f.waehrung == "USD"
    assert f.fx == pytest.approx(0.155)
    assert f.marktkap == pytest.approx(60 / 0.155 * 4400, rel=1e-6)   # in DKK
    f2, typ, ann, kk, e = _alles("PHRM")
    assert typ == "pharma"
    assert e.fair_value is not None and e.fair_value > 0              # in USD je Aktie


def test_unbekannter_ticker():
    with pytest.raises(ValueError):
        lade_firma("GIBTSNICHT", yf_modul=fake_yf)


class _GesperrterTicker(fake_yf.Ticker):
    """Simuliert eine Yahoo-Sperre: info schlägt fehl, fast_info liefert Kurs und Aktien."""
    aufrufe = 0

    @property
    def info(self):
        _GesperrterTicker.aufrufe += 1
        raise RuntimeError("Too Many Requests")

    @property
    def fast_info(self):
        return types.SimpleNamespace(last_price=200.0, currency="USD", market_cap=3_000_000_000_000.0,
                                     shares=15_000_000_000.0)


def test_yahoo_sperre_mit_ersatzdaten(monkeypatch):
    modul = types.SimpleNamespace(Ticker=_GesperrterTicker)
    _GesperrterTicker.aufrufe = 0
    f = lade_firma("AAPL", yf_modul=modul)
    assert _GesperrterTicker.aufrufe == 3  # drei Versuche
    assert f.unvollstaendig and f.kurs == 200.0
    assert f.aktien == pytest.approx(15_000.0)
    assert any("Stammdaten" in h for h in f.hinweise)


def test_yahoo_sperre_ersatz_ueber_suche(monkeypatch):
    """Stammdaten-Abfrage scheitert, die Yahoo-Suche liefert aber Name und Branche: Bewertung bleibt vollständig."""
    class Suche:
        def __init__(self, query, **k):
            self.quotes = [{"symbol": "AAPL", "longname": "Apple Inc.", "sector": "Technology",
                            "industry": "Consumer Electronics", "quoteType": "EQUITY"}]

    modul = types.SimpleNamespace(Ticker=_GesperrterTicker, Search=Suche)
    f = lade_firma("AAPL", yf_modul=modul)
    assert f.ersatzdaten and not f.unvollstaendig
    assert f.name == "Apple Inc." and f.sektor == "Technology" and f.branche == "Consumer Electronics"
    assert "Too Many Requests" in f.yahoo_fehler
    assert any("Fehlermeldung von Yahoo" in h for h in f.hinweise)
