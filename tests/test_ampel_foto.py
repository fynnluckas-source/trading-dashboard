import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ampel_foto as af
import faktoren as fk
import vorwaerts_ampel as va

# Ampel: NZD und USD long, CAD und JPY short, der Rest neutral
STAERKE = {"USD": 1.0, "EUR": 0.0, "GBP": 0.0, "JPY": -1.0, "CHF": 0.0, "AUD": 0.0, "NZD": 1.0, "CAD": -1.0}


def fak_df(freitage=("2026-12-11",), aenderung=None):
    zeilen = []
    for f in freitage:
        for w, s in dict(STAERKE, **(aenderung or {})).items():
            z = {"freitag": pd.Timestamp(f), "waehrung": w, "score": s}
            z.update({k: s for k in fk.KEYS})
            zeilen.append(z)
    return pd.DataFrame(zeilen)


def test_foto_nur_samstag_bis_montag(tmp_path):
    pfad, fak = tmp_path / "f.csv", fak_df()
    assert af.aufnehmen(fak, "2026-12-11 18:00", pfad) == 0                 # Freitag selbst: noch nicht
    assert af.aufnehmen(fak, "2026-12-12 06:21", pfad) == 8                 # Samstag: eine Zeile je Währung
    log = af.lade(pfad)
    assert set(log["signal_freitag"]) == {"2026-12-11"} and set(log["aufgenommen_um"]) == {"2026-12-12T06:21Z"}
    assert set(log["regel"]) == {va.REGEL}
    a = log.set_index("waehrung")["ampel"]
    assert a["USD"] == "long" and a["NZD"] == "long" and a["JPY"] == "short" and a["EUR"] == "neutral"
    assert af.aufnehmen(fak, "2026-12-15 06:15", tmp_path / "b.csv") == 0   # Dienstag: zu spät, nichts nachtragen
    assert af.aufnehmen(fak, "2026-12-19 06:15", tmp_path / "c.csv") == 0   # Freitag 18.12. fehlt in den Faktoren


def test_zweites_foto_nur_wenn_die_seite_etwas_anderes_zeigt(tmp_path):
    pfad = tmp_path / "f.csv"
    assert af.aufnehmen(fak_df(), "2026-12-12 06:21", pfad) == 8
    assert af.aufnehmen(fak_df(), "2026-12-13 06:20", pfad) == 0            # Sonntag früh, gleiche Ampel
    vorher = af.lade(pfad)
    neu = fak_df(aenderung={"EUR": 1.0})                                     # Daten korrigiert: EUR jetzt long
    assert af.aufnehmen(neu, "2026-12-13 17:05", pfad) == 8
    log = af.lade(pfad)
    pd.testing.assert_frame_equal(vorher, log.iloc[:8].reset_index(drop=True))   # altes Foto unverändert
    assert af.aufnehmen(neu, "2026-12-14 06:15", pfad) == 0                 # Montag, wieder gleich wie das jüngste Foto
    j = af.fuer_journal(pfad)
    assert [x["um"] for x in j["2026-12-11"]] == ["2026-12-12T06:21Z", "2026-12-13T17:05Z"]
    assert j["2026-12-11"][0]["ampeln"]["EUR"] == "neutral" and j["2026-12-11"][1]["ampeln"]["EUR"] == "long"


def test_uhrzeit_in_utc(tmp_path):
    pfad = tmp_path / "f.csv"
    jetzt = pd.Timestamp("2026-12-12 08:00", tz="Europe/Berlin")             # 07:00 UTC
    assert af.aufnehmen(fak_df(), jetzt, pfad) == 8
    assert set(af.lade(pfad)["aufgenommen_um"]) == {"2026-12-12T07:00Z"}


def test_foto_passt_zum_vorwaertstest(tmp_path):
    """Foto und Vorwärtstest lesen dieselbe Ampel: jede Währung mit Signal im Vorwärtstest hat im Foto dieselbe Ampel."""
    fak = fak_df()
    af.aufnehmen(fak, "2026-12-12 06:21", tmp_path / "f.csv")
    foto = af.fuer_journal(tmp_path / "f.csv")["2026-12-11"][0]["ampeln"]
    sig = [x for x in va.signale(fak, "2026-12-11") if x[0] == "waehrung"]
    assert {x[1].split()[0]: x[1].split()[1] for x in sig} == {w: a for w, a in foto.items() if a != "neutral"}


def test_leere_datei(tmp_path):
    assert af.fuer_journal(tmp_path / "gibtsnicht.csv") == {}


def test_journal_abgleich_auf_der_seite_nutzt_das_foto():
    """Der Abgleich in seite_vorlage.html (JavaScript): Foto vor nachgerechnet, jüngstes Foto bis zum Einstiegstag."""
    import json
    import subprocess

    import pytest
    hier = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(hier, "seite_vorlage.html"), encoding="utf-8").read()
    a, b = html.index("// ---------- Ampel-Abgleich"), html.index("const ABGLEICH_TEXT")
    neutral = {w: "neutral" for w in STAERKE}
    J = {"ampeln": {"2026-12-04": dict(neutral, EUR="long", USD="short"),         # nur nachgerechnet
                    "2026-12-11": dict(neutral, EUR="short", USD="long")},       # nachgerechnet weicht vom Foto ab
         "fotos": {"2026-12-11": [{"um": "2026-12-12T06:21Z", "ampeln": dict(neutral, EUR="long", USD="short")},
                                  {"um": "2026-12-13T17:05Z", "ampeln": dict(neutral, EUR="neutral", USD="short")}]}}
    trades = [{"pair": "EUR/USD", "ls": "Long", "einstieg": "2026-12-08"},      # Woche ohne Foto
              {"pair": "EUR/USD", "ls": "Long", "einstieg": "2026-12-13"},      # Sonntag = Tag des 2. Fotos: ohne Uhrzeit zählt das jüngste
              {"pair": "EUR/USD", "ls": "Long", "einstieg": "2026-12-12"},      # Samstag: nur das erste Foto
              {"pair": "eur/usd", "ls": "Short", "einstieg": "2026-12-12"},
              {"pair": "EUR/XYZ", "ls": "Long", "einstieg": "2026-12-12"}]
    js = "const J=%s;%s;console.log(JSON.stringify(%s.map(abgleich)))" % (json.dumps(J), html[a:b], json.dumps(trades))
    try:
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        pytest.skip("Node nicht installiert")
    assert r.returncode == 0, r.stderr
    e = json.loads(r.stdout)
    assert e[0] == {"freitag": "2026-12-04", "a": "long", "b": "short", "foto": False, "art": "mit"}
    assert e[1]["foto"] and e[1]["a"] == "neutral" and e[1]["art"] == "mit"   # Einstiegstag = Tag des 2. Fotos: das jüngste zählt
    assert e[2] == {"freitag": "2026-12-11", "a": "long", "b": "short", "foto": True, "art": "mit"}   # nicht das nachgerechnete "gegen"
    assert e[3]["art"] == "gegen"
    assert e[4] is None
