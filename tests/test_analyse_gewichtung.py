import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import analyse_gewichtung as ag
import faktoren as fk

W = ag.W


def test_gruppen_decken_jeden_faktor_genau_einmal():
    alle = [k for keys in ag.GRUPPEN.values() for k in keys]
    assert sorted(alle) == sorted(fk.KEYS)


def test_ueberschneidung_erkennt_gegenspieler():
    raenge = np.linspace(-1, 1, 8)
    zeilen = []
    for f in pd.date_range("2012-01-06", periods=3, freq="7D"):
        for i, w in enumerate(W):
            z = {"freitag": f, "waehrung": w, **{k: 0.0 for k in fk.KEYS}}
            z["carry"], z["leistungsbilanz"], z["zb"] = raenge[i], -raenge[i], raenge[i]
            zeilen.append(z)
    korr, stimmen = ag.ueberschneidung(pd.DataFrame(zeilen))
    assert korr.loc["carry", "leistungsbilanz"] == -1.0 and korr.loc["carry", "zb"] == 1.0
    assert stimmen["carry|leistungsbilanz"]["gleich"] == 0.0
    assert stimmen["carry|zb"]["gleich"] == 1.0
