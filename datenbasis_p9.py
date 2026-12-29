"""P9. Prüfung der Datenbasis nach DATENBASIS_P9.md und die strenge Rückrechnung für P8. Ausschließlich lesend."""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_t2 as t2
import rueckblick

PFAD = Path(__file__).parent / "daten" / "datenbasis_p9.json"
TAG = pd.Timedelta(days=1)
# Tage nach Periodenende, frühestens
WARTEN = {("GBP", "arbeitslos"): 85, ("NZD", "bip"): 85}
# einzelne verspätete US-Meldungen
SPAET = {("USD", "arbeitslos", "2013-09-30"): "2013-10-22", ("USD", "inflation", "2013-09-30"): "2013-10-30",
         ("USD", "arbeitslos", "2025-09-30"): "2025-11-20", ("USD", "bip", "2025-09-30"): "2025-12-23"}
# COT-Stichtag -> tatsächliche Veröffentlichung (CFTC, Historical Special Announcements, Meldungen 6745-13 und 7864-19)
COT_SPAET = {
    "2013-10-01": "2013-10-25", "2013-10-08": "2013-11-01", "2013-10-15": "2013-11-01",
    "2013-10-22": "2013-11-08", "2013-10-29": "2013-11-08",
    "2018-12-24": "2019-02-01", "2018-12-31": "2019-02-05", "2019-01-08": "2019-02-08", "2019-01-15": "2019-02-12",
    "2019-01-22": "2019-02-15", "2019-01-29": "2019-02-19", "2019-02-05": "2019-02-22", "2019-02-12": "2019-02-26",
    "2019-02-19": "2019-03-01", "2019-02-26": "2019-03-05", "2019-03-05": "2019-03-08",
    "2023-01-31": "2023-02-24", "2023-02-07": "2023-03-03", "2023-02-14": "2023-03-08", "2023-02-21": "2023-03-10",
    "2023-02-28": "2023-03-14", "2023-03-07": "2023-03-16", "2023-03-14": "2023-03-21",
    "2025-09-30": "2025-11-19", "2025-10-07": "2025-11-21", "2025-10-14": "2025-11-25", "2025-10-21": "2025-12-02",
    "2025-10-28": "2025-12-05", "2025-11-04": "2025-12-09", "2025-11-10": "2025-12-10", "2025-11-18": "2025-12-12",
    "2025-11-25": "2025-12-15", "2025-12-02": "2025-12-17", "2025-12-09": "2025-12-19", "2025-12-16": "2025-12-23",
    "2025-12-23": "2025-12-29"}
FREITAGE = pd.date_range(t2.SIGNAL_AB, t2.ENDE, freq="W-FRI")
JEDER = 8


# ---------------------------------------------------------------- strenge Rückrechnung

def strenge_makro(m):
    """Verfügbarkeit nur nach hinten schieben."""
    m = m.copy()
    ab = m.verfuegbar_ab.copy()
    for (w, k), tage in WARTEN.items():
        maske = (m.waehrung == w) & (m.groesse == k)
        ab[maske] = np.maximum(ab[maske], m.periode[maske] + tage * TAG)
    for (w, k, p), tag in SPAET.items():
        maske = (m.waehrung == w) & (m.groesse == k) & (m.periode == p)
        ab[maske] = np.maximum(ab[maske], pd.Timestamp(tag))
    m["verfuegbar_ab"] = ab
    return m


def bekannte_cot(cot, freitag):
    """Verspätete Berichte erst ab ihrem Veröffentlichungstag."""
    gesperrt = [pd.Timestamp(s) for s, p in COT_SPAET.items() if pd.Timestamp(p) > freitag]
    if not gesperrt or freitag < min(gesperrt):
        return cot
    return {m: g[~g.datum.isin(gesperrt)] for m, g in cot.items()}


def historie(freitage):
    """Wie rueckblick.historie (H2), zusätzlich mit den Sperrfristen aus DATENBASIS_P9.md."""
    aktuell = fx.makro_mit_zeitstempel()
    d = fk.bereite_vor(makro=aktuell)
    cot, aus, vorher = d["cot"], [], None
    for f, m in rueckblick.staende(aktuell, freitage):
        if m is not vorher:
            d["mk"] = {k: fk._reihe_bekannt(g.periode, g.verfuegbar_ab, g.wert)
                       for k, g in strenge_makro(m).groupby(["waehrung", "groesse"])}
            vorher = m
        d["cot"] = bekannte_cot(cot, f)
        aus.append(fk.woche(d, f))
    return pd.concat(aus[::-1], ignore_index=True)


# ---------------------------------------------------------------- Frage 1

def eingaben():
    return dict(kurse=fx.lies_kurse(), leitzins=fx.lies_leitzinsen(), renditen=fx.lies_renditen(),
                real=fx.lies_real(), makro=fx.makro_mit_zeitstempel(),
                legacy=pd.read_csv(fk.DATEN / "cot_legacy.csv", parse_dates=["datum"]),
                tff=pd.read_csv(fk.DATEN / "cot_tff.csv", parse_dates=["datum"]), saison=_saison())


def _saison():
    import kurse
    return kurse.lade()


def bis_freitag(e, f):
    """Nur, was am Freitag f laut den Zeitstempeln vorlag."""
    import kennzahlen as kz
    b = {k: e[k][e[k].verfuegbar_ab <= f] for k in ("kurse", "leitzins", "renditen", "real", "makro")}
    legacy, tff = (e[k][e[k].datum + fk.cot_lag(f) * TAG <= f] for k in ("legacy", "tff"))
    saison = {k: s[s.index <= f] for k, s in e["saison"].items()}
    return fk.bereite_vor(cot=kz.kennzahlen(legacy, tff), saison_kurse=saison, **b)


def zukunftstest(freitage, e=None):
    e = eingaben() if e is None else e
    import kennzahlen as kz
    voll = fk.bereite_vor(cot=kz.kennzahlen(e["legacy"], e["tff"]), saison_kurse=e["saison"],
                          **{k: e[k] for k in ("kurse", "leitzins", "renditen", "real", "makro")})
    spalten = fk.KEYS + [k + "_roh" for k in fk.KEYS]
    abweichungen = []
    for f in freitage:
        a, b = (fk.woche(d, f).set_index("waehrung")[spalten] for d in (voll, bis_freitag(e, f)))
        falsch = ~np.isclose(a, b, rtol=1e-9, atol=1e-9, equal_nan=True)
        abweichungen += [dict(freitag=str(f.date()), waehrung=a.index[i], spalte=spalten[j]) for i, j in np.argwhere(falsch)]
    return abweichungen


# ---------------------------------------------------------------- Frage 2

def ampeln(fak):
    x = fak.set_index(["freitag", "waehrung"])[fk.KEYS]
    netto = (x >= fs.GRENZE_RANG).sum(axis=1) - (x <= -fs.GRENZE_RANG).sum(axis=1)
    return netto.map(fs.richtung)


def koerbe(fak):
    return {f: frozenset(t2.auswahl(t.set_index("waehrung"))["T"]) for f, t in fak.groupby("freitag")}


def rendite(fak):
    """Ein Freitag ohne Paar zählt wie in T2 nicht mit."""
    sig, tage = t2.signale(fak)
    tr = t2.handel(sig[sig.gruppe == "T"], t2.paarkurse(fx.lies_kurse()), fx.lies_leitzinsen(), t2.HAUPT_WOCHEN)
    return t2.gruppe(tr, tage, "T")[0]


def gleichstaende(fak):
    """Ränge ohne Rechenreste: Werte, die bis zur achten Stelle gleich sind, teilen sich den Platz."""
    aus = []
    for _, g in fak.groupby("freitag"):
        g = g.set_index("waehrung")
        for k in fk.KEYS:
            if k != "momentum":
                g[k] = fk.rang_skaliert(g[k + "_roh"].round(8))
        aus.append(g.reset_index())
    return pd.concat(aus, ignore_index=True)[fak.columns]


def vergleich(h2, andere):
    a, b = (t.set_index(["freitag", "waehrung"])[fk.KEYS] for t in (h2, andere))
    anders = pd.DataFrame(~np.isclose(a, b.loc[a.index], rtol=1e-9, atol=1e-9, equal_nan=True), a.index, a.columns)
    ka, kb = koerbe(h2), koerbe(andere)
    sa, sb = ampeln(h2), ampeln(andere)
    ergebnis = {name: {k: r[k] for k in ("wochen", "mittel_netto_pct", "spanne_pct", "p_einseitig")}
                for name, r in (("h2", rendite(h2)), ("geaendert", rendite(andere)))}
    return dict(raenge={k: int(n) for k, n in anders.sum().items() if n}, raenge_von=int(len(a)),
                wochen_mit_anderem_rang=int(anders.any(axis=1).groupby("freitag").any().sum()),
                ampeln=int((sa != sb.loc[sa.index]).sum()), koerbe=sum(ka[f] != kb[f] for f in ka),
                wochen=len(ka), t2=ergebnis)


# ---------------------------------------------------------------- Frage 3

def alter(freitage, d=None):
    """Alter der letzten bekannten Beobachtung am Freitag in Tagen."""
    d = fk.bereite_vor() if d is None else d
    makro = {"inflation": "inflation", "arbeit": "arbeitslos", "bip": "bip", "leistungsbilanz": "leistungsbilanz"}
    aus = {}
    for k in ("zinsrichtung", *makro, "bewertung", "cot"):
        werte = []
        for w in fk.WAEHRUNGEN:
            if k == "bewertung":
                datum, ab = d["real"].index, d["real"].verfuegbar_ab
            elif k == "cot":
                datum = pd.DatetimeIndex(d["cot"][fk.MARKT[w]].datum)
                ab = datum + fk.COT_LAG * TAG
            else:
                reihe = d["zr"][w] if k == "zinsrichtung" else d["mk"][w, makro[k]]
                datum, ab = reihe[0], reihe[1]
            n = np.searchsorted(pd.DatetimeIndex(ab).values, freitage.values, side="right")
            tage = np.where(n > 0, (freitage.values - datum.values[np.maximum(n - 1, 0)]) / np.timedelta64(1, "D"), np.nan)
            werte.append((w, tage))
        alle = np.concatenate([t for _, t in werte])
        aus[k] = dict(mittel=round(float(np.nanmean(alle))), hoechstens=round(float(np.nanmax(alle))),
                      waehrung=max(werte, key=lambda x: np.nanmax(x[1]))[0])
    return aus


def _h2():
    return fk.historie(ab=t2.SIGNAL_AB, bis=t2.ENDE)


def auswerten():
    probe = FREITAGE[::JEDER]
    with ProcessPoolExecutor(4) as pool:                # unabhängige Rechnungen nebeneinander
        h2, streng = pool.submit(_h2), pool.submit(historie, FREITAGE)
        tests = [pool.submit(zukunftstest, probe[i::2]) for i in range(2)]
        h2, streng, abweichungen = h2.result(), streng.result(), sum((t.result() for t in tests), [])
        teile = [pool.submit(vergleich, h2, t) for t in (streng, gleichstaende(h2))]
        v, gleich = (t.result() for t in teile)
    ref = json.loads(t2.PFAD.read_text("utf8"))["haupt"]
    if (v["t2"]["h2"]["wochen"], v["t2"]["h2"]["mittel_netto_pct"]) != (ref["wochen"], ref["mittel_netto_pct"]):
        raise ValueError("H2 stimmt nicht mit der gespeicherten T2-Prüfung überein")
    return dict(zukunftstest=dict(freitage=len(probe), werte=len(probe) * 8 * len(fk.KEYS), abweichungen=abweichungen),
                streng=v, gleichstand=gleich,
                abdeckung={k: round(float(h2[k].notna().mean()), 4) for k in fk.KEYS}, alter=alter(FREITAGE))


if __name__ == "__main__":
    if PFAD.exists():
        raise SystemExit("P9 ist bereits gespeichert.")
    text = json.dumps(auswerten(), ensure_ascii=False, indent=1, allow_nan=False)
    with PFAD.open("x", encoding="utf8") as datei:
        datei.write(text + "\n")
    print(text)
