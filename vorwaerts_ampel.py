r"""Vorwärtstest der Ampel und der klaren Paare (seit 10.12.2026, ersetzt Fynns Notion-Tracking des alten Screening-Tools).

Vorab festgelegt (die Regeln werden NICHT mehr geändert, jede Zeile trägt die Version "A1-v1"):
  Signal:    Das, was die Seite am Wochenende zeigt (fundamental_seite, Stand Freitag):
               - jedes KLARE Paar (starke gegen schwache Währung) mit seiner Richtung,
               - jede Währung mit Ampel Long oder Short, gemessen gegen den US-Dollar im marktüblichen Paar
                 (JPY long = USD/JPY short). Der USD selbst wird gegen den Durchschnitt der anderen 7 gemessen ("USD-Korb").
             Neutrale Währungen und "eher"-Paare werden nicht getestet.
  Erfassen:  Der tägliche Lauf hält das Signal des letzten Freitags fest, frühestens am Samstag (dann ist der Freitagsstand
             vollständig, so wie Fynn ihn am Wochenende sieht) und spätestens am Montag danach. Später wird nichts nachgetragen.
             Erfasste Signale werden nie geändert, es werden nur leere Ergebnisfelder gefüllt.
  Kurse:     EZB-Referenzkurse (daten/fx_kurse.csv, Fixing gegen 14:10 Uhr deutscher Zeit). Paarkurs aus zwei EZB-Kursen,
             z. B. USD/JPY = JPY je Euro / USD je Euro. Ohne Spread und ohne Swap.
  Handel:    Einstieg mit dem ersten Fixing ab Montag nach dem Signal-Freitag. Ausstieg nach 1, 2 und 4 Wochen mit dem ersten
             Fixing ab Montag + 7, 14, 28 Tage. Ergebnis in Prozent (in Signalrichtung) und in Pips (JPY-Paare 0,01, sonst 0,0001).
  Auswertung: Zwischenstände nach 3, 6, 9 und 12 Monaten ab dem ersten Signal und laufend. Gezählt werden nur Ergebnisse,
             deren Ausstieg bis zum Stichtag feststand. Je Signalwoche zählt der Durchschnitt aller Signale dieser Woche
             (Signale einer Woche hängen zusammen). Zufallstest: Vorzeichen der Wochenwerte zufällig umdrehen, bei 2 und 4 Wochen
             Haltedauer in Blöcken von 2 bzw. 4 Wochen (die Zeiträume überlappen sich). p = Anteil der Zufallsläufe mit
             mindestens so gutem Durchschnitt. Unter 8 ausgewerteten Wochen gibt es keinen Zufallstest.
  Lesart:    Spricht für die Ampel, wenn Ø Ergebnis > 0, Trefferquote > 50 % und p < 0,05. Haupthorizont sind 4 Wochen
             (Fynns Haltedauer 1 bis 4 Wochen). Bis 12 Monate ist alles ein Zwischenstand.

Korrektur 11.12.2026, vor dem ersten Signal (Regel bleibt A1-v1): Ø Ergebnis, Trefferquote und Summe werden wie oben unter
"Auswertung" festgelegt aus den Wochenwerten gerechnet, also auf derselben Grundlage wie der Zufallstest (vorher je Signal).
Neue Spalte erfasst_um: Uhrzeit der Erfassung (UTC). Was die Seite als Ampel zeigt, hält zusätzlich ampel_foto.py fest.

Zeitprüfung 29.12.2026 für offene Einstiege: erst nach Erfassung, mit Sicherheitsgrenze
14 Uhr Berlin. Ziele bleiben am Planmontag verankert. Bereits verpasste Horizonte entfallen.

Start:  .venv/Scripts/python.exe vorwaerts_ampel.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx

DATEN = Path(__file__).parent / "daten"
LOG = DATEN / "vorwaertstest_ampel.csv"
REGEL = "A1-v1"
HORIZONTE = [1, 2, 4]                 # Wochen
HAUPT = 4
MONATE = [3, 6, 9, 12]
MIN_TAGE_NACH_FREITAG = 1             # frühestens Samstag
MAX_TAGE_NACH_FREITAG = 3             # spätestens Montag
MIN_WOCHEN_TEST = 8
ZUFALLSLAEUFE = 5000
SEED = 20261211
KORB = "USD-Korb"
SPALTEN = (["signal_freitag", "erfasst_am", "regel", "art", "signal", "paar", "richtung", "einstieg_soll", "einstieg_datum", "einstieg_kurs"]
           + [f"{x}_{h}w" for h in HORIZONTE for x in ("aus_datum", "aus_kurs", "pct", "pips")]
           + ["erfasst_um"])
TAG = pd.Timedelta(days=1)


# ---------------------------------------------------------------- Protokoll

def lade_log(pfad=None):
    pfad = Path(pfad or LOG)
    if not pfad.exists():
        return pd.DataFrame(columns=SPALTEN)
    return pd.read_csv(pfad, dtype=str, keep_default_na=False).reindex(columns=SPALTEN, fill_value="")


def speichere_log(df, pfad=None):
    df[SPALTEN].to_csv(pfad or LOG, index=False)


def letzter_freitag(heute):
    heute = pd.Timestamp(heute).normalize()
    return heute - pd.Timedelta(days=(heute.weekday() - 4) % 7)


def usd_paar(w):
    """Das marktübliche Paar einer Währung mit dem US-Dollar, z. B. JPY -> USD/JPY, EUR -> EUR/USD."""
    for p in fx.PAARE:
        if set(p.split("/")) == {w, "USD"}:
            return p
    raise ValueError(w)


def signale(fak, freitag):
    """Die Signale eines Freitags: [(art, signal, paar, richtung)] in fester Reihenfolge."""
    t = fak[fak["freitag"] == pd.Timestamp(freitag)].set_index("waehrung").reindex(fs.W)
    liste = fs.waehrungen(t)
    aus = [("paar", f"{p['paar']} {p['richtung']}", p["paar"], p["richtung"]) for p in fs.paare(liste) if p["klar"]]
    for w in liste:
        if w["ampel"] == "neutral":
            continue
        x = w["waehrung"]
        if x == "USD":
            aus.append(("waehrung", f"USD {w['ampel']}", KORB, w["ampel"]))
            continue
        p = usd_paar(x)
        r = w["ampel"] if p.startswith(x) else ("short" if w["ampel"] == "long" else "long")
        aus.append(("waehrung", f"{x} {w['ampel']}", p, r))
    return aus


def erfassen(fak, heute, pfad=None, jetzt=None):
    """Hält die Signale des letzten Freitags fest (Samstag bis Montag). Gibt die Zahl neuer Zeilen zurück.
    jetzt: Zeitpunkt der Erfassung für die Spalte erfasst_um (Standard: jetzt, UTC)."""
    heute = pd.Timestamp(heute).normalize()
    um = (pd.Timestamp.now(tz="UTC") if jetzt is None else pd.Timestamp(jetzt)).strftime("%Y-%m-%dT%H:%MZ")
    fr = letzter_freitag(heute)
    if not MIN_TAGE_NACH_FREITAG <= (heute - fr).days <= MAX_TAGE_NACH_FREITAG:
        return 0
    log = lade_log(pfad)
    if (log["signal_freitag"] == fr.strftime("%Y-%m-%d")).any():
        return 0
    if not (pd.to_datetime(fak["freitag"]) == fr).any():
        return 0                                            # Faktoren für diesen Freitag fehlen (Lauf gescheitert)
    zeilen = []
    for art, sig, paar, richtung in signale(fak, fr):
        z = {s: "" for s in SPALTEN}
        z.update({"signal_freitag": fr.strftime("%Y-%m-%d"), "erfasst_am": heute.strftime("%Y-%m-%d"), "erfasst_um": um, "regel": REGEL,
                  "art": art, "signal": sig, "paar": paar, "richtung": richtung,
                  "einstieg_soll": (fr + 3 * TAG).strftime("%Y-%m-%d")})
        zeilen.append(z)
    if not zeilen:                                          # Woche ohne Signal trotzdem festhalten
        z = {s: "" for s in SPALTEN}
        z.update({"signal_freitag": fr.strftime("%Y-%m-%d"), "erfasst_am": heute.strftime("%Y-%m-%d"), "erfasst_um": um, "regel": REGEL,
                  "art": "keins", "signal": "kein Signal", "einstieg_soll": (fr + 3 * TAG).strftime("%Y-%m-%d")})
        zeilen.append(z)
    speichere_log(pd.concat([log, pd.DataFrame(zeilen)], ignore_index=True), pfad)
    return len(zeilen)


# ---------------------------------------------------------------- Kurse und Ergebnisse

def lies_kurse(pfad=None):
    df = pd.read_csv(pfad or fx.PFAD_KURSE, parse_dates=["datum"]).set_index("datum").sort_index()
    return df.drop(columns=["verfuegbar_ab"], errors="ignore")


def kurs_reihe(kurse, paar):
    """Kursreihe eines Paares aus den EZB-Kursen. USD-Korb: USD gegen den geometrischen Durchschnitt der anderen 7 (Index)."""
    if paar == KORB:
        anderen = [w for w in fx.WAEHRUNGEN if w != "USD"]
        log = sum(np.log(fx.paar(kurse, f"USD/{w}")) for w in anderen) / len(anderen)
        return np.exp(log).rename(KORB)
    return fx.paar(kurse, paar)


def pip(paar):
    return None if paar == KORB else (0.01 if paar.endswith("JPY") else 0.0001)


def fixing_ab(reihe, tag):
    """Erstes Fixing an oder nach `tag`, sonst None (noch nicht da)."""
    r = reihe.dropna()
    k = r.index.searchsorted(pd.Timestamp(tag), side="left")
    return (r.index[k], float(r.iloc[k])) if k < len(r) else None


def einstiegsfenster(row):
    """Erster zulässiger Kalendertag und Hinweis. EZB-Fixing ca. 14:10, daher Puffer."""
    soll = pd.Timestamp(row["einstieg_soll"])
    try:
        um = pd.Timestamp(row["erfasst_um"])
        if um.tzinfo is None:
            raise ValueError("Zeitzone fehlt")
        lokal = um.tz_convert("Europe/Berlin")
    except (ValueError, TypeError, OverflowError):
        tag = pd.to_datetime(row["erfasst_am"], errors="coerce")
        if pd.isna(tag):
            return None, "Erfassung unklar"
        return max(soll, tag.normalize() + TAG), "Uhrzeit fehlt"
    tag = lokal.tz_localize(None).normalize()
    ab = max(soll, tag + TAG if lokal.hour >= 14 else tag)
    return ab, "Spät erfasst" if ab > soll else ""


def _kurs_text(x):
    return f"{x:.6f}"


def auswerten(kurse, pfad=None):
    """Füllt Einstieg und Ausstiege, sobald die Fixings da sind. Signale bleiben unverändert. Gibt die Zahl gefüllter Felder zurück."""
    log = lade_log(pfad)
    neu = 0
    reihen = {}
    for i, row in log.iterrows():
        if row["art"] == "keins":
            continue
        p = row["paar"]
        if p not in reihen:
            reihen[p] = kurs_reihe(kurse, p)
        r = reihen[p]
        soll = pd.Timestamp(row["einstieg_soll"])
        if row["einstieg_kurs"] == "":
            ab, _ = einstiegsfenster(row)
            if ab is None:
                continue
            e = fixing_ab(r, ab)
            if e is None:
                continue
            log.at[i, "einstieg_datum"], log.at[i, "einstieg_kurs"] = e[0].strftime("%Y-%m-%d"), _kurs_text(e[1])
            neu += 1
        einstieg = pd.Timestamp(log.at[i, "einstieg_datum"])
        start = float(log.at[i, "einstieg_kurs"])
        vz = 1 if row["richtung"] == "long" else -1
        for h in HORIZONTE:
            if log.at[i, f"pct_{h}w"] != "":
                continue
            ziel = soll + 7 * h * TAG
            if ziel <= einstieg:
                continue
            a = fixing_ab(r, ziel)
            if a is None or a[0] <= einstieg:
                continue
            log.at[i, f"aus_datum_{h}w"], log.at[i, f"aus_kurs_{h}w"] = a[0].strftime("%Y-%m-%d"), _kurs_text(a[1])
            log.at[i, f"pct_{h}w"] = f"{vz * (a[1] / start - 1) * 100:.4f}"
            log.at[i, f"pips_{h}w"] = "" if pip(p) is None else f"{vz * (a[1] - start) / pip(p):.1f}"
            neu += 1
    if neu:
        speichere_log(log, pfad)
    return neu


# ---------------------------------------------------------------- Auswertung

def zufall_p(werte, block, laeufe=ZUFALLSLAEUFE, seed=SEED):
    """Einseitiger Vorzeichentest in Blöcken: Wie oft ist der Durchschnitt bei zufälligen Vorzeichen mindestens so hoch?"""
    w = np.asarray(werte, dtype=float)
    if len(w) < MIN_WOCHEN_TEST:
        return None
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(w) / block))
    vz = rng.choice([-1.0, 1.0], size=(laeufe, nb))
    vz = np.repeat(vz, block, axis=1)[:, :len(w)]
    zufall = (vz * w).mean(axis=1)
    return float((np.sum(zufall >= w.mean()) + 1) / (laeufe + 1))


def lesart(n_wochen, mittel, treffer, p):
    if n_wochen == 0:
        return "noch keine Ergebnisse"
    if p is None:
        return "noch zu wenige Wochen für eine Aussage"
    if mittel > 0 and treffer > 50 and p < 0.05:
        return "spricht für die Ampel, Zufall unwahrscheinlich"
    if mittel > 0:
        return "im Plus, kann aber noch Zufall sein"
    return "bisher kein Vorsprung"


def kennzahlen(log, art, h, stichtag=None):
    """Kennzahlen einer Art (paar/waehrung) für Horizont h, nur mit Ergebnissen, deren Ausstieg bis `stichtag` feststand.
    Alles auf Wochenbasis wie der Zufallstest: Ø = Durchschnitt der Wochenwerte, Treffer = Anteil Wochen im Plus,
    Summe = Wochenwerte zusammengezählt (je Woche gleicher Einsatz, verteilt auf ihre Signale)."""
    t = log[(log["art"] == art) & (log[f"pct_{h}w"] != "")].copy()
    if stichtag is not None:
        t = t[pd.to_datetime(t[f"aus_datum_{h}w"]) <= pd.Timestamp(stichtag)]
    if t.empty:
        return {"signale": 0, "wochen": 0, "trefferquote": None, "mittel_pct": None, "summe_pct": None, "mittel_pips": None,
                "p": None, "lesart": lesart(0, 0, 0, None)}
    pct = t[f"pct_{h}w"].astype(float)
    pips = pd.to_numeric(t[f"pips_{h}w"], errors="coerce")
    woche = pct.groupby(t["signal_freitag"]).mean().sort_index()           # je Signalwoche der Durchschnitt ihrer Signale
    pips_woche = pips.groupby(t["signal_freitag"]).mean().dropna()
    p = zufall_p(woche.values, h)
    treffer = round(float((woche > 0).mean() * 100), 1)                   # Anteil der Wochen im Plus
    mittel = round(float(woche.mean()), 3)
    return {"signale": int(len(t)), "wochen": int(len(woche)), "trefferquote": treffer, "mittel_pct": mittel,
            "summe_pct": round(float(woche.sum()), 2), "mittel_pips": None if pips_woche.empty else round(float(pips_woche.mean()), 1),
            "p": None if p is None else round(p, 3), "lesart": lesart(len(woche), mittel, treffer, p)}


def zusammenfassung(heute, pfad=None, verlauf_wochen=12):
    """Alles für Seite und Wochenbericht."""
    heute = pd.Timestamp(heute).normalize()
    log = lade_log(pfad)
    out = {"stand": heute.strftime("%Y-%m-%d"), "regel": REGEL, "horizonte": HORIZONTE, "haupt": HAUPT,
           "naechste_erfassung": None, "beginn": None, "diese_woche": None, "verlauf": [], "stichtage": []}
    fr, tage = letzter_freitag(heute), (heute - letzter_freitag(heute)).days
    if tage < MIN_TAGE_NACH_FREITAG:
        naechste = fr + TAG                                        # Freitag: morgen
    elif tage <= MAX_TAGE_NACH_FREITAG and not (log["signal_freitag"] == fr.strftime("%Y-%m-%d")).any():
        naechste = heute                                           # Wochenende, noch nicht erfasst: beim nächsten Lauf
    else:
        naechste = fr + 8 * TAG                                    # nächster Samstag
    out["naechste_erfassung"] = naechste.strftime("%Y-%m-%d")
    if log.empty:
        return out
    log = log.sort_values(["signal_freitag", "art", "signal"], ascending=[False, True, True], kind="stable")
    beginn = pd.Timestamp(log["signal_freitag"].min())
    out["beginn"] = beginn.strftime("%Y-%m-%d")

    def zeile(r):
        ab, hinweis = einstiegsfenster(r)
        start = pd.Timestamp(r["einstieg_datum"]) if r["einstieg_datum"] else ab
        if start is not None and ab is not None and start > ab:
            hinweis = " · ".join(filter(None, [hinweis, "Kurs erst später verfügbar"]))
        z = {"zeit_hinweis": hinweis, "einstieg_ab": ab.strftime("%Y-%m-%d") if ab is not None else None,
             "art": r["art"], "signal": r["signal"], "paar": r["paar"], "richtung": r["richtung"],
             "einstieg_datum": r["einstieg_datum"] or None, "einstieg_kurs": float(r["einstieg_kurs"]) if r["einstieg_kurs"] else None,
             "einstieg_soll": r["einstieg_soll"]}
        for h in HORIZONTE:
            z[f"{h}w"] = None if r[f"pct_{h}w"] == "" else {
                "tage": (pd.Timestamp(r[f"aus_datum_{h}w"]) - start).days,
                "datum": r[f"aus_datum_{h}w"], "kurs": float(r[f"aus_kurs_{h}w"]), "pct": float(r[f"pct_{h}w"]),
                "pips": float(r[f"pips_{h}w"]) if r[f"pips_{h}w"] else None}
            if z[f"{h}w"] is None:
                ziel = pd.Timestamp(r["einstieg_soll"]) + 7 * h * TAG
                z[f"{h}w_ab"] = ziel.strftime("%Y-%m-%d") if start is not None and ziel > start else None
        return z

    wochen = list(dict.fromkeys(log["signal_freitag"]))
    for i, w in enumerate(wochen[:verlauf_wochen]):
        t = log[log["signal_freitag"] == w]
        eintrag = {"freitag": w, "erfasst_am": t["erfasst_am"].iloc[0],
                   "signale": [zeile(r) for _, r in t.iterrows() if r["art"] != "keins"]}
        if i == 0:
            out["diese_woche"] = eintrag
        out["verlauf"].append(eintrag)

    stichtage = [("laufend", None, heute)] + [(f"{m} Monate", m, beginn + pd.DateOffset(months=m)) for m in MONATE]
    for name, m, tag in stichtage:
        erreicht = tag <= heute
        s = {"name": name, "monate": m, "datum": tag.strftime("%Y-%m-%d"), "erreicht": bool(erreicht)}
        if erreicht:
            for art in ("paar", "waehrung"):
                s[art] = {str(h): kennzahlen(log, art, h, tag) for h in HORIZONTE}
        out["stichtage"].append(s)
    return out


def lauf(heute=None, fak=None, kurse=None, pfad=None):
    heute = pd.Timestamp.now().normalize() if heute is None else pd.Timestamp(heute).normalize()
    fak = fk.lies() if fak is None else fak
    kurse = lies_kurse() if kurse is None else kurse
    n_neu = erfassen(fak, heute, pfad)
    n_aus = auswerten(kurse, pfad)
    return n_neu, n_aus, zusammenfassung(heute, pfad)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    n_neu, n_aus, z = lauf()
    print(f"Neu erfasst: {n_neu}, neu ausgewertet: {n_aus}, Beginn: {z['beginn']}, nächste Erfassung: {z['naechste_erfassung']}")
    if z["diese_woche"]:
        print(f"Signale vom {z['diese_woche']['freitag']}: " + ", ".join(s["signal"] for s in z["diese_woche"]["signale"]))
