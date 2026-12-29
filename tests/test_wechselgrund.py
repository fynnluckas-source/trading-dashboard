import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wechselgrund as wg


def zeilen(k, werte):
    """Faktorzeilen aus Rohwerten mit den dazu passenden Stimmen."""
    roh = {w: (v,) if not isinstance(v, tuple) else v for w, v in zip(wg.fk.WAEHRUNGEN, werte)}
    r = wg.raenge(k, roh)
    felder = ("roh_3m", "roh_12m") if k == "momentum" else ("roh",)
    return {w: dict(stimme=wg.stimme(r[w]), **dict(zip(felder, map(str, v)))) for w, v in roh.items()}


ALT = [4, 8, 7, 6, 5, 3, 2, 1]             # USD auf Platz 5


def test_nur_der_eigene_wert():
    z = wg.zerlege("carry", "USD", zeilen("carry", ALT), zeilen("carry", [9, *ALT[1:]]))
    assert (z["eigen"], z["andere"], z["platz"]) == (True, False, ("5", "1"))
    text = wg.text("carry", "USD", z)
    assert "Grund: eigener Wert. Leitzins 4 → 9 %" in text


def test_nur_andere_waehrungen():
    z = wg.zerlege("carry", "USD", zeilen("carry", ALT), zeilen("carry", [4, 1, 2, 6, 5, 3, 2.5, 1.5]))
    assert z["andere"] and not z["eigen"] and z["gleich"] and z["vorbei"] == ["EUR", "GBP"]
    assert "andere Währungen (EUR, GBP). Der eigene Wert blieb gleich" in wg.text("carry", "USD", z)


def test_erst_zusammen_und_jedes_fuer_sich():
    zusammen = wg.zerlege("carry", "USD", zeilen("carry", ALT), zeilen("carry", [5.5, 8, 7, 5.2, 5, 3, 2, 1]))
    assert (zusammen["eigen"], zusammen["andere"], zusammen["platz"]) == (False, False, ("5", "3"))
    assert "erst zusammen" in wg.text("carry", "USD", zusammen)
    beide = wg.zerlege("carry", "USD", zeilen("carry", ALT), zeilen("carry", [9, 1.1, 1.2, 1.3, 1.4, 3, 2, 1]))
    assert beide["eigen"] and beide["andere"] and "jedes für sich" in wg.text("carry", "USD", beide)


def test_gleichstand_durch_rechenrest():
    alt, neu = zeilen("zinsrichtung", ALT), zeilen("zinsrichtung", [6, 8, 7, 6, 5, 3, 2, 1])
    assert neu["USD"]["stimme"] == "neutral"
    neu["USD"]["stimme"] = "long"             # so stünde es bei einem Rest hinter der letzten Stelle
    z = wg.zerlege("zinsrichtung", "USD", alt, neu)
    assert z["gleichstand"] == ["JPY"] and "Rechenrest" in wg.text("zinsrichtung", "USD", z)


def test_unpassende_oder_fehlende_werte_nennen_keinen_grund():
    alt, neu = zeilen("carry", ALT), zeilen("carry", [9, *ALT[1:]])
    neu["USD"]["stimme"] = "short"
    assert wg.zerlege("carry", "USD", alt, neu) is None and "nicht berechenbar" in wg.text("carry", "USD", None)
    assert wg.zerlege("carry", "USD", alt, {k: v for k, v in neu.items() if k != "CAD"}) is None
    leer = zeilen("carry", ALT)
    leer["CAD"].update(roh="", stimme="fehlt")
    assert wg.werte("carry", leer)["CAD"][0] != wg.werte("carry", leer)["CAD"][0]


def test_momentum_rechnet_mit_beiden_fenstern():
    alt = zeilen("momentum", [(x, x) for x in ALT])
    neu = zeilen("momentum", [(9, 9), *[(x, x) for x in ALT[1:]]])
    z = wg.zerlege("momentum", "USD", alt, neu)
    assert z["platz"] == ("5", "1") and "3 Monate +4 → +9 %, 12 Monate +4 → +9 %" in wg.text("momentum", "USD", z)


@pytest.mark.parametrize("eingang,erwartet", [
    ((("2026-10-31", 4.1), ("2026-11-30", 4.0)), "Neue Zahl 4 % für November 2026, vorher 4,1 % für Oktober 2026"),
    ((("2026-11-30", 4.1), ("2026-11-30", 4.0)), "Zahlen nachträglich geändert, weiter November 2026"),
    (None, "Faktorwert 4 → 9")])
def test_neue_meldung_und_revision(eingang, erwartet):
    z = wg.zerlege("arbeit", "USD", zeilen("arbeit", ALT), zeilen("arbeit", [9, *ALT[1:]]))
    assert erwartet in wg.text("arbeit", "USD", z, eingang)


def test_zeitraum_und_zahlen():
    assert wg.zeitraum("arbeit", "GBP", "2026-08-31") == "Juli bis September 2026"
    assert wg.zeitraum("bip", "USD", "2026-09-30") == "3. Quartal 2026"
    assert [wg.zahl(x) for x in (0.0, -0.001, 2.5, -1.25)] == ["0", "0", "2,5", "−1,25"]
