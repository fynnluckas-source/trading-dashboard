"""6c gemäß PRUEFPROTOKOLL_U1.md. Lokal mit python pruefung_u1.py, kein Teil des täglichen Laufs."""
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd

import marktphasen as u1
import umfeld

BASIS = Path(__file__).resolve().parent
ERGEBNIS = BASIS / "daten" / "pruefung_u1.json"
KALENDER = pd.date_range("2011-01-01", "2025-12-31", freq="W-FRI", name="freitag")
BLOCK, ANZAHL, SEED = 13, 9999, 20261213
FEST = "cc94a892a670d0edadd920d96f1eace3b1a22d6c"


def renditen(index):
    """Exakt die Top-Auswahl und die Nettorechnung von T2, auf lückenloser Freitagsachse."""
    import faktoren as fk
    import fx_daten as fx
    import ampel_a2
    import pruefung_t2 as t2

    fak = fk.historie(bis="2025-12-31")
    preise = t2.paarkurse(fx.lies_kurse())
    zins = fx.lies_leitzinsen()
    erg = pd.DataFrame(index=index)
    for name, tabelle, keys in [("A1", fak, None), ("A2", ampel_a2.tabelle(fak), ampel_a2.KEYS)]:
        sig, tage = t2.signale(tabelle, regel_keys=keys)
        if not index.isin(tage).all() or tage.has_duplicates:
            raise ValueError("Unvollständige Faktorwochen")
        top = sig[(sig.gruppe == "T") & sig.freitag.isin(index)]
        trades = t2.handel(top, preise, zins, 4)
        if len(trades) != len(top) or not np.isfinite(trades.netto).all():
            raise ValueError("Unvollständige Handelsdaten")
        erg[name] = t2.je_woche(trades).netto.reindex(index)
    erg["A2_minus_A1"] = erg.A2 - erg.A1
    return erg


def episoden(maske):
    m = np.asarray(maske, dtype=bool)
    return int(np.count_nonzero(m & ~np.r_[False, m[:-1]])) if m.size else 0


def gruppen(phasen):
    r = phasen.risiko.where(phasen.risikostatus == "bestätigt", phasen.risikostatus)
    for k in ("Risk-on", "Risk-off", "Neutral", "vorläufig", "unbekannt"):
        yield k, (r == k).to_numpy()
    for k in u1.HINWEISE:
        for status in ("bestätigt", "inaktiv", "vorläufig", "unbekannt"):
            yield k + "_" + status, (phasen[k] == status).to_numpy()


def abdeckung(phasen):
    return {
        "freitage": len(phasen),
        "fehlend": {k: int(phasen[k].isna().sum()) for k in u1.FRIST},
        "fehlend_vor_4w": {k: int(phasen[k + "_datum_vor4w"].isna().sum()) for k in u1.FRIST},
        "gruppen": {k: {"wochen": int(m.sum()), "episoden": episoden(m)} for k, m in gruppen(phasen)},
    }


def ziehungen(n, anzahl=ANZAHL, block=BLOCK, seed=SEED):
    """Gemeinsame Kalenderblöcke. Der letzte Block ist ggf. kürzer."""
    start = np.random.default_rng(seed).integers(0, n, size=(anzahl, (n + block - 1) // block))
    return ((start[:, :, None] + np.arange(block)) % n).reshape(anzahl, -1)[:, :n].astype(np.int32)


def bootmittel(x, maske, indizes):
    """Wochen außerhalb der Gruppe bleiben im Kalender, aber ohne Gewicht im Gruppenmittel."""
    m = np.asarray(maske, dtype=bool)
    anzahl = m[indizes].sum(axis=1)
    summen = np.where(m, x, 0.)[indizes].sum(axis=1)
    return np.divide(summen, anzahl, out=np.full(len(anzahl), np.nan), where=anzahl > 0)


def spanne(boot):
    ok = np.isfinite(boot)
    aus = {"leere_ziehungen": int((~ok).sum())}
    if ok.mean() >= .95:
        aus["spanne95"] = np.quantile(boot[ok], [.025, .975]).round(5).tolist()
    return aus


def statistik(x, gruppe, indizes):
    x = np.asarray(x, dtype=float)
    m = gruppe & np.isfinite(x)
    n, e = int(m.sum()), episoden(m)
    info = {"wochen": n, "episoden": e, "ohne_auswahl": int(gruppe.sum()) - n}
    # Fehlende Trades dürfen eine zusammenhängende Phase nicht künstlich
    # über die Mindestzahl heben. Auch die ursprüngliche Gruppe muss sie erfüllen.
    if n < 30 or e < 5 or episoden(gruppe) < 5:
        return info, None
    boot = bootmittel(x, m, indizes)
    info.update(mittel_pct=round(float(x[m].mean()), 5), positiv=int((x[m] > 0).sum()),
                positiv_pct=round(float((x[m] > 0).mean() * 100), 2), **spanne(boot))
    return info, boot


def auswertung(phasen, netto, indizes):
    if not phasen.index.equals(netto.index) or not phasen.index.equals(
            pd.date_range(phasen.index[0], phasen.index[-1], freq="W-FRI")):
        raise ValueError("Freitagsachse nicht lückenlos und identisch")
    if indizes.shape[1] != len(phasen):
        raise ValueError("Falsche Blocklänge")
    erg = abdeckung(phasen)
    masken = dict(gruppen(phasen))
    ergebnisse = {}
    vergleich = {}
    for regel, serie in netto.items():
        wert = serie.to_numpy()
        boots = {}
        for name, maske in {"gesamt": np.ones(len(wert), bool), **masken}.items():
            if name.endswith(("vorläufig", "unbekannt")):
                continue
            s, boots[name] = statistik(wert, maske, indizes)
            ergebnisse.setdefault(name, {})[regel] = s
        for k in u1.HINWEISE:
            a, b = k + "_bestätigt", k + "_inaktiv"
            if boots[a] is None or boots[b] is None:
                continue
            delta = wert[masken[a] & np.isfinite(wert)].mean() - wert[masken[b] & np.isfinite(wert)].mean()
            vergleich.setdefault(k, {})[regel] = dict(differenz_pp=round(float(delta), 5),
                                                       **spanne(boots[a] - boots[b]))
    erg.update(ergebnisse=ergebnisse, hinweis_minus_inaktiv=vergleich)
    return erg


def auswerten():
    archiv = umfeld.lade_archiv()
    laeufe = {name: u1.phasen(archiv, KALENDER[0], KALENDER[-1], modus="historisch", verzoegert=v)
              for name, v in [("standard", False), ("spaeter", True)]}
    for name, p in laeufe.items():
        print(name, abdeckung(p), flush=True)
    netto = renditen(KALENDER)
    indizes = ziehungen(len(KALENDER))
    stand = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=BASIS, text=True).strip()
    archiv_hash = hashlib.sha256(umfeld.PFAD.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    erg = dict(regel=u1.REGEL, festgelegt=FEST, daten_commit=stand, archiv_sha256_lf=archiv_hash,
               skript_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
               von=str(KALENDER[0].date()), bis=str(KALENDER[-1].date()), block=BLOCK, ziehungen=ANZAHL, seed=SEED,
               einheit="Netto in Prozent je Signalwoche bei 4 Wochen Haltedauer, Differenzen in Prozentpunkten",
               hinweis="Deskriptiv. Bekannter Zeitraum, keine Freigabe. Unter 30 Wochen oder 5 Episoden nur Fallzahlen.",
               ohne_auswahl={k: [str(d.date()) for d in netto.index[netto[k].isna()]] for k in ("A1", "A2")})
    for name, p in laeufe.items():
        erg[name] = auswertung(p, netto, indizes)
    return erg


if __name__ == "__main__":
    ergebnis = auswerten()
    with ERGEBNIS.open("x", encoding="utf-8") as f:
        f.write(json.dumps(ergebnis, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(ERGEBNIS)
