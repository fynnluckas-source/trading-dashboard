"""Marktumfeld U1-v1 gemäß PRUEFPROTOKOLL_U1.md. Keine Renditen oder Ampeländerungen."""
import numpy as np
import pandas as pd

REGEL = "U1-v1"
# Historische Wartezeit und maximales Alter, fest je Version, unabhängig von config.
FRIST = {
    "sp500": (1, 2), "kupfer": (1, 2), "kurve": (1, 2),
    "vix": (2, 3), "us2j": (2, 3), "us10j": (2, 3),
    "kredit": (2, 3), "be5": (2, 3), "oel": (4, 6),
}
HINWEISE = ("inflationsdruck", "rezessionssorgen", "stress")


def wochenstaende(archiv, freitage, *, modus):
    """Wählt je Reihe nur am Stichtag zulässige Werte. Auch später nachgeladene alte Tage beachten."""
    if modus not in ("historisch", "vorwaerts"):
        raise ValueError("Modus explizit historisch oder vorwaerts wählen")
    tage = pd.DatetimeIndex(freitage)
    if tage.empty or (tage.day_of_week != 4).any() or not tage.equals(tage.normalize()) or tage.tz is not None:
        raise ValueError("Freitage als UTC-Kalenderdaten ohne Uhrzeit erwartet")
    if modus == "historisch" and tage.max().year > 2025:
        raise ValueError("Historische Annahmen nur bis Ende 2025")
    if archiv.duplicated(["reihe", "datum"]).any():
        raise ValueError("Doppelte Tageswerte")
    aus = pd.DataFrame(index=tage)
    ziel = tage.to_numpy(dtype="datetime64[D]")
    for name, (warte, grenze) in FRIST.items():
        a = archiv.loc[archiv.reihe == name].sort_values("datum")
        daten = a.datum.to_numpy(dtype="datetime64[D]")
        abrufe = a.abruf.to_numpy(dtype="datetime64[D]")
        werte = a.wert.to_numpy(dtype=float)
        # Höchstens 10 Kalendertage pro Freitag prüfen, auch bei verspäteten Nachträgen.
        ende = daten.searchsorted(ziel)
        start = daten.searchsorted(np.busday_offset(ziel, -grenze))
        auswahl = []
        for f, lo, hi in zip(ziel, start, ende):
            for i in range(hi - 1, lo - 1, -1):
                if modus == "historisch":
                    if np.busday_count(daten[i], f) < warte:
                        continue
                elif np.isnat(abrufe[i]) or abrufe[i] > f:
                    continue
                auswahl.append(i)
                break
            else:
                auswahl.append(-1)
        aus[name] = np.append(werte, np.nan)[auswahl]
        aus[name + "_datum"] = np.append(daten, np.datetime64("NaT", "D"))[auswahl]
        if modus == "vorwaerts":
            aus[name + "_abruf"] = np.append(abrufe, np.datetime64("NaT", "D"))[auswahl]
        aus[name + "_aelter"] = aus[name + "_datum"] < tage - pd.offsets.BDay(warte)
    return aus


def merkmale(stand):
    """Veränderungen beziehen sich auf den damals verfügbaren Stand, nie auf einen späteren Ersatz."""
    alt = stand.reindex(stand.index - pd.Timedelta(weeks=4)).set_axis(stand.index)
    # Auch für eine einzelne abgefragte Woche die Basisdaten der Änderung ausweisen.
    basis = alt.filter(regex=r"_(datum|abruf|aelter)$").add_suffix("_vor4w")
    m = pd.concat([stand, basis], axis=1)
    for r in ("sp500", "oel", "kupfer"):
        ok = (alt[r] > 0) & (stand[r] > 0)
        m[r + "_pct"] = (100 * (stand[r] / alt[r].where(ok) - 1)).round(8)
    for r in ("us2j", "us10j", "kredit", "be5"):
        m[r + "_bp"] = ((stand[r] - alt[r]) * 100).round(8)
    return m


def roh(m):
    """Einzelner Freitag. None bedeutet unbekannt, False einen geprüften inaktiven Hinweis."""
    aktie, vix, baa, db, kurz, lang, be = (
        m[k] for k in ("sp500_pct", "vix", "kredit", "kredit_bp", "us2j_bp", "us10j_bp", "be5_bp")
    )
    stress = inflation = sorgen = risiko = None
    if np.isfinite([vix, baa, db]).all():
        stress = bool(vix >= 30 and (baa >= 3 or db >= 50))
        if stress:
            risiko = "Risk-off"
        elif np.isfinite(aktie):
            if aktie >= 2 and vix <= 20 and db <= 10:
                risiko = "Risk-on"
            elif aktie <= -2 and (vix >= 25 or db >= 25):
                risiko = "Risk-off"
            else:
                risiko = "Neutral"
    if np.isfinite([be, lang]).all():
        inflation = bool(be >= 20 and lang >= 20)
    if np.isfinite([aktie, db, kurz]).all():
        sorgen = bool(aktie <= -2 and db >= 25 and kurz <= -25)
    return dict(risiko=risiko, stress=stress, inflationsdruck=inflation, rezessionssorgen=sorgen)


def einordnung(jetzt, vorher):
    """Nur die vorangegangene Kalenderwoche bestätigt. Stress überstimmt die Wartefrist."""
    r = jetzt["risiko"]
    if r is None:
        status = "unbekannt"
    elif r == "Neutral" or jetzt["stress"] or r == vorher["risiko"]:
        status = "bestätigt"
    else:
        status = "vorläufig"
    erg = {"risiko": r, "risikostatus": status}
    for k in HINWEISE:
        if jetzt[k] is None:
            erg[k] = "unbekannt"
        elif not jetzt[k]:
            erg[k] = "inaktiv"
        elif k == "stress" or vorher[k]:
            erg[k] = "bestätigt"
        else:
            erg[k] = "vorläufig"
    return erg


def phasen(archiv, von, bis, *, modus, verzoegert=False):
    """Alle Signal-Freitage inkl. Datenstand. Eine Woche später nur im historischen Kontrolllauf."""
    if not isinstance(verzoegert, bool):
        raise ValueError("Nur genau eine Woche Verzögerung erlaubt")
    if verzoegert and modus != "historisch":
        raise ValueError("Verzögerung nur für die historische Kontrolle")
    signal = pd.date_range(von, bis, freq="W-FRI", name="freitag")
    if signal.empty or (modus == "historisch" and signal.max().year > 2025):
        raise ValueError("Ungültiger Signalzeitraum")
    stichtage = signal - pd.Timedelta(weeks=int(verzoegert))
    kalender = pd.date_range(stichtage[0] - pd.Timedelta(weeks=5), stichtage[-1], freq="W-FRI")
    m = merkmale(wochenstaende(archiv, kalender, modus=modus))
    werte = [roh(row) for row in m.to_dict("records")]
    zustand = [einordnung(werte[i], werte[i - 1]) for i in range(5, len(werte))]
    erg = pd.DataFrame(zustand, index=stichtage).join(m)
    kurz = erg.us2j_bp
    erg["zinsumfeld"] = np.select(
        [kurz.isna(), kurz >= 25, kurz <= -25],
        ["unbekannt", "steigend", "fallend"], default="wenig verändert")
    erg["invers"] = erg.kurve.astype("Float64") < 0
    erg["inflationsausgleich_faellt"] = erg.be5_bp.astype("Float64") <= -20
    erg["regel"], erg["modus"], erg["stichtag"] = REGEL, modus, stichtage
    return erg.set_axis(signal)
