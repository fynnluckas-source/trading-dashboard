"""P7 · Ergänzende Auswahl, rein lesend. Keine Änderung der Rangliste."""
from itertools import combinations
from math import isfinite

import numpy as np
import pandas as pd

import faktoren as fk
import fx_daten as fx
import pruefung_t2 as t2

GRENZE = 0.70
FENSTER = (30, 90)


def marktwerte(kurse, heute):
    tag = pd.Timestamp(heute).normalize()
    k = kurse[(kurse.index <= tag) & (kurse.verfuegbar_ab <= tag)].sort_index().tail(31)
    if len(k) != 31 or (tag - k.index[-1]).days > 7:
        return {}
    aus = {}
    for paar in fx.PAARE:
        preis = fx.paar(k, paar)
        if not (np.isfinite(preis) & (preis > 0)).all():
            continue
        vol = float(np.log(preis).diff().std() * 100)
        if not isfinite(vol) or vol <= 0:
            continue
        spread = t2.spread_pips(paar)
        anteil = 100 * spread * t2.pip(paar) / float(preis.iloc[-1])
        aus[paar] = dict(vol=vol, spread=spread, anteil=anteil, relativ=anteil/vol)
    return aus


def zusammen(a, b, korr):
    """Negative und positive starke Abhängigkeit ausschließen."""
    if set(a["paar"].split("/")) & set(b["paar"].split("/")):
        return None
    i, j = (korr["paare"].index(c["paar"]) for c in (a, b))
    werte = [korr[str(n)][i][j] for n in FENSTER]
    if any(v is None or not isfinite(v) or abs(v) >= GRENZE for v in werte):
        return None
    vorzeichen = 1 if a["richtung"] == b["richtung"] else -1
    return dict(a=a["paar"], b=b["paar"], werte=[vorzeichen*v for v in werte])


def auswahl(fund, markt, korr):
    if not fund or not markt or not korr or not corr_ok(korr):
        return None
    voll = {w["waehrung"] for w in fund["waehrungen"] if w["faktoren"] == len(fk.KEYS)}
    kandidaten = [dict(p, **markt[p["paar"]]) for p in fund["paare"]
                  if p["richtung"] in ("long", "short") and p["paar"] in markt
                  and p["paar"] in korr["paare"] and set(p["paar"].split("/")) <= voll]
    beste, gewinner, vergleiche = None, (), []
    for n in range(1, min(3, len(kandidaten))+1):
        for gruppe in combinations(kandidaten, n):
            paare = [zusammen(a, b, korr) for a, b in combinations(gruppe, 2)]
            if None in paare:
                continue
            maximum = max((abs(v) for p in paare for v in p["werte"]), default=0.)
            rang = (-sum(p["klar"] for p in gruppe), -n, -sum(p["abstand"] for p in gruppe),
                    maximum, sum(p["relativ"] for p in gruppe), tuple(sorted(p["paar"] for p in gruppe)))
            if beste is None or rang < beste:
                beste, gewinner, vergleiche = rang, gruppe, paare
    belegt = {w for p in gewinner for w in p["paar"].split("/")}
    ersatz = []
    for p in fund["top_paare"]:
        if any(g["paar"] == p["paar"] for g in gewinner):
            continue
        gemeinsam = sorted(belegt.intersection(p["paar"].split("/")))
        if p["paar"] not in markt or not set(p["paar"].split("/")) <= voll:
            grund = "Daten unvollständig"
        elif gemeinsam:
            grund = ", ".join(gemeinsam) + " bereits vertreten"
        else:
            grund = "andere Kombination bevorzugt oder Gleichlauf zu hoch bzw. unklar"
        ersatz.append(dict(paar=p["paar"], grund=grund))
    return dict(stand=korr["stand"], liste=list(gewinner), vergleich=vergleiche, ersatz=ersatz,
                grenze=GRENZE, kandidaten=len(kandidaten))


def corr_ok(corr):
    return bool(corr.get("stand") and corr.get("paare") and all(str(n) in corr for n in FENSTER))


def fuer_seite(fund, vergleich, korr, heute):
    if not fund or not korr:
        return None
    markt = marktwerte(fx.lies_kurse(), heute)
    fak = fk.lies()
    z = fak[fak.freitag == pd.Timestamp(fund["freitag"])].set_index("waehrung").carry_roh
    aus = {}
    for key, stand in (("a1", fund), ("w1", vergleich)):
        s = auswahl(stand, markt, korr)
        if s:
            for p in s["liste"]:
                diff = z.get(p["stark"], np.nan) - z.get(p["schwach"], np.nan)
                p["kosten"] = float(p["anteil"] + (100*t2.SWAP_AUFSCHLAG - diff)*28/360) if isfinite(diff) else None
        aus[key] = s
    return aus
