import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import wochenbericht as wb


def _fund():
    """Kleines Beispiel im Format von fundamental_seite.berechne."""
    w = lambda c, l, n, s, a, vw, fl, fs: {"waehrung": c, "pct_long": l, "pct_neutral": n, "pct_short": s, "ampel": a,
                                            "ampel_vorwoche": vw, "faktoren_long": fl, "faktoren_short": fs}
    return {
        "freitag": "2026-12-04", "einstieg": "2026-12-07", "haltezeit_bis": "2027-01-04",
        "faktoren": {"carry": "Leitzins", "zb": "Zentralbank-Bias", "momentum": "Momentum"},
        "waehrungen": [w("USD", 36, 46, 18, "long", "neutral", ["carry", "momentum"], ["zb"]),
                       w("CHF", 27, 37, 36, "neutral", None, [], []),
                       w("CAD", 9, 55, 36, "short", "short", [], ["carry"])],
        "top_paare": [{"paar": "USD/CAD", "text": "long", "stark": "USD", "schwach": "CAD",
                       "termine": [{"datum": "2026-12-09", "waehrung": "CAD", "typ": "zins"}]}],
        "paare": [{"paar": "USD/CAD", "text": "long"}, {"paar": "USD/CHF", "text": "eher long"}, {"paar": "CHF/JPY", "text": "neutral"}],
        "pruefung": {"bestanden": False, "von": "2011", "bis": "2025"},
    }


def test_bericht_zeigt_uebersicht_wie_die_seite():
    t = wb.bericht("2026-12-07", fund=_fund())
    assert t.startswith("---\ntags:") and "date: 2026-12-07" in t
    for abschnitt in ["## Die 8 Währungen", "## Stärkste Paare der Woche", "## Alle Paare", "## Termine der nächsten 4 Wochen"]:
        assert abschnitt in t
    assert "| USD | 36 % | 46 % | 18 % | 🟢 Long | Neutral |" in t
    assert "| CHF | 27 % | 37 % | 36 % | ⚪ Neutral | – |" in t
    assert "**Wechsel zur Vorwoche:** USD von Neutral auf Long." in t
    assert "- **USD:** für long Leitzins, Momentum. Für short Zentralbank-Bias." in t
    assert "- **CHF:** für long keiner. Für short keiner." in t
    assert "**USD/CAD long**: stark USD, schwach CAD." in t and "Mi 09.12.2026 Zinsentscheid CAD" in t
    assert "**Klar** (starke gegen schwache Währung): USD/CAD long." in t
    assert "**Eher** (eine Seite neutral): USD/CHF eher long." in t and "**Neutral:** CHF/JPY." in t
    assert "Information, kein Signal" in t and "keine Gewinnwahrscheinlichkeit" in t and "nicht bestanden" in t


def test_bericht_ohne_klares_paar_und_ohne_wechsel():
    f = _fund()
    f["top_paare"] = []
    f["waehrungen"][0]["ampel_vorwoche"] = "long"
    t = wb.bericht("2026-12-07", fund=f)
    assert "kein Paar mit Richtung" in t and "**Wechsel zur Vorwoche:** keiner." in t


def test_bericht_termine_der_haltezeit():
    t = wb.bericht("2026-10-25", fund=_fund())
    assert "Zinsentscheid" in t and "28.10.2026" in t       # Fed, BoC, RBNZ
    assert "6E" not in t and "| DX |" not in t              # Währungskürzel statt Future-Codes


def test_bericht_mit_echten_daten():
    t = wb.bericht("2026-12-09")
    assert "## Stärkste Paare der Woche" in t
    tabelle = t[t.index("## Die 8 Währungen"):t.index("Ampel: Long")]
    for w in ("USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD"):
        assert tabelle.count(f"| {w} | ") == 1


def test_schreibe_legt_ordner_an_und_ueberschreibt_nie(tmp_path):
    pfad, neu = wb.schreibe(tmp_path, "2026-12-07", fund=_fund())
    assert neu and pfad.exists() and pfad.name == "Trading Wochenbericht 2026-12-07.md"
    assert pfad.parent == tmp_path / wb.ORDNER
    pfad.write_text("von Hand geändert", encoding="utf-8")
    pfad2, neu2 = wb.schreibe(tmp_path, "2026-12-07", fund=_fund())
    assert pfad2 == pfad and neu2 is False and pfad.read_text(encoding="utf-8") == "von Hand geändert"


def test_bericht_meldet_fehlenden_cot_bericht():
    f = _fund()
    f["cot"] = {"stichtag": "2026-12-01", "erwartet": "2026-12-08", "aktuell": False}
    t = wb.bericht("2026-12-12", fund=f)
    assert "Der Bericht dieser Woche (Stichtag 08.12.2026) fehlt noch" in t and "vom 01.12.2026" in t
    f["cot"] = {"stichtag": "2026-12-08", "erwartet": "2026-12-08", "aktuell": True}
    assert "COT-Bericht vom 08.12.2026 (aktuell)." in wb.bericht("2026-12-12", fund=f)
