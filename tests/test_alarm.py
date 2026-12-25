"""Alarmregel: ein kurzer Ausfall bleibt still, überfällige Daten der Ampel nicht."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alarm


def w(k="cot", datum="2026-12-21", frist=6):
    return [{"waehrung": "JPY", "stand": {k: {"datum": datum, "frist": frist}}}]


@pytest.mark.parametrize("heute,rot", [("2026-12-25", False), ("2027-01-10", False), ("2027-01-11", True)])
def test_grenze_ist_frist_plus_puffer(heute, rot):
    assert bool(alarm.ueberfaellig(w(), heute)) is rot          # 6 + 14 = 20 Tage, ab Tag 21 Alarm


def test_leitzins_hat_mehr_puffer_wegen_bis_verzug():
    assert not alarm.ueberfaellig(w("carry", "2026-12-11", 7), "2027-01-08")
    assert "carry" in alarm.ueberfaellig(w("carry", "2026-12-11", 7), "2027-01-09")[0]


def test_momentum_endet_nach_regel_einen_monat_frueher():
    assert not alarm.ueberfaellig(w("momentum", "2026-11-25", 7), "2026-12-25")


def test_fehlender_wert_ist_immer_alarm_und_ohne_stand_kein_absturz():
    assert alarm.ueberfaellig(w(datum=None), "2026-12-25") == ["Ampel JPY cot: kein Eingangswert"]
    assert alarm.ueberfaellig([{"waehrung": "JPY"}], "2026-12-25") == []


def test_update_wird_nur_bei_echten_problemen_rot():
    """Quellenausfälle stehen in hinweise. Der Rückgabewert hängt nur an fehler."""
    text = open(os.path.join(os.path.dirname(alarm.__file__), "update.py"), encoding="utf-8").read()
    for stelle in ("COT {art}", "FX-Daten {teil}", "Quelle {q['quelle']}", "Umfeld-Reihe", "Makro-Reihe"):
        assert f'hinweise.append(f"{stelle}' in text
    for stelle in ("Faktoren konnten nicht", "Vorwärtstest Ampel fehlgeschlagen", "Ampel-Foto fehlgeschlagen", "Faktor-Archiv fehlgeschlagen"):
        assert f'fehler.append(f"{stelle}' in text
    assert "fehler.extend(alarm.ueberfaellig(" in text and "if fehler:" in text
