"""Publikation, Erfassungszeit und Rückrechnung. Keine Netz- oder Produktivzugriffe."""
import sys
from pathlib import Path

import pandas as pd
import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import amtliche_daten as ad
import rueckblick as h2
import wochenstand as ws
import faktoren as fk

JP = ("消費者物価指数 全国 2026年（令和8年）10月分（2026年11月20日公表）"
      " (1) <strong>総合指数</strong>は2025年を100として103.1 前年同月比は2.3％の上昇"
      " (2) 生鮮食品を除く総合指数 前年同月比は2.2%の上昇")
KAL = ("<tr><th>Japan</th><th>Ku-area of Tokyo</th></tr>"
       "<tr><td>January, 2026</td><td>February 20</td></tr>"
       "<tr><td>November</td><td>December 18</td><td>December</td><td>December 25</td></tr>"
       "<tr><td>December</td><td>January 22, 2027</td></tr>")
GB = ('"CDID","MGSX"\n"Unit","%"\n"Release date","17-11-2026"\n'
      '"Next release","15 December 2026"\n"2026 AUG","4.6"')
NZ = ('{"Name":"Gross domestic product","Value":"0.2%","Period":"June 2026 quarter",'
      '"NextUpdatedDate":"17 December 2026","LastUpdatedDate":"17 September 2026"}')
ZEIT = "2026-12-13T12:15:00Z"


@pytest.fixture(autouse=True)
def isoliert(tmp_path, monkeypatch):
    monkeypatch.setattr(ad, "DATEI", tmp_path / "meldungen.csv")
    monkeypatch.setattr(h2, "PFAD", tmp_path / "revisionen.csv")
    monkeypatch.setattr(h2.fx, "DATEN", tmp_path)


@pytest.mark.parametrize("eintrag,soll", [("2.3％の上昇", 2.3), ("0.4%の下落", -.4), ("横ばい", 0)])
def test_nur_gesamtindex(eintrag, soll):
    m = ad.japan(JP.replace("2.3％の上昇", eintrag), KAL)
    assert float(m["wert"]) == soll
    assert (m["periode"], m["publiziert"], m["naechste"]) == ("2026-10-31", "2026-11-20", "2026-12-18")
    assert ad.japan_plan(KAL, pd.Timestamp("2026-11-30")) == ad.date(2027, 1, 22)
    assert not ad.japan(JP, KAL.replace("Japan", "Tokyo"))["naechste"]


@pytest.mark.parametrize("kaputt", [JP.replace("全国", "東京都区部"), JP.replace("2.3％の上昇", ""),
                                     JP.replace("11月20日", "9月20日")])
def test_keine_tokio_oder_kernrate(kaputt):
    with pytest.raises(ValueError):
        ad.japan(kaputt)


def test_quartal_ohne_falsche_rate_und_rollierende_monate():
    g, n = ad.ons(GB), ad.neuseeland(NZ)
    assert n["wert"] == "" and n["periode"] == "2026-06-30"
    assert g["periode"] == "2026-08-31" and g["naechste"] == "2026-12-15"
    with pytest.raises(ValueError):
        ad.ons(GB.replace("MGSX", "AAAA"))
    with pytest.raises(ValueError):
        ad.neuseeland(NZ.replace("quarter", "year"))
    for w, k, z, wert, text in [("GBP", "arbeit", g, 4.6, "Juli bis September 2026"),
                                ("NZD", "bip", n, 2.5507, "2. Quartal 2026")]:
        d = {"amt": {w: dict(z, gesehen=ZEIT)}, "erfasst": ZEIT}
        key = ws.schluessel(w, ad.REIHEN[w], z["periode"], wert)
        probleme = []
        info = ws.kalenderinfo(d, w, k, key, probleme, [])
        assert not probleme and text in info["zeitraum"] and info["naechste"]
        d["erfasst"] = "2026-12-16T12:00:00Z"  # schon der 17. in Neuseeland
        ws.kalenderinfo(d, w, k, key, probleme, [])
        assert probleme == ["Neue Veröffentlichung prüfen"]


def test_ausfall_und_doppellauf(monkeypatch):
    quellen = {ad.ONS: GB, ad.NZ: NZ, ad.JP: JP, ad.PLAN: KAL}
    monkeypatch.setattr(ad, "abruf", quellen.__getitem__)
    class Uhr:
        @staticmethod
        def now(tz):
            return pd.Timestamp(ZEIT).to_pydatetime()
    monkeypatch.setattr(ad, "datetime", Uhr)
    assert ad.aktualisieren() == ad.aktualisieren() == []
    assert len(list(ad.lese())) == 3
    assert not ad.letzte("2026-12-12T23:59:59Z")
    quellen[ad.JP] = JP.replace("10月分", "9月分")
    assert "JPY Meldung" in ad.aktualisieren()
    def offline(url):
        raise requests.ConnectionError()
    monkeypatch.setattr(ad, "abruf", offline)
    assert len(ad.aktualisieren()) == 3
    assert len(list(ad.lese())) == 3 and ad.letzte(ZEIT)["JPY"]["wert"] == "2.3"


@pytest.mark.parametrize("monat,erwartet", [("09", 2.3), ("10", 2.3), ("11", 2.7)])
def test_keine_rueckstufung_und_keine_a1_aenderung(monat, erwartet, monkeypatch):
    j = dict(ad.japan(JP, KAL), gesehen=ZEIT)
    monkeypatch.setattr(ad, "letzte", lambda _: {"JPY": j})
    t = pd.DatetimeIndex([pd.Timestamp("2026-"+monat+"-01") + pd.offsets.MonthEnd()])
    key = ("JPY", "inflation")
    a = {"mk": {key: fk._reihe_bekannt(t, t, pd.Series([2.7]))}}
    d = dict(a, mk=a["mk"].copy(), leitzins_lag=0)
    ws.amtliche_staende(a, d, ZEIT)
    assert a["mk"][key][2][-1] == 2.7 and d["mk"][key][2][-1] == erwartet
    info = ws.detail(d, None, "JPY", "inflation", pd.Timestamp("2026-12-11"),
                     {"inflation": -1., "inflation_roh": erwartet-2}, [], {}, {})
    assert ("Ersatzreihe" in info["quelle"]) == (monat == "11")
    assert bool(info["hinweis"]) == (monat == "11")


def tab():
    t = pd.DataFrame([["NZD", "bip", "2026-06-30", 2.5507, "2026-09-05"],
                      ["GBP", "arbeitslos", "2026-08-31", 4.6, "2026-10-27"]],
                     columns=h2.KEY + ["wert", "verfuegbar_ab"])
    for k in ("periode", "verfuegbar_ab"):
        t[k] = pd.to_datetime(t[k])
    return t


def test_zu_fruehe_freigaben_und_kein_vorziehen(monkeypatch):
    monkeypatch.setattr(ad, "lese", lambda: [ad.neuseeland(NZ), ad.ons(GB)])
    alt = tab()
    t = h2.termine(alt)
    assert t.verfuegbar_ab.dt.strftime("%Y-%m-%d").tolist() == ["2026-09-17", "2026-11-17"]
    assert alt.verfuegbar_ab.iloc[0] == pd.Timestamp("2026-09-05")
    for row in t.itertuples():
        g = t.loc[[row.Index]]
        serie = fk._reihe_bekannt(g.periode, g.verfuegbar_ab, g.wert)
        assert not fk._bekannt(serie, row.verfuegbar_ab - fk.TAG)
        assert fk._bekannt(serie, row.verfuegbar_ab) == 1
    alt["verfuegbar_ab"] = pd.Timestamp("2026-11-30")
    pd.testing.assert_frame_equal(h2.termine(alt), alt)


def test_spaete_importe_revisionen_und_verschwundene_zeilen():
    a = tab()
    b = a.iloc[:1].copy()
    b.loc[0,"wert"] = 3.1
    c = a.copy()
    c.loc[0,"wert"] = 3.2
    c.loc[1,"wert"] = 4.8
    c.loc[2] = ["GBP", "inflation", pd.Timestamp("2026-07-31"), 1.2, pd.Timestamp("2026-08-24")]
    h2.protokolliere(a, a)
    assert not h2.PFAD.exists()
    h2.protokolliere(a, b)
    h2.protokolliere(b, c)
    tag = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    staende = dict(h2.staende(c, [tag - fk.TAG, tag]))
    assert len(staende[tag]) == 3
    assert sorted(staende[tag-fk.TAG].wert) == [2.5507, 4.6]


def test_automatischer_h2_lauf_eigene_datei(tmp_path, monkeypatch):
    daten = pd.DataFrame({"waehrung": fk.WAEHRUNGEN, "freitag": pd.Timestamp("2026-09-11")})
    p = tmp_path / "h2.csv"
    monkeypatch.setattr(h2, "H2_DATEI", p)
    monkeypatch.setattr(fk, "lies", lambda: daten)
    def geschuetzt(ab, bis):
        assert ab == "2026-01-01" and bis == pd.Timestamp("2026-09-11")
        return daten
    monkeypatch.setattr(fk, "historie", geschuetzt)
    h2.aktualisieren()
    assert len(pd.read_csv(p)) == 8
    monkeypatch.setattr(fk, "historie", lambda **kw: daten.iloc[:7])
    with pytest.raises(ValueError):
        h2.aktualisieren()
    assert len(pd.read_csv(p)) == 8
