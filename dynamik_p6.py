"""Separater Rückblick nach DYNAMIK_P6.md."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_t2 as t2

PFAD = Path(__file__).parent / "daten" / "dynamik_p6.json"
WOCHEN = (1, 2, 4)
TAGE = pd.date_range(t2.SIGNAL_AB, t2.ENDE, freq="W-FRI")
START = TAGE[0] - pd.Timedelta(weeks=max(WOCHEN))


def netto(fak):
    x = fak.set_index(["freitag", "waehrung"])[fk.KEYS]
    n = (x >= fs.GRENZE_RANG).sum(axis=1) - (x <= -fs.GRENZE_RANG).sum(axis=1)
    t = n.where(np.isfinite(x).all(axis=1)).unstack().reindex(columns=t2.W)
    if not t.index.equals(pd.date_range(START, TAGE[-1], freq="W-FRI")):
        raise ValueError("Unvollständiges Wochenraster")
    return t


def signale(t, wochen):
    if not t.index.equals(pd.date_range(t.index.min(), t.index.max(), freq="W-FRI")):
        raise ValueError("Fehlender Freitag")
    richtung = np.sign(t).where(t.abs() >= fs.MEHRHEIT, 0).where(t.notna())
    fenster = richtung.rolling(wochen + 1).sum()
    aktiv = (richtung != 0) & fenster.notna()
    neu = aktiv & richtung.ne(richtung.shift(wochen))
    alt = aktiv & fenster.abs().eq(wochen + 1)
    zeilen = []
    for paar in fx.PAARE:
        a, b = paar.split("/")
        gleich = t[a].eq(t[b])
        for x, y, vz in ((a, b, 1), (b, a, -1)):
            for f in t.index[gleich & neu[x] & alt[y]]:
                r = "long" if vz * richtung.at[f, x] > 0 else "short"
                zeilen.append((f, "P6", paar, r))
    return pd.DataFrame(zeilen, columns=["freitag", "gruppe", "paar", "richtung"])


def unsicherheit(werte):
    # Gleicher Seed bei beiden Aufrufen zieht dieselben Kalenderblöcke.
    def ziehen(x):
        return t2.ps.block_bootstrap(x, t2.BLOCK, t2.ZIEHUNGEN, t2.SEED)
    anteil = ziehen(werte.notna().astype(float))
    gueltig = anteil > 1e-10
    boot = ziehen(werte.fillna(0))[gueltig] / anteil[gueltig]
    m = werte.mean()
    p = (1 + np.count_nonzero(abs(boot - m) >= abs(m))) / (len(boot) + 1)
    return np.quantile(boot, [.025, .975]).round(4).tolist(), p


def auswerten(fak):
    t = netto(fak)
    preise, zins = t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen()
    erg, p = [], {}
    for i in WOCHEN:
        sig = t2.zeitraum(signale(t, i), t2.SIGNAL_AB, t2.ENDE)
        tr = t2.handel(sig, preise, zins, t2.HAUPT_WOCHEN)
        if tr.empty or len(sig) != len(tr) or not np.isfinite(tr.netto).all():
            raise ValueError("Fehlende Handelsdaten")
        w = t2.je_woche(tr)
        spanne, p[i] = unsicherheit(w.netto.reindex(TAGE))
        teile = [round(float(w.netto.loc[a:b].mean()), 4) for a,b in t2.TEILZEITRAEUME]
        erg.append(dict(rueckblick=i, wochen=len(w), paare=len(tr), spanne=spanne, teile=teile,
                        brutto=round(float(w.brutto.mean()), 4), netto=round(float(w.netto.mean()), 4)))
    holm = t2.ps.holm(p)
    for z in erg:
        z["p_holm"] = round(float(holm[z["rueckblick"]]), 5)
    return erg


def speichern(fak):
    text = json.dumps(auswerten(fak), allow_nan=False, indent=2)
    with PFAD.open("x", encoding="utf8") as datei:
        datei.write(text + "\n")


if __name__ == "__main__":
    if PFAD.exists():
        raise SystemExit("P6 liegt bereits vor.")
    speichern(fk.historie(ab=START, bis=t2.ENDE))
