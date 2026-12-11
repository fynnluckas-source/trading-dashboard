"""Täglicher Lauf: COT auffrischen, alle Quellen prüfen, Seite bauen.

Wird von GitHub Actions jeden Tag gestartet (siehe .github/workflows/update.yml).
Die Seite wird IMMER gebaut. Ist eine Quelle kaputt, steht sie rot auf der Seite, die alten Daten bleiben erhalten.
Endet mit Fehlercode 1, wenn etwas kaputt ist, damit GitHub eine Mail schickt.
"""
import sys

import pandas as pd

import ampel_foto
import build_seite
import check_quellen
import config
import cot
import faktoren
import ff_kalender
import fundamental
import fx_daten
import kurse
import makro
import vorwaerts
import vorwaerts_ampel
import vorwaerts_realzins
import zinsen


def main():
    fehler = []
    for art in config.CFTC_DATASETS:
        try:
            df = cot.lade(art)
            print(f"COT {art}: {len(df)} Zeilen bis {df['datum'].max().date()}")
        except Exception as e:
            fehler.append(f"COT {art} konnte nicht geladen werden: {e}")
            print(f"::error::{fehler[-1]}")

    try:
        k = kurse.lade(neu=True)  # bei Fehler bleibt die alte Datei erhalten
        print(f"Kurse: {k.shape[1]} Märkte bis {k.index.max().date()}")
    except Exception as e:
        fehler.append(f"Kurse konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        fut = kurse.lade_future(neu=True)  # zweite Kursquelle, bei Fehler bleibt die alte Datei
        print(f"Future-Kurse: {fut.shape[1]} Märkte bis {fut.index.max().date()}")
    except Exception as e:
        fehler.append(f"Future-Kurse konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        zdf = zinsen.lade(neu=True)  # Leitzinsen (BIS) und US-Rendite 2 Jahre (FRED), bei Fehler bleibt die alte Datei
        print(f"Zinsen: {len(zdf)} Tage bis {zdf.index.max().date()}")
    except Exception as e:
        fehler.append(f"Zinsen konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        mdf = makro.lade(neu=True)  # Inflation und Arbeitsmarkt, eine ausgefallene Reihe behält ihre alten Werte
        print(f"Makro: {len(mdf)} Zeilen, neueste Periode {mdf['periode'].max().date()}")
        for schluessel, grund in makro.LETZTE_FEHLER:
            fehler.append(f"Makro-Reihe {schluessel[0]} {schluessel[1]} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{fehler[-1]}")
    except Exception as e:
        fehler.append(f"Makrodaten konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        fdf = fundamental.lade(neu=True)  # BIP und Leistungsbilanz (OECD), eine ausgefallene Reihe behält ihre alten Werte
        print(f"Fundamental: {len(fdf)} Zeilen, neuestes Quartal {pd.Timestamp(fdf['periode'].max()).date()}")
        for schluessel, grund in fundamental.LETZTE_FEHLER:
            fehler.append(f"OECD-Reihe {schluessel[0]} {schluessel[1]} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{fehler[-1]}")
    except Exception as e:
        fehler.append(f"BIP/Leistungsbilanz konnten nicht geladen werden (alte Datei bleibt): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        erg = fx_daten.lade()  # Etappe Z1: EZB-Kurse, Leitzinsen, Renditen, reale Kurse mit Zeitstempel, ein Ausfall behält die alte Datei
        print("FX-Daten: " + ", ".join(f"{name} {len(df)} Zeilen" for name, df in erg.items()))
        for teil, grund in fx_daten.LETZTE_FEHLER:
            fehler.append(f"FX-Daten {teil} ausgefallen (alte Werte bleiben): {grund}")
            print(f"::warning::{fehler[-1]}")
    except Exception as e:
        fehler.append(f"FX-Daten konnten nicht geladen werden (alte Dateien bleiben): {e}")
        print(f"::error::{fehler[-1]}")

    try:
        fdf = faktoren.lade()  # Etappe Z2: 11 Faktoren als Wochenrang je Währung, alle Freitage neu
        print(f"Faktoren: {fdf['freitag'].nunique()} Freitage bis {fdf['freitag'].max().date()}")
    except Exception as e:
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
        n_neu, n_aus, z = vorwaerts_ampel.lauf()      # Vorwärtstest Ampel und klare Paare: Signal am Wochenende festhalten, nach 1, 2, 4 Wochen auswerten
        print(f"Vorwärtstest Ampel: {n_neu} neu erfasst, {n_aus} Felder neu ausgewertet, Beginn {z['beginn']}")
    except Exception as e:
        fehler.append(f"Vorwärtstest Ampel fehlgeschlagen: {e}")
        print(f"::error::{fehler[-1]}")

    ff_status = ff_kalender.lade()   # Wirtschaftskalender von Forex Factory (laufende Woche), wirft nie
    if ff_status["fehler"]:
        fehler.append(f"Kalender Forex Factory: {ff_status['fehler']}")
        print(f"::warning::{fehler[-1]}")
    else:
        print(f"Kalender Forex Factory: geladen ({ff_status['quelle']})")

    quellen = check_quellen.alle()
    for q in quellen:
        if q["status"] == "ROT":
            fehler.append(f"Quelle {q['quelle']} ROT: {q['text']}")
            print(f"::warning::{fehler[-1]}")

    ziel, daten = build_seite.baue(quellen, ff_status)
    print(f"Seite gebaut: {ziel}, COT-Stand {daten['stand']} (Alter {daten['alter']} Tage)")
    if fehler:
        print("\nProbleme:\n- " + "\n- ".join(fehler))
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
