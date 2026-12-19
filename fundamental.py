r"""Etappe 8: Wachstum (BIP) und Leistungsbilanz der 8 Länder, beide von der OECD (kostenlos, ohne Schlüssel).

  BIP             reales Wachstum zum Vorjahresquartal in Prozent (OECD Quarterly National Accounts, saisonbereinigt)
  Leistungsbilanz Saldo in Prozent der Wirtschaftsleistung, je Quartal (OECD Balance of Payments)

Beide Reihen kommen quartalsweise und spät (etwa 1 bis 3 Monate nach Quartalsende). Sie ändern sich deshalb nur selten,
das ist bei diesen Faktoren so gewollt: Sie beschreiben die Lage eines Landes, nicht die Stimmung der Woche.
Datum einer Beobachtung = Quartalsende.

Start:  .venv/Scripts/python.exe fundamental.py          (lädt neu, speichert daten/fundamental.csv und zeigt die Kennzahlen)
"""
import io
import re
import sys
from pathlib import Path

import pandas as pd
import quellen_http

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "fundamental.csv"
LETZTE_FEHLER = []
START = "2005-Q1"
OECD = {"US": "USA", "XM": "EA", "GB": "GBR", "JP": "JPN", "CH": "CHE", "AU": "AUS", "NZ": "NZL", "CA": "CAN"}
ZURUECK = {v: k for k, v in OECD.items()}
GEBIETE = "+".join(OECD.values())
URL = {
    "bip": "https://sdmx.oecd.org/public/rest/data/OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1/"
           "Q.." + GEBIETE + ".S1..B1GQ......GY.?startPeriod={start}&dimensionAtObservation=AllDimensions&format=csvfilewithlabels",
    "leistungsbilanz": "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_BOP@DF_BOP,1.0/"
                       + GEBIETE + "..CA.B..Q.PT_B1GQ.?startPeriod={start}&dimensionAtObservation=AllDimensions&format=csvfilewithlabels",
}
GRENZEN = {"bip": (-30, 30), "leistungsbilanz": (-25, 30)}
VEROEFFENTLICHT_NACH = {"bip": 60, "leistungsbilanz": 90}      # grobe Verzögerung in Tagen nach Quartalsende, nur für Rückblicke


def quartalsende(jahr, quartal):
    return pd.Timestamp(year=int(jahr), month=int(quartal) * 3, day=1) + pd.offsets.MonthEnd(0)


def parse(text, groesse):
    """OECD-CSV -> Tabelle (land, groesse, periode, wert). Nur Quartale. Bei mehreren Zeilen je Land und Quartal zählt die erste."""
    d = pd.read_csv(io.StringIO(text), low_memory=False)
    zeilen = []
    for _, r in d.iterrows():
        land = ZURUECK.get(str(r["REF_AREA"]))
        m = re.match(r"(\d{4})-Q(\d)$", str(r["TIME_PERIOD"]))
        if land is None or m is None or pd.isna(r["OBS_VALUE"]):
            continue
        zeilen.append({"land": land, "groesse": groesse, "periode": quartalsende(m.group(1), m.group(2)), "wert": float(r["OBS_VALUE"])})
    tab = pd.DataFrame(zeilen, columns=["land", "groesse", "periode", "wert"])
    return tab.drop_duplicates(["land", "groesse", "periode"])


def lade_alle():
    """Lädt beide Reihen. Gibt (Tabelle, Fehlerliste) zurück. Fällt eine Reihe oder ein Land aus, laufen die anderen weiter."""
    teile, fehler = [], []
    for groesse, url in URL.items():
        try:
            r = quellen_http.holen(url.format(start=START), headers={"Accept": "application/vnd.sdmx.data+csv"}, timeout=180)
            r.raise_for_status()
            tab = parse(r.text, groesse)
            for land in OECD:
                if tab[tab["land"] == land].empty:
                    fehler.append(((land, groesse), "keine Daten"))
            teile.append(tab)
        except Exception as e:
            fehler += [((land, groesse), str(e)[:120]) for land in OECD]
    tab = pd.concat(teile, ignore_index=True) if teile else pd.DataFrame(columns=["land", "groesse", "periode", "wert"])
    return tab, fehler


def pruefe(tab):
    for (land, groesse), g in tab.groupby(["land", "groesse"]):
        lo, hi = GRENZEN[groesse]
        if (g["wert"] < lo).any() or (g["wert"] > hi).any():
            raise RuntimeError(f"Fundamental: unplausible Werte bei {land} {groesse}")


def lade(neu=False):
    """Tabelle aus der Datei, oder neu geladen. Fällt eine Reihe aus, bleibt ihre alte Fassung erhalten."""
    alt = pd.read_csv(PFAD, parse_dates=["periode"]) if PFAD.exists() else None
    if alt is not None and not neu:
        return alt
    tab, fehler = lade_alle()
    LETZTE_FEHLER[:] = fehler
    if alt is not None:
        fehlen = {k for k, _ in fehler}
        behalten = alt[[(l, g) in fehlen for l, g in zip(alt["land"], alt["groesse"])]]
        tab = pd.concat([tab, behalten], ignore_index=True)
    if tab.empty:
        raise RuntimeError("Fundamental: keine Daten geladen")
    pruefe(tab)
    tab = tab.sort_values(["land", "groesse", "periode"]).reset_index(drop=True)
    DATEN.mkdir(exist_ok=True)
    tab.to_csv(PFAD, index=False, float_format="%.4f", date_format="%Y-%m-%d")
    return tab


def serie(tab, land, groesse, bis=None, rueckblick=False):
    """rueckblick=True: nur Quartale, die am Tag `bis` vermutlich schon veröffentlicht waren (siehe VEROEFFENTLICHT_NACH)."""
    g = tab[(tab["land"] == land) & (tab["groesse"] == groesse)].sort_values("periode")
    s = pd.Series(g["wert"].values, index=pd.DatetimeIndex(g["periode"]))
    if bis is None:
        return s
    grenze = pd.Timestamp(bis) - (pd.Timedelta(days=VEROEFFENTLICHT_NACH[groesse]) if rueckblick else pd.Timedelta(0))
    return s[s.index <= grenze]


def kennzahlen(tab, land, bis=None, rueckblick=False):
    """BIP: letztes Wachstum, Wachstum 2 Quartale vorher, Median der letzten 10 Jahre. Leistungsbilanz: Durchschnitt der letzten 4 Quartale.
    bis = nur Quartale bis zu diesem Datum (für Rückblicke). Fehlende Werte bleiben None."""
    aus = {"land": land}
    b = serie(tab, land, "bip", bis, rueckblick)
    if len(b) >= 3:
        aus["bip"] = round(float(b.iloc[-1]), 2)
        aus["bip_periode"] = b.index[-1].strftime("%Y-%m-%d")
        aus["bip_beschleunigung"] = round(float(b.iloc[-1] - b.iloc[-3]), 2)
        zehn = b[b.index > b.index[-1] - pd.DateOffset(years=10)]
        aus["bip_trend"] = round(float(zehn.median()), 2)
        aus["bip_abstand_trend"] = round(float(b.iloc[-1] - zehn.median()), 2)
    lb = serie(tab, land, "leistungsbilanz", bis, rueckblick)
    if len(lb) >= 4:
        aus["leistungsbilanz"] = round(float(lb.iloc[-4:].mean()), 2)
        aus["leistungsbilanz_periode"] = lb.index[-1].strftime("%Y-%m-%d")
    return aus


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tab = lade(neu=True)
    print(f"Fundamental gespeichert: {PFAD} ({len(tab)} Zeilen)")
    if LETZTE_FEHLER:
        print("Fehler:", LETZTE_FEHLER)
    for land in OECD:
        print(land, kennzahlen(tab, land))
