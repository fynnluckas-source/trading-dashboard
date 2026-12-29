"""A3-v1. Eigene Wochenfotos, keine Änderung an A1, A2 oder T2."""
import csv
import json
from pathlib import Path

import pandas as pd

import ampel_a2 as a2
import ampel_foto
import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx

REGEL = "A3-v1"
START = pd.Timestamp("2027-01-01")
ARCHIV = Path(__file__).parent / "daten" / "a3_wochen.csv"
SPALTEN = [*fk.KEYS, "zb_roh", "cot_roh", "saison_roh"]


def nullregel(t):
    """Eine Woche mit Währung als Index. Gleichstände der anderen Ränge erhalten."""
    g = t.copy()
    for k in ("cot", "saison", "zb"):
        roh = g[k + "_roh"]
        g.loc[roh.isna(), k] = float("nan")
        null = roh.eq(0) & g[k].notna()
        if k == "zb":
            allein = null & g["zinsrichtung"].isna()
            g.loc[null, k] = float("nan")
        else:
            g.loc[null, k] = 0.
    g = a2.tabelle(g)
    if g[a2.NEU].notna().any():
        g.loc[allein, a2.NEU] = 0.
    return g


def auswahl(t, schwelle=3, minimum=8, nur_klar=True):
    """Aus A2-Spalten, mit oder ohne Nullregel. Nicht gewertete Währungen fehlen."""
    r = t[a2.KEYS]
    netto = (r >= fs.GRENZE_RANG).sum(axis=1) - (r <= -fs.GRENZE_RANG).sum(axis=1)
    st = {}
    for w, n in r.count(axis=1).items():
        if n >= minimum:
            v = int(netto[w])
            st[w] = dict(netto=v, ampel="long" if v >= schwelle else "short" if v <= -schwelle else "neutral")
    paare = [fs.paar(p, st) for p in fx.PAARE if all(w in st for w in p.split("/"))]
    paare = [p for p in paare if p["klar"] or (not nur_klar and p["richtung"] != "neutral")]
    paare.sort(key=lambda p: (not p["klar"], -p["abstand"], p["paar"]))
    return {w: s["ampel"] for w, s in st.items()}, [(p["paar"], p["richtung"]) for p in paare[:fs.TOP_PAARE]]


def archivieren(fak, jetzt=None, pfad=ARCHIV):
    """Nur den ersten gültigen Stand je Wochenende festhalten."""
    zeit = ampel_foto._faellig(fak, jetzt)
    if zeit is None:
        return False
    um, fr = zeit
    grenze = (fr + pd.Timedelta(days=3, hours=14)).tz_localize("Europe/Berlin")
    if fr < START or um >= grenze:
        return False
    if pfad.exists():
        with pfad.open(encoding="utf8", newline="") as datei:
            if any(z["freitag"] == str(fr.date()) for z in csv.DictReader(datei)):
                return False
    t = fak.loc[pd.to_datetime(fak.freitag) == fr].set_index("waehrung")
    if not t.index.is_unique or set(t.index) != set(fs.W):
        raise ValueError("A3 braucht genau acht eindeutige Währungszeilen")
    daten = t.loc[fs.W, SPALTEN].to_json(orient="index", double_precision=15)
    with pfad.open("a", encoding="utf8", newline="") as datei:
        writer = csv.writer(datei, lineterminator="\n")
        if not datei.tell():
            writer.writerow(["freitag", "erfasst", "regel", "code", "faktoren"])
        writer.writerow([str(fr.date()), um.isoformat(), REGEL, ampel_foto.code_stand(), daten])
    return True


def fotos(pfad=ARCHIV):
    if not pfad.exists():
        return
    gesehen = set()
    with pfad.open(encoding="utf8", newline="") as datei:
        for z in csv.DictReader(datei):
            f, um = pd.Timestamp(z["freitag"]), pd.Timestamp(z["erfasst"])
            if (z["regel"] != REGEL or f < START or f.weekday() != 4 or f in gesehen
                    or not (f.tz_localize("UTC") + pd.Timedelta(days=1) <= um
                            < (f + pd.Timedelta(days=3, hours=14)).tz_localize("Europe/Berlin"))):
                raise ValueError("Ungültiges A3-Wochenfoto")
            gesehen.add(f)
            t = pd.DataFrame.from_dict(json.loads(z["faktoren"]), orient="index", dtype=float)
            if set(t.index) != set(fs.W):
                raise ValueError("Unvollständiges A3-Wochenfoto")
            yield f, t.loc[fs.W, SPALTEN]
