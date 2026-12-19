from unittest.mock import Mock, patch

import pytest
import requests

import quellen_http


@pytest.mark.parametrize("fehler", [503, 504, 429, requests.Timeout(), requests.ConnectionError()])
def test_erholt_sich(fehler):
    erster = Mock(status_code=fehler, headers={}) if isinstance(fehler, int) else fehler
    ok = Mock(status_code=200)
    with patch("requests.get", side_effect=[erster, ok]) as get, patch("time.sleep") as warten:
        assert quellen_http.holen("https://example.org", timeout=60, params={"a": 1}) is ok
        warten.assert_called_once()
        get.assert_called_with("https://example.org", timeout=30, params={"a": 1})


@pytest.mark.parametrize("status,header,n", [(403, {}, 1), (200, {}, 1), (503, {}, 2),
                                              (429, {"Retry-After": "120"}, 1)])
def test_begrenzt(status, header, n):
    r = Mock(status_code=status, headers=header)
    with patch("requests.get", return_value=r) as get, patch("time.sleep"):
        assert quellen_http.holen("https://example.org", timeout=9) is r
        assert get.call_count == n
