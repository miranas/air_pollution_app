"""
Unit tests for the pure history-payload transform.

These tests cover `_build_history_payload` only: it takes DB rows and returns
the API payload, without touching the database, Redis or Flask. The sync and
async builders both delegate to it, so this is the contract both must keep.
"""
import asyncio
import os
from datetime import datetime, timezone
from types import SimpleNamespace

# backend.database.session (imported through history_payload) needs DB_PASSWORD.
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("DB_NAME", "test")

from backend.utils.history_payload import (
    _build_history_payload,
    build_history_payload_from_db_async,
)


def make_station(
    station_id="E403",
    station_name="Ljubljana Bežigrad",
    latitude=46.0658,
    longitude=14.5125,
):
    return SimpleNamespace(
        id=1,
        station_id=station_id,
        station_name=station_name,
        latitude=latitude,
        longitude=longitude,
    )


def make_row(measured_at, value, pollutant_name="pm10", station=None):
    station = station or make_station()
    measurement = SimpleNamespace(measured_at=measured_at, value=value)
    pollutant = SimpleNamespace(name=pollutant_name)
    return (station, measurement, pollutant)


def test_build_history_payload_with_no_rows():
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)

    payload = _build_history_payload([], "day", start, end)

    assert payload["period"] == "day"
    assert payload["from"] == "2026-01-01T00:00:00+00:00"
    assert payload["to"] == "2026-01-02T00:00:00+00:00"
    assert payload["stations"] == {}


def test_build_history_payload_groups_pollutants_per_time():
    start = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    # 09:30 UTC = 10:30 CET (Ljubljana winter time).
    measured_at = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)

    rows = [
        make_row(measured_at, 21.5, "pm10"),
        make_row(measured_at, 14.0, "no2"),
        make_row(measured_at, 3.2, "co"),
    ]

    payload = _build_history_payload(rows, "day", start, end)

    station = payload["stations"]["E403"]
    assert station["info"]["station_name"] == "Ljubljana Bežigrad"
    assert station["total_points"] == 1

    # One time bucket, all pollutants on the same measurement dict.
    # The 1h bucket is aligned to local time: 10:00-11:00 CET = 09:00-10:00 UTC.
    assert len(station["measurements_list"]) == 1
    measurement = station["measurements_list"][0]
    assert measurement["time_to"] == "2026-01-01T10:00:00+00:00"
    assert measurement["pm10"] == 21.5
    assert measurement["no2"] == 14.0
    assert measurement["co"] == 3.2


def test_build_history_payload_aggregates_within_one_hour_bucket():
    start = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    rows = [
        make_row(datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc), 10.0),
        make_row(datetime(2026, 1, 1, 9, 45, tzinfo=timezone.utc), 20.0),
    ]

    payload = _build_history_payload(rows, "day", start, end)

    station = payload["stations"]["E403"]
    # Two raw points were bucketed into a single 1h average.
    assert station["total_points"] == 2
    assert len(station["measurements_list"]) == 1
    assert station["measurements_list"][0]["pm10"] == 15.0


def test_build_history_payload_keeps_multiple_stations_and_sorts_newest_first():
    start = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    older = datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc)
    newer = datetime(2026, 1, 1, 11, 15, tzinfo=timezone.utc)
    ljubljana = make_station("E403", "Ljubljana Bežigrad")
    maribor = make_station("E101", "Maribor Center")

    rows = [
        make_row(older, 10.0, "pm10", station=ljubljana),
        make_row(newer, 30.0, "pm10", station=ljubljana),
        make_row(newer, 5.0, "pm10", station=maribor),
    ]

    payload = _build_history_payload(rows, "day", start, end)

    assert set(payload["stations"]) == {"E403", "E101"}
    ljubljana_points = payload["stations"]["E403"]["measurements_list"]
    assert len(ljubljana_points) == 2
    # Newest first, as the API expects.
    assert ljubljana_points[0]["time_to"] > ljubljana_points[1]["time_to"]
    assert ljubljana_points[0]["pm10"] == 30.0


# ---------------------------------------------------------------------------
# Async builder: same payload, using an injected AsyncSession.
# ---------------------------------------------------------------------------

class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeAsyncSession:
    """Minimal AsyncSession stand-in: records queries, returns fixed rows."""

    def __init__(self, rows):
        self.rows = rows
        self.queries = []

    async def execute(self, query):
        self.queries.append(query)
        return FakeResult(self.rows)


def test_async_builder_returns_same_payload_as_pure_transform():
    measured_at = datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc)
    rows = [make_row(measured_at, 21.5, "pm10")]
    session = FakeAsyncSession(rows)

    payload = asyncio.run(
        build_history_payload_from_db_async(session, "day")
    )

    assert len(session.queries) == 1
    assert payload["period"] == "day"
    assert payload["stations"]["E403"]["measurements_list"][0]["pm10"] == 21.5


def test_async_builder_with_no_rows_returns_empty_stations():
    session = FakeAsyncSession([])

    payload = asyncio.run(
        build_history_payload_from_db_async(session, "week")
    )

    assert payload["period"] == "week"
    assert payload["stations"] == {}


def test_async_builder_applies_station_filter_to_query():
    session = FakeAsyncSession([])

    asyncio.run(
        build_history_payload_from_db_async(session, "day", "E403")
    )

    sql = str(session.queries[0])
    assert "stations.station_id" in sql
    assert "E403" not in sql  # bind parameter, not inlined


# ---------------------------------------------------------------------------
# Local-time bucketing and DST transitions (Europe/Ljubljana)
# ---------------------------------------------------------------------------

def test_day_bucket_follows_local_time_in_summer():
    """July: Ljubljana is UTC+2, so a 10:xx local point ends its 1h bucket at
    09:00 UTC (11:00 CEST)."""
    start = datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc)
    end = datetime(2026, 7, 1, 9, 0, tzinfo=timezone.utc)
    rows = [
        make_row(datetime(2026, 7, 1, 8, 10, tzinfo=timezone.utc), 12.0),
        make_row(datetime(2026, 7, 1, 8, 50, tzinfo=timezone.utc), 18.0),
    ]

    payload = _build_history_payload(rows, "day", start, end)

    measurements = payload["stations"]["E403"]["measurements_list"]
    assert len(measurements) == 1
    assert measurements[0]["time_to"] == "2026-07-01T09:00:00+00:00"
    assert measurements[0]["pm10"] == 15.0


def test_daily_buckets_use_local_midnight_across_spring_forward():
    """29. 3. 2026 is a 23-hour local day (23:00 UTC prev day -> 22:00 UTC)."""
    rows = [
        # 29. 3. 2026 00:30 CET (00:30 local) and 23:30 CEST (23:30 local):
        # both belong to the local day 29. 3.
        make_row(datetime(2026, 3, 28, 23, 30, tzinfo=timezone.utc), 10.0),
        make_row(datetime(2026, 3, 29, 21, 30, tzinfo=timezone.utc), 20.0),
        # 30. 3. 2026 00:30 CEST = 29. 3. 22:30 UTC -> local day 30. 3.
        make_row(datetime(2026, 3, 29, 22, 30, tzinfo=timezone.utc), 30.0),
    ]
    start = datetime(2026, 3, 28, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 3, 30, 0, 0, tzinfo=timezone.utc)

    payload = _build_history_payload(rows, "year", start, end)

    measurements = payload["stations"]["E403"]["measurements_list"]
    assert len(measurements) == 2
    # Newest first: day 30. 3. ends at local midnight 31. 3. (22:00 UTC).
    assert measurements[0]["time_to"] == "2026-03-30T22:00:00+00:00"
    assert measurements[0]["pm10"] == 30.0
    # Day 29. 3. ends at local midnight 30. 3. (22:00 UTC), 23h after start.
    assert measurements[1]["time_to"] == "2026-03-29T22:00:00+00:00"
    assert measurements[1]["pm10"] == 15.0


def test_daily_buckets_use_local_midnight_across_fall_back():
    """25. 10. 2026 is a 25-hour local day (24. 10. 22:00 UTC -> 25. 10. 23:00 UTC)."""
    rows = [
        # 02:30 CEST (first occurrence) and 02:30 CET (second occurrence) are
        # 00:30 and 01:30 UTC; both belong to local day 25. 10.
        make_row(datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc), 10.0),
        make_row(datetime(2026, 10, 25, 1, 30, tzinfo=timezone.utc), 30.0),
        # 23:30 CET on 25. 10. = 22:30 UTC.
        make_row(datetime(2026, 10, 25, 22, 30, tzinfo=timezone.utc), 20.0),
    ]
    start = datetime(2026, 10, 24, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 10, 26, 0, 0, tzinfo=timezone.utc)

    payload = _build_history_payload(rows, "year", start, end)

    measurements = payload["stations"]["E403"]["measurements_list"]
    assert len(measurements) == 1
    # Local day 25. 10. ends at local midnight 26. 10. CET (23:00 UTC).
    assert measurements[0]["time_to"] == "2026-10-25T23:00:00+00:00"
    assert measurements[0]["pm10"] == 20.0
    
def test_async_builder_query_bounds_are_aware_utc():
    session = FakeAsyncSession([])
    asyncio.run(build_history_payload_from_db_async(session, "day"))

    params = session.queries[0].compile().params
    bounds = [v for v in params.values() if isinstance(v, datetime)]
    assert bounds
    assert all(v.tzinfo is not None for v in bounds)

def test_period_start_is_timezone_aware_utc():
    from backend.utils.history_payload import _period_start

    for period in ("day", "week", "month", "year"):
        start = _period_start(period)
        assert start.tzinfo is not None
        assert start.utcoffset().total_seconds() == 0
