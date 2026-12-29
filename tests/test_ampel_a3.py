"""A3 mit erfundenen Signalen und getrenntem Wochenarchiv."""
import json

import numpy as np
import pandas as pd
import pytest

import ampel_a2 as a2
import ampel_a3 as a3
import pruefung_a3 as pr
import pruefung_t2 as t2

F = pd.Timestamp("2027-01-01")


def daten():
    t = pd.DataFrame(0., index=t2.W, columns=a3.SPALTEN)
    t["zinsrichtung"] = np.linspace(-1, 1, 8)
    t["zb"] = -t.zinsrichtung
    t["cot"] = t["saison"] = 1.
    return t


def test_null_ist_neutral_fehlend_bleibt_fehlend():
    t = daten()
    t.loc["EUR", "cot"] = np.nan
    t.loc["JPY", "saison_roh"] = np.nan
    t.loc["NZD", "zinsrichtung"] = np.nan
    alt = t.copy()
    g = a3.nullregel(t)
    pd.testing.assert_frame_equal(t, alt)
    assert g.loc["USD", "cot"] == g.loc["USD", "saison"] == 0
    assert np.isnan(g.loc["EUR", "cot"]) and np.isnan(g.loc["JPY", "saison"])
    assert g.loc["USD", "zinsausblick"] == -1
    assert g.loc["NZD", "zinsausblick"] == 0
    t.loc[["USD", "CAD"], "zinsrichtung"] = np.nan
    assert a3.nullregel(t)["zinsausblick"].isna().all()


def test_schwelle_abdeckung_top():
    t = pd.DataFrame(0., index=t2.W, columns=a2.KEYS)
    t.loc["USD", a2.KEYS[:2]] = 1
    t.loc["EUR", a2.KEYS[:3]] = -1
    assert a3.auswahl(t)[1] == []
    t.loc["USD", a2.KEYS[2]] = 1
    t.loc["USD", a2.KEYS[-2:]] = np.nan
    assert a3.auswahl(t)[1] == [("EUR/USD", "short")]
    t.loc["USD", a2.KEYS[-3]] = np.nan
    st, top = a3.auswahl(t)
    assert "USD" not in st and not top
    t.loc[["CAD", "AUD", "GBP", "JPY"], a2.KEYS[:4]] = 1
    assert len(a3.auswahl(t)[1]) == 3


def test_getrenntes_wochenfoto(tmp_path):
    p = tmp_path / "test.csv"
    fak = daten().rename_axis("waehrung").reset_index().assign(freitag=F)
    assert not a3.archivieren(fak, "2027-01-04T13:00Z", p)
    assert not a3.archivieren(fak.assign(freitag=F-pd.Timedelta(weeks=1)), "2026-12-26T09:00Z", p)
    assert a3.archivieren(fak, "2027-01-02T09:00Z", p)
    assert not a3.archivieren(fak.assign(cot=0.), "2027-01-03T08:00Z", p)
    assert list(a3.fotos(p))[0][1].loc["EUR", "cot"] == 1.
    assert pr.fuer_seite("2027-01-12", p)["vor"]["fehlend"] == 1
    with p.open("a", encoding="utf8") as file:
        file.write(p.read_text("utf8").splitlines()[1]+"\n")
    with pytest.raises(ValueError):
        list(a3.fotos(p))


def test_pausen_luecken_konzentration():
    tage = pd.date_range(F, periods=80)
    preise = pd.DataFrame({"EUR/USD": 1., "GBP/USD": 1.}, index=tage)
    zins = pd.DataFrame(0., index=tage, columns=t2.W)
    a = [("EUR/USD", "long"), ("GBP/USD", "long")]
    st = {"USD": "short", "EUR": "long", "GBP": "long"}
    wo = pd.Timedelta(weeks=1)
    g = {F: dict(A1=a, A3=[], status=st),
         F+wo: dict(A1=[], A3=[], status={}),
         F+4*wo: dict(A1=a, A3=a, status=st),
         F+9*wo: dict(A1=[], A3=[], status=st)}
    r = pr.vergleich(g, preise, zins)
    assert r["wochen"] == 2 and r["offen"] == r["zu_wenig"] == 1
    assert r["A3"]["mehrfach"] == 1 and r["A3"]["pause"] == 2
    assert r["differenz"] > 0 and r["spanne"] is None
    assert r["gleich"] == r["vergleichbar"] == 3
    preise.loc[F + pd.Timedelta(days=3), "GBP/USD"] = np.nan
    r = pr.vergleich(g, preise, zins)
    assert r["wochen"] == r["luecke"] == 1 and r["differenz"] == 0
    json.dumps(r, allow_nan=False)


def test_diagnose_und_bootstrap():
    t = daten()
    dg = pr.lage([(F, t)], diagnose=True)
    assert dg[F]["diagnose"]["A2"][1] == t2.auswahl(a2.tabelle(t), regel_keys=a2.KEYS)["T"]
    assert pr.einzelregeln(dg)["A2"]["andere_ampel"] == 0
    tage = pd.date_range(F, periods=250)
    g = {f: dict(A1=[], A3=[], status={"USD":"neutral", "EUR":"neutral"})
         for f in pd.date_range(F, periods=26, freq="W-FRI")}
    r = pr.vergleich(g, pd.DataFrame(index=tage), pd.DataFrame(0., index=tage, columns=t2.W))
    assert r["spanne"] == [0, 0]
