import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

HIER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HIER))
import datenbasis_p9 as p9

T = pd.Timestamp


def test_makrofristen_nur_nach_hinten():
    m = pd.DataFrame([("GBP", "arbeitslos", T("2020-01-31"), T("2020-03-28")), ("NZD", "bip", T("2020-03-31"), T("2020-07-30")),
                      ("USD", "arbeitslos", T("2025-09-30"), T("2025-10-14")), ("EUR", "bip", T("2020-03-31"), T("2020-06-06"))],
                     columns=["waehrung", "groesse", "periode", "verfuegbar_ab"])
    s = p9.strenge_makro(m)
    assert list(s.verfuegbar_ab) == [T("2020-04-25"), T("2020-07-30"), T("2025-11-20"), T("2020-06-06")]
    assert m.verfuegbar_ab[0] == T("2020-03-28")                       # Eingabe bleibt unverändert


def test_verspaetete_cot_berichte():
    cot = {"DX": pd.DataFrame({"datum": pd.to_datetime(["2025-09-23", "2025-09-30", "2025-10-07"])})}
    tage = lambda f: list(p9.bekannte_cot(cot, T(f))["DX"].datum.dt.day)
    assert tage("2025-10-10") == [23] and tage("2025-11-19") == [23, 30] and tage("2025-11-21") == [23, 30, 7]
    assert p9.bekannte_cot(cot, T("2026-01-02")) is cot
    assert all(T(p) > T(s) for s, p in p9.COT_SPAET.items())


def test_zukunftstest_findet_ein_leck(monkeypatch):
    """Ein absichtlich eingebauter Blick in die Zukunft muss auffallen."""
    e = p9.eingaben()
    f = pd.DatetimeIndex(["2020-03-06"])
    assert p9.zukunftstest(f, e) == []
    monkeypatch.setitem(p9.fk.ROH, "carry", lambda d, t: {w: float(d["leitzins"][w].iloc[-1]) for w in p9.fk.WAEHRUNGEN})
    assert {x["spalte"] for x in p9.zukunftstest(f, e)} >= {"carry_roh"}


def test_gleichstaende_teilen_den_platz():
    t = pd.DataFrame({"freitag": T("2020-01-03"), "waehrung": p9.fk.WAEHRUNGEN})
    for k in p9.fk.KEYS:
        t[k + "_roh"] = [4.74 - 4.76, 5, 4, -0.02, 1, 0, -1, -2]
        t[k] = p9.fk.rang_skaliert(t.set_index("waehrung")[k + "_roh"]).values
    neu = p9.gleichstaende(t).set_index("waehrung")
    assert t.zinsrichtung[0] != t.zinsrichtung[3] and neu.zinsrichtung["USD"] == neu.zinsrichtung["JPY"]


def test_gespeicherter_bericht():
    b = json.loads(p9.PFAD.read_text("utf8"))
    ref = json.loads(p9.t2.PFAD.read_text("utf8"))["haupt"]
    assert b["zukunftstest"]["abweichungen"] == [] and b["zukunftstest"]["werte"] == 98 * 88
    assert all(b[k]["t2"]["h2"]["mittel_netto_pct"] == ref["mittel_netto_pct"] for k in ("streng", "gleichstand"))


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_uebersicht_und_pruefhinweis():
    html = (HIER / "seite_vorlage.html").read_text(encoding="utf-8")
    fn = "\n".join(re.search(r"function " + n + r"\(.*?\n\}", html, re.S).group(0) for n in ("datenbasisAnzeige", "datenpruefungAnzeige"))
    wert = lambda tag, *h: dict(datum=tag, quelle="BIS · Test", hinweis=list(h))
    daten = dict(fundamental=dict(faktoren={"carry": "Carry (Leitzins)", "bip": "BIP"}, waehrungen=[
        dict(waehrung="USD", stand=dict(carry=wert("2026-12-23"), bip=wert("2026-09-30"))),
        dict(waehrung="NZD", stand=dict(carry=wert("2026-12-20", "Älter als erwartet"), bip=wert(None, "Kein Eingangswert")))]))
    js = f"""const el={{}},document={{getElementById:()=>el}},ptEsc=x=>String(x),datumDE=s=>s;
      const DATA={json.dumps(daten)};{fn};datenbasisAnzeige();const a=el.innerHTML;
      DATA.fundamental.waehrungen.forEach(w=>delete w.stand);datenbasisAnzeige();
      console.log(JSON.stringify([a,el.innerHTML,datenpruefungAnzeige({p9.PFAD.read_text("utf8")},(x,n)=>x.toFixed(n)),datenpruefungAnzeige(null)]))"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True)
    a, leer, text, fehlt = json.loads(r.stdout)
    assert "2 von 4 Werten mit Hinweis" in a and "NZD · Carry · Älter als erwartet" in a and "1 von 2" in a and leer == ""
    assert "125 von 782" in text and "49 von 782" in text and "undefined" not in a + text and "nicht verfügbar" in fehlt

    assert "USD · 2026-09-30" in a and "Alle Währungen" not in a
    assert "98 Freitage" in text and "geschätzt" in text and "8.624" in text
    assert "Keine Abweichung in der Stichprobe" in text


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_teildaten_und_abweichungen():
    html = (HIER / "seite_vorlage.html").read_text(encoding="utf-8")
    fn = "\n".join(re.search(r"function " + n + r"\(.*?\n\}", html, re.S).group()
                   for n in ("datenbasisAnzeige", "datenpruefungAnzeige"))
    js = fn + "\nconst P=" + p9.PFAD.read_text("utf8") + r"""
const assert=require("node:assert/strict");
const el={},document={getElementById:()=>el},ptEsc=String,datumDE=String;
const stand={bip:{datum:"2026-09-30",quelle:"Quelle",hinweis:[]}};
const w=[{waehrung:"USD",stand},{waehrung:"CAD",stand},{waehrung:"JPY"}];
const DATA={fundamental:{faktoren:{bip:"BIP"},waehrungen:w}};
function render(){datenbasisAnzeige();return el.innerHTML}
assert.match(render(),/CAD, USD · 2026-09-30/);
assert.match(render(),/2 von 3/);
assert.match(render(),/JPY · BIP · Datenstand fehlt/);
w[2].stand=stand;
assert.match(render(),/Gemeinsamer Stichtag/);
w[2].stand={bip:{datum:"2026-06-30"}};
assert.match(render(),/Neuester 2026-09-30 \(CAD, USD\) · ältester 2026-06-30 \(JPY\)/);
w.forEach(x=>x.stand={});
assert.match(render(),/Keine Werte/);
assert.match(render(),/0 von 3/);
P.zukunftstest.abweichungen=[{}];
const text=datenpruefungAnzeige(P,String);
assert.match(text,/Abweichungen gefunden/);
assert.doesNotMatch(text,/Keine Abweichung|blieben gleich/);
"""
    subprocess.run(["node","-"],input=js,encoding="utf8",check=True)
