r"""Verbesserungsplan 3a: Wie hängen die 11 Faktoren zusammen und was trägt jede Faktorgruppe zur Ampel bei? (13.12.2026)

FORSCHUNG, KEIN TEST. Der Zeitraum 2009 bis 2025 ist durch Z3 und T2 bereits benutzt. Renditen hier dienen nur der
Einordnung und dürfen eine neue Gewichtung nicht "begründen"; belastbar wird eine neue Variante nur vorwärts (Punkt 3c).
Die Ampel A1-v1 bleibt unverändert.

Teil 1 Überschneidung: je Freitag die Rangkorrelation zweier Faktoren über die 8 Währungen, gemittelt 2011 bis 2025.
        Dazu je Faktorpaar: Wie oft stimmen beide gleich (long/long, short/short), wie oft gegensätzlich?
Teil 2 Einfluss: Ampel ohne eine Faktorgruppe (Mehrheit bleibt 2 Stimmen). Wie oft ändert sich die Ampel einer Währung,
        wie oft die Top-Auswahl einer Woche?
Teil 3 Rückblick mit Kosten wie T2 (Top-Auswahl, 4 Wochen, nach Kosten): volle Ampel, Ampel ohne je eine Gruppe,
        reine Makro-Ampel. Unterschied zur vollen Ampel mit demselben Bootstrap, p nach Holm.

Ausgabe: daten/analyse_gewichtung.json und ein Textbericht.
Start:   .venv/Scripts/python.exe analyse_gewichtung.py
"""
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_score as ps
import pruefung_t2 as t2

PFAD = Path(__file__).parent / "daten" / "analyse_gewichtung.json"
W = fx.WAEHRUNGEN
VON, BIS = t2.SIGNAL_AB, t2.ENDE
GRUPPEN = {
    "geldpolitik": ["carry", "zb", "zinsrichtung"],
    "inflation": ["inflation"],
    "wachstum": ["bip", "arbeit"],
    "cot": ["cot"],
    "bewertung": ["bewertung", "leistungsbilanz"],
    "momentum": ["momentum", "saison"],
}
NAMEN = {"geldpolitik": "Geldpolitik und Zinsen", "inflation": "Inflation", "wachstum": "Wachstum und Arbeitsmarkt",
         "cot": "COT", "bewertung": "Bewertung und Leistungsbilanz", "momentum": "Momentum und Saisonalität"}
MAKRO = ["inflation", "arbeit", "bip", "leistungsbilanz"]


def ueberschneidung(fak):
    """Mittlere Rangkorrelation je Faktorpaar (je Freitag über die Währungen) und Anteil gleicher/gegensätzlicher Stimmen."""
    f = fak[(fak.freitag >= VON) & (fak.freitag <= BIS)]
    korr = []
    for _, t in f.groupby("freitag"):
        korr.append(t[fk.KEYS].astype(float).corr(method="spearman", min_periods=6).to_numpy())
    mittel = pd.DataFrame(np.nanmean(np.stack(korr), axis=0), index=fk.KEYS, columns=fk.KEYS)
    st = np.sign(f[fk.KEYS].astype(float).where(f[fk.KEYS].abs() >= fs.GRENZE_RANG, 0.0))
    stimmen = {}
    for a, b in combinations(fk.KEYS, 2):
        beide = (st[a] != 0) & (st[b] != 0) & st[a].notna() & st[b].notna()
        n = int(beide.sum())
        stimmen[f"{a}|{b}"] = {"beide_stimmen": n,
                               "gleich": round(float((st[a][beide] == st[b][beide]).mean()), 3) if n else None}
    return mittel.round(3), stimmen


def ampel_tabelle(fak, keys):
    """Je Freitag und Währung die Ampel, wenn nur `keys` zählen."""
    rest = [k for k in fk.KEYS if k not in keys]
    t = fak[["freitag", "waehrung"] + fk.KEYS].copy()
    t[rest] = np.nan
    return pd.Series([fs.stimmung(r)["ampel"] for _, r in t.iterrows()], index=pd.MultiIndex.from_frame(t[["freitag", "waehrung"]]))


def einfluss(fak, sig_voll, signale_ohne):
    f = fak[(fak.freitag >= VON) & (fak.freitag <= BIS)]
    voll = ampel_tabelle(f, fk.KEYS)
    top = lambda s: s[(s.gruppe == "T") & (s.freitag >= VON) & (s.freitag <= BIS)].groupby("freitag")["paar"].apply(
        lambda x: tuple(sorted(x)))
    tv = top(sig_voll)
    aus = {}
    for g, keys in GRUPPEN.items():
        ohne = ampel_tabelle(f, [k for k in fk.KEYS if k not in keys])
        to = top(signale_ohne[g]).reindex(tv.index)
        aus[g] = {"ampel_anders": round(float((ohne != voll).mean()), 3),
                  "ampel_neutral_vorher": round(float((voll == "neutral").mean()), 3),
                  "ampel_neutral_ohne": round(float((ohne == "neutral").mean()), 3),
                  "top_anders": round(float((to != tv).mean()), 3)}
    return aus


def rueckblick(sig_voll, signale, P, zins, tage):
    """T2-Rechnung für jede Variante, Unterschied zur vollen Ampel je Woche, Holm über alle Varianten."""
    voll_tr = t2.handel(sig_voll[sig_voll.gruppe == "T"], P, zins, 4)
    voll, _ = t2.gruppe(voll_tr, tage, "T")
    wv = t2.je_woche(t2.zeitraum(voll_tr, VON, BIS))
    unb, _ = t2.gruppe(voll_tr, tage, "T", *t2.UNBENUTZT)
    aus = {"voll": dict(voll, unbenutzt_netto_pct=unb["mittel_netto_pct"])}
    for name, s in signale.items():
        tr = t2.handel(s[s.gruppe == "T"], P, zins, 4)
        eigen, t = t2.gruppe(tr, tage, "T")
        unb, _ = t2.gruppe(tr, tage, "T", *t2.UNBENUTZT)
        w = t2.je_woche(t)
        g = wv.index.intersection(w.index)
        d = pd.DataFrame({"brutto": w.loc[g, "brutto"] - wv.loc[g, "brutto"], "netto": w.loc[g, "netto"] - wv.loc[g, "netto"],
                          "trades": 0})
        u = t2.statistik(d)
        aus[name] = dict(eigen, unbenutzt_netto_pct=unb["mittel_netto_pct"], minus_voll_pct=u["mittel_netto_pct"],
                         minus_voll_p=u["p_einseitig"], minus_voll_p_zweiseitig=round(2 * min(u["p_einseitig"], 1 - u["p_einseitig"]), 4))
    angepasst = ps.holm({k: v["minus_voll_p_zweiseitig"] for k, v in aus.items() if k != "voll"})
    for k in angepasst.index:
        aus[k]["minus_voll_p_holm"] = round(float(angepasst[k]), 4)
    return aus


def auswerten(fak=None, kurse=None, zins=None):
    fak = fk.historie(bis=BIS) if fak is None else fak
    kurse = fx.lies_kurse() if kurse is None else kurse
    zins = fx.lies_leitzinsen() if zins is None else zins
    P = t2.paarkurse(kurse)
    sig_voll, tage = t2.signale(fak)
    signale = {f"ohne_{g}": t2.signale(fak, [k for k in fk.KEYS if k not in keys])[0] for g, keys in GRUPPEN.items()}
    signale["nur_makro"] = t2.signale(fak, MAKRO)[0]
    korr, stimmen = ueberschneidung(fak)
    return {
        "art": "Forschung (Verbesserungsplan 3a), kein Test", "zeitraum": [VON, BIS], "code_stand": t2.code_stand(),
        "gruppen": GRUPPEN, "anteil_heute": {g: round(len(k) / len(fk.KEYS), 3) for g, k in GRUPPEN.items()},
        "rangkorrelation": korr.to_dict(), "stimmen": stimmen,
        "einfluss": einfluss(fak, sig_voll, {g: signale[f"ohne_{g}"] for g in GRUPPEN}),
        "rueckblick": rueckblick(sig_voll, signale, P, zins, tage),
    }


def bericht(e):
    z = [f"Analyse Gewichtung (FORSCHUNG, kein Test), {e['zeitraum'][0][:4]} bis {e['zeitraum'][1][:4]}, Code {e['code_stand']}", "",
         "Heutiges Gewicht je Gruppe (Anteil der 11 Stimmen):"]
    z += [f"  {NAMEN[g]:32s} {v:.0%}" for g, v in e["anteil_heute"].items()]
    k = pd.DataFrame(e["rangkorrelation"])
    paare = sorted(((k.loc[a, b], a, b) for a, b in combinations(fk.KEYS, 2)), key=lambda x: -abs(x[0]))
    z += ["", "Stärkste Rangkorrelationen (Ø je Freitag):"] + [f"  {a:15s} {b:15s} {r:+.2f}" for r, a, b in paare[:10]]
    z += ["", "Einfluss (Anteil Währungswochen mit anderer Ampel / Wochen mit anderer Top-Auswahl / neutral vorher -> ohne):"]
    for g, v in e["einfluss"].items():
        z.append(f"  ohne {NAMEN[g]:32s} Ampel {v['ampel_anders']:.0%}  Top {v['top_anders']:.0%}  "
                 f"neutral {v['ampel_neutral_vorher']:.0%} -> {v['ampel_neutral_ohne']:.0%}")
    z += ["", "Rückblick T2-Rechnung (Top, 4 Wochen, nach Kosten, Ø je Woche; minus volle Ampel, p zweiseitig nach Holm):"]
    for n, v in e["rueckblick"].items():
        extra = "" if n == "voll" else f"  minus voll {v['minus_voll_pct']:+.3f} %  p Holm {v['minus_voll_p_holm']:.3f}"
        z.append(f"  {n:20s} {v['wochen']:4d} Wo  nach {v['mittel_netto_pct']:+.3f} %  Treffer {v['treffer_wochen']:.0%}  "
                 f"2009/10 {v['unbenutzt_netto_pct']:+.3f} %{extra}")
    return "\n".join(z)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    e = auswerten()
    PFAD.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    print(bericht(e))
