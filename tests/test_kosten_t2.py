import pandas as pd
import pytest

import kosten_t2 as k


def test_vier_kostenfaelle():
    f = pd.Timestamp("2020-01-03")
    tage = pd.date_range(f, periods=32)
    signale = pd.DataFrame([dict(freitag=f, gruppe="T", paar="EUR/USD", richtung="long")])
    preise = pd.DataFrame({"EUR/USD": 1.0}, index=tage)
    zins = pd.DataFrame(0., index=tage, columns=k.t2.W)
    zins["EUR"] = 1.
    erg = k.vergleichen(signale, preise, zins)
    for name, spread, swap in [("standard", 1, .5), ("spread", 2, .5), ("swap", 1, 1.5), ("beide", 2, 1.5)]:
        assert erg[name]["netto"] == round((1-swap)*28/360 - spread*.01, 4)
    with pytest.raises(ValueError):
        k.vergleichen(signale, preise.iloc[:-1], zins)


def test_archiv():
    erg = k.laden()
    assert {s["wochen"] for s in erg.values()} == {780}
    assert {s["trades"] for s in erg.values()} == {2340}
    assert {s["brutto"] for s in erg.values()} == {0.1463}
    assert erg["spread"]["netto"] == 0.0577
    assert erg["swap"]["netto"] == 0.0048
    erg["standard"]["netto"] = 0
    with pytest.raises(ValueError):
        k.pruefen(erg, k.json.loads(k.t2.PFAD.read_text("utf8")))
