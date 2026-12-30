"""Baut die Webseite docs/index.html: Übersicht (8 Währungen), Paare, Termine, Vorwärtstest (seit 10.12.2026, vorwaerts_ampel.py) und Journal
(seit 10.12.2026, liest und schreibt Fynns Notion-Datenbank über den Helfer worker/journal.js).
Seit 10.12.2026 zeigt der Reiter Termine den Wirtschaftskalender von Forex Factory (ff_kalender.py).

Seit 10.12.2026 ohne den Reiter "Details und Prüfungen" (Wunsch von Fynn). COT-Verlauf, Saisonalität, Zeitraum-Rechner
und die alten Prüfungen werden nicht mehr angezeigt. Die Daten dafür laufen weiter mit (update.py, pruefungen.yml),
die Ergebnisse stehen in PRUEFPROTOKOLL.md.

Start:  .venv/Scripts/python.exe build_seite.py          (baut docs/index.html)
        .venv/Scripts/python.exe build_seite.py --auf    (baut und öffnet im Browser)
"""
import argparse
import json
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import ampel_foto
import paarauswahl
import check_quellen
import config
import ff_kalender
import erwartungen
import zinsbeschluesse
import fundamental_seite
import rundung
import meldetermine
import pausenvergleich
import kalender
import entwicklung
import marktumfeld_seite
import pruefung_t2
import pruefung_a3
import kosten_t2
import ftmo_kosten
import vorwaerts_ampel
import wochenstand

HIER = Path(__file__).parent
DOCS = HIER / "docs"
BERLIN = ZoneInfo("Europe/Berlin")   # der Lauf bei GitHub hat englische Zeit (UTC), die Seite zeigt deutsche


def journal_phasen(pfad=marktumfeld_seite.PFAD):
    """Erst erfasste U1-Wochen ohne spätere Rekonstruktion."""
    import csv
    aus = {}
    if pfad.exists():
        with pfad.open(encoding="utf-8", newline="") as datei:
            for row in csv.DictReader(datei):
                if row["regel"] != "U1-v1":
                    continue
                d = json.loads(row["stand"])
                if (d.get("gespeichert") and d.get("modus") == "vorwaerts"
                        and d.get("regel") == row["regel"] and d["freitag"] == row["freitag"]
                        and d["erfasst"] == row["erfasst_utc"]):
                    aus.setdefault(d["freitag"], {"risiko": d["risiko"], "status": d["risikostatus"],
                                                   "erfasst": d["erfasst"]})
    return aus


def baue(quellen=None, ff_status=None, ausfaelle=(), *, speichern=False):
    ausfaelle = list(ausfaelle)
    legacy = pd.read_csv(HIER / "daten" / "cot_legacy.csv", usecols=["datum"], parse_dates=["datum"])
    stand = legacy["datum"].max()
    alter = (pd.Timestamp(datetime.now(timezone.utc).date()) - stand).days

    mit_ftmo = speichern or quellen is None
    if quellen is None:
        try:
            quellen = check_quellen.alle()
        except Exception as e:
            print(f"::warning::Quellenprüfung fehlgeschlagen: {e}")
            quellen = []
            ausfaelle.append("Quellenprüfung")
    jetzt = datetime.now(timezone.utc)
    heute = jetzt.astimezone(BERLIN).date()
    try:
        kal = kalender.berechne(heute)
    except Exception as e:
        print(f"::warning::Kalender konnte nicht berechnet werden: {e}")
        kal = None
    try:
        ff = ff_kalender.fuer_seite(heute, status=ff_status)
    except Exception as e:
        print(f"::warning::Kalender von Forex Factory konnte nicht aufbereitet werden: {e}")
        ff = None
    try:
        fund = fundamental_seite.berechne(heute)
    except Exception as e:
        print(f"::warning::Fundamental-Überblick konnte nicht berechnet werden: {e}")
        fund = None
    try:
        korrelation = fundamental_seite.korrelationen(fundamental_seite.fx.lies_kurse(), heute)
    except Exception as e:
        print(f"::warning::Gleichlauf der Paare konnte nicht berechnet werden: {e}")
        korrelation = None
    diagnose = None
    if fund and "Faktorberechnung" not in ausfaelle:
        try:
            diagnose = rundung.aktuell(fund)
        except Exception as e:
            print(f"::warning::A1-Rundungsprüfung nicht verfügbar: {e}")
    meldeprobe = None
    # Rundungsprüfung bestätigt die Übereinstimmung von Quelldaten und gespeicherter A1.
    if diagnose is not None:
        try:
            meldeprobe = meldetermine.aktuell(fund)
        except Exception as e:
            print(f"::warning::Prüfung der Meldetermine fehlt: {e}")
    vergleich = None
    stand_fehler = fund is None or "Faktorberechnung" in ausfaelle
    if not stand_fehler:
        try:
            vergleich = wochenstand.vergleich(fund, ausfaelle, speichern=speichern)
        except Exception as e:
            stand_fehler = True
            print(f"::warning::Prüfung der Datenstände fehlgeschlagen: {e}")
    try:
        vt = vorwaerts_ampel.zusammenfassung(heute)
    except Exception as e:
        print(f"::warning::Vorwärtstest konnte nicht aufbereitet werden: {e}")
        vt = None
    try:
        t2 = pruefung_t2.fuer_seite()
    except Exception as e:
        print(f"::warning::Rückblick T2 konnte nicht geladen werden: {e}")
        t2 = None
    try:
        a3 = pruefung_a3.fuer_seite(heute)
    except Exception as e:
        print(f"::warning::A3 konnte nicht geladen werden: {e}")
        a3 = None
    try:
        kosten = kosten_t2.laden()
    except Exception as e:
        print(f"::warning::T2-Kostenvergleich fehlt: {e}")
        kosten = None
    try:
        p5 = json.loads((HIER / "daten" / "faktorpruefung_p5.json").read_text("utf8"))
    except (OSError, ValueError) as e:
        print(f"::warning::Faktorprüfung fehlt: {e}")
        p5 = None
    try:
        p6 = json.loads((HIER / "daten" / "dynamik_p6.json").read_text("utf8"))
    except (OSError, ValueError) as e:
        print(f"::warning::Dynamikprüfung fehlt: {e}")
        p6 = None
    try:
        p9 = json.loads((HIER / "daten" / "datenbasis_p9.json").read_text("utf8"))
    except (OSError, ValueError) as e:
        print(f"::warning::Prüfung der Datenbasis fehlt: {e}")
        p9 = None
    try:
        ml1, probe = (json.loads((HIER / "daten" / n).read_text("utf8")) for n in ("pruefung_ml1.json", "gegenpruefung_ml1.json"))
        if not (probe["volle_zufallsprobe"]["in_ordnung"] and probe["zeittest"]["geaenderte_prognosen"] == 0
                and probe["zweiter_rechenweg"]["abweichende_wochen"] == 0):
            raise ValueError("Nachprüfung nicht bestanden")
    except (OSError, ValueError, KeyError) as e:
        print(f"::warning::Vergleich mit dem Lernmodell fehlt: {e}")
        ml1 = None
    try:
        streuung = None if stand_fehler else paarauswahl.fuer_seite(fund, vergleich, korrelation, heute)
    except Exception as e:
        print(f"::warning::Zusatzliste fehlt: {e}")
        streuung = None
    journal = {"url": config.JOURNAL_URL, "ampeln": {}, "fotos": {}}
    try:
        journal["ampeln"] = fundamental_seite.ampel_verlauf()      # nachgerechnet, nur für Wochen ohne Foto
    except Exception as e:
        print(f"::warning::Ampel-Verlauf für das Journal fehlt: {e}")
    try:
        journal["fotos"] = ampel_foto.fuer_journal()                # so, wie die Seite die Ampel am Wochenende zeigte
    except Exception as e:
        print(f"::warning::Ampel-Fotos für das Journal fehlen: {e}")
    erwartung, abstaende = None, {}
    try:
        erwartung = erwartungen.auswertung(erwartungen.utc(jetzt))
        erwartung["warn"] = (ff_status or {}).get("erwartung_warn", [])
        if fund:
            abstaende = erwartungen.abstaende(erwartungen.fx.lies_renditen(),
                [p["paar"] for p in fund["paare"]], pd.Timestamp(heute), ausfaelle)
    except Exception as e:
        print(f"::warning::Erwartungsdaten unvollständig ({type(e).__name__})")
    verlauf = {}
    if fund and "Faktorberechnung" not in ausfaelle:
        try:
            verlauf = entwicklung.fuer_seite(fund)
        except Exception as e:
            print(f"::warning::Entwicklung fehlt ({type(e).__name__})")
    try:
        pausen = pausenvergleich.laden(p9, ml1)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"::warning::Pausenvergleich fehlt: {e}")
        pausen = None
    daten = {
        "pausen": pausen,
        "ftmo": ftmo_kosten.laden(jetzt) if mit_ftmo else None,
        "entwicklung": verlauf,
        "erwartung": erwartung, "abstaende": abstaende,
        "fundamental": fund, "rundung": diagnose, "meldeprobe": meldeprobe,
        "korrelation": korrelation, "streuung": streuung,
        "vergleich": vergleich, "stand_fehler": stand_fehler, "ausfaelle": ausfaelle,
        "journal": journal,
        "vorwaerts": vt,
        "t2": t2, "kosten": kosten, "p5": p5, "p6": p6, "p9": p9, "ml1": ml1,
        "a3": a3,
        "kalender": kal,
        "ff": ff,
        "quellen": quellen,
        "maerkte": list(config.MAERKTE),
        "gebaut_iso": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gebaut": jetzt.astimezone(BERLIN).strftime("%d.%m.%Y %H:%M"),
        "stand": stand.strftime("%Y-%m-%d"), "alter": int(alter),
    }
    html = (HIER / "seite_vorlage.html").read_text(encoding="utf-8")
    html = html.replace("__UMFELD__", marktumfeld_seite.render(speichern))
    html = html.replace("__ZINSBESCHLUESSE__", zinsbeschluesse.uebersicht(jetzt))
    try:
        journal["phasen"] = journal_phasen()
    except Exception as e:
        print(f"::warning::Journal ohne Marktphasen ({type(e).__name__})")
    html = html.replace("/*__JOURNAL_VERGLEICH__*/", (HIER / "journal_vergleich.js").read_text(encoding="utf-8"))
    html = html.replace("/*__FTMO__*/", (HIER / "ftmo_kosten.js").read_text(encoding="utf-8"))
    html = html.replace("__DATEN__", json.dumps(daten, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    DOCS.mkdir(exist_ok=True)
    ziel = DOCS / "index.html"
    ziel.write_text(html, encoding="utf-8")
    return ziel, daten


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--auf", action="store_true", help="danach im Browser öffnen")
    args = p.parse_args()
    ziel, d = baue()
    print(f"Seite gebaut: {ziel} ({ziel.stat().st_size / 1e3:.0f} KB)")
    print(f"COT-Stand {d['stand']} (Alter {d['alter']} Tage)")
    if args.auf:
        webbrowser.open(ziel.as_uri())
