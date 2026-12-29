"""Regression gegen T2, Kosten und statistische Kontrollfälle für P5."""
import json

import numpy as np
import pandas as pd
import pytest

import faktorpruefung_p5 as p


def test_auswahl_entspricht_t2():
    rng = np.random.default_rng(42)
    for _ in range(4):
        t = pd.DataFrame(rng.choice([-.8, -.4, 0., .4, .8], (8, 12)),
                         index=p.t2.W, columns=p.fk.KEYS + ["score"])
        t.loc["EUR", "arbeit"] = np.nan
        original = t.copy()
        aus, wechsel = p.woche(t)
        assert aus["A1"] == tuple(sorted(p.t2.auswahl(t)["T"]))
        for k in p.fk.KEYS:
            rest = [x for x in p.fk.KEYS if x != k]
            assert aus["ohne_" + k] == tuple(sorted(p.t2.auswahl(t, keys=rest)["T"]))
            assert 0 <= wechsel[k] <= 8
        pd.testing.assert_frame_equal(t, original)


def test_luecken_und_pausen():
    t = pd.DataFrame(0., index=p.t2.W, columns=p.fk.KEYS + ["score"])
    t["bip"] = np.nan
    aus, wechsel = p.woche(t)
    assert aus["A1"] == () and aus["plus_bip"] == aus["basis"]
    assert sum(wechsel.values()) == 0
    with pytest.raises(ValueError):
        p.woche(t.iloc[:-1])
    with pytest.raises(ValueError):
        p.auswahl(t.rename_axis("waehrung").reset_index().assign(freitag=p.FREITAGE[0]))


def test_wochen_inklusive_pause_richtung_und_kosten():
    f = p.FREITAGE[0]
    plan = pd.DataFrame({"lang":[(("EUR/USD","long"),)], "kurz":[(("EUR/USD","short"),)],
                         "pause":[()]}, index=[f])
    tage = pd.date_range(f, periods=32)
    kurse = pd.DataFrame({"EUR/USD": 1.}, index=tage)
    kurse.iloc[-1, 0] = 1.02
    zins = pd.DataFrame(0., index=tage, columns=p.t2.W)
    a, b = p.renditen([plan, plan], kurse, zins)
    pd.testing.assert_frame_equal(a,b)
    assert a.pause.iloc[0] == 0
    assert a.lang.iloc[0] > 0 > a.kurz.iloc[0]
    assert (a.lang + a.kurz).iloc[0] == pytest.approx(-2*(.01+.5*28/360))
    with pytest.raises(ValueError):
        p.renditen([plan], kurse.iloc[:-1], zins)


def test_blockbootstrap_null_und_spiegelung():
    assert p.intervall(np.zeros(52)) == ([0., 0.], 1.)
    x = np.arange(52) - 21
    a, pa = p.intervall(x)
    b, pb = p.intervall(-x)
    assert pa == pb and b == [-a[1], -a[0]]


def test_bericht_alle_vergleiche():
    d = json.loads(p.PFAD.read_text("utf8"))
    assert d["wochen"] == 782 and d["pausen"] == 2
    assert len({(e["art"], e["key"]) for e in d["zeilen"]}) == len(d["zeilen"]) == 24
    for e in d["zeilen"]:
        assert abs(e["diff"] - (e["a"] - e["b"])) < .00011
        assert e["auffaellig"] == (e["p_holm"] < .05)
        assert 0 <= e["korbwechsel"] <= d["wochen"]
