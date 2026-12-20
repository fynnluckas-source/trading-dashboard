"""NZD-N1-Forschungsvergleich. Schreibt nur den eigenen Bericht, nie Produktivfaktoren."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import faktoren as fk
import fx_daten as fx
import nzd_daten as nz
import pruefung_score as ps
import fundamental_seite as fs

ENDE = "2025-12-31"


def variante(alt, wert):
    neu = alt.copy(deep=True)
    neu.loc["NZD", "zinsrichtung_roh"] = wert
    neu["zinsrichtung"] = fk.rang_skaliert(neu.zinsrichtung_roh)
    neu["score"] = fk.score(neu)
    return neu


def kohorte(R, freitag, scores):
    """4 Kalenderwochen, vollstÃ¤ndig geschlossene, unabhÃ¤ngige Kohorte."""
    idx = pd.DatetimeIndex([freitag])
    a = int(ps.einstiege(idx, R.index).iloc[0])
    b = int(ps.ausstiege(idx, R.index, 4).iloc[0])
    if a < 1 or b > len(R):
        return None
    g = ps.gewichte(scores)
    brutto = float(R.iloc[a:b].sum() @ g)
    tage = (R.index[b - 1] - R.index[a - 1]).days
    kosten = 2 * ps.KOSTEN_SEITE * float(g.abs().sum())
    kosten += ps.SWAP_ABSCHLAG * tage / 360 * float(g.clip(lower=0).sum())
    return brutto - kosten


def vergleichen(fak, daten, R, zusatz=0):
    freitage = pd.date_range("2011-01-01", ENDE, freq="W-FRI")
    zeilen = []
    for f in freitage:
        alt = fak[fak.freitag == f].set_index("waehrung").reindex(fx.WAEHRUNGEN)
        wert, grund = nz.aenderung(daten, f, zusatz)
        if grund == "ok" and not np.isfinite(alt.loc["NZD", "zinsrichtung_roh"]):
            grund = "3M_fehlt"
        # Keine spÃ¤teren Kursdaten fÃ¼r Ausstiege nach 2025 verwenden.
        basis = kohorte(R, f, alt.score)
        if basis is None:
            grund = "ausstieg_nach_2025"
        row = {"freitag": str(f.date()), "grund": grund, "3M_netto": 0.0, "2J_netto": 0.0,
               "ampeln_geaendert": 0, "NZD_ampel_geaendert": False}
        if grund == "ok":
            neu = variante(alt, wert)
            row["3M_netto"] = basis
            row["2J_netto"] = kohorte(R, f, neu.score)
            changes = [fs.stimmung(alt.loc[w])["ampel"] != fs.stimmung(neu.loc[w])["ampel"] for w in fx.WAEHRUNGEN]
            row["ampeln_geaendert"] = sum(changes)
            row["NZD_ampel_geaendert"] = changes[fx.WAEHRUNGEN.index("NZD")]
        zeilen.append(row)
    tab = pd.DataFrame(zeilen)
    tab = tab[tab.grund != "ausstieg_nach_2025"]
    valid = tab.grund.eq("ok")
    if not valid.any():
        raise ValueError("Keine gemeinsamen Wochen")
    diff = tab["2J_netto"] - tab["3M_netto"]
    boot = ps.block_bootstrap(diff.to_numpy(), block=13, ziehungen=9999, seed=20261220)
    return {
        "zusaetzliche_verzoegerung_tage": zusatz,
        "kalenderwochen": len(tab), "gemeinsame_wochen": int(valid.sum()),
        "ausgeschlossen": {str(k): int(v) for k, v in tab.loc[~valid, "grund"].value_counts().items()},
        "3M_netto_pro_kohorte_pct": float(tab.loc[valid, "3M_netto"].mean() * 100),
        "2J_netto_pro_kohorte_pct": float(tab.loc[valid, "2J_netto"].mean() * 100),
        "differenz_gemeinsam_prozentpunkte": float(diff[valid].mean() * 100),
        "differenz_kalender_prozentpunkte": float(diff.mean() * 100),
        "untergrenze_kalender_prozentpunkte": float(np.quantile(boot, .05) * 100),
        "wochen_mit_ampelaenderung": int(tab.ampeln_geaendert.gt(0).sum()),
        "NZD_ampelaenderungen": int(tab.NZD_ampel_geaendert.sum()),
    }, tab


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--ausgabe", default="daten/nzd_vergleich.json")
    args = parser.parse_args()
    daten = nz.stand(nz.lies())
    if daten.empty:
        raise ValueError("Zuerst nzd_daten.py ausfÃ¼hren")
    print("H2-Faktoren 2011-2025 nur im Speicher berechnen ...", flush=True)
    fak = fk.historie(ab="2011-01-01", bis=ENDE)
    R, _, _ = ps.tagesrenditen(fx.lies_kurse().loc[:ENDE], fx.lies_leitzinsen().loc[:ENDE])
    aus = {"regel": "NZD-N1", "status": "Forschung, kein Umstellungsnachweis",
           "erfasst_utc": nz.jetzt().isoformat(), "zeitraum": ["2011-01-01", ENDE],
           "entscheidung": "OECD-3M unverÃ¤ndert; echte historische VerÃ¶ffentlichungsstÃ¤nde fehlen",
           "quellen": nz.QUELLE, "varianten": []}
    p = Path(args.ausgabe)
    p.parent.mkdir(parents=True, exist_ok=True)
    for zusatz in (0, 7):
        erg, tab = vergleichen(fak, daten, R, zusatz)
        aus["varianten"].append(erg)
        tab.to_csv(p.with_name(p.stem + f"_wochen_lag{zusatz}.csv"), index=False)
    p.write_text(json.dumps(aus, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(aus, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
