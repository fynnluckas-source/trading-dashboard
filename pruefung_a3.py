"""A3-v1 nach PRUEFPROTOKOLL_A3.md. Rückblick nur auf ausdrücklichen Aufruf."""
from collections import Counter
import json

import numpy as np
import pandas as pd

import ampel_a2 as a2
import ampel_a3 as a3
import faktoren as fk
import fx_daten as fx
import pruefung_t2 as t2

BERICHT = t2.DATEN / "pruefung_a3.json"


def lage(wochen, diagnose=False):
    gruppen = {}
    for f, t in wochen:
        neu = a3.nullregel(t)
        st, paare = a3.auswahl(neu)
        gruppen[f] = {"A1": t2.auswahl(t)["T"], "A3": paare, "status": st}
        if diagnose:
            alt = a2.tabelle(t)
            for name, daten, schwelle, minimum, klar in [
                    ("A2", alt, 2, 1, False), ("nur_null", neu, 2, 1, False),
                    ("nur_schwelle", alt, 3, 1, False), ("nur_abdeckung", alt, 2, 8, False),
                    ("nur_klar", alt, 2, 1, True), ("kombiniert_mit_eher", neu, 3, 8, False),
                    ("A3", neu, 3, 8, True)]:
                stimmen, auswahl = a3.auswahl(daten, schwelle, minimum, klar)
                diagnose_woche = gruppen[f].setdefault("diagnose", {})
                diagnose_woche[name] = (stimmen, auswahl)
    return gruppen


def einzelregeln(gruppen):
    werte = {}
    for g in gruppen.values():
        basis, top = g["diagnose"]["A2"]
        for name, (st, paare) in g["diagnose"].items():
            c = werte.setdefault(name, Counter(gerichtet=0, fehlt=0, ohne_paar=0, paare=0,
                                                andere_ampel=0, andere_auswahl=0))
            c["gerichtet"] += sum(v != "neutral" for v in st.values())
            c["fehlt"] += len(fx.WAEHRUNGEN) - len(st)
            c["ohne_paar"] += int(not paare and len(st) >= 2)
            c["paare"] += len(paare)
            c["andere_ampel"] += sum(st.get(w) != basis.get(w) for w in fx.WAEHRUNGEN)
            c["andere_auswahl"] += int(paare != top)
    return werte


def vergleich(gruppen, preise, zins):
    """Ein Korb ist erst mit allen Trades reif. Echte Pausen zählen als Null."""
    plan = [(f, regel, p, r) for f, g in gruppen.items() for regel in ("A1", "A3") for p, r in g[regel]]
    sig = pd.DataFrame(plan, columns=["freitag", "gruppe", "paar", "richtung"])
    trades = t2.handel(sig, preise, zins, 4)
    koerbe = {}
    for (f, regel), teil in trades.groupby(["freitag", "gruppe"]):
        if (len(teil) == len(gruppen[f][regel]) and np.isfinite(teil.netto).all()
                and len(zins) and teil.einstieg.min() >= zins.index.min()):
            koerbe[f, regel] = float(teil.netto.mean())
    wochen, offen, luecke, zu_wenig = [], 0, 0, 0
    for f, g in sorted(gruppen.items()):
        if len(g["status"]) < 2:
            zu_wenig += 1
            continue
        if t2.erstes_fixing(preise.index, f + pd.Timedelta(days=31)) is None:
            offen += 1
            continue
        werte = [koerbe.get((f, k)) if g[k] else 0. for k in ("A1", "A3")]
        if None in werte:
            luecke += 1
            continue
        wochen.append(werte)
    n = len(wochen)
    erg = dict(fotos=len(gruppen), wochen=n, offen=offen, luecke=luecke, zu_wenig=zu_wenig,
               differenz=None, spanne=None)
    for i, k in enumerate(("A1", "A3")):
        listen = [g[k] for g in gruppen.values() if len(g["status"]) >= 2]
        mehrfach = sum(len({w for p, _ in ps for w in p.split("/")}) < 2 * len(ps) for ps in listen)
        erg[k] = dict(aktiv=sum(bool(ps) for ps in listen), pause=listen.count([]),
                      paare=sum(map(len, listen)), mehrfach=mehrfach,
                      netto=round(float(np.mean([w[i] for w in wochen])), 4) if n else None)
    if n:
        diff = np.subtract(*np.array(wochen).T[::-1])
        erg["differenz"] = round(float(diff.mean()), 4)
        if n >= 26:
            boot = t2.ps.block_bootstrap(diff, t2.BLOCK, t2.ZIEHUNGEN, t2.SEED)
            erg["spanne"] = np.quantile(boot, [.025, .975]).round(4).tolist()
    gerichtet = gleich = vergleichbar = verfuegbar = 0
    for f, g in gruppen.items():
        spaeter = gruppen.get(f + pd.Timedelta(weeks=4), {}).get("status", {})
        verfuegbar += len(g["status"])
        for w, v in g["status"].items():
            if v != "neutral":
                gerichtet += 1
                if w in spaeter:
                    vergleichbar += 1
                    gleich += int(v == spaeter[w])
    erg.update(gerichtet=gerichtet, verfuegbar=verfuegbar, gleich=gleich, vergleichbar=vergleichbar)
    return erg


def rueckblick(fak=None):
    if fak is None:
        fak = fk.historie(ab=t2.SIGNAL_AB, bis=t2.ENDE)
    daten = lage(((f, t.set_index("waehrung")) for f, t in fak.groupby("freitag")), diagnose=True)
    bericht = vergleich(daten, t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen())
    bericht.update(regel=a3.REGEL, einzelregeln=einzelregeln(daten))
    return bericht


def fuer_seite(heute, pfad=a3.ARCHIV):
    daten = lage(a3.fotos(pfad))
    v = vergleich(daten, t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen())
    faellig = pd.date_range(a3.START, pd.Timestamp(heute) - pd.Timedelta(days=4), freq="W-FRI")
    v["fehlend"] = len(set(faellig) - set(daten))
    return {"vor": v, "historie": json.loads(BERICHT.read_text("utf8")) if BERICHT.exists() else None}


if __name__ == "__main__":
    if BERICHT.exists():
        raise SystemExit("A3-Rückblick bereits vorhanden.")
    ergebnis = rueckblick()
    with BERICHT.open("x", encoding="utf8") as datei:
        json.dump(ergebnis, datei, ensure_ascii=False, indent=2, allow_nan=False)
