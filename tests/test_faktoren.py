import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import faktoren as f
import fx_daten as fx

W = f.WAEHRUNGEN


def test_rang_skaliert_von_minus_eins_bis_plus_eins():
    r = f.rang_skaliert({w: i for i, w in enumerate(W)})
    assert r[W[0]] == -1 and r[W[-1]] == 1
    assert r.sum() == pytest.approx(0)


def test_gleiche_werte_teilen_sich_den_rang():
    roh = dict(zip(W, [2, 2, 0, 0, 0, 0, -1, -1]))
    r = f.rang_skaliert(roh)
    assert r["USD"] == r["EUR"] and r["USD"] > r["GBP"] > r["CAD"]
    assert r.sum() == pytest.approx(0)


def test_fehlende_waehrung_und_zu_wenige_werte():
    roh = {w: float(i) for i, w in enumerate(W)}
    roh["NZD"] = np.nan
    r = f.rang_skaliert(roh)
    assert np.isnan(r["NZD"]) and r.dropna().min() == -1 and r.dropna().max() == 1
    zu_wenig = {w: (1.0 if i < 5 else np.nan) for i, w in enumerate(W)}
    assert f.rang_skaliert(zu_wenig).isna().all()


def test_score_ist_durchschnitt_mit_fehlend_gleich_null():
    t = pd.DataFrame({k: [1.0, -1.0] for k in f.KEYS})
    t.loc[0, "carry"] = np.nan
    s = f.score(t)
    assert s[0] == pytest.approx((len(f.KEYS) - 1) / len(f.KEYS)) and s[1] == pytest.approx(-1)


def _reihe(daten, verfuegbar, werte):
    return f._reihe_bekannt(pd.Series(pd.to_datetime(daten)), pd.Series(pd.to_datetime(verfuegbar)), pd.Series(werte))


def test_aenderung_nur_mit_bekannten_werten():
    r = _reihe(["2026-06-30", "2026-09-30", "2026-12-31"], ["2026-08-15", "2026-11-15", "2027-02-15"], [5.0, 4.6, 4.0])
    # am 04.12.2026 ist der Dezemberwert noch nicht bekannt: 4,6 (Sept.) minus Wert 3 Monate davor (Juni, 5,0)
    assert f.aenderung_bekannt(r, pd.Timestamp("2026-12-04"), 3, 200) == pytest.approx(-0.4)
    assert np.isnan(f.aenderung_bekannt(r, pd.Timestamp("2026-08-01"), 3, 200))          # noch nichts bekannt


def test_aenderung_quartalsdaten_monatsende():
    r = _reihe(["2025-12-31", "2026-03-31", "2026-06-30"], ["2026-01-31"] * 3, [4.0, 4.1, 4.5])
    assert f.aenderung_bekannt(r, pd.Timestamp("2026-07-03"), 6, 200, toleranz_tage=40) == pytest.approx(0.5)


def test_aenderung_zu_alt_oder_luecke():
    r = _reihe(["2026-01-02", "2026-06-01"], ["2026-01-03", "2026-06-02"], [1.0, 2.0])
    assert np.isnan(f.aenderung_bekannt(r, pd.Timestamp("2026-06-05"), 3, 60))          # kein Wert nahe 3 Monate vorher
    assert np.isnan(f.aenderung_bekannt(r, pd.Timestamp("2026-12-04"), 3, 60))          # jüngster Wert zu alt


def daten_klein():
    tage = pd.date_range("2024-01-01", "2026-12-31", freq="D")
    leitzins = pd.DataFrame({w: 2.0 for w in W}, index=tage)
    leitzins.loc["2026-10-01":, "AUD"] = 2.5             # AUD erhöht am 01.10.
    leitzins.loc["2026-11-01":, "JPY"] = 1.5             # JPY senkt am 01.11.
    kurse = pd.DataFrame({"USD": 1.1, "GBP": 0.85, "JPY": 160.0, "CHF": 0.95, "AUD": 1.6, "NZD": 1.8, "CAD": 1.5}, index=tage)
    usd_wert = pd.DataFrame({w: (kurse["USD"] if w == "EUR" else (1.0 if w == "USD" else kurse["USD"] / kurse[w])) for w in W})
    usd_wert.loc["2026-09-01":, "GBP"] *= 1.10            # GBP steigt im September um 10 %
    return {"leitzins": leitzins, "usd_wert": usd_wert}


def test_carry_beruecksichtigt_zwei_tage_verzug():
    d = daten_klein()
    assert f.f_carry(d, pd.Timestamp("2026-10-02"))["AUD"] == 2.0       # wirksam 01.10., bekannt ab 03.10.
    assert f.f_carry(d, pd.Timestamp("2026-10-09"))["AUD"] == 2.5


def test_zentralbank_bias_nach_fynns_regel():
    d = daten_klein()
    zb = f.f_zb(d, pd.Timestamp("2026-12-04"))
    assert zb["AUD"] == 2 and zb["JPY"] == -2 and zb["USD"] == 0          # Erhöhung um 0,5 zählt +2, Senkung -2


def test_momentum_ohne_letzten_monat():
    d = daten_klein()
    kombi, m = f.f_momentum(d, pd.Timestamp("2026-11-06"))                # Sept. liegt im Fenster 3 Monate bis 1 Monat
    assert m[3]["GBP"] == pytest.approx(np.log(1.1) * 100) and m[3]["EUR"] == pytest.approx(0)
    assert kombi["GBP"] == 1
    _, m_spaet = f.f_momentum(d, pd.Timestamp("2026-09-18"))
    assert m_spaet[3]["GBP"] == pytest.approx(0)                          # Anstieg liegt im ausgelassenen letzten Monat


def test_woche_nur_freitags():
    with pytest.raises(ValueError):
        f.woche({}, "2026-12-03")


def test_freitage():
    fr = f.freitage("2026-12-09", ab="2026-11-01")
    assert list(fr.strftime("%Y-%m-%d")) == ["2026-11-06", "2026-11-13", "2026-11-20", "2026-11-27", "2026-12-04"]


def test_gespeicherte_faktoren_plausibel():
    if not f.PFAD.exists():
        pytest.skip("noch nicht gerechnet")
    df = f.lies()
    assert not df.duplicated(["freitag", "waehrung"]).any()
    assert (df.groupby("freitag").size() == 8).all()
    for k in f.KEYS:
        assert df[k].dropna().between(-1, 1).all()
        summe = df.groupby("freitag")[k].sum(min_count=1).dropna()
        voll = df.groupby("freitag")[k].count() == 8
        assert summe[voll[voll].index].abs().max() < 1e-4                 # Ränge über alle 8 summieren sich zu 0 (Datei auf 5 Stellen gerundet)
    ab2011 = df[df["freitag"] >= "2011-01-01"]
    assert ab2011[f.KEYS].notna().mean().min() > 0.95


def test_kein_blick_in_die_zukunft():
    """Ein Freitag mit abgeschnittenen Daten (nur damals Veröffentlichtes) ergibt dieselben Faktoren wie mit allen Daten."""
    if not fx.PFAD_RENDITE.exists():
        pytest.skip("Daten fehlen")
    import kennzahlen as kz
    import kurse as km
    k, l, r, real = fx.lies_kurse(), fx.lies_leitzinsen(), fx.lies_renditen(), fx.lies_real()
    m = fx.makro_mit_zeitstempel()
    legacy = pd.read_csv(f.DATEN / "cot_legacy.csv", parse_dates=["datum"])
    tff = pd.read_csv(f.DATEN / "cot_tff.csv", parse_dates=["datum"])
    cot = kz.kennzahlen(legacy, tff)
    sk = km.lade()
    voll = f.bereite_vor(k, l, r, real, m, cot, sk)
    for fr in ["2013-06-14", "2020-03-20"]:
        F = pd.Timestamp(fr)
        cut = f.bereite_vor(k[k["verfuegbar_ab"] <= F], l[l["verfuegbar_ab"] <= F], r[r["verfuegbar_ab"] <= F],
                            real[real["verfuegbar_ab"] <= F], m[m["verfuegbar_ab"] <= F],
                            cot[cot["datum"] + f.cot_lag(F) * f.TAG <= F], sk[sk.index <= F])
        a, b = f.woche(voll, F), f.woche(cut, F)
        spalten = [c for c in a.columns if c not in ("freitag", "waehrung")]
        pd.testing.assert_frame_equal(a[spalten], b[spalten])
