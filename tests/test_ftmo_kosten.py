from datetime import date
import shutil
import subprocess
from pathlib import Path

import pytest
import ftmo_kosten as f


def test_filter():
    s = dict(code="EUR/JPY", active=True, assetClass="Forex", digits=3,
             profitCurrency="JPY", contractSize=100000, swapType="points",
             swapLong=2.37, swapShort=-14.92, commissionType="flat_USD",
             commission=5, usdCommission=5)
    assert len(f.PAARE) == 28
    assert f.konditionen([s])["EUR/JPY"]["punkt"] == 100
    assert not f.konditionen([s, s])
    for change in (dict(active=False), dict(swapLong=None), dict(swapShort=float("nan")),
                   dict(commission=2.5), dict(digits=5), dict(swapType="USD")):
        assert not f.konditionen([{**s, **change}])
    usd = dict(s, code="EUR/USD", digits=5, profitCurrency="USD", swapLong=0)
    assert f.konditionen([usd])["EUR/USD"]["punkt"] == 1


def test_kurse(tmp_path):
    p = tmp_path / "fx.csv"
    p.write_text("datum,verfuegbar_ab,USD,GBP,AUD,NZD,CAD,CHF,JPY\n"
                 "2026-01-01,2026-01-01,1.1,1,1,1,1,1,180\n"
                 "2026-01-02,2026-01-03,1.2,1,1,1,1,1,190\n")
    assert f.umrechnung(date(2026, 1, 2), p)[1]["JPY"] == 180
    with pytest.raises(ValueError):
        f.umrechnung(date(2026, 1, 10), p)


def test_ausfall(monkeypatch):
    from datetime import datetime
    def timeout(*args, **kwargs):
        raise f.requests.Timeout()
    monkeypatch.setattr(f, "umrechnung", lambda _: ("", {}))
    monkeypatch.setattr(f.requests, "get", timeout)
    assert f.laden(datetime.now()) is None


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_rechner():
    subprocess.run(["node", "-e", """
const calc=require('./ftmo_kosten.js'), assert=require('node:assert/strict');
const s={long:2.37,short:-14.92,usd:5,punkt:100}, fx={USD:1.2,JPY:180};
const near=(x,y)=>assert(Math.abs(x-y)<1e-8);
const a=calc(s,fx,'JPY','short',.1,null,'EUR');
near(a.nacht,-149.2/180);
near(a.provision,-.5/1.2);
assert.equal(a.differenz,null);
near(a.wochen[3].netto,-149.2*28/180-.5/1.2);
const b=calc(s,fx,'JPY','long',1,1.5,'USD');
near(b.wochen[0].netto,(237*7-1500)/150-5);
const c=calc({...s,punkt:1,long:0},fx,'USD','long',1,1,'USD');
near(c.wochen[1].netto,-15);
"""], cwd=Path(f.__file__).parent, check=True)
