"""Gestaltung der Oberfläche: Farben, Schrift, CSS und HTML-Bausteine.

Die Bausteine sind reine Funktionen, die HTML-Text liefern – so lassen sie sich ohne Streamlit testen.
Leitidee: das Deckblatt einer Aktienanalyse. Oben steht das Urteil, darunter eine Skala, die Kurs, fairen Wert
und Kaufgrenze in ein Verhältnis setzt. Alles Weitere ist ruhig und dient dem Nachvollziehen.
"""
from __future__ import annotations

import html
import math
from typing import Optional

# ----------------------------------------------------------------------------
# Farben und Schrift
# ----------------------------------------------------------------------------
FARBEN = {
    "ink": "#14284B",         # Überschriften, Kurs-Markierung, Hauptfarbe
    "text": "#1E2633",
    "muted": "#5D6878",
    "rule": "#D5DBE3",
    "paper": "#F5F6F8",
    "brass": "#A07A3C",       # fairer Wert
    "gruen": "#1E7A4C",
    "gelb": "#9A6200",
    "rot": "#B42318",
    "methode": "#3B5B8F",     # gewichtete Methoden im Diagramm
    "methode_aus": "#CCD3DC", # nicht gewichtete Methoden
    "gitter": "#E3E7ED",
}
SCHRIFT = "Archivo, 'Source Sans Pro', system-ui, sans-serif"
SCHRIFT_URL = "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900&display=swap"

BEISPIELE = {
    "AAPL": "Apple",
    "SIE.DE": "Siemens",
    "NOVO-B.CO": "Novo Nordisk",
    "KO": "Coca-Cola",
    "DTE.DE": "Deutsche Telekom",
    "ALV.DE": "Allianz",
    "8001.T": "Itochu",
}

# Urteilsstufe → (Farbklasse, Zeichen). Das Zeichen sorgt dafür, dass das Urteil nicht nur über die Farbe lesbar ist.
STUFEN = {2: ("gruen", "▲"), 1: ("gruen", "▲"), 0: ("gelb", "●"), -1: ("rot", "▼"), -2: ("rot", "▼")}


# ----------------------------------------------------------------------------
# Zahlenformate (deutsche Schreibweise)
# ----------------------------------------------------------------------------
def _leer(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def zahl(x, d: int = 2) -> str:
    if _leer(x):
        return "–"
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def geld(x, w: str, d: int = 2) -> str:
    return "–" if _leer(x) else f"{zahl(x, d)} {w}"


def pct(x, d: int = 1) -> str:
    return "–" if _leer(x) else f"{zahl(x * 100, d)} %"


def vz_pct(x, d: int = 1) -> str:
    """Prozent mit Vorzeichen und echtem Minuszeichen, z. B. „+12,3 %“ oder „−52,6 %“."""
    if _leer(x):
        return "–"
    return ("+" if x >= 0 else "−") + pct(abs(x), d)


def kurz(x) -> str:
    """Kursähnliche Werte: ab 1.000 ohne Nachkommastellen, damit große Kurse (z. B. in JPY) in die Kacheln passen."""
    if _leer(x):
        return "–"
    return zahl(x, 0 if abs(x) >= 1000 else 2)


esc = html.escape


# ----------------------------------------------------------------------------
# CSS
# ----------------------------------------------------------------------------
CSS = """<style>
@import url('""" + SCHRIFT_URL + """');
:root{--ab-ink:#14284B;--ab-text:#1E2633;--ab-muted:#5D6878;--ab-rule:#D5DBE3;--ab-soft:#EDF0F4;
--ab-surface:#FFFFFF;--ab-brass:#A07A3C;--ab-brass-tint:rgba(160,122,60,.26);--ab-gruen:#1E7A4C;--ab-gruen-tint:#E2F1E8;
--ab-gelb:#9A6200;--ab-gelb-tint:#FBF0DA;--ab-rot:#B42318;--ab-rot-tint:#FBE8E6;--ab-methode:#3B5B8F;--ab-slate:#A3AEBD}
.block-container,[data-testid="stMainBlockContainer"]{max-width:1200px;padding-top:1.6rem;padding-bottom:3rem}
[data-testid="stHeader"]{background:transparent}
.ab,.ab *{font-family:'Archivo',system-ui,sans-serif;box-sizing:border-box}
.ab{color:var(--ab-text);font-variant-numeric:tabular-nums;line-height:1.45}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;color:var(--ab-ink);font-stretch:90%}
[data-testid="stForm"]{padding:0;border:0}
[data-testid="stFormSubmitButton"] button{width:100%;min-height:2.6rem;font-weight:650}
.stTabs [data-baseweb="tab-list"]{gap:1.75rem;border-bottom:1px solid var(--ab-rule)}
.stTabs [data-baseweb="tab"]{padding:.7rem 0 .6rem;background:transparent}
.stTabs [data-baseweb="tab"] p{font-size:.98rem;font-weight:600}
.stTabs [data-baseweb="tab-panel"]{padding-top:1.4rem}

/* Wortmarke in der Suchzeile */
.ab-marke{display:flex;flex-direction:column;padding-bottom:.2rem}
.ab-marke .a{font-stretch:78%;font-weight:800;font-size:1.35rem;line-height:1.05;color:var(--ab-ink);letter-spacing:-.005em}
.ab-marke .b{font-size:.8rem;color:var(--ab-muted)}

/* Kopf der Bewertung */
.ab-kopf{display:grid;grid-template-columns:minmax(0,1fr) minmax(250px,330px);gap:2.2rem;align-items:end;
padding:1.8rem 0 1.5rem;margin-top:.6rem;border-top:1px solid var(--ab-rule)}
.ab-name{font-stretch:76%;font-weight:780;font-size:clamp(2.2rem,4.6vw,3.6rem);line-height:.98;color:var(--ab-ink);
letter-spacing:-.012em;margin:0 0 1rem}
.ab-meta{display:flex;flex-wrap:wrap;gap:.5rem 1.8rem}
.ab-meta>div{display:flex;flex-direction:column;min-width:0}
.ab-meta .dt{font-size:.76rem;color:var(--ab-muted)}
.ab-meta .dd{font-size:.95rem;font-weight:600;color:var(--ab-text)}
.ab-urteil{border-left:4px solid var(--c);background:var(--t);padding:1rem 1.25rem 1.05rem;border-radius:0 8px 8px 0}
.ab-urteil .k{display:flex;gap:.5rem;align-items:baseline;font-stretch:80%;font-weight:800;font-size:1.5rem;line-height:1.1;color:var(--c)}
.ab-urteil .k span:first-child{font-size:1rem}
.ab-urteil .z{font-stretch:82%;font-weight:720;font-size:2.7rem;line-height:1;color:var(--ab-text);margin-top:.7rem}
.ab-urteil .l{font-size:.8rem;color:var(--ab-muted);margin-top:.2rem}
.ab-urteil .s{font-size:.86rem;color:var(--ab-text);margin-top:.55rem}
.ab-gruen{--c:var(--ab-gruen);--t:var(--ab-gruen-tint)}
.ab-gelb{--c:var(--ab-gelb);--t:var(--ab-gelb-tint)}
.ab-rot{--c:var(--ab-rot);--t:var(--ab-rot-tint)}

/* Kennzahlen-Leiste */
.ab-zahlen{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:.2rem 0 0}
.ab-zahlen>div{padding:.1rem 1.2rem;border-left:1px solid var(--ab-rule);min-width:0}
.ab-zahlen>div:first-child{padding-left:0;border-left:0}
.ab-zahlen .l{display:flex;align-items:center;gap:.45rem;font-size:.82rem;color:var(--ab-muted)}
.ab-zahlen .w{font-stretch:86%;font-weight:680;font-size:1.7rem;line-height:1.2;color:var(--ab-ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ab-zahlen .w small{font-size:.85rem;font-weight:500;color:var(--ab-muted);margin-left:.3rem;font-stretch:100%}
.ab-zahlen .h{font-size:.78rem;color:var(--ab-muted)}
.ab-m{display:inline-block;flex:none}
.ab-m-kurs{width:3px;height:13px;background:var(--ab-ink)}
.ab-m-fv{width:9px;height:9px;background:var(--ab-brass);transform:rotate(45deg)}
.ab-m-kauf{width:12px;height:10px;background:var(--ab-gruen-tint);border-right:2px solid var(--ab-gruen)}
.ab-m-fair{width:16px;height:10px;background:var(--ab-brass-tint)}

/* Skala: Kurs, fairer Wert und Kaufgrenze auf einer Achse ab null */
.ab-skala{position:relative;height:22px;margin:2.6rem 0 2.4rem}
.ab-skala .bahn{position:absolute;inset:0;background:var(--ab-soft);border-radius:3px}
.ab-skala .kauf{position:absolute;top:0;bottom:0;left:0;background:var(--ab-gruen-tint);border-right:2px solid var(--ab-gruen);border-radius:3px 0 0 3px}
.ab-skala .fair{position:absolute;top:0;bottom:0;background:var(--ab-brass-tint)}
.ab-skala .fv{position:absolute;top:-7px;bottom:-7px;width:3px;margin-left:-1.5px;background:var(--ab-brass)}
.ab-skala .kurs{position:absolute;top:-13px;bottom:-13px;width:2px;margin-left:-1px;background:var(--ab-ink)}
.ab-skala span{position:absolute;white-space:nowrap;font-size:.82rem;font-weight:680;transform:translateX(-50%)}
.ab-skala .kurs span{bottom:100%;padding-bottom:3px;color:var(--ab-ink)}
.ab-skala .fv span{top:100%;padding-top:3px;color:var(--ab-brass)}
.ab-skala span.links{transform:translateX(-4px)}
.ab-skala span.rechts{transform:translateX(calc(-100% + 4px))}

/* Zwei Felder unter dem Kopf */
.ab-zwei{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:1.25rem;margin:0 0 2.2rem}
.ab-feld{background:var(--ab-surface);border:1px solid var(--ab-rule);border-radius:8px;padding:1.15rem 1.3rem 1.2rem}
.ab-feld .t{font-stretch:82%;font-weight:760;font-size:1.25rem;color:var(--ab-ink);line-height:1.2}
.ab-feld .u{font-size:.85rem;color:var(--ab-muted);margin:.25rem 0 .9rem;max-width:62ch}
.ab-feld .p{font-size:.92rem;margin:.1rem 0 .9rem;max-width:62ch}
.ab-zeile{display:grid;grid-template-columns:minmax(0,10.5rem) minmax(0,1fr) 3.2rem 6.6rem;gap:.8rem;align-items:center;
padding:.5rem 0;border-top:1px solid var(--ab-soft)}
.ab-zeilen>.ab-zeile:first-child{border-top:0}
.ab-zeile .n{font-size:.9rem;font-weight:620;min-width:0}
.ab-zeile .b{height:8px;background:var(--ab-soft);border-radius:4px;overflow:hidden}
.ab-zeile .b i{display:block;height:100%;background:var(--ab-ink);border-radius:4px}
.ab-zeile .g{text-align:right;font-weight:680;font-size:.9rem}
.ab-zeile .v{text-align:right;font-size:.9rem;white-space:nowrap}
.ab-zeile .x{grid-column:1/-1;font-size:.78rem;color:var(--ab-muted);margin-top:-.25rem}
.ab-zeile.aus .n,.ab-zeile.aus .g,.ab-zeile.aus .v{color:var(--ab-muted);font-weight:500}
.ab-vgl{display:grid;grid-template-columns:minmax(0,11rem) minmax(0,1fr) 4.2rem;gap:.8rem;align-items:center;padding:.38rem 0}
.ab-vgl .n{font-size:.88rem}
.ab-vgl .b{height:10px;background:var(--ab-soft);border-radius:4px;overflow:hidden}
.ab-vgl .b i{display:block;height:100%;background:var(--ab-slate);border-radius:4px}
.ab-vgl.hl .n,.ab-vgl.hl .w{font-weight:700;color:var(--ab-ink)}
.ab-vgl.hl .b i{background:var(--ab-ink)}
.ab-vgl .w{text-align:right;font-size:.92rem;white-space:nowrap}
.ab-rendite{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin-top:1rem;padding-top:.9rem;border-top:1px solid var(--ab-soft)}
.ab-rendite .l{font-size:.8rem;color:var(--ab-muted)}
.ab-rendite .w{font-stretch:86%;font-weight:700;font-size:1.45rem;color:var(--ab-ink)}
.ab-status{grid-column:1/-1;font-size:.84rem;font-weight:620;color:var(--c)}

/* Startseite */
.ab-start{padding:3.2rem 0 1.4rem;margin-top:.6rem;border-top:1px solid var(--ab-rule)}
.ab-start .h{font-stretch:72%;font-weight:800;font-size:clamp(2.6rem,6.2vw,4.9rem);line-height:.95;color:var(--ab-ink);letter-spacing:-.015em;max-width:15ch}
.ab-start .p{font-size:1.08rem;max-width:58ch;margin-top:1.2rem;color:var(--ab-text)}
.ab-start .q{font-size:.85rem;color:var(--ab-muted);margin-top:1.6rem}
.ab-schritte{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1.6rem;margin:2.4rem 0 1rem;padding-top:1.4rem;border-top:1px solid var(--ab-rule)}
.ab-schritte .nr{font-stretch:75%;font-weight:800;font-size:1.6rem;color:var(--ab-brass);line-height:1}
.ab-schritte .t{font-weight:700;font-size:1rem;color:var(--ab-ink);margin:.45rem 0 .25rem}
.ab-schritte .x{font-size:.88rem;color:var(--ab-muted);max-width:34ch}
.ab-fuss{font-size:.78rem;color:var(--ab-muted);margin-top:2.6rem;padding-top:1rem;border-top:1px solid var(--ab-rule);max-width:80ch}
.ab-liste{margin:0 0 1.4rem;max-width:80ch}
.ab-liste>div{padding:.5rem 0 .5rem 1rem;border-left:2px solid var(--ab-rule);margin-bottom:.4rem;font-size:.95rem}

@media (max-width:860px){
.ab-kopf{grid-template-columns:1fr;gap:1.2rem}
.ab-zwei{grid-template-columns:1fr}
.ab-schritte{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:640px){
.ab-zahlen{grid-template-columns:repeat(2,minmax(0,1fr));row-gap:1rem}
.ab-zahlen>div:nth-child(3){padding-left:0;border-left:0}
.ab-zeile{grid-template-columns:minmax(0,1fr) 3rem 6rem}
.ab-zeile .b{grid-column:1/-1;order:5}
.ab-vgl{grid-template-columns:minmax(0,1fr) 4rem}
.ab-vgl .b{grid-column:1/-1;order:5}
.ab-schritte{grid-template-columns:1fr}
}
</style>"""


# ----------------------------------------------------------------------------
# Statische Bausteine
# ----------------------------------------------------------------------------
MARKE = ('<div class="ab ab-marke"><span class="a">Aktienbewertung</span>'
         '<span class="b">Fairer Wert je Aktie</span></div>')

START = ('<div class="ab ab-start"><div class="h">Was ist die Aktie wirklich wert?</div>'
         '<div class="p">Gib oben einen Ticker ein und drück Enter. Das Tool lädt Kurs und Abschlüsse, wählt die '
         'Bewertungsmethoden, die zum Unternehmen passen, und zeigt dir, ob der Kurs über oder unter dem fairen '
         'Wert liegt.</div><div class="q">Oder probier eines dieser Unternehmen aus:</div></div>')

SCHRITTE = ('<div class="ab ab-schritte">'
            '<div><div class="nr">1</div><div class="t">Daten laden</div><div class="x">Kurs, GuV, Bilanz und '
            'Kapitalflussrechnung der letzten zwölf Monate von Yahoo Finance.</div></div>'
            '<div><div class="nr">2</div><div class="t">Typ erkennen</div><div class="x">Wachstumswert, '
            'Dividendenwert, Bank oder Pharma: Der Typ bestimmt, welche Methoden zählen.</div></div>'
            '<div><div class="nr">3</div><div class="t">Annahmen ableiten</div><div class="x">Wachstum, Margen und '
            'Kapitalkosten aus Historie und Analystenkonsens. Alles lässt sich ändern.</div></div>'
            '<div><div class="nr">4</div><div class="t">Urteil bilden</div><div class="x">Gewichteter fairer Wert, '
            'Kaufgrenze mit Sicherheitsmarge und der Reverse DCF als Gegenprobe.</div></div></div>')

FUSS = ('<div class="ab ab-fuss">Daten: Yahoo Finance über yfinance, inoffiziell und ohne Gewähr. Das Ergebnis ist '
        'eine modellbasierte Einschätzung und keine Anlageberatung. Ob du kaufst, hältst oder verkaufst, hängt '
        'zusätzlich von deinem Depot, deinem Anlagehorizont und deiner Einschätzung der Annahmen ab.</div>')


# ----------------------------------------------------------------------------
# Kopf: Name, Eckdaten, Urteil, Kennzahlen, Skala
# ----------------------------------------------------------------------------
def _meta_html(f) -> str:
    boersenwert = None
    if getattr(f, "marktkap", None):
        boersenwert = f"{zahl(f.marktkap * f.fx / 1000, 1)} Mrd. {f.waehrung}"
    basis = "Letzte 12 Monate" if str(f.basis).startswith("LTM") else f.basis
    eintraege = [("Ticker", f.ticker), ("Branche", f.branche or f.sektor), ("Land", f.land),
                 ("Börsenwert", boersenwert), ("Datenbasis", basis), ("Bilanzstichtag", _datum(f.stichtag))]
    return "".join(f'<div><span class="dt">{esc(a)}</span><span class="dd">{esc(str(b))}</span></div>'
                   for a, b in eintraege if b)


def _datum(iso: str) -> Optional[str]:
    if not iso or len(iso) < 10:
        return iso or None
    j, m, t = iso[:10].split("-")
    return f"{t}.{m}.{j}"


def urteil_html(e) -> str:
    farbe, zeichen = STUFEN.get(e.urteil_stufe, ("gelb", "●"))
    kopf, _, zusatz = e.urteil.partition(" – ")
    teile = [f'<div class="ab-urteil ab-{farbe}"><div class="k"><span aria-hidden="true">{zeichen}</span>'
             f'<span>{esc(kopf)}</span></div>']
    if e.upside is not None:
        teile.append(f'<div class="z">{vz_pct(e.upside)}</div><div class="l">Potenzial bis zum fairen Wert</div>')
    if zusatz:
        teile.append(f'<div class="s">{esc(zusatz)}.</div>')
    teile.append("</div>")
    return "".join(teile)


def _feld(label: str, wert: str, w: str = "", hinweis: str = "", marke: str = "") -> str:
    m = f'<i class="ab-m ab-m-{marke}" aria-hidden="true"></i>' if marke else ""
    einheit = f"<small>{esc(w)}</small>" if w and wert != "–" else ""
    h = f'<div class="h">{esc(hinweis)}</div>' if hinweis else ""
    return f'<div><div class="l">{m}{esc(label)}</div><div class="w">{wert}{einheit}</div>{h}</div>'


def zahlen_html(f, e, sicherheitsmarge: float) -> str:
    w = f.waehrung
    spanne = f"{zahl(e.low, 0)}–{zahl(e.high, 0)}" if e.low and e.high else "–"
    return ('<div class="ab-zahlen">'
            + _feld("Kurs", kurz(f.kurs), w, "aktuell", "kurs")
            + _feld("Fairer Wert", kurz(e.fair_value), w, "gewichtet aus allen Methoden", "fv")
            + _feld("Kaufgrenze", kurz(e.kaufgrenze), w, f"bei {pct(sicherheitsmarge, 0)} Sicherheitsmarge", "kauf")
            + _feld("Spanne fairer Wert", spanne, w, "aus den Sensitivitäten", "fair")
            + "</div>")


def _anker(p: float) -> str:
    return "links" if p < 8 else ("rechts" if p > 92 else "")


def skala_html(kurs: float, fv: Optional[float], low: Optional[float], high: Optional[float],
               kaufgrenze: Optional[float], w: str) -> str:
    """Eine Achse ab null: grüne Kaufzone bis zur Kaufgrenze, Spanne des fairen Werts, fairer Wert und Kurs."""
    if not fv or fv <= 0 or not kurs or kurs <= 0:
        return ""
    werte = [v for v in (kurs, fv, low, high, kaufgrenze) if v is not None and v > 0]
    oben = max(werte) * 1.08

    def pos(v: float) -> float:
        return max(0.0, min(100.0, v / oben * 100))

    label = (f"Skala ab null: Kurs {kurz(kurs)} {w}, fairer Wert {kurz(fv)} {w}"
             + (f", Kaufgrenze {kurz(kaufgrenze)} {w}" if kaufgrenze else ""))
    teile = [f'<div class="ab-skala" role="img" aria-label="{esc(label)}"><div class="bahn"></div>']
    if kaufgrenze and kaufgrenze > 0:
        teile.append(f'<div class="kauf" style="width:{pos(kaufgrenze):.2f}%"></div>')
    if low and high and high > low:
        teile.append(f'<div class="fair" style="left:{pos(low):.2f}%;width:{pos(high) - pos(low):.2f}%"></div>')
    p = pos(fv)
    teile.append(f'<div class="fv" style="left:{p:.2f}%"><span class="{_anker(p)}">Fair {kurz(fv)}</span></div>')
    p = pos(kurs)
    teile.append(f'<div class="kurs" style="left:{p:.2f}%"><span class="{_anker(p)}">Kurs {kurz(kurs)}</span></div>')
    teile.append("</div>")
    return "".join(teile)


def kopf_html(f, e, sicherheitsmarge: float) -> str:
    return ('<div class="ab">'
            f'<div class="ab-kopf"><div><div class="ab-name" role="heading" aria-level="1">{esc(f.name)}</div>'
            f'<div class="ab-meta">{_meta_html(f)}</div></div>{urteil_html(e)}</div>'
            + zahlen_html(f, e, sicherheitsmarge)
            + skala_html(f.kurs, e.fair_value, e.low, e.high, e.kaufgrenze, f.waehrung)
            + "</div>")


# ----------------------------------------------------------------------------
# Methodenmix und Reverse DCF
# ----------------------------------------------------------------------------
def methodenmix_html(e, gewichte_typ: dict, gewichte_eingabe: dict, manuell: bool, w: str) -> str:
    zeilen = []
    for m in sorted(e.methoden, key=lambda m: -m.gewicht):
        aktiv = m.gewicht > 0
        wert = f"{kurz(m.base)} {w}" if m.base is not None and m.base > 0 else "–"
        hinweis = ""
        if not aktiv:
            if m.base is None or m.base <= 0:
                hinweis = m.grund or "Für dieses Unternehmen nicht anwendbar."
            elif gewichte_eingabe.get(m.key, 0) == 0 and gewichte_typ.get(m.key, 0) == 0:
                hinweis = "Passt nicht zu diesem Unternehmenstyp und zählt deshalb nicht."
            else:
                hinweis = "Von dir auf 0 % gesetzt."
        zeilen.append(
            f'<div class="ab-zeile{"" if aktiv else " aus"}"><div class="n">{esc(m.name)}</div>'
            f'<div class="b"><i style="width:{m.gewicht * 100:.1f}%"></i></div>'
            f'<div class="g">{zahl(m.gewicht * 100, 0)} %</div><div class="v">{wert}</div>'
            + (f'<div class="x">{esc(hinweis)}</div>' if hinweis else "") + "</div>")
    untertitel = (f"Gewichtung für <b>{esc(e.typ_name)}</b>{' (von dir gewählt)' if manuell else ''}. "
                  f"{esc(e.typ_grund)} Anpassen kannst du das im Reiter Annahmen.")
    return (f'<div class="ab-feld"><div class="t">Methodenmix</div><div class="u">{untertitel}</div>'
            + '<div class="ab-zeilen">' + "".join(zeilen) + "</div></div>")


def reverse_html(r: dict, f, ke: float, jahre: int, finanz: bool) -> str:
    w = f.waehrung
    kopf = '<div class="ab-feld"><div class="t">Was der Kurs einpreist</div>'
    ig, ir = r.get("implizites_wachstum"), r.get("implizite_rendite")
    if ig is None and ir is None:
        text = r.get("hinweis") or "Für den Reverse DCF fehlen verwertbare Daten."
        return kopf + f'<div class="p">{esc(text)}</div></div>'
    groesse = "das Nettoergebnis" if finanz else "der freie Cashflow für Aktionäre"
    teile = [kopf]
    if ig is not None:
        teile.append(f'<div class="p">Damit der heutige Kurs von {esc(geld(f.kurs, w))} fair ist, muss {groesse} '
                     f'{jahre} Jahre lang um <b>{pct(ig)}</b> pro Jahr wachsen.</div>')
        vergleich = [("Eingepreist", ig, True)]
        if f.analyst_wachstum:
            vergleich.append(("Analysten, laufendes Jahr", f.analyst_wachstum[0], False))
        if f.umsatz_cagr is not None:
            vergleich.append(("Bisher, Umsatz pro Jahr", f.umsatz_cagr, False))
        groesster = max([v for _, v, _ in vergleich if v is not None and v > 0], default=0)
        for name, v, hl in vergleich:
            breite = max(v, 0) / groesster * 100 if groesster else 0
            teile.append(f'<div class="ab-vgl{" hl" if hl else ""}"><div class="n">{esc(name)}</div>'
                         f'<div class="b"><i style="width:{breite:.1f}%"></i></div><div class="w">{pct(v)}</div></div>')
    if ir is not None:
        farbe = "gruen" if ir >= ke else "rot"
        status = ("▲ Über deinen Eigenkapitalkosten: Die Aktie verdient ihre Kapitalkosten." if ir >= ke else
                  "▼ Unter deinen Eigenkapitalkosten: Die Aktie verdient ihre Kapitalkosten nicht.")
        teile.append(f'<div class="ab-rendite"><div><div class="l">Rendite zum heutigen Kurs</div>'
                     f'<div class="w">{pct(ir)}</div></div><div><div class="l">Deine Eigenkapitalkosten</div>'
                     f'<div class="w">{pct(ke)}</div></div><div class="ab-status ab-{farbe}">{status}</div></div>')
    teile.append("</div>")
    return "".join(teile)


def felder_html(links: str, rechts: str) -> str:
    return f'<div class="ab ab-zwei">{links}{rechts}</div>'


def liste_html(punkte: list) -> str:
    return '<div class="ab ab-liste">' + "".join(f"<div>{esc(p)}</div>" for p in punkte) + "</div>"


# ----------------------------------------------------------------------------
# Diagramme
# ----------------------------------------------------------------------------
def stil(fig, hoehe: int, x_titel: str = "", y_titel: str = "") -> None:
    """Einheitliches, zurückhaltendes Aussehen für alle Plotly-Diagramme."""
    achse = dict(gridcolor=FARBEN["gitter"], zeroline=False, showline=False, automargin=True,
                 tickfont=dict(color=FARBEN["muted"], size=12), title=dict(text=x_titel, font=dict(size=12, color=FARBEN["muted"])))
    fig.update_layout(
        height=hoehe, separators=",.", showlegend=False,
        font=dict(family=SCHRIFT, size=13, color=FARBEN["text"]),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=24, t=34, b=44),
        hoverlabel=dict(bgcolor="white", bordercolor=FARBEN["rule"], font=dict(family=SCHRIFT, size=13, color=FARBEN["text"])),
        xaxis=achse,
        yaxis=dict(achse, title=dict(text=y_titel, font=dict(size=12, color=FARBEN["muted"])),
                   tickfont=dict(color=FARBEN["text"], size=13)),
    )
