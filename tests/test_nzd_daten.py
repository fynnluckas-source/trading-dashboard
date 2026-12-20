import numpy as np
import pandas as pd
import pytest
from unittest.mock import Mock, patch
import nzd_daten as n


def csv(reihe="2J", rows="2026-12-16,3.83\n2026-12-17,3.83\n"):
    return "date," + n.REIHEN[reihe] + "\n" + rows


def parsed(reihe="2J", rows="2026-12-16,3.83\n2026-12-17,3.83\n", zeit="2026-12-20T12:00:00Z"):
    return n.parse(csv(reihe, rows), reihe, zeit)


@pytest.mark.parametrize("rows", ["2026-12-16,NaN\n", "2026-12-16,inf\n", "2026-12-16,26\n",
                                 "2026-12-16,oops\n", "2026-12-21,3.8\n",
                                 "2026-12-16,3.8\n2026-12-16,3.9\n"])
def test_ungueltige_antwort(rows):
    with pytest.raises(ValueError):
        parsed(rows=rows)


def test_luecken_bleiben_und_sichtung_ist_nicht_rueckdatiert():
    d = parsed(rows="2026-12-14,3.8\n2026-12-15,.\n2026-12-16,3.9\n")
    assert len(d) == 2
    assert (d.erfasst_utc == "2026-12-20T12:00:00Z").all()
    assert d.verfuegbar_geschaetzt.min() == pd.Timestamp("2026-12-22")


def test_revision_anhaengen_und_unveraenderte_sichtung_behalten():
    alt = parsed()
    neu = parsed(rows="2026-12-16,3.83\n2026-12-17,3.84\n", zeit="2026-12-21T12:00:00Z")
    a = n.ergaenze(alt, neu)
    assert len(a) == 3 and a.iloc[1].wert == 3.83
    assert n.stand(a).iloc[-1].wert == 3.84
    assert n.stand(a).iloc[0].erfasst_utc == "2026-12-20T12:00:00Z"
    assert len(n.ergaenze(a, neu)) == 3


def test_verkuerzte_antwort_wird_abgelehnt():
    with pytest.raises(ValueError, match="verkÃ¼rzt"):
        n.ergaenze(parsed(), parsed(rows="2026-12-17,3.83\n"))


def test_ausfall_einer_reihe_erhaelt_archiv_und_andere_werden_aktualisiert(tmp_path):
    p, s = tmp_path / "archiv.csv", tmp_path / "status.csv"
    n.atomar(parsed(), p)
    responses = [RuntimeError("503"), Mock(text=csv("10J"), raise_for_status=lambda: None),
                 Mock(text=csv("OCR"), raise_for_status=lambda: None)]
    with patch.object(n.quellen_http, "holen", side_effect=responses):
        d = n.aktualisieren(p, s, "2026-12-20T13:00:00Z")
    assert set(d.reihe) == {"2J", "10J", "OCR"}
    assert d[d.reihe == "2J"].iloc[-1].erfasst_utc == "2026-12-20T12:00:00Z"
    q = n.quellenstand("2026-12-20", p, s)
    assert q[0]["status"] == "GELB" and q[1]["status"] == "OK"
    assert n.quellenstand("2027-01-20", p, s)[0]["status"] == "ROT"


def serie(start="2024-01-01", end="2024-05-01"):
    tage = pd.bdate_range(start, end)
    rows = "".join(f"{d.date()},{3 + i / 1000}\n" for i, d in enumerate(tage))
    return parsed(rows=rows)


def test_nur_geschaetzt_verfuegbare_werte_und_keine_zukunft():
    d = serie()
    v, grund = n.aenderung(d, "2024-04-19")
    assert grund == "ok" and np.isfinite(v)
    # Noch nicht verfÃ¼gbare Werte dÃ¼rfen auch mit extremem Wert nichts Ã¤ndern.
    d.loc[d.verfuegbar_geschaetzt > "2024-04-19", "wert"] = 20
    assert n.aenderung(d, "2024-04-19")[0] == v
    assert n.aenderung(d, "2024-01-01")[1] == "noch_nicht_verfuegbar"


def test_innere_luecke_und_veralteter_endpunkt_gesperrt():
    d = serie()
    d = d[~d.datum.between("2024-02-01", "2024-03-01")]
    assert n.aenderung(d, "2024-04-19")[1] == "luecke_im_fenster"
    assert n.aenderung(d, "2024-08-01")[1] == "letzter_wert_veraltet"


def test_zu_alte_referenz_gesperrt():
    d = serie(start="2023-12-01")
    d = d[~d.datum.between("2023-12-20", "2024-01-22")]
    assert n.aenderung(d, "2024-04-19")[1] == "referenz_fehlt"


def test_scorevergleich_aendert_nur_zinsrichtung_und_score():
    import faktoren as fk
    import nzd_vergleich as v
    a = pd.DataFrame(0.0, index=fk.WAEHRUNGEN, columns=fk.KEYS + ["zinsrichtung_roh", "score"])
    a["zinsrichtung_roh"] = np.arange(8)
    vorher = a.copy(deep=True)
    b = v.variante(a, 20)
    pd.testing.assert_frame_equal(a, vorher)
    pd.testing.assert_frame_equal(a.drop(columns=["zinsrichtung", "zinsrichtung_roh", "score"]),
                                  b.drop(columns=["zinsrichtung", "zinsrichtung_roh", "score"]))
    assert b.loc["NZD", "zinsrichtung"] == 1


def test_kohorte_kosten_und_ausstieg_nicht_nach_datenende():
    import nzd_vergleich as v
    import faktoren as fk
    import pruefung_score as ps
    idx = pd.bdate_range("2025-01-01", "2025-02-28")
    R = pd.DataFrame(0.0, index=idx, columns=fk.WAEHRUNGEN)
    scores = pd.Series(np.arange(8), index=fk.WAEHRUNGEN)
    kosten = 4 * ps.KOSTEN_SEITE + ps.SWAP_ABSCHLAG * 28 / 360
    assert v.kohorte(R, pd.Timestamp("2025-01-03"), scores) == pytest.approx(-kosten)
    assert v.kohorte(R, pd.Timestamp("2025-02-21"), scores) is None


def test_vergleich_behaelt_ausgeschlossene_kalenderwochen(monkeypatch):
    import nzd_vergleich as v
    import faktoren as fk
    fr = pd.date_range("2011-01-01", "2025-12-31", freq="W-FRI")
    fak = pd.DataFrame([dict(freitag=f, waehrung=w, score=0.0, zinsrichtung_roh=1.0,
                            **{k: 0.0 for k in fk.KEYS}) for f in fr for w in fk.WAEHRUNGEN])
    R = pd.DataFrame(0.0, index=pd.bdate_range("2011-01-01", "2025-12-31"), columns=fk.WAEHRUNGEN)
    chosen = fr[0]
    monkeypatch.setattr(n, "aenderung", lambda d, f, z: (1.0, "ok") if f == chosen else (np.nan, "luecke_im_fenster"))
    result, tab = v.vergleichen(fak, pd.DataFrame(), R)
    assert result["gemeinsame_wochen"] == 1
    assert len(tab) > 750
    assert tab.loc[tab.grund != "ok", ["3M_netto", "2J_netto"]].eq(0).all().all()
    assert result["untergrenze_kalender_prozentpunkte"] == pytest.approx(0.0)


def test_forschungsarchivfehler_bleibt_auf_nzd_begrenzt(tmp_path, monkeypatch):
    import fx_daten as fx
    monkeypatch.setattr(fx, "DATEN", tmp_path)
    for key in ("PFAD_KURSE", "PFAD_LEITZINS", "PFAD_RENDITE", "PFAD_REAL"):
        monkeypatch.setattr(fx, key, tmp_path / (key + ".csv"))
    for name in ("lade_kurse", "lade_leitzinsen", "lade_renditen", "lade_real"):
        monkeypatch.setattr(fx, name, lambda **kw: pd.DataFrame({"wert": [1.0]}))
    def kaputt():
        raise OSError("Archiv schreibgeschützt")
    monkeypatch.setattr(n, "aktualisieren", kaputt)
    erg = fx.lade()
    assert len(erg) == 4
    assert fx.LETZTE_FEHLER == [("NZD Forschung", "Archiv schreibgeschützt")]
