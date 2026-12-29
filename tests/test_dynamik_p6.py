import numpy as np
import pandas as pd
import pytest

import dynamik_p6 as p
import entwicklung as e


@pytest.mark.parametrize("wert,neu,richtung", [(2,"EUR","long"),(-2,"EUR","short"),
                                              (2,"USD","short"),(-2,"USD","long")])
def test_gleiche_staerke_und_richtung(wert,neu,richtung):
    t = pd.DataFrame(0., index=p.TAGE[:3], columns=p.t2.W)
    t[["EUR","USD"]] = float(wert)
    t.loc[t.index[0],neu] = 0
    assert p.signale(t,2).richtung.tolist() == [richtung]
    anderer = "USD" if neu == "EUR" else "EUR"
    t.loc[t.index[1],anderer] = 0
    assert p.signale(t,2).empty
    t.loc[t.index[1],anderer] = np.nan
    assert p.signale(t,2).empty
    with pytest.raises(ValueError):
        p.signale(t.iloc[[0,2]],2)


def test_luecken_und_intervall():
    x = pd.Series(0., index=p.TAGE)
    x.iloc[::2] = np.nan
    assert p.unsicherheit(x) == ([0.,0.],1.)


def test_belege_nur_passende_waehrung_und_zeit():
    f = pd.Timestamp("2026-12-25")
    belege = [("USD","arbeitslos","2026-12-25","Revision erfasst"),
              ("USD","bip","2026-12-18","Veröffentlichung"),
              ("USD","bip","2026-12-26","Veröffentlichung"),
              ("GBP","bip","2026-12-24","Veröffentlichung")]
    info = e.hinweise(belege,"USD",f-pd.Timedelta(weeks=1),f)
    assert info == {"arbeit":"Revision erfasst am 25.12.2026"}
    def stand(stimme):
        return e.stand({k:dict(stimme=stimme if k=="arbeit" else "neutral",roh="1") for k in e.fk.KEYS},"Test")
    diff, _, details = e.vergleich(stand("neutral"),stand("long"),info,stand("short"))
    assert diff == 1 and "Revision erfasst" in details[0]
    assert "nachgerechnet: short" in details[0] and "Rang verschoben" in details[0]
