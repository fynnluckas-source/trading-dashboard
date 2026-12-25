"""Nachrechnung zu T2 (25.12.2026): Ist das gespeicherte Ergebnis reproduzierbar, und wie stark hängt es an Datenkorrekturen?

Nur das Hauptergebnis (3 stärkste Paare, 4 Wochen, nach Kosten), zweimal mit denselben Regeln:
  protokoll    faktoren.historie(): Korrekturen der Ämter seit dem 16.12.2026 werden zurückgenommen. So rechnet pruefung_t2.py.
  korrigiert   daten/fx_faktoren.csv: die laufende Faktor-Datei, in der spätere Korrekturen rückwirkend enthalten sind.
Das gespeicherte Ergebnis (daten/pruefung_t2.json) und PRUEFPROTOKOLL_T2.md bleiben unverändert. Keine neue Prüfung, keine neue Regel.
Dazu die Fingerabdrücke der Eingangsdateien und der Git-Stand, mit dem das gespeicherte Ergebnis entstanden ist.

Start:   .venv/Scripts/python.exe nachrechnung_t2.py
"""
import hashlib
import json
from datetime import date

import faktoren as fk
import fx_daten as fx
import pruefung_t2 as t2

PFAD = t2.DATEN / "nachrechnung_t2.json"
ORIGINAL_COMMIT = "9abf281866a7a7d65326149350e13515a5b6e842"    # enthält Ergebnis, Code und alle Eingangsdaten vom 13.12.2026
EINGANG = ("fx_faktoren", "fx_makro_verlauf", "makro", "fundamental", "fx_kurse", "fx_leitzinsen", "fx_renditen", "fx_real")
FELDER = ("wochen", "trades", "mittel_brutto_pct", "mittel_netto_pct", "untergrenze_pct", "p_einseitig")


def haupt(fak, kurse, zins):
    sig, tage = t2.signale(fak)
    trades = t2.handel(sig[sig["gruppe"] == "T"], t2.paarkurse(kurse), zins, t2.HAUPT_WOCHEN)
    e = t2.gruppe(trades, tage, "T")[0]
    return {k: e[k] for k in FELDER}


def fingerabdruck(pfad):
    """Zeilenenden vereinheitlicht, damit Windows und GitHub denselben Wert liefern."""
    return hashlib.sha256(pfad.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def rechnen():
    kurse, zins = fx.lies_kurse(), fx.lies_leitzinsen()
    datei = fk.lies()
    gespeichert = json.loads(t2.PFAD.read_text(encoding="utf-8"))["haupt"]
    return {"gerechnet_am": date.today().isoformat(), "original_commit": ORIGINAL_COMMIT,
            "gespeichert": {k: gespeichert[k] for k in FELDER},
            "protokoll": haupt(fk.historie(bis=t2.ENDE), kurse, zins),
            "korrigiert": haupt(datei[datei["freitag"] <= t2.ENDE], kurse, zins),
            "eingang_sha256": {n: fingerabdruck(t2.DATEN / f"{n}.csv") for n in EINGANG if (t2.DATEN / f"{n}.csv").exists()}}


if __name__ == "__main__":
    e = rechnen()
    PFAD.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(e, indent=1))
