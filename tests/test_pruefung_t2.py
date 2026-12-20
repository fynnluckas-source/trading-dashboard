import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import faktoren as fk
import fundamental_seite as fs
import pruefung_t2 as t2

W = t2.W


def tabelle(long=(), short=(), keys=None):
    """Ränge: Währungen in `long` +1, in `short` -1, sonst 0, für die genannten Faktoren (Standard alle 11)."""
    keys = keys or fk.KEYS
    t = pd.DataFrame(0.0, index=pd.Index(W, name="waehrung"), columns=fk.KEYS)
    for w in long:
        t.loc[w, keys] = 1.0
    for w in short:
        t.loc[w, keys] = -1.0
    t["score"] = fk.score(t)
    return t


def kurse(von="2026-01-01", bis="2026-04-30", feiertage=()):
    idx = pd.bdate_range(von, bis).difference(pd.DatetimeIndex(feiertage))
    k = pd.DataFrame({"USD": 1.0, "GBP": 1.0, "JPY": 100.0, "CHF": 1.0, "AUD": 1.0, "NZD": 1.0, "CAD": 1.0}, index=idx)
    k.index.name = "datum"
    return k


def zinsen(**saetze):
    z = pd.DataFrame({w: 0.0 for w in W}, index=pd.date_range("2025-12-01", "2026-12-31", freq="D"))
    for w, s in saetze.items():
        z[w] = s
    return z


def test_top_auswahl_wie_seite():
    t = tabelle(long=["USD", "GBP"], short=["JPY", "CHF"])
    a = t2.auswahl(t)
    seite = fs.paare(fs.waehrungen(t))
    erwartet = [(p["paar"], p["richtung"]) for p in seite[:3] if p["richtung"] != "neutral"]
    assert a["T"] == erwartet
    assert len(a["T"]) == 3
    assert ("USD/JPY", "long") in a["K"] and ("GBP/JPY", "long") in a["K"]
    assert all(p not in a["K"] for p in a["E"])
    assert ("EUR/USD", "short") in a["E"]                  # EUR neutral gegen USD long = eher short


def test_ohne_klare_richtung_keine_paare():
    a = t2.auswahl(tabelle())
    assert a == {"T": [], "K": [], "E": []}


def test_nur_marktdaten_ignoriert_makro_stimmen():
    makro = [k for k in fk.KEYS if k not in t2.MARKT_KEYS]
    t = tabelle(long=["USD"], short=["JPY"], keys=makro)
    assert t2.auswahl(t)["T"][0] == ("USD/JPY", "long")
    assert t2.auswahl(t, t2.MARKT_KEYS) == {"T": [], "K": [], "E": []}


def test_paar_ohne_faktorwerte_faellt_aus_top():
    t = tabelle(short=["JPY"])                              # Reihenfolge der Seite: AUD/JPY, CAD/JPY, CHF/JPY (alle "eher long")
    t.loc["CAD", fk.KEYS] = np.nan
    a = t2.auswahl(t)
    assert a["T"] == [("AUD/JPY", "long"), ("CHF/JPY", "long")]   # CAD ohne Werte fällt weg, es rückt nichts nach


def test_handel_einstieg_ausstieg_und_kosten():
    k = kurse(feiertage=["2026-01-05"])                     # Montag nach dem Signal ist Feiertag
    k.loc["2026-02-02":, "JPY"] = 110.0                     # USD/JPY steigt um 10 %
    P = t2.paarkurse(k)
    sig = pd.DataFrame([(pd.Timestamp("2026-01-02"), "T", "USD/JPY", "long")], columns=["freitag", "gruppe", "paar", "richtung"])
    tr = t2.handel(sig, P, zinsen(USD=3.6), 4)
    r = tr.iloc[0]
    assert r.einstieg == pd.Timestamp("2026-01-06")         # erstes Fixing ab Montag
    assert r.ausstieg == pd.Timestamp("2026-02-02")         # erstes Fixing ab Montag + 28 Tage
    assert r.tage == 27
    assert r.kurs == pytest.approx(100 * np.log(1.1))
    assert r.zins == pytest.approx(3.6 * 27 / 360)          # USD gekauft, JPY verkauft
    assert r.kosten == pytest.approx(100 * (1.0 * 0.01 / 100.0 + 0.005 * 27 / 360))
    assert r.netto == pytest.approx(r.kurs + r.zins - r.kosten)


def test_handel_short_dreht_zins_und_kurs():
    k = kurse()
    k.loc["2026-01-12":, "GBP"] = 0.5                       # GBP verdoppelt sich gegen EUR
    P = t2.paarkurse(k)
    sig = pd.DataFrame([(pd.Timestamp("2026-01-02"), "K", "EUR/GBP", "short")], columns=["freitag", "gruppe", "paar", "richtung"])
    tr = t2.handel(sig, P, zinsen(EUR=2.0, GBP=5.0), 1, spread_faktor=2.0, aufschlag=0.015)
    r = tr.iloc[0]
    assert r.ausstieg == pd.Timestamp("2026-01-12")
    assert r.kurs == pytest.approx(100 * np.log(2))         # EUR/GBP fällt von 1 auf 0,5, short gewinnt
    assert r.zins == pytest.approx(3.0 * 7 / 360)           # GBP gekauft (5 %), EUR verkauft (2 %)
    assert r.kosten == pytest.approx(100 * (2 * 1.5 * 0.0001 / 1.0 + 0.015 * 7 / 360))


def test_offener_trade_fehlt():
    P = t2.paarkurse(kurse(bis="2026-01-20"))
    sig = pd.DataFrame([(pd.Timestamp("2026-01-02"), "T", "EUR/USD", "long")], columns=["freitag", "gruppe", "paar", "richtung"])
    assert t2.handel(sig, P, zinsen(), 4).empty
    assert len(t2.handel(sig, P, zinsen(), 1)) == 1


def test_wochen_ohne_paar_zaehlen_nicht():
    tr = pd.DataFrame({"freitag": pd.to_datetime(["2026-01-02", "2026-01-02", "2026-01-16"]), "gruppe": "T",
                       "brutto": [1.0, 3.0, -1.0], "netto": [0.5, 2.5, -1.5]})
    tage = pd.DatetimeIndex(pd.date_range("2026-01-02", periods=3, freq="7D"))
    s, _ = t2.gruppe(tr, tage, "T", "2026-01-01", "2026-12-31")
    assert s["wochen"] == 2 and s["wochen_ohne_paar"] == 1 and s["trades"] == 3
    assert s["mittel_netto_pct"] == pytest.approx((1.5 - 1.5) / 2)       # erst je Woche mitteln, dann über Wochen
    assert s["treffer_wochen"] == 0.5


def archiv(zeiten):
    """Faktor-Archiv mit einem Stand je Zeitpunkt: zuerst USD long gegen JPY, ab dem zweiten Stand GBP long gegen CHF."""
    zeilen = []
    for i, um in enumerate(zeiten):
        t = tabelle(long=["USD"], short=["JPY"]) if i == 0 else tabelle(long=["GBP"], short=["CHF"])
        for w in W:
            for k in fk.KEYS:
                zeilen.append({"signal_freitag": "2026-12-11", "aufgenommen_um": um, "regel": "A1-v1", "waehrung": w,
                               "faktor": k, "rang": str(t.loc[w, k])})
    return pd.DataFrame(zeilen)


def test_vorwaerts_kein_einstieg_vor_erfassung():
    tage = pd.bdate_range("2026-12-14", "2026-12-31")
    s = t2.vorwaerts_signale(archiv(["2026-12-14T15:00Z"]), tage)      # nach dem Montagsfixing (13:15 UTC) erfasst
    assert set(s["einstieg_ab"]) == {pd.Timestamp("2026-12-15")}
    assert s[s.gruppe == "T"]["paar"].tolist()[0] == "USD/JPY"


def test_vorwaerts_juengster_stand_vor_einstieg():
    tage = pd.bdate_range("2026-12-14", "2026-12-31")
    s = t2.vorwaerts_signale(archiv(["2026-12-12T07:00Z", "2026-12-14T09:00Z"]), tage)
    assert set(s["einstieg_ab"]) == {pd.Timestamp("2026-12-14")}
    assert s[s.gruppe == "T"]["paar"].tolist()[0] == "GBP/CHF"          # zweiter Stand lag vor dem Fixing
    s = t2.vorwaerts_signale(archiv(["2026-12-12T07:00Z", "2026-12-14T14:00Z"]), tage)
    assert s[s.gruppe == "T"]["paar"].tolist()[0] == "USD/JPY"          # zweiter Stand kam nach dem Fixing


def test_fixing_zeit_sommer_und_winter():
    assert t2.fixing_zeit("2026-12-14") == pd.Timestamp("2026-12-14 13:15", tz="UTC")
    assert t2.fixing_zeit("2026-07-13") == pd.Timestamp("2026-07-13 12:15", tz="UTC")


def test_spread_klassen():
    assert t2.spread_pips("EUR/USD") == 1.0 and t2.spread_pips("USD/JPY") == 1.0
    assert t2.spread_pips("EUR/JPY") == 1.5 and t2.spread_pips("USD/CHF") == 1.5
    assert t2.spread_pips("GBP/JPY") == 3.0 and t2.spread_pips("AUD/NZD") == 3.0
    eng_haupt = [p for p in fs.fx.PAARE if t2.spread_pips(p) < 3]
    assert len(eng_haupt) == 9 and len(fs.fx.PAARE) - len(eng_haupt) == 19


def test_variante_auswahl_staerkste_gegen_schwaechste():
    werte = {"USD": 5.0, "EUR": 4.0, "GBP": 3.0, "JPY": 0.0, "CHF": -1.0, "AUD": -2.0, "NZD": -3.0, "CAD": 2.0}
    a = t2.variante_auswahl(werte)
    # stark USD, EUR, GBP; schwach NZD, AUD, CHF; größte Abstände: USD-NZD 8, USD-AUD 7 und EUR-NZD 7 (Alphabet)
    assert a == [("NZD/USD", "short"), ("AUD/USD", "short"), ("EUR/NZD", "long")]


def test_variante_auswahl_gleichstand_und_luecken():
    werte = {w: 1.0 for w in W}
    a = t2.variante_auswahl(werte)                          # alle gleich: Abstand 0, Reihenfolge nur nach Alphabet
    assert len(a) == 3 and a == sorted(a)
    assert t2.variante_auswahl({"USD": 1.0, "EUR": 0.0, "GBP": -1.0}) == []   # zu wenige Werte


def test_variante_makro_mittelt_vier_raenge():
    t = tabelle(long=["USD"], keys=t2.MAKRO_KEYS[:2])
    assert t2.variante_werte(t, "makro")["USD"] == pytest.approx(0.5)


def test_fuer_seite_kurzfassung(tmp_path, monkeypatch):
    k = {"wochen": 10, "trades": 30, "mittel_brutto_pct": 0.2, "mittel_netto_pct": 0.1, "treffer_wochen": 0.6,
         "p_einseitig": 0.3, "spanne_pct": [0, 1]}
    e = {"seite": "keine Vorhersagekraft belegt", "zeitraum": ["2011-01-01", "2025-12-31"], "haupt": dict(k, bestanden=False),
         "neben": {"T_4w_unbenutzt_2009-2010": k, "T_4w_hohe_kosten": k},
         "vergleich": {"carry": {"name": "Carry (Leitzins)", "eigen": k, "ampel_besser": False,
                                 "ampel_minus_variante": {"mittel_netto_pct": -0.05, "p_holm": 1.0}}}}
    pfad = tmp_path / "t2.json"
    pfad.write_text(__import__("json").dumps(e), encoding="utf-8")
    monkeypatch.setattr(t2, "vorwaerts", lambda: {"signale": []})
    s = t2.fuer_seite(pfad)
    assert set(s["haupt"]) == set(t2.SEITE_FELDER)
    assert s["vergleich"] == [{"name": "Carry (Leitzins)", "eigen": {f: k[f] for f in t2.SEITE_FELDER},
                               "unterschied_pct": -0.05, "p_holm": 1.0, "ampel_besser": False}]
    assert s["vorwaerts"] == {"signale": []}


def test_ampel_besser_nur_nach_holm():
    # Grenzfall: unkorrigiert knapp signifikant (Untergrenze über 0), nach Holm über vier Vergleiche nicht mehr
    p = {"carry": 0.03, "momentum": 0.40, "makro": 0.50, "score": 0.60}
    holm = t2.ps.holm(p)
    assert holm["carry"] == pytest.approx(0.12)
    assert not t2.belegt_besser({"p_holm": holm["carry"], "untergrenze_pct": 0.01})
    assert t2.belegt_besser({"p_holm": 0.049, "untergrenze_pct": 0.01})
    assert not t2.belegt_besser({"p_holm": 0.05, "untergrenze_pct": 0.01})
