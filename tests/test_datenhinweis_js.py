"""Datenhinweis neben der Ampel: nur bei fehlenden oder zu alten Werten, nicht bei einem bloß gestörten Abruf."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VORLAGE = Path(__file__).parent.parent / "seite_vorlage.html"


@pytest.mark.skipif(not shutil.which("node"), reason="Node fehlt")
def test_nur_alte_oder_fehlende_werte_markieren_die_waehrung():
    fn = re.search(r"function standZuAlt\(w\) \{.*?\n\}", VORLAGE.read_text(encoding="utf-8"), re.S).group(0)
    faelle = [{"stand": {"carry": {"hinweis": ["Abruf gestört"]}}},
              {"stand": {"carry": {"hinweis": ["Abruf gestört", "Älter als erwartet"]}}},
              {"stand": {"cot": {"hinweis": ["Kein Eingangswert"]}}}, {"stand": {"cot": {"hinweis": []}}}, {}]
    r = subprocess.run(["node", "-e", f"{fn}; console.log(JSON.stringify({json.dumps(faelle)}.map(standZuAlt)))"],
                       capture_output=True, text=True, encoding="utf-8", check=True)
    assert json.loads(r.stdout) == [False, True, True, False, False]
