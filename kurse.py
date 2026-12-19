r"""Tageskurse der 8 Märkte, gespeichert in daten/kurse_tag.csv.

Währungen: Kassakurse der US-Notenbank (FRED, ohne Rollsprünge wie bei Futures), so gedreht, dass
"Kurs steigt" immer "Währung wird stärker gegen den US-Dollar" heißt (wie bei den Futures 6E, 6J, ...).
DX: Yahoo-Index DX-Y.NYB (ein Index, kein Future, deshalb ohne Rollsprünge).

Start:  .venv/Scripts/python.exe kurse.py          (lädt neu und speichert)
"""
import io
import sys
import warnings
from pathlib import Path

import pandas as pd
import fred_daten

import config

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "kurse_tag.csv"
# Reihen, die "Fremdwährung je US-Dollar" liefern, werden umgedreht (1/x)
UMDREHEN = {"DEXSZUS", "DEXJPUS", "DEXCAUS"}
START = "1999-01-01"


def fred(serie):
    d = pd.read_csv(io.StringIO(fred_daten.text(serie)))
    s = pd.to_numeric(d.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(d.iloc[:, 0])
    s = s.dropna()
    if (s <= 0).any():
        raise RuntimeError(f"FRED {serie}: Kurs kleiner oder gleich 0")
    return 1 / s if serie in UMDREHEN else s


def yahoo(symbol):
    import yfinance as yf
    warnings.filterwarnings("ignore")
    d = yf.download(symbol, start=START, interval="1d", progress=False, auto_adjust=False)
    s = d["Close"].squeeze().dropna()
    s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
    return s


def ausreisser_entfernen(s, grenze=0.3):
    """Entfernt einzelne Tageswerte, die um mehr als 'grenze' (log) vom Median der Umgebung abweichen (z. B. Faktor-10-Fehler)."""
    import numpy as np
    log = np.log(s)
    med = log.rolling(11, center=True, min_periods=3).median()
    return s[(log - med).abs() < grenze]


def lade(neu=False, fehler=None):
    """Gibt die Tageskurse zurück (aus der Datei, oder neu geladen und gespeichert)."""
    if PFAD.exists() and not neu:
        return pd.read_csv(PFAD, index_col=0, parse_dates=True)
    alt = lade() if PFAD.exists() else None
    reihen = {}
    for m, c in config.MAERKTE.items():
        bisher = alt[m].dropna() if alt is not None and m in alt else pd.Series(dtype=float)
        try:
            s = yahoo(c["yahoo"]) if c["fred"] is None else fred(c["fred"])
            s = ausreisser_entfernen(s[s.index >= START]).dropna()
            if s.empty or (not bisher.empty and s.index.max() < bisher.index.max()):
                raise ValueError("Leere oder ältere Kursreihe")
            reihen[m] = s.combine_first(bisher) if not bisher.empty else s
        except Exception as exc:
            if fehler is None or bisher.empty:
                raise
            fehler.append(f"{m} bis {bisher.index.max().date()}: {exc}")
            reihen[m] = bisher
    df = pd.DataFrame(reihen).sort_index()
    DATEN.mkdir(exist_ok=True)
    df.to_csv(PFAD, float_format="%.6g")
    return df


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    df = lade(neu=True)
    print(f"Kurse gespeichert: {PFAD}")
    for m in df:
        s = df[m].dropna()
        print(f"{m}: {len(s)} Tage, {s.index[0].date()} bis {s.index[-1].date()}, letzter Kurs {s.iloc[-1]:.5g}")


# ---------------------------------------------------------------------------------------------
# Zweite Quelle: Futures (Yahoo), bereinigt um Kontraktwechsel. Seasonax und TradingView laufen auf Futures-Schlusskursen.
# ---------------------------------------------------------------------------------------------
PFAD_FUTURE = DATEN / "kurse_future_tag.csv"
WECHSEL_MONATE = (3, 6, 9, 12)      # CME-Währungsfutures laufen im März, Juni, September, Dezember aus
WECHSEL_TAGE = (5, 22)              # Wechselzeit: Tag 5 bis 22 dieser Monate (Verfall am dritten Mittwoch, Umzug des Handels davor)
WECHSEL_SCHWELLE = 0.003            # Sprung im Verhältnis Future/Kassa ab 0,3 % gilt als Kontraktwechsel
FEHLER_SCHWELLE = 0.03              # Tagesabweichung ab 3 % gegen die Kassa ist ein Datenfehler


def future_bereinigen(fut, kassa):
    """Macht aus der Yahoo-Reihe (zusammengesetzt aus Kontrakten) eine durchgehende Reihe ohne Kontraktwechsel-Sprünge.

    Am Wechseltag (größte Abweichung zur Kassa in der Wechselzeit, wenn sie über der Schwelle liegt) und bei groben Datenfehlern
    wird die Tagesbewegung des Futures durch die Tagesbewegung der Kassa ersetzt. Alle anderen Tage bleiben Future-Schlusskurse.
    Gibt eine Reihe zurück, deren absolute Höhe nicht dem echten Future-Preis entspricht (nur Verhältnisse zählen)."""
    import numpy as np
    f = fut.dropna()
    s = kassa.dropna().reindex(f.index).ffill()
    rf = np.log(f).diff()
    rs = np.log(s).diff()
    d = (rf - rs).dropna()
    ersetzen = d.abs() > FEHLER_SCHWELLE
    in_wechsel = d.index.month.isin(WECHSEL_MONATE) & (d.index.day >= WECHSEL_TAGE[0]) & (d.index.day <= WECHSEL_TAGE[1])
    kandidaten = d[in_wechsel]
    for _, gruppe in kandidaten.groupby([kandidaten.index.year, kandidaten.index.month]):
        tag = gruppe.abs().idxmax()
        if abs(gruppe[tag]) > WECHSEL_SCHWELLE:
            ersetzen.loc[tag] = True
    r = rf.copy()
    r.loc[ersetzen[ersetzen].index] = rs.loc[ersetzen[ersetzen].index]
    r = r.fillna(0.0)
    return np.exp(r.cumsum()) * f.iloc[0], int(ersetzen.sum())


def lade_future(neu=False):
    """Bereinigte Future-Tageskurse der 7 Währungen (DX hat keinen eigenen Future in dieser Quelle)."""
    if PFAD_FUTURE.exists() and not neu:
        return pd.read_csv(PFAD_FUTURE, index_col=0, parse_dates=True)
    kassa = lade()
    reihen = {}
    for m, c in config.MAERKTE.items():
        if c["fred"] is None:
            continue
        roh = yahoo(c["yahoo"])
        reihen[m], _ = future_bereinigen(roh[roh.index >= "2000-01-01"], kassa[m])
    df = pd.DataFrame(reihen).sort_index()
    DATEN.mkdir(exist_ok=True)
    df.to_csv(PFAD_FUTURE, float_format="%.8g")
    return df
