"""H2: Historie mit belegten Sperrfristen und dem ab jetzt protokollierten Makrostand.

Neue Berechnungen über faktoren.historie(). Die unveränderte A1-Reihe dient weiter
dem festgelegten Vergleich. Vor dem ersten Protokoll gibt es keine Vollhistorie
von Revisionen. Historische Veröffentlichungsdaten sind deshalb Untergrenzen.
"""
import csv
from datetime import datetime, timezone

import pandas as pd

import amtliche_daten as amt
import fx_daten as fx

PFAD = fx.DATEN / "fx_makro_verlauf.csv"
KEY = ["waehrung", "groesse", "periode"]


def termine(tabelle):
    """Echte Meldungen dürfen die bisherige Wartefrist nur verlängern."""
    grenzen = {}
    def sperre(w, k, p, tag):
        key = (w, k, pd.Timestamp(p))
        tag = pd.Timestamp(tag[:10])
        grenzen[key] = max(tag, grenzen.get(key, tag))
    for z in amt.lese():
        w = z["waehrung"]
        sperre(w, amt.REIHEN[w], z["periode"], z["publiziert"])
    pfad = fx.DATEN / "fx_freigaben.csv"
    if pfad.exists():
        with pfad.open(encoding="utf-8-sig", newline="") as f:
            for z in csv.DictReader(f):
                sperre(z["waehrung"], z["reihe"], z["periode"], z["veroeffentlicht_utc"])
    t = tabelle.copy()
    for (w, k, p), tag in grenzen.items():
        maske = (t.waehrung == w) & (t.groesse == k) & (t.periode == p) & (t.verfuegbar_ab < tag)
        t.loc[maske, "verfuegbar_ab"] = tag
    return t


def protokolliere(vorher, nachher):
    """Nur Abweichungen zwischen zwei gespeicherten CSV-Ständen. Auch Löschungen festhalten."""
    if vorher is None or vorher.empty:
        return
    a = vorher.set_index(KEY)
    b = nachher.set_index(KEY)
    diff = a.join(b.add_suffix("_neu"), how="outer")
    diff = diff[diff.wert.ne(diff.wert_neu) & ~(diff.wert.isna() & diff.wert_neu.isna())]
    if diff.empty:
        return
    diff = diff.reset_index()
    diff["gesehen_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    diff = diff[KEY + ["wert", "wert_neu", "verfuegbar_ab", "gesehen_utc"]]
    diff.to_csv(PFAD, index=False, mode="a", header=not PFAD.exists() or not PFAD.stat().st_size,
                date_format="%Y-%m-%d", float_format="%.4f", lineterminator="\n")


def staende(aktuell, freitage):
    """Rückwärts je Freitag die spätere Revision zurücknehmen, einschließlich Nachlieferungen."""
    tab = aktuell.set_index(KEY)
    neu = True
    gruppen = []
    if PFAD.exists() and PFAD.stat().st_size:
        log = pd.read_csv(PFAD, parse_dates=["periode", "verfuegbar_ab"])
        for tag, zeilen in log.groupby(log.gesehen_utc.str[:10], sort=True):
            gruppen.append((pd.Timestamp(tag), zeilen))
    for f in reversed(freitage):
        while gruppen and gruppen[-1][0] > f:
            _, zeilen = gruppen.pop()
            # Bei mehreren Änderungen am selben Tag zählt der Stand davor.
            vorher = zeilen.drop_duplicates(KEY, keep="first").set_index(KEY)
            tab = pd.concat([tab.drop(vorher.index, errors="ignore"),
                             vorher.loc[vorher.wert.notna(), tab.columns]])
            neu = True
        if neu:
            stand = termine(tab.reset_index())
            neu = False
        yield f, stand


def historie(freitage):
    import faktoren as fk
    aktuell = fx.makro_mit_zeitstempel()
    d = fk.bereite_vor(makro=aktuell)
    ergebnis, vorher = [], None
    for f, m in staende(aktuell, freitage):
        if m is not vorher:
            d["mk"] = {key: fk._reihe_bekannt(g.periode, g.verfuegbar_ab, g.wert)
                       for key, g in m.groupby(["waehrung", "groesse"])}
            vorher = m
        ergebnis.append(fk.woche(d, f))
    return pd.concat(ergebnis[::-1], ignore_index=True)


H2_DATEI = fx.DATEN / "fx_faktoren_h2.csv"


def aktualisieren():
    """Laufender Vergleich ab 2026. Gesperrte Prüfperiode und A1-Datei nicht ersetzen."""
    import faktoren as fk
    bis = fk.lies().freitag.max()
    t = fk.historie(ab="2026-01-01", bis=bis)
    if t.empty or t.freitag.max() != bis or not t.groupby("freitag").waehrung.nunique().eq(8).all():
        raise ValueError("Unvollständige H2-Reihe")
    t.to_csv(H2_DATEI, index=False, float_format="%.5g", date_format="%Y-%m-%d")
    return t
