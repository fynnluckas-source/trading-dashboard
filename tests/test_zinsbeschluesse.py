import copy
import json
import numpy as np
import pandas as pd
import pytest
import zinsbeschluesse as z


def register():
    r = [x for x in z.lies() if x["id"].startswith(("ECB-", "BOJ-"))]
    for x in r:
        x["geprueft_utc"] = x["erfasst_utc"] = "2026-12-20T12:00:00Z"
    return r


def daten(tag="2026-12-18", eur=2.5, jpy=1.25):
    d = pd.DataFrame(1.0, index=pd.to_datetime([tag]), columns=z.fx.WAEHRUNGEN)
    d["EUR"], d["JPY"] = eur, jpy
    return d


def rows(t, d=None, r=None):
    return {x["waehrung"]: x for x in z.auswertung(t, daten() if d is None else d,
                                               register() if r is None else r)["waehrungen"]}


def test_vor_wirksamkeit_keine_neuen_datenwerte_oder_ampeln():
    d = daten()
    alt = d.copy(deep=True)
    a = rows("2026-12-20T13:00:00Z", d)
    assert a["EUR"]["status"] == a["JPY"]["status"] == "angekuendigt"
    assert a["EUR"]["datenwert"] == 2.5 and a["JPY"]["datenwert"] == 1.25
    assert a["EUR"]["beschluss"]["wert"] == 2.75
    pd.testing.assert_frame_equal(d, alt)


def test_japan_wirksamkeit_nach_ortsdatum():
    assert rows("2026-12-20T14:59:59Z")["JPY"]["status"] == "angekuendigt"
    assert rows("2026-12-20T15:00:00Z")["JPY"]["status"] == "daten_ausstehend"
    assert rows("2026-12-20T15:00:00Z")["EUR"]["status"] == "angekuendigt"


def test_ezb_wirksamkeit_und_daten_abgleich():
    assert rows("2026-12-22T22:59:59Z")["EUR"]["status"] == "angekuendigt"
    assert rows("2026-12-22T23:00:00Z")["EUR"]["status"] == "daten_ausstehend"
    assert rows("2026-12-23T12:00:00Z", daten("2026-12-23", 2.75, 1.5))["EUR"]["status"] == "abgeglichen"
    assert rows("2026-12-23T12:00:00Z", daten("2026-12-23"))["EUR"]["status"] == "pruefen"


def test_keine_rueckwirkend_erfundene_sichtung():
    assert rows("2026-12-19T13:00:00Z")["EUR"]["beschluss"] is None
    assert rows("2026-12-20T13:00:00Z")["USD"]["status"] == "nicht_geprueft"


def test_neuer_seitenbau_erneuert_nicht_die_pruefung():
    a = rows("2026-12-29T13:00:00Z")
    assert a["EUR"]["status"] == "pruefen"
    assert "Meldungspr\u00fcfung \u00e4lter als sieben Tage" in a["EUR"]["hinweise"]
    assert a["EUR"]["beschluss"]["geprueft_utc"] == "2026-12-20T12:00:00Z"


def test_neuer_geplanter_entscheid_warnung(monkeypatch):
    monkeypatch.setitem(z.kalender.TERMINE, "6E", ["2026-12-21"])
    a = rows("2026-12-21T13:00:00Z")
    assert any("Neuerer geplanter" in t for t in a["EUR"]["hinweise"])


def test_fehlende_und_zukuenftige_daten():
    d = daten("2026-12-24", 2.75, 1.5)
    assert rows("2026-12-20T13:00:00Z", d)["EUR"]["datenwert"] is None
    assert rows("2026-12-23T13:00:00Z", d)["EUR"]["status"] == "daten_ausstehend"


@pytest.mark.parametrize("aenderung", [{"quelle": "javascript:alert(1)"}, {"wert": float("inf")},
    {"wirksam_ab": "2026-12-01"}, {"erfasst_utc": "2026-12-01T12:00:00Z"},
    {"bekanntgabe_utc": "2026-12-16T12:00:00Z"}])
def test_ungueltiges_register_abgelehnt(tmp_path, aenderung):
    r = register()
    r[0].update(aenderung)
    p = tmp_path / "r.json"
    p.write_text(json.dumps(r), encoding="utf-8")
    with pytest.raises(ValueError):
        z.lies(p)


def test_doppelte_eintraege_abgelehnt(tmp_path):
    r = register()
    p = tmp_path / "r.json"
    p.write_text(json.dumps(r + [copy.deepcopy(r[0])]), encoding="utf-8")
    with pytest.raises(ValueError, match="Doppelter"):
        z.lies(p)


def test_anzeige_pruefstand_abdeckung_und_keine_falschen_prozentchancen():
    html = z.render("2026-12-20T13:00:00Z", daten(), register())
    assert "2,75 %" in html and "23.12.2026" in html
    assert "21.12.2026" in html and "1,50 %" in html
    satz = html.split("Beschlussprüfung hinterlegt: ")[1].split("Das bedeutet nicht")[0]
    assert all(w in satz for w in ("USD", "GBP", "CHF", "AUD", "NZD", "CAD")) and "EUR" not in satz and "JPY" not in satz
    assert "20.12.2026 13:00" in html  # tats\u00e4chliche Pr\u00fcfung in deutscher Zeit
    assert "Nicht eindeutig lesbare" in html
    assert "Bisherige Ampel" not in html


def test_defektes_register_ist_sichtbar(monkeypatch):
    def kaputt():
        raise ValueError("Format")
    monkeypatch.setattr(z, "lies", kaputt)
    assert "konnten nicht gepr\u00fcft werden" in z.render("2026-12-20T13:00:00Z", daten())


def test_kurzfassung_zugeklappt():
    text, warnung = z.kurzfassung("2026-12-20T13:00:00Z", daten(), register())
    assert text.startswith("2 von 8 Beschlüssen erfasst · es fehlt USD, GBP, CHF, AUD, NZD, CAD")
    assert "neuer Satz folgt bei EUR, JPY" in text and warnung == ""


def test_kurzfassung_warnt_bei_abweichung_und_altem_pruefstand():
    # Nach Wirksamkeit steht die Datenreihe noch auf dem alten Satz, der Prüfstand ist über sieben Tage alt
    _, warnung = z.kurzfassung("2026-12-29T13:00:00Z", daten("2026-12-28"), register())
    assert warnung == "Bitte prüfen: EUR, JPY"


def test_kurzfassung_ausgefallener_abruf_und_defektes_register(monkeypatch, tmp_path):
    import zins_update
    p = tmp_path / "s.json"
    p.write_text(json.dumps([{"waehrung": "EUR", "ok": False, "versuch_utc": "2026-12-20T12:00:00Z"}]), encoding="utf-8")
    monkeypatch.setattr(zins_update, "STATUS", p)
    r = register()
    monkeypatch.setattr(z, "lies", lambda: r)
    assert z.kurzfassung("2026-12-20T13:00:00Z", daten())[1] == "Bitte prüfen: EUR"
    assert "letzter belegter Beschluss angezeigt" in z.render("2026-12-20T13:00:00Z", daten())
    monkeypatch.setattr(z, "lies", lambda: 1 / 0)
    assert z.kurzfassung("2026-12-20T13:00:00Z", daten()) == ("", "Konnten nicht geprüft werden")


def test_ohne_beschluss_steht_wenigstens_der_letzte_datenwert(monkeypatch):
    erg = z.lage("2026-12-20T13:00:00Z", daten(), register())
    for w in erg["waehrungen"]:
        if w["waehrung"] == "GBP":
            w.update(beschluss=None, datenwert=4.0, datentag="2026-12-18")
    monkeypatch.setattr(z, "lage", lambda *a, **k: erg)
    assert "GBP (Datenreihe 4,00 % am 18.12.2026)" in z.render("2026-12-20T13:00:00Z")
