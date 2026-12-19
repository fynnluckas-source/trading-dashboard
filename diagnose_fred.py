"""Vergleicht FRED-Daten mit den zuletzt gespeicherten Beobachtungen."""
import os
import time
import pandas as pd

import config
import fred_daten
import makro
import umfeld


def bestand():
    kurse = pd.read_csv("daten/kurse_tag.csv", index_col=0)
    for name, cfg in config.MAERKTE.items():
        if cfg["fred"]:
            yield cfg["fred"], kurse[name].dropna().index[-1], "D"
    zins = pd.read_csv("daten/zinsen.csv", index_col=0)
    yield "DGS2", zins.US2Y.dropna().index[-1], "D"
    archiv = umfeld.lade_archiv()
    for name, (quelle, code, *_) in umfeld.REIHEN.items():
        if quelle == "fred":
            yield code, str(archiv.loc[archiv.reihe == name, "datum"].max().date()), "D"
    tab = makro.lade()
    for land, code in [("US","CPIAUCNS"), ("US","UNRATE"), ("JP","LRHUTTTTJPM156S"),
                       ("CH","LRHUTTTTCHQ156S"), ("AU","LRHUTTTTAUM156S"),
                       ("CA","LRHUTTTTCAM156S"), ("NZ","LRHUTTTTNZQ156S")]:
        s = makro.serie(tab, land, "inflation" if code == "CPIAUCNS" else "arbeitslos")
        yield code, str(s.index[-1].date()), "Q" if land in ("CH","NZ") else "M"


if __name__ == "__main__":
    failed = False
    for api in (False, True):
        if api and not os.getenv("FRED_API_KEY"):
            print("API ausgelassen: Secret fehlt")
            break
        source = "API" if api else "CSV"
        cache = {}
        for code, old, freq in bestand():
            try:
                if code not in cache:
                    time.sleep(0.7)
                    cache[code] = fred_daten.abruf(code, api)
                day, value = cache[code].splitlines()[-1].split(",")
                new = str(pd.Period(day, freq=freq).end_time.date())
                status = "NEU" if new > old else "GLEICH" if new == old else "AELTER"
                print(source, code, old, new, value, status)
                if new < old:
                    failed = True
            except RuntimeError as error:
                print(source, code, old, error)
                if api or not os.getenv("FRED_API_KEY"):
                    failed = True
    raise SystemExit(int(failed))
