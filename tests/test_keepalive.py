"""
tests/test_keepalive.py — scripts/keepalive.py

HF Space anti-sleep pinger. requests is mocked — no real network calls.
Verifies the 2xx/3xx → True, 4xx/5xx → False, and never-raises contract.
"""

from unittest.mock import MagicMock, patch

import requests

import scripts.keepalive as ka


def _resp(status):
    r = MagicMock()
    r.status_code = status
    return r


@patch("scripts.keepalive.requests.get")
def test_ping_2xx_true(mock_get):
    mock_get.return_value = _resp(200)
    assert ka.ping("http://x") is True


@patch("scripts.keepalive.requests.get")
def test_ping_3xx_true(mock_get):
    mock_get.return_value = _resp(302)
    assert ka.ping("http://x") is True


@patch("scripts.keepalive.requests.get")
def test_ping_404_false(mock_get):
    mock_get.return_value = _resp(404)
    assert ka.ping("http://x") is False


@patch("scripts.keepalive.requests.get")
def test_ping_500_false(mock_get):
    mock_get.return_value = _resp(500)
    assert ka.ping("http://x") is False


@patch("scripts.keepalive.requests.get")
def test_ping_timeout_false(mock_get):
    mock_get.side_effect = requests.exceptions.Timeout()
    assert ka.ping("http://x") is False


@patch("scripts.keepalive.requests.get")
def test_ping_generic_exception_false(mock_get):
    mock_get.side_effect = ConnectionError("boom")
    assert ka.ping("http://x") is False


@patch("scripts.keepalive.requests.get")
def test_ping_uses_default_url(mock_get):
    mock_get.return_value = _resp(200)
    ka.ping()
    called_url = mock_get.call_args[0][0]
    assert called_url == ka.HF_SPACE_URL


@patch("scripts.keepalive.requests.get")
def test_ping_sets_timeout(mock_get):
    mock_get.return_value = _resp(200)
    ka.ping("http://x")
    assert mock_get.call_args.kwargs["timeout"] == 20
