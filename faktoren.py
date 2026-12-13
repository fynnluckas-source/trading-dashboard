r"""Etappe Z2: Die 11 Faktoren des Fundamental-Scores, jede Woche als Rang über die 8 Währungen (Prüfprotokoll Abschnitt 4).

Stichtag ist jeweils ein Freitag. Es zählt nur, was bis Freitag 23:59 UTC veröffentlicht war (Spalte verfuegbar_ab in fx_daten,
bei COT der Montag nach der Freitags-Veröffentlichung, bei Leitzinsen Wirksamkeit + 2 Tage).

Rang: höchster Rohwert = stärkste Währung. Skaliert auf -1 (schwächste) bis +1 (stärkste), gleiche Rohwerte teilen sich den Rang.
Fehlt einer Währung ein Wert, wird über die übrigen gerangt und sie bekommt keinen Wert (zählt im Score als 0).
Ein Faktor zählt in einer Woche nur, wenn mindestens 6 der 8 Währungen einen Wert haben.

Faktoren (Rohwert, Vorzeichen so, dass hoch = stark):
  carry            Leitzins (Euro: EZB-Einlagesatz)
  zb               Zentralbank-Bias, Punkte nach Fynns Regel (modell.punkte_zb): Zinspfad 3 und 6 Monate, Mehrheitsregel
  zinsrichtung     Änderung der 2-jährigen Rendite über 3 Monate, NZD mit dem 3-Monats-Zins (Änderungsprotokoll 09.12.2026)
  momentum         Kursentwicklung gegen USD über 3 und 12 Monate, jeweils ohne den letzten Monat. Beide Ränge gemittelt.
  bewertung        Abweichung des realen effektiven Kurses vom Durchschnitt der letzten 60 Monate, umgedreht (billig = stark)
  inflation        Inflation minus Inflationsziel der Notenbank
  arbeit           Änderung der Arbeitslosenquote über 6 Monate, umgedreht (sinkend = stark)
  bip              Wachstum zum eigenen 10-Jahres-Median plus Veränderung zu 2 Quartalen vorher
  leistungsbilanz  Durchschnitt der letzten 4 Quartale in Prozent der Wirtschaftsleistung
  cot              Punkte nach Fynns Regel (modell.punkte_cot): Commercials-Index 52 Wochen und 4-Wochen-Trend. USD = Dollar-Index-Kontrakt.
  saison           Punkte nach Fynns Regel (modell.punkte_saison): Winrate und Sharpe der nächsten 21 Tage ab Montag,
                   15 abgeschlossene Jahre, Kurse wie in "Dein Modell" (kurse_tag.csv, USD = Dollar-Index)
Gleichgewichteter Score (Haupthypothese): Summe der 11 skalierten Ränge geteilt durch 11.

Datei: daten/fx_faktoren.csv, eine Zeile je Freitag und Währung. Spalten <faktor> (skaliert) und <faktor>_roh (Rohwert).

Start:  .venv/Scripts/python.exe faktoren.py          (rechnet alle Freitage neu, speichert und zeigt die letzte Woche)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import fx_daten as fx

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "fx_faktoren.csv"
WAEHRUNGEN = fx.WAEHRUNGEN
FAKTOREN = [
    ("carry", "Carry (Leitzins)"),
    ("zb", "Zentralbank-Bias"),
    ("zinsrichtung", "Zinsrichtung (2-Jahres-Rendite, 3 Monate)"),
    ("momentum", "Momentum 3 und 12 Monate"),
    ("bewertung", "Bewertung (realer Kurs, 5 Jahre)"),
    ("inflation", "Inflation zum Ziel"),
    ("arbeit", "Arbeitsmarkt (6 Monate)"),
    ("bip", "BIP (Trend und Richtung)"),
    ("leistungsbilanz", "Leistungsbilanz"),
    ("cot", "COT Commercials"),
    ("saison", "Saisonalität (Fynns Regel)"),
]
KEYS = [k for k, _ in FAKTOREN]
MIN_WAEHRUNGEN = 6
ERSTER_FREITAG = "2009-07-03"
MARKT = {"USD": "DX", "EUR": "6E", "GBP": "6B", "JPY": "6J", "CHF": "6S", "AUD": "6A", "NZD": "6N", "CAD": "6C"}
LAND = fx.BIS_CODE
COT_LAG = 6                 # Bericht vom Dienstag, veröffentlicht Freitag, gilt ab Montag = Dienstag + 6 Tage
# Live-Anzeige (Änderungsprotokoll 09.12.2026): ab diesem Freitag zählt der Bericht schon am Freitag seiner Veröffentlichung
# (Dienstag + 3), sobald er geladen ist. Fehlt er noch, bleibt automatisch der vorige. Ältere Freitage (Z3-Prüfung) unverändert.
COT_LAG_LIVE = 3
LIVE_AB = pd.Timestamp("2026-11-27")
SAISON_TAGE = 21            # wie in "Dein Modell"
SAISON_JAHRE = 15
# höchstes erlaubtes Alter der jüngsten Beobachtung am Stichtag (Tage), sonst gilt der Wert als fehlend
MAX_ALTER = {"zinsrichtung": 70, "bewertung": 100, "inflation": 200, "arbeit": 200, "bip": 300, "leistungsbilanz": 330, "cot": 21}
TAG = pd.Timedelta(days=1)


# ---------------------------------------------------------------- Rang

def rang_skaliert(roh):
    """Rohwerte je Währung -> skalierter Rang (-1 schwächste bis +1 stärkste). Fehlende bleiben NaN.
    Weniger als MIN_WAEHRUNGEN Werte: alles NaN."""
    s = pd.Series(roh, dtype=float).reindex(WAEHRUNGEN)
    da = s.dropna()
    if len(da) < MIN_WAEHRUNGEN:
        return pd.Series(np.nan, index=WAEHRUNGEN)
    n = len(da)
    r = da.rank(method="average")
    return ((r - (n + 1) / 2) / ((n - 1) / 2)).reindex(WAEHRUNGEN)


def score(tabelle):
    """Gleichgewichteter Score: Summe der skalierten Ränge (fehlend = 0) geteilt durch die Zahl der Faktoren."""
    return tabelle[KEYS].fillna(0).sum(axis=1) / len(KEYS)


# ---------------------------------------------------------------- Daten vorbereiten

def _reihe_bekannt(datum, verfuegbar, wert):
    """Sortierte Arrays für schnelle Stichtag-Abfragen. verfuegbar wird monoton gemacht (spätere Zeile nie früher bekannt)."""
    o = np.argsort(datum.values, kind="stable")
    d = pd.DatetimeIndex(datum.values[o])
    v = pd.DatetimeIndex(np.maximum.accumulate(verfuegbar.values[o]))
    return d, v, np.asarray(wert.values[o], dtype=float)


def bereite_vor(kurse=None, leitzins=None, renditen=None, real=None, makro=None, cot=None, saison_kurse=None):
    """Alle Eingangsdaten in eine Form bringen, die je Freitag schnell abgefragt werden kann."""
    import kennzahlen as kz
    import kurse as kurse_modul
    kurse = fx.lies_kurse() if kurse is None else kurse
    leitzins = fx.lies_leitzinsen() if leitzins is None else leitzins
    renditen = fx.lies_renditen() if renditen is None else renditen
    real = fx.lies_real() if real is None else real
    makro = fx.makro_mit_zeitstempel() if makro is None else makro
    if cot is None:
        legacy = pd.read_csv(DATEN / "cot_legacy.csv", parse_dates=["datum"])
        tff = pd.read_csv(DATEN / "cot_tff.csv", parse_dates=["datum"])
        cot = kz.kennzahlen(legacy, tff)
    saison_kurse = kurse_modul.lade() if saison_kurse is None else saison_kurse

    usd_wert = pd.DataFrame({w: (kurse["USD"] if w == "EUR" else kurse["USD"] / kurse[w]) for w in WAEHRUNGEN if w != "USD"})
    usd_wert["USD"] = 1.0
    zr = {}
    for w in WAEHRUNGEN:
        laufzeit = "3M" if w == "NZD" else "2J"
        g = renditen[(renditen["waehrung"] == w) & (renditen["laufzeit"] == laufzeit)]
        zr[w] = _reihe_bekannt(g["datum"], g["verfuegbar_ab"], g["wert"])
    mk = {}
    for (w, groesse), g in makro.groupby(["waehrung", "groesse"]):
        mk[(w, groesse)] = _reihe_bekannt(g["periode"], g["verfuegbar_ab"], g["wert"])
    comm = cot[cot["gruppe"] == "comm"].sort_values("datum")
    cot_m = {m: g.reset_index(drop=True) for m, g in comm.groupby("markt")}
    return {"usd_wert": usd_wert[WAEHRUNGEN].sort_index(), "leitzins": leitzins[WAEHRUNGEN].sort_index(), "zr": zr,
            "real": real.sort_index(), "mk": mk, "cot": cot_m, "saison_kurse": saison_kurse}


# ---------------------------------------------------------------- einzelne Faktoren

def _am(s, t):
    """Letzter Wert einer Reihe am oder vor t (NaN, wenn es keinen gibt)."""
    v = s.asof(t)
    return np.nan if v is None else float(v)


def f_carry(d, freitag):
    bis = freitag - d.get("leitzins_lag", fx.LEITZINS_LAG) * TAG
    return {w: _am(d["leitzins"][w], bis) for w in WAEHRUNGEN}


def zinspfad(d, freitag):
    """Je Währung (Änderung 3 Monate, Änderung 3 Monate davor), nur mit am Freitag bekannten Leitzinsen."""
    import modell
    jetzt_t = freitag - d.get("leitzins_lag", fx.LEITZINS_LAG) * TAG
    aus = {}
    for w in WAEHRUNGEN:
        s = d["leitzins"][w]
        jetzt, v3, v6 = _am(s, jetzt_t), _am(s, jetzt_t - pd.DateOffset(months=3)), _am(s, jetzt_t - pd.DateOffset(months=6))
        aus[w] = (round(jetzt - v3, 4) if np.isfinite(jetzt) and np.isfinite(v3) else None,
                  round(v3 - v6, 4) if np.isfinite(v3) and np.isfinite(v6) else None)
    return aus


def f_zb(d, freitag):
    import modell
    pfad = zinspfad(d, freitag)
    n_hoch = sum(1 for d3, _ in pfad.values() if d3 is not None and d3 > 1e-9)
    n_tief = sum(1 for d3, _ in pfad.values() if d3 is not None and d3 < -1e-9)
    return {w: (np.nan if d3 is None else float(modell.punkte_zb(d3, davor, n_hoch, n_tief))) for w, (d3, davor) in pfad.items()}


def _bekannt(reihe, freitag):
    """Anzahl der am Freitag bekannten Beobachtungen einer vorbereiteten Reihe."""
    return int(np.searchsorted(reihe[1].values, np.datetime64(freitag), side="right"))


def aenderung_bekannt(reihe, freitag, monate, max_alter, toleranz_tage=20):
    """Jüngster bekannter Wert minus Wert `monate` vor dessen Beobachtungsdatum (beide am Freitag bekannt)."""
    datum, _, wert = reihe
    k = _bekannt(reihe, freitag)
    if k == 0 or (freitag - datum[k - 1]).days > max_alter:
        return np.nan
    ziel = datum[k - 1] - pd.DateOffset(months=monate)
    if datum[k - 1].is_month_end:
        ziel = ziel + pd.offsets.MonthEnd(0)       # Monats- und Quartalsdaten: 30.06. minus 6 Monate = 31.12., nicht 30.12.
    j =int(np.searchsorted(datum.values[:k], np.datetime64(ziel), side="right")) - 1
    if j < 0 or (ziel - datum[j]).days > toleranz_tage:
        return np.nan
    return float(wert[k - 1] - wert[j])


def f_zinsrichtung(d, freitag):
    return {w: aenderung_bekannt(d["zr"][w], freitag, 3, MAX_ALTER["zinsrichtung"]) for w in WAEHRUNGEN}


def momentum_roh(d, freitag):
    """Log-Rendite gegen USD (in %) von 12 bzw. 3 Monaten bis 1 Monat vor dem Freitag."""
    p = d["usd_wert"]
    t1 = freitag - pd.DateOffset(months=1)
    aus = {}
    for monate in (3, 12):
        t0 = freitag - pd.DateOffset(months=monate)
        aus[monate] = {w: float(np.log(_am(p[w], t1) / _am(p[w], t0)) * 100) for w in WAEHRUNGEN}
    return aus


def f_momentum(d, freitag):
    m = momentum_roh(d, freitag)
    kombi = (rang_skaliert(m[3]) + rang_skaliert(m[12])) / 2
    return kombi.to_dict(), m


def f_bewertung(d, freitag):
    r = d["real"]
    bekannt = r[r["verfuegbar_ab"] <= freitag]
    if len(bekannt) < 48 or (freitag - bekannt.index[-1]).days > MAX_ALTER["bewertung"]:
        return {w: np.nan for w in WAEHRUNGEN}
    fuenf = bekannt.iloc[-60:]
    return {w: float(-(fuenf[w].iloc[-1] / fuenf[w].mean() - 1) * 100) for w in WAEHRUNGEN}


def _letzter(reihe, freitag, max_alter):
    k = _bekannt(reihe, freitag) if reihe is not None else 0
    if k == 0 or (freitag - reihe[0][k - 1]).days > max_alter:
        return None
    return reihe[0][:k], reihe[2][:k]


def f_inflation(d, freitag):
    import makro
    aus = {}
    for w in WAEHRUNGEN:
        x = _letzter(d["mk"].get((w, "inflation")), freitag, MAX_ALTER["inflation"])
        aus[w] = np.nan if x is None else float(x[1][-1] - makro.INFLATIONSZIEL[LAND[w]])
    return aus


def f_arbeit(d, freitag):
    aus = {}
    for w in WAEHRUNGEN:
        r = d["mk"].get((w, "arbeitslos"))
        v = np.nan if r is None else aenderung_bekannt(r, freitag, 6, MAX_ALTER["arbeit"], toleranz_tage=40)
        aus[w] = -v if np.isfinite(v) else np.nan
    return aus


def f_bip(d, freitag):
    aus = {}
    for w in WAEHRUNGEN:
        x = _letzter(d["mk"].get((w, "bip")), freitag, MAX_ALTER["bip"])
        if x is None or len(x[1]) < 3:
            aus[w] = np.nan
            continue
        perioden, werte = x
        zehn = werte[perioden > perioden[-1] - pd.DateOffset(years=10)]
        aus[w] = float((werte[-1] - np.median(zehn)) + (werte[-1] - werte[-3]))
    return aus


def f_leistungsbilanz(d, freitag):
    aus = {}
    for w in WAEHRUNGEN:
        x = _letzter(d["mk"].get((w, "leistungsbilanz")), freitag, MAX_ALTER["leistungsbilanz"])
        aus[w] = np.nan if x is None or len(x[1]) < 4 else float(np.mean(x[1][-4:]))
    return aus


def cot_lag(freitag):
    """Tage nach dem Dienstag-Stichtag, ab denen ein COT-Bericht für diesen Freitag zählt."""
    return COT_LAG_LIVE if pd.Timestamp(freitag) >= LIVE_AB else COT_LAG


def f_cot(d, freitag):
    import modell
    aus = {}
    for w in WAEHRUNGEN:
        g = d["cot"].get(MARKT[w])
        if g is None:
            aus[w] = np.nan
            continue
        bekannt = g[g["datum"] + cot_lag(freitag) * TAG <= freitag]
        if bekannt.empty or (freitag - bekannt["datum"].iloc[-1]).days > MAX_ALTER["cot"] or pd.isna(bekannt["idx52"].iloc[-1]):
            aus[w] = np.nan
            continue
        aus[w] = float(modell.punkte_cot(bekannt["idx52"].iloc[-1], modell.veraenderung(bekannt, modell.COT_WOCHEN)))
    return aus


def f_saison(d, freitag):
    import modell
    import saisonalitaet
    start = freitag + 3 * TAG                      # Einstieg Montag
    ende = start + SAISON_TAGE * TAG
    aus = {}
    for w in WAEHRUNGEN:
        s = d["saison_kurse"][MARKT[w]]
        z = saisonalitaet.zeitraum(s[s.index <= freitag], (start.month, start.day), (ende.month, ende.day),
                                   SAISON_JAHRE, freitag.year - 1)
        aus[w] = np.nan if z["winrate"] is None or z["sharpe"] is None else float(modell.punkte_saison(z["winrate"], z["sharpe"]))
    return aus


ROH = {"carry": f_carry, "zb": f_zb, "zinsrichtung": f_zinsrichtung, "bewertung": f_bewertung, "inflation": f_inflation,
       "arbeit": f_arbeit, "bip": f_bip, "leistungsbilanz": f_leistungsbilanz, "cot": f_cot, "saison": f_saison}


# ---------------------------------------------------------------- Woche und Historie

def woche(d, freitag):
    """Alle Faktoren an einem Freitag. Rückgabe: Tabelle mit 8 Zeilen (Währungen)."""
    freitag = pd.Timestamp(freitag).normalize()
    if freitag.weekday() != 4:
        raise ValueError(f"{freitag.date()} ist kein Freitag")
    t = pd.DataFrame(index=pd.Index(WAEHRUNGEN, name="waehrung"))
    for key in KEYS:
        if key == "momentum":
            kombi, m = f_momentum(d, freitag)
            t["momentum_roh"] = pd.Series(kombi)
            t["momentum_3m"], t["momentum_12m"] = pd.Series(m[3]), pd.Series(m[12])
        else:
            t[f"{key}_roh"] = pd.Series(ROH[key](d, freitag))
        t[key] = rang_skaliert(t[f"{key}_roh"])
    t["score"] = score(t)
    t.insert(0, "freitag", freitag)
    return t.reset_index()


def freitage(bis=None, ab=ERSTER_FREITAG):
    bis = pd.Timestamp(bis) if bis is not None else fx._heute()
    return pd.date_range(ab, bis, freq="W-FRI")


def historie(d=None, bis=None, ab=ERSTER_FREITAG):
    """Ohne explizite Eingaben mit H2-Schutz. A1 übergibt seinen eingefrorenen Regelsatz."""
    if d is None:
        import rueckblick
        return rueckblick.historie(freitage(bis, ab))
    return pd.concat([woche(d, f) for f in freitage(bis, ab)], ignore_index=True)


def lade():
    """Alle Freitage neu rechnen und speichern."""
    df = historie(d=bereite_vor())  # A1-v1 und registrierte Prüfung unverändert
    DATEN.mkdir(exist_ok=True)
    df.to_csv(PFAD, index=False, float_format="%.5g", date_format="%Y-%m-%d")
    return df


def lies():
    return pd.read_csv(PFAD, parse_dates=["freitag"])


def abdeckung(df):
    """Je Jahr und Faktor: Anteil der Wochen, in denen der Faktor zählt (mindestens 6 Währungen mit Wert)."""
    wochen = df.groupby("freitag")[KEYS].apply(lambda g: g.notna().any())
    return wochen.groupby(wochen.index.year).mean().round(2)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    df = lade()
    print(f"Gespeichert: {PFAD} ({df['freitag'].nunique()} Freitage, {df['freitag'].min().date()} bis {df['freitag'].max().date()})")
    print("\nAbdeckung je Jahr (Anteil der Wochen, in denen der Faktor zählt):")
    print(abdeckung(df).to_string())
    letzte = df[df["freitag"] == df["freitag"].max()].set_index("waehrung")
    print(f"\nLetzte Woche {letzte['freitag'].iloc[0].date()} (skaliert -1 bis +1, sortiert nach Score):")
    print(letzte[KEYS + ["score"]].sort_values("score", ascending=False).round(2).to_string())
