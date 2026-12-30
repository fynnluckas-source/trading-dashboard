"""NZD-Forschungsdaten. Kein Eingang in A1/W1 oder bestehende Prüfungen.

Quelle: Reserve Bank of New Zealand (Quelle und Copyright-Inhaber), B2,
ab 2018 direkt aus der Tagesdatei, ältere Daten aus dem NZ-Economic-Data-Archiv. Siehe NZD_PRUEFPLAN.md.
Beobachtung, geschätzte Verfügbarkeit und tatsächlicher Abruf bleiben getrennt.
"""
import io
import os
from pathlib import Path

import numpy as np
import pandas as pd
import quellen_http

DATEN = Path(__file__).parent / "daten"
PFAD = DATEN / "nzd_forschung.csv"
STATUS = DATEN / "nzd_quellenstatus.csv"
REIHEN = {"2J": "INM.DG102.NZZCF", "10J": "INM.DG110.NZZCF", "OCR": "INM.DP1.N"}
B2 = "https://www.rbnz.govt.nz/-/media/project/sites/rbnz/files/statistics/series/b/b2/hb2-daily-close.xlsx"
DIREKT = "RBNZ B2 · Tagesdatei"
QUELLE = "RBNZ B2 via NZ Economic Data"
SPALTEN = ["reihe", "datum", "wert", "verfuegbar_geschaetzt", "erfasst_utc", "quelle"]
LETZTE_FEHLER = []


def jetzt():
    return pd.Timestamp.now(tz="UTC")


def parse(text, reihe, zeit=None):
    zeit = jetzt() if zeit is None else pd.Timestamp(zeit)
    zeit = zeit.tz_localize("UTC") if zeit.tzinfo is None else zeit.tz_convert("UTC")
    d = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    if list(d.columns) != ["date", REIHEN[reihe]] or d.empty:
        raise ValueError("CSV-Schema geändert oder leer")
    tage = pd.to_datetime(d["date"], format="%Y-%m-%d", errors="raise")
    if tage.duplicated().any() or (tage > zeit.tz_localize(None).normalize()).any():
        raise ValueError("Doppelte oder zukünftige Beobachtungstage")
    raw = d.iloc[:, 1].str.strip()
    fehlt = raw.isin(["", ".", "..", "-", "NA", "NaN", "null"])
    werte = pd.to_numeric(raw.mask(fehlt), errors="raise")
    da = werte.dropna()
    if da.empty or not np.isfinite(da).all() or not da.between(-3, 25).all():
        raise ValueError("Fehlende oder unplausible Werte")
    d = pd.DataFrame({"reihe": reihe, "datum": tage, "wert": werte}).dropna().sort_values("datum")
    # Keine Behauptung einer historischen Sichtung: Werktagsmodell plus Sicherheit.
    d["verfuegbar_geschaetzt"] = d.datum + pd.offsets.BDay(1) + pd.Timedelta(days=7)
    d["erfasst_utc"] = zeit.strftime("%Y-%m-%dT%H:%M:%SZ")
    d["quelle"] = QUELLE
    return d[SPALTEN].reset_index(drop=True)


def lies(pfad=None):
    pfad = PFAD if pfad is None else Path(pfad)
    if not pfad.exists():
        return pd.DataFrame(columns=SPALTEN)
    return pd.read_csv(pfad, parse_dates=["datum", "verfuegbar_geschaetzt"])


def stand(archiv):
    if archiv.empty:
        return archiv.copy()
    return archiv.sort_values("erfasst_utc", kind="stable").drop_duplicates(["reihe", "datum"], keep="last").sort_values(["reihe", "datum"])


def ergaenze(archiv, neu):
    """Revisionen anhängen. Unveränderte Werte behalten die erste Sichtung."""
    alt = stand(archiv)
    reihe = neu.reihe.iloc[0]
    alt = alt[alt.reihe == reihe]
    if len(alt):
        if not set(alt.datum).issubset(set(neu.datum)):
            raise ValueError("Antwort verkürzt oder frühere Beobachtungen fehlen; Archiv erhalten")
        vorher = alt.set_index("datum").wert
        wert_alt = neu.datum.map(vorher)
        neu = neu[wert_alt.isna() | ~np.isclose(neu.wert, wert_alt, atol=1e-10, rtol=0)]
    if neu.empty:
        return archiv.copy()
    if archiv.empty:
        return neu.copy().reset_index(drop=True)
    return pd.concat([archiv, neu], ignore_index=True)


def atomar(d, pfad):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + ".tmp")
    d.to_csv(tmp, index=False, date_format="%Y-%m-%d", lineterminator="\n")
    os.replace(tmp, pfad)


def b2_tabelle():
    """Ein gemeinsamer Abruf der Tagesdatei ab 2018 für alle drei Reihen."""
    import openpyxl
    from urllib.parse import urlsplit
    r = quellen_http.holen(B2, timeout=45, headers={
        "User-Agent": "RBNZ-Automated-Agent/Privat/TradingDashboard"})
    r.raise_for_status()
    if urlsplit(r.url).hostname != "www.rbnz.govt.nz" or len(r.content) > 8_000_000:
        raise ValueError("Unerwartete RBNZ-Antwort")
    buch = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
    try:
        blatt = buch["Data"]
        blatt.reset_dimensions()  # In B2 ist der verwendete Bereich mit A1 angegeben.
        return list(blatt.values)
    finally:
        buch.close()


def b2_reihe(zeilen, reihe, zeit):
    from datetime import datetime
    serie = REIHEN[reihe]
    if zeilen[4][0] != "Series Id" or zeilen[4].count(serie) != 1:
        raise ValueError("B2-Reihenkennung fehlt oder doppelt")
    i = zeilen[4].index(serie)
    if zeilen[3][i] != "%pa":
        raise ValueError("B2-Einheit geändert")
    daten = []
    for row in zeilen[5:]:
        if not any(x is not None for x in row):
            continue
        if not isinstance(row[0], datetime) or row[0].year < 2018:
            raise ValueError("Unerwarteter B2-Stichtag")
        daten.append((row[0].date(), row[i] if i < len(row) else None))
    text = pd.DataFrame(daten, columns=["date", serie]).to_csv(index=False)
    neu = parse(text, reihe, zeit)
    neu["quelle"] = DIREKT
    return neu


def aktualisieren(pfad=None, status_pfad=None, zeit=None):
    pfad = PFAD if pfad is None else Path(pfad)
    status_pfad = STATUS if status_pfad is None else Path(status_pfad)
    zeit = jetzt() if zeit is None else pd.Timestamp(zeit)
    zeit = zeit.tz_localize("UTC") if zeit.tzinfo is None else zeit.tz_convert("UTC")
    archiv = lies(pfad)
    LETZTE_FEHLER.clear()
    meldungen = []
    try:
        tabelle = b2_tabelle()
        problem = None
    except Exception as exc:
        problem = f"{type(exc).__name__}: {exc}"
    for reihe in REIHEN:
        fehler = ""
        try:
            if problem:
                raise ValueError(problem)
            neu = b2_reihe(tabelle, reihe, zeit)
            # Nur die Jahre vor Beginn der Tagesdatei aus dem Archiv übernehmen.
            davor = archiv[(archiv.reihe == reihe) & (archiv.datum < "2018-01-01")]
            if len(davor):
                neu = pd.concat([stand(davor), neu], ignore_index=True)
            archiv = ergaenze(archiv, neu)
        except Exception as exc:
            fehler = f"{type(exc).__name__}: {exc}"
            LETZTE_FEHLER.append((reihe, fehler))
        s = stand(archiv)
        s = s[s.reihe == reihe]
        letzte = s.iloc[-1] if len(s) else None
        meldungen.append({"reihe": reihe, "abruf_utc": zeit.strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "abruf_ok": not bool(fehler),
                          "letzter_tag": letzte.datum.strftime("%Y-%m-%d") if letzte is not None else "",
                          "wert": float(letzte.wert) if letzte is not None else np.nan,
                          "fehler": fehler})
    # Jede Reihe unabhängig; bei Fehler alte Beobachtungen behalten.
    if len(archiv):
        atomar(archiv, pfad)
    atomar(pd.DataFrame(meldungen), status_pfad)
    return stand(archiv)


def quellenstand(tag=None, pfad=None, status_pfad=None):
    tag = jetzt().tz_localize(None).normalize() if tag is None else pd.Timestamp(tag).normalize()
    s = stand(lies(pfad))
    status_pfad = STATUS if status_pfad is None else Path(status_pfad)
    prot = pd.read_csv(status_pfad).set_index("reihe") if status_pfad.exists() else pd.DataFrame()
    aus = []
    for reihe in REIHEN:
        g = s[s.reihe == reihe]
        letzte = g.iloc[-1] if len(g) else None
        ok = reihe in prot.index and str(prot.loc[reihe, "abruf_ok"]).lower() == "true"
        frisch_geprueft = False
        if reihe in prot.index:
            geprueft = pd.Timestamp(prot.loc[reihe, "abruf_utc"]).tz_convert("UTC").tz_localize(None).normalize()
            frisch_geprueft = 0 <= (tag - geprueft).days <= 2
        if letzte is None:
            aus.append({"reihe": reihe, "status": "ROT", "text": "Keine Forschungsdaten", "alter": None})
            continue
        alter = (tag - letzte.datum).days
        werktage = len(pd.bdate_range(letzte.datum + pd.Timedelta(days=1), tag))
        status = "ROT" if alter < 0 or werktage > 10 else "GELB" if werktage > 5 or not ok or not frisch_geprueft else "OK"
        text = f"Forschung, nicht in der Ampel: {letzte.wert:.2f} % vom {letzte.datum.date()}; Reserve Bank of New Zealand (Quelle/Copyright), {letzte.quelle}"
        if not ok:
            text += "; letzter Abruf fehlgeschlagen, Archiv erhalten"
        elif not frisch_geprueft:
            text += "; Abrufprüfung überfällig"
        aus.append({"reihe": reihe, "status": status, "text": text, "alter": alter})
    return aus


def aenderung(d, freitag, zusatz_tage=0):
    """Nur Forschungsrückrechnung; keine echten historischen Datenstände behaupten."""
    f = pd.Timestamp(freitag)
    g = d[(d.reihe == "2J") & ((d.verfuegbar_geschaetzt + pd.Timedelta(days=zusatz_tage)) <= f)].sort_values("datum")
    if g.empty:
        return np.nan, "noch_nicht_verfuegbar"
    letzte = g.iloc[-1]
    if (f - letzte.datum).days > 14 + zusatz_tage:
        return np.nan, "letzter_wert_veraltet"
    ziel = letzte.datum - pd.DateOffset(months=3)
    alt = g[g.datum <= ziel]
    if alt.empty or (ziel - alt.iloc[-1].datum).days > 7:
        return np.nan, "referenz_fehlt"
    fenster = g[g.datum >= alt.iloc[-1].datum]
    if fenster.datum.diff().dt.days.max() > 10:
        return np.nan, "luecke_im_fenster"
    return float(letzte.wert - alt.iloc[-1].wert), "ok"


if __name__ == "__main__":
    aktualisieren()
    for q in quellenstand():
        print(f"[{q['status']}] NZD {q['reihe']}: {q['text']}")
    raise SystemExit(1 if LETZTE_FEHLER else 0)
