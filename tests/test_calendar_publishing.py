# Pathfinder - Calendar Publishing Tests

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from googleapiclient.errors import HttpError
from httplib2 import Response

from services.calendar_service import (
    PATHFINDER_CALENDAR_DESCRIPTION,
    PATHFINDER_CALENDAR_NAME,
    GoogleCalendarService,
    create_calendar_event,
    create_calendar_event_id,
    get_or_create_pathfinder_calendar,
    publish_schedule,
)


# Create a fictional future study session
@pytest.fixture
def event():

    start = (
        datetime.now(UTC)
        + timedelta(days=1)
    ).replace(second=0, microsecond=0)

    end = start + timedelta(minutes=60)

    return {
        "title": "Study: Conditionals and Loops",
        "course_code": "COSC 111",
        "event_type": "Study",
        "start": start.isoformat(),
        "end": end.isoformat(),
        "duration_minutes": 60,
    }


# Create a valid fictional schedule
@pytest.fixture
def schedule(event):

    return {
        "ready_to_schedule": True,
        "timezone": "America/Vancouver",
        "events": [event],
    }


# Create a mocked Google Calendar connection
@pytest.fixture
def calendar():

    mock_service = Mock()

    mock_service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": []
    }

    mock_service.calendars.return_value.insert.return_value.execute.return_value = {
        "id": "demo-pathfinder-calendar"
    }

    mock_service.events.return_value.get.return_value.execute.side_effect = HttpError(
        Response({"status": "404"}),
        b'{"error":{"message":"Not Found"}}',
    )

    calendar = GoogleCalendarService(
        service=mock_service
    )

    calendar.get_busy_periods = Mock(
        return_value=[]
    )

    return calendar


# Test deterministic event identifiers
def test_deterministic_event_id(event):

    assert create_calendar_event_id(event) == (
        create_calendar_event_id(deepcopy(event))
    )


# Test that different activities have different identifiers
def test_unique_event_ids(event):

    different = deepcopy(event)

    different["title"] = "Study: Functions and Methods"

    assert create_calendar_event_id(event) != (
        create_calendar_event_id(different)
    )


# Test that generated identifiers have the expected format
def test_event_id_format(event):

    identifier = create_calendar_event_id(event)

    assert len(identifier) == 64

    assert all(
        character in "0123456789abcdef"
        for character in identifier
    )


# Test conversion to a Google Calendar event
def test_event_conversion(event):

    body = create_calendar_event(event)

    assert body["summary"] == event["title"]

    assert body["start"]["dateTime"] == event["start"]

    assert body["end"]["dateTime"] == event["end"]

    assert body["visibility"] == "private"

    assert body["transparency"] == "opaque"

    assert (
        body["extendedProperties"]["private"]["created_by"]
        == "pathfinder"
    )


# Test that study and homework activities use different colors
def test_activity_colors(event):

    assignment = deepcopy(event)

    assignment["event_type"] = "Assignment"

    study_body = create_calendar_event(event)

    assignment_body = create_calendar_event(assignment)

    assert study_body["colorId"] == "9"

    assert assignment_body["colorId"] == "6"


# Test creation of the dedicated Pathfinder calendar
def test_create_calendar(calendar):

    identifier = get_or_create_pathfinder_calendar(
        calendar
    )

    assert identifier == "demo-pathfinder-calendar"

    service = calendar.get_service()

    service.calendars.return_value.insert.assert_called_once()

    body = (
        service.calendars.return_value
        .insert.call_args.kwargs["body"]
    )

    assert body["summary"] == PATHFINDER_CALENDAR_NAME

    assert body["description"] == (
        PATHFINDER_CALENDAR_DESCRIPTION
    )


# Test reuse of an existing Pathfinder calendar
def test_reuse_calendar(calendar):

    service = calendar.get_service()

    service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "existing-pathfinder",
            "summary": PATHFINDER_CALENDAR_NAME,
            "description": PATHFINDER_CALENDAR_DESCRIPTION,
            "accessRole": "owner",
            "primary": False,
        }]
    }

    identifier = get_or_create_pathfinder_calendar(
        calendar
    )

    assert identifier == "existing-pathfinder"

    service.calendars.return_value.insert.assert_not_called()


# Test rejection of ambiguous Pathfinder calendars
def test_multiple_pathfinder_calendars(calendar):

    service = calendar.get_service()

    service.calendarList.return_value.list.return_value.execute.return_value = {
        "items": [
            {
                "id": identifier,
                "summary": PATHFINDER_CALENDAR_NAME,
                "description": PATHFINDER_CALENDAR_DESCRIPTION,
                "accessRole": "owner",
                "primary": False,
            }
            for identifier in ["calendar-1", "calendar-2"]
        ]
    }

    with pytest.raises(RuntimeError):

        get_or_create_pathfinder_calendar(calendar)


# Test that publishing requires explicit user approval
def test_required_approval(calendar, schedule):

    with pytest.raises(ValueError):

        publish_schedule(
            calendar,
            schedule,
            approved=False,
        )

    service = calendar.get_service()

    service.calendars.return_value.insert.assert_not_called()

    service.events.return_value.insert.assert_not_called()


# Test rejection of incomplete schedules
def test_incomplete_schedule(calendar, schedule):

    schedule["ready_to_schedule"] = False

    with pytest.raises(ValueError):

        publish_schedule(
            calendar,
            schedule,
            approved=True,
        )

    service = calendar.get_service()

    service.events.return_value.insert.assert_not_called()


# Test rejection of empty schedules
def test_empty_schedule(calendar, schedule):

    schedule["events"] = []

    with pytest.raises(ValueError):

        publish_schedule(
            calendar,
            schedule,
            approved=True,
        )


# Test rejection of activities scheduled in the past
def test_expired_schedule(calendar, schedule):

    start = datetime.now(UTC) - timedelta(days=1)

    end = start + timedelta(minutes=60)

    schedule["events"][0]["start"] = start.isoformat()

    schedule["events"][0]["end"] = end.isoformat()

    with pytest.raises(ValueError):

        publish_schedule(
            calendar,
            schedule,
            approved=True,
        )

    service = calendar.get_service()

    service.events.return_value.insert.assert_not_called()


# Test successful schedule publishing
def test_successful_publishing(calendar, schedule):

    result = publish_schedule(
        calendar,
        schedule,
        approved=True,
    )

    assert result["success"] is True

    assert result["created"] == 1

    assert result["skipped"] == 0

    assert result["failed"] == 0

    service = calendar.get_service()

    service.events.return_value.insert.assert_called_once()

    arguments = (
        service.events.return_value
        .insert.call_args.kwargs
    )

    assert arguments["calendarId"] == (
        "demo-pathfinder-calendar"
    )

    assert arguments["sendUpdates"] == "none"


# Test that previously published activities are not duplicated
def test_duplicate_prevention(calendar, schedule, event):

    service = calendar.get_service()

    mock_get = (
        service.events.return_value
        .get.return_value.execute
    )

    mock_get.side_effect = None

    mock_get.return_value = create_calendar_event(event)

    result = publish_schedule(
        calendar,
        schedule,
        approved=True,
    )

    assert result["success"] is True

    assert result["created"] == 0

    assert result["skipped"] == 1

    service.events.return_value.insert.assert_not_called()


# Test that conflicting activities cannot be published
def test_calendar_conflict(calendar, schedule, event):

    calendar.get_busy_periods.return_value = [
        (
            datetime.fromisoformat(event["start"]),
            datetime.fromisoformat(event["end"]),
        )
    ]

    with pytest.raises(RuntimeError):

        publish_schedule(
            calendar,
            schedule,
            approved=True,
        )

    service = calendar.get_service()

    service.events.return_value.insert.assert_not_called()


# Test protection of events edited by the user
def test_modified_event_protection(
    calendar,
    schedule,
    event,
):

    existing = create_calendar_event(event)

    existing["summary"] = "Manually edited event"

    service = calendar.get_service()

    mock_get = (
        service.events.return_value
        .get.return_value.execute
    )

    mock_get.side_effect = None

    mock_get.return_value = existing

    with pytest.raises(RuntimeError):

        publish_schedule(
            calendar,
            schedule,
            approved=True,
        )

    service.events.return_value.insert.assert_not_called()

    service.events.return_value.update.assert_not_called()

    service.events.return_value.delete.assert_not_called()


# Test handling of publishing failures
def test_publishing_failure(calendar, schedule):

    service = calendar.get_service()

    service.events.return_value.insert.return_value.execute.side_effect = HttpError(
        Response({"status": "403"}),
        b'{"error":{"message":"Forbidden"}}',
    )

    result = publish_schedule(
        calendar,
        schedule,
        approved=True,
    )

    assert result["success"] is False

    assert result["created"] == 0

    assert result["failed"] == 1


# Test that publishing preserves the original schedule data
def test_schedule_not_modified(calendar, schedule):

    original = deepcopy(schedule)

    publish_schedule(
        calendar,
        schedule,
        approved=True,
    )

    assert schedule == original
