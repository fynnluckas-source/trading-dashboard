r"""Marktumfeld (Verbesserungsplan Punkt 6a): Tagesreihen laden, täglich fortschreiben und mit Abrufdatum archivieren.

Die Reihen beschreiben das Umfeld, nicht einzelne Währungen. Sie fließen (noch) nicht in die Ampel ein.
Erst werden Phasenregeln festgelegt und eingefroren (6b), dann wird die Ampel je Phase ausgewertet (6c).

Archiv daten/umfeld.csv, eine Zeile je Tag und Reihe: datum, reihe, wert, abruf.
- abruf = Tag (UTC), an dem der Wert zum ersten Mal gespeichert wurde. Ein einmal gespeicherter Wert wird nie überschrieben.
  Spätere Korrekturen der Quelle werden nur gezählt und gemeldet.
- Der Tag des Abrufs selbst wird nicht gespeichert, weil dessen Kurs noch nicht fertig sein kann (Kupfer handelt fast rund um die Uhr).
- Die Historie bis zum ersten Abruf (13.12.2026) ist nachgeladen. Der ursprüngliche Veröffentlichungszeitpunkt ist unbekannt. Für spätere Vorwärtsauswertungen zählt die Spalte abruf.

Start:  .venv/Scripts/python.exe umfeld.py          (lädt neu, ergänzt das Archiv und zeigt den Stand)
"""
import io
import sys
import tempfile
import numpy as np
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import fred_daten

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "umfeld.csv"
START = "1999-01-01"
ABWEICHUNG = 0.005      # spätere Quellwerte, die um mehr als 0,5 % vom gespeicherten Wert abweichen, gelten als Korrektur

# Schlüssel: (Quelle, Kennung, Anzeigename, was sie einordnen soll)
REIHEN = {
    "vix":    ("fred",  "VIXCLS",     "VIX",                               "Unsicherheit am Aktienmarkt"),
    "us2j":   ("fred",  "DGS2",       "US-Rendite 2 Jahre",                "Zinserwartung kurzfristig"),
    "us10j":  ("fred",  "DGS10",      "US-Rendite 10 Jahre",               "Zinsumfeld langfristig"),
    "kurve":  ("fred",  "T10Y2Y",     "Zinskurve 10 minus 2 Jahre",        "Verhältnis lang- zu kurzfristigen Zinsen"),
    "kredit": ("fred",  "BAA10Y",     "Kreditaufschlag Baa minus 10 Jahre", "Finanzierungsstress (Ersatz für ICE-Aufschläge, die FRED nur ab 2023 hat)"),
    "be5":    ("fred",  "T5YIE",      "US-Inflationsausgleich 5 Jahre",      "Federal Reserve Bank of St. Louis, T5YIE über FRED"),
    "oel":    ("fred",  "DCOILWTICO", "Ölpreis WTI",                       "Zusatz für CAD"),
    "sp500":  ("yahoo", "^GSPC",      "S&P 500",                           "Risikobereitschaft"),
    "kupfer": ("yahoo", "HG=F",       "Kupfer",                            "Zusatz für AUD (Future, kleine Sprünge beim Kontraktwechsel)"),
}
SPALTEN = ["datum", "reihe", "wert", "abruf"]


def heute():
    return pd.Timestamp(datetime.now(timezone.utc).date())


def fred(kennung):
    d = pd.read_csv(io.StringIO(fred_daten.text(kennung)))
    s = pd.to_numeric(d.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(d.iloc[:, 0])
    return s.dropna()


def yahoo(kennung):
    import yfinance as yf
    d = yf.download(kennung, start=START, interval="1d", progress=False, auto_adjust=False)
    s = d["Close"]
    if isinstance(s, pd.DataFrame):
        s = s.squeeze(axis=1)
    s = s.dropna()
    s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
    return s


def holen(schluessel):
    quelle, kennung = REIHEN[schluessel][:2]
    s = fred(kennung) if quelle == "fred" else yahoo(kennung)
    s = s[s.index >= START]
    if s.empty:
        raise ValueError("keine Werte")
    return s


def lade_archiv(pfad=PFAD):
    if not Path(pfad).exists():
        return pd.DataFrame(columns=SPALTEN)
    a = pd.read_csv(pfad, parse_dates=["datum", "abruf"])
    if a.duplicated(["reihe", "datum"]).any() or a[SPALTEN].isna().any().any():
        raise ValueError("Umfeld-Archiv enthält doppelte oder unvollständige Einträge")
    if not np.isfinite(a["wert"]).all() or (a["datum"] >= a["abruf"]).any():
        raise ValueError("Umfeld-Archiv enthält ungültige Werte oder Zeitangaben")
    return a[SPALTEN]


def ergaenzen(archiv, neu, abruf):
    """Hängt neue (datum, reihe)-Paare an. Vorhandene Werte bleiben. Gibt (Archiv, Zahl neuer Zeilen, Korrekturen je Reihe) zurück.

    neu: {reihe: pd.Series mit Datum als Index}. Werte vom Abruftag oder später werden verworfen."""
    abruf = pd.Timestamp(abruf).normalize()
    teile, korrekturen = [archiv], {}
    for reihe, s in neu.items():
        s = s[s.index < abruf].dropna()
        alt = archiv.loc[archiv["reihe"] == reihe].set_index("datum")["wert"]
        gemeinsam = s.index.intersection(alt.index)
        if len(gemeinsam):
            abw = ((s[gemeinsam] - alt[gemeinsam]).abs() > ABWEICHUNG * alt[gemeinsam].abs().clip(lower=1e-9))
            if abw.any():
                korrekturen[reihe] = int(abw.sum())
        frisch = s[~s.index.isin(alt.index)]
        if len(frisch):
            teile.append(pd.DataFrame({"datum": frisch.index, "reihe": reihe, "wert": frisch.values, "abruf": abruf}))
    teile = [t for t in teile if len(t)]
    erg = pd.concat(teile, ignore_index=True) if teile else pd.DataFrame(columns=SPALTEN)
    erg = erg.sort_values(["reihe", "datum"]).reset_index(drop=True)
    return erg, len(erg) - len(archiv), korrekturen


def aktualisieren(pfad=PFAD, holer=holen, abruf=None):
    """Lädt alle Reihen, ergänzt das Archiv und speichert. Fällt eine Reihe aus, bleiben ihre alten Werte.

    Gibt (Zahl neuer Zeilen, {reihe: Fehlertext}, {reihe: Zahl Korrekturen}) zurück."""
    abruf = abruf or heute()
    archiv = lade_archiv(pfad)
    neu, ausfaelle = {}, {}
    for r in REIHEN:
        try:
            s = holer(r).dropna()
            s = s[s.index < pd.Timestamp(abruf).normalize()].copy()
            s.index = s.index.normalize()
            if s.empty or s.index.hasnans or not np.isfinite(s).all():
                raise ValueError("Keine abgeschlossenen oder ungültige Tageswerte")
            if s.index.has_duplicates:
                if (s.groupby(level=0).nunique() > 1).any():
                    raise ValueError("Widersprüchliche Werte für denselben Tag")
                s = s[~s.index.duplicated()]
            alt = archiv.loc[archiv["reihe"] == r, "datum"]
            if not alt.empty and s.index.max() < alt.max():
                raise ValueError("Letzter Beobachtungstag liegt vor dem Archivstand")
            neu[r] = s
        except Exception as e:
            ausfaelle[r] = f"{type(e).__name__}: {e}"
    erg, n, korrekturen = ergaenzen(archiv, neu, abruf)
    if n:
        Path(pfad).parent.mkdir(exist_ok=True)
        # Erst nach vollständigem Schreiben und Prüfen das alte Archiv ersetzen.
        with tempfile.TemporaryDirectory(dir=Path(pfad).parent) as tmp:
            ziel = Path(tmp) / "umfeld.csv"
            erg.to_csv(ziel, index=False, date_format="%Y-%m-%d", float_format="%.6g")
            lade_archiv(ziel)
            ziel.replace(pfad)
    return n, ausfaelle, korrekturen


def tabelle(archiv=None):
    """Breite Tagestabelle (Datum x Reihe) aus dem Archiv."""
    a = lade_archiv() if archiv is None else archiv
    return a.pivot(index="datum", columns="reihe", values="wert").sort_index()


def stand(archiv=None, tag=None):
    """Letztes Datum je Reihe und Alter in Tagen (für die Quellenprüfung)."""
    a = lade_archiv() if archiv is None else archiv
    tag = pd.Timestamp(tag) if tag is not None else heute()
    erg = {}
    for r in REIHEN:
        d = a.loc[a["reihe"] == r, "datum"]
        erg[r] = None if d.empty else (d.max(), (tag - d.max()).days)
    return erg


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    n, aus, korr = aktualisieren()
    print(f"Umfeld: {n} neue Zeilen in {PFAD}")
    for r, f in aus.items():
        print(f"AUSFALL {r}: {f}")
    for r, k in korr.items():
        print(f"Korrekturen der Quelle bei {r}: {k} Tage (gespeicherter Wert bleibt)")
    a = lade_archiv()
    for r, (q, kennung, name, zweck) in REIHEN.items():
        s = a[a["reihe"] == r]
        if s.empty:
            print(f"{name:36s} keine Daten")
        else:
            print(f"{name:36s} {len(s):5d} Tage, {s['datum'].min().date()} bis {s['datum'].max().date()}, letzter Wert {s['wert'].iloc[-1]:.4g}")
