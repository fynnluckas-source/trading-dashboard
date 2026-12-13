"""Deskriptiver Vergleich klarer A1-Paare. Keine Handelskosten, kein Forward-Test."""
from pathlib import Path

import numpy as np
import pandas as pd

import fundamental_seite as fs

DATEN = Path(__file__).resolve().parent / "daten"


def vergleich():
    kurse = pd.read_csv(DATEN / "fx_kurse.csv", index_col="datum", parse_dates=["datum"])
    kurse = kurse.sort_index().loc["2011":"2025"]
    kurse["EUR"] = 1.
    fak = pd.read_csv(DATEN / "fx_faktoren.csv", parse_dates=["freitag"])
    fak = fak[fak.freitag.dt.year.between(2011, 2025)]
    ergebnis = []
    wochen = []
    for tag, t in fak.groupby("freitag"):
        start = tag + pd.Timedelta(days=3)
        if start + pd.Timedelta(weeks=4) > kurse.index.max():
            continue
        wochen.append(tag)
        liste = fs.waehrungen(t.set_index("waehrung"))
        status = {w["waehrung"]: w["stabilitaet"]["urteil"] for w in liste}
        punkte = kurse.reindex([start + pd.Timedelta(weeks=h) for h in (0, 1, 2, 4)], method="bfill")
        for p in fs.paare(liste):
            if not p["klar"]:
                continue
            a, b = p["paar"].split("/")
            gruppe = ("Teil" if not (status[a] and status[b]) else
                      "knapp" if "knapp" in (status[a], status[b]) else "stabil")
            preis = (punkte[b] / punkte[a]).to_numpy()
            if np.isfinite(preis).all():
                r = (preis[1:] / preis[0] - 1) * 100 * fs.STUFE[p["richtung"]]
                ergebnis.append((tag, gruppe, *r))
    daten = pd.DataFrame(ergebnis, columns=["tag", "gruppe", 1, 2, 4])
    print(len(wochen), "Wochen", daten.groupby("gruppe").size().to_dict())
    mittel = daten.groupby(["tag", "gruppe"])[[1, 2, 4]].mean()
    print(mittel.groupby("gruppe").mean(), mittel.groupby("gruppe").size())
    diff = mittel.xs("stabil", level="gruppe") - mittel.xs("knapp", level="gruppe")
    print("Gemeinsame Wochen", len(diff.dropna()), diff.mean())
    # Acht aufeinanderfolgende Wochen pro Block, zusammen für alle Paare und Horizonte.
    x = diff.reindex(wochen).to_numpy()
    rng = np.random.default_rng(42)
    starts = rng.integers(len(x), size=(5000, (len(x)+7)//8, 1))
    idx = ((starts + np.arange(8)) % len(x)).reshape(5000, -1)[:, :len(x)]
    print("95 % Blockbootstrap", np.percentile(np.nanmean(x[idx], axis=1), [2.5, 97.5], axis=0))


if __name__ == "__main__":
    vergleich()
