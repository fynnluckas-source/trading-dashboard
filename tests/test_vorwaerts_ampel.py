import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import faktoren as fk
import vorwaerts_ampel as va
import wochenbericht as wb

# Ampel: NZD und USD long, CAD und JPY short, der Rest neutral
STAERKE = {"USD": 1.0, "EUR": 0.0, "GBP": 0.0, "JPY": -1.0, "CHF": 0.0, "AUD": 0.0, "NZD": 1.0, "CAD": -1.0}


def fak_df(freitage=("2026-12-11",)):
    zeilen = []
    for f in freitage:
        for w, s in STAERKE.items():
            z = {"freitag": pd.Timestamp(f), "waehrung": w, "score": s}
            z.update({k: s for k in fk.KEYS})
            zeilen.append(z)
    return pd.DataFrame(zeilen)


def kurse_df(bis="2027-01-20", ohne=()):
    """EZB-Kurse (je 1 Euro), jeden Werktag 0,1 % mehr NZD je Euro, sonst konstant. `ohne`: Tage ohne Fixing (Feiertage)."""
    tage = pd.bdate_range("2026-12-01", bis).difference(pd.DatetimeIndex(list(ohne)))
    n = np.arange(len(tage))
    return pd.DataFrame({"USD": 1.10, "GBP": 0.85, "JPY": 170.0, "CHF": 0.93, "AUD": 1.65, "NZD": 2.0 * 1.001 ** n, "CAD": 1.55},
                        index=pd.DatetimeIndex(tage, name="datum"))


def test_signale_klare_paare_und_ampel_gegen_usd():
    s = {x[1]: x for x in va.signale(fak_df(), "2026-12-11")}
    assert ("paar", "NZD/CAD long", "NZD/CAD", "long") in s.values()
    assert s["USD/JPY long"][3] == "long" and s["USD/CAD long"][3] == "long"
    assert "NZD/JPY long" in s and not any(x[2] == "NZD/USD" and x[0] == "paar" for x in s.values())   # beide long: kein klares Paar
    assert s["JPY short"] == ("waehrung", "JPY short", "USD/JPY", "long")            # JPY short = USD/JPY long
    assert s["NZD long"] == ("waehrung", "NZD long", "NZD/USD", "long")
    assert s["USD long"] == ("waehrung", "USD long", va.KORB, "long")
    assert "EUR long" not in s and "EUR short" not in s                                # neutral: kein Signal
    assert not any(x[0] == "paar" and "EUR" in x[2] for x in s.values())               # "eher"-Paare nicht im Test


def test_erfassen_nur_samstag_bis_montag_und_nur_einmal(tmp_path):
    pfad, fak = tmp_path / "log.csv", fak_df()
    assert va.erfassen(fak, "2026-12-11", pfad) == 0                  # Freitag selbst: noch nicht
    n = va.erfassen(fak, "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))                           # Samstag
    assert n > 0
    log = va.lade_log(pfad)
    assert set(log["signal_freitag"]) == {"2026-12-11"} and set(log["erfasst_am"]) == {"2026-12-12"}
    assert set(log["einstieg_soll"]) == {"2026-12-14"} and set(log["regel"]) == {va.REGEL}
    assert va.erfassen(fak, "2026-12-13", pfad) == 0                  # Sonntag: schon erfasst
    assert va.erfassen(fak, "2026-12-14", tmp_path / "b.csv") == n     # Montag geht noch
    assert va.erfassen(fak, "2026-12-15", tmp_path / "c.csv") == 0     # Dienstag: zu spät, nichts nachtragen
    assert va.erfassen(fak, "2026-12-19", tmp_path / "d.csv") == 0     # Freitag 18.12. fehlt in den Faktoren


def test_auswerten_einstieg_ausstieg_prozent_und_pips(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    k = kurse_df(ohne=["2026-12-14"])                                  # Montag ohne Fixing: Einstieg am Dienstag
    assert va.auswerten(k[k.index <= "2026-12-18"], pfad) > 0          # nur Einstieg, noch kein Ausstieg
    z = va.lade_log(pfad).set_index("signal").loc["NZD/CAD long"]
    assert z["einstieg_datum"] == "2026-12-15" and z["pct_1w"] == ""
    va.auswerten(k, pfad)
    z = va.lade_log(pfad).set_index("signal").loc["NZD/CAD long"]
    start = 1.55 / (2.0 * 1.001 ** 9)                                  # 15.12. ist der 10. Werktag ab 01.12. ohne den 14.12.
    assert abs(float(z["einstieg_kurs"]) - start) < 1e-6
    assert z["aus_datum_1w"] == "2026-12-21" and z["aus_datum_4w"] == "2027-01-11"
    ende = 1.55 / (2.0 * 1.001 ** 13)
    assert abs(float(z["pct_1w"]) - (ende / start - 1) * 100) < 1e-3   # NZD wird schwächer: NZD/CAD long verliert
    assert float(z["pct_1w"]) < 0
    assert abs(float(z["pips_1w"]) - (ende - start) / 0.0001) < 0.1
    usd = va.lade_log(pfad).set_index("signal").loc["USD long"]
    assert usd["paar"] == va.KORB and usd["pips_1w"] == "" and usd["pct_1w"] != ""
    jpy = va.lade_log(pfad).set_index("signal").loc["JPY short"]
    assert float(jpy["pct_1w"]) == 0 and float(jpy["einstieg_kurs"]) == round(170 / 1.10, 6)


def test_auswerten_aendert_keine_signale(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    vorher = va.lade_log(pfad)[["signal_freitag", "erfasst_am", "signal", "paar", "richtung"]].copy()
    va.auswerten(kurse_df(), pfad)
    nachher = va.lade_log(pfad)
    pd.testing.assert_frame_equal(vorher, nachher[vorher.columns])
    assert va.auswerten(kurse_df(), pfad) == 0                         # zweiter Lauf: nichts Neues


def test_zufall_p():
    assert va.zufall_p([1.0] * 7, 1) is None                           # unter 8 Wochen kein Test
    gut = va.zufall_p([1.0, 0.8, 1.2, 0.9, 1.1, 1.0, 0.7, 1.3, 0.9, 1.0], 1)
    assert gut < 0.01
    mittel = va.zufall_p([1.0, -1.0] * 6, 1)
    assert mittel > 0.3
    assert va.zufall_p([0.5, -0.2] * 6, 4) == va.zufall_p([0.5, -0.2] * 6, 4)   # gleicher Seed, gleiches Ergebnis


def test_zusammenfassung_stichtage_zaehlen_nur_abgeschlossenes(tmp_path):
    pfad = tmp_path / "log.csv"
    fak = fak_df(["2026-12-11", "2026-12-18"])
    va.erfassen(fak, "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    va.erfassen(fak, "2026-12-19", pfad, jetzt=pd.Timestamp("2026-12-19T06:00Z"))
    va.auswerten(kurse_df(bis="2026-12-29"), pfad)
    z = va.zusammenfassung("2026-12-29", pfad)
    assert z["beginn"] == "2026-12-11" and z["diese_woche"]["freitag"] == "2026-12-18"
    assert [s["name"] for s in z["stichtage"]] == ["laufend", "3 Monate", "6 Monate", "9 Monate", "12 Monate"]
    assert z["stichtage"][1]["datum"] == "2027-03-11" and not z["stichtage"][1]["erreicht"]
    k1 = z["stichtage"][0]["paar"]["1"]
    assert k1["wochen"] == 2 and k1["p"] is None                       # Ausstiege 21.12. und 28.12.
    assert z["stichtage"][0]["paar"]["4"]["signale"] == 0              # 4 Wochen noch nicht vorbei
    w = z["diese_woche"]["signale"][0]
    assert w["4w"] is None and w["4w_ab"] == "2027-01-18"


def test_zusammenfassung_ohne_daten(tmp_path):
    z = va.zusammenfassung("2026-12-10", tmp_path / "leer.csv")
    assert z["beginn"] is None and z["naechste_erfassung"] == "2026-12-12"
    assert va.zusammenfassung("2026-12-12", tmp_path / "leer.csv")["naechste_erfassung"] == "2026-12-12"                 # Samstag, noch nicht erfasst: heute
    assert va.zusammenfassung("2026-12-15", tmp_path / "leer.csv")["naechste_erfassung"] == "2026-12-19"


def test_wochenbericht_abschnitt(tmp_path):
    zeilen = []
    wb.vorwaertstest(zeilen.append, pd.Timestamp("2026-12-10"), va.zusammenfassung("2026-12-10", tmp_path / "leer.csv"))
    assert "Die ersten Signale werden am 12.12.2026 festgehalten." in "\n".join(zeilen)
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    va.auswerten(kurse_df(), pfad)
    zeilen = []
    wb.vorwaertstest(zeilen.append, pd.Timestamp("2026-12-22"), va.zusammenfassung("2026-12-22", pfad))
    t = "\n".join(zeilen)
    assert "**Signale vom Freitag 11.12.2026**" in t and "NZD/CAD long" in t
    assert "| NZD/CAD long | 1 Wo. | 14.12.2026 zu" in t
    assert "| JPY short (USD/JPY long) | 1 Wo. |" in t
    assert "| heute | klare Paare |" in t and "| 3 Monate (11.03.2027) | noch nicht erreicht |" in t


def test_erfasst_um_mit_uhrzeit(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12 06:21", tz="UTC"))
    assert set(va.lade_log(pfad)["erfasst_um"]) == {"2026-12-12T06:21Z"}


def test_alte_datei_ohne_erfasst_um_wird_gelesen(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    alt = pd.read_csv(pfad, dtype=str, keep_default_na=False).drop(columns=["erfasst_um"])
    alt.to_csv(pfad, index=False)
    log = va.lade_log(pfad)
    assert list(log.columns) == va.SPALTEN and set(log["erfasst_um"]) == {""}


def test_kennzahlen_auf_wochenbasis_wie_der_zufallstest():
    """Woche 1: drei Signale +1, +1, -4 (Ø -0,667), Woche 2: ein Signal +0,5. Je Signal wäre Treffer 75 %, Ø -0,375."""
    zeilen = []
    for f, werte in (("2026-12-11", [1.0, 1.0, -4.0]), ("2026-12-18", [0.5])):
        for i, x in enumerate(werte):
            z = {s: "" for s in va.SPALTEN}
            z.update({"signal_freitag": f, "art": "paar", "signal": f"S{i}", "pct_1w": str(x), "aus_datum_1w": "2027-01-04",
                      "pips_1w": str(10 * x)})
            zeilen.append(z)
    k = va.kennzahlen(pd.DataFrame(zeilen), "paar", 1)
    assert k["signale"] == 4 and k["wochen"] == 2
    assert k["trefferquote"] == 50.0                                    # eine von zwei Wochen im Plus
    assert abs(k["mittel_pct"] - round((-2 / 3 + 0.5) / 2, 3)) < 1e-9
    assert abs(k["summe_pct"] - round(-2 / 3 + 0.5, 2)) < 1e-9
    assert abs(k["mittel_pips"] - round((-20 / 3 + 5) / 2, 1)) < 1e-9

def test_grenze_berlin_sommer_winter_und_fehlende_uhrzeit():
    for montag, vor, grenze in [
        ("2026-12-14", "12:59", "13:00"),
        ("2026-07-13", "11:59", "12:00"),
    ]:
        row = dict(einstieg_soll=montag, erfasst_am=montag)
        for zeit, tage in [(montag+"T"+vor+"Z", 0), (montag+"T"+grenze+"Z", 1),
                           ("", 1), ("kaputt", 1), (montag+"T08:00", 1)]:
            ab, hinweis = va.einstiegsfenster(dict(row, erfasst_um=zeit))
            assert ab == pd.Timestamp(montag) + pd.Timedelta(days=tage)
            assert bool(hinweis) == bool(tage)


def test_spaeter_montag_und_kursluecke(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-14", pfad, jetzt=pd.Timestamp("2026-12-14T16:30Z"))
    k = kurse_df(ohne=["2026-12-15"])
    assert va.auswerten(k.loc[:"2026-12-14"], pfad) == 0
    va.auswerten(k, pfad)
    for x in va.zusammenfassung("2027-01-20", pfad)["diese_woche"]["signale"]:
        assert x["einstieg_soll"] == "2026-12-14" and x["einstieg_ab"] == "2026-12-15"
        assert x["einstieg_datum"] == "2026-12-16" and "Spät" in x["zeit_hinweis"]
        assert x["1w"]["tage"] == 5 and x["4w"]["tage"] == 26


def test_keine_nullrendite_bei_verpasstem_horizont(tmp_path):
    pfad = tmp_path / "log.csv"
    va.erfassen(fak_df(), "2026-12-12", pfad, jetzt=pd.Timestamp("2026-12-12T06:00Z"))
    va.auswerten(kurse_df().loc["2026-12-21":], pfad)
    z = va.zusammenfassung("2027-01-20", pfad)
    x = z["diese_woche"]["signale"][0]
    assert x["1w"] is None and x["1w_ab"] is None
    assert z["stichtage"][0]["paar"]["1"]["wochen"] == 0
    assert x["2w"]["tage"] == 7
