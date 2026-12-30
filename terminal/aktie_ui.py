"""Oberfläche der Aktienanalyse: CSS, Farben und HTML-Bausteine (ohne Streamlit, testbar).

Aufbau wie bei großen Research-Portalen: Serifen-Titel, Bereichsleiste mit Unterstrich, Kennzahlenleiste mit großen
Zahlen, Hauptspalte mit Seitenleiste, ruhige Tabellen. Farben und Schrift bleiben die des Terminals.
"""
from __future__ import annotations

import html
import math
import re
from typing import Optional

import pandas as pd

from bewertung.design import zahl

esc = html.escape
_ZAHL = re.compile(r"^[−+\-–]?\s*[\d–]")

# Reihenfolge fest (Umsatz, EBIT, Gewinn), geprüft auf Farbfehlsichtigkeit; Schätzungen gleiche Farbe mit Schraffur
REIHEN = {"umsatz": "#0A7299", "ebit": "#12A06A", "gewinn": "#93BD2A"}
INK, TEXT, GRAU, LINIE, GITTER = "#14284B", "#1E2633", "#5D6878", "#D5DBE3", "#E3E7ED"
PLUS, MINUS = "#1E7A4C", "#B42318"

# Name der Seite im Terminal (die Datei heißt weiter aktienbewertung.py, damit Links und Sprünge gültig bleiben)
MARKE = ('<div class="ab ab-marke"><span class="a">Deep Research</span>'
         '<span class="b">Aktienanalyse und fairer Wert</span></div>')
START = ('<div class="ab ab-start"><div class="h">Was ist die Aktie wirklich wert?</div>'
         '<div class="p">Gib oben einen Ticker ein und drück Enter. Du bekommst Kurs, Financials, Dividende, '
         'Prognosen der Analysten, Aktionäre und Risiko auf einen Blick, dazu im Bereich Bewertung den fairen Wert '
         'aus mehreren Methoden.</div><div class="q">Oder probier eines dieser Unternehmen aus:</div></div>')

SERIF_URL = "https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400..700&display=swap"

CSS = """<style>
@import url('""" + SERIF_URL + """');
:root{--ak-serif:'Source Serif 4',Georgia,'Times New Roman',serif}
/* Kopf */
.ak-kopf{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:1rem 2.5rem;padding:.2rem 0 .9rem}
.ak-kopf .t{font-family:var(--ak-serif);font-weight:600;font-size:clamp(1.9rem,3.6vw,2.8rem);line-height:1.08;color:#14284B;
letter-spacing:-.01em}
.ak-kopf .t .tk{color:#8792A2;font-weight:400}
.ak-kopf .meta{display:flex;flex-wrap:wrap;gap:.25rem 1.4rem;margin-top:.55rem;font-size:.84rem;color:#5D6878}
.ak-kopf .meta b{font-weight:600;color:#1E2633}
.ak-kopf .preis{text-align:right;font-variant-numeric:tabular-nums}
.ak-kopf .preis .k{font-size:2.1rem;font-weight:700;color:#14284B;line-height:1}
.ak-kopf .preis .k small{font-size:1rem;font-weight:600;color:#5D6878;margin-left:.3rem}
.ak-kopf .preis .d{font-size:1rem;font-weight:650;margin-top:.3rem}
.ak-kopf .preis .s{font-size:.76rem;color:#5D6878;margin-top:.15rem}
@media (max-width:640px){.ak-kopf .preis{text-align:left}}
.plus{color:#1E7A4C}.minus{color:#B42318}.null{color:#5D6878}

/* Bereichsleiste: Radio-Gruppe als Reiter mit Unterstrich (react-aria-Aufbau von Streamlit und älterer Aufbau) */
.st-key-ak_nav{border-bottom:1px solid #D5DBE3;margin-bottom:1.3rem;gap:0}
.st-key-ak_nav [data-testid="stRadio"]>label,.st-key-ak_nav [data-testid="stWidgetLabel"]{display:none}
.st-key-ak_nav [data-testid="stRadio"],.st-key-ak_nav [data-testid="stRadio"]>div{width:100%;max-width:100%;min-width:0}
.st-key-ak_nav [role="radiogroup"]{display:flex;flex-wrap:wrap !important;gap:0 !important;max-width:100%;min-width:0;
position:relative}
.st-key-ak_nav [role="radiogroup"]>div,.st-key-ak_nav [data-testid="stRadioOption"]{position:relative}
@media (max-width:640px){.st-key-ak_nav [role="radiogroup"]{flex-wrap:nowrap !important;overflow-x:auto;scrollbar-width:thin}}
.st-key-ak_nav [role="radiogroup"]>div{flex:0 0 auto;margin:0 !important}
.st-key-ak_nav [data-testid="stRadioOption"],.st-key-ak_nav [role="radiogroup"]>label{margin:0 !important;
padding:.5rem .75rem .55rem !important;white-space:nowrap;border-bottom:2px solid transparent;cursor:pointer;gap:0;
background:transparent !important;box-shadow:none !important;outline:none;border-radius:0 !important}
.st-key-ak_nav [data-testid="stRadioOption"]>div>div:not([data-testid]),
.st-key-ak_nav [role="radiogroup"]>label>div:first-child:not(:has([data-testid])){display:none}
.st-key-ak_nav [data-testid="stRadioOption"] p,.st-key-ak_nav [role="radiogroup"]>label p{font-size:.92rem;font-weight:550;
color:#5D6878;white-space:nowrap;margin:0}
.st-key-ak_nav [data-testid="stRadioOption"]:hover p{color:#14284B}
.st-key-ak_nav [data-testid="stRadioOption"][data-selected="true"],
.st-key-ak_nav [role="radiogroup"]>label:has(input:checked){border-bottom-color:#14284B}
.st-key-ak_nav [data-testid="stRadioOption"][data-selected="true"] p,
.st-key-ak_nav [role="radiogroup"]>label:has(input:checked) p{color:#14284B;font-weight:700}
.st-key-ak_nav [data-testid="stRadioOption"][data-focus-visible="true"]{outline:2px solid #3B5B8F;outline-offset:-2px}

/* Überschriften der Abschnitte */
.ak-h{font-family:var(--ak-serif);font-weight:600;font-size:1.45rem;color:#14284B;line-height:1.2;margin:1.4rem 0 .15rem}
.ak-h.erst{margin-top:.2rem}
.ak-h+.ak-u{font-size:.86rem;color:#5D6878;margin:0 0 .7rem;max-width:80ch}
.ak-h3{font-weight:700;font-size:1rem;color:#1E2633;margin:1rem 0 .35rem}

/* Kennzahlenleiste */
.ak-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(8rem,1fr));border-top:1px solid #D5DBE3;
border-bottom:1px solid #D5DBE3;margin:.2rem 0 1.2rem -1rem;clip-path:inset(0 0 0 calc(1rem + 1px))}
/* Jede Kachel hat links eine Trennlinie; die der ersten Spalte (auch nach einem Umbruch) liegt im abgeschnittenen Rand */
.ak-kpis>div{padding:.85rem 1rem .8rem;min-width:0;border-left:1px solid #EDF0F4}
.ak-kpis .l{font-size:.78rem;color:#5D6878;line-height:1.25;hyphens:auto}
.ak-kpis .w{font-size:clamp(1.15rem,1.75vw,1.45rem);font-weight:700;color:#14284B;line-height:1.2;margin-top:.2rem;font-variant-numeric:tabular-nums;
white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ak-kpis .h{font-size:.76rem;color:#5D6878;margin-top:.1rem;line-height:1.3}

/* Kästen der Seitenleiste */
.ak-box{background:#fff;border:1px solid #E3E7ED;border-radius:8px;padding:.85rem 1rem .6rem;margin-bottom:1rem}
.ak-box .bt{font-family:var(--ak-serif);font-weight:600;font-size:1.12rem;color:#14284B;margin-bottom:.35rem}
.ak-box .gross{font-size:1.9rem;font-weight:700;color:#14284B;font-variant-numeric:tabular-nums;line-height:1.15}
.ak-box .unter{font-size:.82rem;color:#5D6878;margin-bottom:.4rem}
.ak-kv{display:grid;grid-template-columns:minmax(6.5rem,max-content) minmax(0,1fr);gap:.8rem;padding:.42rem 0;border-top:1px solid #EDF0F4;
font-size:.88rem;align-items:baseline}
.ak-kv:first-of-type{border-top:0}
.ak-kv>span:first-child{color:#5D6878}
.ak-kv>span:last-child{text-align:right;font-weight:600;color:#1E2633;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.ak-box .fuss{font-size:.74rem;color:#8792A2;margin-top:.35rem}

/* Tabellen */
.ak-tw{overflow-x:auto;margin:.2rem 0 1rem}
table.ak-t{border-collapse:collapse;width:100%;font-size:.87rem;font-variant-numeric:tabular-nums;border:0 !important;
margin:0 !important}
table.ak-t th,table.ak-t td{border-left:0 !important;border-right:0 !important;border-top:0 !important;background:transparent}
table.ak-t th{font-weight:600;font-size:.76rem;color:#5D6878;text-align:right;padding:.4rem .6rem;border-bottom:1px solid #D5DBE3;
white-space:nowrap}
table.ak-t td{text-align:right;padding:.42rem .6rem;border-bottom:1px solid #EDF0F4;white-space:nowrap;color:#1E2633}
table.ak-t th:first-child,table.ak-t td:first-child{text-align:left;padding-left:0}
table.ak-t td:first-child{white-space:normal;min-width:6rem}
table.ak-t tr.fett td{font-weight:700}
table.ak-t th.txt,table.ak-t td.txt{text-align:left;white-space:normal}
table.ak-t tr.ein td:first-child{padding-left:1rem;color:#5D6878}
table.ak-t th.sch,table.ak-t td.sch{background:#F5F8F7;color:#5D6878;font-style:italic}
table.ak-t tbody tr:hover td{background:#F7F9FB}
table.ak-t a{color:#14284B}

/* Hinweise, Text */
.ak-leer{font-size:.88rem;color:#5D6878;background:#F5F6F8;border-radius:8px;padding:.75rem 1rem;margin:.3rem 0 1rem}
.ak-text{font-size:.98rem;line-height:1.62;color:#1E2633;max-width:78ch}
.ak-fuss{font-size:.76rem;color:#8792A2;margin:.2rem 0 1rem}

/* Monate mit Dividende */
.ak-monate{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:4px;margin:.3rem 0 1rem;max-width:22rem}
.ak-monate>div{text-align:center;font-size:.78rem;padding:.5rem 0;border-radius:4px;background:#F0F2F5;color:#8792A2}
.ak-monate>div.ja{background:#12A06A;color:#fff;font-weight:700}

/* Balken (Anteile, Punkte) */
.ak-balken>div{display:grid;grid-template-columns:minmax(7rem,1.2fr) minmax(5rem,2fr) minmax(3.5rem,auto);gap:.7rem;
align-items:center;padding:.38rem 0;font-size:.87rem}
.ak-balken .spur{height:8px;background:#EDF0F4;border-radius:4px;overflow:hidden}
.ak-balken .spur>i{display:block;height:100%;background:#0A7299;border-radius:4px}
.ak-balken .wert{text-align:right;font-weight:600;font-variant-numeric:tabular-nums}

/* Kriterienliste (F-Score, Stärken/Schwächen) */
.ak-liste{list-style:none;padding:0;margin:.2rem 0 1rem}
.ak-liste li{display:grid;grid-template-columns:1.4rem minmax(0,1fr);gap:.3rem;padding:.38rem 0;border-top:1px solid #EDF0F4;
font-size:.9rem;line-height:1.4}
.ak-liste li:first-child{border-top:0}
.ak-liste .z{font-weight:700;text-align:center}

/* Analysten: gestapelter Balken der Empfehlungen und Kursziel-Spanne */
.ak-stapel{display:flex;height:26px;border-radius:5px;overflow:hidden;margin:.4rem 0 .35rem;gap:2px}
.ak-stapel>i{display:block;height:100%}
.ak-legende{display:flex;flex-wrap:wrap;gap:.3rem 1rem;font-size:.8rem;color:#5D6878;margin-bottom:.8rem}
.ak-legende span::before{content:"";display:inline-block;width:.65rem;height:.65rem;border-radius:2px;margin-right:.35rem;
background:var(--f);vertical-align:-1px}
.ak-ziel{position:relative;height:60px;margin:1.3rem .8rem 0}
.ak-ziel .spur{position:absolute;top:24px;left:0;right:0;height:6px;background:#EDF0F4;border-radius:3px}
.ak-ziel .band{position:absolute;top:24px;height:6px;background:#9FC6D6;border-radius:3px}
.ak-ziel .m{position:absolute;top:16px;width:3px;height:22px;margin-left:-1.5px;border-radius:2px}
.ak-ziel .m b{position:absolute;left:50%;transform:translateX(-50%);font-size:.75rem;white-space:nowrap;font-weight:650}
.ak-ziel .m.oben b{bottom:24px}
.ak-ziel .m.unten b{top:24px}
.ak-ziel-e{display:flex;justify-content:space-between;font-size:.74rem;color:#5D6878;margin:0 0 .8rem}
</style>"""


# ----------------------------------------------------------------------------
# Formate
# ----------------------------------------------------------------------------
def leer(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x)) or (x is pd.NA) or (x is pd.NaT)


def ton(x) -> str:
    if leer(x):
        return "null"
    return "plus" if x > 0 else ("minus" if x < 0 else "null")


def vz(x, d: int = 1, einheit: str = " %", faktor: float = 100) -> str:
    """Mit Vorzeichen und echtem Minus: „+12,3 %“, „−4,1 %“."""
    if leer(x):
        return "–"
    return ("+" if x >= 0 else "−") + zahl(abs(x) * faktor, d) + einheit


def z(x, d: int = 2) -> str:
    """Zahl mit echtem Minuszeichen."""
    if leer(x):
        return "–"
    return ("−" if x < 0 else "") + zahl(abs(x), d)


def p(x, d: int = 1) -> str:
    return "–" if leer(x) else z(x * 100, d) + " %"


def mult(x, d: int = 1) -> str:
    return "–" if leer(x) or x <= 0 or x > 5000 else zahl(x, d) + "x"


def datum(x) -> str:
    if leer(x):
        return "–"
    try:
        return pd.Timestamp(x).strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return str(x)


def betrag(x, d: int = 2) -> str:
    """Beträge in Einheiten lesbar: 14,82 Bio. / 900,30 Mrd. / 12,50 Mio. / 950,00 Tsd."""
    if leer(x):
        return "–"
    a = abs(float(x))
    for faktor, einheit in ((1e12, " Bio."), (1e9, " Mrd."), (1e6, " Mio."), (1e3, " Tsd.")):
        if a >= faktor:
            return ("−" if x < 0 else "") + zahl(a / faktor, d) + einheit
    return ("−" if x < 0 else "") + zahl(a, d)


def skala(werte, median: bool = False) -> tuple:
    """Gemeinsamer Teiler und Name für eine Reihe von Beträgen. Diagramme richten sich nach dem größten Wert,
    Tabellen (median=True) nach dem mittleren, damit kleine Posten nicht als 0,0 erscheinen."""
    try:
        a = sorted(abs(float(w)) for w in werte if not leer(w) and float(w) != 0)
    except (TypeError, ValueError):
        a = []
    if not a:
        return 1.0, ""
    m = a[len(a) // 2] if median else a[-1] / 3
    for faktor, einheit in ((1e12, "Bio."), (1e9, "Mrd."), (1e6, "Mio."), (1e3, "Tsd.")):
        if m >= faktor:
            return faktor, einheit
    return 1.0, ""


# ----------------------------------------------------------------------------
# Bausteine
# ----------------------------------------------------------------------------
def kopf_html(name: str, ticker: str, meta: list, kurs: str, waehrung: str, aend: Optional[float],
              aend_abs: str, stand: str) -> str:
    """Titel mit Ticker, Metazeile (Liste von (Label, Wert)) und Kurs mit Tagesveränderung."""
    m = "".join(f"<span>{esc(l)} <b>{esc(w)}</b></span>" for l, w in meta if w)
    zeichen = "▲" if (aend or 0) > 0 else ("▼" if (aend or 0) < 0 else "■")
    d = (f'<div class="d {ton(aend)}">{zeichen} {esc(vz(aend, 2))} ({esc(aend_abs)}) heute</div>'
         if not leer(aend) else "")
    s = f'<div class="s">{esc(stand)}</div>' if stand else ""
    return (f'<div class="ab ak-kopf"><div><div class="t" role="heading" aria-level="1">{esc(name)} '
            f'<span class="tk">{esc(ticker)}</span></div><div class="meta">{m}</div></div>'
            f'<div class="preis"><div class="k">{esc(kurs)}<small>{esc(waehrung)}</small></div>{d}{s}</div></div>')


def h_html(titel: str, unter: str = "", erst: bool = False) -> str:
    u = f'<div class="ak-u">{esc(unter)}</div>' if unter else ""
    return f'<div class="ab ak-h{" erst" if erst else ""}" role="heading" aria-level="2">{esc(titel)}</div>{u}'


def kpis_html(kpis: list) -> str:
    """kpis: Liste von dicts mit l (Label), w (Wert), h (Unterzeile), optional t (Ton für den Wert)."""
    teile = []
    for k in kpis:
        farbe = f' class="w {k["t"]}"' if k.get("t") else ' class="w"'
        teile.append(f'<div><div class="l">{esc(k["l"])}</div><div{farbe} title="{esc(k["w"])}">{esc(k["w"])}</div>'
                     f'<div class="h">{esc(k.get("h", ""))}</div></div>')
    return f'<div class="ab ak-kpis" lang="de">{"".join(teile)}</div>'


def box_html(titel: str, zeilen: list, gross: str = "", unter: str = "", fuss: str = "") -> str:
    """Kasten der Seitenleiste. zeilen: (Label, Wert) oder (Label, Wert, Ton)."""
    z = []
    for zeile in zeilen:
        l, w = zeile[0], zeile[1]
        if leer(w) or w in ("", "–"):
            continue
        t = f' class="{zeile[2]}"' if len(zeile) > 2 and zeile[2] else ""
        z.append(f'<div class="ak-kv"><span>{esc(l)}</span><span{t}>{esc(str(w))}</span></div>')
    g = f'<div class="gross">{esc(gross)}</div>' if gross else ""
    u = f'<div class="unter">{esc(unter)}</div>' if unter else ""
    f = f'<div class="fuss">{esc(fuss)}</div>' if fuss else ""
    return f'<div class="ab ak-box"><div class="bt">{esc(titel)}</div>{g}{u}{"".join(z)}{f}</div>'


def tabelle_html(df: pd.DataFrame, fett: tuple = (), eingerueckt: tuple = (), schaetzung: tuple = (),
                 links: Optional[dict] = None, index: bool = True, toene: Optional[pd.DataFrame] = None) -> str:
    """Bereits formatierte Tabelle (Strings) als ruhiges HTML. Zeilen in fett/eingerueckt nach Indexname,
    Spalten in schaetzung grau-kursiv. links: {Zeile: URL} für die erste Spalte. toene: gleiche Form, Werte plus/minus."""
    if df is None or df.empty:
        return ""
    spalten = list(df.columns)

    def textartig(wert) -> bool:
        return not leer(wert) and not _ZAHL.match(str(wert))

    text_spalten = {c for c in spalten if df[c].map(textartig).mean() >= 0.5}
    def th(c) -> str:
        kl = " ".join(x for x, ja in (("sch", c in schaetzung), ("txt", c in text_spalten)) if ja)
        return f'<th class="{kl}">{esc(str(c))}</th>' if kl else f"<th>{esc(str(c))}</th>"

    kopf = (f"<th>{esc(str(df.index.name or ''))}</th>" if index else "") + "".join(th(c) for c in spalten)
    zeilen = []
    for i, (name, reihe) in enumerate(df.iterrows()):
        klasse = " ".join(k for k, menge in (("fett", fett), ("ein", eingerueckt)) if name in menge)
        zellen = []
        if index:
            text = esc(str(name))
            if links and links.get(name, "").startswith(("http://", "https://")):
                text = f'<a href="{esc(links[name])}" target="_blank" rel="noopener noreferrer">{text}</a>'
            zellen.append(f"<td>{text}</td>")
        for j, c in enumerate(spalten):
            wert = reihe[c]
            k = []
            if c in schaetzung:
                k.append("sch")
            if c in text_spalten:
                k.append("txt")
            if toene is not None:
                try:
                    tz = toene.iloc[i, j]
                    if tz in ("plus", "minus"):
                        k.append(tz)
                except (IndexError, KeyError):
                    pass
            kl = f' class="{" ".join(k)}"' if k else ""
            zellen.append(f"<td{kl}>{esc('–' if leer(wert) else str(wert))}</td>")
        zeilen.append(f'<tr{f" class={chr(34)}{klasse}{chr(34)}" if klasse else ""}>{"".join(zellen)}</tr>')
    return (f'<div class="ab ak-tw"><table class="ak-t"><thead><tr>{kopf}</tr></thead>'
            f'<tbody>{"".join(zeilen)}</tbody></table></div>')


def leer_html(text: str) -> str:
    return f'<div class="ab ak-leer">{esc(text)}</div>'


def text_html(text: str) -> str:
    absaetze = [a.strip() for a in str(text or "").split("\n") if a.strip()]
    return '<div class="ab ak-text">' + "".join(f"<p>{esc(a)}</p>" for a in absaetze) + "</div>"


def fuss_html(text: str) -> str:
    return f'<div class="ab ak-fuss">{esc(text)}</div>'


MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def monate_html(monate) -> str:
    gesetzt = set(monate or [])
    zellen = "".join(f'<div class="{"ja" if i + 1 in gesetzt else ""}" title="{n}: '
                     f'{"Zahlung" if i + 1 in gesetzt else "keine Zahlung"}">{n}</div>' for i, n in enumerate(MONATE))
    return f'<div class="ab ak-monate" role="list">{zellen}</div>'


def balken_html(zeilen: list, farbe: str = "#0A7299") -> str:
    """zeilen: (Label, Anteil 0..1, Wert-Text)."""
    teile = []
    for l, anteil, w in zeilen:
        breite = 0 if leer(anteil) else max(0.0, min(1.0, float(anteil))) * 100
        teile.append(f'<div><span>{esc(l)}</span><span class="spur"><i style="width:{breite:.1f}%;background:{farbe}">'
                     f'</i></span><span class="wert">{esc(w)}</span></div>')
    return f'<div class="ab ak-balken">{"".join(teile)}</div>'


def liste_html(punkte: list) -> str:
    """punkte: (Zeichen, Ton, Text), z. B. ("✓", "plus", "Operativer Cashflow positiv")."""
    li = "".join(f'<li><span class="z {t}">{esc(z)}</span><span>{esc(x)}</span></li>' for z, t, x in punkte)
    return f'<ul class="ab ak-liste">{li}</ul>'


EMPFEHLUNG = [("strongBuy", "Stark kaufen", "#1E7A4C"), ("buy", "Kaufen", "#6DB38A"), ("hold", "Halten", "#C9CFD8"),
              ("sell", "Verkaufen", "#E08A7E"), ("strongSell", "Stark verkaufen", "#B42318")]


def empfehlung_html(anzahl: dict) -> str:
    gesamt = sum(int(anzahl.get(k) or 0) for k, _, _ in EMPFEHLUNG)
    if not gesamt:
        return ""
    teile, legende = [], []
    for k, name, f in EMPFEHLUNG:
        n = int(anzahl.get(k) or 0)
        if n:
            teile.append(f'<i style="width:{n / gesamt * 100:.2f}%;background:{f}" title="{name}: {n}"></i>')
        legende.append(f'<span style="--f:{f}">{name} {n}</span>')
    return (f'<div class="ab"><div class="ak-stapel" role="img" aria-label="{gesamt} Analysten">{"".join(teile)}</div>'
            f'<div class="ak-legende">{"".join(legende)}</div></div>')


def ziel_html(low, mittel, high, kurs, waehrung: str) -> str:
    """Spanne der Kursziele (niedrigstes bis höchstes) mit Mittelwert und aktuellem Kurs."""
    werte = [w for w in (low, mittel, high, kurs) if not leer(w)]
    if len(werte) < 3 or leer(low) or leer(high) or high <= low:
        return ""
    lo, hi = min(werte), max(werte)
    rand = (hi - lo) * 0.04
    lo, hi = lo - rand, hi + rand

    def x(v):
        return (v - lo) / (hi - lo) * 100

    marken = ""
    if not leer(mittel):
        marken += (f'<span class="m oben" style="left:{x(mittel):.2f}%;background:#0A7299"><b style="color:#0A7299">'
                   f'Ø Ziel {esc(zahl(mittel))}</b></span>')
    if not leer(kurs):
        marken += (f'<span class="m unten" style="left:{x(kurs):.2f}%;background:#14284B">'
                   f'<b style="color:#14284B">Kurs {esc(zahl(kurs))}</b></span>')
    return (f'<div class="ab"><div class="ak-ziel" role="img" aria-label="Kursziele von {zahl(low)} bis {zahl(high)} '
            f'{esc(waehrung)}"><div class="spur"></div>'
            f'<div class="band" style="left:{x(low):.2f}%;width:{x(high) - x(low):.2f}%"></div>{marken}</div>'
            f'<div class="ak-ziel-e"><span>Niedrigstes Ziel {esc(zahl(low))}</span>'
            f'<span>Höchstes Ziel {esc(zahl(high))}</span></div></div>')
