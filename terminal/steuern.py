"""Abgeltungsteuer für Privatanleger in Deutschland: Verkauf, Freibetrag nutzen, Vorabpauschale (ohne Streamlit).

Rechtsstand 2026:
- Abgeltungsteuer 25 % plus 5,5 % Solidaritätszuschlag, auf Wunsch Kirchensteuer 8 % oder 9 %.
  Mit Kirchensteuer gilt § 32d Abs. 1 EStG: Abgeltungsteuer = Ertrag / (4 + k), k = Kirchensteuersatz.
- Sparerpauschbetrag 1.000 € (zusammen veranlagt 2.000 €), seit 2023 unverändert.
- Teilfreistellung nach § 20 InvStG: Aktienfonds 30 %, Mischfonds 15 %, Immobilienfonds 60 % (Auslandsschwerpunkt 80 %).
- Verluste aus Aktienverkäufen landen im Aktienverlusttopf und mindern nur Aktiengewinne. Das BVerfG hat diese
  Beschränkung am 17.11.2026 für verfassungswidrig erklärt (2 BvL 3/21), sie gilt aber bis zu einer Neuregelung,
  längstens bis 31.12.2027, weiter. Übrige Verluste (allgemeiner Topf) mindern alle Kapitalerträge.
- Reihenfolge bei der Bank: erst Verlusttöpfe, dann Freibetrag, dann Steuer. Verkauft wird nach FIFO.
- Aktien, die vor 2009 gekauft wurden, sind beim Verkauf steuerfrei (Bestandsschutz).
- Vorabpauschale (§ 18 InvStG): Basiszins 2026 = 3,20 % (BMF-Schreiben vom 13.01.2026).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

PAUSCHBETRAG = {"einzeln": 1000.0, "zusammen": 2000.0}
SOLI = 0.055

# Basiszins zum ersten Börsentag des Jahres laut BMF; negative Werte ergeben keine Vorabpauschale
BASISZINS = {2018: 0.0087, 2019: 0.0052, 2020: 0.0007, 2021: -0.0045, 2022: -0.0005,
             2023: 0.0255, 2024: 0.0229, 2025: 0.0253, 2026: 0.0320}

# Anlageart -> (Teilfreistellung, ist Aktie, ist Fonds)
ARTEN = {
    "Aktie": (0.0, True, False),
    "Aktien-ETF oder Aktienfonds": (0.30, False, True),
    "Mischfonds": (0.15, False, True),
    "Immobilienfonds": (0.60, False, True),
    "Immobilienfonds mit Auslandsschwerpunkt": (0.80, False, True),
    "Anleihen-ETF oder sonstiger Fonds": (0.0, False, True),
    "Anleihe, Zertifikat oder ETC": (0.0, False, False),
}
STICHTAG_ALTBESTAND = date(2009, 1, 1)


def kirchensteuersatz(text_oder_zahl) -> float:
    if isinstance(text_oder_zahl, (int, float)):
        return float(text_oder_zahl)
    t = str(text_oder_zahl or "")
    return 0.08 if t.startswith("8") else 0.09 if t.startswith("9") else 0.0


def satz(kist: float = 0.0) -> dict:
    """Steuersätze je Euro steuerpflichtigem Ertrag."""
    kapest = 1 / (4 + kist)
    return {"kapest": kapest, "soli": kapest * SOLI, "kist": kapest * kist, "gesamt": kapest * (1 + SOLI + kist)}


def steuer_auf(betrag: float, kist: float = 0.0) -> dict:
    """Abgeltungsteuer, Soli und Kirchensteuer auf einen steuerpflichtigen Betrag (gerundet auf Cent)."""
    b = max(0.0, betrag)
    s = satz(kist)
    kapest = round(b * s["kapest"], 2)
    soli = round(kapest * SOLI, 2)
    ki = round(kapest * kist, 2)
    return {"kapest": kapest, "soli": soli, "kist": ki, "gesamt": round(kapest + soli + ki, 2)}


# ----------------------------------------------------------------------------
# Käufe und FIFO
# ----------------------------------------------------------------------------
@dataclass
class Kauf:
    datum: Optional[date]
    stueck: float
    kurs: float  # je Stück in Euro
    kosten: float = 0.0  # Ordergebühren des Kaufs in Euro (gesamt)

    @property
    def einstand_je_stueck(self) -> float:
        return self.kurs + (self.kosten / self.stueck if self.stueck else 0.0)


def kaeufe_aus_tabelle(zeilen) -> list:
    """Zeilen (dicts mit Kaufdatum, Stück, Kaufkurs, Kaufkosten) in Käufe umwandeln; leere Zeilen fallen weg."""
    out = []
    for z in zeilen or []:
        roh = z.get("Kaufkurs")
        if roh is None or roh != roh:  # Kurs fehlt (leer oder NaN): Zeile ist unvollständig
            continue
        try:
            stueck = float(z.get("Stück") or 0)
            kurs = float(roh)
        except (TypeError, ValueError):
            continue
        if stueck <= 0 or kurs < 0:
            continue
        d = z.get("Kaufdatum")
        if isinstance(d, str):
            try:
                d = date.fromisoformat(d[:10])
            except ValueError:
                d = None
        elif isinstance(d, datetime):  # auch pandas-Zeitstempel; NaT ist ungleich sich selbst
            d = None if d != d else d.date()
        elif not isinstance(d, date):
            d = None
        try:
            kosten = float(z.get("Kaufkosten") or 0)
        except (TypeError, ValueError):
            kosten = 0.0
        out.append(Kauf(d, stueck, kurs, max(0.0, kosten)))
    # FIFO: älteste zuerst; Käufe ohne Datum in Eingabereihenfolge ans Ende
    return sorted(out, key=lambda k: (k.datum is None, k.datum or date.max))


def fifo(kaeufe: list, stueck: float) -> list:
    """Welche Käufe ein Verkauf von `stueck` Stück verbraucht: Liste von (Kauf, verbrauchte Stück)."""
    rest = stueck
    out = []
    for k in kaeufe:
        if rest <= 1e-12:
            break
        n = min(k.stueck, rest)
        out.append((k, n))
        rest -= n
    return out


# ----------------------------------------------------------------------------
# Verkauf durchrechnen
# ----------------------------------------------------------------------------
@dataclass
class Lage:
    """Steuerliche Ausgangslage im laufenden Jahr."""
    rest_freibetrag: float = 1000.0
    topf_aktien: float = 0.0  # Verluste als positive Zahl
    topf_allgemein: float = 0.0
    kist: float = 0.0


@dataclass
class Verkauf:
    erloes: float
    kosten: float
    einstand: float
    vorabpauschalen: float
    gewinn: float  # vor Teilfreistellung
    steuerfrei_altbestand: float
    teilfreistellung: float
    steuerpflichtig: float  # nach Teilfreistellung, vor Verlustverrechnung und Freibetrag
    aus_topf_aktien: float
    aus_topf_allgemein: float
    freibetrag: float
    bemessung: float
    steuer: dict
    netto: float  # Erlös nach Kosten und Steuern
    neue_lage: Lage
    zuordnung: list = field(default_factory=list)  # (Kaufdatum, Stück, Einstand je Stück)
    fehlende_stueck: float = 0.0


def verkauf(art: str, kaeufe: list, stueck: float, kurs: float, kosten: float, lage: Lage,
            vorabpauschalen: float = 0.0) -> Verkauf:
    tf, ist_aktie, ist_fonds = ARTEN[art]
    teile = fifo(kaeufe, stueck)
    verkauft = sum(n for _, n in teile)
    fehlend = max(0.0, stueck - verkauft)
    erloes = stueck * kurs
    # Kosten anteilig auf steuerfreien Altbestand und übrige Stücke verteilen
    einstand = altbestand_gewinn = 0.0
    zuordnung = []
    for k, n in teile:
        e = n * k.einstand_je_stueck
        einstand += e
        zuordnung.append((k.datum, n, k.einstand_je_stueck))
        if ist_aktie and k.datum is not None and k.datum < STICHTAG_ALTBESTAND:
            anteil_kosten = kosten * n / stueck if stueck else 0.0
            altbestand_gewinn += n * kurs - anteil_kosten - e
    vorab = vorabpauschalen if ist_fonds else 0.0
    gewinn = erloes - kosten - einstand - vorab
    gewinn_steuerlich = gewinn - altbestand_gewinn
    steuerpflichtig = round(gewinn_steuerlich * (1 - tf), 2)

    neu = Lage(lage.rest_freibetrag, lage.topf_aktien, lage.topf_allgemein, lage.kist)
    aus_aktien = aus_allg = frei = 0.0
    rest = steuerpflichtig
    if rest > 0:
        if ist_aktie:
            aus_aktien = min(rest, neu.topf_aktien)
            rest -= aus_aktien
            neu.topf_aktien -= aus_aktien
        aus_allg = min(rest, neu.topf_allgemein)
        rest -= aus_allg
        neu.topf_allgemein -= aus_allg
        frei = min(rest, max(0.0, neu.rest_freibetrag))
        rest -= frei
        neu.rest_freibetrag -= frei
    elif rest < 0:
        if ist_aktie:
            neu.topf_aktien += -rest
        else:
            neu.topf_allgemein += -rest
        rest = 0.0
    st = steuer_auf(rest, lage.kist)
    return Verkauf(erloes=round(erloes, 2), kosten=round(kosten, 2), einstand=round(einstand, 2),
                   vorabpauschalen=round(vorab, 2), gewinn=round(gewinn, 2),
                   steuerfrei_altbestand=round(altbestand_gewinn, 2), teilfreistellung=tf,
                   steuerpflichtig=steuerpflichtig, aus_topf_aktien=round(aus_aktien, 2),
                   aus_topf_allgemein=round(aus_allg, 2), freibetrag=round(frei, 2), bemessung=round(rest, 2),
                   steuer=st, netto=round(erloes - kosten - st["gesamt"], 2), neue_lage=neu,
                   zuordnung=zuordnung, fehlende_stueck=fehlend)


# ----------------------------------------------------------------------------
# Freibetrag nutzen: so viele Stück verkaufen (und zurückkaufen), dass der Gewinn steuerfrei bleibt
# ----------------------------------------------------------------------------
@dataclass
class Freibetragsplan:
    ziel: float  # steuerpflichtiger Gewinn, der ohne Steuer realisiert werden kann
    davon_toepfe: float
    davon_freibetrag: float
    stueck: float  # rechnerisch, auch Bruchstücke
    stueck_ganz: int
    gewinn_steuerpflichtig: float  # bei stueck_ganz
    genutzter_freibetrag: float
    erloes: float
    kosten: float
    ersparnis_spaeter: float  # Steuer, die später beim Verkauf nicht mehr anfällt
    ganze_position_reicht_nicht: bool


def _steuerpflichtig_bei(kaeufe: list, x: float, kurs: float, kosten: float, tf: float, ist_aktie: bool) -> float:
    if x <= 0:
        return 0.0
    g = -kosten
    for k, n in fifo(kaeufe, x):
        if ist_aktie and k.datum is not None and k.datum < STICHTAG_ALTBESTAND:
            continue  # steuerfreier Altbestand zählt nicht
        g += n * (kurs - k.einstand_je_stueck)
    return g * (1 - tf)


def max_stueck(kaeufe: list, kurs: float, kosten: float, tf: float, grenze: float, ist_aktie: bool) -> float:
    """Größte Stückzahl x (FIFO), bei der der steuerpflichtige Gewinn höchstens `grenze` beträgt.

    Der Gewinn ist stückweise linear in x; je Kauf wird die Grenze direkt gelöst.
    """
    if tf >= 1:
        return sum(k.stueck for k in kaeufe)
    g_grenze = grenze / (1 - tf)
    best = 0.0
    x0, g0 = 0.0, -kosten
    for k in kaeufe:
        d = 0.0 if (ist_aktie and k.datum is not None and k.datum < STICHTAG_ALTBESTAND) else kurs - k.einstand_je_stueck
        g1 = g0 + k.stueck * d
        if g1 <= g_grenze + 1e-9:
            best = x0 + k.stueck
        elif g0 <= g_grenze and d > 0:
            best = max(best, x0 + (g_grenze - g0) / d)
        x0, g0 = x0 + k.stueck, g1
    return best


def freibetrag_nutzen(art: str, kaeufe: list, kurs: float, kosten_verkauf: float, kosten_rueckkauf: float,
                      lage: Lage) -> Freibetragsplan:
    tf, ist_aktie, _ = ARTEN[art]
    toepfe = (lage.topf_aktien if ist_aktie else 0.0) + lage.topf_allgemein
    frei = max(0.0, lage.rest_freibetrag)
    ziel = toepfe + frei
    x = max_stueck(kaeufe, kurs, kosten_verkauf, tf, ziel, ist_aktie)
    gesamt = sum(k.stueck for k in kaeufe)
    ganz = int(x + 1e-9)
    gewinn = round(_steuerpflichtig_bei(kaeufe, ganz, kurs, kosten_verkauf, tf, ist_aktie), 2) if ganz else 0.0
    genutzt = min(frei, max(0.0, gewinn - toepfe))
    return Freibetragsplan(
        ziel=round(ziel, 2), davon_toepfe=round(toepfe, 2), davon_freibetrag=round(frei, 2), stueck=x,
        stueck_ganz=ganz, gewinn_steuerpflichtig=gewinn, genutzter_freibetrag=round(genutzt, 2),
        erloes=round(ganz * kurs, 2), kosten=round((kosten_verkauf + kosten_rueckkauf) if ganz else 0.0, 2),
        ersparnis_spaeter=steuer_auf(genutzt, lage.kist)["gesamt"],
        ganze_position_reicht_nicht=gesamt > 0 and x >= gesamt - 1e-9 and gewinn < ziel - 0.01)


# ----------------------------------------------------------------------------
# Vorabpauschale
# ----------------------------------------------------------------------------
@dataclass
class Vorabpauschale:
    basiszins: float
    basisertrag: float  # je Anteil
    wertzuwachs: float  # je Anteil, inkl. Ausschüttungen
    je_anteil: float  # nach Abzug der Ausschüttungen und Monatskürzung
    gesamt: float
    steuerpflichtig: float  # nach Teilfreistellung
    freibetrag: float
    steuer: dict
    zufluss: str


def vorabpauschale(jahr: int, anteile: float, wert_anfang: float, wert_ende: float, ausschuettung: float,
                   art: str, kaufmonat: Optional[int], kist: float = 0.0,
                   freibetrag: float = 1000.0) -> Vorabpauschale:
    """Vorabpauschale nach § 18 InvStG für ein Kalenderjahr.

    kaufmonat: Monat des Kaufs, wenn im selben Jahr gekauft (1–12), sonst None. Je vollem Monat vor dem Kauf
    sinkt die Vorabpauschale um ein Zwölftel.
    freibetrag: verfügbarer Sparerpauschbetrag im Folgejahr – die Vorabpauschale gilt erst am ersten Werktag
    des Folgejahres als zugeflossen und zählt deshalb zu dessen Freibetrag.
    """
    tf = ARTEN[art][0]
    bz = max(0.0, BASISZINS.get(jahr, 0.0))
    basisertrag = wert_anfang * bz * 0.7
    zuwachs = (wert_ende - wert_anfang) + ausschuettung
    vap = max(0.0, min(basisertrag, max(0.0, zuwachs)) - ausschuettung)
    if kaufmonat:
        vap *= (12 - (int(kaufmonat) - 1)) / 12
    gesamt = round(vap * anteile, 2)
    pflichtig = round(gesamt * (1 - tf), 2)
    frei = min(pflichtig, max(0.0, freibetrag))
    return Vorabpauschale(basiszins=bz, basisertrag=basisertrag, wertzuwachs=zuwachs, je_anteil=vap,
                          gesamt=gesamt, steuerpflichtig=pflichtig, freibetrag=round(frei, 2),
                          steuer=steuer_auf(pflichtig - frei, kist), zufluss=f"erster Werktag {jahr + 1}")
