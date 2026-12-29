"""Separate Kostensensitivität. Keine Änderung der registrierten T2-Prüfung."""
import json

import numpy as np

import faktoren as fk
import fx_daten as fx
import pruefung_t2 as t2

PFAD = t2.DATEN / "kosten_t2.json"
VARIANTEN = {"standard": {}, "spread": {"spread_faktor": t2.HOHE_KOSTEN["spread_faktor"]},
             "swap": {"aufschlag": t2.HOHE_KOSTEN["aufschlag"]}, "beide": t2.HOHE_KOSTEN}


def vergleichen(signale, preise, zins):
    basis = None
    ergebnis = {}
    for name, parameter in VARIANTEN.items():
        trades = t2.handel(signale, preise, zins, t2.HAUPT_WOCHEN, **parameter)
        if trades.empty or len(trades) != len(signale) or not np.isfinite(trades.netto).all():
            raise ValueError("Unvollständige Kurs- oder Zinsdaten")
        identisch = trades.drop(columns=["netto", "kosten"])
        if basis is None:
            basis = identisch
        elif not basis.equals(identisch):
            raise ValueError("Handelsauswahl oder Bruttoergebnis abweichend")
        w = t2.je_woche(trades)
        ergebnis[name] = dict(wochen=len(w), trades=len(trades),
                               brutto=round(float(w.brutto.mean()), 4),
                               netto=round(float(w.netto.mean()), 4))
    return ergebnis


def pruefen(erg, original):
    for name, ref in [("standard", original["haupt"]), ("beide", original["neben"]["T_4w_hohe_kosten"])]:
        if erg[name] != dict(wochen=ref["wochen"], trades=ref["trades"],
                             brutto=ref["mittel_brutto_pct"], netto=ref["mittel_netto_pct"]):
            raise ValueError("Kostenrechnung weicht vom T2-Archiv ab")
    return erg


def laden(pfad=PFAD):
    return pruefen(json.loads(pfad.read_text("utf8")), json.loads(t2.PFAD.read_text("utf8")))


def rechnen():
    fak = fk.historie(ab=t2.SIGNAL_AB, bis=t2.ENDE)
    sig, _ = t2.signale(fak)
    erg = vergleichen(sig[sig.gruppe == "T"], t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen())
    return pruefen(erg, json.loads(t2.PFAD.read_text("utf8")))


if __name__ == "__main__":
    daten = json.dumps(rechnen(), indent=2, allow_nan=False)
    print(daten)
    with PFAD.open("x", encoding="utf8") as datei:
        datei.write(daten + "\n")
