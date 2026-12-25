"""BIS-Komplettdatei als zweiter Weg, wenn die BIS-Schnittstelle ausfällt (seit 25.12.2026).

Dieselbe amtliche Quelle und dieselben Reihen (WS_CBPOL, WS_EER), nur als Gesamtdownload von data.bis.org/bulkdownload.
Keine neue Quelle für die Ampel. Wird nur geladen, wenn der normale Abruf scheitert, und je Lauf höchstens einmal je Datei.
"""
import csv
import io
import zipfile
from functools import lru_cache

import pandas as pd

import quellen_http

URL = "https://data.bis.org/static/bulk/{name}_csv_flat.zip"


def filtere(zip_bytes, bedingung, laender):
    """Riesige CSV zeilenweise lesen und nur die passenden Reihen behalten. bedingung: {Spalte: Code}.
    Ergebnis wie von der Schnittstelle: REF_AREA, TIME_PERIOD, OBS_VALUE."""
    aus = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        with z.open(z.namelist()[0]) as roh:
            kopf = [s.split(":")[0] for s in next(csv.reader([roh.readline().decode("utf-8-sig")]))]
            i = {s: kopf.index(s) for s in ("REF_AREA", "TIME_PERIOD", "OBS_VALUE", *bedingung)}
            letzte = max(i.values())
            marken = [f",{land}: ".encode() for land in laender]        # schneller Vorfilter, geprüft wird danach genau
            for zeile in roh:
                if not any(m in zeile for m in marken):
                    continue
                f = next(csv.reader([zeile.decode("utf-8")]), [])
                if len(f) <= letzte:                                    # Fortsetzung eines mehrzeiligen Textfelds
                    continue
                code = {s: f[n].split(":")[0] for s, n in i.items()}
                if code["REF_AREA"] in laender and code["TIME_PERIOD"] and all(code[s] == c for s, c in bedingung.items()):
                    aus.append((code["REF_AREA"], code["TIME_PERIOD"], f[i["OBS_VALUE"]]))
    d = pd.DataFrame(aus, columns=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"])
    fehlt = set(laender) - set(d["REF_AREA"])
    if fehlt:
        raise RuntimeError(f"BIS-Komplettdatei: Länder fehlen {sorted(fehlt)}")
    d["OBS_VALUE"] = pd.to_numeric(d["OBS_VALUE"], errors="coerce")
    return d.drop_duplicates(["REF_AREA", "TIME_PERIOD"], keep="last")


@lru_cache(maxsize=None)
def _lade(name, bedingung, laender):
    r = quellen_http.holen(URL.format(name=name), timeout=120)
    r.raise_for_status()
    return filtere(r.content, dict(bedingung), laender)


def leitzinsen(laender):
    return _lade("WS_CBPOL", (("FREQ", "D"),), tuple(laender)).copy()


def real_effektiv(laender):
    return _lade("WS_EER", (("FREQ", "M"), ("EER_TYPE", "R"), ("EER_BASKET", "B")), tuple(laender)).copy()
