"""Lokale Ausfall- und Integritätsprüfungen der kostenlosen Quellen."""
from datetime import datetime
import io
import json

import openpyxl
import pytest
import nzd_daten as n
import zins_update as u
import zinsbeschluesse as z

UK = """Published <time datetime="2026-12-17">Thursday</time>
On 17 December, the Bank of England’s Monetary Policy Committee (MPC) announced it had left interest rates unchanged at 4.0%."""
NOW = z.utc("2026-12-30T08:00Z")


def test_gbp_ersatz(tmp_path, monkeypatch):
    monkeypatch.setattr(z.fx,"WAEHRUNGEN",["GBP"])
    p, s = tmp_path/"r.json", tmp_path/"status.json"
    p.write_text("[]")
    def fetch(url):
        if url == z.PARLAMENT:
            return UK
        raise RuntimeError("403")
    row = u.aktualisieren(NOW,fetch,p,s)[0]
    assert row["ok"] and row["direkt_fehler"] == "403"
    r = z.lies(p)[0]
    assert r["wert"] == 4 and r["bekanntgabe_tag"] == "2026-12-17"
    assert r["wirksam_ab"] is None and r["bekanntgabe_utc"] is None
    r["quelle"] += "anderer-bericht/"
    p.write_text(json.dumps([r]))
    with pytest.raises(ValueError):
        z.lies(p)


@pytest.mark.parametrize("text", [UK+UK, UK.replace("17 December","16 December"),
                                  UK.replace("4.0%", "40%"), UK.replace("MPC","Fed")])
def test_unsicher(text):
    with pytest.raises(ValueError):
        u.parlament(text,NOW)


def test_veraltet(monkeypatch):
    monkeypatch.setitem(z.kalender.TERMINE,"6B",["2026-12-23"])
    with pytest.raises(ValueError):
        u.parlament(UK,NOW)


def test_b2(tmp_path,monkeypatch):
    buch = openpyxl.Workbook()
    tab = buch.active
    tab.title = "Data"
    tab.append(["Kopf"])
    tab.append(["Text"])
    tab.append(["Notes"])
    tab.append(["Unit","%pa","%pa","%pa"])
    tab.append(["Series Id",n.REIHEN["OCR"],n.REIHEN["10J"],n.REIHEN["2J"]])
    tab.append([datetime(2026,12,23),3,4.72,3.91])
    buf=io.BytesIO()
    buch.save(buf)
    class Antwort:
        url=n.B2
        content=buf.getvalue()
        def raise_for_status(self): pass
    monkeypatch.setattr(n.quellen_http,"holen",lambda *a,**kw:Antwort())
    p,s=tmp_path/"d.csv",tmp_path/"s.csv"
    n.atomar(n.parse("date,INM.DP1.N\n2010-01-04,2.5\n","OCR",NOW),p)
    d=n.aktualisieren(p,s,NOW)
    assert len(d)==4
    assert d[d.datum.dt.year==2026].set_index("reihe").wert.to_dict()=={"OCR":3,"10J":4.72,"2J":3.91}
    assert d.iloc[-1].quelle==n.DIREKT
    rows=n.b2_tabelle()
    rows[3]=("Unit","bps","%pa","%pa")
    with pytest.raises(ValueError):
        n.b2_reihe(rows,"OCR",NOW)
