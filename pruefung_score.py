r"""Etappe Z3: Prüfung des Fundamental-Scores nach PRUEFPROTOKOLL.md (Haupthypothese, Nebenauswertungen, ML-Herausforderer).

Ablauf je Freitag (Signal) im Zeitraum 2011 bis 2025:
  Einstieg   EZB-Referenzkurs am folgenden Montag (Feiertag: nächster Kurstag)
  Ausstieg   20 EZB-Kurstage nach dem Einstieg
  Rendite    je Währung gegen USD: Log-Kursänderung plus Zinsdifferenz zum USD × Kalendertage / 360 (USD = 0)
  Portfolio  3 stärkste Währungen long, 3 schwächste short, je 1/3. Vier überlappende Tranchen (je 1/4 des Kapitals).
  Kosten     0,03 % je gehandelter Währungsseite: bei jedem Tranchenwechsel auf die Gewichtsänderung der Tranche
             (Öffnen, Schließen und Drehen einzelner Währungen). Dazu 0,5 % pro Jahr Swap-Abschlag auf das gehaltene Volumen
             einer Seite (entspricht dem Volumen der gehaltenen Paare).
  Test       Mittlere Tagesrendite nach Kosten, Block-Bootstrap mit Blöcken von 63 Kurstagen (3 Monate, Kreis-Variante),
             9.999 Ziehungen, fester Zufallsstartwert. Bestanden, wenn das 5-%-Quantil (einseitig) über 0 liegt.

Ausgabe: daten/pruefung_score.json und ein Textbericht auf dem Bildschirm.
Start:   .venv/Scripts/python.exe pruefung_score.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fx_daten as fx

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "pruefung_score.json"
W = fx.WAEHRUNGEN

HORIZONT = 20
NEBEN_HORIZONTE = (5, 10)
N_SEITE = 3
KOSTEN_SEITE = 0.0003          # 0,03 % je gehandelter Währungsseite
SWAP_ABSCHLAG = 0.005          # 0,5 % pro Jahr
SIGNAL_AB, ENDE = "2011-01-01", "2025-12-31"
TEILZEITRAEUME = (("2011-01-01", "2017-12-31"), ("2018-01-01", "2025-12-31"))
BLOCK = 63
ZIEHUNGEN = 9999
SEED = 20261209
ALPHA = 0.05
HANDELSTAGE = 252
RIDGE_ANTEIL = 0.1             # Ridge-Strafe = 0,1 × Zahl der Trainingszeilen (fest, ohne Abstimmung)
ML_TRAINING_AB = fk.ERSTER_FREITAG


# ---------------------------------------------------------------- Renditen

def tagesrenditen(kurse, leitzins):
    """Je EZB-Kurstag und Währung: Log-Kursänderung gegen USD plus Zinsdifferenz zum USD für die Kalendertage seit dem Vortag."""
    usd_wert = pd.DataFrame({w: (kurse["USD"] if w == "EUR" else kurse["USD"] / kurse[w]) for w in W if w != "USD"})
    usd_wert["USD"] = 1.0
    usd_wert = usd_wert[W].dropna()
    spot = np.log(usd_wert).diff()
    tage = usd_wert.index.to_series().diff().dt.days
    zins = leitzins[W].reindex(leitzins.index.union(usd_wert.index)).ffill().reindex(usd_wert.index)
    diff = zins.sub(zins["USD"], axis=0).shift(1)                 # Zins vom Vortag gilt für die Tage bis heute
    carry = diff.mul(tage, axis=0) / 100 / 360
    gesamt = (spot + carry).iloc[1:]
    gueltig = gesamt.notna().all(axis=1)              # erst ab dem ersten Tag mit allen Leitzinsen (2009)
    erster = gueltig.idxmax()
    return gesamt[erster:], spot.iloc[1:][erster:], carry.iloc[1:][erster:]


def einstiege(freitage, renditetage):
    """Position der ersten Renditezeile NACH dem Einstieg. renditetage[i] = Kurstag, an dem Tagesrendite i endet.
    Einstieg E = erster Kurstag ab dem Montag nach dem Freitag. Die Rendite, die an E endet, gehört noch nicht dazu."""
    e = renditetage.searchsorted(pd.DatetimeIndex(freitage) + pd.Timedelta(days=3), side="left")
    return pd.Series(e + 1, index=pd.DatetimeIndex(freitage))


def ziel(R, freitage, horizont=HORIZONT):
    """Je Freitag und Währung: Summe der Tagesrenditen vom Einstieg bis zum Ausstieg, vom Durchschnitt der 8 bereinigt.
    Nur Freitage, deren Ausstieg in den Daten liegt."""
    kum = np.vstack([np.zeros(len(W)), np.cumsum(R.values, axis=0)])
    e = einstiege(freitage, R.index)
    # Einstieg: Renditezeilen p .. p+h-1 (die ersten h Kurstage nach dem Einstiegstag)
    zeilen, idx = [], []
    for f, p in e.items():
        a, b = p, p + horizont
        if b > len(R):
            continue
        zeilen.append(kum[b] - kum[a])
        idx.append(f)
    z = pd.DataFrame(zeilen, index=pd.DatetimeIndex(idx, name="freitag"), columns=W)
    return z.sub(z.mean(axis=1), axis=0)


def gewichte(werte, n=N_SEITE):
    """Score je Währung -> Gewichte: n stärkste +1/n, n schwächste -1/n. Fehlend zählt als 0 (Mitte)."""
    s = pd.Series(werte, dtype=float).reindex(W).fillna(0.0)
    o = s.sort_values(kind="stable")
    g = pd.Series(0.0, index=W)
    g[o.index[-n:]] = 1.0 / n
    g[o.index[:n]] = -1.0 / n
    return g


def portfolio(R, signale, horizont=HORIZONT, kosten_seite=KOSTEN_SEITE, swap=SWAP_ABSCHLAG, bis=ENDE):
    """Tägliche Portfolio-Renditen (brutto, Kosten, netto) aus überlappenden Tranchen.
    signale: DataFrame Freitag x Währung mit dem Score (höher = stärker).
    Tranche zu Freitag f: Einstieg am Kurstag e, hält die Renditezeilen e .. e+h-1, Gewicht 1/K mit K = h/5."""
    K = horizont // 5
    n = len(R)
    brutto = np.zeros(n)
    kosten = np.zeros(n)
    tage = np.r_[0, np.diff(R.index.values).astype("timedelta64[D]").astype(float)]
    tage[0] = 1
    e = einstiege(signale.index, R.index)
    vorher = [pd.Series(0.0, index=W) for _ in range(K)]            # Gewichte der Tranche, die im selben Platz lief
    for i, (f, p) in enumerate(e.items()):
        if p >= n:
            break
        g = gewichte(signale.loc[f])
        platz = i % K
        ende = min(p + horizont, n)
        brutto[p:ende] += (R.values[p:ende] @ g.values) / K
        kosten[p] += kosten_seite * float((g - vorher[platz]).abs().sum()) / K
        kosten[p:ende] += swap * tage[p:ende] / 360 * float(g[g > 0].sum()) / K
        vorher[platz] = g
    df = pd.DataFrame({"brutto": brutto, "kosten": kosten}, index=R.index)
    df["netto"] = df["brutto"] - df["kosten"]
    erster = R.index[e.iloc[0]] if len(e) and e.iloc[0] < n else R.index[0]
    return df[(df.index >= erster) & (df.index <= pd.Timestamp(bis))]


# ---------------------------------------------------------------- Statistik

def block_bootstrap(werte, block=BLOCK, ziehungen=ZIEHUNGEN, seed=SEED):
    """Kreis-Block-Bootstrap des Mittelwerts (wie im Forex-Tool): ganze Blöcke aufeinanderfolgender Tage."""
    x = np.asarray(werte, dtype=float)
    n = len(x)
    rng = np.random.default_rng(seed)
    voll, rest = divmod(n, block)
    erweitert = np.concatenate([x, x[:block - 1]])
    praefix = np.concatenate([[0.0], np.cumsum(erweitert)])
    start = np.arange(n)
    summe_voll = praefix[start + block] - praefix[start]
    summe_rest = praefix[start + rest] - praefix[start]
    aus = np.empty(ziehungen)
    for lo in range(0, ziehungen, 1024):
        hi = min(lo + 1024, ziehungen)
        z = rng.integers(0, n, size=(hi - lo, voll + bool(rest)))
        s = summe_voll[z[:, :voll]].sum(axis=1)
        if rest:
            s += summe_rest[z[:, -1]]
        aus[lo:hi] = s / n
    return aus


def kennzahlen(tag, block=BLOCK, alpha=ALPHA, periodisch=HANDELSTAGE):
    """Jahresrendite, Schwankung, Sharpe, einseitige Untergrenze und p-Wert aus einer Reihe von Tages- (oder Wochen-)Renditen."""
    x = np.asarray(tag, dtype=float)
    boot = block_bootstrap(x, block)
    mittel = x.mean()
    vol = x.std(ddof=1) * np.sqrt(periodisch)
    kum = np.cumsum(x)
    return {
        "jahresrendite_pct": round(float(mittel * periodisch * 100), 3),
        "schwankung_pct": round(float(vol * 100), 3),
        "sharpe": round(float(mittel * periodisch / vol), 3) if vol > 0 else None,
        "untergrenze_pct": round(float(np.quantile(boot, alpha) * periodisch * 100), 3),
        "p_einseitig": round(float((boot <= 0).mean()), 4),
        "max_rueckgang_pct": round(float((kum - np.maximum.accumulate(np.r_[0, kum])[1:]).min() * 100), 2),
        "tage": int(len(x)),
    }


def holm(p):
    """Holm-Korrektur: angepasste p-Werte in der ursprünglichen Reihenfolge."""
    p = pd.Series(p, dtype=float)
    o = p.sort_values()
    m = len(p)
    angepasst = (o * (m - np.arange(m))).cummax().clip(upper=1.0)
    return angepasst.reindex(p.index)


def rang_korrelation(signale, z):
    """Je Freitag: Spearman-Korrelation zwischen Score und späterer bereinigter Rendite."""
    gemeinsam = signale.index.intersection(z.index)
    ic = [signale.loc[f].rank().corr(z.loc[f].rank()) for f in gemeinsam]
    return pd.Series(ic, index=gemeinsam).dropna()


# ---------------------------------------------------------------- ML-Herausforderer

def ridge(X, y, strafe):
    return np.linalg.solve(X.T @ X + strafe * np.eye(X.shape[1]), X.T @ y)


def ml_signale(fak, z, jahre, ausstieg):
    """Ridge auf den 11 Faktor-Rängen. Für jedes Testjahr nur Wochen, deren Ausstieg vor dem 1. Januar dieses Jahres lag.
    Rückgabe: (Signale Freitag x Währung, Gewichte je Jahr)."""
    breit = {k: fak.pivot(index="freitag", columns="waehrung", values=k)[W].fillna(0.0) for k in fk.KEYS}
    signale, gew = [], {}
    for jahr in jahre:
        grenze = pd.Timestamp(f"{jahr}-01-01")
        train = [f for f in z.index if f >= pd.Timestamp(ML_TRAINING_AB) and ausstieg[f] < grenze]
        X = np.column_stack([np.concatenate([breit[k].loc[f].values for f in train]) for k in fk.KEYS])
        y = np.concatenate([z.loc[f].values for f in train])
        b = ridge(X, y, RIDGE_ANTEIL * len(y))
        gew[jahr] = dict(zip(fk.KEYS, np.round(b * 1000, 3)))          # in Promille Rendite je Rangpunkt
        test = [f for f in breit["carry"].index if f.year == jahr]
        for f in test:
            x = np.column_stack([breit[k].loc[f].values for k in fk.KEYS])
            signale.append(pd.Series(x @ b, index=W, name=f))
    return pd.DataFrame(signale), gew


# ---------------------------------------------------------------- Gesamtlauf

def signal_tabelle(fak, spalte):
    return fak.pivot(index="freitag", columns="waehrung", values=spalte)[W]


def auswerten(fak=None, R=None):
    fak = fk.lies() if fak is None else fak
    if R is None:
        R, _, _ = tagesrenditen(fx.lies_kurse(), fx.lies_leitzinsen())
    fr = signal_tabelle(fak, "score")
    fr = fr[(fr.index >= SIGNAL_AB) & (fr.index <= ENDE)]
    erg = {"protokoll": "PRUEFPROTOKOLL.md", "zeitraum": [SIGNAL_AB, ENDE], "freitage": int(len(fr))}

    # Haupthypothese
    p = portfolio(R, fr)
    haupt = kennzahlen(p["netto"])
    haupt["brutto_jahresrendite_pct"] = round(float(p["brutto"].mean() * HANDELSTAGE * 100), 3)
    haupt["kosten_pro_jahr_pct"] = round(float(p["kosten"].mean() * HANDELSTAGE * 100), 3)
    haupt["bestanden"] = bool(haupt["untergrenze_pct"] > 0)
    jahr = p["netto"].groupby(p.index.year).sum() * 100
    haupt["jahre_pct"] = {int(j): round(float(v), 2) for j, v in jahr.items()}
    erg["haupt"] = haupt

    # Nebenauswertungen
    neben = {}
    alle_fr = signal_tabelle(fak, "score")
    z20 = ziel(R, alle_fr.index)
    ic = rang_korrelation(fr, z20)
    ic_k = kennzahlen(ic.values, block=13, periodisch=1)
    neben["rangkorrelation"] = {"mittel": round(float(ic.mean()), 4), "anteil_positiv": round(float((ic > 0).mean()), 3),
                                "untergrenze": ic_k["untergrenze_pct"] / 100, "p_einseitig": ic_k["p_einseitig"], "wochen": int(len(ic))}
    neben["horizonte"] = {}
    for h in NEBEN_HORIZONTE:
        neben["horizonte"][h] = kennzahlen(portfolio(R, fr, horizont=h)["netto"])
    neben["doppelte_kosten"] = kennzahlen(portfolio(R, fr, kosten_seite=2 * KOSTEN_SEITE, swap=2 * SWAP_ABSCHLAG)["netto"])
    neben["teilzeitraeume"] = {f"{a[:4]}-{b[:4]}": kennzahlen(p["netto"][(p.index >= a) & (p.index <= b)]) for a, b in TEILZEITRAEUME}
    einzel = {}
    for k in fk.KEYS:
        s = signal_tabelle(fak, k)
        s = s[(s.index >= SIGNAL_AB) & (s.index <= ENDE)]
        einzel[k] = kennzahlen(portfolio(R, s)["netto"])
    angepasst = holm({k: v["p_einseitig"] for k, v in einzel.items()})
    for k in einzel:
        einzel[k]["p_holm"] = round(float(angepasst[k]), 4)
    neben["einzelfaktoren"] = einzel
    erg["neben"] = neben

    # ML-Herausforderer
    e = einstiege(z20.index, R.index)
    ausstieg = pd.Series([R.index[min(i + HORIZONT - 1, len(R) - 1)] for i in e.values], index=z20.index)
    jahre = range(int(SIGNAL_AB[:4]), int(ENDE[:4]) + 1)
    ml, gew = ml_signale(fak, z20, jahre, ausstieg)
    pm = portfolio(R, ml)
    gemeinsam = p.index.intersection(pm.index)
    unterschied = pm.loc[gemeinsam, "netto"] - p.loc[gemeinsam, "netto"]
    erg["ml"] = {"ridge": kennzahlen(pm["netto"]), "unterschied_zu_gleich": kennzahlen(unterschied),
                 "gewichte_promille_je_jahr": {int(j): v for j, v in gew.items()}}
    erg["ml"]["schlaegt_gleichgewichtung"] = bool(erg["ml"]["unterschied_zu_gleich"]["untergrenze_pct"] > 0)
    return erg


def bericht(e):
    h = e["haupt"]
    z = [f"Prüfung Fundamental-Score {e['zeitraum'][0][:4]} bis {e['zeitraum'][1][:4]} ({e['freitage']} Freitage)",
         "",
         f"HAUPTHYPOTHESE: {'BESTANDEN' if h['bestanden'] else 'NICHT BESTANDEN'}",
         f"  Rendite nach Kosten {h['jahresrendite_pct']:+.2f} % pro Jahr (brutto {h['brutto_jahresrendite_pct']:+.2f} %, Kosten {h['kosten_pro_jahr_pct']:.2f} %)",
         f"  Untergrenze (einseitig 95 %) {h['untergrenze_pct']:+.2f} %, p = {h['p_einseitig']:.3f}",
         f"  Schwankung {h['schwankung_pct']:.2f} %, Sharpe {h['sharpe']:+.2f}, größter Rückgang {h['max_rueckgang_pct']:.1f} %",
         "  Jahre: " + " ".join(f"{j}:{v:+.1f}" for j, v in h["jahre_pct"].items()),
         "", "NEBENAUSWERTUNGEN (entscheiden nicht):"]
    n = e["neben"]
    rk = n["rangkorrelation"]
    z.append(f"  Rangkorrelation Score/Rendite: Mittel {rk['mittel']:+.3f}, positiv in {rk['anteil_positiv']:.0%} der Wochen, p = {rk['p_einseitig']:.3f}")
    for hz, k in n["horizonte"].items():
        z.append(f"  Horizont {hz} Tage: {k['jahresrendite_pct']:+.2f} % p. a., Sharpe {k['sharpe']:+.2f}, p = {k['p_einseitig']:.3f}")
    k = n["doppelte_kosten"]
    z.append(f"  Doppelte Kosten: {k['jahresrendite_pct']:+.2f} % p. a., p = {k['p_einseitig']:.3f}")
    for t, k in n["teilzeitraeume"].items():
        z.append(f"  {t}: {k['jahresrendite_pct']:+.2f} % p. a., Sharpe {k['sharpe']:+.2f}, p = {k['p_einseitig']:.3f}")
    z.append("  Einzelfaktoren (nach Kosten, p einseitig / nach Holm):")
    for f_, k in sorted(n["einzelfaktoren"].items(), key=lambda x: -x[1]["jahresrendite_pct"]):
        z.append(f"    {f_:16s} {k['jahresrendite_pct']:+6.2f} % p. a.  Sharpe {k['sharpe']:+.2f}  p {k['p_einseitig']:.3f} / {k['p_holm']:.3f}")
    m = e["ml"]
    z += ["", f"ML-HERAUSFORDERER (Ridge): {m['ridge']['jahresrendite_pct']:+.2f} % p. a., Sharpe {m['ridge']['sharpe']:+.2f}",
          f"  Unterschied zur Gleichgewichtung {m['unterschied_zu_gleich']['jahresrendite_pct']:+.2f} % p. a., Untergrenze "
          f"{m['unterschied_zu_gleich']['untergrenze_pct']:+.2f} %  -> {'schlägt' if m['schlaegt_gleichgewichtung'] else 'schlägt NICHT'} die Gleichgewichtung"]
    return "\n".join(z)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ergebnis = auswerten()
    PFAD.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    print(bericht(ergebnis))
