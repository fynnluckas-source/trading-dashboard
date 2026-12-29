"""Nachprüfung zu ML1-v1 nach dem Änderungsprotokoll in PRUEFPROTOKOLL_ML1.md. Rechnet die Hauptzahlen nicht neu, sondern nach.

Start: .venv/Scripts/python.exe gegenpruefung_ml1.py   (schreibt daten/gegenpruefung_ml1.json, nur einmal)
"""
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import datenbasis_p9 as p9
import faktoren as fk
import fx_daten as fx
import pruefung_ml1 as m
import pruefung_score as ps
import pruefung_t2 as t2

PFAD = m.HIER / "daten" / "gegenpruefung_ml1.json"
W = m.W


def voll_gemischt(args):
    X, z, ausstieg, P, zins, start = args
    aus = {}
    for jahr in m.JAHRE:
        lern = m.lernwochen(z, ausstieg, jahr)
        rng = np.random.default_rng([1000 + start, jahr])
        y = rng.permuted(rng.permutation(z.loc[lern].to_numpy()), axis=1).ravel()
        modell = m.lerne(np.vstack([X[f] for f in lern]), y)
        aus.update({f: m.vorhersage(modell, X[f]) for f in X if f.year == jahr})
    return float(m.wochenwerte({"ML1": m.paare_aus(aus)}, P, zins)["ML1"].netto.mean())


def zeittest(args):
    X, z, ausstieg, jahr = args
    falsch = z.copy()
    falsch.loc[[f for f in z.index if ausstieg[f] >= pd.Timestamp(f"{jahr}-01-01")]] = 77.
    a, b = (m.prognosen(X, t, ausstieg, [jahr])[0] for t in (z, falsch))
    return sum(int((a[k][f] != b[k][f]).any()) for k in a for f in a[k])


# ------------------------------------------------ zweiter Rechenweg, ohne die Bausteine von pruefung_ml1 und T2

def handelstage(freitag, kurse):
    """Einstieg und Ausstieg direkt aus der Kurstabelle."""
    tage = kurse.index
    e = tage[tage >= freitag + pd.Timedelta(days=3)][0]
    a = tage[tage >= freitag + pd.Timedelta(days=31)]
    return None if a.empty else (e, a[0])


def direkt(fak, jahr, kurse, zins):
    """Lernt ein Jahr mit stur durchprobierten Grenzen und handelt es. Rückgabe {Freitag: Nettowert}."""
    t = fak.set_index(["freitag", "waehrung"])[fk.KEYS].fillna(0.).round(6)
    freitage = sorted(set(fak.freitag))
    z_tag = zins.reindex(zins.index.union(kurse.index)).ffill().reindex(kurse.index)
    kurse = kurse[[w for w in W if w != "EUR"]].astype(float)
    log = np.log(kurse)
    lern, ziel = [], []
    for f in freitage:
        ea = handelstage(f, kurse)
        if ea is None or ea[1] >= pd.Timestamp(f"{jahr}-01-01"):
            continue
        e, a = ea
        weg = kurse.index[(kurse.index >= e) & (kurse.index <= a)]
        tage = np.diff(weg.values).astype("timedelta64[D]").astype(float)
        zinsen = (z_tag.loc[weg[:-1], W].to_numpy() * tage[:, None]).sum(axis=0) / 36000
        r = np.array([-(log.at[a, w] - log.at[e, w]) if w != "EUR" else 0. for w in W]) + zinsen
        lern.append(f)
        ziel.append(r - r.mean())
    A, rest = np.vstack([t.loc[f].loc[W].to_numpy() for f in lern]), np.concatenate(ziel)
    test = [f for f in freitage if f.year == jahr]
    B = np.vstack([t.loc[f].loc[W].to_numpy() for f in test])
    minimum = int(np.ceil(.05 * len(rest)))
    masken = [(j, g, A[:, j] <= g, B[:, j] <= g) for j in range(11) for g in np.unique(A[:, j])[:-1]]
    prog = np.full(len(B), rest.mean())
    rest = rest - rest.mean()

    def teile(l):
        """Kleinster quadratischer Restfehler über alle Grenzen."""
        n, s, beste = l.sum(), rest[l].sum(), None
        for j, g, ma, mb in masken:
            li = l & ma
            nl = li.sum()
            if nl < minimum or n - nl < minimum:
                continue
            sl = rest[li].sum()
            wert = sl * sl / nl + (s - sl) ** 2 / (n - nl) - s * s / n
            if wert > 1e-15 and (beste is None or wert > beste[0] * (1 + 1e-9)):
                beste = (wert, ma, mb)
        return beste

    for _ in range(100):
        blaetter, neu = [(np.ones(len(A), bool), np.ones(len(B), bool))], []
        for _ in range(2):
            for la, lb in blaetter:
                x = teile(la)
                neu += [(la, lb)] if x is None else [(la & x[1], lb & x[2]), (la & ~x[1], lb & ~x[2])]
            blaetter, neu = neu, []
        schritt = np.zeros(len(A))
        for la, lb in blaetter:
            v = .05 * rest[la].mean()
            schritt[la] = v
            prog[lb] += v
        rest = rest - schritt

    aus = {}
    for i, f in enumerate(test):
        v = dict(zip(W, prog[8 * i:8 * i + 8]))
        o = sorted(W, key=lambda w: (-v[w], w))
        paare = []
        for s in o[:3]:
            for k in o[-3:]:
                name = s + "/" + k if s + "/" + k in fx.PAARE else k + "/" + s
                paare.append((-(v[s] - v[k]), name, s, k))
        e, a = handelstage(f, kurse)
        tage, netto = (a - e).days, []
        for _, name, s, k in sorted(paare)[:3]:
            basis, gegen = name.split("/")
            kurs0 = (1. if gegen == "EUR" else kurse.at[e, gegen]) / (1. if basis == "EUR" else kurse.at[e, basis])
            bewegung = sum(vz * (0. if w == "EUR" else log.at[a, w] - log.at[e, w]) for vz, w in ((-1, s), (1, k)))
            pips = 1. if name in ("EUR/USD", "USD/JPY") else 1.5 if name in (
                "GBP/USD", "AUD/USD", "NZD/USD", "USD/CAD", "USD/CHF", "EUR/GBP", "EUR/JPY") else 3.
            spread = pips * (.01 if gegen == "JPY" else .0001) / kurs0
            netto.append(100 * (bewegung + (z_tag.at[e, s] - z_tag.at[e, k]) / 100 * tage / 360 - spread - .005 * tage / 360))
        aus[f] = float(np.mean(netto))
    return aus


def auswerten():
    streng = p9.historie(fk.freitage(bis=t2.ENDE))
    fak = p9.gleichstaende(streng)
    kurse, zins = fx.lies_kurse(), fx.lies_leitzinsen()
    R, P = ps.tagesrenditen(kurse, zins)[0], t2.paarkurse(kurse)
    X, z, ausstieg = m.bereite(fak, R)
    schnitt = z.expanding().mean()
    nur_schnitt = {f: t2.variante_auswahl(schnitt.loc[m.lernwochen(z, ausstieg, f.year)[-1]]) for f in X if f.year in m.JAHRE}
    with ProcessPoolExecutor(5) as pool:
        voll = [pool.submit(voll_gemischt, (X, z, ausstieg, P, zins, i)) for i in range(m.ZUFALLSLAEUFE)]
        zeit = [pool.submit(zeittest, (X, z, ausstieg, j)) for j in m.JAHRE]
        zweit = [pool.submit(direkt, fak, j, kurse, zins) for j in m.JAHRE]
        w = m.wochenwerte({"ML1": m.paare_aus(m.prognosen(X, z, ausstieg)[0]["ML1"]), "schnitt": nur_schnitt}, P, zins)
        voll, zeit = [v.result() for v in voll], sum(v.result() for v in zeit)
        zweitwerte = pd.Series({f: x for v in zweit for f, x in v.result().items()}).sort_index()
    ref = json.loads(m.PFAD.read_text("utf8"))
    abstand = (zweitwerte - w["ML1"].netto).abs()
    return {
        "volle_zufallsprobe": dict(laeufe=len(voll), mittel_netto_pct=round(float(np.mean(voll)), 4), kleinster=round(min(voll), 4),
                                   groesster=round(max(voll), 4), in_ordnung=bool(np.mean(voll) <= .05)),
        "zeittest": dict(testjahre=len(m.JAHRE), geaenderte_prognosen=zeit),
        "nur_durchschnitt_je_waehrung": dict(mittel_netto_pct=round(float(w["schnitt"].netto.mean()), 4)),
        "zweiter_rechenweg": dict(wochen=len(zweitwerte), abweichende_wochen=int((abstand > 1e-9).sum()),
                                  groesster_abstand=float(abstand.max()), mittel_netto_pct=round(float(zweitwerte.mean()), 4)),
        "gespeicherter_wert_getroffen": bool(round(float(w["ML1"].netto.mean()), 4) == ref["regeln"]["ML1"]["mittel_netto_pct"])}


if __name__ == "__main__":
    if PFAD.exists():
        raise SystemExit("Die Nachprüfung liegt bereits vor.")
    e = auswerten()
    with PFAD.open("x", encoding="utf8", newline="\n") as datei:
        json.dump(e, datei, ensure_ascii=False, indent=1, allow_nan=False)
    print(json.dumps(e, ensure_ascii=False, indent=1))
