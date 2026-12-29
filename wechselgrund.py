"""P9: Warum hat die Stimme eines Faktors gewechselt? Ausschließlich lesend, ohne Einfluss auf Ampel oder Auswahl.

Eine Stimme hängt am Platz unter den acht Währungen. Sie kann also wechseln, weil sich der eigene Wert geändert hat
oder weil andere Währungen vorbeigezogen sind. Beides lässt sich nachrechnen: einmal nur den eigenen Wert austauschen,
einmal nur die Werte der anderen. Das erklärt die Rechnung. Es sagt nichts darüber, warum sich ein Wert geändert hat.
"""
import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs

MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
MAKRO = ("inflation", "arbeit", "bip", "leistungsbilanz")
EINHEIT = {"carry": " %", "zinsrichtung": " Prozentpunkte", "bewertung": " %"}
WORT = {"carry": "Leitzins", "zb": "Punkte für die Zinsschritte der letzten 6 Monate",
        "zinsrichtung": "Renditeänderung über 3 Monate", "bewertung": "Abstand zum 5-Jahres-Schnitt",
        "cot": "COT-Punkte", "saison": "Punkte für das neue 21-Tage-Fenster"}


def zahl(x, stellen=2, plus=False):
    s = f"{x:{'+' if plus else ''}.{stellen}f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s in ("-0", "+0", "0") else s.replace(".", ",").replace("-", "−")


def werte(k, zeilen):
    """{Währung: Faktorzeile} -> {Währung: Rohwerte}. Archivwerte sind Text, fehlende Werte leer."""
    felder = ("roh_3m", "roh_12m") if k == "momentum" else ("roh",)
    return {w: tuple(float(z[f]) if z[f] not in ("", None) else np.nan for f in felder) for w, z in zeilen.items()}


def raenge(k, v):
    spalten = [fk.rang_skaliert({w: x[i] for w, x in v.items()}) for i in range(len(next(iter(v.values()))))]
    return fk.rang_skaliert((spalten[0] + spalten[1]) / 2) if k == "momentum" else spalten[0]


def stimme(rang):
    if pd.isna(rang):
        return "fehlt"
    return "long" if rang >= fs.GRENZE_RANG else "short" if rang <= -fs.GRENZE_RANG else "neutral"


def platz(r, w):
    """1 = stärkste Währung. Bei gleichen Werten die ganze Spanne, denn dann zählt die Mitte."""
    if pd.isna(r[w]):
        return "–"
    erster, gleich = 1 + int((r > r[w] + 1e-9).sum()), int(np.isclose(r, r[w]).sum())
    return f"{erster} bis {erster + gleich - 1}" if gleich > 1 else str(erster)


def zerlege(k, w, alt, neu):
    """alt, neu: {Währung: Faktorzeile} zweier Freitage. Geben die gespeicherten Werte die Stimme nicht wieder, wird kein
    Grund genannt. Meist ist das ein Gleichstand, den in A1 ein Rechenrest hinter der letzten Stelle entscheidet."""
    a, b = werte(k, alt), werte(k, neu)
    if set(a) != set(b) or w not in a:
        return None
    ra, rb = raenge(k, a), raenge(k, b)
    for r, v, zeilen in ((ra, a, alt), (rb, b, neu)):
        if stimme(r[w]) != zeilen[w]["stimme"]:
            mit = [x for x in fk.WAEHRUNGEN if x != w and np.isclose(r[x], r[w])]
            return dict(gleichstand=mit, alt=a[w], neu=b[w]) if mit else None
    ziel = neu[w]["stimme"]
    eigen = stimme(raenge(k, {**a, w: b[w]})[w]) == ziel
    andere = stimme(raenge(k, {**b, w: a[w]})[w]) == ziel
    # Reihenfolge zu w früher und heute vergleichen
    vorbei = [x for x in fk.WAEHRUNGEN if x != w and np.sign(ra[x] - ra[w]) != np.sign(rb[x] - rb[w])]
    return dict(platz=(platz(ra, w), platz(rb, w)), eigen=eigen, andere=andere, vorbei=vorbei,
                gleich=np.allclose(a[w], b[w], rtol=1e-9, atol=0, equal_nan=True), alt=a[w], neu=b[w])


def zeitraum(k, w, tag):
    t = pd.Timestamp(tag)
    if k in ("bip", "leistungsbilanz") or (w, k) in (("NZD", "inflation"), ("NZD", "arbeit"), ("CHF", "arbeit")):
        return f"{t.quarter}. Quartal {t.year}"
    if (w, k) == ("GBP", "arbeit"):
        a, b = t - pd.offsets.MonthEnd(1), t + pd.offsets.MonthEnd(1)
        return f"{MONATE[a.month - 1]} bis {MONATE[b.month - 1]} {b.year}"
    return f"{MONATE[t.month - 1]} {t.year}"


def eigener_wert(k, w, z, eingang):
    """Was sich am eigenen Wert geändert hat. eingang: ((Stichtag, Wert) früher, (Stichtag, Wert) heute) oder None."""
    if k == "momentum":
        return "Kursentwicklung ohne den letzten Monat, " + ", ".join(
            f"{m} Monate {zahl(a, plus=True)} → {zahl(b, plus=True)} %" for m, a, b in zip((3, 12), z["alt"], z["neu"]))
    a, b = z["alt"][0], z["neu"][0]
    if k in MAKRO:
        if eingang:
            (ta, va), (tb, vb) = eingang
            if ta is not None and tb is not None and ta != tb:
                faktor = "" if k == "inflation" else f" (Faktorwert {zahl(a)} → {zahl(b)})"
                return (f"neue Zahl {zahl(vb)} % für {zeitraum(k, w, tb)}, vorher {zahl(va)} % für "
                        f"{zeitraum(k, w, ta)}{faktor}")
            if ta is not None and ta == tb:
                return f"Zahlen nachträglich geändert, weiter {zeitraum(k, w, tb)}, Faktorwert {zahl(a)} → {zahl(b)}"
        return f"Faktorwert {zahl(a)} → {zahl(b)}"
    text = f"{WORT[k]} {zahl(a, plus=k != 'carry')} → {zahl(b, plus=k != 'carry')}{EINHEIT.get(k, '')}"
    return text.replace("Leitzins", "Einlagesatz") if (k, w) == ("carry", "EUR") else text


def text(k, w, z, eingang=None):
    if z is None:
        return "Grund nicht berechenbar, die gespeicherten Werte sind gerundet"
    eigen = eigener_wert(k, w, z, eingang)
    satz = eigen[0].upper() + eigen[1:]
    if "gleichstand" in z:
        return f"Grund: Gleichstand mit {', '.join(z['gleichstand'])}, ein Rechenrest entscheidet über den Platz. {satz}"
    namen = ", ".join(z["vorbei"])
    andere = f"andere Währungen ({namen})" if namen else "andere Währungen"
    if z["gleich"]:
        grund = f"{andere}. Der eigene Wert blieb gleich"
    elif z["eigen"] and not z["andere"]:
        grund = f"eigener Wert. {satz}"
    elif z["andere"] and not z["eigen"]:
        grund = f"{andere}. Der eigene Wert allein hätte nicht gereicht: {eigen}"
    elif z["eigen"]:
        grund = f"eigener Wert oder {andere}, jedes für sich hätte gereicht. {satz}"
    else:
        grund = f"eigener Wert und {andere} erst zusammen. {satz}"
    a, b = z["platz"]
    return f"Platz {a} → {b} · Grund: {grund}"
