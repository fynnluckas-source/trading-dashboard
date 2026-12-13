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

Faktor-Archiv (seit 13.12.2026, Verbesserungsplan 8a): dazu je Währung und Faktor die Stimme (long, neutral, short oder
fehlt), der skalierte Rang und der Rohwert, mit Uhrzeit (UTC), Regelversion und Code-Stand (Git-Commit), damit sich ein
späterer Test auf das stützen kann, was damals wirklich vorlag. Dasselbe Zeitfenster; ein weiterer Stand eines Freitags
nur, wenn sich eine Stimme, ein Wert oder die Regelversion geändert hat. Nur anhängen, nichts nachtragen. Die kompletten
Eingangsdaten liegen in dem Daten-Commit, der die Zeilen ins Repository gebracht hat.
  Datei:   daten/ampel_faktoren.csv
Seit 13.12.2026 (PRUEFPROTOKOLL_A2.md) stehen dort zusätzlich die Stimmen der bereinigten Ampel A2-v1 (Spalte regel =
"A2-v1", 10 Faktoren mit "zinsausblick"). Jede Regel wird für sich verglichen und angehängt; A1-Zeilen bleiben wie bisher.

Start:  .venv/Scripts/python.exe ampel_foto.py
"""
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

import ampel_a2
import faktoren as fk
import fundamental_seite as fs
import vorwaerts_ampel as va

DATEN = Path(__file__).parent / "daten"
DATEI = DATEN / "ampel_fotos.csv"
REGEL = va.REGEL
SPALTEN = ["signal_freitag", "aufgenommen_um", "regel", "waehrung", "ampel", "long", "neutral", "short",
           "pct_long", "pct_neutral", "pct_short", "netto", "score"]
VERGLEICH = ["ampel", "pct_long", "pct_neutral", "pct_short"]          # das, was die Seite je Währung zeigt
DATEI_FAKTOREN = DATEN / "ampel_faktoren.csv"
SPALTEN_FAKTOREN = ["signal_freitag", "aufgenommen_um", "regel", "code_stand", "waehrung", "faktor", "stimme", "rang",
                    "roh", "roh_3m", "roh_12m"]                         # roh_3m/roh_12m nur beim Momentum
VERGLEICH_FAKTOREN = ["regel", "stimme", "rang", "roh", "roh_3m", "roh_12m"]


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


def _faellig(fak, jetzt):
    """(Zeitpunkt in UTC, letzter Freitag), wenn jetzt ein Stand festgehalten werden darf, sonst None."""
    jetzt = pd.Timestamp.now(tz="UTC") if jetzt is None else pd.Timestamp(jetzt)
    if jetzt.tzinfo is None:
        jetzt = jetzt.tz_localize("UTC")
    jetzt = jetzt.tz_convert("UTC")
    heute = jetzt.tz_localize(None).normalize()
    fr = va.letzter_freitag(heute)
    if not va.MIN_TAGE_NACH_FREITAG <= (heute - fr).days <= va.MAX_TAGE_NACH_FREITAG:
        return None
    if not (pd.to_datetime(fak["freitag"]) == fr).any():
        return None                                                 # Faktoren für diesen Freitag fehlen (Lauf gescheitert)
    return jetzt, fr


def aufnehmen(fak, jetzt=None, pfad=None):
    """Fotografiert die Ampel des letzten Freitags (Samstag bis Montag). Gibt die Zahl neuer Zeilen zurück (0 oder 8)."""
    zeit = _faellig(fak, jetzt)
    if zeit is None:
        return 0
    jetzt, fr = zeit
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


def code_stand():
    """Der Git-Commit, mit dem gerechnet wird: online aus GITHUB_SHA, lokal aus git ("+lokal" bei ungespeicherten Änderungen)."""
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha[:12]
    def git(*args):
        return subprocess.run(["git", *args], cwd=Path(__file__).parent, capture_output=True, text=True, check=True).stdout.strip()
    try:
        sha = git("rev-parse", "--short=12", "HEAD")
        return sha + ("+lokal" if git("status", "--porcelain", "--untracked-files=no", "--", "*.py") else "")
    except (OSError, subprocess.CalledProcessError):
        return "unbekannt"


def lade_faktoren(pfad=None):
    pfad = Path(pfad or DATEI_FAKTOREN)
    if not pfad.exists():
        return pd.DataFrame(columns=SPALTEN_FAKTOREN)
    return pd.read_csv(pfad, dtype=str, keep_default_na=False).reindex(columns=SPALTEN_FAKTOREN, fill_value="")


REGELN = {REGEL: fk.KEYS, ampel_a2.REGEL: ampel_a2.KEYS}


def faktorstimmen(fak, freitag, regel=REGEL):
    """Je Währung und Faktor eines Freitags: Stimme, skalierter Rang und Rohwert (A1: 8 x 11 Zeilen, A2: 8 x 10)."""
    keys = REGELN[regel]
    t = fak[pd.to_datetime(fak["freitag"]) == pd.Timestamp(freitag)].set_index("waehrung").reindex(fs.W)
    if regel == ampel_a2.REGEL:
        t = ampel_a2.tabelle(t)
    zahl = lambda w, spalte: f"{float(t.loc[w, spalte]):.5g}" if spalte in t and pd.notna(t.loc[w, spalte]) else ""
    zeilen = []
    for w in fs.W:
        s = fs.stimmung(t.loc[w], keys)
        for k in keys:
            stimme = ("fehlt" if k in s["fehlend"] else "long" if k in s["faktoren_long"]
                      else "short" if k in s["faktoren_short"] else "neutral")
            momentum = k == "momentum"
            zeilen.append({"waehrung": w, "faktor": k, "stimme": stimme, "rang": zahl(w, k), "roh": zahl(w, k + "_roh"),
                           "roh_3m": zahl(w, "momentum_3m") if momentum else "",
                           "roh_12m": zahl(w, "momentum_12m") if momentum else ""})
    return zeilen


def archivieren(fak, jetzt=None, pfad=None, code=None, regel=REGEL):
    """Hält die Faktorstimmen des letzten Freitags fest (Samstag bis Montag). Gibt die Zahl neuer Zeilen zurück
    (A1: 0 oder 88, A2: 0 oder 80). Verglichen wird nur mit dem letzten Stand derselben Regel."""
    zeit = _faellig(fak, jetzt)
    if zeit is None:
        return 0
    jetzt, fr = zeit
    f = fr.strftime("%Y-%m-%d")
    neu = [dict(z, regel=regel) for z in faktorstimmen(fak, fr, regel)]
    log = lade_faktoren(pfad)
    alt = log[(log["signal_freitag"] == f) & (log["regel"] == regel)]
    if not alt.empty:
        alt = alt[alt["aufgenommen_um"] == alt["aufgenommen_um"].max()]
        werte = {(r["waehrung"], r["faktor"]): [r[k] for k in VERGLEICH_FAKTOREN] for _, r in alt.iterrows()}
        if werte == {(z["waehrung"], z["faktor"]): [z[k] for k in VERGLEICH_FAKTOREN] for z in neu}:
            return 0                                                # nichts geändert seit dem letzten Stand
    um = jetzt.strftime("%Y-%m-%dT%H:%MZ")
    code = code or code_stand()
    zeilen = [dict(z, signal_freitag=f, aufgenommen_um=um, code_stand=code) for z in neu]
    pd.concat([log, pd.DataFrame(zeilen)], ignore_index=True)[SPALTEN_FAKTOREN].to_csv(pfad or DATEI_FAKTOREN, index=False)
    return len(zeilen)


def journal_stabilitaet(z):
    """Der Einzeltest hängt nur von den gespeicherten Stimmenzahlen ab."""
    lang, kurz, neutral = int(z.long), int(z.short), int(z.neutral)
    n = lang + kurz + neutral
    if not 0 < n <= len(fk.KEYS) or min(lang, kurz, neutral) < 0:
        return None
    if str(lang - kurz) != z.netto or fs.richtung(lang - kurz) != z.ampel:
        return None
    if n < len(fk.KEYS):
        return "Teiltest"
    kippt = any(anzahl and fs.richtung(lang - kurz - stimme) != z.ampel
                for stimme, anzahl in ((1, lang), (-1, kurz), (0, neutral)))
    return "knapp" if kippt else "stabil"


def fuer_journal(pfad=None):
    """Alle Fotos für den Abgleich im Journal: {"2026-12-11": [{"um": "2026-12-12T06:21Z", "ampeln": {"USD": "long", ...}}, ...]}
    je Freitag nach Aufnahmezeit sortiert."""
    log = lade(pfad)
    aus = {}
    for (f, um), t in log[log.regel == REGEL].groupby(["signal_freitag", "aufgenommen_um"], sort=True):
        stabil = {} if t.waehrung.duplicated().any() else {
            z.waehrung: journal_stabilitaet(z) for z in t.itertuples()}
        ampeln = {z.waehrung: z.ampel for z in t.itertuples() if stabil.get(z.waehrung)}
        aus.setdefault(f, []).append({"um": um, "regel": REGEL, "ampeln": ampeln, "stabil": stabil})
    return aus


def lauf(jetzt=None, fak=None, pfad=None):
    fak = fk.lies() if fak is None else fak
    return aufnehmen(fak, jetzt, pfad)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    n = lauf()
    print(f"Ampel-Foto: {n} neue Zeilen" if n else "Ampel-Foto: nichts Neues (kein Wochenende oder Ampel unverändert)")
    fak = fk.lies()
    for regel in REGELN:
        n = archivieren(fak, regel=regel)
        print(f"Faktor-Archiv {regel}: {n} neue Zeilen" if n else f"Faktor-Archiv {regel}: nichts Neues (kein Wochenende oder unverändert)")
