import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pruefung_ml1 as m

STUFEN = np.linspace(-1, 1, 8)


def daten(n=400, seed=1):
    rng = np.random.default_rng(seed)
    return np.column_stack([rng.permuted(np.tile(STUFEN, (n, 1)), axis=1).ravel() for _ in range(11)]), rng


def test_erste_teilung_wie_durchprobieren():
    """Die schnelle Suche muss dieselbe Teilung finden wie stures Durchprobieren aller Grenzen."""
    X, rng = daten(40)
    y = 0.3 * (X[:, 4] > 0.2) + rng.normal(0, 0.2, len(X))
    bester = min(((((y[l] - y[l].mean()) ** 2).sum() + ((y[~l] - y[~l].mean()) ** 2).sum()), j, g)
                 for j in range(11) for g in STUFEN[:-1] for l in [X[:, j] <= g + 1e-9] if min(l.sum(), (~l).sum()) >= 16)
    j, grenze, *_ = m.lerne(X, y, baeume=1)[1][0]
    assert (j, grenze) == (bester[1], pytest.approx(bester[2], abs=1e-5))


def test_findet_schwelle_und_kombination():
    """Gegenprobe: Ein Zusammenhang aus zwei Faktoren, den ein lineares Modell nicht sieht."""
    X, rng = daten()
    echt = 0.02 * ((X[:, 2] > 0) & (X[:, 7] > 0)) - 0.02 * ((X[:, 2] <= 0) & (X[:, 7] > 0))
    y = echt + rng.normal(0, 0.02, len(X))
    modell = m.lerne(X, y)
    X2, _ = daten(200, 9)
    echt2 = 0.02 * ((X2[:, 2] > 0) & (X2[:, 7] > 0)) - 0.02 * ((X2[:, 2] <= 0) & (X2[:, 7] > 0))
    assert np.corrcoef(m.vorhersage(modell, X2), echt2)[0, 1] > 0.9
    assert set(np.argsort(modell[2])[-2:]) == {2, 7}


def test_mindestgroesse_und_konstante():
    X, rng = daten(50)
    y = rng.normal(size=len(X))

    def blaetter(k, l):
        if not isinstance(k, tuple):
            return [int(l.sum())]
        r = np.round(X[:, k[0]], 6) <= k[1]
        return blaetter(k[2], l & r) + blaetter(k[3], l & ~r)
    for baum in m.lerne(X, y, baeume=10)[1]:
        b = blaetter(baum, np.ones(len(X), bool))
        assert sum(b) == len(X) and min(b) >= 20 and len(b) <= 4
    start, wald, _ = m.lerne(np.zeros((40, 11)), np.arange(40.), baeume=3)
    assert start == 19.5 and all(abs(b) < 1e-9 for b in wald)


@pytest.fixture(scope="module")
def reihe():
    fr = pd.date_range("2012-01-06", "2016-12-30", freq="W-FRI")
    X, rng = daten(len(fr))
    X = dict(zip(fr, X.reshape(len(fr), 8, 11)))
    z = pd.DataFrame(rng.normal(0, .02, (len(fr), 8)), index=fr, columns=m.W)
    return X, z, pd.Series(fr + pd.Timedelta(days=31), index=fr)


def test_spaetere_daten_aendern_die_prognose_nicht(reihe):
    X, z, aus = reihe
    a, _ = m.prognosen(X, z, aus, [2015])
    z2, X2 = z.copy(), dict(X)
    spaet = [f for f in z.index if aus[f] >= pd.Timestamp("2015-01-01")]
    z2.loc[spaet] = 99.
    X2.update({f: X[f][::-1] for f in spaet if f.year == 2014 or f.year > 2015})
    b, _ = m.prognosen(X2, z2, aus, [2015])
    for k in ("ML1", "ridge"):
        assert len(a[k]) == 52 and all((a[k][f] == b[k][f]).all() for f in a[k])
    frueh = z.copy()
    frueh.iloc[0] = 1.
    c, _ = m.prognosen(X, frueh, aus, [2015])
    assert any((a["ML1"][f] != c["ML1"][f]).any() for f in a["ML1"])


def test_lernwochen_enden_vor_dem_testjahr(reihe):
    _, z, aus = reihe
    lern = m.lernwochen(z, aus, 2014)
    assert max(aus[f] for f in lern) < pd.Timestamp("2014-01-01") and lern[-1] == pd.Timestamp("2013-11-29")


def test_pause_zaehlt_null_und_luecke_bricht_ab():
    P, zins = m.t2.paarkurse(m.fx.lies_kurse()), m.fx.lies_leitzinsen()
    f = [pd.Timestamp("2020-03-06"), pd.Timestamp("2020-03-13")]
    w = m.wochenwerte({"A": {f[0]: [("EUR/USD", "long")], f[1]: []}}, P, zins)["A"]
    assert w.netto.iloc[0] != 0 and w.netto.iloc[1] == 0 and list(w.trades) == [1, 0]
    with pytest.raises(ValueError):
        m.wochenwerte({"A": {pd.Timestamp("2026-12-25"): [("EUR/USD", "long")]}}, P, zins)


def test_gespeichertes_ergebnis_passt_zum_protokoll():
    e = json.loads(m.PFAD.read_text("utf8"))
    probe = json.loads((m.PFAD.parent / "gegenpruefung_ml1.json").read_text("utf8"))
    protokoll = m.PROTOKOLL.read_text("utf8")
    vorher = protokoll[:protokoll.index("## Änderungsprotokoll")] + "## Änderungsprotokoll\n\nKeine Einträge.\n"
    assert hashlib.sha256(vorher.encode()).hexdigest() == e["protokoll_sha256"]       # Abschnitte 1 bis 9 unverändert
    assert e["wochen"] == 626 and not e["vorwaertstest_vorschlagen"] and not e["bedingungen"]["hauptfrage_belegt"]
    assert probe["volle_zufallsprobe"]["in_ordnung"] and probe["zeittest"]["geaenderte_prognosen"] == 0
    assert probe["zweiter_rechenweg"]["abweichende_wochen"] == 0


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_anzeige():
    html = (m.HIER / "seite_vorlage.html").read_text(encoding="utf-8")
    fn = re.search(r"function lernmodellAnzeige\(.*?\n\}", html, re.S).group(0)
    js = f"""const z=(x,n=2)=>(x>0?"+":"")+x.toFixed(n);{fn};const M={m.PFAD.read_text("utf8")};
      const a=lernmodellAnzeige(M,z);M.haupt_ml1_minus_a1.mittel_netto_pct=-0.5;
      console.log(JSON.stringify([a,lernmodellAnzeige(M,z),lernmodellAnzeige(null,z)]))"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True)
    a, dahinter, fehlt = json.loads(r.stdout)
    assert "Nicht belegt." in a and "0.029 Prozentpunkte vor der Ampel A1" in a and "256 Wochen Pause" in a
    assert "0.500 Prozentpunkte hinter" in dahinter and "nicht verfügbar" in fehlt and "undefined" not in a
