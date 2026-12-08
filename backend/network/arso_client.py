from backend.utils.decorators import add_timing
from typing import Tuple, Optional

# import existing constants
from backend.network.config import (
    ARSO_STATIONS_URL,        # "https://www.arso.gov.si/xml/zrak/ones_zrak_urni_podatki_zadnji.xml"
    REQUEST_TIMEOUT,          # 10 seconds
)
from backend.network.xml_client import fetch_xml


@add_timing
def fetch_arso_xml() -> Tuple[bool, Optional[str], Optional[str]]:
    """Fetch the latest ARSO air-quality XML snapshot.

    Retries transient failures (timeouts, connection errors, HTTP 429/5xx)
    and fails immediately on other 4xx errors. The retry policy and error
    format live in ``backend.network.xml_client``.

    RETURNS:
        Tuple[success[bool], xml_data[str], error[str]]
        - True, <xml>..</xml>, None on success
        - False, None, error message after the last attempt fails
    """
    return fetch_xml(
        ARSO_STATIONS_URL,
        read_timeout=REQUEST_TIMEOUT,
        label="ARSO",
    )
