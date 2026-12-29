"""Täglicher Lauf: COT auffrischen, alle Quellen prüfen, Seite bauen.

Wird von GitHub Actions jeden Tag gestartet (siehe .github/workflows/update.yml).
Die Seite wird IMMER gebaut. Ist eine Quelle kaputt, steht sie rot auf der Seite, die alten Daten bleiben erhalten.
Endet nur dann mit Fehlercode 1 (GitHub schickt eine Mail), wenn etwas zu tun ist (seit 25.12.2026, siehe alarm.py):
eine Berechnung ist abgebrochen oder ein Faktor der Ampel ist überfällig. Ein kurzer Ausfall einer Quelle ist nur ein Hinweis.
"""
import sys

import pandas as pd

import alarm
import ampel_foto
import ampel_a3
import build_seite
import check_quellen
import config
import cot
import amtliche_daten
import faktoren
import ff_kalender
import erwartungen
import fundamental
import fx_daten
import fred_daten
import kurse
import makro
import rueckblick
import umfeld
import vorwaerts
import vorwaerts_ampel
import vorwaerts_realzins
import zins_update
import zinsen


def main():
    fred_daten.neuer_lauf()
    fehler = []     # Alarm: der Lauf wird rot
    hinweise = []   # nur Hinweis: Quelle ausgefallen, die alten Werte bleiben. Zu alte Werte meldet alarm.ueberfaellig()
    ausfaelle = []  # Nur bekannte Reihennamen, keine technischen Fehlermeldungen an die Seite.
    for art in config.CFTC_DATASETS:
        try:
            df = cot.lade(art)
            print(f"COT {art}: {len(df)} Zeilen bis {df['datum'].max().date()}")
        except Exception as e:
            ausfaelle.append(f"COT {art}")
            hinweise.append(f"COT {art} konnte nicht geladen werden: {e}")
            print(f"::warning::{hinweise[-1]}")

    try:
        probleme = []
        k = kurse.lade(neu=True, fehler=probleme)
        for problem in probleme:
            ausfaelle.append("Tageskurse " + problem.split()[0])
            hinweise.append(f"Tageskurse aus Archiv: {problem}")
            print(f"::warning::{hinweise[-1]}")
        print(f"Kurse: {k.shape[1]} Märkte bis {k.index.max().date()}")
    except Exception as e:
        ausfaelle.append("Tageskurse")
        hinweise.append(f"Kurse konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        fut = kurse.lade_future(neu=True)  # zweite Kursquelle, bei Fehler bleibt die alte Datei
        print(f"Future-Kurse: {fut.shape[1]} Märkte bis {fut.index.max().date()}")
    except Exception as e:
        hinweise.append(f"Future-Kurse konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        probleme = []
        zdf = zinsen.lade(neu=True, fehler=probleme)
        for problem in probleme:
            ausfaelle.append("Zinsen " + problem.split()[0])
            hinweise.append(f"Zinsen aus Archiv: {problem}")
            print(f"::warning::{hinweise[-1]}")
        print(f"Zinsen: {len(zdf)} Tage bis {zdf.index.max().date()}")
    except Exception as e:
        hinweise.append(f"Zinsen konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        n, aus, korr = umfeld.aktualisieren()  # Marktumfeld (Punkt 6a), fließt noch nicht in die Ampel
        print(f"Umfeld: {n} neue Zeilen" if n else "Umfeld: nichts Neues")
        for reihe, grund in aus.items():
            hinweise.append(f"Umfeld-Reihe {reihe} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{hinweise[-1]}")
        for reihe, k in korr.items():
            print(f"Umfeld {reihe}: Quelle hat {k} Tage korrigiert, gespeicherte Werte bleiben")
    except Exception as e:
        hinweise.append(f"Umfeld konnte nicht aktualisiert werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        vorher = fx_daten.makro_mit_zeitstempel()
    except Exception as e:
        vorher = None
        ausfaelle.append("Historischer Ausgangsstand")
        print(f"::warning::Makro-Ausgangsstand fehlt ({type(e).__name__})")

    try:
        mdf = makro.lade(neu=True)  # Inflation und Arbeitsmarkt, eine ausgefallene Reihe behält ihre alten Werte
        print(f"Makro: {len(mdf)} Zeilen, neueste Periode {mdf['periode'].max().date()}")
        for schluessel, grund in makro.LETZTE_FEHLER:
            ausfaelle.append(f"Makro {schluessel[0]} {schluessel[1]}")
            hinweise.append(f"Makro-Reihe {schluessel[0]} {schluessel[1]} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{hinweise[-1]}")
    except Exception as e:
        ausfaelle.append("Makro")
        hinweise.append(f"Makrodaten konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        fdf = fundamental.lade(neu=True)  # BIP und Leistungsbilanz (OECD), eine ausgefallene Reihe behält ihre alten Werte
        print(f"Fundamental: {len(fdf)} Zeilen, neuestes Quartal {pd.Timestamp(fdf['periode'].max()).date()}")
        for schluessel, grund in fundamental.LETZTE_FEHLER:
            ausfaelle.append(f"OECD {schluessel[0]} {schluessel[1]}")
            hinweise.append(f"OECD-Reihe {schluessel[0]} {schluessel[1]} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{hinweise[-1]}")
    except Exception as e:
        ausfaelle.append("OECD")
        hinweise.append(f"BIP/Leistungsbilanz konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::warning::{hinweise[-1]}")

    if vorher is not None:
        try:
            rueckblick.protokolliere(vorher, fx_daten.makro_mit_zeitstempel())
        except Exception as e:
            ausfaelle.append("Historische Makrostände")
            fehler.append(f"Änderungen an Makrodaten nicht protokolliert ({type(e).__name__})")

    try:
        erg = fx_daten.lade()  # Etappe Z1: EZB-Kurse, Leitzinsen, Renditen, reale Kurse mit Zeitstempel, ein Ausfall behält die alte Datei
        print("FX-Daten: " + ", ".join(f"{name} {len(df)} Zeilen" for name, df in erg.items()))
        for teil, grund in fx_daten.LETZTE_FEHLER:
            ausfaelle.append(teil)
            hinweise.append(f"FX-Daten {teil} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{hinweise[-1]}")
    except Exception as e:
        ausfaelle.append("FX")
        hinweise.append(f"FX-Daten konnten nicht geladen werden (alte Dateien bleiben): {e}")
        print(f"::warning::{hinweise[-1]}")

    try:
        fdf = faktoren.lade()  # Etappe Z2: 11 Faktoren als Wochenrang je Währung, alle Freitage neu
        print(f"Faktoren: {fdf['freitag'].nunique()} Freitage bis {fdf['freitag'].max().date()}")
    except Exception as e:
        ausfaelle.append("Faktorberechnung")
        fehler.append(f"Faktoren konnten nicht gerechnet werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        n_neu, n_aus, z = vorwaerts.lauf()      # Vorwärtstest: neue Signale festhalten, vorbeigegangene Fenster auswerten
        print(f"Vorwärtstest: {n_neu} neue Signale, {n_aus} neu ausgewertet, insgesamt {z['erfasst']}")
    except Exception as e:
        fehler.append(f"Vorwärtstest fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    try:
        n_neu, n_aus, z = vorwaerts_realzins.lauf()      # Vorwärtstest Realzinsabstand: Freitags-Signal festhalten, 2 Wochen später auswerten
        print(f"Vorwärtstest Realzins: {n_neu} neu erfasst, {n_aus} neu ausgewertet, insgesamt {z['erfasst']}")
    except Exception as e:
        fehler.append(f"Vorwärtstest Realzins fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    try:
        n = ampel_foto.lauf()      # Ampel-Foto: am Wochenende festhalten, was die Seite zeigt (für den Journal-Abgleich)
        print(f"Ampel-Foto: {n} neue Zeilen" if n else "Ampel-Foto: nichts Neues")
    except Exception as e:
        fehler.append(f"Ampel-Foto fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    try:
        fak = faktoren.lies()
        for regel in ampel_foto.REGELN:                    # je Faktor Stimme und Rohwert des Wochenendes festhalten (A1, A2)
            n = ampel_foto.archivieren(fak, regel=regel)
            print(f"Faktor-Archiv {regel}: {n} neue Zeilen" if n else f"Faktor-Archiv {regel}: nichts Neues")
    except Exception as e:
        fehler.append(f"Faktor-Archiv fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    if "Faktorberechnung" not in ausfaelle:
        try:
            if ampel_a3.archivieren(faktoren.lies()):
                print("A3: gemeinsames Wochenfoto gespeichert")
        except Exception as e:
            hinweise.append(f"A3-Wochenfoto fehlt: {e}")
            print(f"::warning::{hinweise[-1]}")

    try:
        n_neu, n_aus, z = vorwaerts_ampel.lauf()      # Vorwärtstest Ampel und klare Paare: Signal am Wochenende festhalten, nach 1, 2, 4 Wochen auswerten
        print(f"Vorwärtstest Ampel: {n_neu} neu erfasst, {n_aus} Felder neu ausgewertet, Beginn {z['beginn']}")
    except Exception as e:
        fehler.append(f"Vorwärtstest Ampel fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    frisch = []
    ff_status = ff_kalender.lade(frisch=frisch)   # Wirtschaftskalender von Forex Factory (laufende Woche), wirft nie
    if ff_status["fehler"]:
        hinweise.append(f"Kalender Forex Factory: {ff_status['fehler']}")
        print(f"::warning::{hinweise[-1]}")
    else:
        print(f"Kalender Forex Factory: geladen ({ff_status['quelle']})")

    try:
        quellen = check_quellen.alle()
    except Exception as e:
        quellen = []
        ausfaelle.append("Quellenprüfung")
        fehler.append(f"Quellenprüfung fehlgeschlagen: {e}")
        print(f"::warning::{fehler[-1]}")
    for q in quellen:
        if q["status"] == "ROT":
            hinweise.append(f"Quelle {q['quelle']} ROT: {q['text']}")
            print(f"::warning::{hinweise[-1]}")

    try:
        ausfaelle.extend(amtliche_daten.aktualisieren())
    except Exception as e:
        ausfaelle.extend(w + " Meldung" for w in amtliche_daten.ZONEN)
        print(f"::warning::Amtliche Zusatzdaten nicht aktualisiert ({type(e).__name__})")
    try:
        ff_status["erwartung_warn"] = erwartungen.aktualisieren(dict(ff_status, frisch=frisch))
    except Exception as e:
        ff_status["erwartung_warn"] = ["Aktualisierung der Erwartungen fehlgeschlagen"]
        print(f"::warning::Erwartungen ({type(e).__name__})")
    for hinweis in ff_status["erwartung_warn"]:
        print(f"::warning::{hinweis}")
    try:
        zins_update.aktualisieren()
    except Exception as e:
        print(f"::warning::Beschlussaktualisierung ausgefallen ({type(e).__name__})")
    ziel, daten = build_seite.baue(quellen, ff_status, ausfaelle, speichern=True)
    # Nach dem Seitenbau sind auch neue Meldungen des laufenden Abrufs belegt.
    if not daten["stand_fehler"] and not any(x.startswith("Historisch") for x in ausfaelle):
        try:
            rueck = rueckblick.aktualisieren()
            print(f"H2: {rueck.freitag.nunique()} Freitage ab 2026, getrennt von A1")
        except Exception as e:
            fehler.append(f"Geschützte Rückrechnung fehlgeschlagen ({type(e).__name__})")
    if daten["fundamental"] and not daten["stand_fehler"]:
        fehler.extend(alarm.ueberfaellig(daten["fundamental"]["waehrungen"], pd.Timestamp.now("UTC").tz_convert(None)))
    if daten["stand_fehler"]:
        fehler.append("Datenstand der Faktoren konnte nicht geprüft werden.")
    print(f"Seite gebaut: {ziel}, COT-Stand {daten['stand']} (Alter {daten['alter']} Tage)")
    if hinweise:
        print("\nHinweise (kein Alarm, alte Werte bleiben):\n- " + "\n- ".join(hinweise))
    if fehler:
        print("\nProbleme:\n- " + "\n- ".join(fehler))
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
