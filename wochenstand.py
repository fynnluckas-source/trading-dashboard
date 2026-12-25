"""W1: separate Wochenanalyse aus dem tatsächlich vorliegenden Datenbestand.

Kein rückwirkender Backtest. Die Beobachtungsperiode endet spätestens Freitag.
Der Zeitpunkt der Sichtung kann später liegen und wird nie zurückdatiert.
Am Wochenende erfasste Stände bleiben in der Folgewoche unverändert abrufbar.
"""
import csv
import html
import json
import re
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import amtliche_daten as amt
import faktoren as fk
import fundamental as volkswirtschaft
import fundamental_seite as fs
import fx_daten as fx
import makro

VERSION = "W1-v2"
FREIGABEN = fx.DATEN / "fx_freigaben.csv"
SICHTUNGEN = fx.DATEN / "fx_sichtungen.csv"
ARCHIV = fx.DATEN / "fx_wochenvergleich.csv"
MAKRO = {"inflation": "inflation", "arbeit": "arbeitslos", "bip": "bip", "leistungsbilanz": "leistungsbilanz"}
RENDITE = {"USD": "USA", "EUR": "Euroraum", "GBP": "Großbritannien", "JPY": "Japan",
           "CHF": "Schweiz", "AUD": "Australien", "NZD": "OECD", "CAD": "Kanada"}
ZINSQUELLE = {"EUR": "EZB", "USD": "BIS / New York Fed", "CAD": "BIS / Bank of Canada", "AUD": "BIS / RBA"}


def utc(t):
    return pd.Timestamp(t).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def lese(pfad):
    if pfad.exists():
        with pfad.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)


def ergaenze(pfad, zeilen):
    if not zeilen:
        return
    with pfad.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(zeilen[0]), lineterminator="\n")
        if not f.tell():
            writer.writeheader()
        writer.writerows(zeilen)


def schluessel(w, k, tag, wert):
    return w, k, str(pd.Timestamp(tag).date()), format(float(wert), ".12g")


def zeitpunkte():
    # Bezug auf einen konkreten Wert schützt vor einer Rückdatierung späterer Revisionen.
    frei, belegt = {}, {}
    for r in lese(FREIGABEN):
        key = schluessel(r["waehrung"], r["reihe"], r["periode"], r["wert"])
        frei[key] = utc(r["veroeffentlicht_utc"])
        if r["belegt_bis_utc"]:
            belegt[key] = utc(r["belegt_bis_utc"])
    for r in lese(SICHTUNGEN):
        key = schluessel(r["waehrung"], r["reihe"], r["periode"], r["wert"])
        belegt.setdefault(key, r["gesehen_utc"])
    return frei, belegt


def jetzt_bekannt(w, k, tag, wert, zeit, frei):
    # Tatsächliche Veröffentlichung (falls belegt) UND Beobachtung/Wirksamkeit.
    # Der Aufrufer übergibt nur Daten, die bei diesem Lauf wirklich vorliegen.
    return (pd.notna(wert) and pd.Timestamp(tag).date() <= pd.Timestamp(zeit).date()
            and frei.get(schluessel(w, k, tag, wert), "") <= zeit)


def bls_zeit(text, reihe, tag, wert):
    """Nur eine tatsächliche BLS-Meldung mit passendem Monat und gerundetem Erstwert."""
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).lower().split())
    m = re.search(r"embargoed until (\d+):(\d+) a\.m\. \(et\) \w+, (\w+) (\d+), (\d{4})", text)
    if not m:
        return None
    monate = "january february march april may june july august september october november december".split()
    monat = f"{monate[tag.month - 1]} {tag.year}"
    if reihe == "inflation":
        titel = "consumer price index"
        muster = r"over the last 12 months, the all items index (increased|decreased) ([\d.]+) percent"
    else:
        titel = "the employment situation"
        muster = r"unemployment rate (.{0,55}?) ([\d.]+) percent"
    abschnitt = re.search(titel + r"\s*[-–—]+\s*" + monat + r"\b", text)
    if not abschnitt:
        return None
    zahl = re.search(muster, text[abschnitt.end():abschnitt.end() + 1400])
    if not zahl or m[3] not in monate:
        return None
    vorzeichen = -1 if reihe == "inflation" and zahl[1] == "decreased" else 1
    if abs(vorzeichen * float(zahl[2]) - wert) > 0.050001:
        return None
    ortszeit = datetime(int(m[5]), monate.index(m[3])+1, int(m[4]), int(m[1]), int(m[2]))
    if not tag.date() < ortszeit.date() <= (tag + 62 * fk.TAG).date():
        return None
    return utc(pd.Timestamp(ortszeit).tz_localize("America/New_York"))


def bls_ergaenzen(d, zeit, frei, fehler):
    """Optionale Metadaten. Bei Ausfall bleibt der erste nachweisbare Abruf als Zeitgrenze."""
    import requests
    for k, name in (("inflation", "cpi"), ("arbeit", "empsit")):
        typ = MAKRO[k]
        tag, wert = reihenwert(d["mk"].get(("USD", typ)), pd.Timestamp(zeit).tz_localize(None))
        if tag is None or set(quelle_fehler("USD", k)).intersection(fehler):
            continue
        key = schluessel("USD", typ, tag, wert)
        if any(s[:3] == key[:3] for s in frei):
            continue  # keine neue Erstmeldung für eine spätere Revision
        url = f"https://www.bls.gov/news.release/{name}.nr0.htm"
        try:
            antwort = requests.get(url, timeout=8)
            antwort.raise_for_status()
            stamp = bls_zeit(antwort.text, typ, tag, wert)
            if stamp and stamp <= zeit:
                ergaenze(FREIGABEN, [dict(waehrung="USD", reihe=typ, periode=key[2], wert=key[3],
                    veroeffentlicht_utc=stamp, belegt_bis_utc="", commit="", quelle=url)])
                frei[key] = stamp
            else:
                print(f"::warning::BLS {typ}: Keine passende Veröffentlichungszeit. Verwende Sichtung.")
        except (requests.RequestException, ValueError) as e:
            print(f"::warning::BLS {typ}: Zeitangabe nicht verfügbar ({type(e).__name__}). Verwende Sichtung.")


def eingaben(zeit, frei):
    """Erzeugt zwei unabhängige Sichten. Sicherheitsabstände in den Quelldateien bleiben erhalten."""
    z, r = fx.lies_leitzinsen(), fx.lies_renditen()
    m, b = fx.makro_mit_zeitstempel(), fx.lies_real()
    alt = fk.bereite_vor(leitzins=z, renditen=r, makro=m, real=b)
    neu = dict(alt, leitzins_lag=0, leitzins=alt["leitzins"].copy(), mk={}, zr={}, real=b.copy())
    for w in fk.WAEHRUNGEN:
        # Nur die registrierten Veröffentlichungen müssen extra gesperrt werden.
        for (land, reihe, tag, wert), publiziert in frei.items():
            if land == w and reihe == "carry" and publiziert > zeit:
                s = neu["leitzins"][w]
                if tag in s.index and s.at[tag] == float(wert):
                    neu["leitzins"].loc[tag:, w] = np.nan
        laufzeit = "3M" if w == "NZD" else "2J"
        g = r[(r.waehrung == w) & (r.laufzeit == laufzeit)].dropna(subset=["wert"]).sort_values("datum")
        neu["zr"][w] = fk._reihe_bekannt(g.datum, g.datum, g.wert)
    for (w, k), g in m.groupby(["waehrung", "groesse"]):
        g = g.dropna(subset=["wert"])
        gesperrt = [t for (land, reihe, t, wert), v in frei.items()
                    if (land, reihe) == (w, k) and v > zeit]
        if gesperrt:
            g = g[~g.periode.isin(pd.to_datetime(gesperrt))]
        neu["mk"][w, k] = fk._reihe_bekannt(g.periode, g.periode, g.wert)
    neu["real"]["verfuegbar_ab"] = b.index
    amtliche_staende(alt, neu, zeit)
    return alt, neu, r


def amtliche_staende(alt, neu, zeit):
    """W1 nimmt Japans veröffentlichte Rate bei gleicher oder neuerer Periode."""
    stand = amt.letzte(zeit)
    for d in (alt, neu):
        d["amt"] = stand
        d["erfasst"] = zeit
    jp = stand.get("JPY")
    if not jp:
        return
    key = ("JPY", "inflation")
    t = pd.Timestamp(jp["periode"])
    serie = neu["mk"].get(key)
    if serie is not None and len(serie[0]) and serie[0][-1] > t:
        return
    # Nur die primäre Gesamtjahresrate austauschen. Keine andere Datenreihe umbasieren.
    vorher = pd.Series(dtype=float) if serie is None else pd.Series(serie[2], index=serie[0])
    vorher.loc[t] = float(jp["wert"])
    neu["mk"][key] = fk._reihe_bekannt(vorher.index, vorher.index, vorher)
    neu["japan"] = t


def kalenderinfo(d, w, k, key, probleme, fehler):
    """Tagesgenaue Aussagen bleiben getrennt von belegten Uhrzeiten."""
    if not key or amt.REIHEN.get(w) != MAKRO.get(k) or w not in amt.ZONEN:
        return {}
    z = d.get("amt", {}).get(w)
    info = {}
    t = pd.Timestamp(key[2])
    if w == "GBP":
        a, b = t - pd.offsets.MonthEnd(1), t + pd.offsets.MonthEnd(1)
        anfang = amt.DE[a.month-1] + (f" {a.year}" if a.year != b.year else "")
        info["zeitraum"] = f"{anfang} bis {amt.DE[b.month-1]} {b.year}"
    if w == "NZD":
        info["zeitraum"] = f"{t.quarter}. Quartal {t.year} · zum Vorjahresquartal"
    if w == "JPY":
        info["zeitraum"] = f"{amt.DE[t.month-1]} {t.year} · zum Vorjahresmonat"
    if w + " Meldung" in fehler:
        probleme.append("Amtlicher Abruf gestört")
    if w + " Termin" in fehler:
        probleme.append("Terminabruf gestört")
    if not z:
        return info
    if key[2] < z["periode"]:
        probleme.append("Neuere Meldung verfügbar")
        info["neu_ab"] = z["publiziert"]
        return info
    if key[2] != z["periode"]:
        return info
    if w == "GBP" and float(z["wert"]) != float(key[3]):
        probleme.append("Abweichung zur ONS-Meldung")
        return info
    if w == "JPY" and d.get("japan") != t:
        return info
    info.update(meldetag=z["publiziert"], naechste=z["naechste"], zone=amt.ZONEN[w])
    if z["naechste"] and amt.ortstag(w, d["erfasst"]) >= z["naechste"]:
        probleme.append("Neue Veröffentlichung prüfen")
    if w in ("GBP", "JPY"):
        info["amt_gesehen"] = z["gesehen"]
    return info


def quelle_fehler(w, k):
    if k in MAKRO:
        gruppe = "Makro" if k in ("inflation", "arbeit") else "OECD"
        return (gruppe, f"{gruppe} {fx.BIS_CODE[w]} {MAKRO[k]}")
    if k in ("carry", "zb"):
        # Bei einem BIS-Ausfall sind nur die Währungen betroffen, die keine eigene Notenbankreihe haben
        eigene = {"EUR": "Leitzinsen EZB"}.get(w, "" if w in ("USD", "CAD", "AUD") else "Leitzinsen BIS")
        return tuple(x for x in ("FX", "Leitzinsen", f"Leitzins {w} direkt", eigene) if x)
    if k == "zinsrichtung":
        return ("FX", "Renditen", f"Renditen {RENDITE[w]}")
    return {"saison": ("Tageskurse", f"Tageskurse {fk.MARKT[w]}"), "cot": ("COT legacy", "COT tff"),
            "momentum": ("FX", "Kurse"), "bewertung": ("FX", "Real effektiv")}[k]


def frist(w, k):
    """Warnschwelle in Kalendertagen ab letzter Beobachtung, keine Publikationsschätzung."""
    if k in ("arbeit", "inflation"):
        cfg = makro.SERIEN[fx.BIS_CODE[w], MAKRO[k]]
        return cfg["periode"] + cfg["lag"] + 7
    if k in ("bip", "leistungsbilanz"):
        return 92 + volkswirtschaft.VEROEFFENTLICHT_NACH[k] + 7
    if k == "zinsrichtung":
        return 49 if w in ("NZD", "CHF") else 7
    return {"carry": 7, "zb": 7, "cot": 6, "bewertung": 73, "momentum": 7, "saison": 14}[k]


def letzter(s, bis):
    s = s.loc[:bis].dropna()
    return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, None)


def reihenwert(reihe, f):
    n = fk._bekannt(reihe, f) if reihe is not None else 0
    return (reihe[0][n-1], float(reihe[2][n-1])) if n else (None, None)


def beobachtung(d, r, w, k, f):
    """Jüngster wirklich herangezogener Eingang, Quelle und Altersbezug."""
    if k in ("carry", "zb"):
        bis = f - d.get("leitzins_lag", fx.LEITZINS_LAG) * fk.TAG
        return (*letzter(d["leitzins"][w], bis), ZINSQUELLE.get(w, "BIS"), "%", f)
    if k in MAKRO:
        groesse = MAKRO[k]
        quelle = makro.SERIEN.get((fx.BIS_CODE[w], groesse), {}).get("quelle", "OECD")
        tag, wert = reihenwert(d["mk"].get((w, groesse)), f)
        if (w, k) == ("JPY", "inflation") and tag is not None:
            if tag == d.get("japan"):
                quelle = "Statistics Bureau of Japan · Gesamtindex"
            elif "leitzins_lag" in d:
                quelle = "IWF · Ersatzreihe"
        return tag, wert, quelle, "%", f
    if k == "zinsrichtung":
        tag, wert = reihenwert(d["zr"][w], f)
        laufzeit = "3M" if w == "NZD" else "2J"
        g = r[(r.waehrung == w) & (r.laufzeit == laufzeit) & (r.datum == tag)]
        quelle = str(g.quelle.iloc[-1]) if len(g) else RENDITE[w]
        return tag, wert, quelle + (" · 3 Monate (Ersatz)" if w == "NZD" else " · 2 Jahre"), "%", f
    if k == "bewertung":
        b = d["real"]
        b = b[b.verfuegbar_ab <= f]
        return (b.index[-1] if len(b) else None, float(b[w].iloc[-1]) if len(b) else None, "BIS", "Index", f)
    if k == "cot":
        g = d["cot"].get(fk.MARKT[w])
        g = g[g.datum <= f - fk.cot_lag(f) * fk.TAG] if g is not None else None
        return (g.datum.iloc[-1] if g is not None and len(g) else None,
                float(g.idx52.iloc[-1]) if g is not None and len(g) else None, "CFTC", "Index", f)
    if k == "momentum":
        bis = f - pd.DateOffset(months=1)
        return (*letzter(d["usd_wert"][w], bis), "EZB · 1 Monat Abstand", "USD", bis)
    s = d["saison_kurse"][fk.MARKT[w]]
    return (*letzter(s, f), "Yahoo Finance" if w == "USD" else "FRED", "Kurs", f)


def detail(d, r, w, k, f, zeile, fehler, frei, belegt):
    tag, wert, quelle, einheit, bezug = beobachtung(d, r, w, k, f)
    key = None
    if tag is not None and wert is not None and np.isfinite(wert):
        key = schluessel(w, "carry" if k == "zb" else MAKRO.get(k, k), tag, wert)
    roh = zeile[k + "_roh"]
    fehlt = key is None or pd.isna(zeile[k])
    alter = (bezug - tag).days if tag is not None else None
    probleme = []
    wirksam = None
    release = frei.get(key)
    if k in ("carry", "zb") and key:
        s = d["leitzins"][w].loc[:tag].dropna()
        # Beginn des unveränderten Satzes in dieser Reihe, unabhängig vom Beobachtungstag.
        seit = s[s.ne(s.shift())].index[-1]
        wirksam = str(seit.date())
        release = frei.get(schluessel(w, "carry", seit, wert), release)
    amtlich = (w, k) == ("JPY", "inflation") and tag is not None and tag == d.get("japan")
    if not amtlich and set(quelle_fehler(w, k)).intersection(fehler):
        probleme.append("Abruf gestört")
    info = kalenderinfo(d, w, k, key, probleme, fehler)
    if (w, k) == ("JPY", "inflation") and key and "leitzins_lag" in d and not amtlich:
        probleme.append("Amtliche Rate fehlt für diesen Monat")
    if alter is not None and alter > frist(w, k) and not (info.get("naechste") or info.get("neu_ab")):
        probleme.append("Älter als erwartet")
    if fehlt:
        probleme.append("Kein Eingangswert" if key is None else "Keine Wertung")
    gesehen = belegt.get(key)
    if info.get("amt_gesehen"):
        gesehen = info["amt_gesehen"] if amtlich or not gesehen else min(gesehen, info["amt_gesehen"])
    return {**info, "datum": key[2] if key else None, "wert": float(wert) if key else None, "einheit": einheit,
            "quelle": quelle, "roh": float(roh) if np.isfinite(roh) else None,
            "veroeffentlicht": release, "wirksam": wirksam, "gesehen": gesehen,
            "hinweis": probleme, "frist": frist(w, k)}


def erfasse(d, r, zeit, frei, belegt, fehler, stichtag=None):
    """Erster erfolgreicher Nachweis je Periode UND Wert. Kein neuer Zeitstempel bei Ausfall."""
    tag = pd.Timestamp(zeit).tz_localize(None).normalize()
    if stichtag is not None:
        tag = min(tag, stichtag)
    neu = []
    for w in fk.WAEHRUNGEN:
        for k in fk.KEYS:
            if (w, k) == ("JPY", "inflation") and "japan" in d:
                continue  # Eigene Sichtung in fx_meldungen.csv, getrennt vom IWF
            if k == "zb" or set(quelle_fehler(w, k)).intersection(fehler):
                continue
            t, v, quelle, _, _ = beobachtung(d, r, w, k, tag)
            name = MAKRO.get(k, k)
            if t is None or not jetzt_bekannt(w, name, t, v, zeit, frei):
                continue
            key = schluessel(w, name, t, v)
            if key not in belegt:
                belegt[key] = zeit
                neu.append(dict(waehrung=w, reihe=name, periode=key[2], wert=key[3], quelle=quelle, gesehen_utc=zeit))
    ergaenze(SICHTUNGEN, neu)


def beschreibe(liste, daten, r, f, t, fehler, frei, belegt):
    for x in liste:
        w = x["waehrung"]
        x["stand"] = {k: detail(daten, r, w, k, f, t.loc[w], fehler, frei, belegt) for k in fk.KEYS}


def wochenstand(f, zeit, neu, renditen, fehler, frei, belegt):
    """W1 bewertet dieselben Faktoren. Nur die Informationsgrenze ändert sich."""
    tag = pd.Timestamp(zeit).tz_localize(None).normalize()
    if not f <= tag < f + 3 * fk.TAG:
        raise ValueError("Keine rückwirkende Wochenanalyse")
    t = fk.woche(neu, f).set_index("waehrung")
    liste = fs.waehrungen(t)
    beschreibe(liste, neu, renditen, f, t, fehler, frei, belegt)
    return {"version": VERSION, "zeit": zeit, "waehrungen": liste, "freitag": str(f.date())}


def gespeichert(freitag, zeit):
    letzte = None
    for row in lese(ARCHIV):
        if (row["freitag"] == freitag and row["version"] == VERSION and row["zeit"] <= zeit
                and (letzte is None or letzte["zeit"] < row["zeit"])):
            letzte = row
    if letzte:
        return dict(letzte, waehrungen=json.loads(letzte["waehrungen"]))


def vergleich(fund, fehler=(), speichern=False):
    """Nur der echte Aktualisierungslauf schreibt. Ein lokaler Seitenbau bleibt eine Vorschau."""
    frei, belegt = zeitpunkte()
    zeit = utc(datetime.now(timezone.utc))
    alt, neu, renditen = eingaben(zeit, frei)
    f, ref, _ = fs.wochen(fk.lies())
    if str(f.date()) != fund["freitag"]:
        raise ValueError("Unterschiedliche Freitagsstände")
    tag = pd.Timestamp(zeit).tz_localize(None).normalize()
    if f > tag:
        raise ValueError("Freitag liegt in der Zukunft")
    if speichern:
        bls_ergaenzen(neu, zeit, frei, fehler)
        erfasse(neu, renditen, zeit, frei, belegt, fehler)
        if f != tag and f <= tag < f + 3 * fk.TAG:
            erfasse(neu, renditen, zeit, frei, belegt, fehler, stichtag=f)
    # Bei einer alten Faktorendatei keine neuen Quellenstände an alte Ergebnisse hängen.
    nachgerechnet = fk.woche(alt, f).set_index("waehrung").reindex(ref.index)
    spalten = fk.KEYS + [k + "_roh" for k in fk.KEYS]
    if not np.allclose(nachgerechnet[spalten], ref[spalten], rtol=6e-5, atol=1e-8, equal_nan=True):
        raise ValueError("Faktorendatei passt nicht zu den Eingabedaten")
    beschreibe(fund["waehrungen"], alt, renditen, f, ref, fehler, frei, belegt)
    stand = gespeichert(fund["freitag"], zeit)
    if f <= tag < f + 3 * fk.TAG and (speichern or stand is None):
        neu_stand = wochenstand(f, zeit, neu, renditen, fehler, frei, belegt)
        if speichern and (not stand or stand["zeit"] != zeit):
            ergaenze(ARCHIV, [dict(neu_stand, waehrungen=json.dumps(
                neu_stand["waehrungen"], ensure_ascii=False, allow_nan=False, separators=(",", ":")))])
        stand = dict(neu_stand, vorschau=not speichern)
    if not stand:
        return None
    # Nur die Bewertung wechseln. Termine bleiben aktuell, A1-Fotos und Journal unverändert.
    for w in stand["waehrungen"]:
        if "stabilitaet" not in w and "fehlend" in w:
            w["stabilitaet"] = fs.stabilitaet(w)
    paare = fs.paare(stand["waehrungen"])
    return dict(stand, paare=paare, top_paare=[p for p in paare[:fs.TOP_PAARE] if p["richtung"] != "neutral"])
