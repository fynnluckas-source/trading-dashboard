"""Ampel A2-v1 (PRUEFPROTOKOLL_A2.md): Zinsausblick, Gegenspieler-Hinweis, Archiv und Vorwärtsteil."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ampel_a2
import ampel_foto as af
import faktoren as fk
import fundamental_seite as fs
import pruefung_t2 as t2

W = fk.WAEHRUNGEN
STAERKE = {"USD": 1.0, "EUR": 0.0, "GBP": 0.0, "JPY": -1.0, "CHF": 0.0, "AUD": 0.0, "NZD": 1.0, "CAD": -1.0}


def woche(werte=None, freitag="2026-12-18"):
    """Ein Freitag, alle Faktoren = STAERKE, einzelne Spalten überschreibbar: {faktor: {Währung: Wert}}."""
    t = pd.DataFrame({k: pd.Series(STAERKE) for k in fk.KEYS}).reindex(W)
    for k, v in (werte or {}).items():
        for w, x in v.items():
            t.loc[w, k] = x
    t["score"] = 0.0
    t.insert(0, "freitag", pd.Timestamp(freitag))
    t.index.name = "waehrung"
    return t


def test_regeln_10_faktoren_in_alter_reihenfolge():
    assert len(ampel_a2.KEYS) == 10 and ampel_a2.KEYS[1] == "zinsausblick"
    assert "zb" not in ampel_a2.KEYS and "zinsrichtung" not in ampel_a2.KEYS
    assert [k for k in ampel_a2.KEYS if k != "zinsausblick"] == [k for k in fk.KEYS if k not in ("zb", "zinsrichtung")]


def test_zinsausblick_durchschnitt_neu_gerangt():
    zb = dict(zip(W, [1, 0.71, 0.43, 0.14, -0.14, -0.43, -0.71, -1]))
    zr = dict(zip(W, [-1, 1, 0.71, 0.43, 0.14, -0.14, -0.43, -0.71]))
    t = ampel_a2.tabelle(woche({"zb": zb, "zinsrichtung": zr}))
    roh = {w: (zb[w] + zr[w]) / 2 for w in W}
    assert t["zinsausblick_roh"].to_dict() == pytest.approx(roh)
    pd.testing.assert_series_equal(t["zinsausblick"], fk.rang_skaliert(pd.Series(roh)), check_names=False)


def test_zinsausblick_fehlender_wert_und_zu_wenige_waehrungen():
    t = ampel_a2.tabelle(woche({"zb": {"USD": np.nan}}))
    assert t.loc["USD", "zinsausblick_roh"] == pytest.approx(1.0)            # Zinsrichtung allein
    t = ampel_a2.tabelle(woche({"zb": {"USD": np.nan}, "zinsrichtung": {"USD": np.nan}}))
    assert np.isnan(t.loc["USD", "zinsausblick_roh"]) and t["zinsausblick"].notna().sum() == 7
    leer = {w: np.nan for w in ["USD", "EUR", "GBP"]}
    t = ampel_a2.tabelle(woche({"zb": leer, "zinsrichtung": leer}))
    assert t["zinsausblick"].isna().all()                                     # nur 5 Währungen: Faktor fehlt


def test_tabelle_mehrere_wochen_gleich_wie_einzeln():
    a, b = woche(), woche({"zb": {"USD": -1.0}}, "2026-12-25")
    lang = ampel_a2.tabelle(pd.concat([a, b]).reset_index())
    einzeln = ampel_a2.tabelle(b)
    assert lang[lang.freitag == pd.Timestamp("2026-12-25")].set_index("waehrung")["zinsausblick"].to_dict() == \
        pytest.approx(einzeln["zinsausblick"].to_dict())


def test_a2_stimmt_zb_und_zinsrichtung_nur_einmal():
    # EUR: zb und Zinsrichtung long, sonst alles neutral. A1: 2 Stimmen = Long. A2: 1 Stimme = Neutral.
    t = woche({"zb": {"EUR": 1.0, "USD": 0.0}, "zinsrichtung": {"EUR": 1.0, "USD": 0.0}})
    assert fs.stimmung(t.loc["EUR"])["ampel"] == "long"
    s = fs.a2_stimmung(ampel_a2.tabelle(t).loc["EUR"])
    assert s["ampel"] == "neutral" and s["faktoren"] == 10 and s["zinsausblick"] == "long"


def test_gegenspieler_nur_bei_gegensaetzlichen_stimmen():
    t = woche({"leistungsbilanz": {"USD": -1.0}, "cot": {"USD": -1.0}})
    s = fs.stimmung(t.loc["USD"])
    assert fs.gegenspieler(s) == [["carry", "leistungsbilanz"], ["inflation", "leistungsbilanz"], ["momentum", "cot"]]
    assert fs.gegenspieler(fs.stimmung(woche().loc["USD"])) == []


def test_seite_zeigt_weiter_a1_und_a2_daneben():
    t = woche({"zb": {"EUR": 1.0, "USD": 0.0}, "zinsrichtung": {"EUR": 1.0, "USD": 0.0}})
    liste = {x["waehrung"]: x for x in fs.waehrungen(t)}
    assert liste["EUR"]["ampel"] == "long" and liste["EUR"]["a2"]["ampel"] == "neutral"
    assert liste["JPY"]["ampel"] == liste["JPY"]["a2"]["ampel"] == "short"


def test_archiv_a2_getrennt_von_a1(tmp_path):
    pfad = tmp_path / "a.csv"
    fak = woche().reset_index()
    for k in fk.KEYS:
        fak[k + "_roh"] = fak[k]
    assert af.archivieren(fak, "2026-12-19 06:21", pfad, code="abc") == 88
    assert af.archivieren(fak, "2026-12-19 06:21", pfad, code="abc", regel=ampel_a2.REGEL) == 80
    assert af.archivieren(fak, "2026-12-20 06:21", pfad, code="abc") == 0                       # A1 unverändert
    assert af.archivieren(fak, "2026-12-20 06:21", pfad, code="abc", regel=ampel_a2.REGEL) == 0
    log = af.lade_faktoren(pfad)
    a2 = log[log.regel == ampel_a2.REGEL].set_index(["waehrung", "faktor"])
    assert set(a2.index.get_level_values("faktor")) == set(ampel_a2.KEYS)
    assert a2.loc[("USD", "zinsausblick"), "stimme"] == "long" and a2.loc[("USD", "zinsausblick"), "roh"] == "1"


def archiv_a2(freitag="2026-12-18", um="2026-12-19T07:00Z"):
    t = ampel_a2.tabelle(woche(freitag=freitag))
    zeilen = []
    for regel, keys in ((t2.REGEL, fk.KEYS), (ampel_a2.REGEL, ampel_a2.KEYS)):
        for w in W:
            for k in keys:
                rang = t.loc[w, k] if not (regel == ampel_a2.REGEL and w == "NZD") else -t.loc[w, k]
                zeilen.append({"signal_freitag": freitag, "aufgenommen_um": um, "regel": regel, "waehrung": w,
                               "faktor": k, "rang": str(rang)})
    return pd.DataFrame(zeilen)


def test_vorwaerts_a2_liest_nur_eigene_zeilen_und_startet_18_12():
    tage = pd.bdate_range("2026-12-14", "2027-01-31")
    s1 = t2.vorwaerts_signale(archiv_a2(), tage)
    s2 = t2.vorwaerts_signale(archiv_a2(), tage, regel=ampel_a2.REGEL)
    nzd = lambda s: {r.richtung if r.paar.startswith("NZD") else {"long": "short", "short": "long"}[r.richtung]
                     for r in s[(s.gruppe == "T") & s.paar.str.contains("NZD")].itertuples()}
    assert nzd(s1) == {"long"} and nzd(s2) == {"short"}                      # A2-Zeilen haben NZD umgedreht
    assert t2.vorwaerts_signale(archiv_a2("2026-12-11", "2026-12-12T07:00Z"), tage, regel=ampel_a2.REGEL).empty


def test_unterschied_a2_minus_a1():
    f1, f2 = pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-25")
    tr = lambda werte: pd.DataFrame({"freitag": [f1, f2], "paar": ["USD/JPY", "EUR/USD"], "richtung": ["long", "long"],
                                     "brutto": werte, "netto": werte})
    u = t2.a2_unterschied(tr([1.0, 0.5]), tr([0.5, 0.5]))
    assert u["wochen"] == 2 and u["mittel_netto_pct"] == pytest.approx(0.25) and u["gleiche_paare_wochen"] == 2
    assert "p_einseitig" not in u                                             # Bootstrap erst ab 26 Wochen
    assert "p_einseitig" in t2.a2_unterschied(tr([1.0, 0.5]), tr([0.5, 0.5]), min_wochen=2)
