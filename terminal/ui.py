"""Oberfläche des Terminals: CSS und HTML-Bausteine (ohne Streamlit, testbar).

Baut auf der Formsprache der Aktienbewertung auf (bewertung/design.py): Navy, Messing, Schrift Archivo.
Eigenes Element des Terminals ist das dunkle Kursband oben auf jeder Seite.
"""
from __future__ import annotations

import html
import math
from datetime import datetime, timezone
from typing import Optional

from bewertung.design import zahl

esc = html.escape

CSS = """<style>
/* Ganze Bildschirmbreite statt mittiger Spalte */
:root{--tt-rand:2.25rem}
.block-container,[data-testid="stMainBlockContainer"]{max-width:none !important;padding-left:var(--tt-rand) !important;
padding-right:var(--tt-rand) !important}
@media (max-width:640px){:root{--tt-rand:1rem}}

/* Dunkle Kopfleiste mit Wortmarke; geht nahtlos ins Kursband über */
[data-testid="stHeader"]{background:#14284B;border-bottom:1px solid rgba(255,255,255,.08)}
[data-testid="stHeader"]::before{content:"Finanzterminal";position:absolute;left:var(--tt-rand);top:50%;
transform:translateY(-50%);font-family:'Archivo',system-ui,sans-serif;font-stretch:76%;font-weight:800;
font-size:1.28rem;letter-spacing:-.005em;color:#fff;pointer-events:none}
[data-testid="stToolbar"]{padding-left:calc(var(--tt-rand) + 10.5rem)}
[data-testid="stTopNavSection"],[data-testid="stTopNavSection"] p{color:#DCE4F0 !important;font-weight:600}
[data-testid="stTopNavSection"]:hover,[data-testid="stTopNavSection"][aria-expanded="true"]{background:rgba(255,255,255,.09) !important}
[data-testid="stTopNavSection"] svg,[data-testid="stMainMenuButton"] svg{color:#DCE4F0;fill:currentColor}
[data-testid="stTopNavLink"],[data-testid="stTopNavLink"] p{color:#DCE4F0 !important}
@media (max-width:640px){[data-testid="stHeader"]::before{display:none}[data-testid="stToolbar"]{padding-left:0}}
.stApp h1{font-stretch:78%;font-weight:800;color:#14284B;letter-spacing:-.01em}

/* Kursband: randlos über die ganze Breite, direkt unter der Kopfleiste */
.tt-band{position:relative;overflow:hidden;background:#14284B;margin:0 calc(-1 * var(--tt-rand)) 2rem;
border-top:1px solid rgba(255,255,255,.06);box-shadow:inset 0 -1px 0 rgba(0,0,0,.25)}
.tt-band .spur{display:flex;width:max-content;animation:tt-lauf 70s linear infinite}
.tt-band:hover .spur{animation-play-state:paused}
.tt-band .el{display:flex;align-items:baseline;gap:.5rem;padding:.7rem 1.6rem;white-space:nowrap;border-right:1px solid rgba(255,255,255,.08)}
.tt-band .n{font-size:.8rem;color:#AFC0DA;font-weight:500}
.tt-band .k{font-size:.92rem;color:#fff;font-weight:650;font-variant-numeric:tabular-nums}
.tt-band .d{font-size:.8rem;font-weight:650;font-variant-numeric:tabular-nums}
.tt-band .plus{color:#7BD3A1}.tt-band .minus{color:#FF9C8F}.tt-band .null{color:#AFC0DA}
@keyframes tt-lauf{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){.tt-band{overflow-x:auto}.tt-band .spur{animation:none}}

/* Flächen: weiße Karten, einheitliche Rundung */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]){border-radius:10px}
.st-key-bt_panel{background:#fff;border-radius:10px}
[data-testid="stExpander"] details{background:#fff;border-radius:8px}
[data-testid="stDataFrame"]{border-radius:8px}
.tt-abschnitt{font-stretch:82%;font-weight:760;font-size:1.05rem;color:#14284B;margin:.2rem 0 .4rem;
padding-top:.6rem;border-top:1px solid #EDF0F4}
.st-key-bt_panel .tt-abschnitt:first-of-type{border-top:0;padding-top:0}
.tt-feldtitel{font-weight:700;font-size:.92rem;color:#1E2633;margin-bottom:.25rem}
.st-key-bt_go_knopf button{min-height:2.9rem;font-size:1.02rem;font-weight:700;letter-spacing:.01em}

/* Seitenkopf */
.tt-kopf{padding:.4rem 0 1.3rem}
.tt-kopf .t{font-stretch:74%;font-weight:800;font-size:clamp(2.1rem,4.4vw,3.3rem);line-height:1;color:#14284B;letter-spacing:-.012em}
.tt-kopf .x{font-size:1rem;color:#5D6878;margin-top:.6rem;max-width:68ch}

/* Kurstabellen */
.tt-gruppe{background:#fff;border:1px solid #D5DBE3;border-radius:10px;padding:.9rem 1.1rem .5rem;margin-bottom:1.1rem;
container-type:inline-size}
.tt-gruppe .gt{font-stretch:82%;font-weight:760;font-size:1.12rem;color:#14284B;margin-bottom:.35rem}
.tt-z{display:grid;grid-template-columns:minmax(7rem,1.5fr) minmax(5rem,1fr) repeat(4,minmax(4.4rem,1fr)) minmax(4.5rem,1.3fr);
gap:.6rem;align-items:center;padding:.5rem 0;border-top:1px solid #EDF0F4;font-variant-numeric:tabular-nums}
.tt-z>div{min-width:0}
.tt-z>div:last-child{overflow:hidden}
.tt-z.kopfzeile{border-top:0;padding:.2rem 0 .35rem;font-size:.74rem;color:#5D6878}
.tt-z .r{text-align:right}
.tt-z .n{font-weight:640;font-size:.93rem;color:#1E2633;line-height:1.2}
.tt-z .tk{display:block;font-size:.72rem;color:#5D6878;font-weight:500}
.tt-z .k{font-weight:650;font-size:.95rem;white-space:nowrap}
.tt-z .v{font-size:.88rem;white-space:nowrap}
.plus{color:#1E7A4C}.minus{color:#B42318}.null{color:#5D6878}
.tt-spark{display:block;width:100%;height:28px}
.tt-gruppe .gf{font-size:.74rem;color:#5D6878;padding:.45rem 0 .35rem;border-top:1px solid #EDF0F4}
/* Spalten passen sich der Breite der Karte an: erst fällt „1 Monat“ weg, dann „1 Jahr“, dann „YTD“ */
@container (max-width:700px){
.tt-z{grid-template-columns:minmax(7rem,1.5fr) minmax(5rem,1fr) repeat(3,minmax(4.4rem,1fr)) minmax(4rem,1.2fr)}
.tt-z .m{display:none}
}
@container (max-width:560px){
.tt-z{grid-template-columns:minmax(6.5rem,1.5fr) minmax(4.8rem,1fr) repeat(2,minmax(4.4rem,1fr)) minmax(3.5rem,1fr)}
.tt-z .j{display:none}
}
@container (max-width:440px){
.tt-z{grid-template-columns:minmax(6rem,1.5fr) minmax(4.6rem,1fr) minmax(4.4rem,1fr) minmax(3.5rem,1fr)}
.tt-z .y{display:none}
}
/* Renditetabellen: 1 Tag und 1 Jahr bleiben, zuerst fallen YTD, Verlauf und 1 Monat weg */
.zv .tt-z{grid-template-columns:minmax(6.5rem,1.4fr) minmax(4.2rem,.9fr) repeat(4,minmax(3.8rem,.85fr)) minmax(4rem,1fr)}
@container (max-width:700px){
.zv .tt-z{grid-template-columns:minmax(6.5rem,1.4fr) minmax(4.2rem,.9fr) repeat(3,minmax(3.8rem,.85fr)) minmax(3.5rem,1fr)}
.zv .zy{display:none}
}
@container (max-width:540px){
.zv .tt-z{grid-template-columns:minmax(6rem,1.4fr) minmax(4rem,.9fr) repeat(3,minmax(3.6rem,.85fr))}
.zv .zs{display:none}
}
@container (max-width:400px){
.zv .tt-z{grid-template-columns:minmax(5.5rem,1.4fr) minmax(4rem,.9fr) repeat(2,minmax(3.6rem,.85fr))}
.zv .zm{display:none}
}

/* Kennzahl-Kacheln (Makro) */
.tt-kacheln{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));gap:0;margin:.3rem 0 1.4rem;
background:#fff;border:1px solid #D5DBE3;border-radius:10px;overflow:hidden}
/* Trennlinien links und oben als Schatten: am Rand der Karte werden sie abgeschnitten, auch nach einem Umbruch */
.tt-kacheln>div{padding:.9rem 1.1rem;min-width:0;box-shadow:-1px 0 0 #EDF0F4,0 -1px 0 #EDF0F4}

/* Einfache Zahlentabellen (Anleihen) */
.tt-tab{background:#fff;border:1px solid #D5DBE3;border-radius:10px;padding:.7rem 1.1rem .4rem;margin-bottom:1.1rem;
overflow-x:auto}
.tt-tab table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:.9rem}
.tt-tab th{font-size:.74rem;font-weight:500;color:#5D6878;text-align:right;padding:.25rem .5rem .4rem;white-space:nowrap}
.tt-tab td{padding:.5rem .5rem;border-top:1px solid #EDF0F4;text-align:right;white-space:nowrap}
.tt-tab th:first-child,.tt-tab td:first-child{text-align:left;padding-left:0}
.tt-tab td:first-child{font-weight:640;color:#1E2633;white-space:normal}
.tt-tab td .tk{display:block;font-size:.72rem;color:#5D6878;font-weight:500}
.tt-tab .gf{font-size:.74rem;color:#5D6878;padding:.45rem 0 .3rem;border-top:1px solid #EDF0F4}
.tt-kacheln .l{font-size:.8rem;color:#5D6878}
.tt-kacheln .w{font-stretch:84%;font-weight:720;font-size:1.75rem;color:#14284B;line-height:1.15;font-variant-numeric:tabular-nums}
.tt-kacheln .h{font-size:.78rem;color:#5D6878}

/* Nachrichten */
.tt-news>a{display:grid;grid-template-columns:6.5rem minmax(0,1fr);gap:1rem;padding:.75rem .2rem;border-top:1px solid #E3E7ED;
text-decoration:none;color:#1E2633}
.tt-news>a:first-child{border-top:0}
.tt-news>a:hover .ti{color:#14284B;text-decoration:underline;text-underline-offset:3px}
.tt-news .zt{font-size:.78rem;color:#5D6878;font-variant-numeric:tabular-nums;padding-top:.15rem}
.tt-news .ti{font-size:1rem;font-weight:600;line-height:1.35}
.tt-news .q{font-size:.78rem;color:#A07A3C;font-weight:600;margin-top:.15rem}
@media (max-width:640px){.tt-news>a{grid-template-columns:1fr;gap:.2rem}}

/* Unsichtbare Helfer für den Browser-Speicher */
.st-key-io_leser,.st-key-io_schreiber{position:absolute !important;width:1px !important;height:1px !important;
overflow:hidden !important;opacity:0;pointer-events:none}

/* Hinweiszeile */
.tt-hinweis{font-size:.8rem;color:#5D6878;margin:.4rem 0 1rem}
</style>"""


def kopf_html(titel: str, text: str = "") -> str:
    x = f'<div class="x">{esc(text)}</div>' if text else ""
    return f'<div class="ab tt-kopf"><div class="t" role="heading" aria-level="1">{esc(titel)}</div>{x}</div>'


def richtung(wert: Optional[float]) -> str:
    if wert is None or (isinstance(wert, float) and math.isnan(wert)):
        return "null"
    return "plus" if wert > 0 else ("minus" if wert < 0 else "null")


def aenderung(wert: Optional[float], art: str = "index", d: int = 1) -> str:
    """„▲ 1,2 %“ bzw. bei Zinsen „▲ 12 Bp“. Zeichen und Farbe tragen die Richtung gemeinsam."""
    if wert is None or (isinstance(wert, float) and math.isnan(wert)):
        return "–"
    zeichen = "▲" if wert > 0 else ("▼" if wert < 0 else "■")
    if art == "zins":
        return f"{zeichen} {zahl(abs(wert) * 100, 0)} Bp"
    return f"{zeichen} {zahl(abs(wert) * 100, d)} %"


def kurs_text(wert: Optional[float], art: str = "index") -> str:
    if wert is None or (isinstance(wert, float) and math.isnan(wert)):
        return "–"
    if art == "zins":
        return f"{zahl(wert, 2)} %"
    if art == "fx":
        return zahl(wert, 4)
    return zahl(wert, 0 if abs(wert) >= 10000 else 2)


def sparkline(werte: list, breite: int = 100, hoehe: int = 28) -> str:
    werte = [w for w in werte if w is not None and not (isinstance(w, float) and math.isnan(w))]
    if len(werte) < 2:
        return ""
    lo, hi = min(werte), max(werte)
    spanne = (hi - lo) or 1.0
    pkt = [(i / (len(werte) - 1) * breite, hoehe - 3 - (w - lo) / spanne * (hoehe - 6)) for i, w in enumerate(werte)]
    linie = " ".join(f"{x:.1f},{y:.1f}" for x, y in pkt)
    fx, fy = pkt[-1]
    return (f'<svg class="tt-spark" viewBox="0 0 {breite} {hoehe}" preserveAspectRatio="none" aria-hidden="true">'
            f'<polyline points="{linie}" fill="none" stroke="#3B5B8F" stroke-width="1.6" '
            f'vector-effect="non-scaling-stroke" stroke-linejoin="round"/>'
            f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="2.2" fill="#14284B"/></svg>')


def kurstabelle_html(titel: str, zeilen: list, wert_titel: str = "Kurs", fuss: str = "",
                     zins_spalten: bool = False, verlauf_titel: str = "3 Monate") -> str:
    # Welche Spalte bei schmaler Karte zuerst wegfällt: m, dann j, dann y. Bei Renditen (Variante zv) fallen YTD,
    # dann der Verlauf und zuletzt 1 Monat weg; 1 Tag und 1 Jahr bleiben immer stehen.
    km, ky, kj, ks = ("zm", "zy", "zj", "zs") if zins_spalten else ("m", "y", "j", "")
    kopf = (f'<div class="tt-z kopfzeile"><div>Name</div><div class="r">{esc(wert_titel)}</div><div class="r">{"1 Tag" if zins_spalten else "Heute"}</div>'
            f'<div class="r {km}">1 Monat</div><div class="r {ky}">YTD</div><div class="r {kj}">1 Jahr</div>'
            f'<div class="{ks}">{esc(verlauf_titel)}</div></div>')
    teile = [f'<div class="ab tt-gruppe{" zv" if zins_spalten else ""}"><div class="gt">{esc(titel)}</div>', kopf]
    for z in zeilen:
        teile.append(
            f'<div class="tt-z"><div class="n">{esc(z.name)}<span class="tk">{esc(z.ticker)}</span></div>'
            f'<div class="r k">{kurs_text(z.kurs, z.art)}</div>'
            f'<div class="r v {richtung(z.tag)}">{aenderung(z.tag, z.art, 2)}</div>'
            f'<div class="r v {km} {richtung(z.monat)}">{aenderung(z.monat, z.art)}</div>'
            f'<div class="r v {ky} {richtung(z.ytd)}">{aenderung(z.ytd, z.art)}</div>'
            f'<div class="r v {kj} {richtung(z.jahr)}">{aenderung(z.jahr, z.art)}</div>'
            f'<div class="{ks}">{sparkline(z.verlauf)}</div></div>')
    if fuss:
        teile.append(f'<div class="gf">{esc(fuss)}</div>')
    teile.append("</div>")
    return "".join(teile)


def band_html(zeilen: list) -> str:
    """Laufendes Kursband. Der Inhalt steht zweimal hintereinander, damit die Schleife nahtlos ist."""
    gueltig = [z for z in zeilen if z.kurs is not None]
    if not gueltig:
        return ""
    el = "".join(
        f'<div class="el"><span class="n">{esc(z.name)}</span><span class="k">{kurs_text(z.kurs, z.art)}</span>'
        f'<span class="d {richtung(z.tag)}">{aenderung(z.tag, z.art, 2)}</span></div>' for z in gueltig)
    zusammenfassung = ", ".join(f"{z.name} {kurs_text(z.kurs, z.art)}" for z in gueltig)
    return (f'<div class="ab tt-band" role="marquee" aria-label="{esc(zusammenfassung)}">'
            f'<div class="spur">{el}<span aria-hidden="true" style="display:contents">{el}</span></div></div>')


def tabelle_html(kopf: list, zeilen: list, fuss: str = "") -> str:
    """Schlichte Zahlentabelle. zeilen: Listen von Zellen; eine Zelle ist Text oder (Text, Klasse) bzw.
    (Text, Klasse, Unterzeile). Klasse z. B. „plus“/„minus“ für die Richtung."""
    def zelle(z):
        if isinstance(z, tuple):
            text, klasse = z[0], z[1] if len(z) > 1 else ""
            unter = f'<span class="tk">{esc(z[2])}</span>' if len(z) > 2 and z[2] else ""
            return f'<td class="{esc(klasse)}">{esc(text)}{unter}</td>'
        return f"<td>{esc(z)}</td>"
    k = "".join(f"<th>{esc(x)}</th>" for x in kopf)
    z = "".join("<tr>" + "".join(zelle(c) for c in r) + "</tr>" for r in zeilen)
    f = f'<div class="gf">{esc(fuss)}</div>' if fuss else ""
    return f'<div class="ab tt-tab"><table><thead><tr>{k}</tr></thead><tbody>{z}</tbody></table>{f}</div>'


def kacheln_html(kacheln: list) -> str:
    """kacheln: Liste von (Label, Wert-Text, Hinweis)."""
    inhalt = "".join(f'<div><div class="l">{esc(l)}</div><div class="w">{esc(w)}</div><div class="h">{esc(h)}</div></div>'
                     for l, w, h in kacheln)
    return f'<div class="ab tt-kacheln">{inhalt}</div>'


def zeit_relativ(zeit: Optional[datetime], jetzt: Optional[datetime] = None) -> str:
    if zeit is None:
        return ""
    jetzt = jetzt or datetime.now(timezone.utc)
    sek = (jetzt - zeit).total_seconds()
    if sek < 0:
        return "gerade eben"
    if sek < 3600:
        return f"vor {max(1, int(sek // 60))} Min."
    if sek < 86400:
        return f"vor {int(sek // 3600)} Std."
    if sek < 7 * 86400:
        tage = int(sek // 86400)
        return "gestern" if tage == 1 else f"vor {tage} Tagen"
    return zeit.strftime("%d.%m.%Y")


def news_html(eintraege: list, jetzt: Optional[datetime] = None) -> str:
    if not eintraege:
        return ""
    zeilen = []
    for e in eintraege:
        link = e.get("link", "")
        if not link.startswith(("http://", "https://")):
            continue
        quelle = e.get("quelle", "") + (f", zu {e['ticker']}" if e.get("ticker") else "")
        zeilen.append(f'<a href="{esc(link)}" target="_blank" rel="noopener noreferrer">'
                      f'<div class="zt">{esc(zeit_relativ(e.get("zeit"), jetzt))}</div>'
                      f'<div><div class="ti">{esc(e.get("titel", ""))}</div><div class="q">{esc(quelle)}</div></div></a>')
    return f'<div class="ab tt-news">{"".join(zeilen)}</div>'
