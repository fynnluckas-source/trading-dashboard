from unittest.mock import Mock

import pandas as pd
import pytest
import requests

import fred_daten
import kurse
import makro
import zinsen


@pytest.fixture(autouse=True)
def isolieren(monkeypatch):
    monkeypatch.setattr(fred_daten, "_cache", {})
    monkeypatch.setenv("FRED_API_KEY", "nur-fuer-test")
    monkeypatch.setattr(fred_daten.time, "sleep", lambda wait: None)


def test_api_und_laufcache(monkeypatch):
    response = Mock(status_code=200)
    response.json.return_value = {"count": 2, "observations": [
        {"date": "2026-12-16", "value": "."}, {"date": "2026-12-17", "value": "4.81"}]}
    get = Mock(return_value=response)
    monkeypatch.setattr(requests, "get", get)
    assert zinsen.lade_us2y().iloc[-1] == 4.81
    assert fred_daten.text("DGS2").splitlines() == ["observation_date,DGS2", "2026-12-17,4.81"]
    assert get.call_count == 1
    assert get.call_args.kwargs["params"]["api_key"] == "nur-fuer-test"


def test_api_fehler_csv_ersatz(monkeypatch, capsys):
    csv = Mock(status_code=200, text="observation_date,DGS2\n2026-12-17,4.81")
    get = Mock(side_effect=[requests.Timeout("nur-fuer-test"), Mock(status_code=403), csv])
    monkeypatch.setattr(requests, "get", get)
    assert zinsen.lade_us2y().iloc[-1] == 4.81
    assert "api_key" not in get.call_args.kwargs["params"]
    assert "nur-fuer-test" not in capsys.readouterr().out


def test_fehler_ohne_schluessel(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY")
    get = Mock(return_value=Mock(status_code=403, text="Access Denied"))
    monkeypatch.setattr(requests, "get", get)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="403"):
            fred_daten.text("DGS2")
    assert get.call_count == 1


def test_kassakurse_unabhaengig(tmp_path, monkeypatch):
    monkeypatch.setattr(kurse, "PFAD", tmp_path / "kurse.csv")
    monkeypatch.setattr(kurse.config, "MAERKTE", {"6A": {"fred": "DEXUSAL"}, "6B": {"fred": "DEXUSUK"}})
    tage = pd.date_range("2026-12-01", periods=10)
    pd.DataFrame({"6A": 0.6, "6B": 1.2}, index=tage[:-1]).to_csv(kurse.PFAD)
    monkeypatch.setattr(kurse, "fred", Mock(side_effect=[RuntimeError("403"), pd.Series(1.2, index=tage)]))
    fehler = []
    kurse.lade(neu=True, fehler=fehler)
    gespeichert = kurse.lade()
    assert gespeichert["6A"].last_valid_index() == tage[-2]
    assert gespeichert["6B"].last_valid_index() == tage[-1]
    assert len(fehler) == 1 and "6A" in fehler[0]


@pytest.mark.parametrize("ausfall", [True, False])
def test_zinsen_eigener_letzter_tag(tmp_path, monkeypatch, ausfall):
    monkeypatch.setattr(zinsen, "PFAD", tmp_path / "zins.csv")
    tage = pd.date_range("2026-12-15", periods=3)
    basis = pd.DataFrame(2., index=tage[:2], columns=zinsen.LAENDER)
    basis.iloc[:1].assign(US2Y=4.).to_csv(zinsen.PFAD)
    monkeypatch.setattr(zinsen, "lade_bis", lambda ab: basis)
    neu = pd.Series(4., index=tage, name="US2Y")
    monkeypatch.setattr(zinsen, "lade_us2y", Mock(return_value=neu, side_effect=RuntimeError("403") if ausfall else None))
    fehler = []
    zinsen.lade(neu=True, fehler=fehler)
    gespeichert = zinsen.lade()
    assert gespeichert.US.last_valid_index() == tage[1]
    assert gespeichert.US2Y.last_valid_index() == (tage[0] if ausfall else tage[2])
    assert bool(fehler) == ausfall


def test_makro_luecke_behaelt_archiv(tmp_path, monkeypatch):
    monkeypatch.setattr(makro, "PFAD", tmp_path / "makro.csv")
    monkeypatch.setattr(makro, "LETZTE_FEHLER", [])
    alt = pd.DataFrame({"land": "US", "groesse": "arbeitslos",
                        "periode": pd.to_datetime(["2026-10-31", "2026-11-30"]), "wert": [4.1, 4.0]})
    alt.to_csv(makro.PFAD, index=False)
    monkeypatch.setattr(makro, "lade_alle", lambda: (alt.iloc[:1], []))
    assert makro.lade(neu=True)["wert"].tolist() == [4.1, 4.0]
    assert makro.LETZTE_FEHLER[0][0] == ("US", "arbeitslos")
