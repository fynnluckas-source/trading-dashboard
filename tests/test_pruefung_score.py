import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pruefung_score as ps

W = ps.W


def kurse_und_zins(tage=120):
    idx = pd.bdate_range("2026-01-01", periods=tage)
    k = pd.DataFrame({"USD": 1.0, "GBP": 1.0, "JPY": 1.0, "CHF": 1.0, "AUD": 1.0, "NZD": 1.0, "CAD": 1.0}, index=idx)
    z = pd.DataFrame({w: 0.0 for w in W}, index=pd.date_range("2025-12-01", "2026-12-31", freq="D"))
    return k, z


def test_tagesrendite_mit_carry():
    k, z = kurse_und_zins()
    z["AUD"] = 3.6                         # 3,6 % Zinsvorteil gegen USD
    k.loc["2026-01-05":, "GBP"] = 0.5      # 1 EUR = 0,5 GBP -> GBP verdoppelt sich gegen EUR und USD
    R, spot, carry = ps.tagesrenditen(k, z)
    assert spot.loc["2026-01-05", "GBP"] == pytest.approx(np.log(2))
    assert carry.loc["2026-01-02", "AUD"] == pytest.approx(0.036 / 360)                     # 1 Kalendertag
    montag = R.index[R.index.day_of_week == 0][0]
    assert carry.loc[montag, "AUD"] == pytest.approx(3 * 0.036 / 360)                       # Wochenende zählt mit
    assert (R["USD"] == 0).all()


def test_einstieg_erst_nach_dem_montag():
    tage = pd.bdate_range("2026-01-02", periods=30)
    p = ps.einstiege([pd.Timestamp("2026-01-09")], tage[1:])        # Renditetage beginnen am 05.01.
    # Montag 12.01. ist Einstieg, erste Rendite die vom 13.01.
    assert tage[1:][p.iloc[0]] == pd.Timestamp("2026-01-13")


def test_gewichte_drei_gegen_drei():
    g = ps.gewichte(dict(zip(W, [8, 7, 6, 5, 4, 3, 2, 1])))
    assert list(g[g > 0].index) == ["USD", "EUR", "GBP"] and list(g[g < 0].index) == ["AUD", "NZD", "CAD"]
    assert g.sum() == pytest.approx(0) and g[g > 0].sum() == pytest.approx(1)


def test_portfolio_kosten_und_rendite():
    tage = pd.bdate_range("2026-01-05", periods=80)
    R = pd.DataFrame(0.0, index=tage, columns=W)
    R["USD"] = 0.0
    R["EUR"] = 0.001                        # EUR steigt jeden Tag 0,1 %
    freitage = pd.date_range("2026-01-02", periods=8, freq="W-FRI")
    sig = pd.DataFrame([dict(zip(W, [0, 8, 7, 6, 1, 2, 3, 4]))] * len(freitage), index=freitage)  # EUR, GBP, JPY long
    p = ps.portfolio(R, sig, kosten_seite=0.0, swap=0.0, bis="2027-01-01")
    voll = p.loc[p.index >= p.index[0] + pd.Timedelta(days=40), "brutto"]
    assert voll.iloc[:10].mean() == pytest.approx(0.001 / 3)          # 1/3 Gewicht auf EUR, alle 4 Tranchen aktiv
    pk = ps.portfolio(R * 0, sig, kosten_seite=0.0003, swap=0.0, bis="2027-01-01")
    # jede der 4 Tranchen öffnet einmal 6 Seiten zu je 1/3: 0,03 % × 2 / 4 je Tranche, danach keine Umschichtung
    assert -pk["netto"].sum() == pytest.approx(4 * 0.0003 * 2 / 4)


def test_z3v2_nie_mehr_als_vier_viertel():
    tage = pd.bdate_range("2026-01-05", periods=160)
    tage = tage.drop([pd.Timestamp("2026-04-03"), pd.Timestamp("2026-04-06"), pd.Timestamp("2026-05-01")])   # Feiertage
    R = pd.DataFrame(0.0, index=tage, columns=W)
    R["EUR"] = 0.001
    freitage = pd.date_range("2026-01-02", periods=26, freq="W-FRI")
    sig = pd.DataFrame([dict(zip(W, [0, 8, 7, 6, 1, 2, 3, 4]))] * len(freitage), index=freitage)
    alt = ps.portfolio(R, sig, kosten_seite=0.0, swap=0.0, bis="2027-01-01")
    neu = ps.portfolio(R, sig, kosten_seite=0.0, swap=0.0, bis="2027-01-01", wochen=4)
    assert alt["belegung"].max() == pytest.approx(1.25)                # Z3: an Feiertagen fünf Viertel
    assert neu["belegung"].max() == pytest.approx(1.0)                 # Z3-v2: höchstens vier
    voll = neu.loc["2026-02-10":"2026-06-01"]
    assert (voll["belegung"].round(9) == 1).all()
    assert voll["brutto"].mean() == pytest.approx(0.001 / 3)


def test_z3v2_ausstieg_ist_einstieg_der_tranche_vier_wochen_spaeter():
    tage = pd.bdate_range("2026-01-05", periods=60).drop(pd.Timestamp("2026-02-02"))   # Montag 02.02. kein Fixing
    q = ps.ausstiege([pd.Timestamp("2026-01-02")], tage, 4)
    e = ps.einstiege([pd.Timestamp("2026-01-30")], tage)
    assert q.iloc[0] == e.iloc[0] and tage[q.iloc[0] - 1] == pd.Timestamp("2026-02-03")
    R = pd.DataFrame(0.0, index=tage, columns=W)
    R["AUD"] = 0.01
    z = ps.ziel(R, [pd.Timestamp("2026-01-02")], wochen=4)
    assert z.loc["2026-01-02", "AUD"] == pytest.approx(0.01 * 20 * 7 / 8)     # 06.01. bis 03.02. = 20 Kurstage


def test_ziel_ist_querschnittsbereinigt():
    tage = pd.bdate_range("2026-01-05", periods=60)
    R = pd.DataFrame(0.0, index=tage, columns=W)
    R["AUD"] = 0.01
    z = ps.ziel(R, [pd.Timestamp("2026-01-02")], horizont=20)
    assert z.sum(axis=1).iloc[0] == pytest.approx(0)
    assert z.loc["2026-01-02", "AUD"] == pytest.approx(0.2 - 0.2 / 8)


def test_bootstrap_und_kennzahlen():
    rng = np.random.default_rng(1)
    x = rng.normal(0.001, 0.005, 2000)
    k = ps.kennzahlen(x)
    assert k["p_einseitig"] < 0.01 and k["untergrenze_pct"] > 0
    k0 = ps.kennzahlen(rng.normal(0, 0.005, 2000))
    assert k0["p_einseitig"] > 0.01


def test_holm():
    a = ps.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert a["a"] == pytest.approx(0.03) and a["c"] == pytest.approx(0.06) and a["b"] == pytest.approx(0.06)


def test_ridge_findet_gewicht():
    rng = np.random.default_rng(2)
    X = rng.normal(size=(500, 3))
    y = X @ np.array([1.0, 0.0, -0.5]) + rng.normal(0, 0.1, 500)
    b = ps.ridge(X, y, 1.0)
    assert b[0] == pytest.approx(1.0, abs=0.05) and b[2] == pytest.approx(-0.5, abs=0.05)
