import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import faktoren as fk
import fundamental_seite as fs

W = fs.W
RAENGE = [1, 0.714, 0.429, 0.143, -0.143, -0.429, -0.714, -1]       # USD stärkste ... CAD schwächste


def woche(raenge=RAENGE, abweichend=None):
    t = pd.DataFrame(index=pd.Index(W, name="waehrung"))
    for k in fk.KEYS:
        t[k] = pd.Series((abweichend or {}).get(k, raenge), index=W, dtype=float)
    t["score"] = t[fk.KEYS].mean(axis=1)
    return t


def test_stimmung_zaehlt_platz_1_bis_3_und_6_bis_8():
    t = woche()
    assert fs.stimmung(t.loc["GBP"])["ampel"] == "long" and fs.stimmung(t.loc["GBP"])["pct_long"] == 100
    s = fs.stimmung(t.loc["JPY"])                                  # Platz 4
    assert (s["long"], s["neutral"], s["short"], s["ampel"]) == (0, 11, 0, "neutral")
    assert fs.stimmung(t.loc["AUD"])["ampel"] == "short"


def test_ampel_braucht_zwei_faktoren_mehrheit():
    gegen = {k: RAENGE[::-1] for k in fk.KEYS[:5]}                 # 5 Faktoren drehen die Reihenfolge um
    s = fs.stimmung(woche(abweichend=gegen).loc["USD"])
    assert (s["long"], s["short"]) == (6, 5) and s["ampel"] == "neutral"
    gegen = {k: RAENGE[::-1] for k in fk.KEYS[:4]}
    s = fs.stimmung(woche(abweichend=gegen).loc["USD"])
    assert (s["long"], s["short"]) == (7, 4) and s["ampel"] == "long"
    assert s["pct_long"] + s["pct_neutral"] + s["pct_short"] == 100


def test_fehlende_faktoren_zaehlen_nicht():
    s = fs.stimmung(woche(abweichend={"cot": [np.nan] * 8}).loc["USD"])
    assert s["faktoren"] == 10 and s["pct_long"] == 100


def test_paare_aus_ampeln():
    liste = fs.waehrungen(woche())
    assert [x["waehrung"] for x in liste[:3]] == ["USD", "EUR", "GBP"]
    st = {x["waehrung"]: x for x in liste}
    p = fs.paar("USD/CAD", st)
    assert p["text"] == "long" and p["klar"] and p["stark"] == "USD" and p["schwach"] == "CAD"
    p = fs.paar("AUD/USD", st)
    assert p["text"] == "short" and p["stark"] == "USD"
    p = fs.paar("USD/JPY", st)                                     # JPY neutral
    assert p["text"] == "eher long"
    assert fs.paar("EUR/GBP", st)["text"] == "neutral"


def test_top_paare_zuerst_klar():
    alle = fs.paare(fs.waehrungen(woche()))
    assert len(alle) == 28 and all(p["klar"] for p in alle[:9]) and alle[0]["abstand"] == 22


def test_termine_in_der_haltezeit():
    e = [{"datum": "2026-12-08", "markt": "DX", "typ": "zins", "text": "Fed"},
         {"datum": "2027-01-10", "markt": "DX", "typ": "zins", "text": "zu spät"},
         {"datum": "2026-12-10", "markt": "6J", "typ": "zins", "text": "anderes Paar"},
         {"datum": "2026-12-20", "markt": "6C", "typ": "inflation", "text": "Kanada"}]
    assert [x["waehrung"] for x in fs.termine_fuer("USD/CAD", e, pd.Timestamp("2026-12-07"))] == ["USD", "CAD"]


def test_einstieg():
    assert fs.einstieg("2026-12-04", "2026-12-05") == pd.Timestamp("2026-12-07")
    assert fs.einstieg("2026-12-04", "2026-12-09") == pd.Timestamp("2026-12-09")


def test_echte_daten():
    d = fs.berechne(pd.Timestamp.now().normalize())
    assert len(d["waehrungen"]) == 8 and len(d["paare"]) == 28 and len(d["top_paare"]) <= 3
    for x in d["waehrungen"]:
        assert x["pct_long"] + x["pct_neutral"] + x["pct_short"] == 100
    assert d["pruefung"] is not None and d["pruefung"]["bestanden"] is False


def test_cot_live_regel_nimmt_bericht_vom_selben_freitag():
    import pandas as pd
    import faktoren as fk
    assert fk.cot_lag("2026-12-11") == fk.COT_LAG_LIVE and fk.cot_lag("2025-12-12") == fk.COT_LAG   # Z3-Zeitraum unverändert
    da = fs.cot_stand("2026-12-11", pd.to_datetime(["2026-11-24", "2026-12-01", "2026-12-08"]))
    assert da == {"stichtag": "2026-12-08", "erwartet": "2026-12-08", "aktuell": True}
    fehlt = fs.cot_stand("2026-12-11", pd.to_datetime(["2026-11-24", "2026-12-01"]))
    assert fehlt == {"stichtag": "2026-12-01", "erwartet": "2026-12-08", "aktuell": False}
    alt = fs.cot_stand("2025-12-12", pd.to_datetime(["2025-12-02", "2025-12-09"]))
    assert alt["stichtag"] == "2025-12-02"                   # früher: erst ab Montag nach der Veröffentlichung
