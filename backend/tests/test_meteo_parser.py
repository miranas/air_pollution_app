"""Tests for the ARSO meteorological XML parser."""
from datetime import timezone

from backend.parsers.meteo_parser import ParsedMeteoRecord, parse_meteo_from_xml

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<data id="MeteoSI_WebMet_observationAms_xml">
  <metData>
    <domain_title>NOVA GORICA</domain_title>
    <domain_meteosiId>NOVA-GOR_</domain_meteosiId>
    <domain_lat>45.9556</domain_lat>
    <domain_lon>13.6524</domain_lon>
    <domain_altitude>113</domain_altitude>
    <valid>26.11.2026 18:30 CET</valid>
    <valid_UTC>26.11.2026 17:30 UTC</valid_UTC>
    <t>5.6</t>
    <rh>92</rh>
    <p></p>
    <msl></msl>
    <dd_val>114</dd_val>
    <ff_val>1.54</ff_val>
    <ffmax_val>3.07</ffmax_val>
  </metData>
  <metData>
    <domain_title>BABNO POLJE</domain_title>
    <domain_meteosiId>BABNO-POL_</domain_meteosiId>
    <domain_lat>45.6452</domain_lat>
    <domain_lon>14.5449</domain_lon>
    <domain_altitude>756</domain_altitude>
    <valid>26.11.2026 18:30 CET</valid>
    <valid_UTC>26.11.2026 17:30 UTC</valid_UTC>
    <t>-1</t>
    <rh>95</rh>
    <dd_val></dd_val>
    <ff_val>-</ff_val>
  </metData>
  <metData>
    <domain_title>BROKEN</domain_title>
    <valid_UTC>26.11.2026 17:30 UTC</valid_UTC>
    <t>1</t>
  </metData>
</data>
"""


def test_parse_meteo_from_xml_returns_valid_records_and_skips_broken():
    result = parse_meteo_from_xml(SAMPLE_XML)

    assert result.success is True
    assert result.items_parsed == 2
    assert len(result.data) == 2


def test_parse_meteo_record_with_wind_and_missing_pressure():
    result = parse_meteo_from_xml(SAMPLE_XML)
    record: ParsedMeteoRecord = result.data[0]

    assert record.station_id == "NOVA-GOR_"
    assert record.station_name == "NOVA GORICA"
    assert record.latitude == 45.9556
    assert record.longitude == 13.6524
    assert record.elevation_meters == 113
    assert record.measured_at.tzinfo == timezone.utc
    assert record.measured_at.hour == 17 and record.measured_at.minute == 30
    assert record.temperature_c == 5.6
    assert record.humidity_pct == 92
    assert record.pressure_hpa is None
    assert record.pressure_msl_hpa is None
    assert record.wind_deg == 114
    assert record.wind_ms == 1.54
    assert record.wind_max_ms == 3.07


def test_parse_meteo_record_without_wind_keeps_none():
    result = parse_meteo_from_xml(SAMPLE_XML)
    record: ParsedMeteoRecord = result.data[1]

    assert record.station_id == "BABNO-POL_"
    assert record.temperature_c == -1
    assert record.wind_deg is None
    assert record.wind_ms is None
    assert record.wind_max_ms is None


def test_parse_meteo_invalid_xml_returns_failure():
    result = parse_meteo_from_xml("<data><metData></data>")

    assert result.success is False
    assert result.data == []
    assert "Invalid XML" in result.error_message


def test_parse_meteo_without_metdata_returns_failure():
    result = parse_meteo_from_xml("<data><other/></data>")

    assert result.success is False
    assert result.data == []
    assert "No metData" in result.error_message


def test_parse_meteo_accepts_comma_decimal_separator():
    xml = SAMPLE_XML.replace("<t>5.6</t>", "<t>5,6</t>")

    result = parse_meteo_from_xml(xml)

    assert result.success is True
    assert result.data[0].temperature_c == 5.6
