"""Etappe Z4: Daten für die Startansicht "Übersicht" der Seite (und die Reiter "Paare" und "Termine").

Grundlage ist daten/fx_faktoren.csv (Stand: letzter Freitag). Je Währung und Faktor gilt:
  long     die Währung steht bei diesem Faktor unter den 3 stärksten der 8 (skalierter Rang ab +0,43)
  short    unter den 3 schwächsten (bis -0,43)
  neutral  auf Platz 4 oder 5
Die Prozente sind Anteile der Faktoren mit Wert, keine Gewinnwahrscheinlichkeiten. Der Score hat die Prüfung in
Etappe Z3 nicht bestanden (PRUEFPROTOKOLL.md, Abschnitt 8), die Seite sagt das dazu.

Ampel je Währung: Long, wenn mindestens 2 Faktoren mehr long als short sind, Short umgekehrt, sonst Neutral.
Ampel je Paar: aus den Ampeln der beiden Währungen (Long gegen Short = klares Paar, eine Seite neutral = "eher").
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import ampel_a2
import faktoren as fk
import ff_kalender
import fx_daten as fx
import kalender

HIER = Path(__file__).parent
W = fx.WAEHRUNGEN
NAME = {"USD": "US-Dollar", "EUR": "Euro", "GBP": "Britisches Pfund", "JPY": "Japanischer Yen", "CHF": "Schweizer Franken",
        "AUD": "Australischer Dollar", "NZD": "Neuseeland-Dollar", "CAD": "Kanadischer Dollar"}
GRENZE_RANG = 0.4          # skalierte Ränge: ±1, ±0,71, ±0,43 = Platz 1 bis 3 bzw. 6 bis 8; ±0,14 = Platz 4 und 5
MEHRHEIT = 2               # so viele Faktoren mehr long als short (oder umgekehrt) braucht die Ampel
TOP_PAARE = 3
HALTEZEIT_TAGE = 28
KORR_FENSTER = (30, 90)     # Handelstage für den Gleichlauf der Paare


def wochen(fak):
    """Die beiden jüngsten Freitage (aktuell, Vorwoche) als Tabellen mit Währung als Index."""
    tage = sorted(fak["freitag"].unique())
    jetzt = fak[fak["freitag"] == tage[-1]].set_index("waehrung").reindex(W)
    vorher = fak[fak["freitag"] == tage[-2]].set_index("waehrung").reindex(W) if len(tage) > 1 else None
    return pd.Timestamp(tage[-1]), jetzt, vorher


def richtung(netto):
    return "long" if netto >= MEHRHEIT else "short" if netto <= -MEHRHEIT else "neutral"


def stabilitaet(s):
    """Je eine vorhandene Stimme entfernen. Ränge und Mehrheit bleiben fest."""
    wechsel = {}
    n = s["faktoren"]
    for k in fk.KEYS:
        if k in s["fehlend"]:
            continue
        stimme = 1 if k in s["faktoren_long"] else -1 if k in s["faktoren_short"] else 0
        neu = richtung(s["netto"] - stimme)
        if neu != s["ampel"]:
            wechsel[k] = neu
    urteil = ("knapp" if wechsel else "stabil") if n == len(fk.KEYS) else None
    return {"urteil": urteil, "gleich": n - len(wechsel), "wechsel": wechsel}


def stimmung(zeile, keys=None):
    """Eine Währung: Zahl der Faktoren long/neutral/short, Prozente und Ampel. keys: Faktoren der Regel (A1: fk.KEYS)."""
    keys = fk.KEYS if keys is None else keys
    r = zeile[keys].astype(float).dropna()
    lang, kurz = int((r >= GRENZE_RANG).sum()), int((r <= -GRENZE_RANG).sum())
    n = len(r)
    neutral = n - lang - kurz
    ampel = richtung(lang - kurz)
    pz = (lambda x: round(100 * x / n)) if n else (lambda x: 0)
    p_lang, p_kurz = pz(lang), pz(kurz)
    return {"long": lang, "neutral": neutral, "short": kurz, "faktoren": n,
            "pct_long": p_lang, "pct_short": p_kurz, "pct_neutral": 100 - p_lang - p_kurz if n else 0,
            "netto": lang - kurz, "ampel": ampel,
            "fehlend": [k for k in keys if pd.isna(zeile[k])],
            "faktoren_long": [k for k in keys if zeile[k] >= GRENZE_RANG],
            "faktoren_short": [k for k in keys if zeile[k] <= -GRENZE_RANG]}


GEGENSPIELER = [("carry", "leistungsbilanz"), ("inflation", "leistungsbilanz"), ("momentum", "cot")]   # PRUEFPROTOKOLL_A2.md, 3


def gegenspieler(s):
    """Faktorpaare, die bei dieser Währung gegeneinander stimmen (einer long, der andere short). Nur Anzeige."""
    l, k = s["faktoren_long"], s["faktoren_short"]
    return [[a, b] for a, b in GEGENSPIELER if (a in l and b in k) or (a in k and b in l)]


def a2_stimmung(zeile_a2):
    """Kurzfassung der Ampel A2 einer Währung (Zeile mit Spalte zinsausblick)."""
    s = stimmung(zeile_a2, ampel_a2.KEYS)
    stimme = ("fehlt" if ampel_a2.NEU in s["fehlend"] else "long" if ampel_a2.NEU in s["faktoren_long"]
              else "short" if ampel_a2.NEU in s["faktoren_short"] else "neutral")
    return {"ampel": s["ampel"], "netto": s["netto"], "faktoren": s["faktoren"], "long": s["long"], "short": s["short"],
            "zinsausblick": stimme}


def waehrungen(jetzt, vorher=None):
    """Alle 8 Währungen, sortiert von der stärksten zur schwächsten (Netto, bei Gleichstand der Score)."""
    aus = []
    a2 = ampel_a2.tabelle(jetzt)
    for w in W:
        s = stimmung(jetzt.loc[w])
        s["stabilitaet"] = stabilitaet(s)
        s["gegenspieler"] = gegenspieler(s)
        s["a2"] = a2_stimmung(a2.loc[w])
        s.update({"waehrung": w, "name": NAME[w], "score": round(float(jetzt.loc[w, "score"]), 3)})
        s["ampel_vorwoche"] = stimmung(vorher.loc[w])["ampel"] if vorher is not None else None
        aus.append(s)
    return sorted(aus, key=lambda x: (-x["netto"], -x["score"]))


STUFE = {"long": 1, "neutral": 0, "short": -1}


def paar(name, st):
    """Ein Paar "A/B" aus den Ampeln der beiden Währungen. st: {Währung: stimmung}."""
    a, b = name.split("/")
    d = STUFE[st[a]["ampel"]] - STUFE[st[b]["ampel"]]
    netto = st[a]["netto"] - st[b]["netto"]
    richtung = "long" if d > 0 else "short" if d < 0 else "neutral"
    klar = abs(d) == 2
    stark, schwach = (a, b) if netto > 0 or (netto == 0 and d >= 0) else (b, a)
    return {"paar": name, "richtung": richtung, "klar": klar, "abstand": abs(netto),
            "stark": stark, "schwach": schwach,
            "text": "neutral" if richtung == "neutral" else (richtung if klar else f"eher {richtung}")}


def paare(liste):
    st = {x["waehrung"]: x for x in liste}
    alle = [paar(p, st) for p in fx.PAARE]
    return sorted(alle, key=lambda x: (x["richtung"] == "neutral", not x["klar"], -x["abstand"], x["paar"]))


def korrelationen(kurse, heute):
    """Korrelation der täglichen Renditen aller 28 Paare (EZB-Kurse, alle zur selben Uhrzeit), je Fenster als Matrix
    in der Reihenfolge von fx.PAARE. Gerechnet für "Paar kaufen"; die Richtung der Ideen verrechnet die Seite.
    Fehlt in den letzten N Handelstagen auch nur eine Rendite, steht dort None (zu wenig Daten)."""
    tag = pd.Timestamp(heute).normalize()
    k = kurse[(kurse.index <= tag) & (kurse["verfuegbar_ab"] <= tag)].sort_index()
    renditen = pd.DataFrame({p: np.log(fx.paar(k, p)) for p in fx.PAARE}).diff()
    aus = {"stand": k.index[-1].strftime("%Y-%m-%d") if len(k) else None, "paare": fx.PAARE}
    for n in KORR_FENSTER:
        matrix = renditen.tail(n).corr(min_periods=n)
        aus[str(n)] = [[None if pd.isna(x) else round(float(x), 2) for x in zeile] for zeile in matrix.to_numpy()]
    return aus


def einstieg(freitag, heute):
    """Einstieg am Montag nach dem Signal-Freitag, frühestens heute."""
    return max(pd.Timestamp(freitag) + pd.Timedelta(days=3), pd.Timestamp(heute).normalize())


def termine_fuer(name, ereignisse, von, tage=HALTEZEIT_TAGE):
    a, b = name.split("/")
    maerkte = {fk.MARKT[a]: a, fk.MARKT[b]: b}
    bis = von + pd.Timedelta(days=tage - 1)
    return [{"datum": e["datum"], "waehrung": maerkte[e["markt"]], "typ": e["typ"]}
            for e in ereignisse if e["markt"] in maerkte and von <= pd.Timestamp(e["datum"]) <= bis]


WAEHRUNG_VON = {m: w for w, m in fk.MARKT.items()}


def termine_haltezeit(von, ereignisse, ff=None, tage=HALTEZEIT_TAGE):
    """Termine aller 8 Währungen in der Haltezeit ab `von` (für die Termine je Paar, auf der Seite 1, 2 oder 4 Wochen).
    Bis zu dem Tag, den Forex Factory abdeckt: dessen rote Termine (hohe Wirkung) mit Uhrzeit.
    Danach: die eigene Liste (Zinsentscheide, Inflation, Arbeitsmarkt) ohne Uhrzeit."""
    von = pd.Timestamp(von).normalize()
    bis = von + pd.Timedelta(days=tage - 1)
    ff_bis = ff_kalender.reicht_bis(ff)
    aus = []
    if ff_bis is not None and ff_bis >= von:
        z = pd.to_datetime(ff["zeit_utc"], utc=True).dt.tz_convert("Europe/Berlin").dt.tz_localize(None)
        t = ff.assign(tag=z.dt.normalize())
        t = t[(t["impact"] == "hoch") & (t["tag"] >= von) & (t["tag"] <= bis)]
        aus += [{"datum": r.tag.strftime("%Y-%m-%d"), "zeit_utc": "" if r.zeit_text else r.zeit_utc, "zeit_text": r.zeit_text,
                 "waehrung": r.waehrung, "text": r.titel, "url": r.url, "quelle": "ff"} for r in t.itertuples()]
    grenze = ff_bis if ff_bis is not None and ff_bis >= von else von - pd.Timedelta(days=1)
    for e in ereignisse:
        d = pd.Timestamp(e["datum"])
        if grenze < d <= bis:
            aus.append({"datum": e["datum"], "zeit_utc": "", "zeit_text": "", "waehrung": WAEHRUNG_VON[e["markt"]],
                        "text": e["text"], "typ": e["typ"], "url": "", "quelle": "liste"})
    aus.sort(key=lambda x: (x["datum"], x["zeit_utc"], x["waehrung"]))
    return {"von": von.strftime("%Y-%m-%d"), "bis": bis.strftime("%Y-%m-%d"),
            "ff_bis": None if ff_bis is None else ff_bis.strftime("%Y-%m-%d"), "liste": aus}


def pruefung():
    p = HIER / "daten" / "pruefung_score.json"
    if not p.exists():
        return None
    e = json.loads(p.read_text(encoding="utf-8"))
    return {"bestanden": e["haupt"]["bestanden"], "von": e["zeitraum"][0][:4], "bis": e["zeitraum"][1][:4]}


def cot_stand(freitag, stichtage=None):
    """Welcher COT-Bericht steckt im Freitagsstand? Ab LIVE_AB zählt der Bericht derselben Woche (Stichtag Dienstag),
    sobald er geladen ist. aktuell=False heißt: Er fehlt noch (CFTC noch nicht veröffentlicht oder verspätet), es gilt der vorige."""
    if stichtage is None:
        p = HIER / "daten" / "cot_legacy.csv"
        if not p.exists():
            return None
        stichtage = pd.read_csv(p, usecols=["datum"], parse_dates=["datum"])["datum"]
    freitag = pd.Timestamp(freitag)
    grenze = freitag - fk.cot_lag(freitag) * fk.TAG
    da = pd.Series(pd.to_datetime(stichtage))
    da = da[da <= grenze]
    if da.empty:
        return None
    s = da.max()
    erwartet = freitag - fk.COT_LAG_LIVE * fk.TAG                      # Dienstag dieser Woche
    return {"stichtag": s.strftime("%Y-%m-%d"), "erwartet": erwartet.strftime("%Y-%m-%d"),
            "aktuell": bool(s > freitag - 7 * fk.TAG)}


def berechne(heute, fak=None, termine=None, daten=None, cot_stichtage=None, ff=None):
    fak = fk.lies() if fak is None else fak
    if ff is None:
        try:
            ff = ff_kalender.lies()
        except Exception:
            ff = None
    freitag, jetzt, vorher = wochen(fak)
    liste = waehrungen(jetzt, vorher)
    alle = paare(liste)
    von = einstieg(freitag, heute)
    ereignisse = kalender.ereignisse(von, HALTEZEIT_TAGE + 7, termine, daten)
    top = [dict(p, termine=termine_fuer(p["paar"], ereignisse, von)) for p in alle[:TOP_PAARE] if p["richtung"] != "neutral"]
    return {
        "freitag": freitag.strftime("%Y-%m-%d"), "einstieg": von.strftime("%Y-%m-%d"),
        "haltezeit_bis": (von + pd.Timedelta(days=HALTEZEIT_TAGE - 1)).strftime("%Y-%m-%d"),
        "faktoren": {k: n for k, n in fk.FAKTOREN},
        "a2": {"regel": ampel_a2.REGEL, "faktoren": len(ampel_a2.KEYS), "name": ampel_a2.NAME},
        "waehrungen": liste, "top_paare": top, "paare": alle, "pruefung": pruefung(),
        "cot": cot_stand(freitag, cot_stichtage),
        "termine": termine_haltezeit(von, ereignisse, ff),
    }


def ampel_verlauf(fak=None, ab="2026-01-01"):
    """Ampel je Währung für jeden Freitag ab `ab` (für den Abgleich im Journal): {"2026-12-04": {"USD": "long", ...}}."""
    fak = fk.lies() if fak is None else fak
    aus = {}
    for f, t in fak[fak["freitag"] >= pd.Timestamp(ab)].groupby("freitag"):
        t = t.set_index("waehrung").reindex(W)
        aus[pd.Timestamp(f).strftime("%Y-%m-%d")] = {w: stimmung(t.loc[w])["ampel"] for w in W}
    return aus
