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


def test_faktorstimmen_archiv(tmp_path):
    pfad, fak = tmp_path / "a.csv", fak_df()
    for k in fk.KEYS:
        fak[k + "_roh"] = fak[k] * 2
    fak["momentum_3m"], fak["momentum_12m"] = 0.03, 0.12
    fak.loc[fak["waehrung"] == "NZD", ["cot", "cot_roh"]] = float("nan")
    assert af.archivieren(fak, "2026-12-11 18:00", pfad, code="abc") == 0          # Freitag selbst: noch nicht
    assert af.archivieren(fak, "2026-12-15 06:00", pfad, code="abc") == 0          # Dienstag: nichts nachtragen
    assert af.archivieren(fak, "2026-12-12 06:21", pfad, code="abc") == 8 * len(fk.KEYS)
    log = af.lade_faktoren(pfad).set_index(["waehrung", "faktor"])
    assert set(log["regel"]) == {va.REGEL} and set(log["code_stand"]) == {"abc"}
    assert set(log["aufgenommen_um"]) == {"2026-12-12T06:21Z"}
    assert (log.loc[("USD", "carry"), "stimme"], log.loc[("USD", "carry"), "rang"], log.loc[("USD", "carry"), "roh"]) == ("long", "1", "2")
    assert log.loc[("JPY", "carry"), "stimme"] == "short" and log.loc[("EUR", "carry"), "stimme"] == "neutral"
    assert log.loc[("NZD", "cot"), "stimme"] == "fehlt" and log.loc[("NZD", "cot"), "roh"] == ""
    assert log.loc[("USD", "momentum"), "roh_3m"] == "0.03" and log.loc[("USD", "carry"), "roh_3m"] == ""


def test_faktor_archiv_nur_bei_aenderung_und_nie_ueberschreiben(tmp_path):
    pfad, fak = tmp_path / "a.csv", fak_df()
    fak["carry_roh"] = 1.0
    assert af.archivieren(fak, "2026-12-12 06:21", pfad, code="abc") == 88
    assert af.archivieren(fak, "2026-12-13 06:20", pfad, code="neuer-code") == 0   # nur anderer Code: kein neuer Stand
    vorher = af.lade_faktoren(pfad)
    fak.loc[fak["waehrung"] == "EUR", "carry_roh"] = 1.25                          # Rohwert korrigiert, Stimme gleich
    assert af.archivieren(fak, "2026-12-13 17:05", pfad, code="abc") == 88
    log = af.lade_faktoren(pfad)
    pd.testing.assert_frame_equal(vorher, log.iloc[:88].reset_index(drop=True))
    assert af.archivieren(fak, "2026-12-14 06:15", pfad, code="abc") == 0
    assert len(log) == 176


def test_code_stand_online(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "0123456789abcdef0123")
    assert af.code_stand() == "0123456789ab"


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
    """Der Abgleich in seite_vorlage.html (JavaScript): Zeitgrenzen, Ersatzwerte und Richtung."""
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
    for foto in J["fotos"]["2026-12-11"]:
        foto["regel"] = "A1-v1"
        foto["stabil"] = {"EUR": "stabil", "USD": "knapp"}
    J["fotos"]["2026-12-11"].append(dict(J["fotos"]["2026-12-11"][0], regel="A2-v1", um="2026-12-13T17:08Z"))
    def trade(zeit, **kw):
        return dict({"pair": "EUR/USD", "ls": "Long", "einstieg": "2026-12-14",
                     "vor": "Plan\nEntscheidung UTC: " + zeit}, **kw)
    trades = [trade("", einstieg="2026-12-08"), trade("2026-12-13T16:30:00.000Z"),
              trade("2026-12-13T17:10:00.000Z"), trade("2026-12-13T16:30:00.000Z", ls="Short"),
              trade("2026-12-12T06:20:59.999Z"), trade("2026-12-12T06:21:30.000Z"),
              trade("2026-12-13T17:05:01.000Z"), trade(""), trade("ohne Uhrzeit"),
              trade("2026-12-13T16:30:00.000Z", pair="EUR/XYZ"),
              trade("2026-12-13T16:30:00.000Z", einstieg="2026-12-12"),
              trade("2026-12-13T16:30:00.000Z", ls=""), trade("2026-12-13T16:30:00.000Z", vor=""),
              trade("2026-12-13T16:30:00.000Z\nEntscheidung UTC: 2026-12-13T17:10:00.000Z"),
              trade("2026-12-26T16:30:00.000Z", einstieg="")]
    js = "Date.now=()=>Date.parse('2026-12-30T00:00Z');const J=%s;%s;console.log(JSON.stringify(%s.map(abgleich)))" % (
        json.dumps(J), html[a:b], json.dumps(trades))
    try:
        r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    except FileNotFoundError:
        pytest.skip("Node nicht installiert")
    assert r.returncode == 0, r.stderr
    e = json.loads(r.stdout)
    assert e[0]["freitag"] == "2026-12-04" and not e[0]["foto"] and e[0]["art"] == "mit"
    assert e[1]["foto"] and e[1]["a"] == "long" and e[1]["klar"] and e[1]["art"] == "mit"
    assert e[2]["a"] == "neutral" and not e[2]["klar"] and e[2]["art"] == "mit"
    assert e[2]["stabil"] == ["stabil", "knapp"]
    assert e[3]["art"] == "gegen"
    assert all(x is None for x in e[4:])


def test_stabilitaet_aus_foto():
    from types import SimpleNamespace
    for lang in range(12):
        for kurz in range(12-lang):
            stimmen = [1]*lang + [-1]*kurz + [0]*(11-lang-kurz)
            s = af.fs.stimmung(pd.Series(dict(zip(fk.KEYS, stimmen))))
            z = SimpleNamespace(long=lang, short=kurz, neutral=11-lang-kurz,
                                netto=str(lang-kurz), ampel=s["ampel"])
            assert af.journal_stabilitaet(z) == af.fs.stabilitaet(s)["urteil"]
    z = SimpleNamespace(long=1, short=0, neutral=0, netto="1", ampel="neutral")
    assert af.journal_stabilitaet(z) == "Teiltest"
    z.long = 0
    assert af.journal_stabilitaet(z) is None
