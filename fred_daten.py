"""FRED-Transport für die bestehenden CSV-Leser."""
import csv
import io
import os
import time
from datetime import date
from math import isfinite

import requests


class Voruebergehend(RuntimeError):
    pass


def abruf(serie, api=False):
    if api:
        key = os.environ.get("FRED_API_KEY", "").strip()
        if not key:
            raise RuntimeError("FRED_API_KEY fehlt")
        url = "https://api.stlouisfed.org/fred/series/observations"
        params = dict(series_id=serie, api_key=key, file_type="json")
    else:
        url = "https://fred.stlouisfed.org/graph/fredgraph.csv"
        params = dict(id=serie)
    try:
        response = requests.get(url, params=params, timeout=60, allow_redirects=False)
    except requests.RequestException as exc:
        # requests-Fehlermeldungen können die vollständige URL mit Schlüssel enthalten.
        raise Voruebergehend(f"{serie}: {type(exc).__name__}") from None
    if response.status_code != 200:
        if response.status_code in (408, 429, 500, 502, 503, 504):
            raise Voruebergehend(f"{serie}: HTTP {response.status_code}")
        detail = ""
        if not api:
            markers = ("cloudflare", "access denied", "akamai", "captcha", "request blocked", "rate limit")
            detail = " ".join(x for x in markers if x in response.text.lower())
        raise RuntimeError(f"{serie}: HTTP {response.status_code} {detail}")
    try:
        if api:
            payload = response.json()
            rows = payload["observations"]
            if len(rows) != int(payload["count"]):
                raise ValueError
            values = ((row["date"], row["value"]) for row in rows)
        else:
            reader = csv.reader(io.StringIO(response.text.lstrip("\ufeff")))
            if next(reader) != ["observation_date", serie]:
                raise ValueError
            values = reader
        buf = io.StringIO()
        out = csv.writer(buf)
        out.writerow(["observation_date", serie])
        last = date.min
        for day, value in values:
            if value in ("", "."):
                continue
            current = date.fromisoformat(day)
            if current <= last or not isfinite(float(value)):
                raise ValueError
            out.writerow([day, value])
            last = current
        if last == date.min:
            raise ValueError
        return buf.getvalue()
    except (ValueError, KeyError, TypeError, StopIteration, csv.Error):
        raise RuntimeError(f"{serie}: unvollständige oder ungültige Daten") from None

# Die Quellenprüfung soll dieselbe Antwort wie der Import bewerten.
_cache = {}


def text(serie):
    if serie not in _cache:
        try:
            _cache[serie] = laden(serie)
        except RuntimeError as exc:
            _cache[serie] = str(exc), None
    status, data = _cache[serie]
    if data is None:
        raise RuntimeError(status)
    return data


def laden(serie):
    fehler = []
    for api in ([True, False] if os.getenv("FRED_API_KEY", "").strip() else [False]):
        quelle = "API" if api else "CSV"
        for versuch in range(2):
            try:
                data = abruf(serie, api)
                print(f"FRED {serie} {quelle} bis {data.splitlines()[-1].split(',')[0]}")
                if fehler:
                    print(f"::warning::FRED {serie} über CSV geladen. {fehler[0]}")
                return quelle, data
            except RuntimeError as exc:
                if isinstance(exc, Voruebergehend) and versuch == 0:
                    time.sleep(3)
                    continue
                fehler.append(f"{quelle} {exc}")
                break
    raise RuntimeError(" / ".join(fehler))


def neuer_lauf():
    _cache.clear()
