from itertools import product

import pandas as pd
import pytest

import fundamental_seite as fs


def stimmen(werte):
    return fs.stimmung(pd.Series(werte, index=fs.fk.KEYS, dtype=float))


@pytest.mark.parametrize("vorzeichen", [1, -1])
def test_schwelle_und_puffer(vorzeichen):
    s = stimmen([vorzeichen]*5 + [0]*3 + [-vorzeichen]*3)
    assert fs.stabilitaet(s) == dict(urteil="knapp", gleich=6,
                                    wechsel={k: "neutral" for k in fs.fk.KEYS[:5]})
    assert fs.stabilitaet(stimmen([vorzeichen]*6 + [0]*2 + [-vorzeichen]*3)) == dict(
        urteil="stabil", gleich=11, wechsel={})


def test_neutral_und_fehlend():
    assert fs.stabilitaet(stimmen([0]*11))["urteil"] == "stabil"
    assert fs.stabilitaet(stimmen([None]*11)) == dict(urteil=None, gleich=0, wechsel={})
    assert fs.stabilitaet(stimmen([1, 1, -1, 0] + [None]*7)) == dict(
        urteil=None, gleich=3, wechsel={fs.fk.KEYS[2]: "long"})


def test_alle_stimmenverteilungen_gegen_echte_neuberechnung():
    for a, b in product(range(12), repeat=2):
        if a+b > 11:
            continue
        werte = [0.4]*a + [-0.4]*b + [0]*(11-a-b)
        s = stimmen(werte)
        erwartet = {}
        for i, k in enumerate(fs.fk.KEYS):
            neu = stimmen(werte[:i] + [None] + werte[i+1:])["ampel"]
            if neu != s["ampel"]:
                erwartet[k] = neu
        assert fs.stabilitaet(s)["wechsel"] == erwartet
