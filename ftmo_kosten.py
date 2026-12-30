"""Indikative FTMO-Konditionen nur für die aktuelle Paaransicht."""
import csv
import math
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import requests

URL = "https://ftmo.com/wp-json/ftmo/symbols"
PAARE = {a + "/" + b for a, b in combinations("EUR GBP AUD NZD USD CAD CHF JPY".split(), 2)}
KURSE = Path(__file__).parent / "daten" / "fx_kurse.csv"


def konditionen(symbols):
    result = {}
    seen = set()
    for s in symbols:
        if not isinstance(s, dict):
            continue
        p = s.get("code")
        if p not in PAARE or s.get("active") is not True or s.get("assetClass") != "Forex":
            continue
        if p in seen:
            result.pop(p, None)
            continue
        seen.add(p)
        digits = 3 if p.endswith("JPY") else 5
        if (s.get("swapType") != "points" or s.get("profitCurrency") != p[-3:]
                or s.get("contractSize") != 100000 or s.get("digits") != digits
                or s.get("commissionType") != "flat_USD" or s.get("commission") != 5
                or s.get("usdCommission") != 5):
            continue
        swaps = [s.get("swapLong"), s.get("swapShort")]
        if all(type(x) in (float, int) and math.isfinite(x) for x in swaps):
            result[p] = dict(long=swaps[0], short=swaps[1], usd=s["usdCommission"],
                             punkt=100 if digits == 3 else 1)
    return result


def umrechnung(heute, pfad=KURSE):
    with pfad.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["datum"] <= heute.isoformat()
                and r["verfuegbar_ab"] and r["verfuegbar_ab"] <= heute.isoformat()]
    row = max(rows, key=lambda r: r["datum"])
    if heute - date.fromisoformat(row["datum"]) > timedelta(days=5):
        raise ValueError("Kurse veraltet")
    fx = {c: float(row[c]) for c in "USD GBP AUD NZD CAD CHF JPY".split()}
    if not all(math.isfinite(x) and x > 0 for x in fx.values()):
        raise ValueError("Ungültige Kurse")
    return row["datum"], fx


def laden(jetzt):
    try:
        tag, fx = umrechnung(jetzt.date())
        r = requests.get(URL, timeout=(3, 6))
        r.raise_for_status()
        paare = konditionen(r.json()["data"]["symbols"])
        print(f"::notice::FTMO {len(paare)}/28 | Abruf {jetzt.isoformat()} | EZB {tag}")
        if len(paare) != len(PAARE):
            print(f"::warning::FTMO-Kosten für {len(paare)} von 28 Paaren verfügbar")
        return dict(tag=tag, fx=fx, paare=paare, abruf=jetzt.isoformat())
    except (requests.RequestException, OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        print(f"::warning::FTMO-Kosten fehlen ({type(exc).__name__})")
        return None
