from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

import paarauswahl as p


def gruppe():
    namen = ["EUR/USD", "EUR/JPY", "GBP/USD", "AUD/CAD"]
    paare = [dict(paar=name, abstand=6-i, klar=True, richtung="short" if i==1 else "long")
             for i, name in enumerate(namen)]
    fund = dict(paare=paare, top_paare=paare[:3],
                waehrungen=[dict(waehrung=w, faktoren=11) for w in p.fx.WAEHRUNGEN])
    markt = {w:dict(relativ=.1) for w in namen}
    korr = {str(n):np.full((4,4),.15).tolist() for n in p.FENSTER}
    korr.update(stand="2026-12-28", paare=namen)
    return fund, markt, korr


def test_kombination_schlaegt_gierige_auswahl():
    f,m,k = gruppe()
    alt = deepcopy(f)
    s = p.auswahl(f,m,k)
    assert [v["paar"] for v in s["liste"]] == ["EUR/JPY","GBP/USD","AUD/CAD"]
    assert s["vergleich"][0]["werte"] == [-.15,-.15]
    assert f == alt
    assert "EUR" in s["ersatz"][0]["grund"]


@pytest.mark.parametrize("wert",[None,.7,-.7,np.nan])
def test_beide_fenster_und_beide_vorzeichen(wert):
    f,m,k = gruppe()
    k["90"][1][2] = wert
    assert len(p.auswahl(f,m,k)["liste"]) == 2


def test_klarheit_und_abdeckung():
    f,m,k = gruppe()
    f["paare"][1]["klar"] = f["paare"][2]["klar"] = False
    assert [v["paar"] for v in p.auswahl(f,m,k)["liste"]] == ["EUR/USD","AUD/CAD"]
    for w in f["waehrungen"]:
        if w["waehrung"] == "USD":
            w["faktoren"] = 10
    assert [v["paar"] for v in p.auswahl(f,m,k)["liste"]] == ["EUR/JPY","AUD/CAD"]
    assert p.auswahl(f,{},k) is None


def test_spread_bei_gleichstand():
    f,m,k = gruppe()
    f["paare"] = f["paare"][:2]
    f["paare"][1]["abstand"] = 6
    m["EUR/USD"]["relativ"] = .2
    assert p.auswahl(f,m,k)["liste"][0]["paar"] == "EUR/JPY"


def test_marktwerte_nur_bekannte_kurse(monkeypatch):
    daten = pd.date_range("2026-01-01", periods=32)
    k = pd.DataFrame(dict(verfuegbar_ab=daten, wert=np.linspace(1.,1.3,32)),index=daten)
    k.loc[daten[-1],"verfuegbar_ab"] = daten[-1]+pd.Timedelta(days=1)
    monkeypatch.setattr(p.fx,"paar",lambda t,name:t.wert)
    assert p.marktwerte(k,daten[-1]) == p.marktwerte(k.iloc[:-1],daten[-1])
    assert p.marktwerte(k,daten[-1])["EUR/USD"]["spread"] == 1
    assert not p.marktwerte(k,daten[-1]+pd.Timedelta(days=9))
