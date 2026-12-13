"""Ampel A2-v1: bereinigte Ampel nach PRUEFPROTOKOLL_A2.md (eingefroren 13.12.2026, Verbesserungsplan Punkt 3).

Unterschied zu A1-v1: Zentralbank-Bias (zb) und Zinsrichtung zählen nicht mehr als zwei Stimmen, sondern zusammen als ein
Faktor "Zinsausblick". Er ist der Durchschnitt ihrer skalierten Ränge (fehlt einer, zählt der andere allein), danach neu
über die 8 Währungen gerangt, so wie beim Momentum aus 3 und 12 Monaten. Alles andere wie A1: Stimme ab Rang ±0,43,
Ampel ab 2 Stimmen Vorsprung, Paare und Top-Auswahl nach fundamental_seite.

A2 ersetzt A1 nicht. Die Seite zeigt weiter A1, A2 läuft daneben (Archiv, Vorwärtstest, Hinweis in den Details).
Dieses Modul hängt nur von faktoren ab, damit fundamental_seite es nutzen kann.
"""
import pandas as pd

import faktoren as fk

REGEL = "A2-v1"
PROTOKOLL = "PRUEFPROTOKOLL_A2.md"
ZUSAMMEN = ("zb", "zinsrichtung")
NEU = "zinsausblick"
NAME = "Zinsausblick (Zentralbank-Bias und Zinsrichtung)"
KEYS = [NEU if k == "zb" else k for k in fk.KEYS if k != "zinsrichtung"]       # 10 Faktoren, Reihenfolge wie A1
FAKTOREN = [(NEU, NAME) if k == "zb" else (k, n) for k, n in fk.FAKTOREN if k != "zinsrichtung"]
VORWAERTS_AB = "2026-12-18"              # erstes Wochenende nach dem Einfrieren (Signal-Freitag)


def zinsausblick_woche(t):
    """Ein Freitag (Währung als Index): (Rohwert = Durchschnitt der beiden Ränge, skalierter Rang neu gerangt)."""
    roh = t[list(ZUSAMMEN)].astype(float).mean(axis=1, skipna=True)
    return roh, fk.rang_skaliert(roh.reindex(fk.WAEHRUNGEN))


def tabelle(fak):
    """Faktor-Tabelle (eine oder mehrere Wochen, Spalten wie fx_faktoren.csv) um zinsausblick und zinsausblick_roh ergänzen."""
    if "waehrung" not in fak.columns:                     # eine Woche, Währung als Index
        t = fak.copy()
        roh, rang = zinsausblick_woche(t.reindex(fk.WAEHRUNGEN))
        t[NEU + "_roh"], t[NEU] = roh.reindex(t.index), rang.reindex(t.index)
        return t
    teile = []
    for _, g in fak.groupby("freitag", sort=True):
        g = g.set_index("waehrung")
        roh, rang = zinsausblick_woche(g.reindex(fk.WAEHRUNGEN))
        g = g.assign(**{NEU + "_roh": roh.reindex(g.index), NEU: rang.reindex(g.index)})
        teile.append(g.reset_index())
    return pd.concat(teile, ignore_index=True) if teile else fak.assign(**{NEU + "_roh": pd.Series(dtype=float), NEU: pd.Series(dtype=float)})
