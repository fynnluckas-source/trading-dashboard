import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import entwicklung as e

F = pd.Timestamp("2026-12-11")


def daten():
    return pd.DataFrame([dict(freitag=F, waehrung=w, **dict.fromkeys(e.fk.KEYS, 0.0))
                         for w in e.fs.W])


def archiv():
    return pd.DataFrame([dict(z, signal_freitag="2026-12-11", aufgenommen_um="2026-12-12T10:00Z",
                              regel=e.af.REGEL) for z in e.af.faktorstimmen(daten(), F)])


def fotos():
    return pd.DataFrame(columns=e.af.SPALTEN)


def test_archiv_vor_rueckrechnung():
    a = archiv()
    b = a.copy()
    b["aufgenommen_um"] = "2026-12-13T10:00Z"
    b.loc[b.faktor == "carry", "stimme"] = "long"
    c = a.copy()
    c["regel"] = "A2-v1"
    c["aufgenommen_um"] = "2026-12-14T10:00Z"
    log = pd.concat([b, a, c])
    s = e.freitag(F, daten(), log, fotos())
    assert s["USD"]["netto"] == 1
    assert e.freitag(F, daten(), log, fotos(), True)["USD"]["netto"] == 0
    assert e.freitag(F - pd.Timedelta(weeks=1), daten(), log, fotos()) == {}


def test_foto_ohne_passende_einzelstimmen():
    t = pd.DataFrame([dict(signal_freitag="2026-12-11", aufgenommen_um="2026-12-13T11:00Z",
                           regel=e.af.REGEL, waehrung="USD", long="3", short="1", neutral="7", netto="2")])
    s = e.freitag(F, daten(), archiv(), t)["USD"]
    assert s["netto"] == 2 and s["faktoren"] is None


def test_keine_ersatzwoche_oder_teilfotos():
    a = archiv()
    s = e.freitag(F, daten(), a[a.faktor != "carry"], fotos())
    assert not s
    s = e.freitag(F, daten(), a.iloc[:0], fotos())
    assert s["EUR"]["quelle"] == "nachgerechnet"
    assert e.vergleich(None, s["EUR"]) is None


def test_ursachen():
    a, b = archiv(), archiv()
    a["roh"] = b["roh"] = "2"
    a.loc[a.faktor == "carry", "stimme"] = "fehlt"
    b.loc[b.faktor == "carry", "stimme"] = "long"
    b.loc[b.faktor == "bip", "stimme"] = "short"
    b.loc[b.faktor == "arbeit", ["stimme", "roh"]] = ["long", "1"]
    def eur(log):
        return e.freitag(F, daten(), log, fotos())["EUR"]
    diff, gleich, details = e.vergleich(eur(a), eur(b))
    assert diff == 1 and gleich == 0
    assert all(x in str(details) for x in ["Abdeckung", "Rang verschoben", "Faktorwert geändert"])
    assert "COT-Regel" in e.anzeige(F, eur(b), {4: eur(a)})
    b["stimme"] = "fehlt"
    assert e.vergleich(eur(a), eur(b)) is None
