import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import marktumfeld_seite as ui


def beispiel():
    rows = []
    for i, f in enumerate(pd.date_range("2026-12-18", periods=6, freq="W-FRI")):
        neu = i >= 4
        for k, v in dict(sp500=97 if neu else 100, vix=27, kredit=2.1 if neu else 1.8,
                         us2j=3.65 if neu else 4, us10j=4, kurve=0.35 if neu else 0,
                         be5=2, oel=70, kupfer=4).items():
            rows.append((f - pd.Timedelta(days=1), k, v, f))
    return pd.DataFrame(rows, columns=["datum", "reihe", "wert", "abruf"])


def test_freitag_utc(tmp_path):
    p = tmp_path / "u.csv"
    a = beispiel()
    d = ui.woche("2026-12-19T00:59:59+01:00", pfad=p, archiv=a, speichern=True)
    assert d["freitag"] == "2026-12-11" and not p.exists()
    assert "Vergleich im Aufbau" in ui.karte(d) and d["risiko"] is None
    d = ui.woche("2026-12-19T01:00:00+01:00", pfad=p, archiv=a)
    assert d["freitag"] == "2026-12-18" and d["vix"] == 27 and not p.exists()


def test_bestaetigung(tmp_path):
    p = tmp_path / "u.csv"
    a = beispiel()
    d = ui.woche("2027-01-16T00:00Z", pfad=p, archiv=a)
    assert d["risikostatus"] == "vorläufig"
    d = ui.woche("2027-01-23T00:00Z", pfad=p, archiv=a, speichern=True)
    assert d["risikostatus"] == d["rezessionssorgen"] == "bestätigt"
    assert d["stress"] == "inaktiv" and "Risikoscheu" in ui.karte(d)
    assert d["gespeichert"] and d["regel"] == "U1-v1"
    assert ui.woche("2027-01-26T01:00Z", pfad=p, archiv=a.iloc[:0], speichern=True) == d
    assert len(p.read_text(encoding="utf-8").splitlines()) == 2


def test_luecke(tmp_path):
    a = beispiel()
    a.loc[a.reihe == "vix", "abruf"] += pd.Timedelta(days=1)
    d = ui.woche("2027-01-23T00:00Z", pfad=tmp_path / "u.csv", archiv=a)
    assert d["risiko"] is None and d["stress"] == "unbekannt"
    assert d["rezessionssorgen"] == "bestätigt" and "Daten fehlen" in ui.karte(d)


def test_ausfall(monkeypatch):
    monkeypatch.setattr(ui, "woche", lambda *a, **k: 1 / 0)
    assert "nicht verfügbar" in ui.render(False)
