"""6c. Künstliche, deterministische Kontrollen der Auswertung ohne Neuberechnung von T2."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pruefung_u1 as p


def test_kalenderbloecke_mit_luecken():
    n = 37
    idx = p.ziehungen(n, anzahl=23)
    assert idx.shape == (23, n)
    assert np.array_equal(idx, p.ziehungen(n, anzahl=23))
    for start in range(0, n, 13):
        assert np.all(np.diff(idx[:, start:start+13], axis=1) % n == 1)
    x = np.arange(n, dtype=float)
    x[7] = np.nan
    maske = (x % 3 == 1) & np.isfinite(x)
    erwartet = [x[z][maske[z]].mean() for z in idx]
    np.testing.assert_allclose(p.bootmittel(x, maske, idx), erwartet)


def test_episoden_und_mindestgroesse():
    m = np.tile([True] * 6 + [False] * 2, 5)
    x = np.arange(len(m), dtype=float)
    idx = p.ziehungen(len(x), 200)
    s, b = p.statistik(x, m, idx)
    assert s["episoden"] == 5 and s["wochen"] == 30 and b is not None
    x[0] = np.nan
    s, b = p.statistik(x, m, idx)
    assert s["ohne_auswahl"] == 1 and "mittel_pct" not in s and b is None
    assert p.statistik(x, np.ones(len(x), bool), idx)[1] is None
    assert p.episoden([True, True, False, True, False, True]) == 3


def test_leere_ziehungen():
    b = p.bootmittel([1, 2], [True, False], np.array([[1, 1], [1, 0]]))
    assert np.isnan(b[0]) and b[1] == 1
    assert p.spanne(b) == {"leere_ziehungen": 1}
    assert p.spanne(np.r_[np.nan, np.ones(19)])["spanne95"] == [1., 1.]


def test_zustaende_ueberlappen_und_gemeinsame_wochen():
    tage = pd.date_range("2020-01-03", periods=100, freq="W-FRI")
    a = np.arange(100) % 2 == 0
    ph = pd.DataFrame(index=tage)
    ph["risiko"] = np.where(a, "Risk-on", "Neutral")
    ph["risikostatus"] = "bestätigt"
    for r in p.u1.FRIST:
        ph[r], ph[r+"_datum_vor4w"] = 1., tage - pd.Timedelta(weeks=4)
    for k in p.u1.HINWEISE:
        ph[k] = np.where(a, "bestätigt", "inaktiv")
    ph.loc[tage[0], "risikostatus"] = "vorläufig"
    ph.loc[tage[1], "risikostatus"] = "unbekannt"
    n = pd.DataFrame({"A1": a.astype(float), "A2": a.astype(float) + 2}, index=tage)
    n.loc[tage[2], "A1"] = np.nan
    n.loc[tage[4], "A2"] = np.nan
    n["A2_minus_A1"] = n.A2 - n.A1
    idx = p.ziehungen(100, 100)
    e = p.auswertung(ph, n, idx)
    assert e["gruppen"]["Risk-on"]["wochen"] == 49
    assert e["gruppen"]["Neutral"]["wochen"] == 49
    assert e["ergebnisse"]["Risk-on"]["A2_minus_A1"]["wochen"] == 47
    assert e["ergebnisse"]["Risk-on"]["A2_minus_A1"]["spanne95"] == [2., 2.]
    for k in p.u1.HINWEISE:
        assert e["hinweis_minus_inaktiv"][k]["A1"]["differenz_pp"] == 1
    with pytest.raises(ValueError):
        p.auswertung(ph.drop(tage[1]), n.drop(tage[1]), idx[:, 1:])


def test_fehlende_trades_sind_keine_zusaetzlichen_marktphasen():
    x = np.ones(100)
    x[::10] = np.nan
    s, b = p.statistik(x, np.ones(100, bool), p.ziehungen(100, 100))
    assert s["episoden"] == 10 and b is None and "mittel_pct" not in s
