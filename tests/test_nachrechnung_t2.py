"""Nachrechnung T2: gespeichertes Ergebnis reproduzierbar, Fingerabdruck unabhängig vom Betriebssystem."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nachrechnung_t2 as n


def test_protokollrechnung_trifft_das_gespeicherte_ergebnis():
    e = json.loads(n.PFAD.read_text(encoding="utf-8"))
    original = json.loads(n.t2.PFAD.read_text(encoding="utf-8"))["haupt"]
    assert e["protokoll"] == e["gespeichert"] == {k: original[k] for k in n.FELDER}
    assert e["korrigiert"]["mittel_netto_pct"] != e["protokoll"]["mittel_netto_pct"]
    assert e["korrigiert"]["untergrenze_pct"] < 0               # auch so nicht bestanden


def test_fingerabdruck_ignoriert_zeilenenden(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"x\r\ny\r\n")
    b.write_bytes(b"x\ny\n")
    assert n.fingerabdruck(a) == n.fingerabdruck(b)
