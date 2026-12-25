"""Wochenbericht als Notiz im Obsidian-Vault (seit Z5 am 09.12.2026 wie die Übersicht der Seite).

Holt (wenn möglich) die neuesten Daten von GitHub und schreibt eine Markdown-Notiz:
  03 Bereiche/Finanzen & Wirtschaft/Trading Wochenberichte/Trading Wochenbericht JJJJ-MM-TT.md

Inhalt: die 8 Währungen mit % long/neutral/short und Ampel, die stärksten Paare, alle Paare mit Richtung,
die Termine der Haltezeit (4 Wochen), den Vorwärtstest der Ampel (seit 10.12.2026). Grundlage ist fundamental_seite.berechne, also dieselben Zahlen wie auf der Seite.
Kein Signal: Der Score-Test (Z3) ist nicht bestanden, die Prozente zählen Faktoren.
Eine bestehende Notiz wird nie überschrieben (läuft der Bericht am selben Tag nochmal, passiert nichts).

Start:  .venv/Scripts/python.exe wochenbericht.py            (schreibt in den Vault)
        .venv/Scripts/python.exe wochenbericht.py --vault "Pfad"   (anderer Vault-Ordner, zum Testen)
"""
import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

import ff_kalender
import fundamental_seite
import kalender
import vorwaerts_ampel

HIER = Path(__file__).parent
VAULT = Path(r"C:\Users\fynnl\OneDrive\Dokumente\Obsidian Claude Fynn\Zweites Gehirn")
ORDNER = Path("03 Bereiche") / "Finanzen & Wirtschaft" / "Trading Wochenberichte"
SEITE = "https://fynnluckas-source.github.io/trading-dashboard/"

NAMEN = {"DX": "USD", "6E": "EUR", "6B": "GBP", "6J": "JPY", "6S": "CHF", "6A": "AUD", "6N": "NZD", "6C": "CAD"}
WOCHENTAG = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
TYP = {"zins": "Zinsentscheid", "inflation": "Inflation", "arbeit": "Arbeitsmarkt"}
AMPEL = {"long": "Long", "neutral": "Neutral", "short": "Short"}
PUNKT = {"long": "🟢", "neutral": "⚪", "short": "🔴"}


def datum(s):
    return pd.Timestamp(s).strftime("%d.%m.%Y")


def tag(s):
    t = pd.Timestamp(s)
    return f"{WOCHENTAG[t.day_of_week]} {t.strftime('%d.%m.%Y')}"


def aktualisieren():
    """Neueste Daten von GitHub holen. Gibt einen Satz für die Notiz zurück. Klappt es nicht, werden die lokalen Daten benutzt."""
    try:
        r = subprocess.run(["git", "pull", "--ff-only", "--quiet"], cwd=HIER, capture_output=True, text=True, timeout=90)
        if r.returncode == 0:
            return "Daten von GitHub aktualisiert."
        return "Aktualisierung von GitHub nicht möglich, die Notiz nutzt die zuletzt gespeicherten Daten auf diesem PC."
    except Exception:
        return "Aktualisierung von GitHub nicht möglich (kein Internet?), die Notiz nutzt die zuletzt gespeicherten Daten auf diesem PC."


def ff_termine(heute, df=None, tage=7):
    """Rote Termine (hohe Wirkung) von Forex Factory ab heute für `tage` Tage, in deutscher Zeit."""
    df = ff_kalender.lies() if df is None else df
    if df.empty:
        return []
    z = pd.to_datetime(df["zeit_utc"], utc=True).dt.tz_convert("Europe/Berlin")
    tag = z.dt.tz_localize(None).dt.normalize()
    h = pd.Timestamp(heute).normalize()
    t = df.assign(z_de=z, tag_de=tag)
    t = t[(t["impact"] == "hoch") & (t["tag_de"] >= h) & (t["tag_de"] < h + pd.Timedelta(days=tage))]
    return [{"tag": r.tag_de, "zeit": r.z_de.strftime("%H:%M") if not r.zeit_text else r.zeit_text, "waehrung": r.waehrung,
             "titel": r.titel, "forecast": r.forecast, "previous": r.previous} for r in t.itertuples()]


def _zahl(x, stellen=2, plus=True):
    return "–" if x is None else (f"{x:+.{stellen}f}" if plus else f"{x:.{stellen}f}").replace(".", ",")


def vorwaertstest(p, heute, vt):
    """Abschnitt Vorwärtstest: Signale dieser Woche, Ergebnisse der letzten 7 Tage, Zwischenstand."""
    p("## Vorwärtstest der Ampel")
    if not vt or not vt.get("beginn"):
        p(f"Der Test läuft ab dem ersten Wochenende. Die ersten Signale werden am {datum(vt['naechste_erfassung']) if vt else 'Samstag'} festgehalten.")
        p("")
        return
    w = vt["diese_woche"]
    sig = ", ".join(x["signal"] for x in w["signale"]) or "kein Signal"
    p(f"**Signale vom Freitag {datum(w['freitag'])}** (festgehalten am {datum(w['erfasst_am'])}, Einstieg zum EZB-Kurs ab {datum(pd.Timestamp(w['freitag']) + pd.Timedelta(days=3))}): {sig}.")
    p("")
    neu = []
    for woche in vt["verlauf"]:
        for x in woche["signale"]:
            for h in vt["horizonte"]:
                e = x.get(f"{h}w")
                if e and heute - pd.Timedelta(days=7) < pd.Timestamp(e["datum"]) <= heute:
                    neu.append((x, h, e))
    if neu:
        p("**Neue Ergebnisse der letzten 7 Tage:**")
        p("")
        p("| Signal | Haltedauer | Einstieg | Ausstieg | Ergebnis | Pips |")
        p("|---|---|---|---|---|---|")
        for x, h, e in neu:
            name = x["signal"] if x["art"] == "paar" else f"{x['signal']} ({x['paar']} {x['richtung']})"
            p(f"| {name} | {h} Wo. | {datum(x['einstieg_datum'])} zu {_zahl(x['einstieg_kurs'], 4, False)} | "
              f"{datum(e['datum'])} zu {_zahl(e['kurs'], 4, False)} | {_zahl(e['pct'])} % | {_zahl(e['pips'], 0) if e['pips'] is not None else '–'} |")
        p("")
    p(f"**Zwischenstand** (Haltedauer {vt['haupt']} Wochen, ohne Spread und Swap):")
    p("")
    p("| Stand | Was | Signale | Treffer (Wochen) | Ø je Woche | Summe | Zufall (p) | Lesart |")
    p("|---|---|---|---|---|---|---|---|")
    h = str(vt["haupt"])
    for s in vt["stichtage"]:
        name = "heute" if s["name"] == "laufend" else f"{s['name']} ({datum(s['datum'])})"
        if not s["erreicht"]:
            p(f"| {name} | noch nicht erreicht | | | | | | |")
            continue
        for art, titel in (("paar", "klare Paare"), ("waehrung", "Ampel gegen USD")):
            k = s[art][h]
            p(f"| {name} | {titel} | {k['signale']} | {_zahl(k['trefferquote'], 1, False)} % | {_zahl(k['mittel_pct'])} % | "
              f"{_zahl(k['summe_pct'])} % | {_zahl(k['p'], 2, False)} | {k['lesart']} |")
    p("")
    p("Zufall (p): Anteil der Zufallsläufe, die mindestens so gut sind. Unter 0,05 ist Zufall unwahrscheinlich. "
      "Alle Einzelheiten auf der Seite im Reiter „Vorwärtstest“, die Rohdaten in daten/vorwaertstest_ampel.csv auf GitHub.")
    p("")


def bericht(heute, hinweis_pull="", fund=None, ff=None, vt=None):
    """Der Text der Notiz. `heute` ist ein Datum, `fund` das Ergebnis von fundamental_seite.berechne (sonst wird es gerechnet)."""
    heute = pd.Timestamp(heute).normalize()
    F = fundamental_seite.berechne(heute.date()) if fund is None else fund
    namen = F["faktoren"]
    pr = F.get("pruefung") or {}

    zeilen = []
    p = zeilen.append
    p("---")
    p("tags: [trading, dashboard, wochenbericht]")
    p("status: aktiv")
    p(f"date: {heute.strftime('%Y-%m-%d')}")
    p("---")
    p("")
    p(f"# Trading Wochenbericht {datum(heute)}")
    p("")
    p(f"Automatisch erstellt aus dem [Trading Dashboard]({SEITE}) (Projekt: [[Trading Dashboard]]). "
      f"Fundamentale Lage, Stand Freitag **{datum(F['freitag'])}**. Einstieg ab {datum(F['einstieg'])}, Haltezeit bis {datum(F['haltezeit_bis'])}. "
      + hinweis_pull)
    p("")
    c = F.get("cot")
    if c:
        if c["aktuell"]:
            p(f"COT-Bericht vom {datum(c['stichtag'])} (aktuell).")
        else:
            p(f"> **COT:** Der Bericht dieser Woche (Stichtag {datum(c['erwartet'])}) fehlt noch. Die Einstufung nutzt den Bericht vom {datum(c['stichtag'])}.")
        p("")
    test =f"Der Score-Test ({pr['von']} bis {pr['bis']}) ist {'bestanden' if pr.get('bestanden') else 'nicht bestanden'}. " if pr else ""
    p("**Information, kein Signal.** Die Prozente zählen, wie viele der 11 Faktoren für long oder short sprechen. "
      f"Sie sind keine Gewinnwahrscheinlichkeit. {test}Einstieg und Timing kommen aus deiner Technik.")
    p("")

    # Die 8 Währungen
    p("## Die 8 Währungen")
    p("| Währung | Long | Neutral | Short | Ampel | Vorwoche |")
    p("|---|---|---|---|---|---|")
    wechsel = []
    for w in F["waehrungen"]:
        vw = w.get("ampel_vorwoche")
        p(f"| {w['waehrung']} | {w['pct_long']} % | {w['pct_neutral']} % | {w['pct_short']} % | "
          f"{PUNKT[w['ampel']]} {AMPEL[w['ampel']]} | {AMPEL[vw] if vw else '–'} |")
        if vw and vw != w["ampel"]:
            wechsel.append(f"{w['waehrung']} von {AMPEL[vw]} auf {AMPEL[w['ampel']]}")
    p("")
    p("Ampel: Long, wenn mindestens 2 Faktoren mehr für long als für short sprechen. Short umgekehrt. Sonst Neutral.")
    p("")
    p("**Wechsel zur Vorwoche:** " + (", ".join(wechsel) + "." if wechsel else "keiner."))
    p("")
    p("**Welche Faktoren dahinter stehen:**")
    for w in F["waehrungen"]:
        lang = ", ".join(namen.get(k, k) for k in w["faktoren_long"]) or "keiner"
        kurz = ", ".join(namen.get(k, k) for k in w["faktoren_short"]) or "keiner"
        p(f"- **{w['waehrung']}:** für long {lang}. Für short {kurz}.")
    p("")

    # Stärkste Paare
    p("## Stärkste Paare der Woche")
    if F["top_paare"]:
        for x in F["top_paare"]:
            p(f"- **{x['paar']} {x['text']}**: stark {x['stark']}, schwach {x['schwach']}.")
            if x.get("termine"):
                p("  Termine in der Haltezeit: " + ", ".join(
                    f"{tag(t['datum'])} {TYP.get(t['typ'], t['typ'])} {t['waehrung']}" for t in x["termine"]) + ".")
    else:
        p("Diese Woche gibt es kein Paar mit Richtung.")
    p("")

    # Alle Paare
    p("## Alle Paare")
    klar = [x for x in F["paare"] if x["text"] in ("long", "short")]
    eher = [x for x in F["paare"] if x["text"].startswith("eher")]
    neutral = [x for x in F["paare"] if x["text"] == "neutral"]
    p("**Klar** (starke gegen schwache Währung): " + (", ".join(f"{x['paar']} {x['text']}" for x in klar) or "keins") + ".")
    p("")
    p("**Eher** (eine Seite neutral): " + (", ".join(f"{x['paar']} {x['text']}" for x in eher) or "keins") + ".")
    p("")
    p("**Neutral:** " + (", ".join(x["paar"] for x in neutral) or "keins") + ".")
    p("")

    # Termine der Haltezeit
    p("## Termine der nächsten 4 Wochen")
    ereignisse = kalender.ereignisse(heute, 28)
    if ereignisse:
        p("| Tag | Was | Währung | Einzelheiten |")
        p("|---|---|---|---|")
        for e in ereignisse:
            p(f"| {tag(e['datum'])} | {TYP[e['typ']]} | {NAMEN.get(e['markt'], e['markt'])} | {e['text']} |")
    else:
        p("Keine erfassten Zinsentscheide oder Datentermine in den nächsten 4 Wochen.")
    p("")
    p("## Wichtige Termine der nächsten 7 Tage (Forex Factory)")
    ff = ff_termine(heute) if ff is None else ff
    if ff:
        p("| Tag | Zeit | Währung | Termin | Forecast | Previous |")
        p("|---|---|---|---|---|---|")
        for e in ff:
            p(f"| {tag(e['tag'])} | {e['zeit']} | {e['waehrung']} | {e['titel']} | {e['forecast'] or '–'} | {e['previous'] or '–'} |")
        p("")
        p("Nur Termine mit hoher Wirkung (rot), deutsche Zeit. Forex Factory stellt eine Woche erst ab Sonntag bereit, samstags fehlt die neue Woche deshalb noch.")
    else:
        p("Noch keine Termine von Forex Factory für diesen Zeitraum. Die neue Woche gibt es erst ab Sonntag.")
    p("")
    vorwaertstest(p, heute, vorwaerts_ampel.zusammenfassung(heute) if vt is None else vt)
    k = kalender.berechne(heute)
    if k.get("warnung"):
        p("")
        p(f"> **Hinweis zur Terminliste:** {k['warnung']}")
    p("")
    p("---")
    p("Die Seite aktualisiert sich jeden Tag von selbst. Diese Notiz entsteht nur, wenn du „Wochenbericht erstellen.bat“ startest.")
    return "\n".join(zeilen) + "\n"


def schreibe(vault, heute=None, hinweis_pull="", fund=None):
    """Schreibt die Notiz. Gibt (Pfad, geschrieben?) zurück. Eine vorhandene Datei wird nie überschrieben."""
    heute = pd.Timestamp(datetime.now().date() if heute is None else heute).normalize()
    ziel = Path(vault) / ORDNER / f"Trading Wochenbericht {heute.strftime('%Y-%m-%d')}.md"
    if ziel.exists():
        return ziel, False
    text = bericht(heute, hinweis_pull, fund)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8")
    return ziel, True


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", default=str(VAULT))
    a = ap.parse_args()
    print("Neueste Daten holen ...")
    hinweis = aktualisieren()
    print(hinweis)
    pfad, neu = schreibe(a.vault, hinweis_pull=hinweis)
    print(f"Notiz geschrieben: {pfad}" if neu else f"Für heute gibt es schon eine Notiz, nichts geändert: {pfad}")
