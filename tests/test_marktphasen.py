"""Nur künstliche Stände. Keine Auswahl von Schwellen anhand von FX-Renditen."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import umfeld as uf
import marktphasen as u


def signal(**aenderungen):
    m = dict(sp500_pct=2., vix=20., kredit=2., kredit_bp=10., us2j_bp=0., us10j_bp=0., be5_bp=0.)
    return u.roh({**m, **aenderungen})


def test_schwellen_und_wechsel():
    an = signal()
    aus = signal(sp500_pct=-2, vix=25)
    assert an["risiko"] == "Risk-on" and aus["risiko"] == "Risk-off"
    assert u.einordnung(an, aus)["risikostatus"] == "vorläufig"
    assert u.einordnung(an, an)["risikostatus"] == "bestätigt"
    n = signal(sp500_pct=1.99)
    assert n["risiko"] == "Neutral" and u.einordnung(n, an)["risikostatus"] == "bestätigt"
    assert signal(sp500_pct=-2, kredit_bp=25)["risiko"] == "Risk-off"
    assert signal(vix=40)["stress"] is False
    assert signal(kredit=4)["stress"] is False


def test_stress_sofort_auch_ohne_aktien():
    for s in (signal(vix=30, kredit=3), signal(vix=30, kredit_bp=50, sp500_pct=np.nan)):
        e = u.einordnung(s, signal())
        assert e["stress"] == e["risikostatus"] == "bestätigt"
        assert e["risiko"] == "Risk-off"


def test_mehrere_hinweise_und_datenluecke():
    s = signal(sp500_pct=-2, kredit_bp=25, us2j_bp=-25, be5_bp=20, us10j_bp=20)
    e = u.einordnung(s, s)
    assert e["risiko"] == "Risk-off"
    assert e["rezessionssorgen"] == e["inflationsdruck"] == "bestätigt"
    assert signal(us10j_bp=80)["inflationsdruck"] is False
    fehlt = signal(vix=np.nan, be5_bp=np.nan)
    e = u.einordnung(fehlt, s)
    assert e["risikostatus"] == e["inflationsdruck"] == "unbekannt"
    assert e["rezessionssorgen"] == "inaktiv"
    assert u.einordnung(s, fehlt)["inflationsdruck"] == "vorläufig"
    assert u.einordnung(s, fehlt)["risikostatus"] == "vorläufig"


def daten():
    freitage = pd.date_range("2024-01-05", periods=9, freq="W-FRI")
    zeilen = []
    for i, f in enumerate(freitage):
        for k, (lag, _) in u.FRIST.items():
            w = dict(sp500=100 + i, vix=18, kredit=2, us2j=4, us10j=4, be5=2, oel=-1,
                     kupfer=5, kurve=-0.1)[k]
            zeilen.append((f - pd.offsets.BDay(lag), k, w, f))
    return pd.DataFrame(zeilen, columns=uf.SPALTEN), freitage


def test_fristen_je_reihe():
    assert set(uf.REIHEN) == set(u.FRIST)
    a, f = daten()
    for grenze, zusatz, erlaubt in [(0, -1, False), (0, 0, True), (1, 0, True), (1, 1, False)]:
        b = a[a.abruf == f[-1]].copy()
        b["datum"] = [f[-1] - pd.offsets.BDay(u.FRIST[r][grenze] + zusatz) for r in b.reihe]
        e = u.wochenstaende(b, [f[-1]], modus="historisch")
        assert (e[list(u.FRIST)].notna() == erlaubt).all().all()


def test_vorwaerts_nur_tatsaechlicher_abruf():
    a, f = daten()
    a.loc[(a.reihe == "sp500") & (a.abruf == f[-5]), "abruf"] = f[-1]
    a.loc[(a.reihe == "be5") & (a.abruf == f[-1]), "abruf"] += pd.Timedelta(days=1)
    e = u.phasen(a, f[-1], f[-1], modus="vorwaerts").iloc[0]
    assert pd.isna(e.sp500_pct) and e.risikostatus == "unbekannt"
    assert e.inflationsdruck == "unbekannt"
    assert e.vix_abruf == f[-1]
    assert u.phasen(a, f[-1], f[-1], modus="historisch").iloc[0].risiko == "Risk-on"


def test_keine_zukunft_oder_rueckdatierung():
    a, f = daten()
    b = a[a.abruf <= f[-2]]
    for modus in ("vorwaerts", "historisch"):
        kurz = u.phasen(b, f[0], f[-2], modus=modus)
        lang = u.phasen(a, f[0], f[-1], modus=modus)
        pd.testing.assert_frame_equal(kurz, lang.iloc[:-1])
        assert lang.risikostatus.tolist() == ["unbekannt"] * 4 + ["vorläufig"] + ["bestätigt"] * 4
        assert lang.oel_pct.isna().all()
        assert lang.invers.all()
        assert lang.sp500_pct.iloc[4] == 4.
    spaet = u.phasen(a, f[1], f[-1], modus="historisch", verzoegert=True)
    normal = u.phasen(a, f[0], f[-2], modus="historisch")
    pd.testing.assert_frame_equal(spaet.reset_index(drop=True), normal.reset_index(drop=True))


def test_modus_sperren_und_leeres_archiv():
    a, f = daten()
    with pytest.raises(ValueError):
        u.phasen(a, f[0], f[-1], modus="vorwaerts", verzoegert=True)
    with pytest.raises(ValueError):
        u.phasen(a, "2026-01-01", "2026-01-30", modus="historisch")
    leer = pd.DataFrame(columns=uf.SPALTEN)
    e = u.phasen(leer, f[0], f[-1], modus="vorwaerts")
    assert (e.risikostatus == "unbekannt").all()
    assert e.invers.isna().all()


def test_letzter_zulaessiger_wert_bei_nachtrag():
    a, f = daten()
    tag = f[-1]
    a.loc[(a.reihe == "sp500") & (a.abruf == tag), "abruf"] += pd.Timedelta(days=1)
    a.loc[len(a)] = [tag - pd.Timedelta(days=2), "sp500", 107, tag]
    e = u.phasen(a, tag, tag, modus="vorwaerts").iloc[0]
    assert e.sp500 == 107 and e.sp500_aelter
    assert e.sp500_abruf_vor4w == f[-5]
    assert e.sp500_datum_vor4w == f[-5] - pd.Timedelta(days=1)


def test_zins_und_preisaenderungen_in_basispunkten():
    a, f = daten()
    for r, wert in [("us2j", 3.75), ("be5", 2.2), ("us10j", 4.2)]:
        a.loc[(a.reihe == r) & (a.abruf >= f[-2]), "wert"] = wert
    e = u.phasen(a, f[-1], f[-1], modus="vorwaerts").iloc[0]
    assert e.zinsumfeld == "fallend" and e.us2j_bp == -25
    assert e.be5_bp == e.us10j_bp == 20
    assert e.inflationsdruck == "bestätigt"
    assert not e.inflationsausgleich_faellt
