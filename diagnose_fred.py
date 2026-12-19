"""Vergleicht FRED-Daten mit den zuletzt gespeicherten Beobachtungen."""
import pandas as pd

import config
import makro
import umfeld


def bestand():
    kurse = pd.read_csv("daten/kurse_tag.csv", index_col=0)
    for name, cfg in config.MAERKTE.items():
        if cfg["fred"]:
            yield cfg["fred"], kurse[name].dropna().index[-1]
    zins = pd.read_csv("daten/zinsen.csv", index_col=0)
    yield "DGS2 Zinsen", zins.US2Y.dropna().index[-1]
    archiv = umfeld.lade_archiv()
    for name, (quelle, code, *_) in umfeld.REIHEN.items():
        if quelle == "fred":
            yield code, str(archiv.loc[archiv.reihe == name, "datum"].max().date())
    tab = makro.lade()
    for land, code in [("US","CPIAUCNS"), ("US","UNRATE"), ("JP","LRHUTTTTJPM156S"),
                       ("CH","LRHUTTTTCHQ156S"), ("AU","LRHUTTTTAUM156S"),
                       ("CA","LRHUTTTTCAM156S"), ("NZ","LRHUTTTTNZQ156S")]:
        s = makro.serie(tab, land, "inflation" if code == "CPIAUCNS" else "arbeitslos")
        yield code, str(s.index[-1].date())


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    path = Path(sys.argv[1])
    daten = dict(bestand())
    if not path.exists():
        path.write_text(json.dumps(daten))
    else:
        vorher = json.loads(path.read_text())
        for code, tag in daten.items():
            alt = vorher[code]
            status = "NEU" if tag > alt else "GLEICH" if tag == alt else "AELTER"
            print(f"Archiv {code}: {alt} -> {tag} {status}")
            if tag < alt:
                raise RuntimeError(f"{code}: Beobachtungstag zurückgefallen")
