"""Nur Zusatzinformationen. Zeitstempel in UTC. Niemals aus einem späteren Kalender zurückfüllen."""
import csv
import io
import re
from decimal import Decimal
from datetime import datetime, timezone

import pandas as pd

import amtliche_daten as ad
import ff_kalender as ff
import fx_daten as fx
from wochenstand import ergaenze, lese, utc

PROGNOSEN = fx.DATEN / "fx_prognosen.csv"
WERTE = fx.DATEN / "fx_erstwerte.csv"
CPI = "https://www.ons.gov.uk/generator?format=csv&uri=/economy/inflationandpriceindices/timeseries/d7g7/mm23"
GDP = "https://www.ons.gov.uk/economy/grossdomesticproductgdp/bulletins/gdpmonthlyestimateuk/"
REIHEN = {("CAD", "CPI m/m"): "Inflation zum Vormonat",
          ("AUD", "Unemployment Rate"): "Arbeitslosenquote",
          ("AUD", "Employment Change"): "Beschäftigungsänderung (Tsd.)",
          ("NZD", "GDP q/q"): "BIP zum Vorquartal",
          ("JPY", "National Core CPI y/y"): "Inflation ohne frische Lebensmittel zum Vorjahr",
          ("USD", "CPI y/y"): "Inflation zum Vorjahr",
          ("USD", "Unemployment Rate"): "Arbeitslosenquote",
          ("GBP", "CPI y/y"): "Inflation zum Vorjahr",
          ("GBP", "Unemployment Rate"): "Arbeitslosenquote (3 Monate)",
          ("GBP", "GDP m/m"): "BIP zum Vormonat",
          ("EUR", "CPI Flash Estimate y/y"): "Inflation zum Vorjahr (Schnellschätzung)",
          ("EUR", "Core CPI Flash Estimate y/y"): "Kerninflation zum Vorjahr (Schnellschätzung)",
          ("EUR", "Unemployment Rate"): "Arbeitslosenquote",
          ("EUR", "Prelim Flash GDP q/q"): "BIP zum Vorquartal (Schnellschätzung)",
          ("CHF", "CPI m/m"): "Inflation zum Vormonat"}
EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
HVPI = "prc_hicp_minr?geo=EA&unit=RCH_A&coicop18="
EURO = {"CPI Flash Estimate y/y": HVPI + "TOTAL",
        "Core CPI Flash Estimate y/y": HVPI + "TOT_X_NRG_FOOD",
        "Unemployment Rate": "une_rt_m?geo=EA21&sex=T&age=TOTAL&unit=PC_ACT&s_adj=SA",
        "Prelim Flash GDP q/q": "namq_10_gdp?geo=EA21&unit=CLV_PCH_PRE&s_adj=SCA&na_item=B1GQ"}
BFS = "https://dam-api.bfs.admin.ch/hub/api/dam/assets"
ZINS = {"Federal Funds Rate", "Official Bank Rate", "Main Refinancing Rate", "BOJ Policy Rate",
        "Cash Rate", "Overnight Rate", "Official Cash Rate", "SNB Policy Rate"}


def jetzt():
    return utc(datetime.now(timezone.utc))


def sichere(termine, zeit, quelle):
    # Auch leere Prognosen festhalten, falls ein früherer Wert zurückgezogen wurde.
    alt = {(z["id"], z["gesehen"]) for z in lese(PROGNOSEN)}
    neu = []
    for t in termine:
        if (t["zeit_text"] or t["zeit_utc"] <= zeit or (t["id"], zeit) in alt
                or t["zeit_utc"].endswith("T00:00:00Z") and not t["url"] and quelle == "json"):
            continue
        neu.append(dict(id=t["id"], gesehen=zeit, termin=t["zeit_utc"], waehrung=t["waehrung"],
                        titel=t["titel"], forecast=t["forecast"], previous=t["previous"], quelle=quelle))
        alt.add((t["id"], zeit))
    ergaenze(PROGNOSEN, neu)
    return len(neu)


def prozent(s):
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?%", s):
        return Decimal(s[:-1])


def meldung(w, titel, periode, tag, wert, url):
    return dict(waehrung=w, titel=titel, periode=periode, termin=tag, ist=str(wert), quelle=url)


def london(tag):
    return utc(pd.Timestamp(tag).tz_localize("Europe/London") + pd.Timedelta(hours=7))


def britisch(titel, text):
    if titel == "Unemployment Rate":
        z = ad.ons(text)
        ende = pd.Timestamp(z["periode"]) + pd.offsets.MonthEnd(1)
        return meldung("GBP", titel, str(ende.date())[:7], london(z["publiziert"]), z["wert"], ad.ONS)
    if titel == "CPI y/y":
        kopf = dict(z[:2] for z in csv.reader(io.StringIO(text)) if len(z) >= 2)
        if kopf["CDID"] != "D7G7" or kopf["Unit"] != "%":
            raise ValueError("ONS CPI")
        s = ad.makro.parse_ons(text)
        tag = datetime.strptime(kopf["Release date"], "%d-%m-%Y")
        return meldung("GBP", titel, str(s.index[-1].date())[:7], london(tag), s.iloc[-1], CPI)
    s = ad.klar(text)
    monat = re.search(r"GDP monthly estimate, UK: ([A-Za-z]+) (\d{4})", s)
    datum = re.search(r"Release date: (\d+ [A-Za-z]+ \d{4})", s)
    m = re.search(r"Monthly GDP (?:saw no growth|(?:is estimated to have )?(grow[n]?|grew|fall(?:en)?|fell|declined|increased|decreased) by (\d+\.\d+)%) in "
                  + monat[1] + " " + monat[2], s)
    if not m:
        raise ValueError("Monats-BIP nicht eindeutig")
    wert = Decimal(m[2] or "0.0") * (-1 if m[1] in ("fall", "fallen", "fell", "declined", "decreased") else 1)
    periode = monat[2] + "-" + str(ad.MONATE.index(monat[1])+1).zfill(2)
    return meldung("GBP", titel, periode, london(ad.datum(datum[1])), wert, GDP + monat[1].lower() + monat[2])


def usa(titel, text, termin, url):
    s = ad.klar(text).lower()
    if titel == "CPI y/y":
        monat = re.search(r"consumer price index\s*[-–—]+\s*(\w+) (\d{4})", s)
        m = re.search(r"over the last 12 months, the all items index (increased|decreased) (\d+\.\d+) percent", s)
        wert = Decimal(m[2]) * (-1 if m[1] == "decreased" else 1)
        art = "inflation"
    else:
        monat = re.search(r"the employment situation\s*[-–—]+\s*(\w+) (\d{4})", s)
        m = re.search(r"unemployment rate .{0,55}? (\d+\.\d+) percent", s[monat.end():monat.end()+1200])
        wert = Decimal(m[1])
        art = "arbeit"
    from wochenstand import bls_zeit
    p = pd.Timestamp(int(monat[2]), ad.MONATE.index(monat[1].title())+1, 1) + pd.offsets.MonthEnd(0)
    if bls_zeit(text, art, p, float(wert)) != termin:
        raise ValueError("BLS-Termin")
    return meldung("USD", titel, str(p.date())[:7], termin, wert, url)


def alfred(titel, termin, holen=None):
    """Erster verfügbarer Tagesstand. Datum und Reihe im CSV-Kopf nachprüfen."""
    t = pd.Timestamp(termin).tz_convert("America/New_York")
    if t.strftime("%H:%M:%S") != "08:30:00":
        raise ValueError("US-Sondertermin")
    monat = pd.Period(t.strftime("%Y-%m"), "M") - 1
    code = "UNRATE" if titel == "Unemployment Rate" else "CPIAUCNS"
    ziel = str(monat) + "-01"
    basis = str(monat-12) + "-01"
    for tag in (t - pd.Timedelta(days=1), t):
        url = (f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={code}"
               f"&vintage_date={tag:%Y-%m-%d}&cosd={basis}")
        if holen is None:
            import requests
            r = requests.get(url, timeout=25)
            r.raise_for_status()
            text = r.content.decode("utf-8-sig")
        else:
            text = holen(url)
        rows = csv.reader(io.StringIO(text))
        if next(rows) != ["observation_date", f"{code}_{tag:%Y%m%d}"]:
            raise ValueError("Falscher ALFRED-Stand")
        daten = dict(rows)
        if tag != t:
            if daten.get(ziel) not in (None, "", ".") or not daten.get(str(monat-1)+"-01"):
                raise ValueError("Erststand nicht belegt")
    wert = Decimal(daten[ziel])
    if code == "CPIAUCNS":
        wert = ((wert / Decimal(daten[basis]) - 1)*100).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP")
    return meldung("USD", titel, str(monat), termin, wert, url)


def lokal(tag, zeit, zone):
    return utc(pd.Timestamp(f"{tag} {zeit}").tz_localize(zone))


def international(w, titel, termin, holen=ad.abruf):
    t = pd.Timestamp(termin)
    if w == "CAD":
        url = f"https://www150.statcan.gc.ca/n1/daily-quotidien/{t:%y%m%d}/dq{t:%y%m%d}a-eng.htm"
        s = ad.klar(holen(url))
        kopf = re.search(r"Released: (\d{4}-\d\d-\d\d).{0,100}?Consumer Price Index (\w+) (\d{4})", s)
        monat = f"{kopf[3]}-{ad.MONATE.index(kopf[2])+1:02d}"
        m = re.search(r"(?:The )?CPI (?:((?:rose|increased|fell|declined|decreased)) (\d+\.\d+)%|was unchanged) month over month in "
                      + kopf[2] + r"\b", s[kopf.end():kopf.end()+2000])
        if not m:
            raise ValueError("Kanadischer Monatswert fehlt")
        wert = Decimal(m[2] or "0.0") * (-1 if m[1] in ("fell","declined","decreased") else 1)
        stamp = lokal(kopf[1], "08:30", "America/Toronto")
    elif w == "AUD":
        p = pd.Period(t.strftime("%Y-%m"), "M") - 1
        monat = str(p)
        name = ad.MONATE[p.month-1]
        url = ("https://www.abs.gov.au/statistics/labour/employment-and-unemployment/"
               f"labour-force-australia/{name[:3].lower()}-{p.year}")
        s = ad.klar(holen(url))
        if f"Reference period {name} {p.year} Released" not in s:
            raise ValueError("Falscher ABS-Monat")
        tag = re.search(r"Release date and time (\d+/\d+/\d+) 11:30am AE[DS]T", s)
        stamp = lokal(datetime.strptime(tag[1], "%d/%m/%Y").date(), "11:30", "Australia/Sydney")
        block = s.split("Key statistics - Seasonally adjusted ", 1)[1][:620]
        if not block.split(" Monthly change")[0].endswith(f"{name[:3]}-{p.year%100:02d}"):
            raise ValueError("Falsche ABS-Spalte")
        if titel == "Employment Change":
            m = re.search(r"Employed people [\d,]+ [\d,]+ (-?[\d,]+) ", block)
            wert = Decimal(m[1].replace(",", ""))/1000
        else:
            wert = Decimal(re.search(r"Unemployment rate [\d.]+% ([\d.]+)%", block)[1])
    elif w == "NZD":
        import html
        url = ad.NZ
        s = html.unescape(holen(url))
        z = ad.neuseeland(s)
        monat = z["periode"][:7]
        block = re.search(r'"Name":"Gross domestic product"([^{}]{1,1400})', s)
        if '"IndicatorDescription":"Quarterly growth"' not in block[1]:
            raise ValueError("BIP-Definition")
        wert = prozent(re.search(r'"Value":"([^"]+)"', block[1])[1])
        stamp = lokal(z["publiziert"], "10:45", "Pacific/Auckland")
    elif w == "JPY":
        url = ad.JP
        s = holen(url)
        z = ad.japan(s)
        monat = z["periode"][:7]
        m = re.search(r"\(2\)\s*生鮮食品を除く総合指数.{0,50}?前年同月比は\s*(?:([\d.]+)%\s*の(上昇|下落)|横ばい|変化なし)", ad.klar(s))
        wert = Decimal(m[1] or "0.0") * (-1 if m[2] == "下落" else 1)
        stamp = lokal(z["publiziert"], "08:30", "Asia/Tokyo")
    else:
        raise ValueError(w)
    if stamp != termin or wert is None:
        raise ValueError("Meldung nicht passend")
    return meldung(w, titel, monat, stamp, wert, url)


def _json(url):
    import requests
    r = requests.get(url, timeout=25)
    r.raise_for_status()
    return r.json()


def eurostat(titel, termin, holen=_json):
    """Neuester Wert im Datensatz. Der Stand muss vom Meldetag bis sechs Tage danach stammen."""
    t = pd.Timestamp(termin)
    seit = t - pd.DateOffset(months=8)
    start = f"{seit.year}-Q{seit.quarter}" if "GDP" in titel else f"{seit:%Y-%m}"
    url = EUROSTAT + EURO[titel] + "&sinceTimePeriod=" + start
    j = holen(url)
    stand = pd.Timestamp(j["updated"]).tz_convert("UTC")
    if not 0 <= (stand.date() - t.date()).days <= 6:
        raise ValueError("Eurostat-Stand passt nicht zum Termin")
    zeiten = j["dimension"]["time"]["category"]["index"]
    werte = {k: i for k, i in zeiten.items() if j["value"].get(str(i)) is not None}
    periode = max(werte, key=werte.get)
    i = str(werte[periode])
    # Eine Inflations-Schnellschätzung ist mit "e" gekennzeichnet, der endgültige Wert nicht.
    if "CPI" in titel and "e" not in j.get("status", {}).get(i, ""):
        raise ValueError("Keine Schnellschätzung")
    if "-Q" in periode:
        periode = str(pd.Period(periode.replace("-", ""), "Q").asfreq("M", "end"))
    return meldung("EUR", titel, periode, termin, Decimal(str(j["value"][i])), url)


def schweiz(termin, holen=None):
    """Landesindex aus der amtlichen Tabelle. Die Sperrfrist ist der Veröffentlichungszeitpunkt."""
    import openpyxl
    if holen is None:
        def holen(url):
            import requests
            r = requests.get(url, timeout=25)
            r.raise_for_status()
            return r.content
    import json
    liste = json.loads(holen(BFS + "?orderNr=cc-d-05.02.08"))["data"]
    a, = [d for d in liste if d["bfs"]["lifecycle"]["code"] == "CURRENT"]
    if utc(pd.Timestamp(a["bfs"]["embargo"])) != termin:
        raise ValueError("BFS-Tabelle passt nicht zum Termin")
    url = f"{BFS}/{a['ids']['damId']}/master"
    zeilen = list(openpyxl.load_workbook(io.BytesIO(holen(url)), read_only=True, data_only=True)
                  ["Index_m"].iter_rows(values_only=True))
    spalte, = [i for z in zeilen[:10] for i, v in enumerate(z) if v == "% m-1"]
    periode, wert = [(z[0], z[spalte]) for z in zeilen
                     if z and isinstance(z[0], datetime) and len(z) > spalte and z[spalte] is not None][-1]
    wert = Decimal(str(wert)).quantize(Decimal("0.1"), rounding="ROUND_HALF_UP")
    return meldung("CHF", "CPI m/m", f"{periode:%Y-%m}", termin, wert, url)


def passt(z):
    # GBP Arbeitsmarkt ist das Enddatum des rollierenden Dreimonatsfensters.
    monate = 2 if z["waehrung"] == "GBP" and z["titel"] != "CPI y/y" else 1
    if z["waehrung"] == "NZD":
        monate = 3
    if z["waehrung"] == "EUR" and z["titel"] == "Unemployment Rate":
        monate = 2
    elif z["waehrung"] == "EUR" and "CPI" in z["titel"] and z["periode"] == z["termin"][:7]:
        monate = 0  # Die Schnellschätzung kommt am Monatsende oder Anfang des Folgemonats.
    wert = Decimal(z["ist"])
    if z["titel"] == "Employment Change":
        plausibel = -2000 <= wert <= 2000
    elif z["titel"] == "Unemployment Rate":
        plausibel = 0 <= wert <= 50
    else:
        plausibel = -30 <= wert <= 50
    return plausibel and pd.Period(z["termin"][:7], "M") - monate == pd.Period(z["periode"], "M")


def aktualisieren(status):
    zeit = jetzt()
    warn = []
    if status["quelle"] in ("xml", "json"):
        sichere(status.get("frisch", []), zeit, status["quelle"])
    else:
        warn.append("Kalenderabruf fehlt")
    fertig = {(z["waehrung"], z["titel"], z["termin"]) for z in lese(WERTE)}
    for t in ff.lies().to_dict("records"):
        w, titel, termin = t["waehrung"], t["titel"], t["zeit_utc"]
        if ((w, titel) not in REIHEN or (w, titel, termin) in fertig or t["zeit_text"]
                or not 0 <= (pd.Timestamp(zeit)-pd.Timestamp(termin)).days <= 6):
            continue
        try:
            if w == "GBP":
                url = {"CPI y/y": CPI, "GDP m/m": GDP+"latest", "Unemployment Rate": ad.ONS}[titel]
                z = britisch(titel, ad.abruf(url))
            elif w == "USD":
                art = "cpi" if titel == "CPI y/y" else "empsit"
                url = f"https://www.bls.gov/news.release/archives/{art}_{pd.Timestamp(termin):%m%d%Y}.htm"
                try:
                    z = usa(titel, ad.abruf(url), termin, url)
                except Exception:
                    z = alfred(titel, termin)
            elif w == "EUR":
                z = eurostat(titel, termin)
            elif w == "CHF":
                z = schweiz(termin)
            else:
                z = international(w, titel, termin)
            if z["termin"] != termin or not passt(z):
                raise ValueError("Zeitraum oder Termin")
            ergaenze(WERTE, [dict(z, gesehen=jetzt())])
            fertig.add((w, titel, termin))
        except Exception as e:
            warn.append(f"{w} {titel} Erstwert fehlt ({type(e).__name__})")
    return warn



def auswertung(zeit):
    gruppen = {}
    for z in lese(PROGNOSEN):
        if z["gesehen"] <= zeit and z["gesehen"] < z["termin"]:
            gruppen.setdefault((z["waehrung"], z["titel"], z["termin"]), []).append(z)
    for liste in gruppen.values():
        liste.sort(key=lambda t: t["gesehen"])
    aus = []
    erledigt = set()
    for z in lese(WERTE):
        w, titel, termin = z["waehrung"], z["titel"], z["termin"]
        key = (w, titel, termin)
        if (key in erledigt or z["gesehen"] > zeit or termin > zeit or not passt(z)
                or (pd.Timestamp(zeit)-pd.Timestamp(termin)).days > 35):
            continue
        erledigt.add(key)
        vorher = gruppen.get(key, [{}])[-1]
        def zahl(feld):
            s = vorher.get(feld, "")
            if titel == "Employment Change":
                return Decimal(s[:-1]) if re.fullmatch(r"[+-]?\d+(?:\.\d+)?K", s) else None
            return prozent(s)
        f, p = zahl("forecast"), zahl("previous")
        ist = Decimal(z["ist"])
        diff = None if f is None else float(ist-f)
        einordnung = "Prognose fehlt"
        if diff is not None:
            if not diff:
                einordnung = "wie erwartet"
            elif titel == "Unemployment Rate":
                einordnung = "mehr Arbeitslosigkeit als erwartet" if diff > 0 else "weniger Arbeitslosigkeit als erwartet"
            else:
                einordnung = "über Erwartung" if diff > 0 else "unter Erwartung"
        aus.append(dict(z, einheit="K" if titel == "Employment Change" else "%", name=REIHEN[w, titel], prognose=vorher.get("forecast", ""),
                        stand=vorher.get("gesehen"), diff=diff, text=einordnung,
                        veraenderung=None if p is None else float(ist-p)))
    # Nur Zinsentscheide aus dem jüngsten Wochenexport. Alte Termine bleiben im Archiv.
    aktuell = max((liste[-1]["gesehen"] for liste in gruppen.values()), default=None)
    zinsen = []
    for (w, titel, termin), liste in gruppen.items():
        if (titel not in ZINS or zeit >= termin or not liste[-1]["forecast"]
                or liste[-1]["gesehen"] != aktuell):
            continue
        a, b = liste[0], liste[-1]
        x, y = prozent(a["forecast"]), prozent(b["forecast"])
        zinsen.append(dict(w=w, titel=titel, termin=termin, forecast=b["forecast"], previous=b["previous"],
                           seit=a["gesehen"], stand=b["gesehen"],
                           delta=None if x is None or y is None or a["gesehen"] == b["gesehen"] else float((y-x)*100)))
    naechste = [dict(w=w, name=REIHEN[w, titel], termin=termin, stand=liste[-1]["gesehen"],
                     forecast=liste[-1]["forecast"])
                for (w, titel, termin), liste in gruppen.items()
                if (w, titel) in REIHEN and termin > zeit and liste[-1]["gesehen"] == aktuell
                and liste[-1]["forecast"]]
    # Termin vorbei, amtlicher Erstwert noch nicht geholt: sichtbar halten, so lange der Abruf ihn noch versucht.
    offen = []
    for (w, titel, termin), liste in gruppen.items():
        if ((w, titel) not in REIHEN or (w, titel, termin) in erledigt or termin > zeit
                or (pd.Timestamp(zeit)-pd.Timestamp(termin)).days > 6):
            continue
        # Ein später gesicherter Stand mit anderem Termin heißt: Die Meldung wurde verschoben.
        spaeter = [t["gesehen"] for (w2, titel2, termin2), l2 in gruppen.items()
                   if (w2, titel2) == (w, titel) and termin2 != termin for t in l2
                   if liste[-1]["gesehen"] < t["gesehen"] < termin]
        if spaeter:
            continue
        offen.append(dict(w=w, name=REIHEN[w, titel], termin=termin, stand=liste[-1]["gesehen"],
                          forecast=liste[-1]["forecast"]))
    return dict(naechste=sorted(naechste, key=lambda x: x["termin"]),
                offen=sorted(offen, key=lambda x: x["termin"], reverse=True),
                meldungen=sorted(aus, key=lambda x: x["termin"], reverse=True),
                zinsen=sorted(zinsen, key=lambda x: x["termin"]))


def abstaende(r, paare, heute, fehler=()):
    """Letzter gemeinsamer Beobachtungstag und gemeinsamer Tag etwa eine Woche davor."""
    from wochenstand import quelle_fehler
    r = r[(r.laufzeit == "2J") & (r.verfuegbar_ab <= heute) & (r.datum <= heute)]
    werte = r.pivot(index="datum", columns="waehrung", values="wert").sort_index()
    aus = {}
    for paar in paare:
        a, b = paar.split("/")
        if "NZD" in (a, b):
            aus[paar] = dict(hinweis="Für NZD fehlt die Zweijahresrendite. Der Dreimonatszins bleibt außen vor.")
            continue
        if any(set(quelle_fehler(w, "zinsrichtung")).intersection(fehler) for w in (a, b)):
            aus[paar] = dict(hinweis="Abruf der Renditen fehlgeschlagen.")
            continue
        g = werte.reindex(columns=[a, b]).dropna()
        if g.empty or (heute - g.index[-1]).days > 5:
            if "CHF" in (a, b) and "CHF" in werte and not werte.CHF.dropna().empty:
                tag_ch = werte.CHF.dropna().index[-1]
                if (heute-tag_ch).days > 5:
                    aus[paar] = dict(hinweis="Die SNB liefert die Tageswerte gesammelt. Schweizer Stand "
                                     + tag_ch.strftime("%d.%m.%Y") + ". Kein aktueller Wochenvergleich.")
                    continue
            aus[paar] = dict(hinweis="Kein aktueller gemeinsamer Renditetag." +
                             (" Letzter Stand " + g.index[-1].strftime("%d.%m.%Y") if len(g) else ""))
            continue
        tag = g.index[-1]
        alt = g.loc[:tag - pd.Timedelta(days=7)]
        if alt.empty or (tag-alt.index[-1]).days > 10:
            aus[paar] = dict(hinweis="Kein gemeinsamer Vergleichstag in der Vorwoche.")
            continue
        diff = (g[a] - g[b])*100
        aus[paar] = dict(tag=tag.strftime("%d.%m.%Y"), vorher=alt.index[-1].strftime("%d.%m.%Y"),
                         bp=round(float(diff.iloc[-1]), 1), delta=round(float(diff.iloc[-1]-diff.loc[alt.index[-1]]), 1),
                         a=round(float((g[a].iloc[-1]-alt[a].iloc[-1])*100), 1),
                         b=round(float((g[b].iloc[-1]-alt[b].iloc[-1])*100), 1))
    return aus
