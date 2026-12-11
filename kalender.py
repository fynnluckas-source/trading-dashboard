"""Etappe 5: Termine der Zinsentscheide der 8 Notenbanken (nur Anzeige, kein Teil des Punktesystems).

Die Termine stehen fest in dieser Datei, weil die Notenbanken sie ein Jahr im Voraus veröffentlichen.
Erstmals abgelesen am 11.10.2026, am 10.12.2026 für ganz 2027 ergänzt (Webseiten von Fed, EZB, BoE, BoJ, SNB, RBA, BoC;
die RBNZ-Seite sperrt automatische Abrufe, ihre Termine stammen aus der Suche auf dieser Seite und den Ereignisseiten der RBNZ).
Die Fed nennt für 2027 nur 8 Sitzungen bis November, alle "vorläufig bis zur Sitzung davor". Wird die Liste knapp,
zeigt die Seite einen Hinweis. Zeiten sind je Notenbank unterschiedlich (Ortszeit), deshalb steht hier nur der Tag.
"""
import pandas as pd

STAND = "2026-12-10"
WARN_TAGE = 45        # läuft der letzte Termin in weniger als so vielen Tagen aus, gibt es einen Hinweis

NOTENBANKEN = {
    "DX": ("Fed", "US-Notenbank"),
    "6E": ("EZB", "Europäische Zentralbank"),
    "6B": ("BoE", "Bank of England"),
    "6J": ("BoJ", "Bank of Japan"),
    "6S": ("SNB", "Schweizerische Nationalbank"),
    "6A": ("RBA", "Reserve Bank of Australia"),
    "6N": ("RBNZ", "Reserve Bank of New Zealand"),
    "6C": ("BoC", "Bank of Canada"),
}

TERMINE = {
    "DX": ["2026-10-28", "2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28",
           "2027-09-15", "2027-10-27", "2027-11-17"],
    "6E": ["2026-10-29", "2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29", "2027-06-10", "2027-07-22",
           "2027-09-09", "2027-10-28", "2027-12-16"],
    "6B": ["2026-11-05", "2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29", "2027-06-17", "2027-07-29",
           "2027-09-16", "2027-11-04", "2027-12-16"],
    "6J": ["2026-10-30", "2026-12-18", "2027-01-22", "2027-03-18", "2027-04-28", "2027-06-11", "2027-07-22",
           "2027-09-22", "2027-10-29", "2027-12-17"],
    "6S": ["2026-12-10", "2027-03-18", "2027-06-24", "2027-09-23", "2027-12-16"],
    "6A": ["2026-11-03", "2026-12-08", "2027-02-09", "2027-03-23", "2027-05-04", "2027-06-22", "2027-08-10",
           "2027-09-28", "2027-11-02", "2027-12-14"],
    "6N": ["2026-10-28", "2026-12-09", "2027-02-10", "2027-03-17", "2027-05-05", "2027-06-16", "2027-08-04",
           "2027-09-15", "2027-10-27", "2027-12-08"],
    "6C": ["2026-10-28", "2026-12-09", "2027-01-27", "2027-03-03", "2027-04-28", "2027-06-02", "2027-07-21",
           "2027-09-08", "2027-10-27", "2027-12-08"],
}
# Die SNB entscheidet nur viermal im Jahr (März, Juni, September, Dezember).
ANMERKUNG = {
    "DX": "Fed-Termine 2027 laut Fed vorläufig, für Dezember 2027 nennt sie noch keinen.",
    "6N": "Ab 2027 entscheidet die RBNZ achtmal im Jahr.",
    "6S": "Die SNB entscheidet nur viermal im Jahr (März, Juni, September, Dezember).",
}


def naechste(heute, termine=None):
    """Nächster Termin je Markt ab heute (heute zählt mit). {markt: {"datum", "tage", "danach"}}; datum None, wenn die Liste leer ist."""
    termine = TERMINE if termine is None else termine
    h = pd.Timestamp(heute).normalize()
    aus = {}
    for m in NOTENBANKEN:
        liste = sorted(pd.Timestamp(t) for t in termine.get(m, []))
        kommend = [t for t in liste if t >= h]
        if not kommend:
            aus[m] = {"datum": None, "tage": None, "danach": None}
            continue
        aus[m] = {"datum": kommend[0].strftime("%Y-%m-%d"), "tage": int((kommend[0] - h).days),
                  "danach": kommend[1].strftime("%Y-%m-%d") if len(kommend) > 1 else None}
    return aus


def liste_ab(heute, tage=120, termine=None):
    """Alle Termine der nächsten `tage` Tage, nach Datum sortiert."""
    termine = TERMINE if termine is None else termine
    h = pd.Timestamp(heute).normalize()
    z = []
    for m, ts in termine.items():
        for t in ts:
            d = pd.Timestamp(t)
            if h <= d <= h + pd.Timedelta(days=tage):
                z.append({"datum": d.strftime("%Y-%m-%d"), "tage": int((d - h).days), "markt": m, "bank": NOTENBANKEN[m][0]})
    return sorted(z, key=lambda x: (x["datum"], x["markt"]))


def letzter_termin(termine=None):
    termine = TERMINE if termine is None else termine
    return max(pd.Timestamp(t) for ts in termine.values() for t in ts)


def berechne(heute, termine=None):
    """Alles für die Seite, inklusive Warnung, wenn die Terminliste bald ausläuft."""
    termine = TERMINE if termine is None else termine
    h = pd.Timestamp(heute).normalize()
    rest = int((letzter_termin(termine) - h).days)
    n = naechste(h, termine)
    fehlend = [m for m in NOTENBANKEN if n[m]["datum"] is None]
    warnung = None
    if fehlend:
        warnung = f"Für {', '.join(fehlend)} gibt es keinen kommenden Termin mehr in der Liste."
    elif rest < WARN_TAGE:
        warnung = f"Die Terminliste endet in {rest} Tagen. Neue Termine müssen eingetragen werden."
    return {"stand_liste": STAND, "letzter_termin": letzter_termin(termine).strftime("%Y-%m-%d"), "warnung": warnung,
            "naechste": n, "liste": liste_ab(h, 120, termine),
            "banken": {m: {"kurz": NOTENBANKEN[m][0], "name": NOTENBANKEN[m][1], "anmerkung": ANMERKUNG.get(m)} for m in NOTENBANKEN}}


# ---------------------------------------------------------------------------------------------------------------
# Datenveröffentlichungen (Inflation, Arbeitsmarkt): nur Termine, die auf offiziellen Seiten stehen. Am 11.12.2026 für 2027
# ergänzt (Claude, Variante B mit Fynn). Quellen:
#   USA  BLS-Jahresplan 2027 (bls.gov sperrt automatische Abrufe, Termine über die Websuche aus den BLS-Seiten gelesen)
#   EUR  Inflation-Schnellschätzung: Statistikkalender der EZB (gleicher Tag wie Eurostat). Arbeitslosigkeit fehlt (kaum Wirkung).
#   GBP  ONS, je Veröffentlichung die Seite ons.gov.uk/releases/... (CPI und UK labour market, ganz 2027)
#   JPY  Statistics Bureau of Japan, "Schedule of Release" (Landes-CPI und Tokio-CPI, nur bis März 2027 veröffentlicht)
#   AUD  ABS-Veröffentlichungskalender (nur bis Mai 2027 veröffentlicht)
#   CAD  StatCan: bis März aus der StatCan-Datei der Hauptindikatoren, April bis Juni aus dem StatCan-Jahresplan 2027
#        (PDF über die Websuche, die StatCan-Seite blockt automatische Abrufe; Januar bis März stimmen mit der Datei überein)
#   NZD  Stats NZ, Hinweis auf der letzten Veröffentlichung (nur das nächste Quartal)
#   CHF  BFS hat die Termine 2027 noch nicht veröffentlicht (kommen mit der Dezember-Inflation im Januar)
# Format: (Datum, Markt, Typ, Kurztext). Typ: "inflation" oder "arbeit". Pflege siehe DATEN_PFLEGE.
DATEN_STAND = "2026-12-11"
_US_JOBS = ["2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04", "2027-07-02", "2027-08-06",
            "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03"]
_US_CPI = ["2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11",
           "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"]
_EU_HVPI = ["2027-01-06", "2027-02-02", "2027-03-02", "2027-04-01", "2027-05-03", "2027-06-01", "2027-07-01", "2027-08-03",
            "2027-09-01", "2027-10-01", "2027-11-04", "2027-12-01"]
_UK_CPI = ["2026-12-16", "2027-01-20", "2027-02-17", "2027-03-24", "2027-04-21", "2027-05-19", "2027-06-16", "2027-07-21",
           "2027-08-18", "2027-09-15", "2027-10-20", "2027-11-17", "2027-12-15"]
_UK_ARBEIT = ["2027-01-19", "2027-02-16", "2027-03-16", "2027-04-20", "2027-05-18", "2027-06-15", "2027-07-20", "2027-08-17",
              "2027-09-14", "2027-10-19", "2027-11-16", "2027-12-14"]
_MONAT = ["Dezember", "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember"]


def _monatlich(daten, markt, typ, text, erster=1):
    """Monatliche Termine; `erster` = Index in _MONAT des Berichtsmonats beim ersten Datum (0 = Dezember des Vorjahres)."""
    return [(d, markt, typ, f"{text} {_MONAT[erster + i]}") for i, d in enumerate(daten)]


DATEN_TERMINE = [
    ("2026-11-06", "DX", "arbeit", "US-Arbeitsmarktbericht Oktober (Arbeitslosenquote, neue Stellen)"),
    ("2026-12-04", "DX", "arbeit", "US-Arbeitsmarktbericht November"),
    ("2026-11-10", "DX", "inflation", "US-Inflationsrate Oktober"),
    ("2026-12-10", "DX", "inflation", "US-Inflationsrate November"),
    ("2026-10-15", "6A", "arbeit", "Australien Arbeitsmarkt September (Arbeitslosenquote)"),
    ("2026-10-28", "6A", "inflation", "Australien Inflationsrate September"),
    ("2026-10-19", "6C", "inflation", "Kanada Inflationsrate September"),
    *_monatlich(_US_JOBS, "DX", "arbeit", "US-Arbeitsmarktbericht", 0),
    *_monatlich(_US_CPI, "DX", "inflation", "US-Inflationsrate", 0),
    *_monatlich(_EU_HVPI, "6E", "inflation", "Eurozone Inflation (Schnellschätzung)", 0),
    ("2026-12-16", "6B", "inflation", "Großbritannien Inflationsrate November"),
    *_monatlich(_UK_CPI[1:], "6B", "inflation", "Großbritannien Inflationsrate", 0),
    *[(d, "6B", "arbeit", "Großbritannien Arbeitsmarkt") for d in _UK_ARBEIT],
    ("2026-12-18", "6J", "inflation", "Japan Inflationsrate November"),
    ("2026-12-25", "6J", "inflation", "Tokio Inflationsrate Dezember (Vorabwert für Japan)"),
    ("2027-01-22", "6J", "inflation", "Japan Inflationsrate Dezember"),
    ("2027-01-29", "6J", "inflation", "Tokio Inflationsrate Januar (Vorabwert für Japan)"),
    ("2027-02-19", "6J", "inflation", "Japan Inflationsrate Januar"),
    ("2027-02-26", "6J", "inflation", "Tokio Inflationsrate Februar (Vorabwert für Japan)"),
    ("2027-03-19", "6J", "inflation", "Japan Inflationsrate Februar"),
    ("2027-03-26", "6J", "inflation", "Tokio Inflationsrate März (Vorabwert für Japan)"),
    ("2026-12-17", "6A", "arbeit", "Australien Arbeitsmarkt"),
    *[(d, "6A", "arbeit", "Australien Arbeitsmarkt") for d in ["2027-01-21", "2027-02-18", "2027-03-25", "2027-04-15", "2027-05-20"]],
    *[(d, "6A", "inflation", "Australien Inflationsrate") for d in ["2027-01-06", "2027-01-27", "2027-02-24", "2027-03-24",
                                                                       "2027-04-28", "2027-05-26"]],
    ("2026-12-14", "6C", "inflation", "Kanada Inflationsrate November"),
    *_monatlich(["2027-01-18", "2027-02-16", "2027-03-15", "2027-04-19", "2027-05-17", "2027-06-21"], "6C", "inflation",
                "Kanada Inflationsrate", 0),
    *_monatlich(["2027-01-08", "2027-02-05", "2027-03-12", "2027-04-09", "2027-05-07", "2027-06-04"], "6C", "arbeit",
                "Kanada Arbeitsmarkt", 0),
    ("2027-01-27", "6N", "inflation", "Neuseeland Inflationsrate 4. Quartal"),
    ("2027-02-03", "6N", "arbeit", "Neuseeland Arbeitsmarkt 4. Quartal"),
]

TYPEN = {
    "zins": ("Zinsentscheid", "Die Notenbank gibt den neuen Leitzins bekannt."),
    "inflation": ("Inflation", "Veröffentlichung der Inflationsrate des Vormonats."),
    "arbeit": ("Arbeitsmarkt", "Veröffentlichung der Arbeitsmarktzahlen (Arbeitslosenquote, Beschäftigung)."),
}
# Was es je Währung nicht gibt (sonst zeigt die Seite, bis wann Inflation und Arbeitsmarkt bekannt sind)
LUECKEN = {
    "6E": "Arbeitsmarkt nicht in der Liste (kaum Wirkung auf den Kurs)",
    "6J": "Arbeitsmarkt nicht in der Liste (kaum Wirkung auf den Kurs)",
    "6S": "Inflation und Arbeitsmarkt 2027 noch nicht veröffentlicht",
}
# Wann Fynn mir sagen muss, dass ich nachtrage (steht auch in Anstehende Termine im Vault)
DATEN_PFLEGE = ("Ende Januar 2027 (Neuseeland, Schweiz), Mitte März 2027 (Japan, Kanada, Neuseeland), Mitte Mai 2027 (Australien, Kanada), "
                "Anfang Dezember 2027 (alle für 2028)")
DATEN_WARN_TAGE = 28   # so lange vorher warnt die Seite, wenn die Inflationstermine einer Währung auslaufen (= Haltedauer)


def daten_bis(daten=None):
    """Je Markt das letzte bekannte Datum für Inflation und Arbeitsmarkt (None = keins)."""
    daten = DATEN_TERMINE if daten is None else daten
    aus = {m: {"inflation": None, "arbeit": None} for m in NOTENBANKEN}
    for t, m, typ, _ in daten:
        if aus[m][typ] is None or t > aus[m][typ]:
            aus[m][typ] = t
    return aus


def ereignisse(heute, tage=60, termine=None, daten=None):
    """Alle Ereignisse (Zinsentscheide und Datenveröffentlichungen) der nächsten `tage` Tage, nach Datum sortiert."""
    termine = TERMINE if termine is None else termine
    daten = DATEN_TERMINE if daten is None else daten
    h = pd.Timestamp(heute).normalize()
    z = []
    for m, ts in termine.items():
        for t in ts:
            z.append((t, m, "zins", f"Zinsentscheid {NOTENBANKEN[m][0]}"))
    z += list(daten)
    aus = []
    for t, m, typ, text in z:
        d = pd.Timestamp(t)
        if h <= d <= h + pd.Timedelta(days=tage):
            aus.append({"datum": d.strftime("%Y-%m-%d"), "tage": int((d - h).days), "markt": m, "typ": typ, "text": text})
    return sorted(aus, key=lambda x: (x["datum"], {"zins": 0, "arbeit": 1, "inflation": 2}[x["typ"]], x["markt"]))


_berechne_alt = berechne


def berechne(heute, termine=None, daten=None):
    r = _berechne_alt(heute, termine)
    r["ereignisse"] = ereignisse(heute, 60, termine, daten)
    r["typen"] = {k: {"name": v[0], "text": v[1]} for k, v in TYPEN.items()}
    r["daten_stand"] = DATEN_STAND
    r["daten_bis"] = daten_bis(daten)
    r["luecken"] = LUECKEN
    r["daten_pflege"] = DATEN_PFLEGE
    h = pd.Timestamp(heute).normalize()
    knapp = [NOTENBANKEN[m][0] for m, x in r["daten_bis"].items()             # Liste läuft in weniger als 4 Wochen aus
             if x["inflation"] and (pd.Timestamp(x["inflation"]) - h).days < DATEN_WARN_TAGE]
    r["daten_warnung"] = (f"Inflationstermine laufen bald aus für: {', '.join(knapp)}. Bitte Claude sagen: Kalender nachtragen."
                          if knapp else None)
    return r
