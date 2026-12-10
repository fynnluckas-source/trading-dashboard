"""Startet die Node-Tests des Journal-Helfers (tests/journal_worker.test.mjs), damit pytest sie mit ausführt."""
import os
import shutil
import subprocess

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))


def test_journal_helfer_mit_node():
    if shutil.which("node") is None:
        pytest.skip("node nicht installiert")
    r = subprocess.run(["node", "--test", os.path.join(HIER, "journal_worker.test.mjs")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
