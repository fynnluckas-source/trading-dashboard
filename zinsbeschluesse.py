"""Amtlich geprüfte Zinsbeschlüsse Z1. Nur Kontext, kein Faktor und keine Rückrechnung."""
import json
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import pandas as pd
import numpy as np
import fx_daten as fx
import kalender
from marktumfeld_seite import klappe

PFAD = Path(__file__).parent / "daten" / "zinsbeschluesse.json"
MARKT = dict(zip(fx.WAEHRUNGEN, ["DX", "6E", "6B", "6J", "6S", "6A", "6N", "6C"]))
HOSTS = {"EUR":"www.ecb.europa.eu","JPY":"www.boj.or.jp","USD":"www.federalreserve.gov","GBP":"www.bankofengland.co.uk","CHF":"www.snb.ch","AUD":"www.rba.gov.au","NZD":"www.rbnz.govt.nz","CAD":"www.bankofcanada.ca"}
PARLAMENT = "https://commonslibrary.parliament.uk/research-briefings/sn02802/"
MAX_PRUEFALTER = 7


def utc(t):
    x = pd.Timestamp(t)
    if x.tzinfo is None:
        raise ValueError("Zeitpunkt braucht Zeitzone")
    return x.tz_convert("UTC")


def lies(pfad=PFAD):
    d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    gesehen = set()
    for r in d:
        if r["id"] in gesehen:
            raise ValueError("Doppelter Beschluss")
        gesehen.add(r["id"])
        w = r["waehrung"]
        if w not in HOSTS or not np.isfinite(r["wert"]) or not -3 <= r["wert"] <= 25:
            raise ValueError("Währung oder Zinssatz ungültig")
        u = urlparse(r["quelle"])
        if (u.scheme != "https" or u.hostname != HOSTS[w]) and not (w == "GBP" and r["quelle"] == PARLAMENT):
            raise ValueError("Keine freigegebene amtliche Quelle")
        zone = ZoneInfo(r["zeitzone"])
        a, b = pd.Timestamp(r["bekanntgabe_tag"]), pd.Timestamp(r["wirksam_ab"]) if r["wirksam_ab"] else pd.NaT
        pruefung = utc(r["geprueft_utc"])
        erfassung = utc(r["erfasst_utc"])
        if b < a or a.date() > pruefung.tz_convert(zone).date() or pruefung > erfassung:
            raise ValueError("Widersprüchliche Datumsangaben")
        if r.get("bekanntgabe_utc"):
            bekannt = utc(r["bekanntgabe_utc"])
            if bekannt > pruefung or bekannt.tz_convert(zone).date() != a.date():
                raise ValueError("Widersprüchliche Bekanntgabezeit")
    return d


def auswertung(jetzt, daten=None, register=None):
    jetzt = utc(jetzt)
    daten = fx.lies_leitzinsen() if daten is None else daten
    register = lies() if register is None else register
    zeilen = []
    for w in fx.WAEHRUNGEN:
        # Nur tatsächlich bis zum Betrachtungszeitpunkt erfasste Beschlüsse.
        rr = [r for r in register if r["waehrung"] == w and utc(r["erfasst_utc"]) <= jetzt
              and utc(r["geprueft_utc"]) <= jetzt]
        r = max(rr, key=lambda x: (x["bekanntgabe_tag"], x["erfasst_utc"])) if rr else None
        lokal = jetzt.tz_convert(ZoneInfo(r["zeitzone"]) if r else "UTC").date()
        serie = daten.loc[daten.index.date <= lokal, w].dropna()
        stand = str(serie.index[-1].date()) if len(serie) else None
        wert = float(serie.iloc[-1]) if len(serie) else None
        out = {"waehrung": w, "datenwert": wert, "datentag": stand, "beschluss": r,
               "status": "nicht_geprueft", "hinweise": []}
        if r:
            alter = (jetzt - utc(r["geprueft_utc"])).total_seconds() / 86400
            if alter > MAX_PRUEFALTER:
                out["hinweise"].append("Meldungsprüfung älter als sieben Tage")
            termine = kalender.TERMINE[MARKT[w]]
            if any(r["bekanntgabe_tag"] < t <= str(lokal) for t in termine):
                out["hinweise"].append("Neuerer geplanter Zinsentscheid noch nicht geprüft")
            if not r["wirksam_ab"]:
                out["status"] = "wirksamkeit_offen"
            elif str(lokal) < r["wirksam_ab"]:
                out["status"] = "angekuendigt"
                if wert is not None and np.isclose(wert, r["wert"]) and stand < r["wirksam_ab"]:
                    out["hinweise"].append("Datenreihe zeigt den beschlossenen Wert schon vor Wirksamkeit")
            elif "untergrenze" in r:
                out["status"] = "zielspanne"
            elif stand is None or stand < r["wirksam_ab"]:
                out["status"] = "daten_ausstehend"
            elif np.isclose(wert, r["wert"], atol=1e-8, rtol=0):
                out["status"] = "abgeglichen"
            else:
                out["status"] = "abweichung"
                out["hinweise"].append("Datenreihe und letzter geprüfter Beschluss weichen ab")
            if out["hinweise"]:
                out["status"] = "pruefen"
        zeilen.append(out)
    return {"stand_utc": jetzt.isoformat(), "waehrungen": zeilen}


def datum(s):
    return pd.Timestamp(s).strftime("%d.%m.%Y") if s else "fehlt"


def lage(jetzt, daten=None, register=None):
    """Auswertung samt Abrufstatus: ein ausgefallener oder alter Abruf macht aus dem Status 'pruefen'."""
    erg = auswertung(jetzt, daten, register)
    abruf = {}
    if register is None:
        try:
            zs = __import__("zins_update")
            abruf = {x["waehrung"]: x for x in json.loads(zs.STATUS.read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            pass
    for w in erg["waehrungen"]:
        q = abruf.get(w["waehrung"])
        if w["beschluss"] and q and (not q["ok"] or (utc(jetzt)-utc(q["versuch_utc"])).total_seconds() > 36*3600):
            w["hinweise"].append("Aktuelle Quellenprüfung offen; letzter belegter Beschluss angezeigt.")
            w["status"] = "pruefen"
    return erg


def kurzfassung(jetzt, daten=None, register=None):
    """Eine Zeile für die zugeklappte Übersicht: (Text, Warnung)."""
    try:
        ww = lage(jetzt, daten, register)["waehrungen"]
    except Exception:
        return "", "Konnten nicht geprüft werden"
    mit = lambda *st: ", ".join(w["waehrung"] for w in ww if w["status"] in st)
    fehlt = ", ".join(w["waehrung"] for w in ww if not w["beschluss"])
    teile = [f"{sum(bool(w['beschluss']) for w in ww)} von {len(ww)} Beschlüssen erfasst"]
    if fehlt:
        teile.append("es fehlt " + fehlt)
    if mit("angekuendigt"):
        teile.append("neuer Satz folgt bei " + mit("angekuendigt"))
    if mit("wirksamkeit_offen", "daten_ausstehend"):
        teile.append("Datum oder Datenreihe offen bei " + mit("wirksamkeit_offen", "daten_ausstehend"))
    return " · ".join(teile), "Bitte prüfen: " + mit("pruefen", "abweichung") if mit("pruefen", "abweichung") else ""


def uebersicht(jetzt):
    return klappe("Zinsbeschlüsse", *kurzfassung(jetzt), render(jetzt))


def render(jetzt, daten=None, register=None):
    try:
        erg = lage(jetzt, daten, register)
    except Exception:
        return '<section class="karte warn"><b>Zinsbeschlüsse konnten nicht geprüft werden.</b> Die Zusatzanzeige fehlt.</section>'
    namen = {"wirksamkeit_offen": "Wirksamkeitsdatum noch nicht belegt", "zielspanne": "Zielspanne; kein direkter Vergleich mit Einzelzins","angekuendigt": "Beschlossen, noch nicht wirksam",
             "daten_ausstehend": "Wirksam laut Beschluss; Datenreihe noch nicht nachgezogen",
             "abgeglichen": "Wirksam und in der Datenreihe enthalten",
             "abweichung": "Abweichung prüfen", "pruefen": "Beschluss und Datenstand erneut prüfen"}
    zeilen, fehlt = [], []
    wert = lambda n: f"{n:.2f}".replace(".", ",") + " %" if n is not None else "fehlt"
    for w in erg["waehrungen"]:
        r = w["beschluss"]
        if not r:
            fehlt.append(w["waehrung"] + (f' (Datenreihe {wert(w["datenwert"])} am {datum(w["datentag"])})' if w.get("datentag") else ""))
            continue
        hinweise = " · ".join(w["hinweise"])
        pruefung = utc(r["geprueft_utc"]).tz_convert("Europe/Berlin").strftime("%d.%m.%Y %H:%M")
        zweit = r["quelle"] == PARLAMENT
        link = "Britisches Unterhaus · Zweitquelle" if zweit else "Amtlicher Beschluss"
        bekannt = datum(r["bekanntgabe_tag"])
        if r.get("bekanntgabe_utc"):
            bekannt = utc(r["bekanntgabe_utc"]).tz_convert("Europe/Berlin").strftime("%d.%m.%Y %H:%M") + " Uhr deutscher Zeit"
        else:
            bekannt += " (Ortsdatum; genaue Uhrzeit nicht hinterlegt)"
        zeilen.append(f'<div class="standrow" style="align-items:start;gap:12px;flex-wrap:wrap">'
            f'<div><b>{escape(w["waehrung"])} · {escape(r["bezeichnung"])}</b>'
            f'<div>Datenreihe: {wert(w["datenwert"])} · Beobachtung {datum(w["datentag"])}</div>'
            f'<div>Beschlossen: <b>{(wert(r["untergrenze"]) + " bis ") if "untergrenze" in r else ""}{wert(r["wert"])}</b> · wirksam ab <b>{datum(r["wirksam_ab"])}</b> ({escape(r["zeitzone"])})</div>'
            f'<div class="leise kurz">Bekanntgabe {bekannt} · Quelle geprüft {pruefung} Uhr deutscher Zeit</div></div>'
            f'<div><b>{namen[w["status"]]}</b><div class="standwarn">{escape(hinweise)}</div>'
            f'<a href="{escape(r["quelle"], quote=True)}" target="_blank" rel="noopener noreferrer">{link} ↗</a></div></div>')
    unvoll = f'<p class="leise kurz">Noch keine amtliche Beschlussprüfung hinterlegt: {", ".join(fehlt)}. Das bedeutet nicht, dass dort nichts beschlossen wurde.</p>' if fehlt else ""
    if not zeilen:
        zeilen.append("<p>Für diesen Stand ist noch kein geprüfter Beschluss erfasst.</p>")
    return ('<section class="karte" id="zinsbeschluesse" style="margin:16px 0">'
        '<h3>Zinsen: Datenstand und Beschlüsse</h3>'
        '<p class="leise kurz">Zusatz zur Wochenanalyse. Die Ampeln verwenden weiterhin ihre bisherigen Datenreihen und Wartefristen. '
        'Beschlüsse werden automatisch aus amtlichen Quellen gelesen. Nicht eindeutig lesbare oder gesperrte Quellen bleiben offen.</p>'
        + "".join(zeilen) + unvoll + __import__("zins_update").status_html(jetzt) +
        '<div class="leise kurz">Wirksamkeit nach dem Ortsdatum der jeweiligen Zentralbank, ohne unterstellte Uhrzeit. '
        f'Anzeige berechnet am {utc(jetzt).tz_convert("Europe/Berlin").strftime("%d.%m.%Y %H:%M")} Uhr deutscher Zeit. '
        'Ein neuer Seitenbau erneuert nicht den Prüfstand der Meldung.</div></section>')
