r"""Verbesserungsplan 3c: einmaliger Rückblick der bereinigten Ampel A2-v1 nach PRUEFPROTOKOLL_A2.md, Abschnitt 5.

Nur zur Einordnung: Der Zeitraum 2009 bis 2025 ist durch frühere Prüfungen benutzt, das Ergebnis entscheidet nichts.
Entscheidend ist der Vorwärtsteil (pruefung_t2.vorwaerts_a2). Gerechnet wird genau wie T2 (pruefung_t2): Faktoren über H2
(faktoren.historie), Top-Auswahl, Einstieg erstes Fixing ab Montag, 4 Wochen, Spread und Swap-Aufschlag, Kreis-Block-
Bootstrap 13 Wochen, 9.999 Ziehungen, Startwert 20261213.

Berichtet wird:
  - A2 allein 2011 bis 2025 und im unbenutzten Zeitraum 07/2009 bis 12/2010 (wie die T2-Haupthypothese bzw. Nebenauswertung)
  - A2 minus A1 je gemeinsamer Signalwoche 2011 bis 2025
  - wie oft A2 eine andere Ampel zeigt als A1 (Währungswochen) und wie oft die Top-Auswahl anders ist (Wochen)

Ausgabe: daten/pruefung_a2.json und ein Textbericht.
Start:   .venv/Scripts/python.exe pruefung_a2.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

import ampel_a2
import faktoren as fk
import fundamental_seite as fs
import fx_daten as fx
import pruefung_t2 as t2

HIER = Path(__file__).parent
PFAD = HIER / "daten" / "pruefung_a2.json"


def abweichungen(fak, a2):
    """Anteil der Währungswochen mit anderer Ampel und der Wochen mit anderer Top-Auswahl (A2 gegen A1)."""
    ampel = gleich_top = wochen = n = 0
    a2 = a2.set_index(["freitag", "waehrung"])
    for f, t in fak.groupby("freitag"):
        t = t.set_index("waehrung").reindex(fs.W)
        u = a2.loc[f].reindex(fs.W)
        for w in fs.W:
            n += 1
            ampel += fs.stimmung(t.loc[w])["ampel"] != fs.stimmung(u.loc[w], ampel_a2.KEYS)["ampel"]
        wochen += 1
        gleich_top += set(t2.auswahl(t)["T"]) == set(t2.auswahl(u, regel_keys=ampel_a2.KEYS)["T"])
    return {"waehrungswochen": n, "andere_ampel_anteil": round(ampel / n, 3),
            "wochen": wochen, "andere_top_auswahl_anteil": round(1 - gleich_top / wochen, 3)}


def auswerten(fak=None, kurse=None, zins=None):
    fak = fk.historie(bis=t2.ENDE) if fak is None else fak
    kurse = fx.lies_kurse() if kurse is None else kurse
    zins = fx.lies_leitzinsen() if zins is None else zins
    P = t2.paarkurse(kurse)
    a2 = ampel_a2.tabelle(fak)

    sig_a2, tage = t2.signale(a2, regel_keys=ampel_a2.KEYS)
    sig_a1, _ = t2.signale(fak)
    tr_a2 = t2.handel(sig_a2[sig_a2["gruppe"] == "T"], P, zins, t2.HAUPT_WOCHEN)
    tr_a1 = t2.handel(sig_a1[sig_a1["gruppe"] == "T"], P, zins, t2.HAUPT_WOCHEN)

    erg = {"version": ampel_a2.REGEL, "protokoll": ampel_a2.PROTOKOLL, "code_stand": t2.code_stand(),
           "hinweis": "Einordnung, entscheidet nichts (Zeitraum benutzt). Entscheidend ist der Vorwärtsteil.",
           "einheit": "Prozent je Signalwoche, Top-Auswahl, 4 Wochen",
           "zinsausblick_min_waehrungen": int(a2.groupby("freitag")[ampel_a2.NEU].count().min())}
    a2_haupt, t_a2 = t2.gruppe(tr_a2, tage, "T")
    a1_haupt, t_a1 = t2.gruppe(tr_a1, tage, "T")
    a2_haupt["jahre"] = t2.jahre(t_a2)
    erg["a2_2011_2025"] = a2_haupt
    erg["a1_2011_2025"] = a1_haupt
    erg["a2_unbenutzt_2009_2010"] = t2.gruppe(tr_a2, tage, "T", *t2.UNBENUTZT)[0]
    erg["a1_unbenutzt_2009_2010"] = t2.gruppe(tr_a1, tage, "T", *t2.UNBENUTZT)[0]
    erg["a2_minus_a1_2011_2025"] = t2.a2_unterschied(t_a2, t_a1, min_wochen=1)
    erg["abweichungen"] = abweichungen(fak, a2)
    d = erg["a2_minus_a1_2011_2025"]
    erg["seite"] = {"wochen": a2_haupt["wochen"], "a2_netto_pct": a2_haupt["mittel_netto_pct"],
                    "a1_netto_pct": a1_haupt["mittel_netto_pct"], "unterschied_pct": d["mittel_netto_pct"],
                    "unterschied_spanne_pct": d["spanne_pct"], "p_einseitig": d["p_einseitig"],
                    "a2_unbenutzt_pct": erg["a2_unbenutzt_2009_2010"]["mittel_netto_pct"],
                    "andere_ampel_anteil": erg["abweichungen"]["andere_ampel_anteil"],
                    "andere_top_auswahl_anteil": erg["abweichungen"]["andere_top_auswahl_anteil"]}
    return erg


def bericht(e):
    a2, a1, d, ab = e["a2_2011_2025"], e["a1_2011_2025"], e["a2_minus_a1_2011_2025"], e["abweichungen"]
    u2, u1 = e["a2_unbenutzt_2009_2010"], e["a1_unbenutzt_2009_2010"]
    return "\n".join([
        f"Rückblick {e['version']} ({e['protokoll']}), Code {e['code_stand']}. {e['hinweis']}",
        f"Zinsausblick: mindestens {e['zinsausblick_min_waehrungen']} Währungen je Freitag",
        f"Andere Ampel als A1: {ab['andere_ampel_anteil']:.0%} der Währungswochen, andere Top-Auswahl: {ab['andere_top_auswahl_anteil']:.0%} der Wochen",
        "",
        f"2011-2025, nach Kosten je Woche:  A2 {a2['mittel_netto_pct']:+.3f} %  (vor Kosten {a2['mittel_brutto_pct']:+.3f} %, "
        f"Untergrenze {a2['untergrenze_pct']:+.3f} %, p {a2['p_einseitig']:.3f}, {a2['wochen']} Wo)",
        f"                                  A1 {a1['mittel_netto_pct']:+.3f} %  (p {a1['p_einseitig']:.3f})",
        f"  A2 minus A1: {d['mittel_netto_pct']:+.3f} % je Woche, 95-%-Spanne {d['spanne_pct'][0]:+.3f} bis {d['spanne_pct'][1]:+.3f}, "
        f"p einseitig {d['p_einseitig']:.3f}, gleiche Paare in {d['gleiche_paare_wochen']} von {d['wochen']} Wochen",
        f"07/2009-12/2010: A2 {u2['mittel_netto_pct']:+.3f} %, A1 {u1['mittel_netto_pct']:+.3f} % ({u2['wochen']} Wo)",
        "  Jahre A2: " + " ".join(f"{j}:{v['mittel_netto_pct']:+.2f}" for j, v in a2["jahre"].items()),
    ])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ergebnis = auswerten()
    PFAD.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    print(bericht(ergebnis))
