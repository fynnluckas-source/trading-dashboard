import json
from pathlib import Path
import shutil
import subprocess

import pandas as pd
import pytest

import meldetermine as m


def test_frist_vor_und_am_stichtag():
    t = pd.DataFrame(dict(waehrung=["NZD"]*2, groesse=["bip"]*2,
                          periode=pd.to_datetime(["2026-06-30","2026-09-30"]),
                          verfuegbar_ab=pd.to_datetime(["2026-09-05","2026-12-06"])))
    alt = t.copy()
    streng = m.p9.strenge_makro(t)
    z = m.fristen(t, streng, pd.Timestamp("2026-12-18"), {})[0]
    assert z["meldung"] is None and z["periode_neu"] == "2026-06-30"
    assert z["streng"] == "2026-12-24"
    assert m.fristen(t, streng, pd.Timestamp(z["streng"]), {})[0]["periode_neu"] == "2026-09-30"
    pd.testing.assert_frame_equal(t, alt)


def test_archiv_fehlt(tmp_path, monkeypatch):
    monkeypatch.setattr(m.amt, "DATEI", tmp_path/"fehlt")
    with pytest.raises(ValueError):
        m.aktuell({"freitag":"2026-12-25"})


def test_aenderung():
    t = pd.DataFrame(0., index=m.fs.W, columns=m.fk.KEYS)
    t.loc["GBP", ["arbeit","bip"]] = 1.
    t.loc["USD","arbeit"] = float("nan")
    neu = t.copy()
    neu.loc["GBP","arbeit"] = float("nan")
    d = m.vergleich(t, neu)
    assert d["ampeln"]["GBP"] == "neutral"
    assert d["details"] == {"GBP":["arbeit"]}
    json.dumps(d, allow_nan=False)
    with pytest.raises(ValueError):
        m.vergleich(t, neu.iloc[:-1])


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_anzeige():
    html = (Path(m.__file__).parent/"seite_vorlage.html").read_text("utf8")
    js = html[html.index("function meldeHinweis"):html.index("function rundungsHinweis")]
    js += """
const ptEsc=String, paarGedeckt=()=>true;
const F={freitag:"2026-12-18",waehrungen:[{waehrung:"GBP",ampel:"long"}],
         top_paare:[{paar:"GBP/USD",text:"long"}], faktoren:{arbeit:"Arbeitsmarkt"}};
const M={fristen:[{w:"GBP",k:"arbeitslos",periode:"2026-09-30",periode_neu:"2026-08-31"}],
         details:{GBP:["arbeit"]}, ampeln:{GBP:"neutral"},top_paare:[]};
console.log(meldeHinweis(F,M),meldeHinweis(F,null));
"""
    out = subprocess.run(["node","-"],input=js,encoding="utf8",capture_output=True,check=True).stdout
    assert "GBP long → neutral" in out and "Paarliste ändert sich" in out
    assert "31.08.2026" in out and "nicht verfügbar" in out
