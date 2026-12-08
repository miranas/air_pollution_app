"""Tests for the ARSO meteorological XML client."""
from unittest.mock import MagicMock, patch

import requests

from backend.network.arso_meteo_client import fetch_arso_meteo_xml
from backend.network.config import ARSO_METEO_URL, REQUEST_TIMEOUT


def test_fetch_arso_meteo_xml_success():
    fake_xml = "<data><metData/></data>"

    with patch("requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.text = fake_xml
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        success, xml_data, error = fetch_arso_meteo_xml()

        assert success is True
        assert xml_data == fake_xml
        assert error is None
        assert mock_get.call_count == 1
        assert mock_get.call_args.args[0] == ARSO_METEO_URL
        assert mock_get.call_args.kwargs["timeout"] == (3.05, REQUEST_TIMEOUT)


def test_fetch_arso_meteo_xml_http_error_is_not_retried():
    with patch("requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("Http Error")
        mock_get.return_value = mock_response

        success, xml_data, error = fetch_arso_meteo_xml()

        assert success is False
        assert xml_data is None
        assert error is not None
        assert mock_get.call_count == 1


def test_fetch_arso_meteo_xml_timeout_retries_three_times():
    with patch("requests.get") as mock_get, patch("time.sleep") as mock_sleep:
        mock_get.side_effect = requests.Timeout("timed out")

        success, xml_data, error = fetch_arso_meteo_xml()

        assert success is False
        assert xml_data is None
        assert "timeout" in error.lower()
        assert "after 3 attempt(s)" in error
        assert mock_get.call_count == 3
