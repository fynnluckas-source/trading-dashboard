import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

import rundung as r


def beispiel():
    t = pd.DataFrame(index=r.fs.W)
    for k in r.fk.KEYS:
        t[k + "_roh"] = 0.
        t[k] = 0.
    for k in ("arbeit", "zinsrichtung"):
        t[k + "_roh"] = [0., 1., 2., 3., 4., 4.00000000001, 6., 7.]
        t[k] = r.fk.rang_skaliert(t[k + "_roh"])
    return t


def test_grenzfall():
    t = beispiel()
    alt = t.copy()
    w = r.fs.W[5]
    assert r.fs.stimmung(t.loc[w])["ampel"] == "long"
    d = r.vergleich(t)
    pd.testing.assert_frame_equal(t, alt)
    assert d["ampeln"][w] == "neutral"
    assert d["details"][w][0]["mit"] == [r.fs.W[4]]
    assert d["details"][w][0]["vorher"] == "long"
    assert d["details"][w][0]["nachher"] == "neutral"
    json.dumps(d, allow_nan=False)


def test_echter_abstand_und_fehlwerte():
    t = beispiel()
    for k in ("arbeit", "zinsrichtung"):
        t.loc[r.fs.W[5], k + "_roh"] = 4.000001
        t.loc[r.fs.W[0], k + "_roh"] = float("nan")
        t[k] = r.fk.rang_skaliert(t[k + "_roh"])
    assert not r.vergleich(t)["details"]


def test_fremder_stand(monkeypatch):
    t = beispiel().rename_axis("waehrung").reset_index()
    t["freitag"] = pd.Timestamp("2026-12-25")
    monkeypatch.setattr(r.fk, "bereite_vor", lambda: {})
    monkeypatch.setattr(r.fk, "woche", lambda *_: t)
    monkeypatch.setattr(r.fk, "lies", lambda: t.assign(arbeit=0))
    assert r.aktuell({"freitag": "2026-12-25"}) is None


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_anzeige():
    html = (Path(r.__file__).parent / "seite_vorlage.html").read_text("utf8")
    fn = re.search(r"function rundungsHinweis.*?\n}", html, re.S).group()
    js = fn + """
const ptEsc = String, paarGedeckt = () => true;
const F = {waehrungen:[{waehrung:"USD",ampel:"long"}], faktoren:{arbeit:"Arbeitsmarkt"},
           top_paare:[{paar:"USD/JPY", text:"long"}]};
const R = {details:{USD:[{faktor:"arbeit",mit:["CAD"],vorher:"long",nachher:"neutral"}]},
           ampeln:{USD:"neutral"}, top_paare:[]};
console.log(rundungsHinweis(F,R));
console.log(rundungsHinweis(F,null));
console.log(rundungsHinweis(F,R,"USD"));
"""
    out = subprocess.run(["node","-"],input=js,encoding="utf8",capture_output=True,check=True).stdout
    assert "Paarliste ändert sich" in out and "USD/JPY long" in out
    assert "nicht verfügbar" in out and out.count("Long → Neutral") == 4
