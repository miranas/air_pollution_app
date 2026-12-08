"""
ARSO meteorological observations client.

Fetches the latest XML snapshot of automatic weather stations (AMS). The feed
is updated roughly every 10 minutes and contains wind direction/speed,
temperature, humidity and pressure where the station reports them.
"""
from typing import Optional, Tuple

from backend.network.config import ARSO_METEO_URL, REQUEST_TIMEOUT
from backend.network.xml_client import fetch_xml
from backend.utils.decorators import add_timing


@add_timing
def fetch_arso_meteo_xml() -> Tuple[bool, Optional[str], Optional[str]]:
    """Fetch the latest ARSO meteorological XML snapshot.

    Returns:
        (True, xml_text, None) on success.
        (False, None, error_message) after the last attempt fails.
    """
    return fetch_xml(
        ARSO_METEO_URL,
        read_timeout=REQUEST_TIMEOUT,
        label="ARSO meteo",
    )
