"""Tests ohne Netz oder Änderungen an echten Daten und Ampelfotos."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import wochenstand as ws
import faktoren as fk
import fundamental_seite as fs

F = pd.Timestamp("2026-12-11")
JETZT = "2026-12-12T07:25:00Z"


@pytest.fixture
def isoliert(tmp_path, monkeypatch):
    for name in ("ARCHIV", "SICHTUNGEN", "FREIGABEN"):
        monkeypatch.setattr(ws, name, tmp_path / (name + ".csv"))


def test_11_dezember_und_spaeter_wirksamer_satz():
    z = pd.DataFrame({w: [2., 2., 2.] for w in fk.WAEHRUNGEN},
                     index=pd.to_datetime(["2026-12-09", "2026-12-10", "2026-12-14"]))
    z["USD"] = [3.875, 4.125, 9.0]
    z["CAD"] = [2.50, 2.75, 9.0]
    alt = {"leitzins": z}
    neu = dict(alt, leitzins_lag=0)
    assert fk.f_carry(alt, F)["USD"] == 3.875
    assert fk.f_carry(neu, F)["USD"] == 4.125
    assert fk.f_carry(neu, F)["CAD"] == 2.75
    assert fk.f_carry(alt, F)["CAD"] == 2.50
    assert not ws.jetzt_bekannt("USD", "carry", "2026-12-14", 9., JETZT, {})


def test_publikation_vor_und_nach_embargo():
    key = ws.schluessel("USD", "inflation", "2026-11-30", 3.677)
    frei = {key: "2026-12-10T13:30:00Z"}
    assert not ws.jetzt_bekannt(*key, "2026-12-10T13:29:59Z", frei)
    assert ws.jetzt_bekannt(*key, "2026-12-10T13:30:00Z", frei)
    assert ws.utc("2026-12-10T08:30:00-05:00") == frei[key]


def test_bls_muss_zu_zeitraum_und_wert_passen():
    text = ("Embargoed until 8:30 a.m. (ET) Thursday, December 10, 2026 "
            "Consumer Price Index - NOVEMBER 2026 "
            "Over the last 12 months, the all items index increased 3.7 percent")
    tag = pd.Timestamp("2026-11-30")
    assert ws.bls_zeit(text, "inflation", tag, 3.677) == "2026-12-10T13:30:00Z"
    assert ws.bls_zeit(text, "inflation", tag, 3.5) is None
    assert ws.bls_zeit(text, "inflation", F, 3.677) is None
    assert ws.bls_zeit("Fehler", "inflation", tag, 3.677) is None
    job = ("Embargoed until 8:30 a.m. (ET) Friday, July 10, 2026 "
           "THE EMPLOYMENT SITUATION -- JUNE 2026 unemployment rate changed little at 4.0 percent")
    assert ws.bls_zeit(job, "arbeitslos", pd.Timestamp("2026-06-30"), 4.) == "2026-07-10T12:30:00Z"


def test_reihenfehler_und_alter_werden_unabhaengig_angezeigt():
    t = pd.to_datetime(["2026-11-01"])
    d = {"leitzins": pd.DataFrame({"USD": [3.875]}, index=t), "leitzins_lag": 0}
    zeile = {"carry": .7, "carry_roh": 3.875}
    a = ws.detail(d, None, "USD", "carry", F, zeile, ["Leitzins USD direkt"], {}, {})
    assert a["hinweis"] == ["Abruf gestört", "Älter als erwartet"]
    assert a["datum"] == "2026-11-01" and a["wert"] == 3.875
    assert "Makro US inflation" in ws.quelle_fehler("USD", "inflation")
    assert "Makro US inflation" not in ws.quelle_fehler("CAD", "inflation")
    assert ws.frist("NZD", "zinsrichtung") > ws.frist("USD", "zinsrichtung")
    assert ws.frist("GBP", "arbeit") > ws.frist("USD", "arbeit")


def test_fehlend_ist_keine_neutrale_stimme():
    s = pd.Series(dict.fromkeys(fk.KEYS, 0.))
    s["arbeit"] = np.nan
    w = fs.stimmung(s)
    assert w["fehlend"] == ["arbeit"] and w["neutral"] == w["faktoren"] == 10
    a = ws.detail({"mk": {}}, None, "USD", "arbeit", F, {"arbeit": np.nan, "arbeit_roh": np.nan}, [], {}, {})
    assert a["wert"] is None and a["hinweis"] == ["Kein Eingangswert"]


def test_sichtung_bleibt_bei_ausfall_und_revision_erhalten(isoliert, monkeypatch):
    wert = [3.6]
    monkeypatch.setattr(ws, "beobachtung", lambda d, r, w, k, f: (
        (F, wert[0], "FRED", "%", F) if (w, k) == ("USD", "inflation") else (None, None, "", "", F)))
    ws.erfasse({}, None, JETZT, {}, {}, ["Makro US inflation"])
    assert not ws.SICHTUNGEN.exists()
    ws.erfasse({}, None, JETZT, {}, {}, [])
    spaeter = "2026-12-13T21:00:00Z"
    ws.erfasse({}, None, spaeter, *ws.zeitpunkte(), [])
    wert[0] = 3.7
    ws.erfasse({}, None, spaeter, *ws.zeitpunkte(), [])
    assert [r["gesehen_utc"] for r in ws.lese(ws.SICHTUNGEN)] == [JETZT, spaeter]


def test_keine_rueckdatierung_auch_am_montag(isoliert):
    for zeit in ("2026-12-10T23:59:59Z", "2026-12-14T00:00:00Z"):
        with pytest.raises(ValueError):
            ws.wochenstand(F, zeit, {}, None, [], {}, {})
    ws.ergaenze(ws.ARCHIV, [dict(version=ws.VERSION, zeit=JETZT, waehrungen="[]", freitag="2026-12-11")])
    assert not ws.gespeichert("2026-12-11", "2026-12-12T06:00:00Z")
    assert ws.gespeichert("2026-12-11", "2026-12-14T06:00:00Z")["zeit"] == JETZT
    assert not ws.gespeichert("2026-12-18", "2026-12-19T06:00:00Z")


def test_seite_und_archiv_mit_echten_dateien(isoliert, monkeypatch):
    import build_seite
    monkeypatch.setattr(ws, "bls_ergaenzen", lambda *args: None)
    f = fk.lies()["freitag"].max()
    class Uhr:
        @staticmethod
        def now(tz):
            return (f + fk.TAG).tz_localize("UTC").to_pydatetime()
    monkeypatch.setattr(ws, "datetime", Uhr)
    monkeypatch.setattr(build_seite, "DOCS", ws.ARCHIV.parent)
    _, daten = build_seite.baue([], ausfaelle=["Makro US inflation"], speichern=True)
    assert not daten["stand_fehler"]
    assert len(daten["vergleich"]["paare"]) == 28
    assert len(daten["vergleich"]["waehrungen"]) == 8
    for v in ("fundamental", "vergleich"):
        usd = next(x for x in daten[v]["waehrungen"] if x["waehrung"] == "USD")
        assert len(usd["stand"]) == 11
        assert "Abruf gestört" in usd["stand"]["inflation"]["hinweis"]
    assert len(list(ws.lese(ws.ARCHIV))) == 1
    assert ws.gespeichert(str(f.date()), daten["vergleich"]["zeit"])["waehrungen"] == daten["vergleich"]["waehrungen"]


def test_bis_ausfall_betrifft_nur_waehrungen_ohne_eigene_notenbankreihe():
    betroffen = {w for w in ws.fk.WAEHRUNGEN if "Leitzinsen BIS" in ws.quelle_fehler(w, "carry")}
    assert betroffen == {"GBP", "JPY", "CHF", "NZD"}
    assert "Leitzinsen EZB" in ws.quelle_fehler("EUR", "zb")
    assert all("Leitzinsen" in ws.quelle_fehler(w, "carry") for w in ws.fk.WAEHRUNGEN)
