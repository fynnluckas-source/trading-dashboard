"""Entwicklung der A1-Stimmen. Ausschließlich lesend, ohne Einfluss auf die Auswahl."""
from html import escape

import pandas as pd

import ampel_foto as af
import faktoren as fk
import fundamental_seite as fs
import wechselgrund as wg

STIMME = {"long": 1, "short": -1, "neutral": 0, "fehlt": None}
WOCHEN = (1, 2, 4)


def gruppiere(zeilen):
    aus = {}
    for z in zeilen:
        w, k = z["waehrung"], z["faktor"]
        gruppe = aus.setdefault(w, {})
        if k in gruppe or z["stimme"] not in STIMME:
            raise ValueError("Ungültiges Faktorfoto")
        gruppe[k] = z
    return aus


def stand(zeilen, quelle):
    if set(zeilen) != set(fk.KEYS):
        return None
    stimmen = [z["stimme"] for z in zeilen.values()]
    n = len(stimmen) - stimmen.count("fehlt")
    netto = stimmen.count("long") - stimmen.count("short") if n else None
    return dict(netto=netto, n=n, faktoren=zeilen, quelle=quelle)


def freitag(f, fak, archiv, fotos, aktuell=False):
    teil = fak[fak.freitag == f]
    neu = {}
    if not teil.empty and not teil.waehrung.duplicated().any():
        gruppen = gruppiere(af.faktorstimmen(teil, f))
        neu = {w: stand(gruppen[w], "aktuell" if aktuell else "nachgerechnet")
               for w in teil.waehrung if w in gruppen}
    if aktuell:
        return neu
    def letzte(t):
        a = t[(t.regel == af.REGEL) & (t.signal_freitag == f.date().isoformat())]
        return a[a.aufgenommen_um == a.aufgenommen_um.max()] if not a.empty else a

    a, b = letzte(archiv), letzte(fotos)
    if a.empty and b.empty:
        return neu
    # Bei unvollständigen Fotos keine Stimmen eines anderen Zeitpunkts ergänzen.
    aus = {}
    if not a.empty:
        for w, zeilen in gruppiere(a.to_dict("records")).items():
            s = stand(zeilen, "Faktorarchiv " + a.aufgenommen_um.iloc[0])
            if s:
                aus[w] = s
    for z in b.itertuples():
        s = aus.get(z.waehrung)
        n = int(z.long) + int(z.short) + int(z.neutral)
        if s and all(sum(x["stimme"] == k for x in s["faktoren"].values()) == int(getattr(z, k))
                     for k in ("long", "short", "neutral")):
            continue
        if not s or z.aufgenommen_um >= a.aufgenommen_um.iloc[0]:
            aus[z.waehrung] = dict(netto=int(z.netto) if n else None, n=n, faktoren=None,
                                    quelle="Ampelfoto " + z.aufgenommen_um)
    return aus


def ereignisse():
    """Belege auf Reihenebene. Aus dem Datum allein folgt keine Kausalität."""
    import csv
    import amtliche_daten as amt
    import rueckblick

    def lesen(pfad):
        if pfad.exists():
            with pfad.open(encoding="utf-8-sig", newline="") as datei:
                yield from csv.DictReader(datei)

    aus = set()
    for z in lesen(fk.DATEN / "fx_freigaben.csv"):
        aus.add((z["waehrung"], z["reihe"], z["veroeffentlicht_utc"][:10], "Veröffentlichung"))
    for z in amt.lese():
        if z["wert"] and z["waehrung"] in amt.REIHEN:
            aus.add((z["waehrung"], amt.REIHEN[z["waehrung"]], z["publiziert"][:10], "Veröffentlichung"))
    for z in lesen(rueckblick.PFAD):
        if z["wert"] and z["wert_neu"] and float(z["wert"]) != float(z["wert_neu"]):
            aus.add((z["waehrung"], z["groesse"], z["gesehen_utc"][:10], "Revision erfasst"))
    return sorted(aus)


def hinweise(belege, code, von, bis):
    reihen = {"arbeit": "arbeitslos", "inflation": "inflation", "bip": "bip",
              "leistungsbilanz": "leistungsbilanz", "carry": "carry"}
    aus = {}
    for k, reihe in reihen.items():
        treffer = [f"{art} am {pd.Timestamp(tag):%d.%m.%Y}" for w, r, tag, art in belege
                   if w == code and r == reihe and str(von.date()) < tag <= str(bis.date())]
        if treffer:
            aus[k] = ", ".join(treffer)
    return aus


def vergleich(alt, neu, belege=None, neu_berechnet=None, gruende=None):
    """gruende: Funktion Faktor -> Text (P9). Ohne sie bleibt die einfache Einordnung."""
    if not alt or not neu or alt["netto"] is None or neu["netto"] is None:
        return None
    diff = neu["netto"] - alt["netto"]
    if not alt["faktoren"]:
        return diff, None, ["Das Foto enthält keine passenden Einzelstimmen."]
    details, deckung = [], 0
    for k, name in fk.FAKTOREN:
        a, b = alt["faktoren"][k], neu["faktoren"][k]
        x, y = a["stimme"], b["stimme"]
        if x == y:
            continue
        if "fehlt" in (x, y):
            grund = "Abdeckung geändert"
            deckung += (STIMME[y] or 0) - (STIMME[x] or 0)
        elif gruende:
            grund = gruende(k)
        elif any(a[j] != b[j] for j in (("roh_3m", "roh_12m") if k == "momentum" else ("roh",))):
            grund = "Faktorwert geändert"
        elif a["roh"] and b["roh"]:
            grund = "Rang verschoben bei gleichem gespeicherten Wert"
        else:
            grund = "Ursache offen"
        if neu_berechnet and neu_berechnet["faktoren"]:
            rueck = neu_berechnet["faktoren"][k]["stimme"]
            if rueck != x:
                grund += f" · alter Freitag heute nachgerechnet: {rueck}"
        if belege and k in belege:
            grund += " · in der Datenreihe: " + belege[k]
        elif grund == "Faktorwert geändert":
            grund += " · Auslöser offen"
        details.append(f"{name.split(' (')[0]} · {x} → {y} · {grund}")
    return diff, diff - deckung, details


def zahl(n):
    return f"{n:+d}" if n else "0"


def anzeige(f, heute, vorher, code=None, belege=(), rueckrechnung=None, gruende=None):
    if not heute or heute["netto"] is None:
        return ""
    teile = []
    for i, alt in vorher.items():
        datum = (f - pd.Timedelta(weeks=i)).strftime("%d.%m.%Y")
        label = "1 Woche" if i == 1 else f"{i} Wochen"
        info = hinweise(belege, code, f - pd.Timedelta(weeks=i), f)
        v = vergleich(alt, heute, info, (rueckrechnung or {}).get(i),
                      (gruende or {}).get(i))
        if not v:
            teile.append(f'<div class="ewleer">{label} · {datum} · kein Vergleich möglich</div>')
            continue
        diff, gemeinsam, details = v
        basis = f'{zahl(alt["netto"])} → {zahl(heute["netto"])}'
        hinweis = ""
        if gemeinsam is not None and any("Abdeckung geändert" in s for s in details):
            hinweis = f"<b>Nur durchgehend verfügbare Faktoren · Änderung {zahl(gemeinsam)}</b><br>"
        if f >= fk.LIVE_AB > f - pd.Timedelta(weeks=i):
            hinweis += "Die COT-Regel für den Datenzeitpunkt hat sich seitdem geändert.<br>"
        teilig = [[escape(x) for x in s.split(" · ", 2)] for s in details]
        liste = ("".join(f"<p><b>{s[0]}</b> {' '.join(s[1:2])}<br>{' '.join(s[2:])}</p>" for s in teilig)
                 or "Keine Stimme hat gewechselt.")
        teile.append(f"""<details><summary>{label} · {basis} <b>({zahl(diff)})</b>
            <span>{datum} · {escape(alt['quelle'])}</span></summary>
            <div>{hinweis}{liste}</div></details>""")
    return f"""<div class="entwicklung"><b>Fundamentale Entwicklung · A1</b>
        <p>Long minus Short vom früheren Stand bis zum {f:%d.%m.%Y}. Klammern zeigen die Änderung in Stimmen. Öffne eine Zeile für die Wechsel.</p>
        {''.join(teile)}
        <p>Der Platz zählt unter den acht Währungen, 1 bis 3 ergibt Long, 6 bis 8 Short. Bei gleichen Werten zählt die Mitte der Spanne. Der Grund ist nachgerechnet: Reicht der eigene Wert allein, reichen die Werte der anderen, oder braucht es beides? Das erklärt nur die Rechnung. Warum sich ein Wert bewegt hat, bleibt offen. Nachgerechnete Werte können von der damaligen Anzeige abweichen.</p></div>"""


def eingaenge(freitage):
    """Letzter Eingangswert je Makroreihe an jedem Freitag nach den Fristen von A1, mit heutigem Datenstand."""
    import wochenstand as ws
    d = fk.bereite_vor()
    return {(f, w, k): ws.reihenwert(d["mk"].get((w, ws.MAKRO[k])), f)
            for f in freitage for w in fk.WAEHRUNGEN for k in wg.MAKRO}


def begruende(code, alt, neu, f_alt, f_neu, eingang):
    """alt, neu: Stände aller Währungen. Fehlt einer Währung das Faktorfoto, wird kein Grund berechnet."""
    if any(not s or not s["faktoren"] for s in (*alt.values(), *neu.values())) or set(alt) != set(neu):
        return None
    def grund(k):
        z = wg.zerlege(k, code, *({w: s["faktoren"][k] for w, s in t.items()} for t in (alt, neu)))
        paar = (eingang.get((f_alt, code, k)), eingang.get((f_neu, code, k)))
        return wg.text(k, code, z, paar if all(paar) else None)
    return grund


def fuer_seite(fund):
    f = pd.Timestamp(fund["freitag"])
    fak, archiv, fotos = fk.lies(), af.lade_faktoren(), af.lade()
    staende = {i: freitag(f - pd.Timedelta(weeks=i), fak, archiv, fotos, i == 0)
               for i in (0, *WOCHEN)}
    aus = {}
    try:
        belege = ereignisse()
    except (OSError, KeyError, ValueError) as fehler:
        print(f"::warning::Belege für die Entwicklung fehlen: {fehler}")
        belege = []
    rueck = {i: freitag(f - pd.Timedelta(weeks=i), fak, archiv, fotos, True) for i in WOCHEN}
    tage = {i: f - pd.Timedelta(weeks=i) for i in (0, *WOCHEN)}
    try:
        eingang = eingaenge(tage.values())
    except (OSError, KeyError, ValueError) as fehler:
        print(f"::warning::Eingangswerte für die Wechselgründe fehlen: {fehler}")
        eingang = {}
    for w in fund["waehrungen"]:
        code = w["waehrung"]
        heute = staende[0].get(code)
        if heute and heute["netto"] == w["netto"] and heute["n"] == w["faktoren"]:
            vorher = {i: staende[i].get(code) for i in WOCHEN}
            vw = vorher[1]
            alt = fs.richtung(vw["netto"]) if vw and vw["netto"] is not None else None
            aus[code] = dict(html=anzeige(f, heute, vorher, code, belege,
                                           {i: r.get(code) for i, r in rueck.items()},
                                           {i: begruende(code, staende[i], staende[0], tage[i], f, eingang)
                                            for i in WOCHEN}), vorwoche=alt)
    return aus
