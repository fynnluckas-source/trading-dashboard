r"""Etappe Z1: Daten für den Fundamental-Score der 8 Währungen. Jeder Wert trägt den Tag, ab dem er bekannt war (verfuegbar_ab).

Dateien in daten/:
  fx_kurse.csv       EZB-Referenzkurse (Fremdwährung je 1 Euro), täglich ab 1999. Daraus alle 28 Paare synchron, siehe paar().
  fx_leitzinsen.csv  Leitzinsen täglich ab 2009. BIS für alle, Euro mit dem EZB-Einlagesatz, USD/CAD/AUD am Ende mit
                     den Notenbanken direkt verlängert (nur wenn sie sich in der Überlappung mit der BIS decken).
  fx_renditen.csv    Staatsanleihe-Renditen 2 und 10 Jahre aus Originalquellen, dazu 3-Monats-Zins der OECD (monatlich).
  fx_real.csv        Reale effektive Wechselkurse der BIS (monatlich, breiter Korb) für den Faktor Bewertung.
Inflation, Arbeitsmarkt, BIP und Leistungsbilanz liegen schon in makro.csv und fundamental.csv. makro_mit_zeitstempel()
hängt dort verfuegbar_ab an (übliche Verzögerung plus 7 Tage Sicherheitsabstand, wie im Prüfprotokoll).

Regel für verfuegbar_ab (ein Wert zählt für ein Signal am Tag T, wenn verfuegbar_ab <= T):
  EZB-Kurse                   am selben Tag (Veröffentlichung 16 Uhr MEZ, vor Signalschluss 23:59 UTC)
  Leitzinsen                  Wirksamkeit + 2 Tage (Regel aus dem Forex-Tool)
  Tägliche Renditen           Folgetag, RBA (Australien) 3 Tage
  Schweiz (SNB)               erscheint gesammelt einmal im Monat: bis Juli 2025 Monatsende + 32 Tage, danach Monatsende + 3 Tage
  OECD monatlich              Monatsende + 10 Tage + 7 Tage Sicherheit
  BIS real effektiv           Monatsende + 35 Tage

Lücken, die bekannt sind:
  NZD bleibt gemäß Prüfprotokoll bei OECD 3M und 10J (monatlich). RBNZ B2 über NZ Economic Data
  wird seit 20.12.2026 separat in nzd_daten.py archiviert und noch nicht als Signal verwendet.
  Großbritannien fehlt beim 3-Monats-Zins der OECD (Reihe endet Februar 2026, deshalb nicht übernommen).

Start:  .venv/Scripts/python.exe fx_daten.py          (tägliches Nachladen, große Archive bleiben wie gespeichert)
        .venv/Scripts/python.exe fx_daten.py voll     (alles neu, mit den großen Archiven, dauert einige Minuten)
"""
import io
import re
import sys
import zipfile
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import bis_ersatz
import quellen_http

DATEN = Path(__file__).parent / "daten"
PFAD_KURSE = DATEN / "fx_kurse.csv"
PFAD_LEITZINS = DATEN / "fx_leitzinsen.csv"
PFAD_RENDITE = DATEN / "fx_renditen.csv"
PFAD_REAL = DATEN / "fx_real.csv"

WAEHRUNGEN = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD"]
BIS_CODE = {"USD": "US", "EUR": "XM", "GBP": "GB", "JPY": "JP", "CHF": "CH", "AUD": "AU", "NZD": "NZ", "CAD": "CA"}
OECD_CODE = {"USD": "USA", "EUR": "EA20", "GBP": "GBR", "JPY": "JPN", "CHF": "CHE", "AUD": "AUS", "NZD": "NZL", "CAD": "CAN"}
# Marktübliche Reihenfolge: die vordere Währung ist im Paar immer die Basis (EUR/GBP, GBP/JPY, AUD/NZD, USD/CAD ...)
MARKT_REIHENFOLGE = ["EUR", "GBP", "AUD", "NZD", "USD", "CAD", "CHF", "JPY"]
PAARE = [f"{a}/{b}" for a, b in combinations(MARKT_REIHENFOLGE, 2)]

START = "2009-01-01"        # Renditen und Leitzinsen: Protokoll ab 2011, davor Vorlauf für 3- und 12-Monats-Änderungen
START_REAL = "2000-01"      # Bewertung braucht 5 Jahre Vorlauf
SICHERHEIT = 7              # Tage Sicherheitsabstand bei geschätzten Veröffentlichungsterminen (Prüfprotokoll Abschnitt 3)
LEITZINS_LAG = 2
TAG = pd.Timedelta(days=1)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
LETZTE_FEHLER = []          # (Teil, Grund) aus dem letzten Lauf. Ein ausgefallener Teil behält seine alte Datei.

URL = {
    "ezb_kurse": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip",
    "ezb_einlage": "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?startPeriod={start}&format=csvdata",
    "nyfed": "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/60.json",
    "boc_leitzins": "https://www.bankofcanada.ca/valet/observations/V39079/json?recent=60",
    "rba_leitzins": "https://www.rba.gov.au/statistics/tables/csv/f1-data.csv",
    "ust": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{jahr}/all"
           "?type=daily_treasury_yield_curve&field_tdr_date_value={jahr}&page&_format=csv",
    "ezb_kurve": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y+SR_10Y"
                 "?startPeriod={start}&format=csvdata",
    "boe_archiv": "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/glcnominalddata.zip",
    "boe_aktuell": "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/latest-yield-curve-data.zip",
    "mof_archiv": "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv",
    "mof_aktuell": "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv",
    "boc_kurve": "https://www.bankofcanada.ca/valet/observations/group/bond_yields_benchmark/json?start_date={start}",
    "rba_kurve": "https://www.rba.gov.au/statistics/tables/xls/f02d.xlsx",
    "rba_kurve_alt": "https://www.rba.gov.au/statistics/tables/xls-hist/f02dhist.xls",
    "snb_alt": "https://data.snb.ch/api/cube/rendoblid/data/csv/en",
    "snb_einzel": "https://data.snb.ch/api/cube/rendoeid/data/csv/en?fromDate={start}",
    "oecd": "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,/{gebiete}.M.IR3TIB+IRLT......"
            "?startPeriod={start}&format=csvfile",
    "bis_real": "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.{gebiete}?startPeriod={start}&format=csv",
}

# Tage nach dem Beobachtungstag, ab denen ein Tageswert bekannt ist (Schweiz und OECD siehe verfuegbar_ab_setzen)
RENDITE_LAG = {"UST": 1, "EZB": 1, "BOE": 1, "MOF": 1, "BOC": 1, "RBA": 3}
OECD_LAG = 10                # OECD liefert den Vormonat in den ersten Tagen des Folgemonats (am 09.12.2026 lag November schon vor)
RENDITE_SPALTEN = ["datum", "waehrung", "laufzeit", "wert", "quelle", "verfuegbar_ab"]
RENDITE_GRENZEN = (-3.0, 25.0)


def _heute():
    return pd.Timestamp.now("UTC").tz_convert(None).normalize()


def _get(url, **kw):
    r = quellen_http.holen(url, headers=kw.pop("headers", UA), timeout=kw.pop("timeout", 300), **kw)
    r.raise_for_status()
    return r


# ---------------------------------------------------------------- Kurse

def parse_ezb_kurse(zip_bytes):
    """EZB-Archiv (ZIP mit einer CSV) -> Tabelle Fremdwährung je 1 Euro, Index = Datum, Spalten = 7 Währungen ohne EUR."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        namen = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(namen) != 1:
            raise ValueError("EZB-Kurse: unerwarteter Inhalt im Archiv")
        roh = pd.read_csv(z.open(namen[0]))
    roh["Date"] = pd.to_datetime(roh["Date"], format="%Y-%m-%d")
    spalten = [w for w in WAEHRUNGEN if w != "EUR"]
    fehlt = [w for w in spalten if w not in roh.columns]
    if fehlt:
        raise ValueError(f"EZB-Kurse: Währungen fehlen {fehlt}")
    df = roh.set_index("Date")[spalten].apply(pd.to_numeric, errors="coerce").sort_index()
    df.index.name = "datum"
    df = df.dropna(how="all")
    if df.index.has_duplicates:
        raise ValueError("EZB-Kurse: doppelte Tage")
    if (df <= 0).any().any():
        raise ValueError("EZB-Kurse: Kurs kleiner oder gleich 0")
    return df


def paar(kurse, name):
    """Kurs eines der 28 Paare aus den EZB-Kursen, z. B. paar(k, "GBP/JPY") = Yen je 1 Pfund."""
    basis, gegen = name.split("/")
    b = 1.0 if basis == "EUR" else kurse[basis]
    g = 1.0 if gegen == "EUR" else kurse[gegen]
    s = g / b
    if np.isscalar(s):
        raise ValueError("paar: mindestens eine Seite muss eine Spalte sein")
    return s.rename(name)


def lade_kurse():
    df = parse_ezb_kurse(_get(URL["ezb_kurse"]).content)
    sprung = df.pct_change(fill_method=None).abs().max()
    if (sprung > 0.25).any():
        raise ValueError(f"EZB-Kurse: Tagesbewegung über 25 % bei {list(sprung[sprung > 0.25].index)}")
    df.insert(0, "verfuegbar_ab", df.index)
    return df


# ---------------------------------------------------------------- Leitzinsen

def parse_ezb_reihe(text):
    roh = pd.read_csv(io.StringIO(text), usecols=["TIME_PERIOD", "OBS_VALUE"])
    s = pd.Series(pd.to_numeric(roh["OBS_VALUE"], errors="coerce").values,
                  index=pd.to_datetime(roh["TIME_PERIOD"], format="%Y-%m-%d")).dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def parse_nyfed(text):
    """Mitte des Fed-Zielbands je Tag."""
    import json
    rows = pd.DataFrame(json.loads(text)["refRates"])
    rows = rows[rows["type"].eq("EFFR")]
    mitte = (pd.to_numeric(rows["targetRateFrom"]) + pd.to_numeric(rows["targetRateTo"])) / 2
    s = pd.Series(mitte.values, index=pd.to_datetime(rows["effectiveDate"], format="%Y-%m-%d")).dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def parse_valet(text, codes):
    """Bank of Canada Valet (JSON) -> breite Tabelle je Serie."""
    import json
    d = json.loads(text)
    obs = d["observations"]
    fehlt = [c for c in codes if c not in d.get("seriesDetail", {})]
    if not obs or fehlt:
        raise ValueError(f"Bank of Canada: Serien fehlen {fehlt}")
    df = pd.DataFrame({c: [pd.to_numeric(o.get(c, {}).get("v"), errors="coerce") for o in obs] for c in codes},
                      index=pd.to_datetime([o["d"] for o in obs], format="%Y-%m-%d"))
    return df.sort_index()


def parse_rba_f1(text):
    zeilen = text.splitlines()
    kopf = next((i for i, z in enumerate(zeilen) if z.startswith("Series ID,")), None)
    if kopf is None:
        raise ValueError("RBA F1: Zeile 'Series ID' fehlt")
    roh = pd.read_csv(io.StringIO("\n".join(zeilen[kopf:])), usecols=["Series ID", "FIRMMCRTD"]).dropna()
    s = pd.Series(pd.to_numeric(roh["FIRMMCRTD"]).values, index=pd.to_datetime(roh["Series ID"], format="%d-%b-%Y"))
    return s.sort_index()


def verlaengerung(bis, offiziell, heute):
    """Werte der Notenbank nach dem letzten BIS-Tag. Nur wenn beide in den 30 Tagen davor übereinstimmen."""
    bis = bis.dropna()
    letzte = bis.index.max()
    neu = offiziell[(offiziell.index > letzte) & (offiziell.index <= heute)]
    if neu.empty:
        return neu
    vergleich = pd.concat([bis[bis.index >= letzte - 30 * TAG], offiziell], axis=1, join="inner").dropna()
    if len(vergleich) < 5 or not np.allclose(vergleich.iloc[:, 0], vergleich.iloc[:, 1], atol=1e-6):
        raise ValueError("Abgleich mit der BIS nicht bestanden")
    if not neu.between(-5, 35).all():
        raise ValueError("unplausibler Leitzins")
    return neu


def fortschreiben(roh):
    """Leitzins gilt bis zur nächsten Meldung: je Währung bis zum eigenen letzten Beobachtungstag auffüllen, nicht darüber hinaus."""
    tage = pd.date_range(roh.index.min(), roh.index.max(), freq="D")
    aus = roh.reindex(tage)
    for c in aus.columns:
        letzte = aus[c].last_valid_index()
        if letzte is not None:
            aus.loc[:letzte, c] = aus.loc[:letzte, c].ffill()
    return aus


def lade_leitzinsen(start=START, heute=None):
    import zinsen
    heute = pd.Timestamp(heute) if heute is not None else _heute()
    vorlauf = (pd.Timestamp(start) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")    # damit am Starttag jeder Zins schon feststeht
    # Fällt BIS oder EZB aus, dient die gespeicherte Datei als Grundlage. Die im Prüfprotokoll vorgesehene Verlängerung
    # durch die Notenbanken läuft dann trotzdem. Erfundene oder fortgeschriebene Tage entstehen dabei nicht.
    alt = lies_leitzinsen() if PFAD_LEITZINS.exists() else None
    try:
        bis = zinsen.lade_bis(vorlauf).rename(columns={v: k for k, v in BIS_CODE.items()})
    except Exception as e:
        if alt is None:
            raise
        LETZTE_FEHLER.append(("Leitzinsen BIS", str(e)))
        bis = alt
    reihen = {w: bis[w].dropna() for w in WAEHRUNGEN}
    try:
        reihen["EUR"] = parse_ezb_reihe(_get(URL["ezb_einlage"].format(start=vorlauf)).text)
        if reihen["EUR"].empty:
            raise ValueError("EZB-Einlagesatz: keine Werte")
    except Exception as e:
        if alt is None:
            raise
        LETZTE_FEHLER.append(("Leitzinsen EZB", str(e)))
        reihen["EUR"] = alt["EUR"].dropna()
    direkt = {
        "USD": lambda: parse_nyfed(_get(URL["nyfed"]).text),
        "CAD": lambda: parse_valet(_get(URL["boc_leitzins"]).text, ["V39079"])["V39079"].dropna(),
        "AUD": lambda: parse_rba_f1(_get(URL["rba_leitzins"]).content.decode("utf-8-sig")),
    }
    behalten = [w for w in WAEHRUNGEN if w not in direkt and w != "EUR"]
    for w, holen in direkt.items():
        try:
            neu = verlaengerung(reihen[w], holen(), heute)
            if len(neu):
                reihen[w] = pd.concat([reihen[w], neu]).sort_index()
        except Exception as e:      # die BIS-Reihe bleibt dann unverändert
            LETZTE_FEHLER.append((f"Leitzins {w} direkt", str(e)))
            if not isinstance(e, ValueError):       # nur Abruf gestört, kein Widerspruch zur BIS
                behalten.append(w)
    # Schon gespeicherte jüngere Tage nicht verlieren, wenn eine Quelle diesmal weniger weit reicht (z. B. BIS-Komplettdatei)
    for w in behalten if alt is not None else ():
        rest = alt[w].dropna()
        reihen[w] = pd.concat([reihen[w], rest[(rest.index > reihen[w].index.max()) & (rest.index <= heute)]])
    df = fortschreiben(pd.DataFrame(reihen)[WAEHRUNGEN])
    df = df[df.index >= start]
    if ((df < -5) | (df > 35)).any().any():
        raise ValueError("Leitzinsen: unplausible Werte")
    df.index.name = "datum"
    df.insert(0, "verfuegbar_ab", df.index + LEITZINS_LAG * TAG)
    return df


# ---------------------------------------------------------------- Renditen

def _lang(df, waehrung, quelle, spalten):
    """Breite Tabelle (Index Datum) -> lange Zeilen. spalten = {Spaltenname: Laufzeit}."""
    teile = []
    for spalte, laufzeit in spalten.items():
        s = pd.to_numeric(df[spalte], errors="coerce").dropna()
        teile.append(pd.DataFrame({"datum": s.index, "waehrung": waehrung, "laufzeit": laufzeit,
                                   "wert": s.values, "quelle": quelle}))
    return pd.concat(teile, ignore_index=True)


def parse_ust(text):
    roh = pd.read_csv(io.StringIO(text), usecols=["Date", "2 Yr", "10 Yr"])
    roh.index = pd.to_datetime(roh.pop("Date"), format="%m/%d/%Y")
    return _lang(roh, "USD", "UST", {"2 Yr": "2J", "10 Yr": "10J"})


def lade_ust(jahre, heute):
    """Das US-Finanzministerium hat je Jahr eine Datei. Die neue gibt es erst mit dem ersten Handelstag, bis dahin kommt 404.
    In den ersten 10 Januartagen darf sie deshalb fehlen, sonst gingen auch die letzten Dezemberwerte verloren."""
    teile = []
    for j in jahre:
        try:
            teile.append(parse_ust(_get(URL["ust"].format(jahr=j)).text))
        except Exception:
            if not (teile and j == heute.year and heute.month == 1 and heute.day <= 10):
                raise
    return pd.concat(teile, ignore_index=True)


def parse_ezb_kurve(text):
    roh = pd.read_csv(io.StringIO(text), usecols=["TIME_PERIOD", "OBS_VALUE", "DATA_TYPE_FM"])
    breit = roh.pivot(index="TIME_PERIOD", columns="DATA_TYPE_FM", values="OBS_VALUE")
    breit.index = pd.to_datetime(breit.index, format="%Y-%m-%d")
    return _lang(breit, "EUR", "EZB", {"SR_2Y": "2J", "SR_10Y": "10J"})


def parse_boe_blatt(xlsx_bytes):
    """Ein Excel-Blatt der Bank of England ('4. spot curve'): Zeile 'years:' enthält die Laufzeiten."""
    roh = pd.read_excel(io.BytesIO(xlsx_bytes), sheet_name="4. spot curve", header=None, engine="openpyxl")
    kopf = roh.index[roh.iloc[:, 0].astype(str).str.strip().eq("years:")]
    if len(kopf) != 1:
        raise ValueError("Bank of England: Zeile mit den Laufzeiten fehlt")
    laufzeiten = pd.to_numeric(roh.loc[kopf[0]], errors="coerce")
    spalten = {}
    for jahre, name in ((2.0, "2J"), (10.0, "10J")):
        treffer = laufzeiten.index[np.isclose(laufzeiten.fillna(-1), jahre)]
        if len(treffer) != 1:
            raise ValueError(f"Bank of England: Laufzeit {jahre} fehlt")
        spalten[treffer[0]] = name
    daten = roh.loc[kopf[0] + 1:]
    datum = pd.to_datetime(daten.iloc[:, 0], errors="coerce", format="mixed")
    daten = daten[datum.notna()]
    daten.index = datum[datum.notna()]
    return _lang(daten, "GBP", "BOE", spalten)


def parse_boe_zip(zip_bytes, nur=None):
    """Alle Nominal-Dateien aus einem BoE-ZIP. nur = Teilstrings der Dateinamen (z. B. Jahre), sonst alle ab 2005."""
    teile = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for name in z.namelist():
            if "nominal" not in name.lower():
                continue
            if nur is not None and not any(n in name for n in nur):
                continue
            teile.append(parse_boe_blatt(z.read(name)))
    if not teile:
        raise ValueError("Bank of England: keine Nominal-Datei im Archiv")
    return pd.concat(teile, ignore_index=True)


def parse_mof(text):
    roh = pd.read_csv(io.StringIO(text), skiprows=1, usecols=["Date", "2Y", "10Y"], na_values=["-"]).dropna(subset=["Date"])
    datum = pd.to_datetime(roh["Date"].str.strip(), format="%Y/%m/%d", errors="coerce")
    roh = roh[datum.notna()]
    roh.index = datum[datum.notna()]
    return _lang(roh, "JPY", "MOF", {"2Y": "2J", "10Y": "10J"})


def parse_boc_kurve(text):
    codes = {"BD.CDN.2YR.DQ.YLD": "2J", "BD.CDN.10YR.DQ.YLD": "10J"}
    return _lang(parse_valet(text, list(codes)), "CAD", "BOC", codes)


def parse_rba_kurve(blob, engine):
    """RBA F2 (xlsx oder altes xls): Kopfzeile 'Series ID', darunter Tageswerte."""
    roh = pd.read_excel(io.BytesIO(blob), sheet_name="Data", header=None, engine=engine)
    kopf = roh.index[roh.iloc[:, 0].astype(str).str.strip().isin(["Series ID", "Mnemonic"])]   # alte Datei: "Mnemonic"
    if len(kopf) != 1:
        raise ValueError("RBA F2: Zeile 'Series ID' bzw. 'Mnemonic' fehlt")
    namen = roh.loc[kopf[0]].astype(str).str.strip()
    daten = roh.loc[kopf[0] + 1:].copy()
    daten.columns = namen
    datum = pd.to_datetime(daten.iloc[:, 0], errors="coerce", format="mixed")
    daten = daten[datum.notna()]
    daten.index = datum[datum.notna()]
    return _lang(daten, "AUD", "RBA", {"FCMYGBAG2D": "2J", "FCMYGBAG10D": "10J"})


def _snb_tabelle(text):
    zeilen = text.splitlines()
    kopf = next((i for i, z in enumerate(zeilen) if z.startswith('"Date"')), None)
    if kopf is None:
        raise ValueError("SNB: Kopfzeile fehlt")
    return pd.read_csv(io.StringIO("\n".join(zeilen[kopf:])), sep=";")


def parse_snb_alt(text):
    """SNB-Würfel rendoblid: Kassazinssätze der Eidgenossenschaft, endet Juli 2025."""
    roh = _snb_tabelle(text)
    roh = roh[roh["D0"].isin(["2J", "10J0"])].dropna(subset=["Value"])
    breit = roh.pivot(index="Date", columns="D0", values="Value")
    breit.index = pd.to_datetime(breit.index, format="%Y-%m-%d")
    return _lang(breit, "CHF", "SNB", {"2J": "2J", "10J0": "10J"})


def interpoliere(punkte, ziel, max_abstand):
    """Lineare Zinskurve zwischen der nächstkürzeren und nächstlängeren Anleihe. punkte = [(Restlaufzeit, Rendite), ...]."""
    p = sorted((lz, r) for lz, r in punkte if np.isfinite(lz) and np.isfinite(r))
    kurz = [x for x in p if x[0] <= ziel]
    lang = [x for x in p if x[0] >= ziel]
    if not kurz or not lang:
        return np.nan
    (l1, r1), (l2, r2) = kurz[-1], lang[0]
    if l2 - l1 > max_abstand:
        return np.nan
    return r1 if l2 == l1 else r1 + (r2 - r1) * (ziel - l1) / (l2 - l1)


def parse_snb_einzel(text):
    """SNB-Würfel rendoeid: Rendite und Restlaufzeit einzelner Bundesanleihen -> 2 und 10 Jahre interpoliert."""
    roh = _snb_tabelle(text).dropna(subset=["Value"])
    breit = roh.pivot_table(index=["Date", "d0"], columns="d1", values="Value").dropna()
    werte = []
    for datum, gruppe in breit.groupby(level=0):
        punkte = list(zip(gruppe["LZ"], gruppe["R1"]))
        werte.append((datum, interpoliere(punkte, 2.0, 3.0), interpoliere(punkte, 10.0, 5.0)))
    df = pd.DataFrame(werte, columns=["datum", "2J", "10J"]).set_index("datum")
    df.index = pd.to_datetime(df.index, format="%Y-%m-%d")
    return _lang(df, "CHF", "SNB-E", {"2J": "2J", "10J": "10J"})


def parse_oecd(text):
    """OECD Finanzmarkt monatlich: 3-Monats-Zins (alle außer GBP, dort endet die Reihe 02/2026) und 10-Jahres-Rendite (nur NZD)."""
    roh = pd.read_csv(io.StringIO(text), usecols=["REF_AREA", "MEASURE", "TIME_PERIOD", "OBS_VALUE"])
    zurueck = {v: k for k, v in OECD_CODE.items()}
    roh["waehrung"] = roh["REF_AREA"].map(zurueck)
    roh = roh.dropna(subset=["waehrung", "OBS_VALUE"])
    roh = roh[((roh["MEASURE"] == "IR3TIB") & (roh["waehrung"] != "GBP")) | ((roh["MEASURE"] == "IRLT") & (roh["waehrung"] == "NZD"))]
    return pd.DataFrame({
        "datum": pd.PeriodIndex(roh["TIME_PERIOD"], freq="M").end_time.normalize(),
        "waehrung": roh["waehrung"].values,
        "laufzeit": roh["MEASURE"].map({"IR3TIB": "3M", "IRLT": "10J"}).values,
        "wert": pd.to_numeric(roh["OBS_VALUE"]).values, "quelle": "OECD"})


def verfuegbar_ab_setzen(df):
    """Spalte verfuegbar_ab je Quelle (Regeln siehe Kopf der Datei)."""
    if not df["quelle"].isin(list(RENDITE_LAG) + ["SNB", "SNB-E", "OECD"]).all():
        raise ValueError("Renditen: unbekannte Quelle")
    df = df.copy()
    monatsende = df["datum"] + pd.offsets.MonthEnd(0)
    tage = df["quelle"].map(RENDITE_LAG)
    df["verfuegbar_ab"] = df["datum"] + pd.to_timedelta(tage.astype(float).fillna(0), unit="D")
    df.loc[df["quelle"] == "SNB", "verfuegbar_ab"] = monatsende + 32 * TAG
    df.loc[df["quelle"] == "SNB-E", "verfuegbar_ab"] = monatsende + 3 * TAG
    df.loc[df["quelle"] == "OECD", "verfuegbar_ab"] = df["datum"] + (OECD_LAG + SICHERHEIT) * TAG
    return df


def archiv_noetig(bisher_bis, aktuell_ab, heute):
    """Bank of England: Die kleine Datei enthält nur den laufenden Monat, das Archiv (40 MB) wird monatlich bis Ende Vormonat
    nachgetragen. Archiv laden, wenn eine Lücke vor dem laufenden Monat bleibt (in den ersten 10 Tagen des Monats prüfen,
    bis das Archiv nachgezogen hat) oder die Lücke ohnehin größer als 5 Tage ist."""
    if pd.isna(aktuell_ab):
        return False
    if bisher_bis < aktuell_ab - 5 * TAG:
        return True
    letzter_werktag_vormonat = pd.bdate_range(end=heute.replace(day=1) - TAG, periods=1)[0]
    return heute.day <= 10 and bisher_bis < letzter_werktag_vormonat


def zusammenfuehren(alt, neu):
    """Neue Zeilen ersetzen alte mit gleichem Schlüssel (Korrekturen der Quellen), alte Zeilen ohne Ersatz bleiben."""
    schluessel = ["datum", "waehrung", "laufzeit", "quelle"]
    df = pd.concat([alt, neu], ignore_index=True)
    df["datum"] = pd.to_datetime(df["datum"])
    df["wert"] = pd.to_numeric(df["wert"])
    df = df.drop_duplicates(schluessel, keep="last")
    return df.sort_values(["datum", "waehrung", "laufzeit"]).reset_index(drop=True)


def schweiz_zusammensetzen(df):
    """Für die Schweiz gilt bis Juli 2025 der SNB-Kassazins, danach die interpolierte Rendite (keine doppelten Tage)."""
    alt = df[df["quelle"] == "SNB"]
    if alt.empty:
        return df
    ende = alt["datum"].max()
    weg = (df["quelle"] == "SNB-E") & (df["datum"] <= ende)
    return df[~weg]


def pruefe_renditen(df):
    if df.duplicated(["datum", "waehrung", "laufzeit"]).any():
        raise ValueError("Renditen: doppelte Tage je Währung und Laufzeit")
    lo, hi = RENDITE_GRENZEN
    if not df["wert"].between(lo, hi).all():
        schlecht = df[~df["wert"].between(lo, hi)].head(3).to_dict("records")
        raise ValueError(f"Renditen: unplausible Werte {schlecht}")


def lade_renditen(voll=False, heute=None, alt=None):
    """Tägliche Renditen. voll=True holt alle Archive (Bank of England 40 MB, Japan, RBA alt, SNB alt) neu."""
    heute = pd.Timestamp(heute) if heute is not None else _heute()
    if alt is None:
        alt = lies_renditen() if (PFAD_RENDITE.exists() and not voll) else pd.DataFrame(columns=RENDITE_SPALTEN)
    alt = alt[RENDITE_SPALTEN[:-1]] if len(alt) else pd.DataFrame(columns=RENDITE_SPALTEN[:-1])
    ab = pd.Timestamp(START) if voll else heute - pd.Timedelta(days=60)
    teile = []

    def quelle(name, holen):
        try:
            teile.append(holen())
        except Exception as e:      # alte Zeilen dieser Quelle bleiben stehen
            LETZTE_FEHLER.append((f"Renditen {name}", str(e)))

    jahre = range(ab.year, heute.year + 1)
    quelle("USA", lambda: lade_ust(jahre, heute))
    quelle("Euroraum", lambda: parse_ezb_kurve(_get(URL["ezb_kurve"].format(start=ab.date())).text))

    def boe():
        aktuell = parse_boe_zip(_get(URL["boe_aktuell"]).content)
        bisher = alt[alt["quelle"] == "BOE"]["datum"]
        if voll or bisher.empty or archiv_noetig(bisher.max(), aktuell["datum"].min(), heute):
            jahre_archiv = ["2005 to 2015", "2016 to 2024", "2025 to present"] if (voll or bisher.empty) else ["2025 to present"]
            archiv = parse_boe_zip(_get(URL["boe_archiv"], timeout=600).content, nur=jahre_archiv)
            aktuell = pd.concat([archiv, aktuell], ignore_index=True)
        return aktuell
    quelle("Großbritannien", boe)

    # Japan: Archiv (bis Ende Vormonat, 1 MB) und aktueller Monat, beide immer, damit am Monatswechsel nichts fehlt
    quelle("Japan", lambda: pd.concat([parse_mof(_get(URL["mof_archiv"]).text),
                                       parse_mof(_get(URL["mof_aktuell"]).text)], ignore_index=True))
    quelle("Kanada", lambda: parse_boc_kurve(_get(URL["boc_kurve"].format(start=ab.date())).text))

    def rba():
        neu = parse_rba_kurve(_get(URL["rba_kurve"]).content, "openpyxl")
        if voll or alt[alt["quelle"] == "RBA"].empty:
            neu = pd.concat([parse_rba_kurve(_get(URL["rba_kurve_alt"]).content, "xlrd"), neu], ignore_index=True)
        return neu
    quelle("Australien", rba)

    def snb():
        start_einzel = "2024-01-01" if voll or alt[alt["quelle"] == "SNB-E"].empty else str((heute - pd.Timedelta(days=70)).date())
        neu = parse_snb_einzel(_get(URL["snb_einzel"].format(start=start_einzel)).text)
        if voll or alt[alt["quelle"] == "SNB"].empty:
            neu = pd.concat([parse_snb_alt(_get(URL["snb_alt"]).text), neu], ignore_index=True)
        return neu
    quelle("Schweiz", snb)
    quelle("OECD", lambda: parse_oecd(_get(URL["oecd"].format(gebiete="+".join(OECD_CODE.values()),
                                                                   start=START[:7]), timeout=180).text))
    if not teile:
        raise ValueError("Renditen: keine Quelle erreichbar")
    neu = pd.concat(teile, ignore_index=True)
    neu["datum"] = pd.to_datetime(neu["datum"])
    neu = neu.drop_duplicates(["datum", "waehrung", "laufzeit", "quelle"], keep="last")
    df = zusammenfuehren(alt, neu)
    df = df[(df["datum"] >= pd.Timestamp(START)) & (df["datum"] <= heute)]
    df = schweiz_zusammensetzen(df)
    df = verfuegbar_ab_setzen(df)[RENDITE_SPALTEN]
    pruefe_renditen(df)
    return df.reset_index(drop=True)


# ---------------------------------------------------------------- Real effektive Kurse (Bewertung)

def parse_bis_real(text):
    roh = pd.read_csv(io.StringIO(text), usecols=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"])
    roh["waehrung"] = roh["REF_AREA"].map({v: k for k, v in BIS_CODE.items()})
    breit = roh.dropna(subset=["waehrung"]).pivot(index="TIME_PERIOD", columns="waehrung", values="OBS_VALUE")
    fehlt = [w for w in WAEHRUNGEN if w not in breit.columns]
    if fehlt:
        raise ValueError(f"BIS real effektiv: Währungen fehlen {fehlt}")
    breit.index = pd.PeriodIndex(breit.index, freq="M").end_time.normalize()
    breit.index.name = "datum"
    df = breit[WAEHRUNGEN].sort_index()
    if (df <= 0).any().any():
        raise ValueError("BIS real effektiv: Index kleiner oder gleich 0")
    df.insert(0, "verfuegbar_ab", df.index + 35 * TAG)
    return df


def lade_real():
    gebiete = "+".join(BIS_CODE.values())
    try:
        text = _get(URL["bis_real"].format(gebiete=gebiete, start=START_REAL), timeout=180).text
    except Exception as e:          # dieselben BIS-Reihen aus dem amtlichen Gesamtdownload
        d = bis_ersatz.real_effektiv(BIS_CODE.values())
        text = d[d["TIME_PERIOD"] >= START_REAL].to_csv(index=False)
        print(f"BIS-Schnittstelle gestört ({type(e).__name__}), reale Wechselkurse aus der BIS-Komplettdatei")
    return parse_bis_real(text)


# ---------------------------------------------------------------- Makro mit Zeitstempel

def makro_mit_zeitstempel():
    """makro.csv und fundamental.csv als eine lange Tabelle mit Währung und verfuegbar_ab
    (Periodenende + übliche Verzögerung + 7 Tage Sicherheitsabstand)."""
    import fundamental
    import makro
    land_zu_w = {v: k for k, v in BIS_CODE.items()}
    teile = []
    for pfad, lag in ((makro.PFAD, lambda l, g: makro.SERIEN[(l, g)]["lag"]),
                      (fundamental.PFAD, lambda l, g: fundamental.VEROEFFENTLICHT_NACH[g])):
        t = pd.read_csv(pfad, parse_dates=["periode"])
        t["lag"] = [lag(l, g) for l, g in zip(t["land"], t["groesse"])]
        t["verfuegbar_ab"] = t["periode"] + pd.to_timedelta(t["lag"] + SICHERHEIT, unit="D")
        teile.append(t)
    df = pd.concat(teile, ignore_index=True)
    df.insert(0, "waehrung", df.pop("land").map(land_zu_w))
    return df.drop(columns="lag")


# ---------------------------------------------------------------- Lesen und Stichtag

def lies_kurse():
    return pd.read_csv(PFAD_KURSE, index_col="datum", parse_dates=["datum", "verfuegbar_ab"])


def lies_leitzinsen():
    return pd.read_csv(PFAD_LEITZINS, index_col="datum", parse_dates=["datum", "verfuegbar_ab"])


def lies_renditen():
    return pd.read_csv(PFAD_RENDITE, parse_dates=["datum", "verfuegbar_ab"])


def lies_real():
    return pd.read_csv(PFAD_REAL, index_col="datum", parse_dates=["datum", "verfuegbar_ab"])


def bekannt_am(tabelle, tag):
    """Nur die Zeilen, die am Tag `tag` (Signal bis 23:59 UTC) schon veröffentlicht waren."""
    return tabelle[tabelle["verfuegbar_ab"] <= pd.Timestamp(tag)]


def letzter_stand(tabelle, tag, schluessel=None):
    """Letzter bekannter Wert am Stichtag. Breite Tabellen: letzte Zeile. Lange Tabellen: je Schlüssel die jüngste Beobachtung."""
    t = bekannt_am(tabelle, tag)
    if schluessel is None:
        return t.iloc[-1] if len(t) else None
    return t.sort_values("datum").groupby(schluessel).tail(1).set_index(schluessel)


# ---------------------------------------------------------------- Gesamtlauf

def lade(voll=False):
    """Alle vier Teile laden und speichern. Fällt ein Teil aus, bleibt seine alte Datei und der Grund steht in LETZTE_FEHLER."""
    LETZTE_FEHLER.clear()
    DATEN.mkdir(exist_ok=True)
    ergebnis = {}
    teile = [
        ("Kurse", PFAD_KURSE, lade_kurse, True),
        ("Leitzinsen", PFAD_LEITZINS, lade_leitzinsen, True),
        ("Renditen", PFAD_RENDITE, lambda: lade_renditen(voll=voll), False),
        ("Real effektiv", PFAD_REAL, lade_real, True),
    ]
    for name, pfad, holen, mit_index in teile:
        try:
            df = holen()
            df.to_csv(pfad, index=mit_index, float_format="%.6g", date_format="%Y-%m-%d")
            ergebnis[name] = df
        except Exception as e:
            LETZTE_FEHLER.append((name, str(e)))
    # Forschungsarchiv bleibt getrennt von Leitzinsen und Renditen der Ampel.
    import nzd_daten
    try:
        ergebnis["NZD Forschung"] = nzd_daten.aktualisieren()
        LETZTE_FEHLER.extend(("NZD Forschung " + r, e) for r, e in nzd_daten.LETZTE_FEHLER)
    except Exception as e:
        LETZTE_FEHLER.append(("NZD Forschung", str(e)))
    return ergebnis


def bericht(kurse, leitzins, renditen, real):
    """Kurzer Überblick: letzter Datenstand je Reihe und aktuelle Werte (für die Stichproben)."""
    z = []
    z.append(f"EZB-Kurse: {len(kurse)} Tage, {kurse.index.min().date()} bis {kurse.index.max().date()}")
    for p in ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/NZD", "GBP/JPY", "EUR/CHF"]:
        s = paar(kurse, p).dropna()
        z.append(f"  {p:8s} {s.iloc[-1]:.5g}  ({s.index[-1].date()})")
    z.append(f"Leitzinsen bis {leitzins.index.max().date()}:")
    for w in WAEHRUNGEN:
        s = leitzins[w].dropna()
        z.append(f"  {w}  {s.iloc[-1]:.3f} %  (Stand {s.index[-1].date()})")
    z.append("Renditen (jüngster Wert je Währung und Laufzeit):")
    letzte = renditen.sort_values("datum").groupby(["waehrung", "laufzeit"]).tail(1)
    for r in letzte.sort_values(["waehrung", "laufzeit"]).itertuples():
        z.append(f"  {r.waehrung} {r.laufzeit:3s} {r.wert:7.3f} %  {r.datum.date()}  {r.quelle:6s} bekannt ab {r.verfuegbar_ab.date()}")
    z.append(f"Real effektiv (BIS) bis {real.index.max().date()}")
    return "\n".join(z)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    erg = lade(voll="voll" in sys.argv[1:])
    for teil, grund in LETZTE_FEHLER:
        print(f"FEHLER {teil}: {grund}")
    try:
        print(bericht(lies_kurse(), lies_leitzinsen(), lies_renditen(), lies_real()))
    except FileNotFoundError as e:
        print(f"Bericht nicht möglich: {e}")
