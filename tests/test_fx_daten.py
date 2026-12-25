import io
import os
import sys
import zipfile

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fx_daten as f


def kurse():
    """Künstliche EZB-Kurse (Fremdwährung je 1 Euro)."""
    idx = pd.to_datetime(["2026-12-03", "2026-12-04"])
    return pd.DataFrame({"USD": [1.10, 1.20], "GBP": [0.85, 0.80], "JPY": [160.0, 150.0], "CHF": [0.93, 0.95],
                         "AUD": [1.65, 1.60], "NZD": [1.80, 1.90], "CAD": [1.50, 1.55]}, index=idx)


def test_28_paare_in_marktueblicher_schreibweise():
    assert len(f.PAARE) == 28 and len(set(f.PAARE)) == 28
    for p in ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "USD/CAD", "AUD/USD", "NZD/USD", "EUR/GBP", "GBP/JPY",
              "AUD/NZD", "EUR/CHF", "CAD/JPY", "CHF/JPY", "CAD/CHF"]:
        assert p in f.PAARE
    assert "USD/EUR" not in f.PAARE and "JPY/USD" not in f.PAARE


def test_paar_rechnet_ueber_den_euro():
    k = kurse()
    assert f.paar(k, "EUR/USD").iloc[0] == pytest.approx(1.10)
    assert f.paar(k, "GBP/USD").iloc[0] == pytest.approx(1.10 / 0.85)
    assert f.paar(k, "USD/JPY").iloc[1] == pytest.approx(150.0 / 1.20)
    assert f.paar(k, "GBP/JPY").iloc[0] == pytest.approx(160.0 / 0.85)
    assert f.paar(k, "EUR/GBP").name == "EUR/GBP"
    # Dreieck geht auf: EUR/USD = EUR/GBP * GBP/USD
    assert (f.paar(k, "EUR/GBP") * f.paar(k, "GBP/USD")).iloc[1] == pytest.approx(f.paar(k, "EUR/USD").iloc[1])


def test_parse_ezb_kurse_aus_zip():
    csv = "Date,USD,JPY,GBP,CHF,AUD,NZD,CAD,SEK,\n2026-12-04,1.2,150,0.8,0.95,1.6,1.9,1.55,11,\n2026-12-03,1.1,160,0.85,0.93,1.65,1.8,1.5,11,\n"
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as z:
        z.writestr("eurofxref-hist.csv", csv)
    df = f.parse_ezb_kurse(puffer.getvalue())
    assert list(df.index) == list(pd.to_datetime(["2026-12-03", "2026-12-04"]))     # aufsteigend sortiert
    assert "SEK" not in df.columns and df.loc["2026-12-04", "USD"] == 1.2


def test_bekannt_am_und_letzter_stand():
    r = pd.DataFrame({"datum": pd.to_datetime(["2026-11-30", "2026-12-03", "2026-12-04"]),
                      "waehrung": ["USD"] * 3, "laufzeit": ["2J"] * 3, "wert": [4.0, 4.1, 4.2],
                      "verfuegbar_ab": pd.to_datetime(["2026-12-01", "2026-12-04", "2026-12-05"])})
    stand = f.letzter_stand(r, "2026-12-04", ["waehrung", "laufzeit"])
    assert stand.loc[("USD", "2J"), "wert"] == 4.1          # der Freitagswert ist erst am Samstag bekannt
    assert len(f.bekannt_am(r, "2026-11-30")) == 0


def test_verfuegbar_ab_regeln():
    df = pd.DataFrame({"datum": pd.to_datetime(["2026-12-04", "2026-12-02", "2025-07-15", "2026-11-12", "2026-10-31"]),
                       "waehrung": ["USD", "AUD", "CHF", "CHF", "NZD"], "laufzeit": ["2J", "2J", "2J", "2J", "3M"],
                       "wert": [4.0, 4.0, 0.5, 0.4, 3.0], "quelle": ["UST", "RBA", "SNB", "SNB-E", "OECD"]})
    v = f.verfuegbar_ab_setzen(df)["verfuegbar_ab"].dt.strftime("%Y-%m-%d").tolist()
    assert v == ["2026-12-05", "2026-12-05", "2025-09-01", "2026-12-03", "2026-11-17"]


def test_unbekannte_quelle_wird_abgelehnt():
    df = pd.DataFrame({"datum": pd.to_datetime(["2026-12-04"]), "waehrung": ["USD"], "laufzeit": ["2J"],
                       "wert": [4.0], "quelle": ["FRED"]})
    with pytest.raises(ValueError):
        f.verfuegbar_ab_setzen(df)


def test_interpolation_der_zinskurve():
    punkte = [(1.5, 0.30), (2.5, 0.50), (9.0, 0.80), (11.0, 1.00)]
    assert f.interpoliere(punkte, 2.0, 3.0) == pytest.approx(0.40)
    assert f.interpoliere(punkte, 10.0, 5.0) == pytest.approx(0.90)
    assert np.isnan(f.interpoliere([(5.0, 0.5), (12.0, 0.9)], 2.0, 3.0))     # keine kürzere Anleihe
    assert np.isnan(f.interpoliere([(0.5, 0.1), (6.0, 0.5)], 2.0, 3.0))      # Abstand zu groß


def test_zusammenfuehren_neue_werte_ersetzen_alte():
    alt = pd.DataFrame({"datum": pd.to_datetime(["2026-12-01", "2026-12-02"]), "waehrung": "USD", "laufzeit": "2J",
                        "wert": [4.0, 4.1], "quelle": "UST"})
    neu = pd.DataFrame({"datum": pd.to_datetime(["2026-12-02", "2026-12-03"]), "waehrung": "USD", "laufzeit": "2J",
                        "wert": [4.15, 4.2], "quelle": "UST"})
    df = f.zusammenfuehren(alt, neu)
    assert df["wert"].tolist() == [4.0, 4.15, 4.2]


def test_schweiz_ohne_doppelte_tage():
    df = pd.DataFrame({"datum": pd.to_datetime(["2025-07-31", "2025-07-31", "2025-08-29"]), "waehrung": "CHF",
                       "laufzeit": "2J", "wert": [0.1, 0.12, 0.2], "quelle": ["SNB", "SNB-E", "SNB-E"]})
    aus = f.schweiz_zusammensetzen(df)
    assert aus["quelle"].tolist() == ["SNB", "SNB-E"]


def test_pruefe_renditen():
    gut = pd.DataFrame({"datum": pd.to_datetime(["2026-12-01"]), "waehrung": ["USD"], "laufzeit": ["2J"], "wert": [4.0]})
    f.pruefe_renditen(gut)
    with pytest.raises(ValueError):
        f.pruefe_renditen(gut.assign(wert=40.0))
    with pytest.raises(ValueError):
        f.pruefe_renditen(pd.concat([gut, gut]))


def test_verlaengerung_nur_bei_uebereinstimmung():
    tage = pd.date_range("2026-11-01", "2026-11-20", freq="D")
    bis = pd.Series(4.0, index=tage)
    offiziell = pd.Series(4.0, index=pd.date_range("2026-11-10", "2026-12-05", freq="D"))
    offiziell.loc["2026-12-01":] = 3.75
    neu = f.verlaengerung(bis, offiziell, pd.Timestamp("2026-12-04"))
    assert neu.index.min() == pd.Timestamp("2026-11-21") and neu.index.max() == pd.Timestamp("2026-12-04")
    assert neu.loc["2026-12-02"] == 3.75
    with pytest.raises(ValueError):
        f.verlaengerung(bis, offiziell + 0.25, pd.Timestamp("2026-12-04"))     # Quellen widersprechen sich


def test_fortschreiben_nicht_ueber_letzten_tag_hinaus():
    roh = pd.DataFrame({"USD": [1.0, np.nan, np.nan, 2.0], "NZD": [5.0, np.nan, np.nan, np.nan]},
                       index=pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]))
    roh.loc["2026-12-02", "NZD"] = 5.5
    aus = f.fortschreiben(roh)
    assert aus.loc["2026-12-03", "USD"] == 1.0 and aus.loc["2026-12-04", "USD"] == 2.0
    assert aus.loc["2026-12-02", "NZD"] == 5.5 and np.isnan(aus.loc["2026-12-03", "NZD"])


def test_archiv_der_bank_of_england_nur_bei_luecke():
    heute = pd.Timestamp("2026-12-03")
    assert not f.archiv_noetig(pd.Timestamp("2026-11-30"), pd.Timestamp("2026-12-01"), heute)
    assert f.archiv_noetig(pd.Timestamp("2026-11-27"), pd.Timestamp("2026-12-01"), heute)        # 30.11. fehlt
    assert f.archiv_noetig(pd.Timestamp("2026-11-10"), pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-20"))
    assert not f.archiv_noetig(pd.Timestamp("2026-11-27"), pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-15"))
    assert not f.archiv_noetig(pd.Timestamp("2026-11-30"), pd.NaT, heute)


def test_parse_bis_real():
    text = ("REF_AREA,TIME_PERIOD,OBS_VALUE\n" + "".join(f"{c},2026-10,{100 + i}\n" for i, c in enumerate(f.BIS_CODE.values())))
    df = f.parse_bis_real(text)
    assert df.index[0] == pd.Timestamp("2026-10-31")
    assert df.loc["2026-10-31", "verfuegbar_ab"] == pd.Timestamp("2026-12-05")
    assert list(df.columns[1:]) == f.WAEHRUNGEN


def test_echte_dateien_sind_vollstaendig():
    """Prüft die gespeicherten Dateien (falls vorhanden): alle Währungen, keine Dubletten, Zeitstempel nie vor dem Datum."""
    if not f.PFAD_RENDITE.exists():
        pytest.skip("noch nicht geladen")
    r = f.lies_renditen()
    assert not r.duplicated(["datum", "waehrung", "laufzeit"]).any()
    assert (r["verfuegbar_ab"] >= r["datum"]).all()
    for w in f.WAEHRUNGEN:
        assert {"10J"} <= set(r.loc[r.waehrung == w, "laufzeit"])
        if w != "NZD":
            assert "2J" in set(r.loc[r.waehrung == w, "laufzeit"])
    k = f.lies_kurse()
    assert (k["verfuegbar_ab"] == k.index).all() and len(k.columns) == 8
    l = f.lies_leitzinsen()
    assert list(l.columns[1:]) == f.WAEHRUNGEN and ((l["verfuegbar_ab"] - l.index).dt.days == 2).all()


def _leitzins_umgebung(monkeypatch, tmp_path, bis=None, ezb=None):
    """Gespeicherte Datei bis 15.12., USD wird von der Notenbank bis 21.12. verlängert. bis/ezb = None bedeutet Ausfall."""
    import zinsen
    tage = pd.date_range("2026-11-01", "2026-12-15", name="datum")
    alt = pd.DataFrame({w: float(i) for i, w in enumerate(f.WAEHRUNGEN, 1)}, index=tage)
    alt.insert(0, "verfuegbar_ab", alt.index + pd.Timedelta(days=2))
    pfad = tmp_path / "l.csv"
    alt.to_csv(pfad, date_format="%Y-%m-%d")
    monkeypatch.setattr(f, "PFAD_LEITZINS", pfad)
    monkeypatch.setattr(f, "LETZTE_FEHLER", [])

    def bis_holen(_):
        if bis is None:
            raise RuntimeError("503")
        return bis
    monkeypatch.setattr(zinsen, "lade_bis", bis_holen)

    def get(url, **kw):
        if "newyorkfed" in url:
            return type("R", (), {"text": "USD"})()
        if "ecb.europa.eu" in url and ezb is not None:
            return type("R", (), {"text": ezb})()
        raise RuntimeError("504")
    monkeypatch.setattr(f, "_get", get)
    monkeypatch.setattr(f, "parse_nyfed", lambda t: pd.Series(1.0, index=pd.date_range("2026-11-20", "2026-12-20")).combine_first(
        pd.Series(1.25, index=pd.date_range("2026-12-21", "2026-12-21"))))
    return alt


EZB = "TIME_PERIOD,OBS_VALUE\n2026-12-01,2.5\n2026-12-23,2.75\n"


def test_leitzinsen_bis_ausfall_notenbanken_verlaengern_trotzdem(monkeypatch, tmp_path):
    alt = _leitzins_umgebung(monkeypatch, tmp_path, ezb=EZB)
    df = f.lade_leitzinsen(start="2026-11-01", heute="2026-12-25")
    assert df["USD"].dropna().index[-1] == pd.Timestamp("2026-12-21") and df["USD"].dropna().iloc[-1] == 1.25
    assert df.at[pd.Timestamp("2026-12-23"), "EUR"] == 2.75
    for w in ("GBP", "JPY", "CHF", "NZD"):                      # ohne eigene Reihe: exakt der alte Stand, nichts erfunden
        pd.testing.assert_series_equal(df[w].dropna(), alt[w], check_freq=False)
    assert ((df["verfuegbar_ab"] - df.index).dt.days == 2).all()
    assert "Leitzinsen BIS" in [n for n, _ in f.LETZTE_FEHLER] and "Leitzinsen EZB" not in [n for n, _ in f.LETZTE_FEHLER]


def test_leitzinsen_ezb_ausfall_haelt_bis_nicht_auf(monkeypatch, tmp_path):
    neu = pd.DataFrame({c: 9.0 for c in f.BIS_CODE.values()}, index=pd.date_range("2026-11-01", "2026-12-18"))
    alt = _leitzins_umgebung(monkeypatch, tmp_path, bis=neu)
    df = f.lade_leitzinsen(start="2026-11-01", heute="2026-12-25")
    assert df.at[pd.Timestamp("2026-12-18"), "JPY"] == 9.0
    pd.testing.assert_series_equal(df["EUR"].dropna(), alt["EUR"], check_freq=False)


def test_leitzinsen_ohne_gespeicherte_datei_bleibt_der_ausfall_sichtbar(monkeypatch, tmp_path):
    _leitzins_umgebung(monkeypatch, tmp_path, ezb=EZB)
    monkeypatch.setattr(f, "PFAD_LEITZINS", tmp_path / "fehlt.csv")
    with pytest.raises(RuntimeError):
        f.lade_leitzinsen(start="2026-11-01", heute="2026-12-25")


def test_leitzinsen_fallen_nie_hinter_den_gespeicherten_stand_zurueck(monkeypatch, tmp_path):
    """Reicht die BIS diesmal weniger weit, bleiben die schon gespeicherten jüngeren Tage erhalten."""
    kurz = pd.DataFrame({c: 9.0 for c in f.BIS_CODE.values()}, index=pd.date_range("2026-11-01", "2026-12-10"))
    alt = _leitzins_umgebung(monkeypatch, tmp_path, bis=kurz, ezb=EZB)
    df = f.lade_leitzinsen(start="2026-11-01", heute="2026-12-25")
    for w in ("GBP", "JPY", "CHF", "NZD"):
        assert df.at[pd.Timestamp("2026-12-10"), w] == 9.0      # Korrekturen der BIS gelten
        assert df[w].dropna().index[-1] == pd.Timestamp("2026-12-15") and df[w].dropna().iloc[-1] == alt[w].iloc[-1]
    assert df["AUD"].dropna().index[-1] == pd.Timestamp("2026-12-15")       # Abruf der Notenbank gestört
    assert df["USD"].dropna().index[-1] == pd.Timestamp("2026-12-10")       # Widerspruch zur BIS: nichts übernehmen


@pytest.mark.parametrize("heute,erlaubt", [("2027-01-02", True), ("2027-01-10", True), ("2027-01-11", False), ("2026-12-28", False)])
def test_us_renditen_am_jahresanfang_ohne_neue_jahresdatei(monkeypatch, heute, erlaubt):
    heute = pd.Timestamp(heute)
    def get(url, **kw):
        if f"csv/{heute.year}/" in url:
            raise RuntimeError("404")
        return type("R", (), {"text": "Date,2 Yr,10 Yr\n12/31/2026,3.5,4.1\n"})()
    monkeypatch.setattr(f, "_get", get)
    if erlaubt:
        assert set(f.lade_ust([2026, 2027], heute)["wert"]) == {3.5, 4.1}
    else:
        with pytest.raises(RuntimeError):
            f.lade_ust([heute.year - 1, heute.year], heute)
