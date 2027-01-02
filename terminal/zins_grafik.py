"""Diagramme für Zinsen, Spreads und Kurven (Makro und Anleihen). Gibt Plotly-Figuren zurück oder None, wenn nichts
zu zeigen ist; die Seite entscheidet, was sie dann anzeigt."""
from __future__ import annotations

from typing import Optional

import pandas as pd
import plotly.graph_objects as go

from bewertung import design as d
from bewertung.design import FARBEN, zahl

GRAU = "#A3AEBD"


def _versetzt(werte: list, abstand: float) -> list:
    """Beschriftungen am Linienende so verschieben, dass sie sich nicht überlappen (Reihenfolge bleibt)."""
    if not werte:
        return []
    reihenfolge = sorted(range(len(werte)), key=lambda i: werte[i])
    pos = [0.0] * len(werte)
    letzte = None
    for i in reihenfolge:
        y = werte[i] if letzte is None else max(werte[i], letzte + abstand)
        pos[i] = y
        letzte = y
    # Nach oben weggeschobene Gruppe wieder mittig um die echten Werte legen
    verschub = (sum(pos) - sum(werte)) / len(werte)
    return [p - verschub for p in pos]


def linien(reihen: list, y_titel: str, start: Optional[pd.Timestamp] = None, treppe: bool = False,
           stellen: int = 1, faktor: float = 1.0, einheit: str = "", hoehe: int = 330,
           rezessionen: Optional[pd.Series] = None, null_linie: bool = False, beschriften: bool = True):
    """Zeitreihen als Linien; Legende plus Wert am Linienende. reihen: Liste von (Name, Reihe, Farbe)."""
    fig = go.Figure()
    enden = []
    for name, s, farbe in reihen:
        if s is None or len(s) == 0 or not isinstance(s.index, pd.DatetimeIndex):
            continue
        s = s.dropna()
        if start is not None:
            s = s[s.index >= start]
        if s.empty:
            continue
        s = s * faktor
        fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", name=name,
                                 line=dict(color=farbe, width=2, shape="hv" if treppe else "linear"),
                                 hovertemplate=f"{name}<br>%{{x|%d.%m.%Y}}: %{{y:,.{stellen}f}} {einheit}<extra></extra>"))
        enden.append((name, s, farbe))
    if not enden:
        return None
    alle = pd.concat([s for _, s, _ in enden])
    spanne = float(alle.max() - alle.min()) or 1.0
    if beschriften:
        ys = _versetzt([float(s.iloc[-1]) for _, s, _ in enden], spanne * 0.075)
        for (name, s, farbe), y in zip(enden, ys):
            fig.add_annotation(x=s.index[-1], y=y, text=f"{zahl(s.iloc[-1], stellen)}", showarrow=False,
                               xanchor="left", xshift=6, font=dict(color=FARBEN["text"], size=12))
    if rezessionen is not None and len(rezessionen):
        _rezessionen(fig, rezessionen, alle.index.min())
    if null_linie and alle.min() < 0 < alle.max():
        fig.add_hline(y=0, line=dict(color=FARBEN["muted"], width=1))
    d.stil(fig, hoehe, y_titel=y_titel)
    if stellen == 0:
        fig.update_yaxes(tickformat=",d")
    ende = alle.index.max()
    fig.update_layout(showlegend=len(enden) > 1, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)),
                      margin=dict(l=8, r=56, t=40 if len(enden) > 1 else 16, b=36),
                      xaxis=dict(range=[start or alle.index.min(), ende + (ende - (start or alle.index.min())) * 0.03]),
                      hovermode="x unified" if len(enden) > 1 else "closest")
    return fig


def _rezessionen(fig, usrec: pd.Series, ab: pd.Timestamp) -> None:
    """US-Rezessionen (NBER, Monatsreihe 0/1) als graue Flächen."""
    s = usrec[usrec.index >= ab - pd.DateOffset(months=1)]
    beginn = None
    for t, v in s.items():
        if v >= 1 and beginn is None:
            beginn = t
        elif v < 1 and beginn is not None:
            fig.add_vrect(x0=beginn, x1=t, fillcolor="#E3E7ED", opacity=0.7, line_width=0, layer="below")
            beginn = None
    if beginn is not None:
        fig.add_vrect(x0=beginn, x1=s.index[-1], fillcolor="#E3E7ED", opacity=0.7, line_width=0, layer="below")


def kurven(kurven_liste: list, hoehe: int = 340):
    """Zinskurven. kurven_liste: Liste von (Name, Punkte [(Jahre, Rendite)], Farbe, Strich)."""
    fig = go.Figure()
    gezeigt = 0
    max_jahre = 1
    for name, punkte, farbe, strich in kurven_liste:
        if len(punkte) < 3:
            continue
        xs, ys = zip(*punkte)
        max_jahre = max(max_jahre, max(xs))
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines+markers", name=name,
                                 line=dict(color=farbe, width=2.2 if strich == "solid" else 1.8, dash=strich),
                                 marker=dict(size=8 if strich == "solid" else 6, color=farbe),
                                 hovertemplate="%{x:.3g} Jahre: %{y:.2f} %<extra>" + name + "</extra>"))
        gezeigt += 1
    if not gezeigt:
        return None
    d.stil(fig, hoehe, x_titel="Restlaufzeit in Jahren", y_titel="Rendite in %")
    ticks = [t for t in (0.25, 0.5, 1, 2, 5, 10, 20, 30, 40) if t <= max_jahre]
    fig.update_layout(showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12)),
                      margin=dict(l=8, r=24, t=44, b=44),
                      xaxis=dict(type="log", tickvals=ticks,
                                 ticktext=[{0.25: "3M", 0.5: "6M"}.get(t, str(t)) for t in ticks]))
    return fig


def balken(namen: list, werte: list, y_titel: str, farbe: str, vergleich: Optional[list] = None,
           vergleich_name: str = "", name: str = "", stellen: int = 0, einheit: str = "", hoehe: int = 330,
           horizontal: bool = False):
    """Balken mit Wertebeschriftung; optional eine graue Vergleichsreihe (z. B. vor einem Jahr) daneben."""
    if not namen:
        return None
    fig = go.Figure()
    def spur(w, f, n, text):
        args = dict(name=n, marker=dict(color=f), text=text, textposition="outside",
                    cliponaxis=False, textfont=dict(size=12, color=FARBEN["text"]),
                    hovertemplate=f"%{{{'y' if horizontal else 'x'}}}: %{{{'x' if horizontal else 'y'}:,.{stellen}f}} "
                                  f"{einheit}<extra>{n}</extra>")
        if horizontal:
            fig.add_trace(go.Bar(y=namen, x=w, orientation="h", **args))
        else:
            fig.add_trace(go.Bar(x=namen, y=w, **args))
    if vergleich is not None:
        spur(vergleich, GRAU, vergleich_name, None)
    spur(werte, farbe, name, [zahl(w, stellen) if w is not None and w == w else "" for w in werte])
    d.stil(fig, hoehe, y_titel="" if horizontal else y_titel, x_titel=y_titel if horizontal else "")
    fig.update_layout(barmode="group", barcornerradius=4, bargap=0.28, bargroupgap=0.08, showlegend=vergleich is not None,
                      uniformtext=dict(minsize=11, mode="show"),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(size=12), traceorder="reversed"),
                      margin=dict(l=8, r=40 if horizontal else 16, t=44 if vergleich is not None else 16, b=36))
    if horizontal:
        fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
        fig.update_xaxes(tickformat=",d" if stellen == 0 else None)
    else:
        fig.update_yaxes(tickformat=",d" if stellen == 0 else None)
    return fig
