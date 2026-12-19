"""Ein begrenzter zweiter Versuch für lesende Datenabrufe."""
import time
from urllib.parse import urlsplit

import requests


def holen(url, *, timeout, **kw):
    try:
        r = requests.get(url, timeout=timeout, **kw)
    except (requests.Timeout, requests.ConnectionError) as exc:
        if isinstance(exc, requests.exceptions.SSLError):
            raise
        grund, pause = type(exc).__name__, 3
    else:
        if r.status_code not in (408, 429, 500, 502, 503, 504):
            return r
        hinweis = r.headers.get("Retry-After", "5")
        if not hinweis.isdecimal() or len(hinweis) > 2 or int(hinweis) > 30:
            return r
        grund, pause = r.status_code, max(1, int(hinweis))
        r.close()
    print(f"Zweiter Abruf {urlsplit(url).hostname} nach {grund} in {pause} s")
    time.sleep(pause)
    return requests.get(url, timeout=min(timeout, 30), **kw)
