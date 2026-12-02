# Pathfinder - Canvas Service Tests

from datetime import date, datetime

import pytest

from services.canvas_service import (
    CanvasService,
    normalize_feed_url,
)


# Create a Canvas service without a real connection
@pytest.fixture
def service():

    return CanvasService(
        timezone="America/Vancouver"
    )


# Create a fictional Canvas calendar feed
@pytest.fixture
def calendar_data():

    return (
        b"BEGIN:VCALENDAR\r\n"
        b"VERSION:2.0\r\n"
        b"PRODID:-//Pathfinder Tests//EN\r\n"

        b"BEGIN:VEVENT\r\n"
        b"UID:assignment-001\r\n"
        b"DTSTAMP:20261201T120000Z\r\n"
        b"DTSTART:20261204T075900Z\r\n"
        b"SUMMARY:Assignment 4 [COSC 111]\r\n"
        b"DESCRIPTION:Complete the programming assignment.\r\n"
        b"END:VEVENT\r\n"

        b"BEGIN:VEVENT\r\n"
        b"UID:lab-001\r\n"
        b"DTSTAMP:20261201T120000Z\r\n"
        b"DTSTART;VALUE=DATE:20261204\r\n"
        b"SUMMARY:Lab 8 [COSC 111]\r\n"
        b"END:VEVENT\r\n"

        b"BEGIN:VEVENT\r\n"
        b"UID:quiz-001\r\n"
        b"DTSTAMP:20261201T120000Z\r\n"
        b"DTSTART:20261205T180000Z\r\n"
        b"SUMMARY:Quiz 5 [COSC 111]\r\n"
        b"END:VEVENT\r\n"

        b"BEGIN:VEVENT\r\n"
        b"UID:exam-001\r\n"
        b"DTSTAMP:20261201T120000Z\r\n"
        b"DTSTART:20261207T180000Z\r\n"
        b"SUMMARY:Final Exam [COSC 111]\r\n"
        b"END:VEVENT\r\n"

        b"BEGIN:VEVENT\r\n"
        b"UID:cancelled-001\r\n"
        b"DTSTAMP:20261201T120000Z\r\n"
        b"DTSTART:20261206T180000Z\r\n"
        b"SUMMARY:Cancelled Assignment [COSC 111]\r\n"
        b"STATUS:CANCELLED\r\n"
        b"END:VEVENT\r\n"

        b"END:VCALENDAR\r\n"
    )


# Parse fictional events without accessing Canvas
@pytest.fixture
def events(service, calendar_data):

    return service.parse_calendar(calendar_data)


# Test a standard HTTPS calendar feed
def test_https_feed():

    url = "https://canvas.example.com/calendar.ics"

    assert normalize_feed_url(url) == url


# Test conversion from webcal to HTTPS
def test_webcal_feed():

    assert normalize_feed_url(
        "webcal://canvas.example.com/calendar.ics"
    ) == "https://canvas.example.com/calendar.ics"


# Test removal of surrounding whitespace
def test_feed_whitespace():

    assert normalize_feed_url(
        "  https://canvas.example.com/calendar.ics  "
    ) == "https://canvas.example.com/calendar.ics"


# Test rejection of invalid or insecure URLs
@pytest.mark.parametrize(
    "url",
    [
        "http://canvas.example.com/calendar.ics",
        "not-a-url",
        "ftp://canvas.example.com/calendar.ics",
    ],
)
def test_invalid_feed(url):

    with pytest.raises(ValueError):

        normalize_feed_url(url)


# Test rejection of embedded credentials
def test_embedded_credentials():

    with pytest.raises(ValueError):

        normalize_feed_url(
            "https://user:password@canvas.example.com/calendar.ics"
        )


# Test the number of imported events
def test_event_count(events):

    assert len(events) == 4


# Test that cancelled events are ignored
def test_cancelled_events(events):

    assert not any(
        "Cancelled" in event["title"]
        for event in events
    )


# Test automatic event classification
def test_event_categories(events):

    categories = {
        event["category"]
        for event in events
    }

    assert categories == {
        "Assignment",
        "Lab",
        "Quiz",
        "Exam",
    }


# Test extraction of the course identifier
def test_course_extraction(events):

    assert all(
        event["course"] == "COSC 111"
        for event in events
    )


# Test extraction of assignment descriptions
def test_assignment_description(events):

    assignment = next(
        event for event in events
        if event["category"] == "Assignment"
    )

    assert (
        "Complete the programming assignment."
        in assignment["description"]
    )


# Test conversion from UTC to Vancouver time
def test_timezone_conversion(events):

    assignment = next(
        event for event in events
        if event["category"] == "Assignment"
    )

    start = datetime.fromisoformat(
        assignment["start_datetime"]
    )

    assert start.date() == date(2026, 12, 4)

    assert start.hour == 0

    assert start.minute == 59

    assert start.tzinfo is not None

    # Verify that the original UTC timestamp is preserved
    assert start.timestamp() == datetime.fromisoformat(
        "2026-12-04T07:59:00+00:00"
    ).timestamp()

    # Verify the updated BC timezone offset
    assert start.utcoffset().total_seconds() == -7 * 3600


# Test identification of all-day calendar events
def test_all_day_event(events):

    lab = next(
        event for event in events
        if event["category"] == "Lab"
    )

    assert lab["all_day"] is True

    start = datetime.fromisoformat(
        lab["start_datetime"]
    )

    assert start.date() == date(2026, 12, 4)


# Test identification of timed events
def test_timed_event(events):

    quiz = next(
        event for event in events
        if event["category"] == "Quiz"
    )

    assert quiz["all_day"] is False


# Test that event identifiers are unique
def test_unique_event_ids(events):

    identifiers = [
        event["id"]
        for event in events
    ]

    assert len(identifiers) == len(set(identifiers))


# Test that imported events retain their source
def test_event_source(events):

    assert all(
        event["source"] == "Canvas"
        for event in events
    )


# Test chronological event ordering
def test_event_ordering(events):

    timestamps = [
        datetime.fromisoformat(
            event["start_datetime"]
        ).timestamp()
        for event in events
    ]

    assert timestamps == sorted(timestamps)


# Test parsing an empty calendar
def test_empty_calendar(service):

    calendar = (
        b"BEGIN:VCALENDAR\r\n"
        b"VERSION:2.0\r\n"
        b"PRODID:-//Pathfinder Tests//EN\r\n"
        b"END:VCALENDAR\r\n"
    )

    assert service.parse_calendar(calendar) == []
