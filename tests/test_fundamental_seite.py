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


def test_gleichlauf_der_paare():
    tage = pd.bdate_range("2026-01-01", periods=120)
    zufall = np.random.default_rng(1).normal(0, 0.005, (120, 7)).cumsum(axis=0)
    k = pd.DataFrame(np.exp(zufall), index=tage, columns=[w for w in W if w != "EUR"])
    k["NZD"] = k["AUD"] * 1.2                                        # AUD/USD und NZD/USD laufen damit exakt gleich
    k["verfuegbar_ab"] = tage
    aus = fs.korrelationen(k, tage[-1])
    i, j = aus["paare"].index("AUD/USD"), aus["paare"].index("NZD/USD")
    assert aus["30"][i][j] == 1 and aus["90"][i][j] == 1 and aus["30"][i][i] == 1
    assert aus["stand"] == tage[-1].strftime("%Y-%m-%d")
    kurz = fs.korrelationen(k, tage[50])                             # nur 50 Renditen: 90 Tage fehlen
    assert kurz["30"][i][j] == 1 and kurz["90"][i][j] is None
    assert kurz["stand"] == tage[50].strftime("%Y-%m-%d")            # spätere Kurse zählen nicht mit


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


def _ff(zeilen):
    return pd.DataFrame([{"id": str(i), "zeit_utc": z, "waehrung": w, "impact": imp, "titel": t, "zeit_text": "", "forecast": "",
                          "previous": "", "url": ""} for i, (z, w, imp, t) in enumerate(zeilen)])


def test_termine_haltezeit_ff_bis_samstag_danach_eigene_liste():
    ereignisse = [{"datum": "2026-12-16", "markt": "6C", "typ": "inflation", "text": "Kanada Inflationsrate November"},   # in FF-Woche
                  {"datum": "2026-12-21", "markt": "6C", "typ": "arbeit", "text": "Kanada Arbeitsmarkt"},
                  {"datum": "2027-01-15", "markt": "DX", "typ": "zins", "text": "Zinsentscheid Fed"}]                  # nach 4 Wochen
    ff = _ff([("2026-12-16T13:30:00Z", "CAD", "hoch", "CPI m/m"), ("2026-12-16T15:00:00Z", "CAD", "mittel", "Housing"),
              ("2026-12-18T21:00:00Z", "NZD", "hoch", "GDP q/q")])
    t = fs.termine_haltezeit(pd.Timestamp("2026-12-14"), ereignisse, ff)
    assert t["von"] == "2026-12-14" and t["bis"] == "2027-01-10" and t["ff_bis"] == "2026-12-19"
    assert [(x["datum"], x["quelle"], x["text"]) for x in t["liste"]] == [
        ("2026-12-16", "ff", "CPI m/m"), ("2026-12-18", "ff", "GDP q/q"), ("2026-12-21", "liste", "Kanada Arbeitsmarkt")]
    assert t["liste"][2]["waehrung"] == "CAD"


def test_termine_haltezeit_ohne_ff_fuer_die_woche_nur_eigene_liste():
    ereignisse = [{"datum": "2026-12-16", "markt": "6C", "typ": "inflation", "text": "Kanada Inflationsrate November"}]
    alt = _ff([("2026-12-09T13:30:00Z", "CAD", "hoch", "alte Woche")])                       # FF hat nur die Vorwoche
    t = fs.termine_haltezeit(pd.Timestamp("2026-12-14"), ereignisse, alt)
    assert t["ff_bis"] == "2026-12-12" and [x["quelle"] for x in t["liste"]] == ["liste"]
    assert fs.termine_haltezeit(pd.Timestamp("2026-12-14"), ereignisse, None)["ff_bis"] is None


def test_paar_termine_auf_der_seite():
    """JavaScript paarTermine: nur die beiden Währungen, 1/2/4 Wochen, Strich am Ende der FF-Woche, Lücken-Hinweis."""
    import json
    import subprocess

    import pytest
    hier = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(hier, "seite_vorlage.html"), encoding="utf-8").read()
    a, b = html.index("// ---------- Termine je Paar"), html.index("function fundamentalAnzeige()")
    T = {"von": "2026-12-14", "bis": "2027-01-10", "ff_bis": "2026-12-19", "liste": [
        {"datum": "2026-12-16", "zeit_utc": "2026-12-16T13:30:00Z", "zeit_text": "", "waehrung": "CAD", "text": "CPI m/m", "url": "", "quelle": "ff"},
        {"datum": "2026-12-17", "zeit_utc": "", "zeit_text": "", "waehrung": "EUR", "text": "Zinsentscheid EZB", "url": "", "quelle": "liste"},
        {"datum": "2026-12-21", "zeit_utc": "", "zeit_text": "", "waehrung": "CAD", "text": "Kanada Arbeitsmarkt", "url": "", "quelle": "liste"},
        {"datum": "2027-01-06", "zeit_utc": "", "zeit_text": "", "waehrung": "NZD", "text": "Neuseeland Inflationsrate", "url": "", "quelle": "liste"}]}
    K = {"letzter_termin": "2027-12-16", "luecken": {"6S": "Inflation und Arbeitsmarkt 2027 noch nicht veröffentlicht"},
         "daten_bis": {"6N": {"inflation": "2027-01-06"}, "6C": {"inflation": "2027-06-21"}}}
    js = ("const localStorage={getItem:()=>null};const DATA=%s;%s;const r={};"
          "PT.wochen=1;r.w1=paarTermine('NZD/CAD');PT.wochen=4;r.w4=paarTermine('NZD/CAD');r.chf=paarTermine('USD/CHF');"
          "console.log(JSON.stringify(r))") % (json.dumps({"fundamental": {"termine": T}, "kalender": K}), html[a:b])
    try:
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    except FileNotFoundError:
        pytest.skip("Node nicht installiert")
    assert r.returncode == 0, r.stderr
    e = json.loads(r.stdout)
    assert "CPI m/m" in e["w1"] and "14:30" in e["w1"] and "Arbeitsmarkt" not in e["w1"] and "EZB" not in e["w1"]
    assert "ab So 20.12. nur die eigene Liste" in e["w1"]                          # FF endet in Woche 1
    assert e["w4"].index("ab So 20.12.") < e["w4"].index("Kanada Arbeitsmarkt") and "Neuseeland Inflationsrate" in e["w4"]
    assert "NZD: Inflation und Arbeitsmarkt nur bis Mi 06.01. bekannt" in e["w4"]
    assert "CHF: Inflation und Arbeitsmarkt 2027 noch nicht veröffentlicht" in e["chf"] and "keine bekannten Termine" in e["chf"]
