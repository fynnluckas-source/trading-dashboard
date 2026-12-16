import pandas as pd
import pytest

import erwartungen as e


@pytest.fixture
def archiv(tmp_path, monkeypatch):
    monkeypatch.setattr(e, "PROGNOSEN", tmp_path/"p.csv")
    monkeypatch.setattr(e, "WERTE", tmp_path/"w.csv")


def termin(titel="Unemployment Rate", wert="4.1%"):
    return e.ff._zeile(titel, "USD", "2026-12-04T13:30:00Z", "", "high", wert, "4.2%", "")


def test_letzte_vorabprognose_und_erstwert(archiv):
    t = termin()
    assert e.sichere([t, t], "2026-12-02T13:00:00Z", "xml") == 1
    assert e.sichere([dict(t, zeit_text="Tentative")], "2026-12-03T13:00:00Z", "xml") == 0
    assert e.sichere([termin(wert="4.3%")], "2026-12-04T13:29:00Z", "xml") == 1
    assert e.sichere([t], t["zeit_utc"], "xml") == 0
    z = e.meldung("USD", t["titel"], "2026-11", t["zeit_utc"], "4.0", "BLS")
    e.ergaenze(e.WERTE, [dict(z, gesehen="2026-12-04T14:00:00Z"),
                         dict(z, gesehen="2026-12-05T14:00:00Z", ist="4.2")])
    assert not e.auswertung("2026-12-04T13:58:00Z")["meldungen"]
    m, = e.auswertung("2026-12-06T14:00:00Z")["meldungen"]
    assert m["diff"] == -0.3 and m["veraenderung"] == -0.2 and "weniger" in m["text"]
    assert not e.passt(dict(z, periode="2026-10"))


def test_keine_nachtraegliche_prognose(archiv):
    t = termin()
    e.sichere([t], "2026-12-04T14:00:00Z", "alt")
    z = e.meldung("USD", t["titel"], "2026-11", t["zeit_utc"], "4.0", "BLS")
    e.ergaenze(e.WERTE, [dict(z, gesehen="2026-12-04T14:00:00Z")])
    assert e.auswertung("2026-12-05T14:00:00Z")["meldungen"][0]["diff"] is None


def test_zinsverlauf(archiv):
    t = termin("Federal Funds Rate", "4.25%")
    e.sichere([t], "2026-12-01T10:00:00Z", "xml")
    assert e.auswertung("2026-12-02T10:00:00Z")["zinsen"][0]["delta"] is None
    e.sichere([dict(t, forecast="4.00%")], "2026-12-02T10:00:00Z", "xml")
    assert e.auswertung("2026-12-02T10:00:00Z")["zinsen"][0]["delta"] == -25
    assert not e.auswertung(t["zeit_utc"])["zinsen"]
    assert e.prozent("<1.50%") is None


def test_verschobener_zinstermin(archiv):
    t = termin("Federal Funds Rate", "4.25%")
    e.sichere([t], "2026-12-01T10:00:00Z", "xml")
    neu = dict(t, termin="", zeit_utc="2026-12-04T15:00:00Z", id="verschoben")
    e.sichere([neu], "2026-12-02T10:00:00Z", "xml")
    z, = e.auswertung("2026-12-03T10:00:00Z")["zinsen"]
    assert z["termin"] == neu["zeit_utc"] and z["delta"] is None


def test_gleiche_tage_und_frist():
    r = pd.DataFrame([("USD", 1, 4), ("EUR", 1, 2), ("USD", 8, 4.1), ("EUR", 8, 2.3),
                      ("USD", 9, 6), ("EUR", 9, 2.8)], columns=["waehrung","tag","wert"])
    r["datum"] = pd.to_datetime("2026-12-" + r.tag.astype(str))
    r["verfuegbar_ab"] = r.datum
    r.loc[5, "verfuegbar_ab"] = pd.Timestamp("2026-12-11")
    r["laufzeit"] = "2J"
    x = e.abstaende(r, ["EUR/USD","USD/EUR","NZD/USD"], pd.Timestamp("2026-12-10"))
    assert x["EUR/USD"]["delta"] == 20 and x["USD/EUR"]["delta"] == -20
    assert "hinweis" in x["NZD/USD"]
    assert "hinweis" in e.abstaende(r, ["EUR/USD"], pd.Timestamp("2026-12-20"))["EUR/USD"]

@pytest.mark.parametrize("titel,code,tag,zahl,erwartet", [
    ("CPI y/y","CPIAUCNS",10,"336.040","3.7"),
    ("Unemployment Rate","UNRATE",4,"4.0","4.0")])
def test_alfred(titel, code, tag, zahl, erwartet):
    def csv(url):
        vintage = url.split("vintage_date=")[1].split("&")[0].replace("-", "")
        return (f"observation_date,{code}_{vintage}\n2025-11-01,324.122\n2026-10-01,4.1\n"
                + (f"2026-11-01,{zahl}\n" if int(vintage[-2:]) == tag else ""))
    termin = f"2026-12-{tag:02d}T13:30:00Z"
    assert e.alfred(titel, termin, csv)["ist"] == erwartet
    with pytest.raises(ValueError):
        e.alfred(titel, termin, lambda u: csv(u)+"2026-11-01,4.2\n")
    with pytest.raises(ValueError):
        e.alfred(titel, termin, lambda u: csv(u).replace(code, "FALSCH"))


def test_kanada_keine_saisonbereinigung():
    text = ("Released: 2026-11-16 Tab 1 Consumer Price Index October 2026 "
            "The CPI fell 0.1% month over month in October. On a seasonally adjusted basis, the CPI rose 0.2%.")
    z = e.international("CAD","CPI m/m","2026-11-16T13:30:00Z",lambda u: text)
    assert e.passt(z) and z["ist"] == "-0.1"
    with pytest.raises(ValueError):
        e.international("CAD","CPI m/m","2026-11-16T12:30:00Z",lambda u: text)


def test_abs_und_einheiten(archiv):
    s = ("Reference period October 2026 Released 19/11/2026 Release date and time 19/11/2026 11:30am AEDT "
         "Key statistics - Seasonally adjusted Sep-26 Oct-26 Monthly change Employed people 14,782,200 "
         "14,738,600 -43,500 -0.3% Unemployment rate 4.7% 4.9% 0.1 pts")
    t = "2026-11-19T00:30:00Z"
    z = e.international("AUD","Employment Change",t,lambda u: s)
    assert z["ist"] == "-43.5" and e.passt(z)
    assert e.international("AUD","Unemployment Rate",t,lambda u: s)["ist"] == "4.9"
    e.ergaenze(e.WERTE,[dict(z,gesehen=t)])
    p = e.ff._zeile("Employment Change","AUD",t,"","high","20.5K","4.2%","")
    e.sichere([p],"2026-11-18T12:00:00Z","xml")
    m, = e.auswertung(t)["meldungen"]
    assert m["diff"] == -64 and m["einheit"] == "K" and m["veraenderung"] is None


def test_nz_quartal():
    s = ('"Name":"Gross domestic product","Value":"0.2%","Period":"June 2026 quarter",'
         '"Value2":"1.7%","LastUpdatedDate":"17 September 2026","IndicatorDescription":"Quarterly growth"')
    z = e.international("NZD","GDP q/q","2026-09-16T22:45:00Z",lambda u:s)
    assert e.passt(z) and z["ist"] == "0.2"
    assert not e.passt(dict(z, periode="2026-03"))


def test_japan_kernrate():
    s = ("消費者物価指数 全国 2026年10月分(2026年11月20日公表) (1) 総合指数 前年同月比は2.3%の上昇 "
         "(2) 生鮮食品を除く総合指数 は102.9 前年同月比は2.2%の上昇 (3) 生鮮食品及びエネルギーを除く総合指数")
    z = e.international("JPY","National Core CPI y/y","2026-11-19T23:30:00Z",lambda u:s)
    assert z["ist"] == "2.2" and e.passt(z)



def test_bip():
    s = "GDP monthly estimate, UK: October 2026 Release date: 11 December 2026 Monthly GDP fell by 0.3% in October 2026"
    z = e.britisch("GDP m/m", s)
    assert z["ist"] == "-0.3" and e.passt(z)
    with pytest.raises(ValueError):
        e.britisch("GDP m/m", s.replace("Monthly GDP", "Quarterly GDP"))


def test_bls():
    s = ("embargoed until 8:30 a.m. (ET) Friday, December 4, 2026 THE EMPLOYMENT SITUATION -- NOVEMBER 2026 "
         "unemployment rate changed little at 4.0 percent")
    assert e.usa("Unemployment Rate", s, "2026-12-04T13:30:00Z", "BLS")["ist"] == "4.0"
    with pytest.raises(ValueError):
        e.usa("Unemployment Rate", s, "2026-12-04T12:30:00Z", "BLS")


def _es(periode, wert, status="e", stand="2026-12-01T11:00:00+0100"):
    return lambda url: {"updated": stand, "value": {"1": wert}, "status": {"1": status},
                        "dimension": {"time": {"category": {"index": {"2026-09": 0, periode: 1}}}}}


def test_eurozone_schnellschaetzung(archiv):
    termin = "2026-12-01T10:00:00Z"
    z = e.eurostat("CPI Flash Estimate y/y", termin, _es("2026-11", 3.7))
    assert z["periode"] == "2026-11" and z["ist"] == "3.7" and e.passt(z)
    with pytest.raises(ValueError):
        e.eurostat("CPI Flash Estimate y/y", termin, _es("2026-11", 3.7, status=""))
    with pytest.raises(ValueError):
        e.eurostat("CPI Flash Estimate y/y", termin, _es("2026-11", 3.7, stand="2026-11-18T11:00:00+0100"))
    # Ohne neuen Monat passt der alte Wert nicht zum Termin.
    assert not e.passt(e.eurostat("CPI Flash Estimate y/y", termin, _es("2026-10", 4.0)))
    u = e.eurostat("Unemployment Rate", termin, _es("2026-10", 6.6, status=""))
    assert e.passt(u)
    g = e.eurostat("Prelim Flash GDP q/q", "2026-10-30T10:00:00Z",
                   _es("2026-Q3", 0.4, status="", stand="2026-10-30T11:00:00+0100"))
    assert g["periode"] == "2026-09" and e.passt(g)


def test_schweizer_inflation():
    import io, json
    from datetime import datetime
    import openpyxl
    wb = openpyxl.Workbook()
    b = wb.active
    b.title = "Index_m"
    b.append(["Datum / Date", "Index", "% m-1"])
    b.append([datetime(2026, 10, 1), 101.7, 0.2])
    b.append([datetime(2026, 11, 1), 101.4, -0.3])
    b.append([datetime(2026, 12, 1), None, None])
    datei = io.BytesIO()
    wb.save(datei)
    liste = {"data": [{"ids": {"damId": 7}, "bfs": {"embargo": "2026-12-02T07:30:00Z",
                                                   "lifecycle": {"code": "CURRENT"}}}]}
    holen = lambda url: datei.getvalue() if url.endswith("master") else json.dumps(liste)
    z = e.schweiz("2026-12-02T07:30:00Z", holen)
    assert z["periode"] == "2026-11" and z["ist"] == "-0.3" and e.passt(z)
    with pytest.raises(ValueError):
        e.schweiz("2027-01-05T07:30:00Z", holen)


def test_erstwert_folgt(archiv):
    t = termin()
    e.sichere([t], "2026-12-02T13:00:00Z", "xml")
    assert not e.auswertung("2026-12-04T13:00:00Z")["offen"]
    o, = e.auswertung("2026-12-04T14:00:00Z")["offen"]
    assert o["forecast"] == "4.1%" and o["termin"] == t["zeit_utc"]
    assert not e.auswertung("2026-12-11T14:00:00Z")["offen"]          # Abruf versucht es nicht mehr
    z = e.meldung("USD", t["titel"], "2026-11", t["zeit_utc"], "4.0", "BLS")
    e.ergaenze(e.WERTE, [dict(z, gesehen="2026-12-04T15:00:00Z")])
    assert not e.auswertung("2026-12-04T16:00:00Z")["offen"]


def test_erstwert_folgt_nicht_fuer_verschobene_meldung(archiv):
    t = termin()
    e.sichere([t], "2026-12-01T10:00:00Z", "xml")
    e.sichere([dict(t, zeit_utc="2026-12-08T13:30:00Z", id="neu")], "2026-12-02T10:00:00Z", "xml")
    assert not e.auswertung("2026-12-05T10:00:00Z")["offen"]
