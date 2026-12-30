"""Lesende A1-Gegenprobe analog P9, ohne Eingriff in die gespeicherten Stimmen."""
import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs


def aktuell(fund):
    tag = pd.Timestamp(fund["freitag"])
    # Die CSV hat nur fünf signifikante Stellen. Sie allein kann echte Unterschiede verdecken.
    original = fk.woche(fk.bereite_vor(), tag).set_index("waehrung")
    gespeichert = fk.lies().set_index("waehrung")
    gespeichert = gespeichert[gespeichert.freitag == tag].loc[fs.W]
    spalten = fk.KEYS + [k + "_roh" for k in fk.KEYS]
    if not np.allclose(original.loc[fs.W, spalten], gespeichert[spalten],
                       rtol=5.01e-5, atol=0, equal_nan=True):
        return None
    return vergleich(original)


def vergleich(original):
    probe = original.copy()
    details = {}
    for k in fk.KEYS:
        if k == "momentum":  # wie P9, kombinierter Rang
            continue
        roh = original[k + "_roh"].round(8)
        probe[k] = fk.rang_skaliert(roh)
        for w in fs.W:
            a, b = original.at[w, k], probe.at[w, k]
            if pd.isna(a) or a == b:
                continue
            mit = [x for x in fs.W if x != w and roh[x] == roh[w]]
            details.setdefault(w, []).append(dict(faktor=k, mit=mit,
                vorher=stimme(a), nachher=stimme(b)))
    neu = [dict(waehrung=w, **fs.stimmung(probe.loc[w])) for w in fs.W]
    top = [p for p in fs.paare(neu)[:fs.TOP_PAARE] if p["richtung"] != "neutral"]
    return dict(details=details, top_paare=top,
                ampeln={s["waehrung"]: s["ampel"] for s in neu})


def stimme(r):
    return "long" if r >= fs.GRENZE_RANG else "short" if r <= -fs.GRENZE_RANG else "neutral"
