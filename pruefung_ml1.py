"""P8: Lernmodell ML1-v1 gegen A1, A2, A3 und einfache Regeln, genau nach PRUEFPROTOKOLL_ML1.md (29.12.2026).

Ausschließlich lesend. Kein Einfluss auf Ampel, Archive oder Vorwärtstests.
Start: .venv/Scripts/python.exe pruefung_ml1.py   (rechnet genau einmal, überschreibt kein Ergebnis)
"""
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import ampel_a2 as a2
import ampel_a3 as a3
import datenbasis_p9 as p9
import faktoren as fk
import fx_daten as fx
import pruefung_score as ps
import pruefung_t2 as t2

HIER = Path(__file__).parent
PROTOKOLL = HIER / "PRUEFPROTOKOLL_ML1.md"
PFAD = HIER / "daten" / "pruefung_ml1.json"
W = fx.WAEHRUNGEN
JAHRE = range(2014, 2026)
BAEUME, LERNRATE, BLATT = 100, 0.05, 0.05
WOCHEN = 4
ZUFALLSLAEUFE = 20
NAMEN = {"ML1": "Lernmodell ML1", "A1": "Ampel A1", "A2": "Ampel A2", "A3": "Ampel A3", **t2.VARIANTEN,
         "ridge": "Lineares Modell (Ridge)"}
TEILE = (("2014-01-01", "2019-12-31"), ("2020-01-01", "2025-12-31"))


# ---------------------------------------------------------------- Bäume

def _teilung(stufen, werte, r, zeilen, minimum):
    """Beste Teilung "Wert <= Grenze" nach quadratischem Fehler. Bei Gleichstand der erste Faktor, die kleinste Grenze."""
    beste, y = None, r[zeilen]
    n, s = len(zeilen), y.sum()
    for j, w in enumerate(werte):
        if len(w) < 2:
            continue
        b = stufen[zeilen, j]
        nl = np.cumsum(np.bincount(b, minlength=len(w)))[:-1]
        sl = np.cumsum(np.bincount(b, y, minlength=len(w)))[:-1]
        ok = (nl >= minimum) & (n - nl >= minimum)
        if not ok.any():
            continue
        gewinn = np.where(ok, sl ** 2 / np.maximum(nl, 1) + (s - sl) ** 2 / np.maximum(n - nl, 1) - s ** 2 / n, -np.inf)
        i = int(np.argmax(gewinn))
        if gewinn[i] > 1e-15 and (beste is None or gewinn[i] > beste[0] * (1 + 1e-9)):
            beste = (float(gewinn[i]), j, i)
    return beste


def lerne(X, y, baeume=BAEUME, rate=LERNRATE, blatt=BLATT):
    """Rückgabe: (Startwert, Bäume). Ein Baum ist ein Blattwert oder (Faktor, Grenze, links, rechts)."""
    X = np.round(X, 6)
    werte = [np.unique(X[:, j]) for j in range(X.shape[1])]
    stufen = np.column_stack([np.searchsorted(w, X[:, j]) for j, w in enumerate(werte)])
    minimum = int(np.ceil(blatt * len(y)))
    start = float(y.mean())
    r, wald, nutzen = y - start, [], np.zeros(X.shape[1])

    def wachse(zeilen, tiefe):
        t = _teilung(stufen, werte, r, zeilen, minimum) if tiefe else None
        if t is None:
            wert = rate * float(r[zeilen].mean())
            schritt[zeilen] = wert
            return wert
        g, j, i = t
        nutzen[j] += g
        links = stufen[zeilen, j] <= i
        return j, float(werte[j][i]), wachse(zeilen[links], tiefe - 1), wachse(zeilen[~links], tiefe - 1)

    for _ in range(baeume):
        schritt = np.zeros(len(y))
        wald.append(wachse(np.arange(len(y)), 2))
        r = r - schritt
    return start, wald, nutzen


def vorhersage(modell, X):
    X = np.round(X, 6)

    def lauf(k, zeilen, aus):
        if not isinstance(k, tuple):
            aus[zeilen] += k
            return
        j, grenze, links, rechts = k
        m = X[zeilen, j] <= grenze
        lauf(links, zeilen[m], aus)
        lauf(rechts, zeilen[~m], aus)

    aus = np.full(len(X), modell[0])
    for baum in modell[1]:
        lauf(baum, np.arange(len(X)), aus)
    return aus


# ---------------------------------------------------------------- Lernen Jahr für Jahr

def bereite(fak, R):
    """X je Freitag (Währung x Faktor), Lernziel je Freitag und Ausstiegstag."""
    X = {pd.Timestamp(f): t.set_index("waehrung").loc[W, fk.KEYS].fillna(0.).to_numpy(float) for f, t in fak.groupby("freitag")}
    z = ps.ziel(R, sorted(X), wochen=WOCHEN)
    ende = ps.ausstiege(z.index, R.index, WOCHEN)
    return X, z, pd.Series(R.index[np.minimum(ende.to_numpy() - 1, len(R) - 1)], index=z.index)


def lernwochen(z, ausstieg, jahr):
    return [f for f in z.index if ausstieg[f] < pd.Timestamp(f"{jahr}-01-01")]


def prognosen(X, z, ausstieg, jahre=JAHRE, zufall=None):
    """{Name: {Freitag: Werte je Währung}} für ML1 und Ridge, dazu die Nutzung der Faktoren."""
    aus, nutzen = {"ML1": {}, "ridge": {}}, []
    for jahr in jahre:
        lern = lernwochen(z, ausstieg, jahr)
        A = np.vstack([X[f] for f in lern])
        ziele = z.loc[lern].to_numpy()
        if zufall is not None:
            ziele = np.random.default_rng([zufall, jahr]).permutation(ziele)       # ganze Wochen vertauschen
        y = ziele.ravel()
        modell = lerne(A, y)
        nutzen.append(modell[2] / modell[2].sum())
        b = ps.ridge(A, y, ps.RIDGE_ANTEIL * len(y))
        for f in (f for f in X if f.year == jahr):
            aus["ML1"][f] = vorhersage(modell, X[f])
            aus["ridge"][f] = X[f] @ b
    return aus, np.array(nutzen)


def paare_aus(prognose):
    return {f: t2.variante_auswahl(pd.Series(v, index=W)) for f, v in prognose.items()}


# ---------------------------------------------------------------- Vergleich

def regeln(fak):
    """Paare von A1, A2, A3 und den einfachen Regeln an jedem Freitag im Testzeitraum."""
    aus = {k: {} for k in ("A1", "A2", "A3", *t2.VARIANTEN)}
    for f, t in fak.groupby("freitag"):
        if f.year not in JAHRE:
            continue
        t = t.set_index("waehrung").reindex(W)
        aus["A1"][f] = t2.auswahl(t)["T"]
        aus["A2"][f] = t2.auswahl(a2.tabelle(t), regel_keys=a2.KEYS)["T"]
        aus["A3"][f] = a3.auswahl(a3.nullregel(t))[1]
        for v in t2.VARIANTEN:
            aus[v][f] = t2.variante_auswahl(t2.variante_werte(t, v))
    return aus


def wochenwerte(paare, P, zins, **kosten):
    """Je Regel eine Zeile pro Freitag, ohne Paar 0 %. Fehlt ein Trade, bricht die Prüfung ab."""
    sig = pd.DataFrame([(f, k, p, r) for k, g in paare.items() for f, ps_ in g.items() for p, r in ps_],
                       columns=["freitag", "gruppe", "paar", "richtung"])
    tr = t2.handel(sig, P, zins, WOCHEN, **kosten)
    if len(tr) != len(sig) or not np.isfinite(tr.netto).all():
        raise ValueError("Nicht jeder Trade ist vollständig")
    aus = {}
    for k, g in paare.items():
        aus[k] = t2.je_woche(tr[tr.gruppe == k]).reindex(sorted(g)).fillna(0.)
    return aus


def unterschied(a, b):
    return pd.DataFrame({"brutto": a.brutto - b.brutto, "netto": a.netto - b.netto, "trades": 0})


def kurz(w):
    s = t2.statistik(w)
    return {k: s[k] for k in ("mittel_netto_pct", "spanne_pct", "untergrenze_pct", "p_einseitig")}


def _zufallslauf(args):
    X, z, ausstieg, P, zins, start = args
    prog, _ = prognosen(X, z, ausstieg, zufall=start)
    return float(wochenwerte({"ML1": paare_aus(prog["ML1"])}, P, zins)["ML1"].netto.mean())


def auswerten():
    streng = p9.historie(fk.freitage(bis=t2.ENDE))
    R = ps.tagesrenditen(fx.lies_kurse(), fx.lies_leitzinsen())[0]
    P, zins = t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen()
    X, z, ausstieg = bereite(p9.gleichstaende(streng), R)
    with ProcessPoolExecutor(4) as pool:
        zufall = pool.map(_zufallslauf, [(X, z, ausstieg, P, zins, i) for i in range(ZUFALLSLAEUFE)])
        prog, nutzen = prognosen(X, z, ausstieg)
        paare = {**{k: paare_aus(v) for k, v in prog.items()}, **regeln(streng)}
        w = wochenwerte(paare, P, zins)
        hoch = wochenwerte({k: paare[k] for k in ("ML1", "A1")}, P, zins, **t2.HOHE_KOSTEN)
        zufall = list(zufall)

    ml, a1 = w["ML1"], w["A1"]
    neben = {"null": kurz(ml), **{k: kurz(unterschied(ml, w[k])) for k in NAMEN if k not in ("ML1", "A1")}}
    for k, p in ps.holm({k: v["p_einseitig"] for k, v in neben.items()}).items():
        neben[k]["p_holm"] = round(float(p), 4)
    haupt = kurz(unterschied(ml, a1))
    teile = {f"{a[:4]}-{b[:4]}": {k: round(float(t2.zeitraum(w[k], a, b).netto.mean()), 4) for k in ("ML1", "A1")} for a, b in TEILE}
    hohe = {k: round(float(v.netto.mean()), 4) for k, v in hoch.items()}
    bedingungen = {"hauptfrage_belegt": haupt["untergrenze_pct"] > 0, "hohe_kosten_im_plus": hohe["ML1"] > 0,
                   "beide_teile_besser": all(t["ML1"] > t["A1"] for t in teile.values())}
    mittel_zufall = float(np.mean(zufall))
    return {
        "regel": "ML1-v1", "protokoll": PROTOKOLL.name, "protokoll_sha256": hashlib.sha256(PROTOKOLL.read_bytes()).hexdigest(),
        "zeitraum": [str(ml.index[0].date()), str(ml.index[-1].date())], "wochen": len(ml),
        "lernwochen": {j: len(lernwochen(z, ausstieg, j)) for j in JAHRE},
        "regeln": {k: dict(name=NAMEN[k], pausen=int((w[k].trades == 0).sum()), mittel_brutto_pct=round(float(w[k].brutto.mean()), 4),
                           mittel_netto_pct=round(float(w[k].netto.mean()), 4),
                           wochen_im_plus=round(float((w[k].netto > 0).mean()), 3)) for k in NAMEN},
        "haupt_ml1_minus_a1": haupt, "neben_ml1_minus": neben, "teile": teile, "hohe_kosten": hohe,
        "jahre": {int(j): {k: round(float(w[k].netto[w[k].index.year == j].mean()), 3) for k in ("ML1", "A1")} for j in JAHRE},
        "gleiche_paare_wie_a1": int(sum(set(paare["ML1"][f]) == set(paare["A1"][f]) for f in paare["A1"])),
        "faktornutzung": {k: round(float(v), 3) for k, v in zip(fk.KEYS, nutzen.mean(axis=0))},
        "zufallsprobe": dict(laeufe=len(zufall), mittel_netto_pct=round(mittel_zufall, 4), kleinster=round(min(zufall), 4),
                             groesster=round(max(zufall), 4), in_ordnung=bool(mittel_zufall <= 0.05)),
        "bedingungen": {k: bool(v) for k, v in bedingungen.items()}, "vorwaertstest_vorschlagen": bool(all(bedingungen.values()))}


if __name__ == "__main__":
    if PFAD.exists():
        raise SystemExit("ML1 ist bereits gerechnet.")
    e = auswerten()
    with PFAD.open("x", encoding="utf8", newline="\n") as datei:
        json.dump(e, datei, ensure_ascii=False, indent=1, allow_nan=False)
    print(json.dumps(e, ensure_ascii=False, indent=1))
