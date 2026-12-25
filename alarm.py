"""Wann wird der tägliche Lauf rot? (seit 25.12.2026)

Fällt eine Quelle kurz aus, rechnet die Ampel mit dem letzten bekannten Wert weiter. Das ist ein Hinweis, kein Alarm.
Alarm gibt es, wenn ein Eingangswert der Ampel deutlich älter ist als seine übliche Frist (wochenstand.frist) oder ganz fehlt.
Das prüft den tatsächlichen Datenstand, nicht den Abruf. Es merkt also auch, wenn eine Quelle antwortet, aber nichts Neues liefert.
Ändert keine Ampel und keinen Faktor.
"""
import pandas as pd

PUFFER = 14                             # Tage über der Frist, bevor es Alarm gibt
PUFFER_JE = {"carry": 21, "zb": 21}     # die BIS liefert einzelne Länder auch im Normalfall erst nach rund zwei Wochen
VERSATZ = {"momentum": 31}              # Momentum endet nach Regel einen Monat früher


def ueberfaellig(waehrungen, heute):
    """waehrungen wie in fundamental_seite.berechne() mit 'stand' je Faktor. Gibt Klartext je Problem zurück."""
    heute = pd.Timestamp(heute).normalize()
    aus = []
    for w in waehrungen:
        for k, o in (w.get("stand") or {}).items():
            name = f"Ampel {w['waehrung']} {k}"
            if not o["datum"]:
                aus.append(f"{name}: kein Eingangswert")
                continue
            alter = (heute - pd.Timestamp(o["datum"])).days - VERSATZ.get(k, 0)
            grenze = o["frist"] + PUFFER_JE.get(k, PUFFER)
            if alter > grenze:
                aus.append(f"{name}: letzter Wert vom {o['datum']}, {alter} Tage alt (Grenze {grenze})")
    return aus
