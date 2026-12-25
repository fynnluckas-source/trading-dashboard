r"""Verbesserungsplan 8d: Ampel und stärkste Paare regelgetreu testen, genau nach PRUEFPROTOKOLL_T2.md (eingefroren 13.12.2026).

Signale    jeder Freitag, Faktoren über die Rückrechnung H2 (faktoren.historie()), Ampel und Paare wie die Seite (A1-v1,
           fundamental_seite.stimmung und .paare). Drei Gruppen: T = die bis zu 3 Paare unter "Stärkste Paare der Woche",
           K = alle klaren Paare, E = alle "eher"-Paare.
Handel     Einstieg erstes EZB-Fixing ab Montag nach dem Freitag, Ausstieg erstes Fixing ab Montag + 7, 14 oder 28 Tagen.
Rendite    Log-Kursänderung in Signalrichtung plus Zinsdifferenz der Leitzinsen (am Einstieg) × Kalendertage / 360,
           minus Spread (1,0 / 1,5 / 3,0 Pips je Paarklasse) und 0,5 % pro Jahr Swap-Aufschlag. Alles in Prozent.
Woche      Durchschnitt der Trades einer Gruppe, jede Signalwoche gleich gewichtet. Wochen ohne Paar zählen nicht.
Test       Haupthypothese: Gruppe T, 4 Wochen, nach Kosten, Signale 2011 bis 2025. Kreis-Block-Bootstrap über Wochen
           (Blöcke 13, 9.999 Ziehungen, Startwert 20261213). Bestanden, wenn die einseitige 95-%-Untergrenze über 0 liegt.
           Nebenauswertungen mit Holm-Korrektur, darunter der unbenutzte Zeitraum Juli 2009 bis Dezember 2010.
Vorwärts   ab dem 11.12.2026 aus dem Faktor-Archiv (daten/ampel_faktoren.csv), kein Einstieg vor der Erfassung.
Vergleich  (8e) Carry, Momentum, Makro und Score Z3 mit derselben Top-3-Bildung (3 stärkste gegen 3 schwächste, davon die 3 Paare
           mit dem größten Abstand), Unterschied Ampel minus Variante je Woche, gleicher Bootstrap, Holm.

A2         (PRUEFPROTOKOLL_A2.md, ab 13.12.2026) Der Vorwärtsteil läuft für die bereinigte Ampel A2-v1 genauso, aus ihren
           eigenen Archivzeilen, ab dem Signal-Freitag 18.12.2026. Dazu der Unterschied A2 minus A1 je Woche (4 Wochen, nach
           Kosten); Bootstrap-Zahlen erst ab 26 gemeinsamen Wochen (Zwischenstand nach Protokoll).

Ausgabe: daten/pruefung_t2.json und ein Textbericht.
Start:   .venv/Scripts/python.exe pruefung_t2.py
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import ampel_a2
import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_score as ps

HIER = Path(__file__).parent
DATEN = HIER / "daten"
PFAD = DATEN / "pruefung_t2.json"
ARCHIV = DATEN / "ampel_faktoren.csv"
W = fx.WAEHRUNGEN
TAG = pd.Timedelta(days=1)

PROTOKOLL = "PRUEFPROTOKOLL_T2.md"
REGEL = "A1-v1"
GRUPPEN = ("T", "K", "E")
HORIZONTE = (1, 2, 4)                # Wochen
HAUPT_WOCHEN = 4
SIGNAL_AB, ENDE = "2011-01-01", "2025-12-31"
UNBENUTZT = (fk.ERSTER_FREITAG, "2010-12-31")
TEILZEITRAEUME = (("2011-01-01", "2017-12-31"), ("2018-01-01", "2025-12-31"))
BLOCK = 13
ZIEHUNGEN = 9999
SEED = 20261213
ALPHA = 0.05
SPAETER_TAGE = 7
MARKT_KEYS = ["carry", "zb", "zinsrichtung", "momentum", "cot", "saison"]
VORWAERTS_AB = "2026-12-11"
FIXING_UHR = "14:15"                 # deutsche Zeit
FIXING_ZONE = "Europe/Berlin"

SPREAD_ENG = {"EUR/USD", "USD/JPY"}                                         # 1,0 Pip
SPREAD_HAUPT = {"GBP/USD", "AUD/USD", "NZD/USD", "USD/CAD", "USD/CHF", "EUR/GBP", "EUR/JPY"}   # 1,5 Pips
SPREAD_KREUZ = 3.0
SWAP_AUFSCHLAG = 0.005               # 0,5 % pro Jahr
HOHE_KOSTEN = {"spread_faktor": 2.0, "aufschlag": 0.015}


# ---------------------------------------------------------------- Kosten

def spread_pips(paar):
    return 1.0 if paar in SPREAD_ENG else 1.5 if paar in SPREAD_HAUPT else SPREAD_KREUZ


def pip(paar):
    return 0.01 if paar.endswith("JPY") else 0.0001


# ---------------------------------------------------------------- Signale

def auswahl(t, keys=None, regel_keys=None):
    """Ein Freitag: Tabelle Währung x Faktor (skalierte Ränge). keys: nur diese Faktoren zählen (Variante Marktdaten).
    regel_keys: Faktoren der Regel (A1: fk.KEYS, A2: ampel_a2.KEYS).
    Rückgabe {Gruppe: [(paar, richtung), ...]} in der Reihenfolge der Seite."""
    regel_keys = fk.KEYS if regel_keys is None else regel_keys
    t = t.reindex(W).copy()
    if keys is not None:
        for k in regel_keys:
            if k not in keys:
                t[k] = np.nan
    st = {w: dict(fs.stimmung(t.loc[w], regel_keys), waehrung=w) for w in W}
    alle = fs.paare(list(st.values()))
    gedeckt = lambda p: all(st[w]["faktoren"] > 0 for w in p["paar"].split("/"))
    top = [p for p in alle[:fs.TOP_PAARE] if p["richtung"] != "neutral" and gedeckt(p)]
    return {"T": [(p["paar"], p["richtung"]) for p in top],
            "K": [(p["paar"], p["richtung"]) for p in alle if p["klar"]],
            "E": [(p["paar"], p["richtung"]) for p in alle if p["richtung"] != "neutral" and not p["klar"]]}


def signale(fak, keys=None, regel_keys=None):
    """Alle Freitage: Tabelle freitag, gruppe, paar, richtung. Dazu die Liste aller Freitage (auch ohne Paar)."""
    zeilen = []
    tage = []
    for f, t in fak.groupby("freitag"):
        f = pd.Timestamp(f)
        tage.append(f)
        for g, liste in auswahl(t.set_index("waehrung"), keys, regel_keys).items():
            zeilen += [(f, g, p, r) for p, r in liste]
    return pd.DataFrame(zeilen, columns=["freitag", "gruppe", "paar", "richtung"]), pd.DatetimeIndex(tage)


# ---------------------------------------------------------------- Handel

def paarkurse(kurse):
    return pd.DataFrame({p: fx.paar(kurse, p) for p in fx.PAARE}).dropna(how="all").sort_index()


def erstes_fixing(index, tag):
    """Erster Kurstag an oder nach `tag`, sonst None."""
    k = index.searchsorted(pd.Timestamp(tag), side="left")
    return index[k] if k < len(index) else None


def handel(sig, P, zins, wochen, spread_faktor=1.0, aufschlag=SWAP_AUFSCHLAG, einstieg_ab=None):
    """Je Signalzeile ein Trade. sig braucht freitag, paar, richtung (optional einstieg_ab je Zeile).
    Ergebnis in Prozent: kurs, zins (Zinsdifferenz), kosten (Spread + Aufschlag), brutto = kurs + zins, netto = brutto - kosten.
    Trades, deren Ausstieg noch nicht in den Daten liegt, fehlen."""
    z = zins[W].sort_index().ffill()
    aus = []
    for row in sig.itertuples(index=False):
        montag = pd.Timestamp(row.freitag) + 3 * TAG
        ab = getattr(row, "einstieg_ab", None)
        e = erstes_fixing(P.index, montag if ab is None or pd.isna(ab) else max(montag, pd.Timestamp(ab)))
        a = erstes_fixing(P.index, montag + 7 * wochen * TAG)
        if e is None or a is None or a <= e:
            continue
        p0, p1 = P.at[e, row.paar], P.at[a, row.paar]
        vz = 1 if row.richtung == "long" else -1
        basis, gegen = row.paar.split("/")
        kauf, verkauf = (basis, gegen) if vz == 1 else (gegen, basis)
        zs = z.iloc[max(z.index.searchsorted(e, side="right") - 1, 0)]
        tage = (a - e).days
        kurs = vz * np.log(p1 / p0)
        zinsdiff = (zs[kauf] - zs[verkauf]) / 100 * tage / 360
        kosten = spread_faktor * spread_pips(row.paar) * pip(row.paar) / p0 + aufschlag * tage / 360
        aus.append((row.freitag, row.gruppe, row.paar, row.richtung, e, a, tage,
                    100 * kurs, 100 * zinsdiff, 100 * kosten))
    t = pd.DataFrame(aus, columns=["freitag", "gruppe", "paar", "richtung", "einstieg", "ausstieg", "tage", "kurs", "zins", "kosten"])
    t["brutto"] = t["kurs"] + t["zins"]
    t["netto"] = t["brutto"] - t["kosten"]
    return t


# ---------------------------------------------------------------- Statistik

def statistik(woche, alle_freitage=None, block=BLOCK, ziehungen=ZIEHUNGEN, seed=SEED, alpha=ALPHA):
    """woche: DataFrame je Signalwoche mit brutto, netto (Prozent) und trades. Bootstrap auf netto."""
    x = woche["netto"].to_numpy(float)
    boot = ps.block_bootstrap(x, min(block, len(x)), ziehungen, seed)    # Kurzreihen nur in Tests
    erg = {
        "wochen": int(len(x)), "trades": int(woche["trades"].sum()),
        "mittel_brutto_pct": round(float(woche["brutto"].mean()), 4),
        "mittel_netto_pct": round(float(x.mean()), 4),
        "treffer_wochen": round(float((x > 0).mean()), 3),
        "spanne_pct": [round(float(np.quantile(boot, 0.025)), 4), round(float(np.quantile(boot, 0.975)), 4)],
        "untergrenze_pct": round(float(np.quantile(boot, alpha)), 4),
        "p_einseitig": round(float((boot <= 0).mean()), 4),
    }
    if alle_freitage is not None:
        erg["wochen_ohne_paar"] = int(len(alle_freitage) - len(x))
    return erg


def je_woche(tr):
    g = tr.groupby("freitag")
    return pd.DataFrame({"brutto": g["brutto"].mean(), "netto": g["netto"].mean(), "trades": g.size()})


def zeitraum(df, von, bis, spalte="freitag"):
    s = pd.to_datetime(df[spalte]) if spalte in getattr(df, "columns", []) else df.index
    return df[(s >= pd.Timestamp(von)) & (s <= pd.Timestamp(bis))]


def gruppe(tr, tage, g, von=SIGNAL_AB, bis=ENDE):
    t = zeitraum(tr[tr["gruppe"] == g], von, bis)
    alle = tage[(tage >= pd.Timestamp(von)) & (tage <= pd.Timestamp(bis))]
    return statistik(je_woche(t), alle), t


# ---------------------------------------------------------------- Faktoren

def faktoren_spaeter(bis=ENDE, tage=SPAETER_TAGE):
    """Variante "später bekannt": Makrowerte, reale Wechselkurse und COT `tage` Tage später (Änderungsprotokoll 13.12.2026)."""
    m = fx.makro_mit_zeitstempel()
    m["verfuegbar_ab"] = m["verfuegbar_ab"] + tage * TAG
    r = fx.lies_real()
    r["verfuegbar_ab"] = r["verfuegbar_ab"] + tage * TAG
    alt = fk.COT_LAG
    try:
        fk.COT_LAG = alt + tage
        return fk.historie(d=fk.bereite_vor(makro=m, real=r), bis=bis)
    finally:
        fk.COT_LAG = alt


def abdeckung(fak):
    voll = fak.groupby("freitag")[fk.KEYS].apply(lambda g: g.notna().any().all())
    ab = voll[voll].index.min()
    return {"freitage": int(len(voll)), "alle_11_faktoren": int(voll.sum()),
            "erster_voller_freitag": None if pd.isna(ab) else ab.strftime("%Y-%m-%d"),
            "min_waehrungen_je_faktor": {k: int(v) for k, v in fak.groupby("freitag")[fk.KEYS].count().min().items()}}


# ---------------------------------------------------------------- Vorwärtsteil

def fixing_zeit(tag):
    """Zeitpunkt (UTC) des EZB-Fixings an einem Kurstag."""
    return pd.Timestamp(f"{pd.Timestamp(tag):%Y-%m-%d} {FIXING_UHR}").tz_localize(FIXING_ZONE).tz_convert("UTC")


REGELN = {REGEL: (fk.KEYS, VORWAERTS_AB), ampel_a2.REGEL: (ampel_a2.KEYS, ampel_a2.VORWAERTS_AB)}


def vorwaerts_signale(archiv, kurstage, ab=None, regel=REGEL):
    """Aus dem Faktor-Archiv je Signal-Freitag den jüngsten Stand vor dem Einstieg. Einstieg nie vor der Erfassung.
    kurstage: bekannte Fixing-Tage (für Feiertage); fehlt das Fixing noch, zählt der Kalendertag ab Montag."""
    keys, start = REGELN[regel]
    ab = start if ab is None else ab
    a = archiv[(archiv["regel"] == regel) & (pd.to_datetime(archiv["signal_freitag"]) >= pd.Timestamp(ab))].copy()
    a["um"] = pd.to_datetime(a["aufgenommen_um"], utc=True)
    a["rang"] = pd.to_numeric(a["rang"], errors="coerce")
    zeilen = []
    for f, g in a.groupby("signal_freitag"):
        f = pd.Timestamp(f)
        erste = g["um"].min()
        tag = f + 3 * TAG
        while True:                                   # erstes Fixing, das nicht vor der ersten Erfassung liegt
            kandidat = erstes_fixing(kurstage, tag)
            kandidat = tag if kandidat is None else kandidat
            if fixing_zeit(kandidat) >= erste:
                break
            tag = kandidat + TAG
        einstieg = kandidat
        stand = g[g["um"] <= fixing_zeit(einstieg)]["um"].max()
        t = g[g["um"] == stand].pivot(index="waehrung", columns="faktor", values="rang").reindex(index=W, columns=keys)
        for gr, liste in auswahl(t, regel_keys=keys).items():
            zeilen += [(f, gr, p, r, einstieg, stand.strftime("%Y-%m-%dT%H:%MZ")) for p, r in liste]
    return pd.DataFrame(zeilen, columns=["freitag", "gruppe", "paar", "richtung", "einstieg_ab", "stand"])


def vorwaerts(archiv=None, kurse=None, zins=None, regel=REGEL, trades=None):
    """trades: optional ein Dict, in das je Horizont die abgeschlossenen Top-Trades gelegt werden (für den A2-Vergleich)."""
    archiv = pd.read_csv(ARCHIV, dtype=str, keep_default_na=False) if archiv is None else archiv
    kurse = fx.lies_kurse() if kurse is None else kurse
    zins = fx.lies_leitzinsen() if zins is None else zins
    P = paarkurse(kurse)
    sig = vorwaerts_signale(archiv, P.index, regel=regel)
    offen = sig[sig["gruppe"] == "T"]
    erg = {"regel": regel, "ab": REGELN[regel][1],
           "signale": [{"freitag": r.freitag.strftime("%Y-%m-%d"), "paar": r.paar, "richtung": r.richtung,
                        "einstieg_ab": r.einstieg_ab.strftime("%Y-%m-%d"), "stand": r.stand} for r in offen.itertuples()]}
    for h in HORIZONTE:
        tr = handel(sig, P, zins, h)
        t = tr[tr["gruppe"] == "T"]
        if trades is not None:
            trades[h] = t
        erg[f"{h}w"] = {"abgeschlossen": int(len(t)), "wochen": int(t["freitag"].nunique()),
                        "mittel_netto_pct": round(float(je_woche(t)["netto"].mean()), 4) if len(t) else None}
    return erg


A2_MIN_WOCHEN = 26                        # Zwischenstand nach PRUEFPROTOKOLL_A2.md, 5


def a2_unterschied(t_a2, t_a1, min_wochen=A2_MIN_WOCHEN):
    """A2 minus A1 je gemeinsamer Signalwoche (Top-Auswahl, 4 Wochen, nach Kosten). Bootstrap erst ab min_wochen."""
    a, b = je_woche(t_a2), je_woche(t_a1)
    gemeinsam = a.index.intersection(b.index)
    d = pd.DataFrame({"brutto": a.loc[gemeinsam, "brutto"] - b.loc[gemeinsam, "brutto"],
                      "netto": a.loc[gemeinsam, "netto"] - b.loc[gemeinsam, "netto"], "trades": 0})
    aus = {"wochen": int(len(d)), "mittel_netto_pct": round(float(d["netto"].mean()), 4) if len(d) else None,
           "gleiche_paare_wochen": int(sum(set(zip(t_a2[t_a2["freitag"] == f]["paar"], t_a2[t_a2["freitag"] == f]["richtung"]))
                                           == set(zip(t_a1[t_a1["freitag"] == f]["paar"], t_a1[t_a1["freitag"] == f]["richtung"]))
                                           for f in gemeinsam))}
    if len(d) >= min_wochen:
        st = statistik(d)
        aus.update({k: st[k] for k in ("spanne_pct", "untergrenze_pct", "p_einseitig")})
    return aus


def vorwaerts_a2(archiv=None, kurse=None, zins=None):
    """Vorwärtsteil der Ampel A2 und der Unterschied zu A1 auf denselben Signalwochen (ab dem A2-Start)."""
    archiv = pd.read_csv(ARCHIV, dtype=str, keep_default_na=False) if archiv is None else archiv
    kurse = fx.lies_kurse() if kurse is None else kurse
    zins = fx.lies_leitzinsen() if zins is None else zins
    tr_a2, tr_a1 = {}, {}
    erg = vorwaerts(archiv, kurse, zins, ampel_a2.REGEL, tr_a2)
    vorwaerts(archiv, kurse, zins, REGEL, tr_a1)
    a1 = tr_a1[HAUPT_WOCHEN]
    a1 = a1[a1["freitag"] >= pd.Timestamp(ampel_a2.VORWAERTS_AB)]
    erg["a2_minus_a1_4w"] = a2_unterschied(tr_a2[HAUPT_WOCHEN], a1)
    return erg


# ---------------------------------------------------------------- Vergleich mit einfachen Varianten (Abschnitt 8, Punkt 8e)

MAKRO_KEYS = ["inflation", "arbeit", "bip", "leistungsbilanz"]
VARIANTEN = {"carry": "Carry (Leitzins)", "momentum": "Momentum", "makro": "Makro", "score": "Score Z3"}


def variante_werte(t, name):
    """Ein Freitag (Währung als Index): ein Wert je Währung, höher = stärker. Fehlt er, nimmt die Währung nicht teil."""
    if name == "makro":
        return t[MAKRO_KEYS].astype(float).mean(axis=1, skipna=True)
    return t[name].astype(float)


def variante_auswahl(werte, n=fs.TOP_PAARE):
    """3 stärkste gegen 3 schwächste Währungen (9 Paare), davon die n mit dem größten Abstand. Gleichstände: bei Währungen
    das Alphabet, bei Paaren das Alphabet des Paarnamens. Richtung: stark gegen schwach. Rückgabe [(paar, richtung)]."""
    s = pd.Series(werte, dtype=float).dropna()
    if len(s) < 6:
        return []
    o = sorted(s.items(), key=lambda x: (-x[1], x[0]))
    stark, schwach = o[:3], o[-3:]
    kandidaten = []
    for a, va in stark:
        for b, vb in schwach:
            name = f"{a}/{b}" if f"{a}/{b}" in fx.PAARE else f"{b}/{a}"
            kandidaten.append((-(va - vb), name, "long" if name.startswith(a + "/") else "short"))
    return [(name, r) for _, name, r in sorted(kandidaten)[:n]]


def varianten_signale(fak):
    zeilen = []
    for f, t in fak.groupby("freitag"):
        t = t.set_index("waehrung").reindex(W)
        for v in VARIANTEN:
            zeilen += [(pd.Timestamp(f), v, p, r) for p, r in variante_auswahl(variante_werte(t, v))]
    return pd.DataFrame(zeilen, columns=["freitag", "gruppe", "paar", "richtung"])


def belegt_besser(unterschied, alpha=ALPHA):
    """Nebenvergleich nach PRUEFPROTOKOLL_T2 Abschnitt 8: belegt besser nur mit Holm-korrigiertem einseitigem p unter alpha.
    Die unkorrigierte Untergrenze allein reicht nicht, weil vier Vergleiche gleichzeitig laufen."""
    return bool(unterschied["p_holm"] < alpha)


def vergleich(fak, P, zins, tage, ampel, wochen=HAUPT_WOCHEN, von=SIGNAL_AB, bis=ENDE):
    """Je Variante eigene Kennzahlen und der Wochen-Unterschied Ampel minus Variante (gemeinsame Wochen), Holm über alle."""
    tr = handel(varianten_signale(zeitraum(fak, von, bis)), P, zins, wochen)
    a = je_woche(zeitraum(ampel, von, bis))
    aus = {}
    for v in VARIANTEN:
        eigen, t = gruppe(tr, tage, v, von, bis)
        w = je_woche(t)
        gemeinsam = a.index.intersection(w.index)
        d = pd.DataFrame({"brutto": a.loc[gemeinsam, "brutto"] - w.loc[gemeinsam, "brutto"],
                          "netto": a.loc[gemeinsam, "netto"] - w.loc[gemeinsam, "netto"], "trades": 0})
        unterschied = statistik(d)
        unterschied.pop("trades")
        aus[v] = {"name": VARIANTEN[v], "eigen": eigen, "ampel_minus_variante": unterschied}
    angepasst = ps.holm({v: x["ampel_minus_variante"]["p_einseitig"] for v, x in aus.items()})
    for v in aus:
        aus[v]["ampel_minus_variante"]["p_holm"] = round(float(angepasst[v]), 4)
        aus[v]["ampel_besser"] = belegt_besser(aus[v]["ampel_minus_variante"])
    return aus


# ---------------------------------------------------------------- Auswertung

def code_stand():
    try:
        git = lambda *a: subprocess.run(["git", *a], cwd=HIER, capture_output=True, text=True, check=True).stdout.strip()
        lokal = git("status", "--porcelain", "--", Path(__file__).name)        # Prüfcode noch nicht committet
        return git("rev-parse", "--short=12", "HEAD") + ("+lokal" if lokal else "")
    except Exception:
        return None


def jahre(tr):
    w = je_woche(tr)
    g = w["netto"].groupby(w.index.year)
    return {int(j): {"wochen": int(len(v)), "mittel_netto_pct": round(float(v.mean()), 3)} for j, v in g}


def auswerten(fak=None, fak_spaeter=None, kurse=None, zins=None, archiv=None):
    fak = fk.historie(bis=ENDE) if fak is None else fak
    fak_spaeter = faktoren_spaeter() if fak_spaeter is None else fak_spaeter
    kurse = fx.lies_kurse() if kurse is None else kurse
    zins = fx.lies_leitzinsen() if zins is None else zins
    P = paarkurse(kurse)

    sig, tage = signale(fak)
    tr = {h: handel(sig, P, zins, h) for h in HORIZONTE}

    erg = {"version": "T2", "protokoll": PROTOKOLL, "regel": REGEL, "code_stand": code_stand(),
           "zeitraum": [SIGNAL_AB, ENDE], "abdeckung": abdeckung(fak), "einheit": "Prozent je Signalwoche"}

    haupt, t_haupt = gruppe(tr[HAUPT_WOCHEN], tage, "T")
    haupt["bestanden"] = bool(haupt["untergrenze_pct"] > 0)
    haupt["jahre"] = jahre(t_haupt)
    haupt["trefferquote_trades"] = round(float((t_haupt["netto"] > 0).mean()), 3)
    haupt["anteile_pct"] = {k: round(float(t_haupt[k].mean()), 4) for k in ("kurs", "zins", "kosten")}
    erg["haupt"] = haupt

    neben = {}
    for g in ("K", "E"):
        neben[f"{g}_4w"] = gruppe(tr[4], tage, g)[0]
    for h in (1, 2):
        for g in GRUPPEN:
            neben[f"{g}_{h}w"] = gruppe(tr[h], tage, g)[0]
    hoch = handel(sig[sig["gruppe"] == "T"], P, zins, HAUPT_WOCHEN, **HOHE_KOSTEN)
    neben["T_4w_hohe_kosten"] = gruppe(hoch, tage, "T")[0]
    for a, b in TEILZEITRAEUME:
        neben[f"T_4w_{a[:4]}-{b[:4]}"] = gruppe(tr[4], tage, "T", a, b)[0]
    sig_s, tage_s = signale(fak_spaeter)
    neben["T_4w_spaeter_bekannt"] = gruppe(handel(sig_s[sig_s["gruppe"] == "T"], P, zins, 4), tage_s, "T")[0]
    sig_m, _ = signale(fak, MARKT_KEYS)
    neben["T_4w_nur_marktdaten"] = gruppe(handel(sig_m[sig_m["gruppe"] == "T"], P, zins, 4), tage, "T")[0]
    unbenutzt, t_unb = gruppe(tr[4], tage, "T", *UNBENUTZT)
    unbenutzt["jahre"] = jahre(t_unb)
    neben["T_4w_unbenutzt_2009-2010"] = unbenutzt
    angepasst = ps.holm({k: v["p_einseitig"] for k, v in neben.items()})
    for k in neben:
        neben[k]["p_holm"] = round(float(angepasst[k]), 4)
    erg["neben"] = neben

    erg["vergleich"] = vergleich(fak, P, zins, tage, t_haupt)
    erg["seite"] = ("historisch gestützt" if haupt["bestanden"] and unbenutzt["mittel_netto_pct"] > 0
                    else "keine Vorhersagekraft belegt")
    try:
        erg["vorwaerts"] = vorwaerts(archiv, kurse, zins)
    except FileNotFoundError:
        erg["vorwaerts"] = None
    return erg


NAMEN = {"K_4w": "Klare Paare, 4 Wochen", "E_4w": "Eher-Paare, 4 Wochen",
         "T_1w": "Top-Auswahl, 1 Woche", "K_1w": "Klare Paare, 1 Woche", "E_1w": "Eher-Paare, 1 Woche",
         "T_2w": "Top-Auswahl, 2 Wochen", "K_2w": "Klare Paare, 2 Wochen", "E_2w": "Eher-Paare, 2 Wochen",
         "T_4w_hohe_kosten": "Top, 4 Wochen, höhere Kosten", "T_4w_2011-2017": "Top, 4 Wochen, 2011-2017",
         "T_4w_2018-2025": "Top, 4 Wochen, 2018-2025", "T_4w_spaeter_bekannt": "Top, 4 Wochen, Makro/COT 7 Tage später",
         "T_4w_nur_marktdaten": "Top, 4 Wochen, nur Marktdaten", "T_4w_unbenutzt_2009-2010": "Top, 4 Wochen, unbenutzt 07/2009-12/2010"}


def bericht(e):
    h = e["haupt"]
    z = [f"Prüfung T2 (Ampel {e['regel']}, {e['protokoll']}), Signale {e['zeitraum'][0][:4]} bis {e['zeitraum'][1][:4]}, "
         f"Code {e['code_stand']}",
         f"Abdeckung: {e['abdeckung']['alle_11_faktoren']} von {e['abdeckung']['freitage']} Freitagen mit allen 11 Faktoren, "
         f"ab {e['abdeckung']['erster_voller_freitag']}", "",
         f"HAUPTHYPOTHESE (Top-Auswahl, 4 Wochen, nach Kosten): {'BESTANDEN' if h['bestanden'] else 'NICHT BESTANDEN'}",
         f"  {h['wochen']} Wochen ({h['wochen_ohne_paar']} ohne Paar), {h['trades']} Trades",
         f"  Ø je Woche: vor Kosten {h['mittel_brutto_pct']:+.3f} %, nach Kosten {h['mittel_netto_pct']:+.3f} %",
         f"  davon Kurs {h['anteile_pct']['kurs']:+.3f} %, Zins {h['anteile_pct']['zins']:+.3f} %, Kosten {h['anteile_pct']['kosten']:.3f} % (je Trade)",
         f"  95-%-Spanne {h['spanne_pct'][0]:+.3f} % bis {h['spanne_pct'][1]:+.3f} %, Untergrenze einseitig {h['untergrenze_pct']:+.3f} %, "
         f"p = {h['p_einseitig']:.3f}",
         f"  Treffer: {h['treffer_wochen']:.0%} der Wochen, {h['trefferquote_trades']:.0%} der Trades",
         "  Jahre (Ø je Woche nach Kosten): " + " ".join(f"{j}:{v['mittel_netto_pct']:+.2f}" for j, v in h["jahre"].items()),
         "", "NEBENAUSWERTUNGEN (entscheiden nicht, p einseitig / nach Holm):"]
    for k, v in e["neben"].items():
        z.append(f"  {NAMEN.get(k, k):42s} {v['wochen']:4d} Wo  vor {v['mittel_brutto_pct']:+.3f} %  nach {v['mittel_netto_pct']:+.3f} %  "
                 f"Treffer {v['treffer_wochen']:.0%}  p {v['p_einseitig']:.3f} / {v['p_holm']:.3f}")
    if "vergleich" in e:
        z += ["", "VERGLEICH (Top-Auswahl je Variante, 4 Wochen, nach Kosten; Unterschied Ampel minus Variante, p / Holm):"]
        for v, x in e["vergleich"].items():
            g, u = x["eigen"], x["ampel_minus_variante"]
            z.append(f"  {x['name']:18s} {g['wochen']:4d} Wo  vor {g['mittel_brutto_pct']:+.3f} %  nach {g['mittel_netto_pct']:+.3f} %  "
                     f"Treffer {g['treffer_wochen']:.0%}  p {g['p_einseitig']:.3f}   Ampel minus Variante {u['mittel_netto_pct']:+.3f} %  "
                     f"p {u['p_einseitig']:.3f} / {u['p_holm']:.3f}")
    z += ["", f"SEITE: {e['seite']}"]
    v = e.get("vorwaerts")
    if v:
        z.append(f"VORWÄRTS ab {VORWAERTS_AB}: {len(v['signale'])} Top-Signale, abgeschlossen nach 4 Wochen: {v['4w']['abgeschlossen']}")
        for s in v["signale"]:
            z.append(f"  {s['freitag']} {s['paar']} {s['richtung']}, Einstieg ab {s['einstieg_ab']} (Stand {s['stand']})")
    return "\n".join(z)


# ---------------------------------------------------------------- Seite (8e)

SEITE_FELDER = ["wochen", "trades", "mittel_brutto_pct", "mittel_netto_pct", "treffer_wochen", "p_einseitig"]


def fuer_seite(pfad=PFAD):
    """Kurzfassung für den Reiter Vorwärtstest: Rückblick aus der gespeicherten Prüfung, Vorwärtsteil frisch gerechnet."""
    e = json.loads(Path(pfad).read_text(encoding="utf-8"))
    kurz = lambda x: {k: x.get(k) for k in SEITE_FELDER}
    aus = {"seite": e["seite"], "zeitraum": e["zeitraum"], "haupt": kurz(e["haupt"]),
           "unbenutzt": kurz(e["neben"]["T_4w_unbenutzt_2009-2010"]), "hohe_kosten": kurz(e["neben"]["T_4w_hohe_kosten"]),
           "vergleich": [{"name": v["name"], "eigen": kurz(v["eigen"]),
                          "unterschied_pct": v["ampel_minus_variante"]["mittel_netto_pct"],
                          "p_holm": v["ampel_minus_variante"]["p_holm"], "ampel_besser": v["ampel_besser"]}
                         for v in e.get("vergleich", {}).values()]}
    try:
        aus["vorwaerts"] = vorwaerts()
    except Exception as fehler:
        print(f"::warning::Vorwärtsteil T2 fehlt: {type(fehler).__name__}")
        aus["vorwaerts"] = None
    try:
        aus["vorwaerts_a2"] = vorwaerts_a2()
    except Exception as fehler:
        print(f"::warning::Vorwärtsteil A2 fehlt: {type(fehler).__name__}")
        aus["vorwaerts_a2"] = None
    nach = HIER / "daten" / "nachrechnung_t2.json"
    aus["nachrechnung"] = json.loads(nach.read_text(encoding="utf-8")) if nach.exists() else None
    a2 = HIER / "daten" / "pruefung_a2.json"
    aus["a2_rueckblick"] = json.loads(a2.read_text(encoding="utf-8"))["seite"] if a2.exists() else None
    return aus


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ergebnis = auswerten()
    PFAD.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    print(bericht(ergebnis))
