r"""Ampel-Foto: hält am Wochenende fest, welche Ampel die Seite zeigt (seit 11.12.2026).

Warum: Die Ampel vergangener Freitage wird sonst bei jedem Lauf aus den aktuellen Daten neu gerechnet
(fundamental_seite.ampel_verlauf). Werden Daten nachträglich korrigiert (COT, Makro), kann sich die Ampel eines alten
Freitags ändern. Für den Abgleich im Journal zählt aber, was Fynn damals auf der Seite gesehen hat.

Regeln:
  Wann:    Jeder Lauf von Samstag bis Montag (wie beim Vorwärtstest der Ampel) fotografiert die Ampel des letzten Freitags.
  Was:     Je Währung die Ampel, die Zahl der Faktoren long/neutral/short, die Prozente, Netto und Score, genau so wie die
           Seite sie rechnet (fundamental_seite.stimmung), dazu Uhrzeit (UTC) und Regelversion.
  Wie oft: Das erste Foto eines Freitags wird immer gespeichert. Ein weiteres nur, wenn die Seite seitdem etwas anderes zeigt
           (Ampel oder Prozente einer Währung geändert). So sieht man, ab wann die Seite etwas anderes zeigte.
  Nie:     Gespeicherte Fotos werden nicht geändert und nicht gelöscht. Später wird nichts nachgetragen.
  Datei:   daten/ampel_fotos.csv, eine Zeile je Währung und Foto.

Start:  .venv/Scripts/python.exe ampel_foto.py
"""
import sys
from pathlib import Path

import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import vorwaerts_ampel as va

DATEN = Path(__file__).parent / "daten"
DATEI = DATEN / "ampel_fotos.csv"
REGEL = va.REGEL
SPALTEN = ["signal_freitag", "aufgenommen_um", "regel", "waehrung", "ampel", "long", "neutral", "short",
           "pct_long", "pct_neutral", "pct_short", "netto", "score"]
VERGLEICH = ["ampel", "pct_long", "pct_neutral", "pct_short"]          # das, was die Seite je Währung zeigt


def lade(pfad=None):
    pfad = Path(pfad or DATEI)
    if not pfad.exists():
        return pd.DataFrame(columns=SPALTEN)
    return pd.read_csv(pfad, dtype=str, keep_default_na=False).reindex(columns=SPALTEN, fill_value="")


def foto(fak, freitag):
    """Die Ampel eines Freitags, wie die Seite sie zeigt: eine Zeile je Währung (feste Reihenfolge USD, EUR, ...)."""
    t = fak[pd.to_datetime(fak["freitag"]) == pd.Timestamp(freitag)].set_index("waehrung").reindex(fs.W)
    zeilen = []
    for w in fs.W:
        s = fs.stimmung(t.loc[w])
        zeilen.append({"waehrung": w, "ampel": s["ampel"], "long": str(s["long"]), "neutral": str(s["neutral"]),
                       "short": str(s["short"]), "pct_long": str(s["pct_long"]), "pct_neutral": str(s["pct_neutral"]),
                       "pct_short": str(s["pct_short"]), "netto": str(s["netto"]), "score": f"{float(t.loc[w, 'score']):.3f}"})
    return zeilen


def _zuletzt(log, freitag):
    """Das jüngste gespeicherte Foto eines Freitags als {Währung: Zeile}, sonst None."""
    t = log[log["signal_freitag"] == freitag]
    if t.empty:
        return None
    t = t[t["aufgenommen_um"] == t["aufgenommen_um"].max()]
    return {r["waehrung"]: r for _, r in t.iterrows()}


def aufnehmen(fak, jetzt=None, pfad=None):
    """Fotografiert die Ampel des letzten Freitags (Samstag bis Montag). Gibt die Zahl neuer Zeilen zurück (0 oder 8)."""
    jetzt = pd.Timestamp.now(tz="UTC") if jetzt is None else pd.Timestamp(jetzt)
    if jetzt.tzinfo is None:
        jetzt = jetzt.tz_localize("UTC")
    jetzt = jetzt.tz_convert("UTC")
    heute = jetzt.tz_localize(None).normalize()
    fr = va.letzter_freitag(heute)
    if not va.MIN_TAGE_NACH_FREITAG <= (heute - fr).days <= va.MAX_TAGE_NACH_FREITAG:
        return 0
    if not (pd.to_datetime(fak["freitag"]) == fr).any():
        return 0                                                    # Faktoren für diesen Freitag fehlen (Lauf gescheitert)
    f = fr.strftime("%Y-%m-%d")
    neu = foto(fak, fr)
    log = lade(pfad)
    alt = _zuletzt(log, f)
    if alt is not None and all(all(alt[z["waehrung"]][k] == z[k] for k in VERGLEICH) for z in neu):
        return 0                                                    # Seite zeigt dasselbe wie beim letzten Foto
    um = jetzt.strftime("%Y-%m-%dT%H:%MZ")
    zeilen = [dict(z, signal_freitag=f, aufgenommen_um=um, regel=REGEL) for z in neu]
    pd.concat([log, pd.DataFrame(zeilen)], ignore_index=True)[SPALTEN].to_csv(pfad or DATEI, index=False)
    return len(zeilen)


def fuer_journal(pfad=None):
    """Alle Fotos für den Abgleich im Journal: {"2026-12-11": [{"um": "2026-12-12T06:21Z", "ampeln": {"USD": "long", ...}}, ...]}
    je Freitag nach Aufnahmezeit sortiert."""
    log = lade(pfad)
    aus = {}
    for (f, um), t in log.groupby(["signal_freitag", "aufgenommen_um"], sort=True):
        aus.setdefault(f, []).append({"um": um, "regel": t["regel"].iloc[0], "ampeln": dict(zip(t["waehrung"], t["ampel"]))})
    return aus


def lauf(jetzt=None, fak=None, pfad=None):
    fak = fk.lies() if fak is None else fak
    return aufnehmen(fak, jetzt, pfad)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    n = lauf()
    print(f"Ampel-Foto: {n} neue Zeilen" if n else "Ampel-Foto: nichts Neues (kein Wochenende oder Ampel unverändert)")
