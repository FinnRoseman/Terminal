"""Speichert ausgewählte Eingaben dauerhaft im Browser (localStorage), damit sie nach dem Neuladen wieder da sind.

Gespeichert wird nur auf dem Gerät, in dem Browser, mit dem du das Terminal öffnest: die Watchlist, Mein Depot,
die Steuer-Einstellungen, die Käufe im Steuerrechner und die ETF-Zuordnungen im Klumpenrisiko-Check.

Ablauf:
1. Im ersten Durchlauf einer Sitzung liest eine kleine Komponente (browser_speicher/index.html) den gespeicherten
   Stand und gibt ihn an Python zurück. ``laden()`` übernimmt ihn in den Session State.
2. Am Ende jedes Durchlaufs schreibt ``sichern()`` den aktuellen Stand zurück, wenn er sich geändert hat.
   Geschrieben wird erst, nachdem gelesen wurde – sonst würde der leere Anfangszustand die Daten überschreiben.

Die Funktionen ``stand`` und ``anwenden`` kommen ohne Streamlit aus und sind getestet.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime

SCHLUESSEL = "finanzterminal.v1"
LISTEN = ("watchlist", "steuer_kaeufe", "depot_kaeufe", "rente_versicherungen", "rente_mieten", "rente_depots")  # Session-State-Einträge, die als Ganzes gespeichert werden
PRAEFIXE = ("tt_st_", "tt_kr_", "tt_re_")  # Eingabefelder: Steuern, ETF-Zuordnung im Klumpenrisiko-Check, Rente
ZURUECKSETZEN = {"steuer_kaeufe": ("te_kaeufe_start", "te_kaeufe"), "depot_kaeufe": ("te_depot_start", "te_depot"),
                 "rente_versicherungen": ("te_re_vers_start", "te_re_vers"),
                 "rente_mieten": ("te_re_miete_start", "te_re_miete"),
                 "rente_depots": ("te_re_depot_start", "te_re_depot")}  # abhängige Einträge neu aufbauen

GELADEN = "_speicher_geladen"
AUS = "_speicher_aus"
ZULETZT = "_speicher_zuletzt"
_ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_speicher")
_komponente = None


# ----------------------------------------------------------------------------
# Reine Logik (testbar)
# ----------------------------------------------------------------------------
def _jsonfaehig(wert):
    if type(wert).__name__ in ("NAType", "NaTType"):  # pandas-Lücken (pd.NA, pd.NaT)
        return None
    if isinstance(wert, (date, datetime)):
        return wert.isoformat()[:10]
    if isinstance(wert, dict):
        return {str(k): _jsonfaehig(v) for k, v in wert.items()}
    if isinstance(wert, (list, tuple)):
        return [_jsonfaehig(v) for v in wert]
    if isinstance(wert, float) and wert != wert:  # NaN
        return None
    if wert is None or isinstance(wert, (str, int, float, bool)):
        return wert
    try:  # numpy-Zahlen, pandas-Zeitstempel
        return _jsonfaehig(wert.item())
    except Exception:
        return str(wert)


def stand(zustand) -> dict:
    """Der zu speichernde Stand aus dem Session State (oder einem gewöhnlichen dict)."""
    werte = {}
    for k in list(zustand.keys()):
        if isinstance(k, str) and k.startswith(PRAEFIXE):
            werte[k] = _jsonfaehig(zustand[k])
    out = {"werte": werte}
    for k in LISTEN:
        if k in zustand:
            out[k] = _jsonfaehig(zustand[k])
    return out


def anwenden(daten: dict, zustand) -> None:
    """Gespeicherten Stand übernehmen. Die Watchlist wird zusammengeführt, alles andere ersetzt."""
    if not isinstance(daten, dict):
        return
    wl = daten.get("watchlist")
    if isinstance(wl, list):
        bisher = list(zustand.get("watchlist", []))
        zustand["watchlist"] = [t for t in wl if isinstance(t, str)] + [t for t in bisher if t not in wl]
    for k in LISTEN:
        if k == "watchlist" or k not in daten:
            continue
        zustand[k] = daten[k]
        for abhaengig in ZURUECKSETZEN.get(k, ()):
            if abhaengig in zustand:
                del zustand[abhaengig]
    for k, v in (daten.get("werte") or {}).items():
        if isinstance(k, str) and k.startswith(PRAEFIXE) and v is not None:
            zustand[k] = v


def als_text(zustand) -> str:
    return json.dumps(stand(zustand), sort_keys=True, ensure_ascii=False)


def schreib_skript(text: str) -> str:
    """Kleines Skript, das den Stand in den localStorage schreibt (sicher gegen </script> im Text)."""
    wert = json.dumps(text).replace("</", "<\\/")
    return (f"<script>try{{window.localStorage.setItem({json.dumps(SCHLUESSEL)},{wert});}}"
            f"catch(e){{}}</script>")


# ----------------------------------------------------------------------------
# Anbindung an Streamlit
# ----------------------------------------------------------------------------
def laden() -> None:
    """Einmal je Sitzung: gespeicherten Stand aus dem Browser holen. Zu Beginn jedes Durchlaufs aufrufen."""
    import streamlit as st
    import streamlit.components.v1 as components

    global _komponente
    # Den Behälter immer anlegen, auch wenn schon gelesen wurde: Fiele er weg, verschöben sich alle folgenden
    # Elemente, und Streamlit baute die Seite neu auf (Reiter springen zurück, die Seite nach oben).
    behaelter = st.container(key="io_leser")
    if st.session_state.get(GELADEN):
        return
    if _komponente is None:
        _komponente = components.declare_component("browser_speicher", path=_ORDNER)
    with behaelter:
        antwort = _komponente(schluessel=SCHLUESSEL, key="io_lesen", default=None)
    if not isinstance(antwort, dict):
        return  # Browser hat noch nicht geantwortet; die Komponente löst gleich einen neuen Durchlauf aus
    st.session_state[GELADEN] = True
    if not antwort.get("ok"):
        st.session_state[AUS] = True
        return
    try:
        daten = json.loads(antwort.get("daten") or "{}")
    except (TypeError, ValueError):
        daten = {}
    anwenden(daten, st.session_state)
    st.session_state[ZULETZT] = als_text(st.session_state)


def sichern() -> None:
    """Am Ende eines Durchlaufs: geänderten Stand in den Browser schreiben."""
    import streamlit as st
    import streamlit.components.v1 as components

    behaelter = st.container(key="io_schreiber")  # immer anlegen, siehe laden()
    if not st.session_state.get(GELADEN) or st.session_state.get(AUS):
        return
    text = als_text(st.session_state)
    if text == st.session_state.get(ZULETZT):
        return
    st.session_state[ZULETZT] = text
    with behaelter:
        components.html(schreib_skript(text), height=0)


def verfuegbar() -> bool:
    """False, wenn der Browser das Speichern verweigert (z. B. privates Fenster mit gesperrtem Speicher)."""
    import streamlit as st
    return not st.session_state.get(AUS)
