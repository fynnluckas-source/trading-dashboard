"""NZD-Forschungsdaten. Kein Eingang in A1/W1 oder bestehende PrÃ¼fungen.

Quelle: Reserve Bank of New Zealand (Quelle und Copyright-Inhaber), B2,
bezogen Ã¼ber NZ Economic Data. Siehe NZD_PRUEFPLAN.md.
Beobachtung, geschÃ¤tzte VerfÃ¼gbarkeit und tatsÃ¤chlicher Abruf bleiben getrennt.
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
URL = "https://www.nzecon.co.nz/api/v1/series/{serie}/observations?units=lin&format=csv"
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
        raise ValueError("CSV-Schema geÃ¤ndert oder leer")
    tage = pd.to_datetime(d["date"], format="%Y-%m-%d", errors="raise")
    if tage.duplicated().any() or (tage > zeit.tz_localize(None).normalize()).any():
        raise ValueError("Doppelte oder zukÃ¼nftige Beobachtungstage")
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
    """Revisionen anhÃ¤ngen. UnverÃ¤nderte Werte behalten die erste Sichtung."""
    alt = stand(archiv)
    reihe = neu.reihe.iloc[0]
    alt = alt[alt.reihe == reihe]
    if len(alt):
        if not set(alt.datum).issubset(set(neu.datum)):
            raise ValueError("Antwort verkÃ¼rzt oder frÃ¼here Beobachtungen fehlen; Archiv erhalten")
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


def aktualisieren(pfad=None, status_pfad=None, zeit=None):
    pfad = PFAD if pfad is None else Path(pfad)
    status_pfad = STATUS if status_pfad is None else Path(status_pfad)
    zeit = jetzt() if zeit is None else pd.Timestamp(zeit)
    zeit = zeit.tz_localize("UTC") if zeit.tzinfo is None else zeit.tz_convert("UTC")
    archiv = lies(pfad)
    LETZTE_FEHLER.clear()
    meldungen = []
    for reihe, serie in REIHEN.items():
        fehler = ""
        try:
            r = quellen_http.holen(URL.format(serie=serie), timeout=45,
                                   headers={"User-Agent": "Trading-Dashboard-NZD/1.0"})
            r.raise_for_status()
            neu = parse(r.text, reihe, zeit)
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
    # Jede Reihe unabhÃ¤ngig; bei Fehler alte Beobachtungen behalten.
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
        text = f"Forschung, nicht in der Ampel: {letzte.wert:.2f} % vom {letzte.datum.date()}; Reserve Bank of New Zealand (Quelle/Copyright), via NZ Economic Data"
        if not ok:
            text += "; letzter Abruf fehlgeschlagen, Archiv erhalten"
        elif not frisch_geprueft:
            text += "; AbrufprÃ¼fung Ã¼berfÃ¤llig"
        aus.append({"reihe": reihe, "status": status, "text": text, "alter": alter})
    return aus


def aenderung(d, freitag, zusatz_tage=0):
    """Nur ForschungsrÃ¼ckrechnung; keine echten historischen DatenstÃ¤nde behaupten."""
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
