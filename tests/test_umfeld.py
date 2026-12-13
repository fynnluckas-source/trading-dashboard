"""Marktumfeld 6a: Archiv mit Abrufdatum, nichts überschreiben, Ausfälle einzeln."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import umfeld as uf


def reihe(werte, start="2026-12-07"):
    return pd.Series(werte, index=pd.bdate_range(start, periods=len(werte)), dtype=float)


def holer_aus(daten, kaputt=()):
    def h(r):
        if r in kaputt:
            raise RuntimeError("Quelle weg")
        return daten.get(r, reihe([1.0]))
    return h


def test_abruftag_wird_nicht_gespeichert(tmp_path):
    p = tmp_path / "u.csv"
    daten = {r: reihe([1.0, 2.0, 3.0, 4.0, 5.0]) for r in uf.REIHEN}   # 07.12. bis 11.12.
    n, aus, _ = uf.aktualisieren(p, holer_aus(daten), abruf="2026-12-11")
    a = uf.lade_archiv(p)
    assert not aus
    assert n == 4 * len(uf.REIHEN)
    assert a["datum"].max() == pd.Timestamp("2026-12-10")
    assert (a["abruf"] == pd.Timestamp("2026-12-11")).all()


def test_gespeicherte_werte_bleiben_und_korrektur_wird_gezaehlt(tmp_path):
    p = tmp_path / "u.csv"
    uf.aktualisieren(p, holer_aus({"vix": reihe([20.0, 21.0])}), abruf="2026-12-10")
    neu = {"vix": reihe([20.0, 25.0, 22.0])}                           # 08.12. nachträglich geändert, 09.12. neu
    n, _, korr = uf.aktualisieren(p, holer_aus(neu), abruf="2026-12-12")
    a = uf.lade_archiv(p)
    v = a[a["reihe"] == "vix"].set_index("datum")
    assert v.loc["2026-12-08", "wert"] == 21.0
    assert v.loc["2026-12-09", "wert"] == 22.0
    assert v.loc["2026-12-08", "abruf"] == pd.Timestamp("2026-12-10")
    assert v.loc["2026-12-09", "abruf"] == pd.Timestamp("2026-12-12")
    assert korr == {"vix": 1}
    assert n >= 1


def test_ausfall_einer_reihe_stoppt_die_anderen_nicht(tmp_path):
    p = tmp_path / "u.csv"
    daten = {r: reihe([1.0, 2.0]) for r in uf.REIHEN}
    uf.aktualisieren(p, holer_aus(daten), abruf="2026-12-20")
    daten2 = {r: reihe([1.0, 2.0, 3.0]) for r in uf.REIHEN}
    n, aus, _ = uf.aktualisieren(p, holer_aus(daten2, kaputt=("kupfer",)), abruf="2026-12-20")
    a = uf.lade_archiv(p)
    assert set(aus) == {"kupfer"}
    assert n == len(uf.REIHEN) - 1
    assert len(a[a["reihe"] == "kupfer"]) == 2                          # alte Werte bleiben
    assert len(a[a["reihe"] == "vix"]) == 3


def test_ohne_neues_bleibt_datei_unveraendert(tmp_path):
    p = tmp_path / "u.csv"
    daten = {r: reihe([1.0, 2.0]) for r in uf.REIHEN}
    uf.aktualisieren(p, holer_aus(daten), abruf="2026-12-20")
    vorher = p.read_bytes()
    n, _, _ = uf.aktualisieren(p, holer_aus(daten), abruf="2026-12-21")
    assert n == 0
    assert p.read_bytes() == vorher


def test_tabelle_und_stand(tmp_path):
    p = tmp_path / "u.csv"
    daten = {r: reihe([1.0, 2.0, 3.0]) for r in uf.REIHEN}
    daten["oel"] = reihe([70.0])
    uf.aktualisieren(p, holer_aus(daten), abruf="2026-12-20")
    a = uf.lade_archiv(p)
    t = uf.tabelle(a)
    assert list(t.columns) == sorted(uf.REIHEN)
    assert t.loc["2026-12-09", "vix"] == 3.0
    st = uf.stand(a, tag="2026-12-14")
    assert st["oel"] == (pd.Timestamp("2026-12-07"), 7)
    assert st["vix"] == (pd.Timestamp("2026-12-09"), 5)


def test_leeres_archiv_stand_none(tmp_path):
    st = uf.stand(uf.lade_archiv(tmp_path / "fehlt.csv"), tag="2026-12-14")
    assert all(v is None for v in st.values())


def test_doppelte_tage_und_widerspruch(tmp_path):
    p = tmp_path / "u.csv"
    daten = {r: reihe([1.0]) for r in uf.REIHEN}
    daten["vix"] = pd.concat([reihe([1]), reihe([1])])
    daten["kupfer"] = pd.concat([reihe([1]), reihe([2])])
    daten["oel"] = reihe([float("inf")])
    n, aus, _ = uf.aktualisieren(p, holer_aus(daten), "2026-12-10")
    assert set(aus) == {"kupfer", "oel"}
    assert n == len(uf.REIHEN) - 2
    assert (uf.lade_archiv(p).reihe == "vix").sum() == 1


def test_schreibfehler_erhaelt_archiv(tmp_path, monkeypatch):
    import pytest
    p = tmp_path / "u.csv"
    uf.aktualisieren(p, holer_aus({}), "2026-12-10")
    vorher = p.read_bytes()

    def abbruch(self, ziel, **kwargs):
        ziel.write_bytes(b"unvollstaendig")
        raise OSError("Abbruch")

    monkeypatch.setattr(pd.DataFrame, "to_csv", abbruch)
    with pytest.raises(OSError):
        uf.aktualisieren(p, holer_aus({"vix": reihe([1, 2])}), "2026-12-11")
    assert p.read_bytes() == vorher


def test_defektes_archiv_bleibt_unveraendert(tmp_path):
    import pytest
    p = tmp_path / "u.csv"
    uf.aktualisieren(p, holer_aus({}), "2026-12-10")
    vorher = p.read_bytes() + p.read_bytes().splitlines(keepends=True)[1]
    p.write_bytes(vorher)
    with pytest.raises(ValueError, match="doppelte"):
        uf.aktualisieren(p, holer_aus({}), "2026-12-11")
    assert p.read_bytes() == vorher


def test_frische_grenzen_und_wochenende(monkeypatch):
    import check_quellen as cq
    import config
    assert set(config.UMFELD_FRISCHE) == set(uf.REIHEN)
    tag = pd.Timestamp("2026-12-14")  # Montag
    monkeypatch.setattr(cq, "HEUTE", tag)
    monkeypatch.setattr(cq, "DETAILS", [])
    monkeypatch.setattr(cq, "ERGEBNISSE", [])
    for luecke in range(8):
        datum = tag - pd.offsets.BDay(luecke + 1)
        st = dict.fromkeys(uf.REIHEN, (datum, (tag - datum).days))
        monkeypatch.setattr(uf, "stand", lambda tag: st)
        cq.DETAILS.clear()
        cq.umfeld()
        assert len(cq.DETAILS) == len(uf.REIHEN)
        for r, detail in zip(uf.REIHEN, cq.DETAILS):
            ok, gelb = config.UMFELD_FRISCHE[r]
            assert detail["status"] == ("OK" if luecke <= ok else "GELB" if luecke <= gelb else "ROT")
    st = {"vix": None, "oel": (tag, 0), "sp500": (tag - pd.Timedelta(days=3), 3)}
    cq.DETAILS.clear()
    cq.umfeld()
    assert [d["status"] for d in cq.DETAILS] == ["ROT", "ROT", "OK"]
