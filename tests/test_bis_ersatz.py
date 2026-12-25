"""BIS-Komplettdatei: richtige Reihen, richtiger Rückfall, kein Rückschritt im Datenstand."""
import io
import os
import sys
import zipfile

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bis_ersatz as b
import fx_daten as f
import zinsen

KOPF = "STRUCTURE,FREQ:Frequency,REF_AREA:Reference area,TIME_PERIOD:Time period or range,OBS_VALUE:Observation Value,TITLE:Title\n"


def paket(text):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("x.csv", text)
    return puffer.getvalue()


def test_filter_nimmt_nur_passende_reihen():
    text = KOPF + ('dataflow,D: Daily,JP: Japan,2026-12-21,1.5,"Titel, mit Komma"\n'
                   "dataflow,M: Monthly,JP: Japan,2026-12,9,x\n"               # falsche Frequenz
                   "dataflow,D: Daily,BR: Brazil,2026-12-21,17,JP\n"            # falsches Land
                   "dataflow,D: Daily,JP: Japan,,,nur Beschreibung\n"           # ohne Beobachtung
                   'dataflow,D: Daily,JP: Japan,2026-12-18,1.25,"Text mit\nUmbruch, JP: Japan"\n')
    d = b.filtere(paket(text), {"FREQ": "D"}, ("JP",))
    assert d.values.tolist() == [["JP", "2026-12-21", 1.5], ["JP", "2026-12-18", 1.25]]


def test_fehlendes_land_ist_ein_fehler():
    with pytest.raises(RuntimeError, match="NZ"):
        b.filtere(paket(KOPF + "dataflow,D: Daily,JP: Japan,2026-12-21,1.5,x\n"), {"FREQ": "D"}, ("JP", "NZ"))


def test_leitzinsen_kommen_bei_ausfall_aus_der_komplettdatei(monkeypatch):
    monkeypatch.setattr(zinsen.quellen_http, "holen", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    monkeypatch.setattr(b, "leitzinsen", lambda laender: pd.DataFrame(
        [(land, tag, 1.0) for land in laender for tag in ("2020-01-01", "2026-12-21")], columns=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"]))
    d = zinsen.lade_bis("2026-01-01")
    assert list(d.columns) == zinsen.LAENDER and list(d.index) == [pd.Timestamp("2026-12-21")]


def test_reale_kurse_kommen_bei_ausfall_aus_der_komplettdatei(monkeypatch):
    monkeypatch.setattr(f, "_get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    monkeypatch.setattr(b, "real_effektiv", lambda laender: pd.DataFrame(
        [(land, tag, 100.0) for land in laender for tag in ("1999-12", "2026-11")], columns=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"]))
    d = f.lade_real()
    assert list(d.index) == [pd.Timestamp("2026-11-30")] and (d[f.WAEHRUNGEN] == 100).all().all()
