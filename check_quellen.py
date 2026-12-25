"""Fragt jede Datenquelle einmal an und zeigt, ob sie erreichbar und frisch ist."""
import io
import sys
import warnings
from datetime import datetime, timezone

import pandas as pd
import bis_ersatz
import quellen_http
import fred_daten

import config
import zinsen

warnings.filterwarnings("ignore")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
HEUTE = pd.Timestamp(datetime.now(timezone.utc).date())
ERGEBNISSE = []
DETAILS = []  # je Quelle: Name, Status (OK/GELB/ROT), Text, Alter in Tagen


def ampel(quelle, letztes_datum):
    gruen, gelb = config.FRISCHE[quelle]
    alter = (HEUTE - pd.Timestamp(letztes_datum)).days
    return ("OK  " if alter <= gruen else "GELB" if alter <= gelb else "ROT "), alter


def zeige(quelle, detail, status=None, alter=None):
    text = f"[{status or 'OK  '}] {quelle:11s} {detail}"
    if alter is not None:
        text += f" (Alter {alter} Tage)"
    print(text)
    ERGEBNISSE.append(status or "OK  ")
    DETAILS.append({"quelle": quelle, "status": (status or "OK  ").strip(), "text": detail, "alter": alter})


def cot():
    codes = [m["cftc"] for m in config.MAERKTE.values()]
    liste = ",".join(f"'{c}'" for c in codes)
    for art, ds in config.CFTC_DATASETS.items():
        try:
            r = quellen_http.holen(config.CFTC_URL + ds + ".json", timeout=60, params={
                "$select": "cftc_contract_market_code,max(report_date_as_yyyy_mm_dd) as letzte",
                "$where": f"cftc_contract_market_code in ({liste})",
                "$group": "cftc_contract_market_code"})
            r.raise_for_status()
            df = pd.DataFrame(r.json())
            gefunden = len(df)
            letzte = pd.to_datetime(df["letzte"]).min()
            fehlt = set(codes) - set(df["cftc_contract_market_code"])
            status, alter = ampel("COT", letzte)
            if gefunden < len(codes):
                status = "ROT "
            zeige(f"CFTC {art}", f"{gefunden} von {len(codes)} Währungen, ältester letzter Stichtag {letzte.date()}"
                  + (f", FEHLT: {sorted(fehlt)}" if fehlt else ""), status, alter)
        except Exception as e:
            zeige(f"CFTC {art}", f"Fehler: {e}", "ROT ")


def yahoo():
    import yfinance as yf
    fehler, aeltester = [], None
    for k, m in config.MAERKTE.items():
        try:
            d = yf.download(m["yahoo"], period="10d", interval="1d", progress=False, auto_adjust=False)
            if d.empty:
                fehler.append(k)
                continue
            letzter = d.index[-1].tz_localize(None) if d.index.tz else d.index[-1]
            aeltester = letzter if aeltester is None else min(aeltester, letzter)
        except Exception:
            fehler.append(k)
    if aeltester is None:
        zeige("Yahoo", "keine Daten", "ROT ")
        return
    status, alter = ampel("Yahoo", aeltester)
    if fehler:
        status = "ROT "
    zeige("Yahoo", f"{len(config.MAERKTE) - len(fehler)} von {len(config.MAERKTE)} Währungen, ältester letzter Kurs {aeltester.date()}"
          + (f", FEHLT: {fehler}" if fehler else ""), status, alter)


def fred():
    serien = {k: m["fred"] for k, m in config.MAERKTE.items() if m["fred"]}
    aeltester, fehler = None, []
    for k, s in serien.items():
        try:
            t = fred_daten.text(s)
            d = pd.read_csv(io.StringIO(t))
            d = d[pd.to_numeric(d.iloc[:, 1], errors="coerce").notna()]
            letzt = pd.Timestamp(d.iloc[-1, 0])
            aeltester = letzt if aeltester is None else min(aeltester, letzt)
        except Exception:
            fehler.append(k)
    if aeltester is None:
        zeige("FRED Kurse", "keine Daten", "ROT ")
        return
    status, alter = ampel("FRED Kurse", aeltester)
    if fehler:
        status = "ROT "
    zeige("FRED Kurse", f"{len(serien) - len(fehler)} von {len(serien)} Kassakursen, ältester letzter Wert {aeltester.date()}"
          + (f", FEHLT: {fehler}" if fehler else ""), status, alter)


def bis():
    laender = "+".join(m["bis"] for m in config.MAERKTE.values())
    try:
        ersatz = ""
        try:
            r = quellen_http.holen(f"https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.{laender}",
                             params={"lastNObservations": 1, "format": "csv"}, timeout=60)
            r.raise_for_status()
            d = pd.read_csv(io.StringIO(r.text))
        except Exception:
            d = bis_ersatz.leitzinsen(zinsen.LAENDER)       # im selben Lauf schon geladen, kein zweiter Download
            ersatz = ", Schnittstelle gestört, Komplettdatei genutzt"
        d = d.groupby("REF_AREA")["TIME_PERIOD"].max()
        soll = {m["bis"] for m in config.MAERKTE.values()}
        letzt = pd.to_datetime(d).min()
        status, alter = ampel("BIS Zinsen", letzt)
        if soll - set(d.index):
            status = "ROT "
        zeige("BIS Zinsen", f"{len(d)} Länder, ältester letzter Wert {letzt.date()}{ersatz}", status, alter)
    except Exception as e:
        zeige("BIS Zinsen", f"Fehler: {e}", "ROT ")


def ezb_eurostat():
    try:
        r = quellen_http.holen("https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV"
                         "?lastNObservations=1&format=csvdata", timeout=60)
        r.raise_for_status()
        d = pd.read_csv(io.StringIO(r.text))
        zeige("EZB", f"erreichbar, Einlagenzins {d['OBS_VALUE'].iloc[-1]} % ({d['TIME_PERIOD'].iloc[-1]})")
    except Exception as e:
        zeige("EZB", f"Fehler: {e}", "ROT ")
    try:
        r = quellen_http.holen("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_m"
                         "?geo=EA21&sex=T&age=TOTAL&unit=PC_ACT&s_adj=SA&lastTimePeriod=3", timeout=60)
        r.raise_for_status()
        j = r.json()
        zeit = {v: k for k, v in j["dimension"]["time"]["category"]["index"].items()}
        werte = {zeit[int(i)]: v for i, v in j["value"].items()}  # Zeiträume ohne Wert fehlen hier
        if not werte:
            zeige("Eurostat", "erreichbar, aber ohne Werte", "ROT ")
        else:
            letzt = max(werte)
            zeige("Eurostat", f"erreichbar, Euroraum (EA21) Arbeitslosenquote {werte[letzt]} % (letzter Wert {letzt})")
    except Exception as e:
        zeige("Eurostat", f"Fehler: {e}", "ROT ")


def umfeld():
    """Prüft das Umfeld-Archiv (Punkt 6a): letzter gespeicherter Tag je Reihe."""
    import umfeld as uf
    for r, stand in uf.stand(tag=HEUTE).items():
        name = "Umfeld " + uf.REIHEN[r][2]
        if stand is None:
            zeige(name, "Keine Daten", "ROT ")
            continue
        datum, alter = stand
        if alter <= 0:
            zeige(name, f"Unzulässiger Datenstand {datum.date()}", "ROT ", alter)
            continue
        luecke = len(pd.bdate_range(datum + pd.Timedelta(days=1), HEUTE, inclusive="left")) if alter > 1 else 0
        ok, gelb = config.UMFELD_FRISCHE[r]
        status = "OK  " if luecke <= ok else "GELB" if luecke <= gelb else "ROT "
        zeige(name, f"Stand {datum.date()}, seither {luecke} abgeschlossene Tage (Mo bis Fr)", status, alter)


def nzd_forschung():
    import nzd_daten
    for q in nzd_daten.quellenstand(tag=HEUTE):
        zeige("NZD " + q["reihe"], q["text"], q["status"].ljust(4), q["alter"])


def alle():
    """Prüft alle Quellen und gibt die Einzelergebnisse zurück (Liste von Wörterbüchern)."""
    ERGEBNISSE.clear()
    DETAILS.clear()
    for f in (cot, yahoo, fred, bis, ezb_eurostat, umfeld, nzd_forschung):
        try:
            f()
        except Exception as e:  # eine kaputte Prüfung darf die anderen nicht stoppen
            zeige(f.__name__, f"Prüfung abgestürzt: {e}", "ROT ")
    return list(DETAILS)


if __name__ == "__main__":
    print(f"Quellen-Prüfung vom {HEUTE.date()}\n")
    alle()
    rot = ERGEBNISSE.count("ROT ")
    print(f"\n{'ALLES OK' if rot == 0 and 'GELB' not in ERGEBNISSE else str(rot) + ' Quelle(n) ROT, ' + str(ERGEBNISSE.count('GELB')) + ' GELB'}")
