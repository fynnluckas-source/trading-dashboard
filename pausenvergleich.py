"""Zusatzvergleich. Neuberechnung einmalig mit python pausenvergleich.py."""
import json
from pathlib import Path

import datenbasis_p9 as p9
import fx_daten as fx
import pruefung_t2 as t2
import pruefung_ml1 as ml


def reihen():
    h2 = p9._h2()
    streng = p9.historie(p9.FREITAGE)
    tabellen = {"h2":h2, "streng":streng, "rundung":p9.gleichstaende(h2)}
    paare = {k:p9.koerbe(t) for k,t in tabellen.items()}
    for g in paare.values():
        if set(g) != set(p9.FREITAGE):
            raise ValueError("Freitage fehlen")
    return ml.wochenwerte(paare, t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen())


def bilanz(w):
    if (w.empty or not w.index.is_unique or w.netto.isna().any()
            or not w.netto.abs().lt(float("inf")).all() or not w.trades.ge(0).all()
            or (w.netto[w.trades == 0] != 0).any()):
        raise ValueError("Unvollständige oder widersprüchliche Wochen")
    aktiv = w.loc[w.trades > 0, "netto"]
    return dict(wochen=len(w), aktiv=len(aktiv), pausen=len(w)-len(aktiv),
                mit=round(float(w.netto.mean()), 4),
                ohne=round(float(aktiv.mean()), 4) if len(aktiv) else None)


def auswerten(w, modell):
    von, bis = modell["zeitraum"]
    if [von, bis] != ["2014-01-03", "2025-12-26"]:
        raise ValueError("ML1-Zeitraum geändert")
    if any(not t.index.equals(p9.FREITAGE) for t in w.values()):
        raise ValueError("Unterschiedliche Freitage")
    lang = {k: bilanz(t) for k, t in w.items()}
    kurz = {k: bilanz(t.loc[von:bis]) for k, t in w.items()}
    ml1 = modell["regeln"]["ML1"]
    if ml1["pausen"] != 0:
        raise ValueError("ML1 benötigt jetzt eigene Wochenwerte")
    n = modell["wochen"]
    kurz["ml1"] = dict(wochen=n, aktiv=n, pausen=0, mit=ml1["mittel_netto_pct"],
                       ohne=ml1["mittel_netto_pct"])
    return dict(lang=lang, kurz=kurz)


def pruefe(d, p, m):
    if not p or not m or m["zeitraum"] != ["2014-01-03", "2025-12-26"]:
        raise ValueError("Vergleichsdaten fehlen")
    if set(d["lang"]) != {"h2","streng","rundung"} or set(d["kurz"]) != {"h2","streng","rundung","ml1"}:
        raise ValueError("Varianten fehlen")
    for teil, n in (("lang",782),("kurz",626)):
        for x in d[teil].values():
            if (x["wochen"] != n or x["aktiv"] + x["pausen"] != n or not 0 < x["aktiv"] <= n
                    or not abs(x["ohne"] * x["aktiv"]/n - x["mit"]) <= 0.000101):
                raise ValueError("Ungültige Wochenbilanz")
    for k, ref in [("h2",p["streng"]["t2"]["h2"]), ("streng",p["streng"]["t2"]["geaendert"]),
                   ("rundung",p["gleichstand"]["t2"]["geaendert"])]:
        x = d["lang"][k]
        if x["aktiv"] != ref["wochen"] or x["ohne"] != ref["mittel_netto_pct"]:
            raise ValueError("P9-Nachrechnung abweichend")
    for k, name in (("streng","A1"), ("ml1","ML1")):
        x, ref = d["kurz"][k], m["regeln"][name]
        if x["wochen"] != m["wochen"] or x["pausen"] != ref["pausen"] or x["mit"] != ref["mittel_netto_pct"]:
            raise ValueError("ML1-Nachrechnung abweichend")
    return d


PFAD = Path(__file__).parent / "daten" / "pausenvergleich.json"


def laden(p, m):
    return pruefe(json.loads(PFAD.read_text("utf8")), p, m)


if __name__ == "__main__":
    p = json.loads(p9.PFAD.read_text("utf8"))
    m = json.loads(ml.PFAD.read_text("utf8"))
    d = pruefe(auswerten(reihen(), m), p, m)
    with PFAD.open("x", encoding="utf8") as f:
        json.dump(d, f, indent=2, allow_nan=False)
        f.write("\n")
