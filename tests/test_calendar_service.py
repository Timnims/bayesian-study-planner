# Pathfinder - Google Calendar Service Tests

from datetime import datetime
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest

from services.calendar_service import (
    GoogleCalendarService,
    calculate_free_periods,
    calculate_total_available,
    duration_minutes,
    merge_busy_periods,
    validate_datetime,
    validate_time_range,
)


# Create timezone-aware fictional calendar times
@pytest.fixture
def at_hour():

    local_timezone = ZoneInfo("America/Vancouver")

    def create_time(hour, minute=0):

        return datetime(
            2026, 12, 3,
            hour, minute,
            tzinfo=local_timezone,
        )

    return create_time


# Test rejection of timezone-naive datetime values
def test_naive_datetime():

    with pytest.raises(ValueError):

        validate_datetime(
            datetime(2026, 12, 3, 9, 0)
        )


# Test acceptance of timezone-aware datetime values
def test_aware_datetime(at_hour):

    validate_datetime(at_hour(9))


# Test rejection of non-datetime values
def test_invalid_datetime():

    with pytest.raises(ValueError):

        validate_datetime("2026-12-03")


# Test rejection of invalid time ranges
def test_invalid_time_range(at_hour):

    with pytest.raises(ValueError):

        validate_time_range(
            at_hour(12),
            at_hour(9),
        )


# Test rejection of zero-length time ranges
def test_zero_time_range(at_hour):

    with pytest.raises(ValueError):

        validate_time_range(
            at_hour(9),
            at_hour(9),
        )


# Test duration calculations
def test_duration_minutes(at_hour):

    assert duration_minutes(
        at_hour(9),
        at_hour(11, 30),
    ) == 150


# Test merging overlapping commitments
def test_merge_overlapping_periods(at_hour):

    periods = [
        (at_hour(9), at_hour(10)),
        (at_hour(9, 30), at_hour(11)),
    ]

    merged = merge_busy_periods(periods)

    assert merged == [
        (at_hour(9), at_hour(11))
    ]


# Test merging adjacent commitments
def test_merge_adjacent_periods(at_hour):

    periods = [
        (at_hour(9), at_hour(10)),
        (at_hour(10), at_hour(11)),
    ]

    merged = merge_busy_periods(periods)

    assert merged == [
        (at_hour(9), at_hour(11))
    ]


# Test preservation of separate commitments
def test_separate_periods(at_hour):

    periods = [
        (at_hour(9), at_hour(10)),
        (at_hour(12), at_hour(13)),
    ]

    assert merge_busy_periods(periods) == periods


# Test ordering of unsorted commitments
def test_unsorted_periods(at_hour):

    periods = [
        (at_hour(14), at_hour(16)),
        (at_hour(9), at_hour(11)),
    ]

    merged = merge_busy_periods(periods)

    assert merged[0][0] == at_hour(9)

    assert merged[1][0] == at_hour(14)


# Test an empty collection of commitments
def test_empty_busy_periods():

    assert merge_busy_periods([]) == []


# Test availability with no commitments
def test_empty_calendar(at_hour):

    periods = calculate_free_periods(
        at_hour(8),
        at_hour(21),
        [],
    )

    assert calculate_total_available(periods) == 780


# Test availability with a fully occupied calendar
def test_fully_occupied_calendar(at_hour):

    periods = calculate_free_periods(
        at_hour(8),
        at_hour(21),
        [(at_hour(7), at_hour(22))],
    )

    assert periods == []


# Test availability around existing commitments
def test_calendar_availability(at_hour):

    busy = [
        (at_hour(9), at_hour(11)),
        (at_hour(14), at_hour(16)),
    ]

    free = calculate_free_periods(
        at_hour(8),
        at_hour(21),
        busy,
    )

    assert free == [
        (at_hour(8), at_hour(9)),
        (at_hour(11), at_hour(14)),
        (at_hour(16), at_hour(21)),
    ]

    assert calculate_total_available(free) == 540


# Test that overlapping commitments are not counted twice
def test_overlapping_commitments(at_hour):

    busy = [
        (at_hour(9), at_hour(11)),
        (at_hour(10), at_hour(12)),
    ]

    free = calculate_free_periods(
        at_hour(8),
        at_hour(17),
        busy,
    )

    assert calculate_total_available(free) == 360


# Test that commitments outside the planning window are ignored
def test_outside_window(at_hour):

    free = calculate_free_periods(
        at_hour(9),
        at_hour(17),
        [
            (at_hour(7), at_hour(8)),
            (at_hour(18), at_hour(19)),
        ],
    )

    assert calculate_total_available(free) == 480


# Test commitments partially overlapping the planning window
def test_partial_overlap(at_hour):

    free = calculate_free_periods(
        at_hour(9),
        at_hour(17),
        [
            (at_hour(8), at_hour(10)),
            (at_hour(16), at_hour(18)),
        ],
    )

    assert free == [
        (at_hour(10), at_hour(16))
    ]


# Test minimum scheduling duration
def test_minimum_free_period(at_hour):

    free = calculate_free_periods(
        at_hour(8),
        at_hour(9),
        [(at_hour(8, 10), at_hour(9))],
        minimum_minutes=15,
    )

    assert free == []


# Test rejection of invalid minimum duration
def test_invalid_minimum_duration(at_hour):

    with pytest.raises(ValueError):

        calculate_free_periods(
            at_hour(8),
            at_hour(9),
            [],
            minimum_minutes=0,
        )


# Test that empty availability totals zero minutes
def test_zero_availability():

    assert calculate_total_available([]) == 0


# Test access to a disconnected calendar
def test_disconnected_calendar():

    calendar = GoogleCalendarService()

    with pytest.raises(RuntimeError):

        calendar.get_service()


# Create a mocked Google Calendar connection
@pytest.fixture
def calendar(at_hour):

    mock_service = Mock()

    mock_service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": "demo-calendar",
                "summary": "Demo Calendar",
                "primary": True,
                "selected": True,
            }
        ]
    }

    mock_service.freebusy.return_value.query.return_value.execute.return_value = {
        "calendars": {
            "demo-calendar": {
                "busy": [
                    {
                        "start": at_hour(9).isoformat(),
                        "end": at_hour(11).isoformat(),
                    },
                    {
                        "start": at_hour(14).isoformat(),
                        "end": at_hour(16).isoformat(),
                    },
                ]
            }
        }
    }

    return GoogleCalendarService(
        service=mock_service
    )


# Test retrieval of accessible calendars
def test_list_calendars(calendar):

    calendars = calendar.list_calendars()

    assert len(calendars) == 1

    assert calendars[0]["id"] == "demo-calendar"

    assert calendars[0]["name"] == "Demo Calendar"

    assert calendars[0]["primary"] is True


# Test retrieval of busy periods
def test_get_busy_periods(calendar, at_hour):

    periods = calendar.get_busy_periods(
        at_hour(8),
        at_hour(21),
        calendar_ids=["demo-calendar"],
    )

    assert len(periods) == 2

    assert periods[0] == (
        at_hour(9),
        at_hour(11),
    )


# Test complete daily availability retrieval
def test_daily_availability(calendar, at_hour):

    result = calendar.get_daily_availability(
        planning_date=at_hour(8).date(),
        calendar_ids=["demo-calendar"],
    )

    assert result["total_available_minutes"] == 540

    assert len(result["free_periods"]) == 3

    assert result["timezone"] == "America/Vancouver"


# Test handling of Google Calendar availability errors
def test_calendar_api_error(calendar, at_hour):

    service = calendar.get_service()

    service.freebusy.return_value.query.return_value.execute.return_value = {
        "calendars": {
            "demo-calendar": {
                "errors": [
                    {"reason": "notFound"}
                ]
            }
        }
    }

    with pytest.raises(RuntimeError):

        calendar.get_busy_periods(
            at_hour(8),
            at_hour(21),
            calendar_ids=["demo-calendar"],
        )


# Test rejection of incomplete API responses
def test_incomplete_api_response(calendar, at_hour):

    service = calendar.get_service()

    service.freebusy.return_value.query.return_value.execute.return_value = {
        "calendars": {}
    }

    with pytest.raises(RuntimeError):

        calendar.get_busy_periods(
            at_hour(8),
            at_hour(21),
            calendar_ids=["demo-calendar"],
        )
