"""PDF-Bericht des Rentenrechners (A4, ohne Streamlit). Die Seite liefert fertig umgerechnete Werte; hier wird nur
gesetzt und gezeichnet. Diagramme sind Vektorgrafik, gezeichnet mit ReportLab, damit kein Browser nötig ist.

Schrift: Fira Sans (SIL Open Font License, siehe schriften/OFL-FiraSans.txt).
"""
from __future__ import annotations

import io
import math
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, KeepTogether, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)

ORDNER = Path(__file__).resolve().parent / "schriften"
SCHRIFTEN = {"R": "FiraSans-Regular", "M": "FiraSans-Medium", "S": "FiraSans-SemiBold", "B": "FiraSans-Bold"}

TINTE = HexColor("#14284B")      # Überschriften, große Zahlen
TEXT = HexColor("#1E2633")
GEDAEMPFT = HexColor("#5D6878")
LINIE = HexColor("#D5DBE3")
GITTER = HexColor("#E8ECF1")
FLAECHE = HexColor("#F3F5F8")
MESSING = HexColor("#A07A3C")    # kleiner Akzent wie im Terminal

RAND_L, RAND_R, RAND_O, RAND_U = 46, 46, 44, 52
BREITE = A4[0] - RAND_L - RAND_R


def _schriften() -> None:
    for kurz, datei in SCHRIFTEN.items():
        name = f"Fira-{kurz}"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(ORDNER / f"{datei}.ttf")))


def R(k="R"):
    return f"Fira-{k}"


def tausender(x: float, stellen: int = 0) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    t = f"{x:,.{stellen}f}"
    return t.replace(",", "X").replace(".", ",").replace("X", ".")


def schritte(maximum: float, ziel: int = 5) -> list:
    """Runde Achsenwerte von 0 bis über das Maximum (Schritte 1, 2, 2,5 oder 5 mal Zehnerpotenz)."""
    if maximum <= 0:
        return [0, 1]
    roh = maximum / ziel
    basis = 10 ** math.floor(math.log10(roh))
    schritt = next(s * basis for s in (1, 2, 2.5, 5, 10) if s * basis >= roh)
    n = int(math.ceil(maximum / schritt))
    return [i * schritt for i in range(n + 1)]


# ----------------------------------------------------------------------------
# Diagramme
# ----------------------------------------------------------------------------
class _Diagramm(Flowable):
    """Gemeinsamer Rahmen: Titel, Legende, Achsen mit Gitterlinien."""

    def __init__(self, breite: float, hoehe: float, titel: str, untertitel: str = "", legende=None):
        super().__init__()
        self.width, self.height = breite, hoehe
        self.titel, self.untertitel, self.legende = titel, untertitel, legende or []

    def _kopf(self, c) -> float:
        """Titel und Legende zeichnen; gibt die Oberkante der Zeichenfläche zurück."""
        y = self.height - 11
        c.setFont(R("S"), 10.5)
        c.setFillColor(TINTE)
        c.drawString(0, y, self.titel)
        if self.untertitel:
            c.setFont(R(), 8)
            c.setFillColor(GEDAEMPFT)
            c.drawString(c.stringWidth(self.titel, R("S"), 10.5) + 6, y, self.untertitel)
        y -= 16
        x = 0
        c.setFont(R(), 8)
        for name, farbe in self.legende:
            c.setFillColor(farbe)
            c.roundRect(x, y - 1, 7, 7, 1.5, stroke=0, fill=1)
            c.setFillColor(TEXT)
            c.drawString(x + 10, y, name)
            x += 10 + c.stringWidth(name, R(), 8) + 14
        return y - (10 if self.legende else -6)

    def _achse_y(self, c, x0, y0, x1, y1, werte, einheit=""):
        c.setFont(R(), 7.5)
        oben = werte[-1] or 1
        for v in werte:
            y = y0 + (y1 - y0) * v / oben
            c.setStrokeColor(GITTER if v else LINIE)
            c.setLineWidth(0.5 if v else 0.8)
            c.line(x0, y, x1, y)
            c.setFillColor(GEDAEMPFT)
            c.drawRightString(x0 - 4, y - 2.5, tausender(v) + einheit)


class StapelBalken(_Diagramm):
    """Gestapelte Balken je Alter; optional senkrechte Markierung (z. B. Vermögen aufgebraucht)."""

    def __init__(self, breite, hoehe, titel, alter, serien, marke=None, marke_text="", untertitel=""):
        super().__init__(breite, hoehe, titel, untertitel, [(n, f) for n, f, _ in serien])
        self.alter, self.serien, self.marke, self.marke_text = alter, serien, marke, marke_text

    def draw(self):
        c = self.canv
        oben = self._kopf(c) - 8
        x0, y0, x1 = 44, 16, self.width - 4
        summen = [sum(s[2][i] for s in self.serien) for i in range(len(self.alter))]
        werte = schritte(max(summen + [1]) * 1.04)
        self._achse_y(c, x0, y0, x1, oben, werte)
        n = max(1, len(self.alter))
        slot = (x1 - x0) / n
        breite_b = slot * 0.74
        skala = (oben - y0) / (werte[-1] or 1)
        for i, a in enumerate(self.alter):
            x = x0 + i * slot + (slot - breite_b) / 2
            y = y0
            for _, farbe, vals in self.serien:
                h = max(0.0, vals[i]) * skala
                if h <= 0:
                    continue
                c.setFillColor(farbe)
                c.setStrokeColor(white)
                c.setLineWidth(0.4)
                c.rect(x, y, breite_b, h, stroke=1, fill=1)
                y += h
            if a % 5 == 0:
                c.setFont(R(), 7.5)
                c.setFillColor(GEDAEMPFT)
                c.drawCentredString(x + breite_b / 2, y0 - 11, str(a))
        if self.marke is not None and self.alter and self.alter[0] < self.marke <= self.alter[-1]:
            i = self.alter.index(self.marke) if self.marke in self.alter else None
            if i is not None:
                xm = x0 + i * slot
                c.setStrokeColor(GEDAEMPFT)
                c.setLineWidth(0.7)
                c.setDash(2, 2)
                c.line(xm, y0, xm, oben + 2)
                c.setDash()
                c.setFont(R(), 7.5)
                c.setFillColor(GEDAEMPFT)
                rechts = i < n / 2
                (c.drawString if rechts else c.drawRightString)(xm + (4 if rechts else -4), oben - 6, self.marke_text)


class VergleichBalken(_Diagramm):
    """Zwei gestapelte Anteile je Planungsalter, Summe über dem Balken, gewählter Wert hervorgehoben."""

    def __init__(self, breite, hoehe, titel, namen, unten, oben_w, farben, legende, gewaehlt=None, untertitel=""):
        super().__init__(breite, hoehe, titel, untertitel, legende)
        self.namen, self.unten, self.oben_w, self.farben, self.gewaehlt = namen, unten, oben_w, farben, gewaehlt

    def draw(self):
        c = self.canv
        oben = self._kopf(c) - 14
        x0, y0, x1 = 44, 26, self.width - 4
        summen = [a + b for a, b in zip(self.unten, self.oben_w)]
        werte = schritte(max(summen + [1]) * 1.02)
        self._achse_y(c, x0, y0, x1, oben, werte)
        n = max(1, len(self.namen))
        slot = (x1 - x0) / n
        bb = min(46, slot * 0.58)
        skala = (oben - y0) / (werte[-1] or 1)
        for i, name in enumerate(self.namen):
            x = x0 + i * slot + (slot - bb) / 2
            h1, h2 = self.unten[i] * skala, self.oben_w[i] * skala
            c.setStrokeColor(white)
            c.setLineWidth(0.6)
            c.setFillColor(self.farben[0])
            c.rect(x, y0, bb, h1, stroke=0, fill=1)
            c.setFillColor(self.farben[1])
            c.rect(x, y0 + h1, bb, h2, stroke=1, fill=1)
            fett = i == self.gewaehlt
            c.setFont(R("S" if fett else "M"), 8.5)
            c.setFillColor(TINTE if fett else TEXT)
            c.drawCentredString(x + bb / 2, y0 + h1 + h2 + 4, tausender(summen[i]) + " €")
            c.setFont(R("S" if fett else "R"), 8)
            c.setFillColor(TEXT if fett else GEDAEMPFT)
            c.drawCentredString(x + bb / 2, y0 - 11, name)
            if fett:
                c.setFont(R(), 7)
                c.setFillColor(MESSING)
                c.drawCentredString(x + bb / 2, y0 - 20, "gewählt")


class StapelFlaeche(_Diagramm):
    """Gestapelte Flächen je Alter (Vermögen), optional Markierung beim Rentenbeginn."""

    def __init__(self, breite, hoehe, titel, alter, serien, marke=None, marke_text="", untertitel=""):
        super().__init__(breite, hoehe, titel, untertitel, [(n, f) for n, f, _ in serien])
        self.alter, self.serien, self.marke, self.marke_text = alter, serien, marke, marke_text

    def draw(self):
        c = self.canv
        oben = self._kopf(c) - 8
        x0, y0, x1 = 52, 16, self.width - 4
        if len(self.alter) < 2:
            return
        summen = [sum(s[2][i] for s in self.serien) for i in range(len(self.alter))]
        werte = schritte(max(summen + [1]) * 1.04)
        self._achse_y(c, x0, y0, x1, oben, werte)
        a0, a1 = self.alter[0], self.alter[-1]
        def px(a):
            return x0 + (x1 - x0) * (a - a0) / ((a1 - a0) or 1)
        skala = (oben - y0) / (werte[-1] or 1)
        basis = [0.0] * len(self.alter)
        for _, farbe, vals in self.serien:
            neu = [b + max(0.0, v) for b, v in zip(basis, vals)]
            if max(vals + [0]) <= 0:
                continue
            p = c.beginPath()
            p.moveTo(px(self.alter[0]), y0 + basis[0] * skala)
            for a, v in zip(self.alter, neu):
                p.lineTo(px(a), y0 + v * skala)
            for a, v in zip(reversed(self.alter), reversed(basis)):
                p.lineTo(px(a), y0 + v * skala)
            p.close()
            c.setFillColor(farbe)
            c.setFillAlpha(0.78)
            c.setStrokeColor(white)
            c.setLineWidth(0.6)
            c.drawPath(p, stroke=1, fill=1)
            c.setFillAlpha(1)
            basis = neu
        c.setFont(R(), 7.5)
        c.setFillColor(GEDAEMPFT)
        for a in self.alter:
            if a % 10 == 0:
                c.drawCentredString(px(a), y0 - 11, str(a))
        if self.marke is not None and a0 < self.marke < a1:
            xm = px(self.marke)
            c.setStrokeColor(GEDAEMPFT)
            c.setLineWidth(0.7)
            c.setDash(2, 2)
            c.line(xm, y0, xm, oben + 2)
            c.setDash()
            c.drawString(xm + 4, oben - 6, self.marke_text)


class Kacheln(Flowable):
    """Kennzahlen nebeneinander: Bezeichnung, großer Wert, Hinweis (bis drei Zeilen)."""

    def __init__(self, breite, kacheln, hoehe=72):
        super().__init__()
        self.width, self.height, self.kacheln = breite, hoehe, kacheln

    @staticmethod
    def _zeilen(c, text, font, groesse, breite):
        zeilen, zeile = [], ""
        for wort in str(text).split():
            probe = (zeile + " " + wort).strip()
            if c.stringWidth(probe, font, groesse) > breite and zeile:
                zeilen.append(zeile)
                zeile = wort
            else:
                zeile = probe
        return zeilen + ([zeile] if zeile else [])

    def draw(self):
        c = self.canv
        n = len(self.kacheln)
        luecke = 6
        b = (self.width - luecke * (n - 1)) / n
        innen = b - 16
        # Eine Größe für alle Titel und alle Werte, damit die Reihe ruhig wirkt
        gt = 7.8
        while gt > 6.2 and any(c.stringWidth(t, R(), gt) > innen for t, _, _ in self.kacheln):
            gt -= 0.2
        gw = 17.0
        while gw > 11 and any(c.stringWidth(w, R("S"), gw) > innen for _, w, _ in self.kacheln):
            gw -= 0.5
        for i, (titel, wert, hinweis) in enumerate(self.kacheln):
            x = i * (b + luecke)
            c.setFillColor(FLAECHE)
            c.roundRect(x, 0, b, self.height, 5, stroke=0, fill=1)
            c.setFillColor(GEDAEMPFT)
            c.setFont(R(), gt)
            c.drawString(x + 8, self.height - 15, titel)
            c.setFillColor(TINTE)
            c.setFont(R("S"), gw)
            c.drawString(x + 8, self.height - 36, wert)
            c.setFillColor(GEDAEMPFT)
            c.setFont(R(), 7.2)
            zeilen = self._zeilen(c, hinweis, R(), 7.2, innen)[:3]
            y = self.height - 48
            for z in zeilen:
                c.drawString(x + 8, y, z)
                y -= 8.6


# ----------------------------------------------------------------------------
# Seitenrahmen mit „Seite x von y“
# ----------------------------------------------------------------------------
class _Leinwand(rl_canvas.Canvas):
    fuss = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._seiten = []

    def showPage(self):
        self._seiten.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        gesamt = len(self._seiten)
        for zustand in self._seiten:
            self.__dict__.update(zustand)
            self.setFont(R(), 7.5)
            self.setFillColor(GEDAEMPFT)
            self.setStrokeColor(LINIE)
            self.setLineWidth(0.5)
            self.line(RAND_L, RAND_U - 16, A4[0] - RAND_R, RAND_U - 16)
            self.drawString(RAND_L, RAND_U - 28, self.fuss)
            self.drawRightString(A4[0] - RAND_R, RAND_U - 28, f"Seite {self._pageNumber} von {gesamt}")
            super().showPage()
        super().save()


# ----------------------------------------------------------------------------
# Bericht
# ----------------------------------------------------------------------------
def _stile() -> dict:
    return {
        "titel": ParagraphStyle("titel", fontName=R("B"), fontSize=25, leading=29, textColor=TINTE),
        "unter": ParagraphStyle("unter", fontName=R(), fontSize=10, leading=14, textColor=GEDAEMPFT),
        "text": ParagraphStyle("text", fontName=R(), fontSize=9.5, leading=14, textColor=TEXT, alignment=TA_LEFT),
        "h2": ParagraphStyle("h2", fontName=R("S"), fontSize=12.5, leading=16, textColor=TINTE, spaceBefore=4,
                             spaceAfter=6),
        "klein": ParagraphStyle("klein", fontName=R(), fontSize=7.8, leading=11, textColor=GEDAEMPFT),
        "zelle": ParagraphStyle("zelle", fontName=R(), fontSize=8.6, leading=11, textColor=TEXT),
        "zelle_fett": ParagraphStyle("zelle_fett", fontName=R("M"), fontSize=8.6, leading=11, textColor=TEXT),
        "zelle_unter": ParagraphStyle("zelle_unter", fontName=R(), fontSize=7.6, leading=9.5, textColor=GEDAEMPFT),
    }


def _tabelle(kopf: list, zeilen: list, breiten: list, rechts: set, s: dict) -> Table:
    """Schlichte Tabelle: Kopf klein und gedämpft, Haarlinien zwischen den Zeilen, Zahlen rechtsbündig."""
    def stil(name, r):
        basis = s[name]
        return ParagraphStyle(f"{name}_r", parent=basis, alignment=2) if r else basis

    def zelle(x, j):
        r = j in rechts
        if isinstance(x, (tuple, list)):  # (Text, Unterzeile)
            teile = [Paragraph(x[0], stil("zelle_fett", r))]
            if len(x) > 1 and x[1] and x[1] != x[0]:
                teile.append(Paragraph(x[1], stil("zelle_unter", r)))
            return teile
        return Paragraph(str(x), stil("zelle_fett" if j == 0 else "zelle", r))
    daten = [[Paragraph(k, stil("zelle_unter", j in rechts)) for j, k in enumerate(kopf)]]
    daten += [[zelle(x, j) for j, x in enumerate(z)] for z in zeilen]
    t = Table(daten, colWidths=breiten, repeatRows=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINIE),
                           ("LINEBELOW", (0, 1), (-1, -2), 0.4, GITTER),
                           ("TOPPADDING", (0, 0), (-1, -1), 4.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _farbe(f):
    return HexColor(f) if isinstance(f, str) else f


def pdf_erstellen(b: dict) -> bytes:
    """b: titel_name, stand, art_text, kpis, zusammenfassung, einkommen, vergleich, vermoegen, quellen,
    spielraum_kopf, spielraum, spielraum_fuss, annahmen, methode, fuss (siehe seiten/rente.py); Farben als
    Hex-Text. Gibt die PDF-Datei als Bytes zurück."""
    _schriften()
    for teil in ("einkommen", "vermoegen"):
        b[teil]["serien"] = [(n, _farbe(f), list(w)) for n, f, w in b[teil]["serien"]]
    b["vergleich"]["farben"] = [_farbe(f) for f in b["vergleich"]["farben"]]
    b["vergleich"]["legende"] = [(n, _farbe(f)) for n, f in b["vergleich"]["legende"]]
    s = _stile()
    puffer = io.BytesIO()
    doc = BaseDocTemplate(puffer, pagesize=A4, leftMargin=RAND_L, rightMargin=RAND_R, topMargin=RAND_O,
                          bottomMargin=RAND_U, title="Rentenübersicht", author="Finanzterminal",
                          subject="Voraussichtliches Einkommen im Ruhestand")
    rahmen = Frame(RAND_L, RAND_U, BREITE, A4[1] - RAND_O - RAND_U, leftPadding=0, rightPadding=0, topPadding=0,
                   bottomPadding=0, id="inhalt")
    doc.addPageTemplates([PageTemplate(id="seite", frames=[rahmen])])
    teile = []

    # Kopf
    kopf = Table([[Paragraph('<font name="Fira-S" color="#A07A3C">Finanzterminal</font>', s["klein"]),
                   Paragraph(f'Stand {b["stand"]}', ParagraphStyle("r", parent=s["klein"], alignment=2))]],
                 colWidths=[BREITE / 2, BREITE / 2])
    kopf.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    teile += [kopf, Spacer(1, 14)]
    titel = "Rentenübersicht" + (f" für {b['titel_name']}" if b.get("titel_name") else "")
    teile += [Paragraph(titel, s["titel"]), Spacer(1, 4),
              Paragraph(f"Voraussichtliches monatliches Einkommen im Ruhestand, {b['art_text']}.", s["unter"]),
              Spacer(1, 14), Kacheln(BREITE, b["kpis"]), Spacer(1, 12),
              Paragraph(b["zusammenfassung"], s["text"]), Spacer(1, 14)]

    e = b["einkommen"]
    teile.append(StapelBalken(BREITE, 232, "Monatliches Einkommen nach Alter", e["alter"], e["serien"],
                              marke=e.get("marke"), marke_text=e.get("marke_text", ""),
                              untertitel=f"Euro pro Monat, {b['art_text']}"))
    teile.append(Spacer(1, 16))
    v = b["vergleich"]
    teile.append(VergleichBalken(BREITE, 196, v["titel"], v["namen"], v["laufend"], v["vermoegen"],
                                 v["farben"], v["legende"], v.get("gewaehlt"),
                                 untertitel="je nachdem, bis zu welchem Alter das Vermögen reichen soll"))

    # Seite 2: Vermögen, Quellen, Spielraum, Annahmen
    w = b["vermoegen"]
    teile.append(Spacer(1, 18))
    teile.append(StapelFlaeche(BREITE, 166, "Vermögen im Zeitverlauf", w["alter"], w["serien"], marke=w.get("marke"),
                               marke_text=w.get("marke_text", ""), untertitel=w.get("untertitel", "")))
    if w.get("hinweis"):
        teile += [Spacer(1, 4), Paragraph(w["hinweis"], s["klein"])]
    teile.append(Spacer(1, 12))
    teile.append(KeepTogether([
        Paragraph("Alle Quellen im Überblick", s["h2"]),
        _tabelle(["Quelle", "Beginn", "Dauer", "Kapital bei Beginn", "Monatlich zu Beginn", "Hinweis"],
                 b["quellen"], [BREITE * f for f in (0.26, 0.08, 0.11, 0.15, 0.15, 0.25)], {3, 4}, s)]))
    teile.append(Spacer(1, 10))
    teile.append(KeepTogether([
        Paragraph("Wenn die Renditen anders kommen", s["h2"]),
        _tabelle(b["spielraum_kopf"], b["spielraum"], [BREITE * f for f in (0.34, 0.22, 0.22, 0.22)], {1, 2, 3},
                 s),
        Spacer(1, 4), Paragraph(b["spielraum_fuss"], s["klein"])]))
    teile.append(Spacer(1, 8))
    paare = list(b["annahmen"])
    halb = (len(paare) + 1) // 2
    zeilen = []
    for i in range(halb):
        links = paare[i]
        rechts_p = paare[i + halb] if i + halb < len(paare) else ("", "")
        zeilen.append([Paragraph(links[0], s["zelle_unter"]), Paragraph(links[1], s["zelle"]),
                       Paragraph(rechts_p[0], s["zelle_unter"]), Paragraph(rechts_p[1], s["zelle"])])
    annahmen = Table(zeilen, colWidths=[BREITE * f for f in (0.2, 0.3, 0.2, 0.3)])
    annahmen.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                                  ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                                  ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                  ("LINEBELOW", (0, 0), (-1, -2), 0.4, GITTER)]))
    methode = " ".join(b["methode"])
    block = [Paragraph("Annahmen und Rechenweg", s["h2"]), annahmen]
    if b.get("renditen"):  # Renditen direkt bei den übrigen Annahmen, damit alles auf einen Blick zu sehen ist
        block += [Spacer(1, 10), Paragraph("Renditeannahmen", ParagraphStyle("h3", parent=s["h2"], fontSize=10.5,
                                                                            leading=13, spaceBefore=0)),
                  _tabelle(["Quelle", "Rendite bis Beginn (p. a.)", "Danach"], b["renditen"],
                           [BREITE * f for f in (0.4, 0.22, 0.38)], {1}, s),
                  Spacer(1, 4),
                  Paragraph("Renditen pro Jahr nach Kosten, vor Steuern. „Verrentet“: Das Kapital wird zu Beginn "
                            "zur lebenslangen Rente, eine Rendite danach spielt dann keine Rolle.", s["klein"])]
    teile.append(KeepTogether(block))
    teile += [Spacer(1, 10), Paragraph(methode, s["klein"])]

    class Leinwand(_Leinwand):
        fuss = b.get("fuss", "")

    doc.build(teile, canvasmaker=Leinwand)
    return puffer.getvalue()
