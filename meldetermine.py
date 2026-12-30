"""Lesende P9-Gegenprobe zur aktuellen A1-Auswahl."""
import csv

import pandas as pd

import amtliche_daten as amt
import datenbasis_p9 as p9
import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import rueckblick


def meldungen():
    daten = {}
    def merke(w, k, periode, tag):
        key = (w, k, pd.Timestamp(periode))
        datum = pd.Timestamp(tag[:10])
        daten[key] = max(datum, daten.get(key, datum))

    for z in amt.lese():
        merke(z["waehrung"], amt.REIHEN[z["waehrung"]], z["periode"], z["publiziert"])
    with (fx.DATEN / "fx_freigaben.csv").open(encoding="utf-8-sig", newline="") as f:
        for z in csv.DictReader(f):
            merke(z["waehrung"], z["reihe"], z["periode"], z["veroeffentlicht_utc"])
    return daten


def fristen(m, streng, tag, belege):
    zeilen = []
    for (w, k), gruppe in m[m.verfuegbar_ab <= tag].groupby(["waehrung", "groesse"]):
        z = gruppe.sort_values("periode").iloc[-1]
        datum = belege.get((w, k, z.periode))
        if (w, k) not in p9.WARTEN and datum is None:
            continue
        t = streng[(streng.waehrung == w) & (streng.groesse == k)]
        neu = t.loc[t.periode == z.periode, "verfuegbar_ab"]
        verwendbar = t.loc[t.verfuegbar_ab <= tag, "periode"].max()
        def iso(x):
            return x.strftime("%Y-%m-%d") if pd.notna(x) else None
        zeilen.append(dict(w=w, k=k, periode=iso(z.periode), a1=iso(z.verfuegbar_ab),
                           meldung=iso(datum), streng=iso(neu.max()), periode_neu=iso(verwendbar)))
    return zeilen


def vergleich(original, probe):
    if any(not t.index.is_unique or set(t.index) != set(fs.W) for t in (original, probe)):
        raise ValueError("Unvollständige Währungsliste")
    neu = [dict(waehrung=w, **fs.stimmung(probe.loc[w])) for w in fs.W]
    top = [p for p in fs.paare(neu)[:fs.TOP_PAARE] if p["richtung"] != "neutral"]
    details = {}
    for w in fs.W:
        for k in fk.KEYS:
            a, b = original.at[w, k], probe.at[w, k]
            if a != b and not (pd.isna(a) and pd.isna(b)):
                details.setdefault(w, []).append(k)
    return dict(details=details, top_paare=top, ampeln={s["waehrung"]: s["ampel"] for s in neu})


def aktuell(fund):
    if not amt.DATEI.is_file() or not rueckblick.PFAD.is_file():
        raise ValueError("Melde- oder Revisionsarchiv fehlt")
    tag = pd.Timestamp(fund["freitag"])
    m = fx.makro_mit_zeitstempel()
    _, stand = next(rueckblick.staende(m, [tag]))
    streng = p9.strenge_makro(stand)
    alt = fk.lies()
    original = alt[alt.freitag == tag].set_index("waehrung")
    probe = p9.historie([tag]).set_index("waehrung")
    # Die A1-Datei speichert fünf signifikante Stellen. Beide Ränge gleich präzise vergleichen.
    for k in fk.KEYS:
        probe[k] = probe[k].map(lambda v: float(format(v, ".5g")))
    return dict(fristen=fristen(m, streng, tag, meldungen()), **vergleich(original, probe))
