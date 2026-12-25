"""Wirtschaftskalender von Forex Factory: Termine mit Forecast und Previous (seit 10.12.2026, Wunsch von Fynn).

Quelle: der offizielle Wochen-Export von Forex Factory (nfs.faireconomy.media/ff_calendar_thisweek.xml), Rückfall auf
dieselben Daten als JSON. Der Export enthält nur die laufende Woche (Sonntag bis Samstag) und KEIN Actual.
Die Kalenderseite selbst (mit Actual) sperrt automatische Abrufe, das wird bewusst nicht umgangen. Stattdessen hat
jeder Termin einen Link zu seiner FF-Seite, dort steht das Actual.

Gespeichert wird in daten/kalender_ff.csv (nur die 8 Währungen des Dashboards), damit vergangene Wochen erhalten bleiben,
wenn der Export auf die neue Woche springt. Zeiten als UTC, die Seite rechnet sie in deutsche Zeit um.

Start zum Testen:  .venv/Scripts/python.exe ff_kalender.py
"""
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

HIER = Path(__file__).parent
DATEI = HIER / "daten" / "kalender_ff.csv"
EXPORT_XML = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
EXPORT_JSON = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
WAEHRUNGEN = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD"]
SPALTEN = ["id", "zeit_utc", "waehrung", "impact", "titel", "zeit_text", "forecast", "previous", "url"]
IMPACT = {"high": "hoch", "medium": "mittel", "low": "niedrig", "holiday": "feiertag"}
UHR = re.compile(r"^(\d{1,2}):(\d{2})([ap]m)$")


def _id(titel, waehrung, zeit):
    return hashlib.sha1(f"{titel}|{waehrung}|{zeit}".encode()).hexdigest()[:12]


def _zeile(titel, waehrung, zeit, zeit_text, impact, forecast, previous, url):
    return {"id": _id(titel, waehrung, zeit), "zeit_utc": zeit, "waehrung": waehrung,
            "impact": IMPACT.get(str(impact).strip().lower(), "niedrig"), "titel": titel, "zeit_text": zeit_text,
            "forecast": forecast or "", "previous": previous or "", "url": url or ""}


def lies_xml(inhalt):
    """Termine aus dem XML-Export. Datum MM-DD-JJJJ, Uhrzeit in UTC ("1:30pm") oder ein Text wie "All Day"/"Tentative"."""
    aus = []
    for e in ET.fromstring(inhalt).findall("event"):
        f = {c.tag: (c.text or "").strip() for c in e}
        if f.get("country") not in WAEHRUNGEN:
            continue
        tag = datetime.strptime(f["date"], "%m-%d-%Y")
        m = UHR.match(f.get("time", ""))
        if m:
            std = int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0)
            zeit, text = tag.replace(hour=std, minute=int(m.group(2))), ""
        else:
            zeit, text = tag, f.get("time", "")
        aus.append(_zeile(f["title"], f["country"], zeit.strftime("%Y-%m-%dT%H:%M:%SZ"), text, f.get("impact"),
                          f.get("forecast"), f.get("previous"), f.get("url")))
    return aus


def lies_json(daten):
    """Rückfall: dieselben Termine aus dem JSON-Export (ohne Link, Zeit mit Zeitzone)."""
    aus = []
    for e in daten:
        if e.get("country") not in WAEHRUNGEN:
            continue
        zeit = pd.Timestamp(e["date"]).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        aus.append(_zeile(e["title"], e["country"], zeit, "", e.get("impact"), e.get("forecast"), e.get("previous"), ""))
    return aus


def lies():
    if not DATEI.exists():
        return pd.DataFrame(columns=SPALTEN)
    return pd.read_csv(DATEI, dtype=str, keep_default_na=False).reindex(columns=SPALTEN, fill_value="")


def zusammenfuehren(alt, neu):
    """Die abgerufene Woche ersetzt alles im selben Zeitraum (so verschwinden verschobene oder gestrichene Termine).
    Ältere Wochen bleiben. Fehlt beim neuen Abruf ein Link, wird der alte behalten."""
    neu = pd.DataFrame(neu, columns=SPALTEN).astype(str)
    alt = alt.astype(str) if len(alt) else pd.DataFrame(columns=SPALTEN)
    if neu.empty:
        return alt
    links = dict(zip(alt["id"], alt["url"]))
    neu["url"] = [u or links.get(i, "") for i, u in zip(neu["id"], neu["url"])]
    von, bis = neu["zeit_utc"].min()[:10], neu["zeit_utc"].max()[:10] + "T99"
    bleibt = alt[((alt["zeit_utc"] < von) | (alt["zeit_utc"] > bis)) & ~alt["id"].isin(neu["id"])]
    df = pd.concat([bleibt, neu], ignore_index=True).drop_duplicates("id", keep="last")
    return df.sort_values(["zeit_utc", "waehrung", "titel"]).reset_index(drop=True)[SPALTEN]


def lade(holen=None, frisch=None):
    """Holt die laufende Woche und speichert. Gibt {"quelle": "xml"|"json"|"alt", "fehler": Text oder None} zurück. Wirft nie."""
    holen = holen or (lambda url: requests.get(url, timeout=30))
    df, fehler, quelle, termine = lies(), [], "alt", []
    try:
        r = holen(EXPORT_XML)
        r.raise_for_status()
        termine, quelle = lies_xml(r.content), "xml"
    except Exception as e:
        fehler.append(f"FF-Export XML: {e}")
        try:
            r = holen(EXPORT_JSON)
            r.raise_for_status()
            termine, quelle = lies_json(r.json()), "json"
        except Exception as e2:
            fehler.append(f"FF-Export JSON: {e2}")
    if termine:
        df = zusammenfuehren(df, termine)
        DATEI.parent.mkdir(exist_ok=True)
        df.to_csv(DATEI, index=False)
        if frisch is not None:
            frisch.extend(termine)
    elif quelle != "alt":
        fehler.append("Export ohne Termine der 8 Währungen")
        quelle = "alt"
    return {"quelle": quelle, "fehler": "; ".join(fehler) or None}


def reicht_bis(df):
    """Letzter Tag, den der gespeicherte Kalender abdeckt: der Samstag der jüngsten Woche (FF-Woche Sonntag bis Samstag),
    in deutscher Zeit. None ohne Daten."""
    if df is None or df.empty:
        return None
    letzter = pd.to_datetime(df["zeit_utc"], utc=True).dt.tz_convert("Europe/Berlin").max().tz_localize(None).normalize()
    return letzter + pd.Timedelta(days=(5 - letzter.day_of_week) % 7)


def fuer_seite(heute=None, df=None, status=None):
    """Termine von Montag der Vorwoche bis Sonntag der nächsten Woche, kompakt für die Seite."""
    df = lies() if df is None else df
    if df.empty:
        return None
    h = pd.Timestamp(heute or datetime.now(timezone.utc).date())
    # einen Tag Rand auf beiden Seiten, weil die Seite nach deutschem Datum filtert und UTC eine Stunde zurückliegt
    von = (h - pd.Timedelta(days=h.day_of_week + 8)).strftime("%Y-%m-%d")
    bis = (h + pd.Timedelta(days=15 - h.day_of_week)).strftime("%Y-%m-%d")
    t = df[(df["zeit_utc"] >= von) & (df["zeit_utc"] < bis)]
    felder = ["zeit_utc", "waehrung", "impact", "titel", "zeit_text", "forecast", "previous", "url"]
    return {"felder": felder, "termine": [list(z) for z in t[felder].itertuples(index=False)],
            "bis": df["zeit_utc"].max(), "reicht_bis": reicht_bis(df).strftime("%Y-%m-%d"), "quelle": (status or {}).get("quelle"), "fehler": (status or {}).get("fehler")}


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(lade())
    d = lies()
    print(len(d), "Termine,", d["zeit_utc"].min(), "bis", d["zeit_utc"].max(), "| mit Link:", int((d["url"] != "").sum()))
