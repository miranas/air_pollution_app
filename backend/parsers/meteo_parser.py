"""
ARSO meteorological observations parser
=======================================
Parses the latest XML snapshot of automatic weather stations (AMS) into
``ParsedMeteoRecord`` instances: one record per station and observation time.

The feed is the same one used by ``backend.network.arso_meteo_client``:
https://meteo.arso.gov.si/uploads/probase/www/observ/surface/text/sl/observationAms_si_latest.xml

Only the latest observation is present in the feed. Empty or missing fields are
kept as ``None``; a station that cannot be identified or timed is skipped and
counted, so one malformed entry does not discard the whole batch.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional
from xml.etree import ElementTree

from backend.parsers.models.parse_result import ParseResult
from backend.utils.decorators import add_timing

UTC_TIMESTAMP_FORMATS = (
    "%d.%m.%Y %H:%M UTC",
    "%d.%m.%Y %H:%M:%S UTC",
)


def _text(element: ElementTree.Element, tag: str) -> Optional[str]:
    """Return stripped element text or None when empty/missing."""
    value = element.findtext(tag)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _to_float(value: Optional[str]) -> Optional[float]:
    """Convert feed text to float; empty, '-' and unparsable values become None."""
    if value is None:
        return None
    value = value.strip().replace(",", ".")
    if not value or value == "-":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _parse_utc(value: Optional[str]) -> datetime:
    """Parse ARSO's ``valid_UTC`` field into an aware UTC datetime."""
    if not value:
        raise ValueError("missing valid_UTC")
    for fmt in UTC_TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"unrecognised valid_UTC: {value!r}")


@dataclass
class ParsedMeteoRecord:
    """One meteorological observation for one station at one time."""

    station_id: str
    station_name: str
    latitude: Optional[float]
    longitude: Optional[float]
    elevation_meters: Optional[float]
    measured_at: datetime                      # aware, UTC

    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    pressure_hpa: Optional[float] = None
    pressure_msl_hpa: Optional[float] = None

    wind_deg: Optional[float] = None
    wind_ms: Optional[float] = None
    wind_max_ms: Optional[float] = None

    @classmethod
    def from_xml_element(cls, element: ElementTree.Element) -> "ParsedMeteoRecord":
        """Build a record from one ``<metData>`` element.

        Raises:
            ValueError: when the station cannot be identified or timed.
        """
        station_id = _text(element, "domain_meteosiId")
        station_name = _text(element, "domain_title")

        if not station_id:
            raise ValueError("missing domain_meteosiId")
        if not station_name:
            raise ValueError("missing domain_title")

        measured_at = _parse_utc(_text(element, "valid_UTC"))

        return cls(
            station_id=station_id,
            station_name=station_name,
            latitude=_to_float(_text(element, "domain_lat")),
            longitude=_to_float(_text(element, "domain_lon")),
            elevation_meters=_to_float(_text(element, "domain_altitude")),
            measured_at=measured_at,
            temperature_c=_to_float(_text(element, "t")),
            humidity_pct=_to_float(_text(element, "rh")),
            pressure_hpa=_to_float(_text(element, "p")),
            pressure_msl_hpa=_to_float(_text(element, "msl")),
            wind_deg=_to_float(_text(element, "dd_val")),
            wind_ms=_to_float(_text(element, "ff_val")),
            wind_max_ms=_to_float(_text(element, "ffmax_val")),
        )


@add_timing
def parse_meteo_from_xml(xml_content: str) -> ParseResult:
    """Parse the ARSO meteorological XML snapshot.

    Returns:
        ParseResult with ``data`` as a list of ``ParsedMeteoRecord``.
        ``items_parsed`` counts valid records; malformed entries are skipped
        and logged instead of failing the whole batch.
    """
    try:
        root = ElementTree.fromstring(xml_content)
    except ElementTree.ParseError as parse_error:
        message = f"Invalid XML structure: {parse_error}"
        logging.error(message)
        return ParseResult(success=False, data=[], error_message=message)

    elements = root.findall(".//metData")
    if not elements:
        message = "No metData elements found in XML"
        logging.warning(message)
        return ParseResult(success=False, data=[], error_message=message)

    records: List[ParsedMeteoRecord] = []
    skipped = 0

    for element in elements:
        try:
            records.append(ParsedMeteoRecord.from_xml_element(element))
        except (ValueError, TypeError) as error:
            skipped += 1
            logging.warning("Skipped meteo station element: %s", error)

    if not records:
        message = f"No valid meteo records, skipped {skipped} of {len(elements)}"
        logging.error(message)
        return ParseResult(success=False, data=[], error_message=message)

    logging.info(
        "Parsed %d/%d meteo stations (skipped %d)",
        len(records), len(elements), skipped,
    )
    return ParseResult(
        success=True,
        data=records,
        error_message=None,
        items_parsed=len(records),
    )
