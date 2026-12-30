import json
from pathlib import Path
import shutil
import subprocess

import pandas as pd
import pytest

import pausenvergleich as p


def test_nullrendite_mit_trade_bleibt_aktiv():
    t = pd.DataFrame(dict(netto=[0.,0.,3.], trades=[0,1,2]))
    assert p.bilanz(t) == dict(wochen=3, aktiv=2, pausen=1, mit=1., ohne=1.5)
    assert p.bilanz(t.iloc[:1])["ohne"] is None


@pytest.mark.parametrize("wert", [float("nan"), float("inf"), -1.])
def test_unvollstaendig_ist_keine_pause(wert):
    with pytest.raises(ValueError):
        p.bilanz(pd.DataFrame(dict(netto=[wert],trades=[0])))


def test_freitag_fehlt():
    m = json.loads(p.ml.PFAD.read_text("utf8"))
    with pytest.raises(ValueError,match="Freitage"):
        p.auswerten({"h2":pd.DataFrame(index=p.p9.FREITAGE[1:])},m)


def test_abgleich():
    m = json.loads(p.ml.PFAD.read_text("utf8"))
    ref = json.loads(p.p9.PFAD.read_text("utf8"))
    d = p.laden(ref,m)
    assert d["kurz"]["streng"]["aktiv"] == 623
    assert d["lang"]["streng"]["aktiv"] == 779
    m["regeln"]["A1"]["pausen"] = 0
    with pytest.raises(ValueError,match="ML1"):
        p.pruefe(d,ref,m)


@pytest.mark.skipif(not shutil.which("node"),reason="Node fehlt")
def test_anzeige():
    h = (Path(p.__file__).parent/"seite_vorlage.html").read_text("utf8")
    fn = h[h.index("function pausenAnzeige"):h.index("function datenpruefungAnzeige")]
    js = fn + "const d="+p.PFAD.read_text("utf8")+";console.log(pausenAnzeige(d, (x,n)=>x.toFixed(n)),pausenAnzeige(null));"
    text = subprocess.run(["node","-"],input=js,encoding="utf8",capture_output=True,check=True).stdout
    for s in ["626 gemeinsame Freitage","782 Freitage","623 mit Signal","0.1668","0.1676","nicht verfügbar"]:
        assert s in text
