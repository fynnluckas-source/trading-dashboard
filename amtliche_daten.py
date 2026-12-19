"""Amtliche Berichtszeiträume und Veröffentlichungstage. Ein Plantermin ist kein Datenwert."""
import csv
import html
import io
import re
import unicodedata
from datetime import date, datetime, timezone

import pandas as pd
import requests
import quellen_http

import fx_daten as fx
import makro

DATEI = fx.DATEN / "fx_meldungen.csv"
ONS = "https://www.ons.gov.uk/generator?format=csv&uri=/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms"
JP = "https://www.stat.go.jp/data/cpi/sokuhou/tsuki/index-z.html"
PLAN = "https://www.stat.go.jp/english/data/cpi/1582.html"
NZ = "https://www.stats.govt.nz/indicators/gross-domestic-product-gdp/"
ZONEN = {"GBP": "Europe/London", "JPY": "Asia/Tokyo", "NZD": "Pacific/Auckland"}
REIHEN = {"GBP": "arbeitslos", "JPY": "inflation", "NZD": "bip"}
MONATE = "January February March April May June July August September October November December".split()
DE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def datum(s):
    tag, monat, jahr = s.split()
    return date(int(jahr), MONATE.index(monat)+1, int(tag))


def meldung(w, periode, wert, tag, plan, quelle):
    ende = periode + pd.offsets.MonthEnd(1) if w == "GBP" else periode
    if not 0 < (tag - ende.date()).days <= 125:
        raise ValueError("Meldung passt nicht zum Zeitraum")
    if plan and not 0 < (plan - tag).days <= (130 if w == "NZD" else 60):
        plan = None
    return dict(waehrung=w, periode=str(periode.date()), wert="" if wert is None else str(wert),
                publiziert=str(tag), naechste=str(plan or ""), quelle=quelle)


def ons(text):
    kopf = {z[0]: z[1] for z in csv.reader(io.StringIO(text)) if len(z) >= 2}
    if kopf.get("CDID") != "MGSX" or kopf.get("Unit") != "%":
        raise ValueError("Falsche ONS-Reihe")
    s = makro.parse_ons(text)
    if s.empty or not 0 <= s.iloc[-1] <= 30:
        raise ValueError("ONS-Wert fehlt")
    tag = date.fromisoformat("-".join(reversed(kopf["Release date"].split("-"))))
    try:
        plan = datum(kopf["Next release"])
    except (ValueError, KeyError):
        plan = None
    return meldung("GBP", s.index[-1], float(s.iloc[-1]), tag, plan, ONS)


def neuseeland(text):
    # Die beiden Prozentsätze im Kopf messen andere Größen. Der OECD-Wert bleibt separat.
    text = html.unescape(text)
    block = re.search(r'"Name":"Gross domestic product"([^{}]{1,1400})', text)
    if not block:
        raise ValueError("Kein BIP-Indikator")
    felder = dict(re.findall(r'"(\w+)":"([^"]+)"', block[1]))
    monat, jahr, typ = felder["Period"].split()
    if typ != "quarter" or monat not in MONATE[2::3]:
        raise ValueError("Kein BIP-Quartal")
    p = makro.monatsende(jahr, MONATE.index(monat)+1)
    try:
        plan = datum(felder["NextUpdatedDate"])
    except (ValueError, KeyError):
        plan = None
    return meldung("NZD", p, None, datum(felder["LastUpdatedDate"]), plan, NZ)


def klar(text):
    return " ".join(unicodedata.normalize("NFKC", html.unescape(re.sub("<[^>]+>", " ", text))).split())


def japan_plan(text, periode):
    # Nur die ersten zwei Spalten (Japan). Rechts steht die vorläufige Tokio-Reihe.
    jahr = None
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", text, re.S | re.I):
        z = [klar(v) for v in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        if len(z) < 2:
            continue
        if z[0] == "Japan" and "Tokyo" in z[1]:
            jahr = 0
            continue
        if jahr is None:
            continue
        monat, _, y = z[0].partition(", ")
        if monat not in MONATE:
            continue
        jahr = int(y) if y else jahr
        if jahr and makro.monatsende(jahr, MONATE.index(monat)+1) == periode + pd.offsets.MonthEnd(1):
            teil, _, y = z[1].partition(", ")
            name, tag = teil.split()
            return date(int(y or jahr), MONATE.index(name)+1, int(tag))


def japan(text, kalender=""):
    s = klar(text)
    kopf = re.search(r"消費者物価指数\s*全国\s*(\d{4})年(?:\([^)]*\))?(\d+)月分\s*\((\d+)年(\d+)月(\d+)日公表\)", s)
    if not kopf:
        raise ValueError("Kein nationaler Monatsbericht")
    periode = makro.monatsende(kopf[1], kopf[2])
    tag = date(*map(int, kopf.groups()[2:]))
    # Den ersten Absatz strikt begrenzen, damit nie eine Kernrate einrückt.
    absatz = s[kopf.end():kopf.end()+300].split("(2)")[0]
    m = re.search(r"\(1\)\s*総合指数.{0,80}?前年同月比は\s*(?:([0-9.]+)%\s*の(上昇|下落)|横ばい|変化なし|0(?:\.0)?%(?!の))", absatz)
    if not m:
        raise ValueError("Gesamtinflationsrate fehlt")
    wert = float(m[1] or 0) * (-1 if m[2] == "下落" else 1)
    if not -5 <= wert <= 40:
        raise ValueError("Inflation unplausibel")
    try:
        plan = japan_plan(kalender, periode)
    except ValueError:
        plan = None
    return meldung("JPY", periode, wert, tag, plan, JP)


def abruf(url):
    r = quellen_http.holen(url, headers=makro.UA, timeout=9)
    r.raise_for_status()
    if url == JP:
        return r.content.decode("utf-8" if b"utf-8" in r.content[:1200].lower() else "cp932")
    return r.content.decode("utf-8-sig")


def lese():
    if DATEI.exists():
        with DATEI.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)


def letzte(zeit):
    stand = {}
    for z in lese():
        w = z["waehrung"]
        if z["gesehen"] <= zeit and z["publiziert"] <= ortstag(w, zeit):
            if w not in stand or (z["periode"], z["gesehen"]) > (stand[w]["periode"], stand[w]["gesehen"]):
                stand[w] = z
    return stand


def ortstag(w, zeit):
    return str(pd.Timestamp(zeit).tz_convert(ZONEN[w]).date())


def aktualisieren():
    """Nur nach erfolgreichem Abruf anhängen. Keine erfundenen Zeitpunkte bei Ausfällen."""
    fehler = []
    for w, url, parser in (("GBP", ONS, ons), ("NZD", NZ, neuseeland), ("JPY", JP, japan)):
        try:
            text = abruf(url)
            if w == "JPY":
                try:
                    plan = abruf(PLAN)
                except (requests.RequestException, UnicodeError):
                    plan = ""
                z = japan(text, plan)
            else:
                z = parser(text)
            zeit = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            alt = letzte(zeit).get(w)
            if z["publiziert"] > ortstag(w, zeit) or (alt and z["periode"] < alt["periode"]):
                raise ValueError("Zeitlich unpassender Bericht")
            if not z["naechste"]:
                fehler.append(w + " Termin")
                if alt and alt["periode"] == z["periode"]:
                    z["naechste"] = alt["naechste"]
            if alt and all(alt[k] == v for k, v in z.items()):
                continue
            z["gesehen"] = zeit
            with DATEI.open("a", encoding="utf-8", newline="") as f:
                out = csv.DictWriter(f, fieldnames=list(z), lineterminator="\n")
                if not f.tell():
                    out.writeheader()
                out.writerow(z)
        except (requests.RequestException, ValueError, KeyError, IndexError, OSError) as exc:
            fehler.append(w + " Meldung")
            print(f"::warning::{w} amtliche Daten nicht verfügbar ({type(exc).__name__})")
    return fehler
