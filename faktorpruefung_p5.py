"""P5. Einmalige explorative Auswertung gemäß FAKTORPRUEFUNG_P5.md."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_score as ps
import pruefung_t2 as t2

PFAD = Path(__file__).parent / "daten" / "faktorpruefung_p5.json"
BASIS = ("carry", "momentum")
ZUSATZ = [k for k in fk.KEYS if k not in BASIS]
FREITAGE = pd.date_range(t2.SIGNAL_AB, t2.ENDE, freq="W-FRI")


def top(netto):
    """T2-Auswahl bei abgedeckten Währungen. Sortierung im Ergebnis ignorieren."""
    st = [dict(waehrung=w, netto=int(v), ampel=fs.richtung(v)) for w, v in zip(t2.W, netto)]
    return tuple(sorted((p["paar"], p["richtung"]) for p in fs.paare(st)[:fs.TOP_PAARE]
                        if p["richtung"] != "neutral"))


def einfach(werte):
    paare = t2.variante_auswahl(werte)
    if not paare:
        raise ValueError("Zu wenig Daten für eine Vergleichsregel")
    return tuple(sorted(paare))


def woche(t):
    t = t.reindex(t2.W)
    x = t[fk.KEYS].to_numpy(dtype=float)
    if (np.isfinite(x).sum(axis=1) < 2).any() or np.isinf(x).any():
        raise ValueError("Währung ohne hinreichende Abdeckung")
    stimmen = np.where(x >= fs.GRENZE_RANG, 1, np.where(x <= -fs.GRENZE_RANG, -1, 0))
    netto = stimmen.sum(axis=1)
    aus = {"A1": top(netto)}
    wechsel = {}
    for i, k in enumerate(fk.KEYS):
        rest = netto - stimmen[:, i]
        aus["ohne_" + k] = top(rest)
        wechsel[k] = sum(fs.richtung(a) != fs.richtung(b) for a, b in zip(netto, rest))
    for k in t2.VARIANTEN:
        aus["regel_" + k] = einfach(t2.variante_werte(t, k))
    basis = (t["carry"] + t["momentum"]) / 2
    aus["basis"] = einfach(basis)
    for k in ZUSATZ:
        aus["plus_" + k] = einfach(((2 * basis + t[k]) / 3).fillna(basis))
    return aus, wechsel


def auswahl(fak):
    fak = t2.zeitraum(fak, t2.SIGNAL_AB, t2.ENDE)
    if fak.duplicated(["freitag", "waehrung"]).any():
        raise ValueError("Doppelte Währungswoche")
    gruppen = fak.groupby("freitag")
    if not gruppen.size().index.equals(FREITAGE):
        raise ValueError("Unvollständiges Wochenraster")
    koerbe, wechsel = {}, {}
    for f, g in gruppen:
        koerbe[f], wechsel[f] = woche(g.set_index("waehrung"))
    return pd.DataFrame.from_dict(koerbe, orient="index"), pd.DataFrame.from_dict(wechsel, orient="index").sum()


def renditen(plaene, preise, zins):
    # Derselbe Paartrade kann in vielen Varianten vorkommen. Nur einmal simulieren.
    signale = sorted({(f, "T", p, r) for df in plaene for f, zeile in df.iterrows()
                      for korb in zeile for p, r in korb})
    sig = pd.DataFrame(signale, columns=["freitag", "gruppe", "paar", "richtung"])
    tr = t2.handel(sig, preise, zins, t2.HAUPT_WOCHEN)
    if len(tr) != len(sig) or not np.isfinite(tr.netto).all() or tr.einstieg.min() < zins.index.min():
        raise ValueError("Unvollständige Kurs- oder Zinsdaten")
    lookup = tr.set_index(["freitag", "paar", "richtung"]).netto.to_dict()
    def wert(f, korb):
        return sum(lookup[f, p, r] for p, r in korb) / len(korb) if korb else 0.
    return [pd.DataFrame([[wert(f, korb) for korb in zeile] for f, zeile in df.iterrows()],
                         index=df.index, columns=df.columns) for df in plaene]


def intervall(diff):
    x = np.asarray(diff, dtype=float)
    boot = ps.block_bootstrap(x, t2.BLOCK, t2.ZIEHUNGEN, t2.SEED)
    abstand = abs(x.mean())
    extrem = np.count_nonzero(np.abs(boot - x.mean()) >= abstand)
    return np.quantile(boot, [.025, .975]).round(4).tolist(), (1 + extrem) / (len(boot) + 1)


def vergleiche(plan, wechsel, h2, aktuell):
    paare = [("A1", "ohne_" + k, k, "faktor") for k in fk.KEYS]
    paare += [("A1", "regel_" + k, k, "regel") for k in t2.VARIANTEN]
    paare += [("plus_" + k, "basis", k, "zusatz") for k in ZUSATZ]
    ergebnisse, p = [], {}
    for a, b, k, art in paare:
        d = h2[a] - h2[b]
        spanne, p[art + k] = intervall(d)
        teile = [round(float(d.loc[von:bis].mean()), 4) for von, bis in t2.TEILZEITRAEUME]
        ergebnisse.append(dict(art=art, key=k, name=(t2.VARIANTEN if art == "regel" else dict(fk.FAKTOREN))[k],
                               a=round(float(h2[a].mean()), 4), b=round(float(h2[b].mean()), 4),
                               diff=round(float(d.mean()), 4), spanne=spanne, teile=teile,
                               aktuell=round(float((aktuell[a] - aktuell[b]).mean()), 4),
                               korbwechsel=int(plan[a].ne(plan[b]).sum()),
                               ampelwechsel=int(wechsel[k]) if art == "faktor" else None))
    holm = ps.holm(p)
    for e in ergebnisse:
        wert = float(holm[e["art"] + e["key"]])
        e.update(p_holm=round(wert, 5), auffaellig=wert < t2.ALPHA)
    return ergebnisse


def auswerten(fak=None):
    if fak is None:
        fak = fk.historie(ab=t2.SIGNAL_AB, bis=t2.ENDE)
    plan, wechsel = auswahl(fak)
    neu, _ = auswahl(fk.lies())
    h2, aktuell = renditen([plan, neu], t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen())
    aktiv = plan.A1.map(bool)
    ref = json.loads(t2.PFAD.read_text("utf8"))["haupt"]
    if (int(aktiv.sum()), int(plan.A1.map(len).sum()), round(float(h2.A1[aktiv].mean()), 4)) != (
            ref["wochen"], ref["trades"], ref["mittel_netto_pct"]):
        raise ValueError("A1 stimmt nicht mit der gespeicherten T2-Prüfung überein")
    return dict(wochen=len(plan), pausen=int((~aktiv).sum()), waehrungswochen=len(plan)*len(t2.W),
                a1=round(float(h2.A1.mean()), 4), aktualisiert=round(float(aktuell.A1.mean()), 4),
                andere_koerbe=int(plan.A1.ne(neu.A1).sum()), zeilen=vergleiche(plan, wechsel, h2, aktuell))


def speichern(bericht):
    text = json.dumps(bericht, ensure_ascii=False, indent=2, allow_nan=False)
    with PFAD.open("x", encoding="utf8") as datei:
        datei.write(text + "\n")


if __name__ == "__main__":
    if PFAD.exists():
        raise SystemExit("P5 ist bereits gespeichert.")
    speichern(auswerten())
