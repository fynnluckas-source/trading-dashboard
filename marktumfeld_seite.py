"""U1-Wochenstand für die Übersicht. Kein Zugriff auf Ampeln oder Journal."""
import csv
import json
from datetime import datetime, timezone
from html import escape

import pandas as pd

import marktphasen as mp
import umfeld

PFAD = umfeld.DATEN / "marktphasen.csv"
START = pd.Timestamp("2026-12-18")
SPALTEN = ["freitag", "regel", "erfasst_utc", "stand"]
NAMEN = {"sp500": "S&P 500", "vix": "VIX", "kredit": "Kreditaufschlag",
         "us2j": "US-Rendite 2 Jahre", "us10j": "US-Rendite 10 Jahre",
         "be5": "Inflationsausgleich 5 Jahre", "kurve": "Zinskurve 10J / 2J",
         "oel": "WTI · CAD", "kupfer": "Kupfer · AUD"}


def woche(jetzt, *, speichern=False, pfad=PFAD, archiv=None):
    utc = pd.Timestamp(jetzt).tz_convert("UTC")
    tag = utc.normalize().tz_localize(None)
    f = tag - pd.Timedelta(days=(tag.weekday() - 5) % 7 + 1)
    key = f.date().isoformat()
    if pfad.exists():
        with pfad.open(encoding="utf-8", newline="") as datei:
            leser = csv.DictReader(datei)
            if leser.fieldnames != SPALTEN:
                raise ValueError("Unbekanntes U1-Format")
            for row in leser:
                if row["freitag"] == key and row["regel"] == mp.REGEL:
                    return json.loads(row["stand"])
    if archiv is None:
        archiv = umfeld.lade_archiv()
    frame = mp.phasen(archiv, f, f, modus="vorwaerts")
    d = json.loads(frame.to_json(orient="records", date_format="iso"))[0]
    d.update(freitag=key, erfasst=utc.isoformat(), gespeichert=speichern and f >= START)
    if d["gespeichert"]:
        with pfad.open("a", encoding="utf-8", newline="") as datei:
            writer = csv.writer(datei, lineterminator="\n")
            if not datei.tell():
                writer.writerow(SPALTEN)
            writer.writerow([key, mp.REGEL, d["erfasst"], json.dumps(d, ensure_ascii=False)])
    return d


def datum(s):
    return pd.Timestamp(s).strftime("%d.%m.%Y") if s else "fehlt"


def zahl(x, einheit="", delta=False):
    if x is None:
        return "offen"
    return (("+" if delta and x > 0 else "") + f"{x:.2f}".replace(".", ",") + einheit)


def messung(d, k, alt=""):
    t = d[k + "_datum" + alt]
    if not t:
        return "kein gültiger Wert"
    return (datum(t) + " · Abruf " + datum(d[k + "_abruf" + alt])
            + (" · älter" if d[k + "_aelter" + alt] else ""))


def ueberschrift(d):
    """Titel und Erklärung zur Risikostimmung."""
    f = pd.Timestamp(d["freitag"])
    r, status = d["risiko"], d["risikostatus"]
    titel = {"Risk-on": "Risikofreude", "Risk-off": "Risikoscheu",
             "Neutral": "Keine klare Richtung", None: "Daten fehlen"}[r]
    if r is None and f < START + pd.Timedelta(weeks=4):
        titel = "Vergleich im Aufbau"
        text = ("Das Archiv startet am 13.12.2026. " if f < START else "")
        text += "Vier Wochen sind frühestens am 15.01.2027 vergleichbar, eine zweite Woche am 22.01.2027. Dafür müssen die Werte rechtzeitig vorliegen."
    elif r is None:
        text = "Für die Risikostimmung fehlen gültige Werte. Die Einzelhinweise werden unabhängig geprüft."
    elif d["stress"] == "bestätigt":
        text = "Akuter Finanzmarktstress zählt sofort. Eine zweite Woche ist dafür nicht nötig."
    elif status == "vorläufig":
        text = "Die gleiche Richtung muss am nächsten Freitag erneut auftreten."
    elif r == "Neutral":
        text = "Die Schwellen für Risikofreude und Risikoscheu sind nicht erreicht."
    else:
        text = "Zwei aufeinanderfolgende Freitage zeigen dieselbe Richtung."
    if r:
        titel += " · " + status
    return titel, text


def kurzfassung(d):
    """Eine Zeile für die zugeklappte Übersicht: (Text, Warnung). Bestätigter Stress darf nicht im Zugeklappten verschwinden."""
    titel, _ = ueberschrift(d)
    if titel == "Vergleich im Aufbau":
        titel = "Noch im Aufbau, erste Einschätzung frühestens am 15.01.2027"
    teile = [titel] + [f"{name} {d[k]}" for k, name in (("inflationsdruck", "Inflationsdruck"), ("rezessionssorgen", "Rezessionssorgen"))
                       if d[k] in ("bestätigt", "vorläufig")]
    warnung = f"Finanzmarktstress {d['stress']}" if d["stress"] in ("bestätigt", "vorläufig") else ""
    return " · ".join(teile), warnung


def klappe(name, kurz, warnung, inhalt):
    """Zugeklappte Zeile im Abschnitt Hintergrund. Warnungen stehen gelb in der Zeile."""
    gelb = f" <b>{escape(warnung)}</b>" if warnung else ""
    return (f'<details class="hg"><summary><span class="hg-n">{escape(name)}</span>'
            f'<span class="hg-k">{escape(kurz)}{gelb}</span></summary>{inhalt}</details>')


def karte(d):
    f = pd.Timestamp(d["freitag"])
    titel, text = ueberschrift(d)
    def feld(name, wert):
        return f'<div><span>{name}</span><strong>{escape(wert)}</strong></div>'
    hinweise = "".join(feld(name, d[k]) for k, name in (
        ("inflationsdruck", "Inflationsdruck"), ("rezessionssorgen", "Rezessionssorgen"),
        ("stress", "Finanzmarktstress")))
    kennzahlen = "".join(feld(name, wert) for name, wert in (
        ("S&P 500 · 4 Wochen", zahl(d["sp500_pct"], " %", True)),
        ("VIX · Stand", zahl(d["vix"])),
        ("Kredit · 4 Wochen", zahl(d["kredit_bp"], " Bp", True))))
    zeilen = []
    for k, name in NAMEN.items():
        pct = k in ("sp500", "oel", "kupfer")
        einheit = " Pp" if k in ("kurve", "kredit") else " %" if k in ("us2j", "us10j", "be5") else ""
        delta = "" if k in ("vix", "kurve") else " · 4W " + zahl(
            d[k + ("_pct" if pct else "_bp")], " %" if pct else " Bp", True)
        basis = "<br>Basis " + messung(d, k, "_vor4w") if delta else ""
        zeilen.append(f'<div class="urow"><b>{escape(name)} · {zahl(d[k], einheit)}{delta}</b>'
                      f'<span>{messung(d, k)}{basis}</span></div>')
    zeit = pd.Timestamp(d["erfasst"]).strftime("%d.%m.%Y · %H:%M UTC")
    kurve = "offen" if d["invers"] is None else "invers" if d["invers"] else "nicht invers"
    be = d["inflationsausgleich_faellt"]
    return f"""<article class="u1">
    <div class="utop"><b>Marktumfeld · USA</b><span>Freitag {datum(d['freitag'])} · Nur Kontext</span></div>
    <div class="ugrid"><div><div class="utitel">{titel}</div>{text}</div>
    <div class="ufelder">{hinweise}</div></div>
    <details><summary>Messwerte und Datenstand</summary>
    <div class="ufelder">{kennzahlen}</div>
    <p>Zinsumfeld {escape(d['zinsumfeld'])} · Kurve {kurve}{' · Inflationsausgleich rückläufig' if be else ''}</p>
    {''.join(zeilen)}
    <p>4W vergleicht mit dem Freitag vom {datum(f - pd.Timedelta(weeks=4))}. 100 Basispunkte (Bp) entsprechen einem Prozentpunkt (Pp). Ältere Werte liegen noch innerhalb der Frist.</p>
    <p>Der <a href="https://fred.stlouisfed.org/series/T5YIE">US-Inflationsausgleich (FRED, T5YIE)</a> enthält auch Prämien für Risiken und Liquidität. Die Hinweise ändern keine Ampel oder Paarreihenfolge.</p>
    {escape(d['regel'])} · {'Erfasst' if d['gespeichert'] else 'Berechnet'} am {zeit}
    </details></article>"""


def render(speichern):
    try:
        d = woche(datetime.now(timezone.utc), speichern=speichern)
        return klappe("Marktumfeld USA", *kurzfassung(d), karte(d))
    except Exception as exc:
        print(f"::warning::Marktumfeld U1 fehlt ({type(exc).__name__})")
        return klappe("Marktumfeld USA", "", "Derzeit nicht verfügbar",
                      '<article class="u1">Marktumfeld derzeit nicht verfügbar. Die Ampeln bleiben unabhängig.</article>')
